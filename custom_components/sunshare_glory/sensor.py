"""Sensoren des Glory."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import GloryData
from .entity import GloryEntity


@dataclass(frozen=True, kw_only=True)
class GlorySensorDescription(SensorEntityDescription):
    value: Callable[[GloryData], float | int | str | None]


def _power(key: str, fn) -> GlorySensorDescription:
    return GlorySensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value=fn,
    )


SENSORS: tuple[GlorySensorDescription, ...] = (
    _power("pv_power", lambda d: d.pv_power),
    _power("pv1_power", lambda d: d.pv1_power),
    _power("pv2_power", lambda d: d.pv2_power),
    _power("ac_output", lambda d: d.output_power),
    _power("battery_power", lambda d: d.battery_power),
    _power("load_power", lambda d: d.load_power),
    _power("grid_power", lambda d: d.grid_power),
    GlorySensorDescription(
        key="soc", translation_key="soc", device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.soc,
    ),
    GlorySensorDescription(
        key="battery_temp", translation_key="battery_temp", device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS, state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.battery_temp,
    ),
    GlorySensorDescription(
        key="remaining_energy", translation_key="remaining_energy", device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.remaining_kwh,
    ),
    GlorySensorDescription(
        key="capacity", translation_key="capacity", device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.capacity_kwh,
    ),
    GlorySensorDescription(
        key="energy_today", translation_key="energy_today", device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda d: d.today_kwh,
    ),
    GlorySensorDescription(
        key="energy_total", translation_key="energy_total", device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda d: d.total_kwh,
    ),
    GlorySensorDescription(
        key="co2_saved", translation_key="co2_saved", native_unit_of_measurement="kg",
        state_class=SensorStateClass.TOTAL_INCREASING, entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.co2_kg,
    ),
    GlorySensorDescription(
        key="discharge_limit", translation_key="discharge_limit", native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC, value=lambda d: d.soc_min,
    ),
    GlorySensorDescription(
        key="charge_limit", translation_key="charge_limit", native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC, value=lambda d: d.soc_max,
    ),
    GlorySensorDescription(
        key="status", translation_key="status", entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.status,
    ),
    GlorySensorDescription(
        key="wifi_signal", translation_key="wifi_signal", device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT, entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False, value=lambda d: d.rssi,
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    rt = hass.data[DOMAIN][entry.entry_id]
    add(GlorySensor(rt.coordinator, did, desc) for did in rt.coordinator.data for desc in SENSORS)


class GlorySensor(GloryEntity, SensorEntity):
    entity_description: GlorySensorDescription

    def __init__(self, coordinator, device_id: int, description: GlorySensorDescription) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        dev = self.device
        return None if dev is None else self.entity_description.value(dev)
