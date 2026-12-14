"""Adax sky-klient – brukes BARE ved oppsett for å hente hver ovns localPassword + IP.

Ingenting her kjører i normal drift; etter oppsett styres ovnene kun lokalt (api.py).
Innlogging gir en DSA-privatnøkkel; ovnlista signeres med SHA1withDSA.
Protokoll reversert fra Adax-appen (com.slabs.smarthome).
"""

from __future__ import annotations

import binascii
import json
import logging
import struct
from typing import Any

import aiohttp

from .const import CLOUD_BASE

_LOGGER = logging.getLogger(__name__)


def _describe(item: Any) -> Any:
    """Beskriv et ovn-element uten hemmeligheter (aldri IP- eller passordverdier)."""
    if not isinstance(item, dict):
        return type(item).__name__
    return {
        "keys": sorted(item),
        "has_ip": bool(item.get("ip")),
        "has_localPassword": bool(item.get("localPassword")),
        "plugTargetState": item.get("plugTargetState"),
        "plugScheduleId": item.get("plugScheduleId"),
    }


class AdaxCloudError(Exception):
    """Feil ved innlogging/henting mot Adax-skyen."""


class AdaxCloudConnectionError(AdaxCloudError):
    """Adax-skyen svarte ikke (nettverksfeil/timeout)."""


def _unwrap(data: Any) -> Any:
    """Konvolutt [{'errorTypeId': N}, payload] -> payload (kaster ved feil)."""
    if isinstance(data, list) and data and isinstance(data[0], dict):
        err = data[0].get("errorTypeId")
        if err not in (0, None):
            raise AdaxCloudError(f"Adax-sky feilet: errorTypeId {err}")
        return data[1] if len(data) > 1 else None
    return data


def parse_login_json(text: str) -> tuple[int, str]:
    """Hent (loginId, privateKey_hex) fra JSON-svaret på Google-retur-URL-en
    (.../rest/users/google/id) eller fra innloggings-svaret."""
    try:
        data = json.loads(text)
    except ValueError as err:
        raise AdaxCloudError("Teksten er ikke gyldig JSON fra Adax.") from err
    obj = _unwrap(data)
    if isinstance(obj, list):
        obj = obj[0] if obj else {}
    if not isinstance(obj, dict) or "privateKey" not in obj or "id" not in obj:
        raise AdaxCloudError("Fant ikke 'id' og 'privateKey' i teksten.")
    return int(obj["id"]), str(obj["privateKey"])


def _sign_heaters_list(login_id: int, private_key_hex: str) -> str:
    """hex( SHA1withDSA( BE8(2) + BE8(loginId) ) ) med DSA-privatnøkkelen (PKCS8 DER, hex)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.serialization import load_der_private_key

    der = binascii.unhexlify(private_key_hex.replace(":", "").replace(" ", ""))
    key = load_der_private_key(der, password=None)
    payload = struct.pack(">q", 2) + struct.pack(">q", int(login_id))
    return binascii.hexlify(key.sign(payload, hashes.SHA1())).decode()


class AdaxCloud:
    """Henter ovnlista (med localPassword + IP) fra Adax-skyen."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _post(self, path: str, data: dict) -> Any:
        try:
            async with self._session.post(
                CLOUD_BASE + path,
                data=data,
                headers={"Accept": "application/json"},
                timeout=aiohttp.ClientTimeout(total=25),
            ) as resp:
                text = await resp.text()
        except Exception as err:  # noqa: BLE001
            raise AdaxCloudConnectionError(f"Nettverksfeil mot Adax-skyen: {err}") from err
        try:
            return json.loads(text)
        except ValueError as err:
            raise AdaxCloudError(f"Ugyldig svar fra Adax-skyen: {text[:200]!r}") from err

    async def login_password(self, email: str, password: str) -> tuple[int, str]:
        """E-post/passord-innlogging -> (loginId, privateKey_hex)."""
        data = {
            "login": email,
            "password": password,
            "appVersion": "4.1.7",
            "device": "home-assistant",
            "os": "HomeAssistant",
            "timeOffset": "0",
            "timeZone": "Europe/Oslo",
            "locale": "en",
        }
        obj = _unwrap(await self._post("/rest/users/login/id", data))
        if isinstance(obj, list):
            obj = obj[0] if obj else {}
        if not isinstance(obj, dict) or "privateKey" not in obj or "id" not in obj:
            raise AdaxCloudError("Innlogging feilet (feil e-post/passord?).")
        return int(obj["id"]), str(obj["privateKey"])

    async def heaters(self, login_id: int, private_key_hex: str) -> list[dict]:
        """Returner [{host, password, name, id}] for hver ovn (ikke plugger)."""
        sig = _sign_heaters_list(login_id, private_key_hex)
        raw = _unwrap(await self._post(f"/rest/heaters/list/2/{login_id}", {"signature": sig}))
        if isinstance(raw, dict):
            raw = [raw]
        items = raw if isinstance(raw, list) else []
        out: list[dict] = []
        for h in items:
            if not isinstance(h, dict):
                continue
            ip = h.get("ip")
            pw = h.get("localPassword")
            # Plugger (kaffetrakter o.l.) har plugTargetState satt og styres ikke som climate.
            # Sjekk verdien, ikke bare om feltet finnes: skyen kan sende feltet som null for ovner.
            is_plug = h.get("plugTargetState") is not None or h.get("plugScheduleId") is not None
            if ip and pw and not is_plug:
                out.append(
                    {
                        "host": str(ip),
                        "password": str(pw),
                        "name": str(h.get("name") or ip),
                        "id": h.get("id"),
                    }
                )
        if not out:
            _LOGGER.warning(
                "Adax-skyen svarte, men ingen ovner kunne brukes lokalt. Svar-type: %s, "
                "elementer: %s",
                type(raw).__name__,
                [_describe(h) for h in items],
            )
        return out
