"""Tests for the parts that are easy to break: sale matching, the local day, webhooks, settings."""

import json
import logging
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from pixoocat import app as app_module
from pixoocat.app import CREDIT_TTL, FALLBACK_AFTER, LATE_CREDIT_TTL, App, sale_from_event
from pixoocat.config import ROOT, Config
from pixoocat.revenuecat import short_name

HOUR = 3600


class FakeSource:
    """RevenueCat with one project, whose revenue per UTC day is set by the test."""

    def __init__(self, days=None):
        self.days = days or {}

    def revenue_parts(self, start, end):
        return {"p": sum(v for day, v in self.days.items() if start <= day <= end)}

    def overview(self):
        return {}


class AppTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name in ("STATE_FILE", "DAY_FILE"):         # never touch the real files
            patch = mock.patch.object(app_module, name, Path(folder.name) / f"{name}.json")
            patch.start()
            self.addCleanup(patch.stop)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def app(self, source=None, **settings):
        return App(Config(**settings), None, source or FakeSource())


class SaleMatching(AppTest):
    """Webhook mode: a rise in TODAY is celebrated only if no webhook sale explains it."""

    def leftover(self, gains, credits):
        now = time.time()
        app = self.app(sale_source="webhook")
        app._gains = [[now - age, amount, 0.0] for age, amount in gains]
        app._credits = [[now - age, amount, amount] for age, amount in credits]
        return app.unexplained_gains(now), app

    def test_rise_without_webhook_is_celebrated(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 9.99)], [])[0], [9.99])

    def test_recent_rise_waits_for_its_webhook(self):
        late, app = self.leftover([(FALLBACK_AFTER - 30, 9.99)], [])
        self.assertEqual(late, [])
        self.assertEqual(len(app._gains), 1)

    def test_webhook_sale_is_not_celebrated_twice(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 9.99)], [(60, 9.99)])[0], [])

    def test_small_exchange_rate_difference_still_matches(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 10.20)], [(60, 9.99)])[0], [])

    def test_one_rise_can_be_two_webhook_sales(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 14.98)], [(60, 9.99), (50, 4.99)])[0], [])

    def test_only_the_unexplained_part_is_celebrated(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 14.98)], [(60, 9.99)])[0], [4.99])

    def test_renewal_that_reaches_revenue_hours_later(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 9.99)], [(8 * HOUR, 9.99)])[0], [])

    def test_old_webhook_sale_explains_only_its_own_amount(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 4.99)], [(CREDIT_TTL + 1, 9.99)])[0], [4.99])

    def test_webhook_sale_is_forgotten_eventually(self):
        self.assertEqual(self.leftover([(FALLBACK_AFTER + 1, 9.99)], [(LATE_CREDIT_TTL + 1, 9.99)])[0], [9.99])


class Polling(AppTest):
    def test_only_a_rise_after_the_first_poll_is_a_sale(self):
        source = FakeSource({"2026-03-10": 20.0})
        app = self.app(source, today_from="utc")
        now = datetime(2026, 3, 10, 12, tzinfo=timezone.utc)
        app.poll_once(now)
        self.assertTrue(app.sales.empty())
        source.days["2026-03-10"] = 24.99
        app.poll_once(now)
        self.assertEqual(app.sales.get_nowait().amount, 4.99)
        source.days["2026-03-10"] = 10.0                # a refund
        app.poll_once(now)
        self.assertTrue(app.sales.empty())


@unittest.skipUnless(hasattr(time, "tzset"), "needs time.tzset")
class LocalDay(AppTest):
    """TODAY_FROM=local in Tokyo, where local midnight is 15:00 UTC."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(os.environ, {"TZ": "Asia/Tokyo"})
        patch.start()
        time.tzset()
        self.addCleanup(time.tzset)                     # runs after the variable is put back
        self.addCleanup(patch.stop)
        self.source = FakeSource({"2026-03-09": 40.0})

    def today(self, app, day, hour, minute=0):
        now = datetime(2026, 3, day, hour, minute).astimezone()
        utc_day = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
        parts = self.source.revenue_parts(utc_day, utc_day)
        total = app.today_total(now, utc_day, parts)[0]
        app._last_poll = (now.timestamp(), utc_day, parts)
        return total

    def test_counts_from_local_midnight_across_the_utc_day_change(self):
        app = self.app(self.source)
        self.today(app, 9, 23, 59)
        self.assertEqual(self.today(app, 10, 0, 1), 0)
        self.source.days["2026-03-09"] = 55.0
        self.assertEqual(self.today(app, 10, 8), 15.0)
        self.source.days["2026-03-10"] = 5.0            # 10:00 in Tokyo is the next UTC day
        self.assertEqual(self.today(app, 10, 10), 20.0)

    def test_restart_keeps_the_day(self):
        app = self.app(self.source)
        self.today(app, 9, 23, 59)
        self.today(app, 10, 0, 1)
        self.source.days["2026-03-09"] = 55.0
        self.assertEqual(self.today(self.app(self.source), 10, 8), 15.0)

    def test_without_a_poll_before_midnight_the_utc_day_is_shown(self):
        self.assertEqual(self.today(self.app(self.source), 10, 8), 40.0)

    def test_utc_setting_ignores_local_midnight(self):
        app = self.app(self.source, today_from="utc")
        self.today(app, 9, 23, 59)
        self.assertEqual(self.today(app, 10, 0, 1), 40.0)


class OwnTimeZone(AppTest):
    """A time zone and folder given to App, as the Home Assistant integration does, win over the computer's."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.tz = Path(folder.name), ZoneInfo("Asia/Tokyo")
        self.source = FakeSource({"2026-03-09": 40.0})

    def test_the_day_starts_at_midnight_there(self):
        app = App(Config(), None, self.source, self.folder, self.tz)
        for day, hour, minute, more, expected in [(9, 23, 59, 0, None), (10, 0, 1, 0, 0.0), (10, 8, 0, 15.0, 15.0)]:
            self.source.days["2026-03-09"] += more
            app.poll_once(datetime(2026, 3, day, hour, minute, tzinfo=self.tz))
            if expected is not None:
                self.assertEqual(app.stats.today, expected)
        self.assertEqual(json.loads((self.folder / "day.json").read_text())["local_day"], "2026-03-10")

    def test_the_clock_shows_the_time_there(self):
        app = App(Config(), None, self.source, self.folder, self.tz)
        expected = datetime.now(timezone.utc).astimezone(self.tz).replace(tzinfo=None)
        self.assertLess(abs((app.local_now() - expected).total_seconds()), 5)

    def test_midnight_on_the_day_the_clocks_change(self):
        app = App(Config(), None, self.source, self.folder, ZoneInfo("Europe/Berlin"))
        noon = datetime(2026, 3, 29, 12, tzinfo=ZoneInfo("Europe/Berlin"))
        self.assertEqual(app._midnight(noon).astimezone(timezone.utc).hour, 23)


class WebhookEvents(unittest.TestCase):
    def event(self, **changes):
        return {"type": "INITIAL_PURCHASE", "environment": "PRODUCTION", "price": 9.99, "country_code": "de",
                "product_id": "com.example.pro_yearly", **changes}

    def test_purchase(self):
        sale = sale_from_event(self.event())
        self.assertEqual((sale.amount, sale.title, sale.product, sale.country),
                         (9.99, "NEW SALE!", "PRO YEARLY", "DE"))

    def test_trial_start_and_conversion(self):
        trial = sale_from_event(self.event(price=0, period_type="TRIAL"))
        self.assertEqual((trial.amount, trial.title), (None, "NEW TRIAL!"))
        paid = sale_from_event(self.event(type="RENEWAL", is_trial_conversion=True))
        self.assertEqual(paid.title, "CONVERTED!")

    def test_ignored_events(self):
        self.assertIsNone(sale_from_event(self.event(type="CANCELLATION")))
        self.assertIsNone(sale_from_event(self.event(environment="SANDBOX")))
        self.assertIsNotNone(sale_from_event(self.event(environment="SANDBOX"), sandbox_ok=True))


class HttpServer(AppTest):
    def serve(self, **settings):
        app = self.app(http_port=0, sale_source="webhook", **settings)
        server = app._serve()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return app, f"http://127.0.0.1:{server.server_address[1]}"

    def status(self, url, body=None, auth=None):
        req = urllib.request.Request(url, data=body, headers={"Authorization": auth} if auth else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code

    def test_secret_is_required_on_every_route(self):
        _, url = self.serve(webhook_auth="example")
        self.assertEqual(self.status(url + "/health"), 404)     # does not reveal that it exists
        self.assertEqual(self.status(url + "/health", auth="example"), 200)
        self.assertEqual(self.status(url + "/test-sale", b""), 401)
        self.assertEqual(self.status(url + "/webhook/revenuecat", b"{}", "wrong"), 401)

    def test_webhook_sale_is_queued_once(self):
        app, url = self.serve(webhook_auth="example")
        body = json.dumps({"event": {"id": "1", "type": "RENEWAL", "environment": "PRODUCTION", "price": 4.99}}).encode()
        for auth in ("example", "Bearer example"):              # the same event, delivered twice
            self.assertEqual(self.status(url + "/webhook/revenuecat", body, auth), 200)
        self.assertEqual(app.sales.qsize(), 1)

    def test_webhook_is_off_without_a_secret(self):
        _, url = self.serve()
        self.assertEqual(self.status(url + "/webhook/revenuecat", b"{}"), 403)

    def test_network_access_needs_a_secret(self):
        self.assertEqual(self.app(http_host="0.0.0.0")._listen_host(), "127.0.0.1")
        self.assertEqual(self.app(http_host="0.0.0.0", webhook_auth="example")._listen_host(), "0.0.0.0")
        self.assertEqual(self.app(http_host="localhost")._listen_host(), "localhost")


class Settings(unittest.TestCase):
    def test_example_file_matches_the_defaults(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(Config.load(ROOT / ".env.example"), Config())

    def test_quiet_hours_across_midnight(self):
        cfg = Config(quiet_hours="23-8", theme="grape", night_theme="night")
        self.assertEqual([cfg.is_quiet(h) for h in (22, 23, 3, 8)], [False, True, True, False])
        self.assertEqual((cfg.theme_at(3), cfg.theme_at(12)), ("night", "grape"))

    def test_short_name(self):
        self.assertEqual(short_name("Tidepool: Surf Forecast"), "TIDEPOOL")


class Defaults(unittest.TestCase):
    def test_the_example_settings_are_the_defaults(self):
        with mock.patch.dict("os.environ", clear=True):
            example = Config.load(Path(__file__).resolve().parent.parent / ".env.example")
        self.assertEqual(example, Config())
        self.assertEqual((example.theme, example.transport), ("grape", "animated"))


if __name__ == "__main__":
    unittest.main()
