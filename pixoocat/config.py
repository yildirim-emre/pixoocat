"""Settings come from a .env file next to the project, overridden by real environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env(path):
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.split(" #", 1)[0].strip().strip("'\"")
            values[key.strip()] = value
    return values


@dataclass
class Config:
    pixoo_host: str = ""            # blank: find it with Divoom's LAN discovery
    pixoo_port: int = 0             # 0: pick from the hardware version
    rc_api_key: str = ""            # one v2 secret key per RevenueCat project, separated by commas
    rc_project_id: str = ""         # blank, or one project id per key in the same order
    rc_names: str = ""              # blank, or one short name per key: shown on the sale screen
    currency: str = "USD"
    poll_seconds: int = 30
    theme: str = "grape"            # dark | ocean | sunset | grape (purple) | forest | night | sky
    night_theme: str = ""           # the theme during QUIET_HOURS, while the cat sleeps; blank: same as THEME
    hour24: bool = True
    last_sale_page: bool = False    # alternate each minute with a page showing the last sale and its flag
    transport: str = "animated"     # still: one still picture a minute (short loading blink)
                                    # frames: a 4-frame looping animation a minute (about 6 s loading)
                                    # animated: a looping cat sent once; the Pixoo draws the clock and
                                    #           the numbers as text on top (no loading each minute)
    clock_font: int = 2             # animated: the Pixoo's own font (0-7) for the clock
    value_font: int = 2             # animated: the Pixoo's own font (0-7) for the numbers
    refresh_minutes: int = 60       # animated: re-send the cat this often, in case the Pixoo
                                    #           restarted or was switched to another face; 0: never
    today_from: str = "local"       # local | utc: TODAY counts from local midnight, or from 00:00 UTC
    sale_source: str = "poll"       # poll | webhook
    sale_fallback: bool = True      # webhook: also celebrate a rise in TODAY that no webhook event
                                    #          explained within 90 seconds (amount only, no flag)
    sound: str = "both"             # buzzer | computer (or mac) | both | off
    buzzer_pattern: str = "fanfare"  # fanfare | double | beeps
    mac_sound: str = ""             # a sound file for the computer's speaker; blank: the built-in jingle
    quiet_hours: str = "23-8"       # no sound between these hours; blank to disable
    celebrate_seconds: int = 12
    http_host: str = "127.0.0.1"
    http_port: int = 8787
    webhook_auth: str = ""          # the Authorization header value RevenueCat will send
    sandbox_sales: bool = False     # celebrate sandbox purchases too (webhook only)

    @classmethod
    def load(cls, path=None):
        env = {**_load_env(Path(path) if path else ROOT / ".env"), **os.environ}
        cfg = cls()
        for f in fields(cls):
            raw = env.get(f.name.upper())
            if raw is None or raw == "":
                continue
            kind = type(getattr(cfg, f.name))
            if kind is bool:
                value = raw.lower() in ("1", "true", "yes", "on")
            elif kind is int:
                value = int(raw)
            else:
                value = raw
            setattr(cfg, f.name, value)
        return cfg

    def theme_at(self, hour):
        """The theme for this hour of the day: NIGHT_THEME during the quiet hours, if one is set."""
        return self.night_theme if self.night_theme and self.is_quiet(hour) else self.theme

    def is_quiet(self, hour):
        """True when sounds should be skipped at this hour of the day."""
        try:
            start, end = (int(x) for x in self.quiet_hours.split("-"))
        except ValueError:
            return False
        return start <= hour < end if start <= end else (hour >= start or hour < end)
