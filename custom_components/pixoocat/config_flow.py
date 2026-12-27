"""The setup screens."""

from __future__ import annotations

import logging
import socket
from collections.abc import Mapping
from typing import Any

import probatio

from homeassistant.components import cloud, webhook
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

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
    CONF_WEBHOOK_ID,
    CURRENCIES,
    DEFAULTS,
    DOMAIN,
    OFF,
    SAME,
)
from .engine.face import theme_names
from .engine.pixoo import discover
from .engine.revenuecat import RevenueCatError
from .engine.sound import BUZZER_PATTERNS
from .watchface import make_source, split_host

_LOGGER = logging.getLogger(__name__)
KEYS_URL = "https://app.revenuecat.com"
PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _split(text: str | None) -> list[str]:
    return [part.strip() for part in (text or "").split(",") if part.strip()]


def _choice(name: str, options: list[str]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, translation_key=name, mode=SelectSelectorMode.DROPDOWN)
    )


def _find_pixoo(value: str) -> str | None:
    """The address to store, or None if nothing answers. Newer Pixoo 64s use port 9000, older ones 80."""
    host, given = split_host(value)
    if not host:
        return None
    for port in [given] if ":" in value else [9000, 80]:
        try:
            with socket.create_connection((host, port), 4):
                return host if port == 9000 else f"{host}:{port}"
        except OSError:
            continue
    return None


def _discovered() -> list[SelectOptionDict]:
    """The Pixoos that Divoom's server knows on this network. Finding none is not an error."""
    try:
        found = discover()
    except (OSError, ValueError, KeyError) as err:
        _LOGGER.debug("Looking for a Pixoo failed: %s", err)
        return []
    return [
        SelectOptionDict(value=ip if port == 9000 else f"{ip}:{port}", label=f"{name} ({ip})")
        for name, ip, port in found
    ]


class PixoocatConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one Pixoo."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def _check_revenuecat(self, data: dict[str, Any]) -> str | None:
        """Try the keys. Returns an error key, or None after filling in the project ids."""
        if not data[CONF_API_KEYS]:
            return "invalid_auth"
        if data[CONF_PROJECT_IDS] and len(data[CONF_PROJECT_IDS]) != len(data[CONF_API_KEYS]):
            return "project_count"

        def check() -> list[str] | None:
            source = make_source(data)
            for client in source.clients:
                if not client.project_id:
                    projects = client.projects()
                    if len(projects) != 1:
                        return None
                    client.project_id = projects[0]["id"]
            source.overview()
            return [client.project_id for client in source.clients]

        try:
            ids = await self.hass.async_add_executor_job(check)
        except RevenueCatError as err:
            _LOGGER.debug("RevenueCat check failed: %s", err)
            if err.status == 403 and not data[CONF_PROJECT_IDS]:
                return "project_needed"
            if err.status in (401, 403):
                return "invalid_auth"
            if err.status == 404:
                return "wrong_project"
            return "cannot_connect"
        if ids is None:
            return "project_needed"
        data[CONF_PROJECT_IDS] = ids
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the RevenueCat key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_API_KEYS: _split(user_input[CONF_API_KEYS]),
                CONF_PROJECT_IDS: _split(user_input.get(CONF_PROJECT_IDS)),
                CONF_CURRENCY: user_input[CONF_CURRENCY],
            }
            if error := await self._check_revenuecat(data):
                errors["base"] = error
            else:
                self._data = data
                return await self.async_step_pixoo()
        schema = probatio.Schema(
            {
                probatio.Required(CONF_API_KEYS): PASSWORD,
                probatio.Optional(CONF_PROJECT_IDS): TextSelector(),
                probatio.Required(CONF_CURRENCY, default="USD"): SelectSelector(
                    SelectSelectorConfig(options=CURRENCIES, mode=SelectSelectorMode.DROPDOWN)
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
            description_placeholders={"keys_url": KEYS_URL},
        )

    async def _host_form(
        self, step_id: str, errors: dict[str, str], suggested: str | None = None
    ) -> ConfigFlowResult:
        options = await self.hass.async_add_executor_job(_discovered)
        if suggested is None and options:
            suggested = options[0]["value"]
        schema = probatio.Schema(
            {
                probatio.Required(CONF_HOST): SelectSelector(
                    SelectSelectorConfig(options=options, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, {CONF_HOST: suggested}),
            errors=errors,
        )

    async def async_step_pixoo(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask which Pixoo."""
        errors: dict[str, str] = {}
        given = user_input[CONF_HOST] if user_input else None
        if given:
            if host := await self.hass.async_add_executor_job(_find_pixoo, given):
                self._async_abort_entries_match({CONF_HOST: host})
                return self.async_create_entry(
                    title="Pixoocat",
                    data={**self._data, CONF_HOST: host, CONF_WEBHOOK_ID: webhook.async_generate_id()},
                )
            errors["base"] = "pixoo_not_found"
        return await self._host_form("pixoo", errors, given)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The Pixoo has a new address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        given = user_input[CONF_HOST] if user_input else None
        if given:
            if host := await self.hass.async_add_executor_job(_find_pixoo, given):
                if host != entry.data[CONF_HOST]:
                    self._async_abort_entries_match({CONF_HOST: host})
                return self.async_update_reload_and_abort(entry, data_updates={CONF_HOST: host})
            errors["base"] = "pixoo_not_found"
        return await self._host_form("reconfigure", errors, given or entry.data[CONF_HOST])

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """RevenueCat no longer accepts the key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a new key for the same projects."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_API_KEYS: _split(user_input[CONF_API_KEYS])}
            if error := await self._check_revenuecat(data):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEYS: data[CONF_API_KEYS]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema({probatio.Required(CONF_API_KEYS): PASSWORD}),
            errors=errors,
            description_placeholders={"keys_url": KEYS_URL},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PixoocatOptionsFlow:
        """The Configure button."""
        return PixoocatOptionsFlow()


class PixoocatOptionsFlow(OptionsFlowWithReload):
    """Look, sound and how sales are noticed."""

    def __init__(self) -> None:
        self._options: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """All settings on one page."""
        if user_input is not None:
            self._options = user_input
            if user_input[CONF_SALE_SOURCE] == "webhook":
                return await self.async_step_webhook()
            return self.async_create_entry(data=user_input)
        hour = NumberSelector(NumberSelectorConfig(min=0, max=23, step=1, mode=NumberSelectorMode.BOX))
        themes = theme_names()
        schema = probatio.Schema(
            {
                probatio.Required(CONF_THEME): _choice(CONF_THEME, themes),
                probatio.Required(CONF_NIGHT_THEME): _choice(CONF_NIGHT_THEME, [SAME, *themes]),
                probatio.Required(CONF_DISPLAY): _choice(CONF_DISPLAY, ["animated", "still", "frames"]),
                probatio.Required(CONF_HOUR24): BooleanSelector(),
                probatio.Required(CONF_LAST_SALE_PAGE): BooleanSelector(),
                probatio.Required(CONF_BUZZER): _choice(CONF_BUZZER, [OFF, *BUZZER_PATTERNS]),
                probatio.Required(CONF_QUIET_START): hour,
                probatio.Required(CONF_QUIET_END): hour,
                probatio.Required(CONF_CELEBRATE_SECONDS): NumberSelector(
                    NumberSelectorConfig(min=5, max=60, step=1, unit_of_measurement="s", mode=NumberSelectorMode.BOX)
                ),
                probatio.Required(CONF_SALE_SOURCE): _choice(CONF_SALE_SOURCE, ["poll", "webhook"]),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, {**DEFAULTS, **self.config_entry.options}),
        )

    async def async_step_webhook(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the address to enter in RevenueCat."""
        if user_input is not None:
            return self.async_create_entry(data=self._options)
        if not (url := await self._webhook_url()):
            return self.async_abort(reason="no_public_address")
        return self.async_show_form(
            step_id="webhook",
            data_schema=probatio.Schema({}),
            description_placeholders={"url": url, "revenuecat_url": KEYS_URL},
        )

    async def _webhook_url(self) -> str | None:
        """A public HTTPS address for the webhook: Home Assistant Cloud's, or this server's own."""
        webhook_id = self.config_entry.data[CONF_WEBHOOK_ID]
        if "cloud" in self.hass.config.components and cloud.async_active_subscription(self.hass):
            try:
                return await cloud.async_get_or_create_cloudhook(self.hass, webhook_id)
            except (cloud.CloudNotConnected, cloud.CloudNotAvailable):
                pass
        try:
            url = webhook.async_generate_url(self.hass, webhook_id, allow_internal=False, allow_ip=False)
        except NoURLAvailableError:
            return None
        return url if url.startswith("https://") else None
