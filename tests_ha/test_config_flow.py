"""The setup and settings screens."""

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.pixoocat.engine.revenuecat import RevenueCatError

from .conftest import KEY
from .test_integration import start, stop, until


async def begin(hass, **answers):
    flow = await hass.config_entries.flow.async_init("pixoocat", context={"source": SOURCE_USER})
    assert flow["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_keys": KEY, "currency": "USD", **answers})


async def test_setup(hass, pixoo, discovered):
    host, port = pixoo.address.split(":")
    discovered.return_value = [("Pixoo64", host, int(port))]
    step = await begin(hass)
    assert step["step_id"] == "pixoo"
    done = await hass.config_entries.flow.async_configure(step["flow_id"], {"host": pixoo.address})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert done["data"]["project_ids"] == ["proj1"]         # looked up with the key
    assert done["data"]["host"] == pixoo.address
    assert len(done["data"]["webhook_id"]) > 30
    entry = done["result"]
    await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")

    again = await begin(hass)
    again = await hass.config_entries.flow.async_configure(again["flow_id"], {"host": pixoo.address})
    assert again["reason"] == "already_configured"
    await stop(hass, entry)


@pytest.mark.parametrize(("answers", "error", "expected"), [
    ({"api_keys": "wrong"}, None, "invalid_auth"),
    ({"api_keys": " , "}, None, "invalid_auth"),
    ({"project_ids": "a, b"}, None, "project_count"),
    ({}, RevenueCatError("may not list projects", 403), "project_needed"),
    ({"project_ids": "a"}, RevenueCatError("no permission", 403), "invalid_auth"),
    ({"project_ids": "a"}, RevenueCatError("unknown", 404), "wrong_project"),
    ({"project_ids": "a"}, RevenueCatError("offline"), "cannot_connect"),
    ({}, RevenueCatError("busy", 503), "cannot_connect"),
    ({}, RevenueCatError("offline"), "cannot_connect"),
])
async def test_key_problems(hass, revenuecat, answers, error, expected):
    revenuecat.error = error
    step = await begin(hass, **answers)
    assert (step["step_id"], step["errors"]) == ("user", {"base": expected})


async def test_no_pixoo_at_that_address(hass):
    step = await begin(hass)
    step = await hass.config_entries.flow.async_configure(step["flow_id"], {"host": "127.0.0.1:1"})
    assert step["errors"] == {"base": "pixoo_not_found"}


async def test_settings(hass, entry):
    await start(hass, entry)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    answers = {"theme": "ocean", "night_theme": "night", "display": "animated", "hour24": False,
               "last_sale_page": False, "buzzer": "double", "quiet_start": 22, "quiet_end": 7,
               "celebrate_seconds": 8, "sale_source": "poll"}
    done = await hass.config_entries.options.async_configure(form["flow_id"], answers)
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    cfg = entry.runtime_data.watchface.cfg                  # reloaded with the new settings
    assert (cfg.theme, cfg.night_theme, cfg.transport, cfg.hour24) == ("ocean", "night", "animated", False)
    assert (cfg.sound, cfg.buzzer_pattern, cfg.quiet_hours, cfg.celebrate_seconds) == ("buzzer", "double", "22-7", 8)
    await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")
    await stop(hass, entry)


@pytest.mark.parametrize("address", [None, "http://example.com", "https://home.example.com"])
async def test_webhook_needs_a_public_https_address(hass, entry, address):
    hass.config.external_url = address
    await start(hass, entry)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    answers = {"theme": "dark", "night_theme": "same", "display": "still", "hour24": True, "last_sale_page": False,
               "buzzer": "off", "quiet_start": 23, "quiet_end": 8, "celebrate_seconds": 5, "sale_source": "webhook"}
    step = await hass.config_entries.options.async_configure(form["flow_id"], answers)
    if address != "https://home.example.com":
        assert step["reason"] == "no_public_address"
        assert "sale_source" not in entry.options
    else:
        assert step["description_placeholders"]["url"] == "https://home.example.com/api/webhook/hook"
        done = await hass.config_entries.options.async_configure(step["flow_id"], {})
        assert done["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        assert entry.options["sale_source"] == "webhook"
        await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")
    await stop(hass, entry)


async def test_new_key(hass, entry, revenuecat):
    await start(hass, entry)
    flow = await entry.start_reauth_flow(hass)
    bad = await hass.config_entries.flow.async_configure(flow["flow_id"], {"api_keys": "wrong"})
    assert bad["errors"] == {"base": "invalid_auth"}
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {"api_keys": KEY})
    assert done["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")
    await stop(hass, entry)


async def test_new_address(hass, entry, pixoo):
    await start(hass, entry)
    flow = await entry.start_reconfigure_flow(hass)
    bad = await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": "127.0.0.1:1"})
    assert bad["errors"] == {"base": "pixoo_not_found"}
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": pixoo.address})
    assert done["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")
    await stop(hass, entry)
