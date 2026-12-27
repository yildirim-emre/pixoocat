"""The automation in the README works as written."""

import re
from pathlib import Path

import yaml
from pytest_homeassistant_custom_component.common import async_mock_service

from homeassistant.setup import async_setup_component

from .test_integration import start, stop, until

README = Path(__file__).resolve().parent.parent / "README.md"


async def test_the_example_automation(hass, entry, revenuecat):
    text = README.read_text(encoding="utf-8")
    example = next(b for b in re.findall(r"```yaml\n(.*?)```", text, re.S) if "event.pixoocat_sale" in b)
    calls = async_mock_service(hass, "light", "turn_on")
    assert await async_setup_component(hass, "automation", {"automation": {"alias": "Sale", **yaml.safe_load(example)}})
    await start(hass, entry)
    watchface = entry.runtime_data.watchface

    watchface.test_celebration()
    await until(hass, lambda: hass.states.get("event.pixoocat_sale").attributes.get("event_type") == "test")
    assert not calls                                        # a test is not a sale

    watchface.cfg.celebrate_seconds = 0
    revenuecat.today = 105.0
    await hass.async_add_executor_job(watchface.poll_once)
    await until(hass, lambda: calls)
    assert len(calls) == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await until(hass, lambda: hass.states.get("sensor.pixoocat_active_users").state == "900")
    assert len(calls) == 1                                  # a restart does not repeat the last sale
    await stop(hass, entry)
