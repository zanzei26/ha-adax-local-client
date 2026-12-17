"""Lokal API-klient for Adax WiFi-panelovner (uten sky).

Protokollen er reversert fra Adax Android-appen (com.slabs.smarthome).
Ovnen eksponerer http://<ip>/client og signerer kommandoer slik:

    Authorization: Basic base64( SHA1( command + value + time + localPassword ) )

der value er maaltemperatur i hundredeler grader, time er unix-sekunder,
og alt konkateneres som US-ASCII uten skilletegn.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from typing import Any

import aiohttp

REQUEST_TIMEOUT = 8.0  # sekunder


class AdaxLocalError(Exception):
    """Feil ved lokal kommunikasjon med en Adax-ovn."""


class AdaxLocalConnectionError(AdaxLocalError):
    """Ovnen svarte ikke (nede, eller har fått ny IP)."""


class AdaxLocalAuthError(AdaxLocalError):
    """Signaturen ble avvist (feil passord – f.eks. en annen ovn har tatt over IP-en)."""


def _sign(command: str, value: str, t: int, password: str) -> str:
    raw = (command + (value or "") + str(t) + password).encode("ascii")
    return base64.b64encode(hashlib.sha1(raw).digest()).decode()  # noqa: S324


class AdaxLocalDevice:
    """En enkelt Adax-ovn paa LAN."""

    def __init__(
        self,
        host: str,
        password: str,
        session: aiohttp.ClientSession,
        timeout: float = REQUEST_TIMEOUT,
    ) -> None:
        self._password = password
        self._session = session
        self._timeout = timeout
        self.set_host(host)

    @property
    def host(self) -> str:
        return self._host

    @property
    def password(self) -> str:
        return self._password

    def set_host(self, host: str) -> None:
        """Pek klienten mot en ny IP (etter at ovnen er funnet igjen)."""
        self._host = host
        self._base = f"http://{host}/client"

    async def _request(self, command: str, value: str | None = None, signed: bool = True) -> Any:
        t = int(time.time())
        url = f"{self._base}?command={command}"
        if value is not None:
            url += f"&value={value}"
        if signed:
            url += f"&time={t}"
        headers: dict[str, str] = {}
        if signed:
            headers["Authorization"] = "Basic " + _sign(command, value or "", t, self._password)
        try:
            async with self._session.post(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=self._timeout),
            ) as resp:
                text = await resp.text()
        except Exception as err:  # noqa: BLE001
            raise AdaxLocalConnectionError(f"HTTP-feil mot {self._host}: {err}") from err
        try:
            data = json.loads(text)
        except ValueError as err:
            raise AdaxLocalError(f"Ugyldig svar fra {self._host}: {text!r}") from err
        # Konvolutt: [{"errorTypeId": N}, <payload>]
        if isinstance(data, list) and data and isinstance(data[0], dict):
            err_id = data[0].get("errorTypeId")
            if err_id not in (0, None):
                if err_id == 10001:
                    raise AdaxLocalAuthError(
                        f"Ovn {self._host} avviste {command}: errorTypeId 10001 "
                        "(InvalidSignature - feil passord)"
                    )
                raise AdaxLocalError(f"Ovn {self._host} avviste {command}: errorTypeId {err_id}")
            return data[1] if len(data) > 1 else None
        return data

    async def info(self) -> dict:
        """Les enhetsinfo (ingen auth). Bekrefter at /client lever."""
        return await self._request("info", signed=False)

    async def status(self) -> dict:
        """Les status: currTemp/targTemp i hundredeler grader.

        Svaret har også energ/pow, men de er udokumenterte og alltid 0.
        """
        data = await self._request("stat")
        if not isinstance(data, dict):
            raise AdaxLocalError(f"Uventet stat-svar fra {self._host}: {data!r}")
        return data

    async def set_target(self, temperature_c: float) -> None:
        """Sett maaltemperatur i grader Celsius."""
        value = str(int(round(temperature_c * 100)))
        await self._request("set_temp", value=value)

    async def async_validate(self) -> dict:
        """Bekreft reachability (info) og passord (stat). Returnerer info."""
        info = await self.info()
        await self.status()  # kaster ved feil passord
        return info
