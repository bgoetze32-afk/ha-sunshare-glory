"""Schalter: Boost-Laden und Boost-Automatik."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity import GloryEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    rt = hass.data[DOMAIN][entry.entry_id]
    ents: list[SwitchEntity] = []
    for did in rt.coordinator.data:
        ents.append(BoostSwitch(rt.coordinator, did, rt.controllers[did]))
        ents.append(AutoBoostSwitch(rt.coordinator, did, rt.controllers[did]))
    add(ents)


class BoostSwitch(GloryEntity, SwitchEntity):
    """Boost-Laden von Hand ein- und ausschalten (lädt den Akku aus dem Netz)."""

    _attr_icon = "mdi:battery-charging-high"

    def __init__(self, coordinator, device_id: int, controller) -> None:
        super().__init__(coordinator, device_id, "boost")
        self.controller = controller

    @property
    def is_on(self) -> bool | None:
        dev = self.device
        return None if dev is None else dev.boost_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        dev = self.device
        return {
            "laedt_aus_dem_netz": bool(dev and dev.boost_charging),
            "betriebsart": dev.strategy if dev else None,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.controller.async_start(reason="manuell")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.controller.async_stop(reason="manuell")


class AutoBoostSwitch(GloryEntity, SwitchEntity, RestoreEntity):
    """Schaltet die eingebaute Boost-Automatik an oder aus (Zustand bleibt nach Neustart)."""

    _attr_icon = "mdi:robot"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: int, controller) -> None:
        super().__init__(coordinator, device_id, "auto_boost")
        self.controller = controller

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.controller.add_listener(self.async_write_ha_state)
        last = await self.async_get_last_state()
        if last is not None and last.state == "on":
            self.controller.set_enabled(True)

    @property
    def available(self) -> bool:
        return super().available and self.controller.configured

    @property
    def is_on(self) -> bool:
        return self.controller.enabled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"messwert_sensor": self.controller.surplus_entity}

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.controller.set_enabled(True)
        await self.controller.async_check()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.controller.set_enabled(False)
