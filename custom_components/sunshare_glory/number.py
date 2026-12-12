"""Ausgangsleistung des Glory (0 … Ländergrenze, meist 800 W)."""
from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import GloryEntity

DEFAULT_MAX_POWER = 800


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    rt = hass.data[DOMAIN][entry.entry_id]
    add(OutputPower(rt.coordinator, did, rt.controllers[did]) for did in rt.coordinator.data)


class OutputPower(GloryEntity, NumberEntity):
    """Feste Ausgangsleistung. Achtung: Ein neuer Wert beendet einen laufenden Boost."""

    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_native_min_value = 0
    _attr_native_step = 10
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, device_id: int, controller) -> None:
        super().__init__(coordinator, device_id, "output_power")
        self.controller = controller

    @property
    def native_max_value(self) -> float:
        dev = self.device
        return float(dev.max_power) if dev and dev.max_power else float(DEFAULT_MAX_POWER)

    @property
    def native_value(self) -> float | None:
        dev = self.device
        return None if dev is None or dev.perm_power is None else float(dev.perm_power)

    async def async_set_native_value(self, value: float) -> None:
        watts = int(round(value))
        await self.coordinator.client.async_set_output_power(self.device_id, watts)
        # Ein Schreibbefehl beendet einen Boost – die Automatik soll das wissen
        dev = self.device
        if dev and dev.boost_active:
            self.controller.logic.mark_stopped(dt_util.utcnow())
        self.controller.restore_power = watts
        await self.coordinator.async_request_refresh()
