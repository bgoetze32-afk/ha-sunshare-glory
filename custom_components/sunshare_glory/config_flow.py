"""Einrichtung und Optionen."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SunshareApiClient, SunshareApiError, SunshareAuthError
from .const import (
    CONF_LOCKOUT_MIN,
    CONF_MIN_RUNTIME_S,
    CONF_RESPONSE_TIMEOUT_S,
    CONF_SCAN_INTERVAL,
    CONF_START_DELAY_MIN,
    CONF_START_MAX_SOC,
    CONF_START_SURPLUS_W,
    CONF_STOP_DELAY_S,
    CONF_STOP_IMPORT_W,
    CONF_STOP_SOC,
    CONF_SURPLUS_ENTITY,
    CONF_SURPLUS_INVERT,
    CONF_USER_ACCOUNT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULTS,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)


def _num(lo: float, hi: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=lo, max=hi, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX)
    )


class GloryConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            account = user_input[CONF_USER_ACCOUNT].strip()
            await self.async_set_unique_id(account.lower())
            self._abort_if_unique_id_configured()
            client = SunshareApiClient(async_get_clientsession(self.hass), account, user_input[CONF_PASSWORD])
            try:
                await client.async_login()
                devices = await client.async_get_devices()
            except SunshareAuthError:
                errors["base"] = "invalid_auth"
            except SunshareApiError:
                errors["base"] = "cannot_connect"
            else:
                if not devices:
                    errors["base"] = "no_devices"
                else:
                    return self.async_create_entry(
                        title="Sunshare Glory",
                        data={CONF_USER_ACCOUNT: account, CONF_PASSWORD: user_input[CONF_PASSWORD]},
                    )
        schema = vol.Schema(
            {
                vol.Required(CONF_USER_ACCOUNT): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL)
                ),
                vol.Required(CONF_PASSWORD): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return GloryOptionsFlow()


class GloryOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        o = {**DEFAULTS, CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL, **self.config_entry.options}
        surplus = o.get(CONF_SURPLUS_ENTITY)
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=o[CONF_SCAN_INTERVAL]): _num(MIN_SCAN_INTERVAL, 300, 5, "s"),
                vol.Optional(
                    CONF_SURPLUS_ENTITY, **({"description": {"suggested_value": surplus}} if surplus else {})
                ): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="power")),
                vol.Required(CONF_SURPLUS_INVERT, default=o[CONF_SURPLUS_INVERT]): selector.BooleanSelector(),
                vol.Required(CONF_START_SURPLUS_W, default=o[CONF_START_SURPLUS_W]): _num(50, 5000, 50, "W"),
                vol.Required(CONF_START_DELAY_MIN, default=o[CONF_START_DELAY_MIN]): _num(1, 60, 1, "min"),
                vol.Required(CONF_START_MAX_SOC, default=o[CONF_START_MAX_SOC]): _num(10, 100, 1, "%"),
                vol.Required(CONF_STOP_SOC, default=o[CONF_STOP_SOC]): _num(50, 100, 1, "%"),
                vol.Required(CONF_STOP_IMPORT_W, default=o[CONF_STOP_IMPORT_W]): _num(0, 3000, 10, "W"),
                vol.Required(CONF_STOP_DELAY_S, default=o[CONF_STOP_DELAY_S]): _num(30, 1800, 10, "s"),
                vol.Required(CONF_MIN_RUNTIME_S, default=o[CONF_MIN_RUNTIME_S]): _num(0, 1800, 10, "s"),
                vol.Required(CONF_LOCKOUT_MIN, default=o[CONF_LOCKOUT_MIN]): _num(0, 240, 1, "min"),
                vol.Required(CONF_RESPONSE_TIMEOUT_S, default=o[CONF_RESPONSE_TIMEOUT_S]): _num(30, 600, 10, "s"),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
