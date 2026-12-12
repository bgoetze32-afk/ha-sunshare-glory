"""Boost-Automatik: lädt den Glory bei Überschuss aus dem Netz voll und beendet den Boost sicher.

Die Entscheidungslogik (BoostLogic) ist bewusst ohne Home-Assistant-Abhängigkeit
geschrieben, damit sie sich einfach testen lässt. Der BoostController verbindet
sie mit Home Assistant (Sensor lesen, alle 30 s prüfen, Befehle senden).

Erfahrungen aus dem Praxisbetrieb, die hier eingebaut sind:
- Die Cloud braucht bis zu 2 Minuten, bis der Glory nach dem Befehl wirklich lädt.
- Ein laufender Boost wird durch JEDEN Schreibbefehl auf die Ausgangsleistung beendet.
- Am Anfang bricht der Hausanschluss kurz ein – deshalb erst nach einer Mindestlaufzeit abbrechen.
- Nach dem Beenden eine Sperrzeit, damit der Boost nicht ständig an- und ausgeht.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any, Callable

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import (
    CONF_LOCKOUT_MIN,
    CONF_MIN_RUNTIME_S,
    CONF_RESPONSE_TIMEOUT_S,
    CONF_START_DELAY_MIN,
    CONF_START_MAX_SOC,
    CONF_START_SURPLUS_W,
    CONF_STOP_DELAY_S,
    CONF_STOP_IMPORT_W,
    CONF_STOP_SOC,
    CONF_SURPLUS_ENTITY,
    CONF_SURPLUS_INVERT,
    DEFAULTS,
    EVENT_BOOST,
)

_LOGGER = logging.getLogger(__name__)
CHECK_INTERVAL = timedelta(seconds=30)


@dataclass
class Decision:
    action: str | None  # "start", "stop" oder None
    reason: str = ""


class BoostLogic:
    """Reine Entscheidungslogik – merkt sich nur Zeitpunkte."""

    def __init__(self, options: dict[str, Any]) -> None:
        self.o = {**DEFAULTS, **(options or {})}
        self.surplus_since: datetime | None = None
        self.import_since: datetime | None = None
        self.started_at: datetime | None = None
        self.stopped_at: datetime | None = None
        self.awaiting_until: datetime | None = None

    def update_options(self, options: dict[str, Any]) -> None:
        self.o = {**DEFAULTS, **(options or {})}

    def surplus_and_import(self, raw: float | None) -> tuple[float | None, float | None]:
        """Liefert (Überschuss, Netzbezug) in W, jeweils >= 0."""
        if raw is None:
            return None, None
        if self.o[CONF_SURPLUS_INVERT]:
            # Netz-Sensor: negativ = Einspeisung, positiv = Bezug
            return max(-raw, 0.0), max(raw, 0.0)
        # Überschuss-Sensor: positiv = Überschuss, negativ = Bezug
        return max(raw, 0.0), max(-raw, 0.0)

    def evaluate(
        self,
        now: datetime,
        raw_meter: float | None,
        soc: float | None,
        boost_active: bool,
        boost_charging: bool,
    ) -> Decision:
        surplus, imp = self.surplus_and_import(raw_meter)

        # Zeitfenster pflegen
        if surplus is not None and surplus >= self.o[CONF_START_SURPLUS_W]:
            self.surplus_since = self.surplus_since or now
        else:
            self.surplus_since = None
        if imp is not None and imp > self.o[CONF_STOP_IMPORT_W]:
            self.import_since = self.import_since or now
        else:
            self.import_since = None

        if boost_charging:
            self.awaiting_until = None

        if not boost_active and self.awaiting_until is not None:
            # Befehl gesendet, die Cloud meldet den Boost aber noch nicht – abwarten
            if now < self.awaiting_until:
                return Decision(None, "warte")
            self.mark_stopped(now)  # Sperrzeit, damit nicht sofort erneut gestartet wird
            return Decision(None, "keine_reaktion")

        if boost_active:
            self.started_at = self.started_at or now
            runtime = (now - self.started_at).total_seconds()
            if soc is not None and soc >= self.o[CONF_STOP_SOC]:
                return Decision("stop", "voll")
            if (
                self.import_since is not None
                and (now - self.import_since).total_seconds() >= self.o[CONF_STOP_DELAY_S]
                and runtime >= self.o[CONF_MIN_RUNTIME_S]
            ):
                return Decision("stop", "kein_ueberschuss")
            if self.awaiting_until is not None and now >= self.awaiting_until:
                self.awaiting_until = None
                return Decision(None, "keine_reaktion")
            return Decision(None)

        # Boost läuft nicht
        self.started_at = None
        self.awaiting_until = None
        if self.stopped_at and now - self.stopped_at < timedelta(minutes=self.o[CONF_LOCKOUT_MIN]):
            return Decision(None, "sperrzeit")
        if soc is None or soc >= self.o[CONF_START_MAX_SOC]:
            return Decision(None)
        if self.surplus_since and now - self.surplus_since >= timedelta(minutes=self.o[CONF_START_DELAY_MIN]):
            return Decision("start", "ueberschuss")
        return Decision(None)

    def mark_started(self, now: datetime) -> None:
        self.started_at = now
        self.surplus_since = None
        self.awaiting_until = now + timedelta(seconds=self.o[CONF_RESPONSE_TIMEOUT_S])

    def mark_stopped(self, now: datetime) -> None:
        self.stopped_at = now
        self.started_at = None
        self.import_since = None
        self.awaiting_until = None


class BoostController:
    """Verbindet die Logik mit Home Assistant – eine Instanz pro Glory."""

    def __init__(self, hass: HomeAssistant, coordinator, device_id: int, options: dict[str, Any]) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.device_id = device_id
        self.logic = BoostLogic(options)
        self.enabled = False
        self.restore_power: int = 0
        self._unsub: Callable[[], None] | None = None
        self._listeners: list[Callable[[], None]] = []

    @property
    def surplus_entity(self) -> str | None:
        return self.logic.o.get(CONF_SURPLUS_ENTITY)

    @property
    def configured(self) -> bool:
        return bool(self.surplus_entity)

    def add_listener(self, cb: Callable[[], None]) -> None:
        self._listeners.append(cb)

    def _notify(self) -> None:
        for cb in self._listeners:
            cb()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled and self.configured
        if self.enabled and self._unsub is None:
            self._unsub = async_track_time_interval(self.hass, self._async_tick, CHECK_INTERVAL)
        elif not self.enabled and self._unsub:
            self._unsub()
            self._unsub = None
        self._notify()

    def shutdown(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    def _meter(self) -> float | None:
        if not self.surplus_entity:
            return None
        st = self.hass.states.get(self.surplus_entity)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            value = float(st.state)
        except ValueError:
            return None
        if st.attributes.get("unit_of_measurement") == "kW":
            value *= 1000
        return value

    def _event(self, kind: str, reason: str = "") -> None:
        dev = (self.coordinator.data or {}).get(self.device_id)
        self.hass.bus.async_fire(
            EVENT_BOOST,
            {"type": kind, "reason": reason, "soc": dev.soc if dev else None, "device_id": self.device_id},
        )

    @callback
    def _async_tick(self, _now=None) -> None:
        self.hass.async_create_task(self.async_check())

    async def async_check(self) -> None:
        dev = (self.coordinator.data or {}).get(self.device_id)
        if not self.enabled or dev is None:
            return
        now = dt_util.utcnow()
        decision = self.logic.evaluate(now, self._meter(), dev.soc, dev.boost_active, dev.boost_charging)
        if decision.action == "start":
            await self.async_start(reason=decision.reason)
        elif decision.action == "stop":
            await self.async_stop(reason=decision.reason)
        elif decision.reason == "keine_reaktion":
            _LOGGER.warning("Glory hat nach dem Boost-Befehl nicht aus dem Netz geladen")
            self._event("no_response", "keine_reaktion")

    async def async_start(self, reason: str = "manuell") -> None:
        dev = (self.coordinator.data or {}).get(self.device_id)
        if dev and not dev.boost_active:
            self.restore_power = int(dev.perm_power or 0)
        await self.coordinator.client.async_start_boost(self.device_id)
        self.logic.mark_started(dt_util.utcnow())
        self._event("started", reason)
        await self.coordinator.async_request_refresh()

    async def async_stop(self, reason: str = "manuell") -> None:
        await self.coordinator.client.async_stop_boost(self.device_id, self.restore_power)
        self.logic.mark_stopped(dt_util.utcnow())
        self._event("stopped", reason)
        await self.coordinator.async_request_refresh()
