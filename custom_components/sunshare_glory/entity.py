"""Gemeinsame Basis für alle Entitäten."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import GloryCoordinator, GloryData


class GloryEntity(CoordinatorEntity[GloryCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GloryCoordinator, device_id: int, key: str) -> None:
        super().__init__(coordinator)
        self.device_id = device_id
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_translation_key = key
        dev = coordinator.data.get(device_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(device_id))},
            manufacturer=MANUFACTURER,
            name=dev.name if dev else "Sunshare Glory",
            model=(dev.model if dev else None) or "Glory",
            sw_version=dev.firmware if dev else None,
        )

    @property
    def device(self) -> GloryData | None:
        return (self.coordinator.data or {}).get(self.device_id)

    @property
    def available(self) -> bool:
        return super().available and self.device is not None
