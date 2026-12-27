"""Names and defaults used across the integration."""

from __future__ import annotations

DOMAIN = "pixoocat"

CONF_API_KEYS = "api_keys"
CONF_PROJECT_IDS = "project_ids"
CONF_CURRENCY = "currency"
CONF_WEBHOOK_ID = "webhook_id"

CONF_THEME = "theme"
CONF_NIGHT_THEME = "night_theme"
CONF_DISPLAY = "display"
CONF_HOUR24 = "hour24"
CONF_LAST_SALE_PAGE = "last_sale_page"
CONF_BUZZER = "buzzer"
CONF_QUIET_START = "quiet_start"
CONF_QUIET_END = "quiet_end"
CONF_CELEBRATE_SECONDS = "celebrate_seconds"
CONF_SALE_SOURCE = "sale_source"

SAME = "same"                   # night theme: keep the day's theme
OFF = "off"                     # buzzer: silent

DEFAULTS = {
    CONF_THEME: "grape",
    CONF_NIGHT_THEME: SAME,
    CONF_DISPLAY: "animated",
    CONF_HOUR24: True,
    CONF_LAST_SALE_PAGE: False,
    CONF_BUZZER: "fanfare",
    CONF_QUIET_START: 23,
    CONF_QUIET_END: 8,
    CONF_CELEBRATE_SECONDS: 12,
    CONF_SALE_SOURCE: "poll",
}

CURRENCIES = [
    "USD", "EUR", "GBP", "AUD", "CAD", "JPY", "BRL", "KRW", "CNY", "MXN", "SEK", "PLN", "NZD",
    "CHF", "DKK", "HKD", "IDR", "INR", "KES", "MYR", "NOK", "PKR", "SGD", "TRY", "TWD", "ZAR",
]

STOP_TIMEOUT = 30               # seconds to wait for the watchface to finish what it is doing
