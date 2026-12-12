"""Diagnosedaten – Zugangsdaten und Seriennummer werden geschwärzt."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_USER_ACCOUNT, DOMAIN

REDACT = {CONF_PASSWORD, CONF_USER_ACCOUNT, "sn", "id", "name"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    rt = hass.data[DOMAIN][entry.entry_id]
    return {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "options": dict(entry.options),
        "devices": [async_redact_data(asdict(d), REDACT) for d in (rt.coordinator.data or {}).values()],
    }
