"""Schlanker async-Client für die Sunshare-Cloud (web.sunsharetek.com).

Die Endpunkte stammen aus dem Reverse Engineering des Projekts
DelphiXE5/homeassistant-sunshare (AGPL-3.0). Neu hier: Boost-Laden über
emsStrategyType 2 und eine Sperre, damit nie zwei Schreibbefehle gleichzeitig
an die Cloud gehen.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any

import aiohttp
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

from .const import (
    AES_KEY,
    BASE_URL,
    CLIENT_ID_PREFIX,
    ENC_CHANNEL_HEADER,
    ENC_CHANNEL_VALUE,
    PATH_BATTERY_STATUS,
    PATH_DEVICE_DETAIL,
    PATH_DEVICE_LIST,
    PATH_LOGIN,
    PATH_MES_SETTING,
    PATH_OPEN_REALTIME,
    PATH_SUMMARY,
    PATH_SYSTEM_DIAGRAM,
    PATH_UPDATE_EMS_PARA,
    STRATEGY_BOOST,
    STRATEGY_NORMAL,
)

_LOGGER = logging.getLogger(__name__)
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)


class SunshareApiError(Exception):
    """Fehler der Sunshare-API (Code ungleich 200, Netzwerkfehler …)."""


class SunshareAuthError(SunshareApiError):
    """Anmeldung fehlgeschlagen oder Token abgelehnt."""


class SunshareApiClient:
    """Spricht mit https://web.sunsharetek.com/app/.

    Pro Konto ist nur eine Sitzung gültig: Meldet sich die Handy-App an, wird
    unser Token ungültig. Jeder Aufruf meldet sich deshalb bei Bedarf einmal
    neu an und wiederholt die Anfrage.
    """

    def __init__(self, session: aiohttp.ClientSession, user_account: str, password: str) -> None:
        self._session = session
        self._user_account = user_account
        self._password = password
        self._token: str | None = None
        self._login_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()

    # ------------------------------------------------------------------ Anmeldung
    async def async_login(self) -> None:
        async with self._login_lock:
            body = {"userAccount": self._user_account, "password": self._password}
            try:
                async with self._session.post(
                    BASE_URL + PATH_LOGIN, json=body, headers=_headers(), timeout=REQUEST_TIMEOUT
                ) as resp:
                    data = await resp.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise SunshareApiError(f"Anmeldung nicht erreichbar: {err}") from err
            if not isinstance(data, dict) or data.get("code") != 200:
                msg = data.get("msg") if isinstance(data, dict) else None
                raise SunshareAuthError(msg or "Anmeldung abgelehnt")
            token = (data.get("data") or {}).get("access_token")
            if not token:
                raise SunshareAuthError("Antwort enthielt kein Token")
            self._token = token

    # ------------------------------------------------------------------ Grundlagen
    async def _async_call(self, path: str, body: dict[str, Any]) -> Any:
        if self._token is None:
            await self.async_login()
        data = await self._async_post(path, body)
        if _is_auth_error(data):
            _LOGGER.debug("Token abgelehnt, melde neu an")
            await self.async_login()
            data = await self._async_post(path, body)
            if _is_auth_error(data):
                raise SunshareAuthError("Neuanmeldung hat nicht geholfen")
        if not isinstance(data, dict) or data.get("code") != 200:
            msg = data.get("msg") if isinstance(data, dict) else None
            raise SunshareApiError(f"{path} fehlgeschlagen: {msg or data}")
        return data.get("data")

    async def _async_post(self, path: str, body: dict[str, Any]) -> Any:
        headers = _headers()
        if self._token:
            headers["Authorization"] = self._token
        try:
            async with self._session.post(
                BASE_URL + path, json=body, headers=headers, timeout=REQUEST_TIMEOUT
            ) as resp:
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SunshareApiError(f"{path} nicht erreichbar: {err}") from err

    # ------------------------------------------------------------------ Lesen
    async def async_get_devices(self) -> list[dict[str, Any]]:
        return await self._async_call(PATH_DEVICE_LIST, {}) or []

    async def async_get_device_detail(self, device_id: int) -> dict[str, Any]:
        return await self._async_call(PATH_DEVICE_DETAIL, {"id": device_id}) or {}

    async def async_get_mes_setting(self, device_id: int) -> dict[str, Any]:
        return await self._async_call(PATH_MES_SETTING, {"deviceId": device_id}) or {}

    async def async_get_summary(self, device_id: int) -> dict[str, Any]:
        return await self._async_call(PATH_SUMMARY, {"deviceId": device_id}) or {}

    async def async_get_battery_status(self, device_id: int) -> dict[str, Any]:
        return await self._async_call(PATH_BATTERY_STATUS, {"id": device_id}) or {}

    async def async_get_live_flow(self, device_id: int, sn: str) -> dict[str, Any]:
        """Öffnet die Echtzeit-Sitzung und liest die Live-Leistungen (verschlüsselt)."""
        if not sn:
            return {}
        try:
            await self._async_call(PATH_OPEN_REALTIME, {"deviceId": device_id})
            envelope = await self._async_post_encrypted(device_id, sn)
            if _is_auth_error(envelope):
                await self.async_login()
                envelope = await self._async_post_encrypted(device_id, sn)
        except SunshareApiError as err:
            _LOGGER.debug("Live-Werte nicht verfügbar: %s", err)
            return {}
        if not isinstance(envelope, dict) or envelope.get("code") != 200:
            return {}
        return envelope.get("data") or {}

    async def _async_post_encrypted(self, device_id: int, sn: str) -> Any:
        payload = {"clientId": CLIENT_ID_PREFIX + sn, "deviceId": device_id}
        headers = _headers()
        headers[ENC_CHANNEL_HEADER] = ENC_CHANNEL_VALUE
        if self._token:
            headers["Authorization"] = self._token
        try:
            async with self._session.post(
                BASE_URL + PATH_SYSTEM_DIAGRAM,
                json={"encryptData": _aes_encrypt(payload)},
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                text = await resp.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SunshareApiError(f"Live-Abfrage nicht erreichbar: {err}") from err
        return _decode_envelope(text)

    # ------------------------------------------------------------------ Schreiben
    async def async_set_ems(self, device_id: int, strategy: int, watts: int) -> None:
        """updateEmsParaById – setzt Betriebsart und Ausgangsleistung.

        strategy 1 = normal mit fester Ausgangsleistung, 2 = Boost-Laden.
        Wichtig: Jeder Schreibbefehl mit strategy 1 beendet einen laufenden Boost.
        """
        body = {
            "mesSettingUpdatePojo": {
                "emsStrategyType": strategy,
                "permPower": int(watts),
                "powerSetPojos": [],
                "deviceId": device_id,
                "isOnlySave": 0,
            }
        }
        async with self._write_lock:
            result = await self._async_call(PATH_UPDATE_EMS_PARA, body)
        if result is not True:
            raise SunshareApiError(f"Schreiben nicht bestätigt: {result}")

    async def async_set_output_power(self, device_id: int, watts: int) -> None:
        await self.async_set_ems(device_id, STRATEGY_NORMAL, watts)

    async def async_start_boost(self, device_id: int) -> None:
        # Wie in der Sunshare-App: Boost mit Ausgangsleistung 0
        await self.async_set_ems(device_id, STRATEGY_BOOST, 0)

    async def async_stop_boost(self, device_id: int, watts: int = 0) -> None:
        await self.async_set_ems(device_id, STRATEGY_NORMAL, watts)


def _headers() -> dict[str, str]:
    return {"Content-Type": "application/json", "language": "en", "localeName": "en"}


def _aes_encrypt(obj: Any) -> str:
    raw = json.dumps(obj, separators=(",", ":")).encode()
    padder = PKCS7(algorithms.AES.block_size).padder()
    padded = padder.update(raw) + padder.finalize()
    enc = Cipher(algorithms.AES(AES_KEY), modes.ECB()).encryptor()  # noqa: S305 - vom Hersteller vorgegeben
    return base64.b64encode(enc.update(padded) + enc.finalize()).decode()


def _aes_decrypt(b64: str) -> str:
    dec = Cipher(algorithms.AES(AES_KEY), modes.ECB()).decryptor()  # noqa: S305
    padded = dec.update(base64.b64decode(b64)) + dec.finalize()
    unpadder = PKCS7(algorithms.AES.block_size).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode()


def _decode_envelope(text: str) -> Any:
    text = (text or "").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    try:
        return json.loads(_aes_decrypt(text))
    except Exception as err:  # noqa: BLE001
        raise SunshareApiError(f"Live-Antwort nicht lesbar: {err}") from err


def _is_auth_error(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("code") in (401, 403):
        return True
    msg = data.get("msg") or ""
    return isinstance(msg, str) and any(n in msg.lower() for n in ("token", "unauthor", "login", "expired"))
