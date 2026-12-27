"""The Linux background service (Raspberry Pi OS, Debian, Ubuntu, Fedora...): a per-user systemd unit."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "pixoocat.service"
UNIT = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / NAME


def available():
    return sys.platform.startswith("linux") and shutil.which("systemctl") is not None


def _path(value):
    """A path as a whole setting: only % is special there."""
    return str(value).replace("%", "%%")


def _word(value):
    """One word of an ExecStart line: quoted, with systemd's special characters escaped."""
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return f'"{escaped}"'


def unit_text(python, root, log, run_args=()):
    command = " ".join(_word(word) for word in (python, "-m", "pixoocat", "run", *run_args))
    return f"""[Unit]
Description=pixoocat, a RevenueCat watchface for the Pixoo 64
StartLimitIntervalSec=0

[Service]
ExecStart={command}
WorkingDirectory={_path(root)}
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=30
StandardOutput=append:{_path(log)}
StandardError=append:{_path(log)}

[Install]
WantedBy=default.target
"""


def _systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def _lingers():
    """True if this user's services start at boot and keep running after logout."""
    try:
        result = subprocess.run(["loginctl", "show-user", str(os.getuid()), "--property=Linger"],
                                capture_output=True, text=True)
    except OSError:
        return False
    return "Linger=yes" in result.stdout


def install(root, log, run_args=()):
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    UNIT.write_text(unit_text(sys.executable, root, log, run_args), encoding="utf-8")
    for args in (("daemon-reload",), ("enable", NAME), ("restart", NAME)):
        result = _systemctl(*args)
        if result.returncode:
            sys.exit(f"systemctl --user {args[0]} failed: {result.stderr.strip()}")
    print(f"Installed and started. It restarts if it crashes.\nLog: {log}")
    if not _lingers():
        print("It stops when you log out and starts when you log in. To keep it running from boot on:\n"
              "  sudo loginctl enable-linger $USER")


def restart():
    if not UNIT.exists():
        sys.exit("The service is not installed. Run: python3 -m pixoocat service install")
    result = _systemctl("restart", NAME)
    if result.returncode:
        sys.exit(f"systemctl --user restart failed: {result.stderr.strip()}")
    print("Restarted. Changes in .env are now in effect.")


def uninstall():
    if UNIT.exists():
        result = _systemctl("disable", "--now", NAME)
        if result.returncode:
            sys.exit(f"systemctl --user disable failed: {result.stderr.strip()}")
        UNIT.unlink()
        _systemctl("daemon-reload")
    print("Service stopped and removed.")


def status():
    if not UNIT.exists():
        print("Not installed.")
        return
    result = _systemctl("show", NAME, "--property=ActiveState,SubState,MainPID,ExecMainStatus")
    print((result.stdout or result.stderr).strip())
