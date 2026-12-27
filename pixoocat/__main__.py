"""Command line: python3 -m pixoocat <command>."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import systemd
from .app import JINGLE, App, MockSource
from .config import ROOT, Config
from .face import POSES, Sale, Stats, face_texts, render_animated, render_sale, render_still, simulate_texts, theme_names
from .gfx import contact_sheet, write_apng, write_png
from .pixoo import Pixoo, PixooError, discover
from .revenuecat import Projects, RevenueCat, RevenueCatError
from .sound import BUZZER_PATTERNS, play_buzzer, player_command, write_jingle

LABEL = "com.pixoocat.watchface"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
LOG = ROOT / "pixoocat.log"


def connect(cfg):
    host, port = cfg.pixoo_host, cfg.pixoo_port
    if not host:
        found = discover()
        if not found:
            sys.exit("No Pixoo 64 found on this network. Set PIXOO_HOST in .env.")
        name, host, found_port = found[0]
        port = port or found_port
        print(f"Found {name} at {host}:{port}", flush=True)
    return Pixoo(host, port or 9000)


def revenuecat(cfg):
    if not cfg.rc_api_key:
        sys.exit("RC_API_KEY is missing. Copy .env.example to .env and add your RevenueCat v2 secret key,\n"
                 "or try the face with made-up numbers: python3 -m pixoocat run --mock")
    keys = [k.strip() for k in cfg.rc_api_key.split(",") if k.strip()]
    ids = [i.strip() for i in cfg.rc_project_id.split(",") if i.strip()]
    if ids and len(ids) != len(keys):
        sys.exit(f"RC_API_KEY has {len(keys)} key(s) but RC_PROJECT_ID has {len(ids)} id(s): "
                 "give one id per key in the same order, or leave RC_PROJECT_ID blank.")
    clients = [RevenueCat(key, ids[i] if ids else None, cfg.currency) for i, key in enumerate(keys)]
    return Projects(clients, [n for n in cfg.rc_names.split(",")] if cfg.rc_names.strip() else ())


def cmd_run(cfg, args):
    if args.mock:
        source = MockSource(sales=args.mock_sales)
        print("MOCK MODE: the numbers on the display are made up.", flush=True)
    else:
        source = revenuecat(cfg)
    app = App(cfg, connect(cfg), source)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: (app.stop.set(), app.wake.set()))
    app.run()


def cmd_check(cfg, args):
    rc = revenuecat(cfg)
    try:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        for client, (project, label) in zip(rc.clients, rc.labels()):
            print(f"project {project} ({label}): revenue today {client.revenue(day, day)} {cfg.currency}, "
                  f"28 days {client.overview().get('revenue')}")
        if len(rc.clients) > 1:
            apps = rc.app_labels()
            print(f"{len(apps)} apps across {len(rc.clients)} projects; the display shows the sums below")
        for key, value in rc.overview().items():
            print(f"  {key}: {value}")
        print(f"  revenue today ({day} UTC): {rc.revenue(day, day)} {cfg.currency}")
    except RevenueCatError as e:
        sys.exit(f"RevenueCat check failed: {e}")


def cmd_sale(cfg, args):
    """Trigger a test celebration: through the running service if there is one, else directly."""
    query = urllib.parse.urlencode({"amount": args.amount, "country": args.country, "product": args.product,
                                    "app": args.app})
    req = urllib.request.Request(f"http://127.0.0.1:{cfg.http_port}/test-sale?{query}", data=b"",
                                 headers={"Authorization": cfg.webhook_auth})
    try:
        urllib.request.urlopen(req, timeout=3).read()
        print("Queued on the running service.")
        return
    except urllib.error.HTTPError as e:
        sys.exit(f"The running service refused the test sale: HTTP {e.code}")
    except OSError:
        pass
    app = App(cfg, connect(cfg), MockSource())
    print("No service running: playing the celebration directly, then restoring the face.")
    app.celebrate(Sale(amount=args.amount, country=args.country.upper(), product=args.product.upper(),
                       app=args.app.upper(), currency=cfg.currency))
    if cfg.transport == "animated":
        app.show_animated()
    else:
        app.pixoo.show_frame(app.still_frame())


def cmd_sound(cfg, args):
    """Play the sale sounds so they can be judged without faking a sale."""
    if args.which in ("computer", "mac", "both"):
        JINGLE.parent.mkdir(exist_ok=True)
        write_jingle(JINGLE)
        command = player_command(cfg.mac_sound or JINGLE)
        if command:
            subprocess.run(command, check=False)
        else:
            print("No sound player found on this computer. SOUND=buzzer uses only the Pixoo.")
    if args.which in ("buzzer", "both"):
        play_buzzer(connect(cfg), args.pattern or cfg.buzzer_pattern)


def cmd_preview(cfg, args):
    out = ROOT / "preview"
    out.mkdir(exist_ok=True)
    stats = Stats(today=123.45, mrr=4321.0, rev28=12345.6, subs=812, trials=37, users=1943, currency=cfg.currency)
    last = Sale(amount=9.99, country="US", product="PRO YEARLY", currency=cfg.currency, at=time.time() - 720)
    now = datetime.now()
    theme = args.theme or cfg.theme
    face = [render_still(now, stats, cfg.hour24, theme, last, step, *POSES[step % len(POSES)])
            for step in range(len(POSES) * 3)]
    sale, sale_ms = render_sale(last)
    write_apng(out / f"face-{theme}.png", face, 1500)
    write_apng(out / "sale.png", sale, sale_ms)
    # The animated face: the text is drawn by the Pixoo in its own fonts, so this is approximate.
    loop, loop_ms = render_animated(now, stats, theme)
    write_apng(out / f"face-animated-{theme}.png", simulate_texts(loop, face_texts(now, stats, cfg.hour24)), loop_ms)
    themes = [render_still(now, stats, cfg.hour24, name, tail=n % 4)
              for n, name in enumerate(["dark", "ocean", "sunset", "grape", "forest", "sky"])]
    write_png(out / "themes.png", contact_sheet(themes, 3), 6)
    print(f"Wrote previews to {out}")


def cmd_discover(cfg, args):
    for name, host, port in discover():
        print(f"{name}\t{host}:{port}")


def cmd_restore(cfg, args):
    """Hand the display back to the Pixoo's own clock faces."""
    pixoo = connect(cfg)
    pixoo.clear_items()
    pixoo.channel(0)
    print("Switched back to the built-in faces channel.")


def cmd_service(cfg, args):
    """Manage the background service: a per-user launchd agent on macOS, a systemd user unit on Linux."""
    if args.action == "logs":
        print(LOG.read_text()[-4000:] if LOG.exists() else "No log yet.")
        return
    if systemd.available():
        if args.action == "install":
            systemd.install(ROOT, LOG, args.run_args)
        else:
            {"restart": systemd.restart, "uninstall": systemd.uninstall, "status": systemd.status}[args.action]()
        return
    if sys.platform != "darwin":
        sys.exit("The background service needs macOS, or Linux with systemd. Here, keep this running yourself:\n"
                 f"  {sys.executable} -m pixoocat run")
    domain = f"gui/{os.getuid()}"
    if args.action == "install":
        extra = "".join(f"<string>{a}</string>" for a in args.run_args)
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        PLIST.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array><string>{sys.executable}</string><string>-m</string><string>pixoocat</string><string>run</string>{extra}</array>
  <key>WorkingDirectory</key><string>{ROOT}</string>
  <key>EnvironmentVariables</key><dict><key>PYTHONUNBUFFERED</key><string>1</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>{LOG}</string>
  <key>StandardErrorPath</key><string>{LOG}</string>
</dict></plist>
""")
        # Stopping an already installed service is asynchronous: starting the new one before the
        # old one is gone fails with "Bootstrap failed: 5: Input/output error".
        subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
        for _ in range(40):
            if subprocess.run(["launchctl", "print", f"{domain}/{LABEL}"], capture_output=True).returncode:
                break
            time.sleep(0.25)
        for attempt in range(5):
            result = subprocess.run(["launchctl", "bootstrap", domain, str(PLIST)], capture_output=True, text=True)
            if not result.returncode:
                break
            time.sleep(1)
        else:
            sys.exit(f"launchctl could not start the service: {result.stderr.strip()}")
        print(f"Installed and started. It now starts at login and restarts if it crashes.\nLog: {LOG}")
    elif args.action == "restart":
        result = subprocess.run(["launchctl", "kickstart", "-k", f"{domain}/{LABEL}"], capture_output=True, text=True)
        if result.returncode:
            sys.exit("The service is not installed. Run: python3 -m pixoocat service install")
        print("Restarted. Changes in .env are now in effect.")
    elif args.action == "uninstall":
        subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
        PLIST.unlink(missing_ok=True)
        print("Service stopped and removed.")
    elif args.action == "status":
        result = subprocess.run(["launchctl", "print", f"{domain}/{LABEL}"], capture_output=True, text=True)
        if result.returncode:
            print("Not installed.")
        else:
            print("\n".join(line.strip() for line in result.stdout.splitlines()
                            if any(k in line for k in ("state =", "pid =", "last exit code"))))


def main():
    parser = argparse.ArgumentParser(prog="pixoocat", description="RevenueCat watchface for the Pixoo 64")
    parser.add_argument("--env", help="path to the .env file (default: project folder)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the watchface service in this terminal")
    run.add_argument("--mock", action="store_true", help="made-up numbers, no RevenueCat needed")
    run.add_argument("--mock-sales", action="store_true", help="with --mock: also fake a sale now and then")
    run.set_defaults(func=cmd_run)

    sub.add_parser("check", help="test the RevenueCat key and print the numbers").set_defaults(func=cmd_check)

    sale = sub.add_parser("sale", help="play a test sale celebration")
    sale.add_argument("amount", nargs="?", type=float, default=9.99)
    sale.add_argument("--country", default="", help="ISO code, e.g. US")
    sale.add_argument("--product", default="", help="product name to show")
    sale.add_argument("--app", default="", help="app name to show instead, as with several RevenueCat projects")
    sale.set_defaults(func=cmd_sale)

    sound = sub.add_parser("sound", help="play the sale sounds")
    sound.add_argument("which", nargs="?", default="both", choices=["computer", "mac", "buzzer", "both"])
    sound.add_argument("--pattern", choices=sorted(BUZZER_PATTERNS))
    sound.set_defaults(func=cmd_sound)

    preview = sub.add_parser("preview", help="write preview images to preview/")
    preview.add_argument("--theme", choices=theme_names())
    preview.set_defaults(func=cmd_preview)

    sub.add_parser("discover", help="list Pixoo 64 devices on this network").set_defaults(func=cmd_discover)
    sub.add_parser("restore", help="switch the Pixoo back to its own faces").set_defaults(func=cmd_restore)

    service = sub.add_parser("service", help="install or manage the background service (macOS, Linux)")
    service.add_argument("action", choices=["install", "restart", "uninstall", "status", "logs"])
    service.add_argument("run_args", nargs="*", help="extra arguments for `run`, e.g. --mock")
    service.set_defaults(func=cmd_service)

    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    try:
        args.func(Config.load(args.env), args)
    except PixooError as e:
        sys.exit(f"Pixoo error: {e}")


if __name__ == "__main__":
    main()
