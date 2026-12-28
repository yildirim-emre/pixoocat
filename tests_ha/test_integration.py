"""The integration inside Home Assistant: starting, numbers, sales, stopping."""

import asyncio
import threading
import time
from pathlib import Path

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component

from custom_components.pixoocat.diagnostics import async_get_config_entry_diagnostics
from custom_components.pixoocat.engine.config import Config
from custom_components.pixoocat.engine.revenuecat import RevenueCatError

SALE = "event.pixoocat_sale"


async def until(hass, check, seconds=10):
    """Wait for the watchface thread to get there."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        await hass.async_block_till_done()
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("did not happen in time")


async def start(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")


async def stop(hass, entry):
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_numbers_and_face(hass, entry, pixoo):
    await start(hass, entry)
    today = hass.states.get("sensor.pixoocat_revenue_today")
    assert today.state == "100.0"
    assert today.attributes["unit_of_measurement"] == "EUR"
    assert hass.states.get("sensor.pixoocat_revenue_28_days").state == "2000.5"
    await until(hass, lambda: "Draw/SendHttpGif" in pixoo.names())
    await stop(hass, entry)
    assert not [t for t in threading.enumerate() if t.name == "pixoocat"]


async def test_nothing_is_sent_after_stopping(hass, entry, pixoo):
    await start(hass, entry)
    await until(hass, lambda: "Draw/SendHttpGif" in pixoo.names())
    watchface = entry.runtime_data.watchface
    await stop(hass, entry)
    sent = len(pixoo.commands)
    watchface.wake.set()
    await asyncio.sleep(0.5)
    assert len(pixoo.commands) == sent


async def test_a_rise_in_revenue_is_a_sale(hass, entry, revenuecat):
    await start(hass, entry)
    revenuecat.today = 109.99
    await hass.async_add_executor_job(entry.runtime_data.watchface.poll_once)
    await until(hass, lambda: hass.states.get(SALE).attributes.get("event_type") == "sale")
    assert hass.states.get(SALE).attributes["amount"] == 9.99
    assert hass.states.get(SALE).attributes["currency"] == "EUR"
    assert hass.states.get("sensor.pixoocat_revenue_today").state == "109.99"
    await stop(hass, entry)


async def test_button_plays_a_test_that_is_not_remembered(hass, entry, pixoo):
    await start(hass, entry)
    await until(hass, lambda: "Draw/SendHttpGif" in pixoo.names())
    await hass.services.async_call("button", "press", {"entity_id": "button.pixoocat_test_celebration"}, blocking=True)
    await until(hass, lambda: hass.states.get(SALE).attributes.get("event_type") == "test")
    await until(hass, lambda: any(c.get("PicNum") == 2 for c in pixoo.commands))
    watchface = entry.runtime_data.watchface
    await stop(hass, entry)
    assert watchface.last_sale is None
    assert not Path(hass.config.path(".storage", "pixoocat", entry.entry_id, "state.json")).exists()


async def test_webhook(hass, entry, hass_client_no_auth):
    assert await async_setup_component(hass, "http", {})
    hass.config_entries.async_update_entry(entry, options={**entry.options, "sale_source": "webhook"})
    await start(hass, entry)
    client = await hass_client_no_auth()
    event = {"id": "1", "type": "INITIAL_PURCHASE", "environment": "PRODUCTION", "price": 4.99,
             "country_code": "DE", "product_id": "app.pro_yearly"}
    assert (await client.post("/api/webhook/hook", data=b"nonsense")).status == 400
    assert (await client.post("/api/webhook/hook", json=[1])).status == 400
    assert (await client.post("/api/webhook/hook", json={"event": event})).status == 200
    await until(hass, lambda: hass.states.get(SALE).attributes.get("event_type") == "sale")
    attributes = hass.states.get(SALE).attributes
    assert (attributes["amount"], attributes["country"], attributes["product"]) == (4.99, "DE", "PRO YEARLY")
    await stop(hass, entry)


async def test_no_webhook_when_polling(hass, entry, hass_client_no_auth):
    assert await async_setup_component(hass, "http", {})
    await start(hass, entry)
    client = await hass_client_no_auth()
    before = entry.runtime_data.watchface._seen_events[:]
    await client.post("/api/webhook/hook", json={"event": {"id": "1"}})
    assert entry.runtime_data.watchface._seen_events == before
    await stop(hass, entry)


async def test_rejected_key_asks_for_a_new_one(hass, entry, revenuecat):
    revenuecat.error = RevenueCatError("no", 401)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_key_rejected_later(hass, entry, revenuecat):
    await start(hass, entry)
    revenuecat.error = RevenueCatError("no", 401)
    try:
        await hass.async_add_executor_job(entry.runtime_data.watchface.poll_once)
    except RevenueCatError:
        pass
    await until(hass, lambda: hass.config_entries.flow.async_progress())
    await stop(hass, entry)


async def test_unreachable_revenuecat_is_retried(hass, entry, revenuecat):
    revenuecat.error = RevenueCatError("offline")
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_old_numbers_are_not_shown_as_current(hass, entry, revenuecat):
    await start(hass, entry)
    watchface = entry.runtime_data.watchface
    revenuecat.error = RevenueCatError("offline")
    for age, state in [(60, "100.0"), (3600, "unavailable")]:
        watchface._last_ok = time.time() - age
        try:
            await hass.async_add_executor_job(watchface.poll_once)
        except RevenueCatError:
            pass
        await asyncio.sleep(0.1)
        await hass.async_block_till_done()
        assert hass.states.get("sensor.pixoocat_revenue_today").state == state
    revenuecat.error = None
    await hass.async_add_executor_job(watchface.poll_once)
    await until(hass, lambda: hass.states.get("sensor.pixoocat_revenue_today").state == "100.0")
    await stop(hass, entry)


async def test_a_crash_of_the_watchface_is_not_the_end(hass, entry, pixoo, caplog):
    await start(hass, entry)
    watchface = entry.runtime_data.watchface
    await until(hass, lambda: "Draw/SendHttpGif" in pixoo.names())
    real, calls = watchface.show_animated, []

    def broken(now=None, stats=None):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return real(now, stats)

    watchface.show_animated = broken
    wait = watchface.stop.wait
    watchface.stop.wait = lambda seconds=None: wait(0.1 if seconds == 30 else seconds)
    watchface.wake.set()
    await until(hass, lambda: len(calls) >= 2)
    assert "will start again" in caplog.text
    caplog.clear()
    await stop(hass, entry)


@pytest.mark.parametrize(
    ("display", "asleep", "frames"),
    [(None, False, 6), ("animated", False, 6), ("animated", True, 2), ("still", False, 1), ("frames", False, 4)],
)
async def test_every_display_mode_draws(hass, entry, pixoo, monkeypatch, display, asleep, frames):
    # Whether the cat sleeps depends on the hour, and the test must not.
    monkeypatch.setattr(Config, "is_quiet", lambda self, hour: asleep)
    if display:
        hass.config_entries.async_update_entry(entry, options={"display": display})
    await start(hass, entry)
    await until(hass, lambda: any(c.get("PicNum") == frames for c in pixoo.commands))
    animated = display in (None, "animated")
    if animated:
        await until(hass, lambda: "Draw/SendHttpText" in pixoo.names())
    await stop(hass, entry)
    assert ("Draw/SendHttpText" in pixoo.names()) == animated


async def test_removal_cleans_up(hass, entry, pixoo):
    await start(hass, entry)
    await until(hass, lambda: "Draw/SendHttpGif" in pixoo.names())
    folder = Path(hass.config.path(".storage", "pixoocat", entry.entry_id))
    assert folder.exists()
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not folder.exists()
    assert pixoo.commands[-1]["Command"] == "Channel/SetIndex"


async def test_diagnostics_hold_no_secrets_or_revenue(hass, entry, pixoo):
    await start(hass, entry)
    text = str(await async_get_config_entry_diagnostics(hass, entry))
    for secret in ("sk_test_key", "proj1", "'hook'", pixoo.address, "2000.5"):
        assert secret not in text
    await stop(hass, entry)
