"""Konstanten für die Sunshare-Glory-Integration."""
from __future__ import annotations

DOMAIN = "sunshare_glory"
MANUFACTURER = "Sunshare"

BASE_URL = "https://web.sunsharetek.com/app/"

CONF_USER_ACCOUNT = "user_account"
CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 30
MIN_SCAN_INTERVAL = 15

# API-Pfade (BASE_URL endet bereits auf "/app/", die Pfade enthalten ein zweites "app/")
PATH_LOGIN = "auth/login"
PATH_DEVICE_LIST = "app/sysDeviceInfo/findDeviceListByUserId"
PATH_DEVICE_DETAIL = "app/sysDeviceInfo/findById"
PATH_MES_SETTING = "app/sysDeviceInfo/queryMesSettingUpdate"
PATH_UPDATE_EMS_PARA = "app/sysDeviceInfo/updateEmsParaById"
PATH_SUMMARY = "app/inveRealDataMinute/selectInveSummary"
PATH_BATTERY_STATUS = "app/sysDeviceInfo/findBatteryAndDsSsById"
PATH_OPEN_REALTIME = "app/sysDeviceInfo/queryOnlineStatusByDeviceIdAndOpenRealTime"
PATH_SYSTEM_DIAGRAM = "app/sysDeviceInfo/systemDiagramUpdate"

# Verschlüsselter Kanal für die Live-Leistungswerte (AES-128-ECB, PKCS7)
ENC_CHANNEL_HEADER = "encchannel"
ENC_CHANNEL_VALUE = "1"
AES_KEY = b"sunsharesunshare"
CLIENT_ID_PREFIX = "GID_sun@@@"

# Betriebsarten (emsStrategyType)
STRATEGY_NORMAL = 1
STRATEGY_BOOST = 2

# Ab dieser Netzleistung des Glory (W) gilt: er lädt aus dem Netz = Boost läuft
BOOST_GRID_DRAW_W = 50

# ---- Optionen der Boost-Automatik
CONF_SURPLUS_ENTITY = "surplus_entity"
CONF_SURPLUS_INVERT = "surplus_invert"
CONF_START_SURPLUS_W = "start_surplus_w"
CONF_START_DELAY_MIN = "start_delay_min"
CONF_START_MAX_SOC = "start_max_soc"
CONF_STOP_IMPORT_W = "stop_import_w"
CONF_STOP_DELAY_S = "stop_delay_s"
CONF_MIN_RUNTIME_S = "min_runtime_s"
CONF_STOP_SOC = "stop_soc"
CONF_LOCKOUT_MIN = "lockout_min"
CONF_RESPONSE_TIMEOUT_S = "response_timeout_s"

DEFAULTS = {
    CONF_SURPLUS_INVERT: True,
    CONF_START_SURPLUS_W: 600,
    CONF_START_DELAY_MIN: 5,
    CONF_START_MAX_SOC: 95,
    CONF_STOP_IMPORT_W: 150,
    CONF_STOP_DELAY_S: 120,
    CONF_MIN_RUNTIME_S: 150,
    CONF_STOP_SOC: 100,
    CONF_LOCKOUT_MIN: 15,
    CONF_RESPONSE_TIMEOUT_S: 120,
}

EVENT_BOOST = f"{DOMAIN}_boost"
