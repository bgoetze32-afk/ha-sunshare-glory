"""Einrichtung, Entitäten, Boost-Schalter und Ausgangsleistung mit simulierter Cloud."""
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sunshare_glory.const import DOMAIN

DEV = {"id": 1, "sn": "TEST", "deviceName": "Glory", "statusDec": "on-line", "rssi": -60, "countryMaxPower": 800}
MES = {"mesSettingUpdatePojo": {"emsStrategyType": 1, "permPower": 200}, "emsModeAdvan": {"socMin": 12, "socMax": 100}, "emsWk": 3}
BAT = {"socPer": "43%", "totalPower": 4.0, "currentPower": 1.72, "mapList": [{"temp1": 5}]}
FLOW = {"pvPow": 0, "invPow": 200, "batPow": 200, "gridPow": 0, "loadPow": 200}
SUM = {"dayPower": 0.3, "totalAllPower": 573.4, "totalAllPrice": 160.6, "accuCo2Redu": 208}


def _client(strategy=1):
    m = MES | {"mesSettingUpdatePojo": {"emsStrategyType": strategy, "permPower": 200}}
    c = AsyncMock()
    c.async_get_devices.return_value = [DEV]
    c.async_get_device_detail.return_value = {"model": "Glory", "otaVer": "V1"}
    c.async_get_mes_setting.return_value = m
    c.async_get_summary.return_value = SUM
    c.async_get_battery_status.return_value = BAT
    c.async_get_live_flow.return_value = FLOW
    return c


async def test_config_flow(hass: HomeAssistant):
    with patch("custom_components.sunshare_glory.config_flow.SunshareApiClient", return_value=_client()), \
         patch("custom_components.sunshare_glory.SunshareApiClient", return_value=_client()):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert r["type"] == "form"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"user_account": "a@b.de", "password": "x"})
        assert r["type"] == "create_entry"
        await hass.async_block_till_done()


async def test_setup_entities_and_controls(hass: HomeAssistant):
    client = _client()
    entry = MockConfigEntry(domain=DOMAIN, data={"user_account": "a@b.de", "password": "x"},
                            options={"surplus_entity": "sensor.netz"})
    entry.add_to_hass(hass)
    with patch("custom_components.sunshare_glory.SunshareApiClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    states = {s.entity_id: s.state for s in hass.states.async_all()}
    soc = [k for k in states if k.startswith("sensor.") and "ladezustand" in k or k.endswith("state_of_charge")]
    assert soc and states[soc[0]] == "43.0"
    boost = [k for k in states if k.startswith("switch.") and "boost" in k and "auto" not in k and "automatik" not in k][0]
    auto = [k for k in states if k.startswith("switch.") and ("automatik" in k or "auto_boost" in k)][0]
    number = [k for k in states if k.startswith("number.")][0]
    assert states[boost] == "off" and states[number] == "200.0"
    # Boost einschalten -> Strategie 2, 0 W
    await hass.services.async_call("switch", "turn_on", {"entity_id": boost}, blocking=True)
    client.async_start_boost.assert_awaited_with(1)
    # Ausschalten -> vorherige Ausgangsleistung zurück
    await hass.services.async_call("switch", "turn_off", {"entity_id": boost}, blocking=True)
    client.async_stop_boost.assert_awaited_with(1, 200)
    # Ausgangsleistung setzen
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 350}, blocking=True)
    client.async_set_output_power.assert_awaited_with(1, 350)
    # Automatik schaltbar, Diagnose ohne Zugangsdaten
    await hass.services.async_call("switch", "turn_on", {"entity_id": auto}, blocking=True)
    assert hass.states.get(auto).state == "on"
    from custom_components.sunshare_glory.diagnostics import async_get_config_entry_diagnostics
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "a@b.de" not in str(diag) and "TEST" not in str(diag)
    assert await hass.config_entries.async_unload(entry.entry_id)
    print(sorted(states))


async def test_auto_boost_starts_with_surplus(hass: HomeAssistant):
    from datetime import timedelta
    from homeassistant.util import dt as dt_util
    client = _client()
    entry = MockConfigEntry(domain=DOMAIN, data={"user_account": "a@b.de", "password": "x"},
                            options={"surplus_entity": "sensor.netz", "start_delay_min": 1})
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.netz", "-900", {"unit_of_measurement": "W"})
    with patch("custom_components.sunshare_glory.SunshareApiClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    ctrl = hass.data[DOMAIN][entry.entry_id].controllers[1]
    ctrl.set_enabled(True)
    t = dt_util.utcnow()
    with patch("custom_components.sunshare_glory.auto_boost.dt_util.utcnow", return_value=t):
        await ctrl.async_check()
    client.async_start_boost.assert_not_awaited()
    with patch("custom_components.sunshare_glory.auto_boost.dt_util.utcnow", return_value=t + timedelta(seconds=61)):
        await ctrl.async_check()
    client.async_start_boost.assert_awaited_with(1)
    assert await hass.config_entries.async_unload(entry.entry_id)
