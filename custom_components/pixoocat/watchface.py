"""Runs the pixoocat watchface in its own thread and passes what it learns on to Home Assistant."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import STORAGE_DIR
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_API_KEYS,
    CONF_BUZZER,
    CONF_CELEBRATE_SECONDS,
    CONF_CURRENCY,
    CONF_DISPLAY,
    CONF_HOUR24,
    CONF_LAST_SALE_PAGE,
    CONF_NIGHT_THEME,
    CONF_PROJECT_IDS,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_SALE_SOURCE,
    CONF_THEME,
    DEFAULTS,
    DOMAIN,
    OFF,
    SAME,
    STOP_TIMEOUT,
)
from .engine.app import STALE_AFTER, App
from .engine.config import Config
from .engine.face import Sale, Stats
from .engine.pixoo import Pixoo, PixooError
from .engine.revenuecat import Projects, RevenueCat, RevenueCatError

_LOGGER = logging.getLogger(__name__)

type PixoocatConfigEntry = ConfigEntry[PixoocatCoordinator]

SALE_TYPES = {
    "NEW SALE!": "sale",
    "RENEWAL!": "renewal",
    "CONVERTED!": "trial_converted",
    "NEW TRIAL!": "trial_started",
}
TEST = "test"


def split_host(value: str) -> tuple[str, int]:
    """Split "address" or "address:port"."""
    host, _, port = value.strip().partition(":")
    return host, int(port) if port.isdigit() else 9000


def make_source(data: Mapping[str, Any]) -> Projects:
    """One RevenueCat client per key."""
    ids = data[CONF_PROJECT_IDS]
    return Projects(
        RevenueCat(key, ids[n] if ids else None, data[CONF_CURRENCY])
        for n, key in enumerate(data[CONF_API_KEYS])
    )


def make_config(data: Mapping[str, Any], options: Mapping[str, Any]) -> Config:
    """Turn the settings chosen in Home Assistant into the watchface's own."""
    opt = {**DEFAULTS, **options}
    return Config(
        currency=data[CONF_CURRENCY],
        theme=opt[CONF_THEME],
        night_theme="" if opt[CONF_NIGHT_THEME] == SAME else opt[CONF_NIGHT_THEME],
        hour24=opt[CONF_HOUR24],
        last_sale_page=opt[CONF_LAST_SALE_PAGE],
        transport=opt[CONF_DISPLAY],
        sale_source=opt[CONF_SALE_SOURCE],
        sound="off" if opt[CONF_BUZZER] == OFF else "buzzer",
        buzzer_pattern=opt[CONF_BUZZER],
        quiet_hours=f"{int(opt[CONF_QUIET_START])}-{int(opt[CONF_QUIET_END])}",
        celebrate_seconds=int(opt[CONF_CELEBRATE_SECONDS]),
    )


def storage_folder(hass: HomeAssistant, entry_id: str) -> Path:
    """Where the last sale and the revenue at local midnight are kept between restarts."""
    return Path(hass.config.path(STORAGE_DIR, DOMAIN, entry_id))


class PixoocatCoordinator(DataUpdateCoordinator[Stats]):
    """Holds the latest numbers. The watchface thread pushes them; nothing is polled from here."""

    config_entry: PixoocatConfigEntry
    watchface: Watchface

    def __init__(self, hass: HomeAssistant, entry: PixoocatConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        self.data = Stats(currency=entry.data[CONF_CURRENCY])
        self.sale_signal = f"{DOMAIN}_sale_{entry.entry_id}"
        self._thread: threading.Thread | None = None

    def prepare(self, source: Projects) -> None:
        """Create the watchface. It reads its files, so this must not run in the event loop."""
        storage_folder(self.hass, self.config_entry.entry_id).mkdir(parents=True, exist_ok=True)
        self.watchface = Watchface(self, source)

    @callback
    def async_start(self) -> None:
        """Start the watchface."""
        self._thread = threading.Thread(target=self.watchface.run, name="pixoocat", daemon=True)
        self._thread.start()

    @callback
    def async_request_stop(self) -> None:
        """Ask the watchface to stop, without waiting for it."""
        self.watchface.stop.set()
        self.watchface.wake.set()

    async def async_stop(self) -> None:
        """Stop the watchface and wait until it no longer talks to the Pixoo or to RevenueCat."""
        self.async_request_stop()
        await self.hass.async_add_executor_job(self._join)

    def _join(self) -> None:
        for thread in (self._thread, self.watchface.poller):
            if thread:
                thread.join(STOP_TIMEOUT)
                if thread.is_alive():
                    _LOGGER.warning("The watchface is still finishing a request")

    @callback
    def async_lost(self) -> None:
        """The numbers are too old to show."""
        self.async_set_update_error(UpdateFailed("RevenueCat has not answered for 15 minutes"))

    @callback
    def async_key_rejected(self) -> None:
        """RevenueCat no longer accepts the key: ask for a new one."""
        self.config_entry.async_start_reauth(self.hass)

    @callback
    def async_sale(self, kind: str, sale: Sale) -> None:
        """Tell the event entity that a celebration started."""
        async_dispatcher_send(self.hass, self.sale_signal, kind, sale)


class Watchface(App):
    """The standalone app, reporting to Home Assistant and without its own web server."""

    def __init__(self, coordinator: PixoocatCoordinator, source: Projects) -> None:
        entry, hass = coordinator.config_entry, coordinator.hass
        host, port = split_host(entry.data[CONF_HOST])
        super().__init__(
            make_config(entry.data, entry.options),
            Pixoo(host, port),
            source,
            storage_folder(hass, entry.entry_id),
            dt_util.get_time_zone(hass.config.time_zone),
        )
        self._coordinator = coordinator
        self._test_sale: Sale | None = None

    def _tell(self, method: Any, *args: Any) -> None:
        """Call a coordinator method in Home Assistant's own thread, unless we are shutting down."""
        if not self.stop.is_set():
            self._coordinator.hass.loop.call_soon_threadsafe(method, *args)

    def _serve(self) -> None:
        """Home Assistant receives the webhooks."""

    def run(self) -> None:
        """Keep the watchface going: outside Home Assistant the service manager restarts it."""
        while not self.stop.is_set():
            try:
                super().run()
            except Exception:
                _LOGGER.exception("The watchface failed and will start again")
                self.stop.wait(30)

    def poll_once(self, now: Any = None) -> None:
        try:
            super().poll_once(now)
        except RevenueCatError as err:
            if err.status in (401, 403):
                self._tell(self._coordinator.async_key_rejected)
            if time.time() - self._last_ok > STALE_AFTER:
                self._tell(self._coordinator.async_lost)
            raise
        self._tell(self._coordinator.async_set_updated_data, self.snapshot())

    def celebrate(self, sale: Sale) -> None:
        if sale is not self._test_sale:
            self._tell(self._coordinator.async_sale, SALE_TYPES.get(sale.title, "sale"), sale)
            super().celebrate(sale)
            return
        self._tell(self._coordinator.async_sale, TEST, sale)
        real = self.last_sale
        try:
            super().celebrate(sale)
        finally:
            self.last_sale = real           # a test is not a sale to remember
            if real:
                self._save_last_sale()
            else:
                self.state_file.unlink(missing_ok=True)

    def test_celebration(self) -> None:
        """Queue a made-up sale."""
        self._test_sale = Sale(amount=9.99, country="US", product="TEST SALE", currency=self.cfg.currency)
        self.sales.put(self._test_sale)
        self.wake.set()


def remove_traces(folder: Path, host: str) -> None:
    """After removal: delete the stored figures and give the Pixoo its own faces back."""
    shutil.rmtree(folder, ignore_errors=True)
    pixoo = Pixoo(*split_host(host))
    try:
        pixoo.clear_items()
        pixoo.channel(0)
    except PixooError as err:
        _LOGGER.info("Could not switch the Pixoo back to its own faces: %s", err)
