"""Pixoocat: RevenueCat numbers, an animated cat and sale celebrations on a Divoom Pixoo 64."""

from __future__ import annotations

import logging

from aiohttp import web

from homeassistant.components import cloud, webhook
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .const import CONF_SALE_SOURCE, CONF_WEBHOOK_ID, DOMAIN
from .engine.revenuecat import RevenueCatError
from .watchface import PixoocatConfigEntry, PixoocatCoordinator, make_source, remove_traces, storage_folder

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BUTTON, Platform.EVENT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: PixoocatConfigEntry) -> bool:
    """Start the watchface for one Pixoo."""
    source = make_source(entry.data)
    try:
        await hass.async_add_executor_job(source.overview)
    except RevenueCatError as err:
        if err.status in (401, 403):
            raise ConfigEntryAuthFailed("RevenueCat does not accept the key") from err
        raise ConfigEntryNotReady(f"RevenueCat: {err}") from err

    coordinator = entry.runtime_data = PixoocatCoordinator(hass, entry)
    await hass.async_add_executor_job(coordinator.prepare, source)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if entry.options.get(CONF_SALE_SOURCE) == "webhook":
        _register_webhook(hass, entry)
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, lambda _: coordinator.async_request_stop())
    )
    coordinator.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PixoocatConfigEntry) -> bool:
    """Stop the watchface."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: PixoocatConfigEntry) -> None:
    """Forget everything about this Pixoo and let it show its own faces again."""
    await hass.async_add_executor_job(remove_traces, storage_folder(hass, entry.entry_id), entry.data[CONF_HOST])
    if "cloud" in hass.config.components:
        try:
            await cloud.async_delete_cloudhook(hass, entry.data[CONF_WEBHOOK_ID])
        except (cloud.CloudNotAvailable, KeyError, ValueError):
            pass                    # there was none


def _register_webhook(hass: HomeAssistant, entry: PixoocatConfigEntry) -> None:
    """Receive RevenueCat's events. The random id in the address is the secret."""

    async def receive(hass: HomeAssistant, webhook_id: str, request: web.Request) -> web.Response:
        try:
            payload = await request.json()
        except ValueError:
            payload = None
        if not isinstance(payload, dict) or not isinstance(payload.get("event"), dict):
            return web.Response(status=400, text="not a RevenueCat event")
        watchface = entry.runtime_data.watchface
        await hass.async_add_executor_job(watchface.handle_webhook, payload)
        watchface.wake.set()
        return web.Response(text="ok")

    webhook_id = entry.data[CONF_WEBHOOK_ID]
    webhook.async_register(hass, DOMAIN, entry.title, webhook_id, receive, allowed_methods=["POST"])
    entry.async_on_unload(lambda: webhook.async_unregister(hass, webhook_id))
