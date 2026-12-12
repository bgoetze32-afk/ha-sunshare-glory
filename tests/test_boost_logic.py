"""Tests der Boost-Entscheidungslogik (ohne Home Assistant)."""
from datetime import datetime, timedelta, timezone

from custom_components.sunshare_glory.auto_boost import BoostLogic

T0 = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def at(s):
    return T0 + timedelta(seconds=s)


def test_start_after_delay_only():
    lg = BoostLogic({})
    # 600 W Einspeisung (Netzsensor negativ), 4 min -> noch nicht
    assert lg.evaluate(at(0), -800, 50, False, False).action is None
    assert lg.evaluate(at(240), -800, 50, False, False).action is None
    assert lg.evaluate(at(300), -800, 50, False, False).action == "start"


def test_surplus_interrupted_resets_timer():
    lg = BoostLogic({})
    lg.evaluate(at(0), -800, 50, False, False)
    lg.evaluate(at(200), 100, 50, False, False)  # kurz Bezug
    assert lg.evaluate(at(300), -800, 50, False, False).action is None
    assert lg.evaluate(at(600), -800, 50, False, False).action == "start"


def test_no_start_when_almost_full():
    lg = BoostLogic({})
    lg.evaluate(at(0), -800, 96, False, False)
    assert lg.evaluate(at(400), -800, 96, False, False).action is None


def test_waits_for_cloud_then_no_response_and_lockout():
    lg = BoostLogic({})
    lg.mark_started(at(0))
    assert lg.evaluate(at(60), -800, 50, False, False).reason == "warte"
    assert lg.evaluate(at(121), -800, 50, False, False).reason == "keine_reaktion"
    # Sperrzeit 15 min: kein neuer Start
    for s in range(150, 900, 30):
        assert lg.evaluate(at(s), -800, 50, False, False).action is None
    assert lg.evaluate(at(121 + 15 * 60 + 300), -800, 50, False, False).action == "start"


def test_stop_when_full():
    lg = BoostLogic({})
    lg.mark_started(at(0))
    assert lg.evaluate(at(60), 0, 99, True, True).action is None
    assert lg.evaluate(at(90), 0, 100, True, True).action == "stop"


def test_import_stop_respects_min_runtime_and_delay():
    lg = BoostLogic({})
    lg.mark_started(at(0))
    # Ab Sekunde 10 Netzbezug 400 W
    assert lg.evaluate(at(10), 400, 50, True, True).action is None
    assert lg.evaluate(at(120), 400, 50, True, True).action is None  # Bezug erst 110 s
    d = lg.evaluate(at(140), 400, 50, True, True)  # 130 s Bezug, Laufzeit 140 s < 150
    assert d.action is None
    assert lg.evaluate(at(160), 400, 50, True, True).action == "stop"


def test_small_import_does_not_stop():
    lg = BoostLogic({})
    lg.mark_started(at(0))
    for s in range(0, 1200, 30):
        assert lg.evaluate(at(s), 120, 50, True, True).action is None


def test_surplus_sensor_mode():
    lg = BoostLogic({"surplus_invert": False, "start_surplus_w": 500, "start_delay_min": 1})
    lg.evaluate(at(0), 700, 40, False, False)
    assert lg.evaluate(at(60), 700, 40, False, False).action == "start"
    assert lg.surplus_and_import(-300) == (0.0, 300.0)


def test_manual_boost_in_app_is_also_stopped_when_full():
    lg = BoostLogic({})
    assert lg.evaluate(at(0), 0, 100, True, True).action == "stop"
