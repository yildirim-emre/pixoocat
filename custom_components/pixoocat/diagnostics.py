"""What a user can attach to a bug report: settings and state, without keys or revenue."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEYS, CONF_PROJECT_IDS, CONF_WEBHOOK_ID
from .watchface import PixoocatConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: PixoocatConfigEntry) -> dict[str, Any]:
    """Describe the entry."""
    coordinator = entry.runtime_data
    return {
        "data": async_redact_data(entry.data, {CONF_API_KEYS, CONF_PROJECT_IDS, CONF_WEBHOOK_ID, CONF_HOST}),
        "options": dict(entry.options),
        "projects": len(entry.data[CONF_API_KEYS]),
        "numbers_received": {key: value is not None for key, value in vars(coordinator.data).items()},
        "revenuecat_ok": coordinator.last_update_success,
    }
