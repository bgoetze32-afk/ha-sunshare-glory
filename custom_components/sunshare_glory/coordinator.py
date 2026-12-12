"""Datenabruf für die Sunshare-Glory-Integration."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SunshareApiClient, SunshareApiError, SunshareAuthError
from .const import BOOST_GRID_DRAW_W, DOMAIN, STRATEGY_BOOST

_LOGGER = logging.getLogger(__name__)


@dataclass
class GloryData:
    """Zusammengeführte Werte eines Geräts."""

    id: int
    sn: str
    name: str
    model: str | None = None
    firmware: str | None = None
    status: str | None = None
    rssi: int | None = None
    max_power: int | None = None
    perm_power: int | None = None
    strategy: int | None = None
    soc_min: int | None = None
    soc_max: int | None = None
    pv_power: float | None = None
    pv1_power: float | None = None
    pv2_power: float | None = None
    output_power: float | None = None
    battery_power: float | None = None
    load_power: float | None = None
    grid_power: float | None = None
    soc: float | None = None
    battery_temp: float | None = None
    capacity_kwh: float | None = None
    remaining_kwh: float | None = None
    today_kwh: float | None = None
    total_kwh: float | None = None
    total_revenue: float | None = None
    co2_kg: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def boost_requested(self) -> bool:
        return self.strategy == STRATEGY_BOOST

    @property
    def boost_charging(self) -> bool:
        """Der Glory zieht Strom aus dem Netz – das sicherste Zeichen für laufenden Boost."""
        return self.grid_power is not None and self.grid_power > BOOST_GRID_DRAW_W

    @property
    def boost_active(self) -> bool:
        return self.boost_requested or self.boost_charging


class GloryCoordinator(DataUpdateCoordinator[dict[int, GloryData]]):
    """Fragt alle Geräte des Kontos ab."""

    def __init__(self, hass: HomeAssistant, client: SunshareApiClient, interval: int) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=interval))
        self.client = client

    async def _async_update_data(self) -> dict[int, GloryData]:
        try:
            devices = await self.client.async_get_devices()
            result: dict[int, GloryData] = {}
            for dev in devices:
                did = dev["id"]
                detail, mes, summary, battery = await asyncio.gather(
                    self.client.async_get_device_detail(did),
                    self.client.async_get_mes_setting(did),
                    self.client.async_get_summary(did),
                    self.client.async_get_battery_status(did),
                )
                flow = await self.client.async_get_live_flow(did, dev.get("sn", ""))
                result[did] = _merge(dev, detail, mes, summary, battery, flow)
            return result
        except SunshareAuthError as err:
            raise UpdateFailed(f"Anmeldung fehlgeschlagen: {err}") from err
        except SunshareApiError as err:
            raise UpdateFailed(f"Sunshare-Cloud: {err}") from err


def _merge(dev: dict, detail: dict, mes: dict, summary: dict, battery: dict, flow: dict) -> GloryData:
    pojo = mes.get("mesSettingUpdatePojo") or {}
    advan = mes.get("emsModeAdvan") or {}
    pack = (battery.get("mapList") or [{}])[0]
    return GloryData(
        id=dev["id"],
        sn=dev.get("sn", ""),
        name=dev.get("deviceName") or "Sunshare Glory",
        model=detail.get("model"),
        firmware=detail.get("otaVer"),
        status=dev.get("statusDec"),
        rssi=dev.get("rssi"),
        max_power=_int(dev.get("countryMaxPower") or advan.get("countryMaxPower") or detail.get("maxGridPower")),
        perm_power=_int(pojo.get("permPower")),
        strategy=_int(pojo.get("emsStrategyType")),
        soc_min=_int(advan.get("socMin")),
        soc_max=_int(advan.get("socMax")),
        pv_power=_float(flow.get("pvPow")),
        pv1_power=_float(flow.get("pv1Pow")),
        pv2_power=_float(flow.get("pv2Pow")),
        output_power=_float(flow.get("invPow")),
        battery_power=_float(flow.get("batPow")),
        load_power=_float(flow.get("loadPow")),
        grid_power=_float(flow.get("gridPow")),
        soc=_float(str(battery.get("socPer", "")).rstrip("%") or None),
        battery_temp=_float(pack.get("temp1")),
        capacity_kwh=_float(battery.get("totalPower")),
        remaining_kwh=_float(battery.get("currentPower")),
        today_kwh=_float(summary.get("dayPower")),
        total_kwh=_float(summary.get("totalAllPower")),
        total_revenue=_float(summary.get("totalAllPrice")),
        co2_kg=_float(summary.get("accuCo2Redu")),
        extra={
            "home_load_source": pojo.get("homeLoadSource"),
            "ems_work_mode": mes.get("emsWk"),
            "zero_network": advan.get("zeroNetworkButton"),
            "battery_charge_state": battery.get("bcs"),
            "off_grid_state": dev.get("offGridState"),
        },
    )


def _float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    f = _float(value)
    return None if f is None else int(f)
