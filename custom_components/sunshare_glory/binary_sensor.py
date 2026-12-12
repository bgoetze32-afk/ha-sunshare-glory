"""Binärsensor: Lädt der Glory gerade per Boost aus dem Netz?"""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import GloryEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    rt = hass.data[DOMAIN][entry.entry_id]
    add(BoostCharging(rt.coordinator, did) for did in rt.coordinator.data)


class BoostCharging(GloryEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator, device_id: int) -> None:
        super().__init__(coordinator, device_id, "boost_charging")

    @property
    def is_on(self) -> bool | None:
        dev = self.device
        return None if dev is None else dev.boost_charging
