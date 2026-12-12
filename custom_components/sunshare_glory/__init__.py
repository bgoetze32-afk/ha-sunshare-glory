"""Sunshare Glory – Home-Assistant-Integration mit Boost-Laden und Boost-Automatik."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SunshareApiClient
from .auto_boost import BoostController
from .const import CONF_SCAN_INTERVAL, CONF_USER_ACCOUNT, DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import GloryCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SWITCH]


@dataclass
class GloryRuntime:
    coordinator: GloryCoordinator
    controllers: dict[int, BoostController]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = SunshareApiClient(
        async_get_clientsession(hass), entry.data[CONF_USER_ACCOUNT], entry.data[CONF_PASSWORD]
    )
    interval = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
    coordinator = GloryCoordinator(hass, client, interval)
    await coordinator.async_config_entry_first_refresh()

    controllers = {
        did: BoostController(hass, coordinator, did, dict(entry.options)) for did in coordinator.data
    }
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = GloryRuntime(coordinator, controllers)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        rt: GloryRuntime = hass.data[DOMAIN].pop(entry.entry_id)
        for ctrl in rt.controllers.values():
            ctrl.shutdown()
    return ok


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
