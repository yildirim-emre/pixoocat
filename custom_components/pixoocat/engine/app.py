"""The long-running service: polls RevenueCat, keeps the Pixoo face fresh, celebrates sales."""

from __future__ import annotations

import hmac
import json
import logging
import queue
import random
import subprocess
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from urllib.parse import parse_qs, urlparse

from .config import ROOT
from .face import Sale, Stats, background_key, face_texts, render_animated, render_face, render_minute, render_sale
from .pixoo import PixooError
from .revenuecat import RevenueCatError
from .sound import play_buzzer, player_command, write_jingle

log = logging.getLogger("pixoocat")

OVERVIEW_EVERY = 300        # seconds between refreshes of 28-day revenue and active users
STALE_AFTER = 900           # seconds without a successful poll before the red dot shows
TEXT_GAP = 0.3              # seconds between two lines of Pixoo-drawn text
FALLBACK_AFTER = 90         # webhook mode: seconds to wait for an event before celebrating a rise in TODAY anyway
CREDIT_TTL = 900            # webhook mode: seconds a webhook sale can explain any later rise in TODAY
LATE_CREDIT_TTL = 12 * 3600  # ...and seconds it can still explain a rise of its own amount: a renewal
                             # reaches RevenueCat's revenue figure about 8 hours after its webhook
PAID_EVENTS = {"INITIAL_PURCHASE": "NEW SALE!", "NON_RENEWING_PURCHASE": "NEW SALE!", "RENEWAL": "RENEWAL!"}
STATE_FILE = ROOT / "state.json"
DAY_FILE = ROOT / "day.json"   # TODAY_FROM=local: the revenue figure noted at the last local midnight
BASELINE_MAX_AGE = 600      # seconds before local midnight that a poll may be and still give that figure
LABELS_RETRY = 600          # seconds before asking RevenueCat again for the apps of each project
EARLIER_EVERY = 600         # seconds between re-reads of the finished UTC day that today began in
JINGLE = ROOT / "sounds" / "sale.wav"


class MockSource:
    """Stands in for RevenueCat so the face and the celebration can be tried without an API key."""

    def __init__(self, sales=False):
        self.sales = sales
        self.today, self.mrr, self.rev28, self.subs, self.trials, self.users = 84.93, 2140.0, 6312.4, 431, 18, 2750

    def overview(self):
        return {"mrr": self.mrr, "revenue": self.rev28, "active_subscriptions": self.subs,
                "active_trials": self.trials, "active_users": self.users}

    def revenue(self, start, end):
        if end != datetime.now(timezone.utc).strftime("%Y-%m-%d"):
            return 0.0                                      # a finished day: the mock has no history
        if self.sales and random.random() < 0.08:
            price = random.choice([2.99, 4.99, 9.99, 29.99, 49.99])
            self.today += price
            self.rev28 += price
            self.subs += 1
        return round(self.today, 2)


def sale_from_event(event, sandbox_ok=False):
    """Turn a RevenueCat webhook event into a Sale, or None if it is not worth a celebration."""
    if event.get("environment") != "PRODUCTION" and not sandbox_ok:
        return None
    kind = event.get("type")
    product = str(event.get("product_id") or "").split(":")[0].split(".")[-1]
    product = product.replace("_", " ").replace("-", " ").upper()[:16]
    country = str(event.get("country_code") or "").upper()[:2]
    price = event.get("price") or 0          # RevenueCat reports `price` in USD
    if kind in PAID_EVENTS and price > 0:
        title = "CONVERTED!" if event.get("is_trial_conversion") else PAID_EVENTS[kind]
        return Sale(amount=float(price), title=title, product=product, country=country, currency="USD")
    if kind == "INITIAL_PURCHASE" and event.get("period_type") == "TRIAL":
        return Sale(amount=None, title="NEW TRIAL!", product=product, country=country)
    return None


def _token(value):
    """The secret part of an Authorization value, without an optional "Bearer " prefix."""
    value = (value or "").strip()
    return value[7:].strip() if value.lower().startswith("bearer ") else value


class App:
    def __init__(self, cfg, pixoo, source, folder=None, tz=None):
        """`folder`: where the last sale and the day's figure are kept (default: the project folder).
        `tz`: the time zone of the clock and of TODAY (default: this computer's)."""
        self.cfg, self.pixoo, self.source, self.tz = cfg, pixoo, source, tz
        self.state_file = folder / "state.json" if folder else STATE_FILE
        self.day_file = folder / "day.json" if folder else DAY_FILE
        self.stats = Stats(currency=cfg.currency)
        self.last_sale = self._load_last_sale()
        self.lock = threading.Lock()
        self.sales = queue.Queue()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.first_poll = threading.Event()
        self.refresh_now = threading.Event()
        self._seen_events = []
        self._day = None
        self._last_ok = time.time()
        self._last_overview = 0.0
        self._background = None             # TRANSPORT=animated: key of the picture on screen
        self._background_at = 0.0
        self._texts = {}                    # slot -> TextLine the Pixoo is showing
        self._gains = []                    # [seen at, still unexplained, explained]: rises in TODAY
        self._credits = []                  # [seen at, unused, amount]: sales the webhook reported
        self._app_labels = None             # RevenueCat app id -> app name, with several projects
        self._labels_at = 0.0
        self._baseline = self._load_baseline()  # {"local_day", "utc_day", "values"}: see today_total
        self._last_poll = None              # (time, UTC day, {project: revenue}) of the last good poll
        self._earlier = None                # (time, UTC day, {project: revenue}): the finished day today began in
        self.poller = None                  # the thread that asks RevenueCat, once run() has started

    def local_now(self):
        """The local time to show, without a time zone attached."""
        return datetime.now(self.tz).replace(tzinfo=None)

    def _aware_now(self):
        return datetime.now(self.tz) if self.tz else datetime.now().astimezone()

    def _midnight(self, now):
        """Local midnight of the day `now` is in, with its own UTC offset (clocks may change that day)."""
        midnight = datetime(now.year, now.month, now.day, tzinfo=self.tz)
        return midnight if self.tz else midnight.astimezone()

    # ---- RevenueCat polling ---------------------------------------------------------------

    def poll_once(self, now=None):
        now = now or self._aware_now()
        self._load_app_labels()
        utc_day = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
        parts = self._revenue_parts(utc_day, utc_day)
        today, day = self.today_total(now, utc_day, parts)
        self._last_poll = (now.timestamp(), utc_day, parts)
        overview = None
        if time.time() - self._last_overview >= OVERVIEW_EVERY or self.refresh_now.is_set():
            self.refresh_now.clear()
            overview = self.source.overview()
            self._last_overview = time.time()

        with self.lock:
            previous = self.stats.today
            if self._day is not None and self._day != day:
                previous = 0.0                              # a new day started
            gained = None if previous is None or self._day is None else round(today - previous, 2)
            self._day = day
            self.stats.today = today
            if overview:
                self.stats.mrr = overview.get("mrr")
                self.stats.rev28 = overview.get("revenue")
                self.stats.subs = overview.get("active_subscriptions")
                self.stats.trials = overview.get("active_trials")
                self.stats.users = overview.get("active_users")
            self.stats.stale = False
        self._last_ok = time.time()

        if gained and gained >= 0.01 and self.cfg.sale_source == "poll":
            log.info("sale detected: +%.2f %s (today %.2f)", gained, self.cfg.currency, today)
            self.sales.put(Sale(amount=gained, currency=self.cfg.currency))
            self.refresh_now.set()                          # MRR and counts just changed too
        elif gained and gained >= 0.01 and self.cfg.sale_source == "webhook" and self.cfg.sale_fallback:
            with self.lock:
                self._gains.append([time.time(), gained, 0.0])
        for amount in self.unexplained_gains():
            log.info("sale without a webhook event: +%.2f %s (today %.2f)", amount, self.cfg.currency, today)
            self.sales.put(Sale(amount=amount, currency=self.cfg.currency))
            self.refresh_now.set()
        self.wake.set()

    def _load_app_labels(self):
        """With several projects, learn which app belongs to which, so a sale can say where it came from."""
        lookup = getattr(self.source, "app_labels", None)
        if self._app_labels is not None or not lookup or time.time() - self._labels_at < LABELS_RETRY:
            return
        self._labels_at = time.time()
        try:
            self._app_labels = lookup()
        except RevenueCatError as e:
            log.warning("sales will not name their app yet: %s", e)
            return
        if self._app_labels:
            log.info("apps: %s", ", ".join(sorted(set(self._app_labels.values()))))

    def _revenue_parts(self, start, end):
        """{project id: revenue}. A source that is not split into projects reports one part."""
        parts = getattr(self.source, "revenue_parts", None)
        return parts(start, end) if parts else {"": self.source.revenue(start, end)}

    def today_total(self, now, utc_day, parts):
        """(TODAY, a key for the day it covers). `parts` is each project's revenue of the UTC day so far.

        RevenueCat only reports whole UTC days. With TODAY_FROM=local each project's figure of the
        UTC day in progress is noted at local midnight (its baseline), and TODAY is everything
        since: that UTC day minus the baseline, plus the next UTC day once it has begun. The
        baselines come from the last poll before midnight and are saved, so a restart keeps them.
        A project without one (no poll shortly before midnight, or its key was added during the
        day) counts with its UTC day's figure until the next local midnight.
        """
        current = round(sum(parts.values()), 2)
        if self.cfg.today_from != "local":
            return current, "utc:" + utc_day
        local_day = now.strftime("%Y-%m-%d")
        midnight = self._midnight(now)
        start = midnight.astimezone(timezone.utc)
        start_day = start.strftime("%Y-%m-%d")
        base = self._baseline
        if not base or base.get("local_day") != local_day or base.get("utc_day") != start_day:
            values, last = {}, self._last_poll
            if (start.hour, start.minute, start.second) == (0, 0, 0):
                values = {project: 0.0 for project in parts}        # local midnight is UTC midnight
            elif last and last[1] == start_day and 0 < midnight.timestamp() - last[0] <= BASELINE_MAX_AGE:
                values = dict(last[2])
            base = self._baseline = {"local_day": local_day, "utc_day": start_day, "values": values}
            self._save_baseline()
            if values:
                log.info("local day %s starts at %.2f of UTC day %s", local_day, sum(values.values()), start_day)
            else:
                log.info("no revenue figure from local midnight: TODAY counts from 00:00 UTC until the next one")
        values = base.get("values") if isinstance(base.get("values"), dict) else {}
        known = {project for project in parts if isinstance(values.get(project), (int, float))}
        if not known:
            return current, "utc:" + utc_day
        earlier = {}
        if start_day != utc_day:                            # today began in a UTC day that has finished
            cached = self._earlier
            if not cached or cached[1] != start_day or now.timestamp() - cached[0] >= EARLIER_EVERY:
                until = (now.astimezone(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
                cached = self._earlier = (now.timestamp(), start_day, self._revenue_parts(start_day, until))
            earlier = cached[2]
        total = 0.0
        for project, value in parts.items():
            if project in known:
                total += earlier.get(project, 0.0) - values[project] + value
            else:
                total += value                              # no baseline: this project's UTC day
        return round(max(total, 0.0), 2), "local:" + local_day      # refunds can push a day below zero

    def _load_baseline(self):
        try:
            data = json.loads(self.day_file.read_text())
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def _save_baseline(self):
        try:
            self.day_file.write_text(json.dumps(self._baseline))
        except OSError as e:
            log.warning("could not save %s: %s", self.day_file.name, e)

    def unexplained_gains(self, now=None):
        """Webhook mode: rises in TODAY that no webhook sale accounted for within FALLBACK_AFTER.

        A webhook sale may arrive before or after RevenueCat's revenue figure moves, so each one
        is kept as a credit and each rise waits FALLBACK_AFTER for a credit. For CREDIT_TTL a
        credit explains any rise, in part or in full. After that, until LATE_CREDIT_TTL, it only
        explains a rise of its own amount: renewals are celebrated from the webhook but reach the
        revenue figure hours later, and without this they would be celebrated a second time.
        Amounts need not match to the cent (exchange rates): a leftover under 5% counts as explained.
        """
        now = now or time.time()
        late = []
        with self.lock:
            self._credits = [c for c in self._credits
                             if now - c[0] < LATE_CREDIT_TTL and c[1] >= 0.05 * c[2]]
            for gain in self._gains:
                old = [c for c in self._credits if now - c[0] >= CREDIT_TTL]
                self._settle_late(gain, old)
                for credit in self._credits:
                    if now - credit[0] < CREDIT_TTL:
                        take = min(credit[1], gain[1])
                        credit[1] -= take
                        gain[1] -= take
                        gain[2] += take
                self._settle_late(gain, old)
            waiting = []
            for gain in self._gains:
                seen, left, explained = gain
                if left < max(0.10, 0.05 * explained):
                    continue                                # explained by the webhook
                if now - seen >= FALLBACK_AFTER:
                    late.append(round(left, 2))
                else:
                    waiting.append(gain)
            self._gains = waiting
        return late

    @staticmethod
    def _settle_late(gain, old):
        """Explain what is left of a rise with up to three older credits that add up to it."""
        left = gain[1]
        if left < 0.10:
            return
        unused = [c for c in old if c[1] >= 0.01]
        for size in (1, 2, 3):
            for group in combinations(unused, size):
                total = sum(c[1] for c in group)
                if abs(total - left) < max(0.10, 0.05 * total):
                    for credit in group:
                        credit[1] = 0.0
                    gain[1] = 0.0
                    gain[2] += left
                    return

    def _poll_loop(self):
        while not self.stop.is_set():
            try:
                self.poll_once()
            except RevenueCatError as e:
                log.warning("RevenueCat: %s", e)
                if time.time() - self._last_ok > STALE_AFTER and not self.stats.stale:
                    with self.lock:
                        self.stats.stale = True
                    self.wake.set()
            except Exception:
                log.exception("poll failed")
            self.first_poll.set()
            self.stop.wait(self.cfg.poll_seconds)

    # ---- local HTTP: RevenueCat webhook, test trigger, health -----------------------------

    def handle_webhook(self, payload):
        event = payload.get("event") or {}
        if event.get("id") in self._seen_events:
            return "duplicate"
        self._seen_events = (self._seen_events + [event.get("id")])[-500:]
        sale = sale_from_event(event, self.cfg.sandbox_sales)
        label = (self._app_labels or {}).get(event.get("app_id"), "")
        if sale and label:
            sale = replace(sale, app=label)
        log.info("webhook %s %s %s %s %s-> %s", event.get("type"), event.get("environment"),
                 event.get("product_id"), event.get("country_code"), f"[{label}] " if label else "",
                 "celebrate" if sale else "ignored")
        if sale and self._app_labels and not label:
            log.info("that sale's app id (%s) is in none of your RevenueCat projects", event.get("app_id"))
        if sale and self.cfg.sale_source == "webhook":
            if sale.amount:
                with self.lock:
                    self._credits.append([time.time(), sale.amount, sale.amount])
            self.sales.put(sale)
            self.refresh_now.set()
        return "ok"

    def _listen_host(self):
        """HTTP_HOST, but only this machine while WEBHOOK_AUTH is empty: /health shows revenue."""
        host = self.cfg.http_host
        if self.cfg.webhook_auth or host == "localhost" or host.startswith("127."):
            return host
        log.warning("HTTP_HOST=%s needs WEBHOOK_AUTH: listening on 127.0.0.1 only", host)
        return "127.0.0.1"

    def _serve(self):
        app = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _authorized(self):
                secret = app.cfg.webhook_auth
                if not secret:
                    return True
                # Compare the token itself, so "Bearer x" and plain "x" both match either way.
                given = self.headers.get("Authorization", "")
                return hmac.compare_digest(_token(given).encode(), _token(secret).encode())

            def _log_rejected(self, path):
                given = self.headers.get("Authorization")
                problem = "no Authorization header" if not given else \
                    f"Authorization header does not match ({len(_token(given))} characters, " \
                    f"expected {len(_token(app.cfg.webhook_auth))})"
                log.warning("rejected POST %s: %s (from %s, %s)", path, problem,
                            self.headers.get("X-Forwarded-For", self.client_address[0]),
                            (self.headers.get("User-Agent") or "no user agent")[:40])

            def do_GET(self):
                if urlparse(self.path).path == "/health" and self._authorized():
                    with app.lock:
                        s = app.stats
                        return self._reply(200, {"today": s.today, "mrr": s.mrr, "rev28": s.rev28,
                                                 "subs": s.subs, "trials": s.trials, "users": s.users, "stale": s.stale})
                self._reply(404, {"error": "not found"})

            def do_POST(self):
                url = urlparse(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(min(length, 1 << 20))
                if not self._authorized():
                    self._log_rejected(url.path)
                    return self._reply(401, {"error": "unauthorized"})
                if url.path == "/test-sale":
                    q = {k: v[0] for k, v in parse_qs(url.query).items()}
                    amount = float(q.get("amount", "9.99"))
                    app.sales.put(Sale(amount=amount, country=q.get("country", "").upper()[:2],
                                       product=q.get("product", "").upper()[:16],
                                       app=q.get("app", "").upper()[:16],
                                       currency=app.cfg.currency))
                    app.wake.set()
                    return self._reply(200, {"queued": amount})
                if url.path == "/webhook/revenuecat":
                    if not app.cfg.webhook_auth:
                        return self._reply(403, {"error": "set WEBHOOK_AUTH in .env to enable the webhook"})
                    try:
                        result = app.handle_webhook(json.loads(body or b"{}"))
                    except ValueError:
                        return self._reply(400, {"error": "invalid JSON"})
                    app.wake.set()
                    return self._reply(200, {"result": result})
                self._reply(404, {"error": "not found"})

            def log_message(self, fmt, *args):
                log.debug("http %s", fmt % args)

        host = self._listen_host()
        server = ThreadingHTTPServer((host, self.cfg.http_port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        log.info("listening on http://%s:%d", host, server.server_address[1])
        return server

    # ---- display --------------------------------------------------------------------------

    def snapshot(self):
        with self.lock:
            return Stats(**vars(self.stats))

    def show_face(self, now=None, stats=None):
        """TRANSPORT=frames: upload a short looping animation for this minute's stats page."""
        now, stats = now or self.local_now(), stats or self.snapshot()
        frames, ms = render_face(now, stats, self.cfg.hour24, self.cfg.theme_at(now.hour), self._page_sale(), now.minute)
        self.pixoo.push(frames, ms)

    def still_frame(self, now=None):
        """TRANSPORT=still: the still picture for this minute."""
        now = now or self.local_now()
        return render_minute(now, self.snapshot(), self.cfg.hour24, self.cfg.theme_at(now.hour), self._page_sale(),
                             self.cfg.is_quiet(now.hour))

    def show_animated(self, now=None, stats=None):
        """TRANSPORT=animated: upload the looping cat only when it has to change, then update the
        lines of text the Pixoo draws on top (clock and numbers), sending only those that differ."""
        now, stats = now or self.local_now(), stats or self.snapshot()
        cfg = self.cfg
        asleep = cfg.is_quiet(now.hour)
        theme = cfg.theme_at(now.hour)
        key = background_key(now, stats, theme, asleep)
        overdue = cfg.refresh_minutes > 0 and time.time() - self._background_at >= cfg.refresh_minutes * 60
        if key != self._background or overdue:
            frames, ms = render_animated(now, stats, theme, asleep)
            self.pixoo.push(frames, ms)             # always an animation: see Pixoo.push
            log.info("sent the %s cat (%d frames)", "sleeping" if asleep else "looping", len(frames))
            self._background, self._background_at, self._texts = key, time.time(), {}
        for line in face_texts(now, stats, cfg.hour24, cfg.clock_font, cfg.value_font):
            if self._texts.get(line.slot) != line:
                self.pixoo.text(line.slot, line.text, line.x, line.y, line.width, line.font, line.color, line.align)
                self._texts[line.slot] = line
                self.stop.wait(TEXT_GAP)

    def forget_screen(self):
        """What is on the Pixoo is no longer known (a celebration ran, or a request failed)."""
        self._background, self._texts = None, {}

    def _page_sale(self):
        """The last sale, if the face should give it a page of its own."""
        return self.last_sale if self.cfg.last_sale_page else None

    def play_sound(self):
        cfg = self.cfg
        if cfg.sound == "off" or cfg.is_quiet(self.local_now().hour):
            return
        if cfg.sound in ("computer", "mac", "both"):
            try:
                sound = cfg.mac_sound
                if not sound:
                    if not JINGLE.exists():
                        JINGLE.parent.mkdir(exist_ok=True)
                        write_jingle(JINGLE)
                    sound = str(JINGLE)
                command = player_command(sound)
                if command:
                    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    log.warning("sound: no player found for %s (SOUND=buzzer uses only the Pixoo)", sound)
            except OSError as e:
                log.warning("sound: %s", e)
        if cfg.sound in ("buzzer", "both"):
            def buzz():
                try:
                    play_buzzer(self.pixoo, cfg.buzzer_pattern)
                except PixooError as e:
                    log.warning("buzzer: %s", e)
            threading.Thread(target=buzz, daemon=True).start()

    def celebrate(self, sale):
        log.info("celebrating: %s %s %s %s", sale.title, sale.amount if sale.amount is not None else "",
                 sale.product, sale.country)
        if sale.amount is not None:
            self.last_sale = sale
            self._save_last_sale()
        self.play_sound()
        frames, _ = render_sale(sale)
        if self.cfg.transport == "frames":
            self.pixoo.push(frames, 150)                    # smooth, after about 11 s of loading
        else:
            self.pixoo.push([frames[0], frames[3]], 450)    # the cat hops; up in about 3 s
        self.stop.wait(self.cfg.celebrate_seconds)

    def _load_last_sale(self):
        try:
            return Sale(**json.loads(self.state_file.read_text())["last_sale"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _save_last_sale(self):
        try:
            self.state_file.write_text(json.dumps({"last_sale": vars(self.last_sale)}))
        except OSError as e:
            log.warning("could not save state: %s", e)

    def run(self):
        self._serve()
        if not (self.poller and self.poller.is_alive()):
            self.poller = threading.Thread(target=self._poll_loop, daemon=True)
            self.poller.start()
        self.first_poll.wait(15)            # start with real numbers instead of dashes
        mode = self.cfg.transport if self.cfg.transport in ("frames", "animated") else "still"
        shown, logged = None, None
        while not self.stop.is_set():
            try:
                sale = self.sales.get_nowait()
            except queue.Empty:
                sale = None
            try:
                if sale:
                    self.celebrate(sale)
                    shown = None
                    self.forget_screen()
                    continue
                now, stats = self.local_now(), self.snapshot()
                if mode == "animated":
                    self.show_animated(now, stats)
                elif mode == "still":
                    frame = self.still_frame(now)
                    if shown != bytes(frame.px):            # only send when the picture changed
                        self.pixoo.show_frame(frame)
                        shown = bytes(frame.px)
                else:
                    key = (stats.key(), now.date(), now.strftime("%H%M"), self.last_sale.at if self.last_sale else None)
                    if key != shown:
                        self.show_face(now, stats)
                        shown = key
                if stats.key() != logged:
                    logged = stats.key()
                    log.info("showing: today=%s 28d=%s users=%s (mrr=%s subs=%s trials=%s)",
                             stats.today, stats.rev28, stats.users, stats.mrr, stats.subs, stats.trials)
            except PixooError as e:
                log.warning("Pixoo: %s (retrying in 20 s)", e)
                shown = None
                self.forget_screen()
                self.stop.wait(20)
                continue
            # Sleep until the next minute; a sale or new numbers wake it early.
            self.wake.wait(max(0.2, 60 - time.time() % 60 + 0.05))
            self.wake.clear()
