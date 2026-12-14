"""Finn en Adax-ovn igjen paa LAN etter at den har faatt ny IP (DHCP).

Fremgangsmaate (bruker bare den verifiserte lokale protokollen):
1. Skann /24-nettet rundt ovnens siste kjente IP med `command=info` (krever ingen auth).
   Alle verter som svarer med gyldig Adax-JSON er kandidater.
2. For hver kandidat: proev signert `command=stat` med ovnens eget localPassword.
   localPassword er unikt per ovn, saa bare riktig ovn godtar signaturen.

Skanneresultatet deles mellom alle ovnene i en config entry og caches kort, slik at
f.eks. en ruter-omstart (alle ovner faar ny IP) bare gir ett skann.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time

import aiohttp

from .api import AdaxLocalDevice, AdaxLocalError

_LOGGER = logging.getLogger(__name__)

SCAN_TIMEOUT = 1.5  # sekunder per vert i info-skannet
SCAN_CONCURRENCY = 64
VERIFY_TIMEOUT = 4.0  # sekunder for signert stat mot en kandidat
CACHE_SECONDS = 120


def _subnet(host: str) -> ipaddress.IPv4Network | None:
    """/24 rundt en IPv4-adresse, eller None hvis host ikke er en IPv4-adresse."""
    try:
        addr = ipaddress.IPv4Address(host)
    except ValueError:
        return None
    return ipaddress.IPv4Network(f"{addr}/24", strict=False)


class AdaxHeaterLocator:
    """Delt (per config entry) skanner som finner ovner igjen via localPassword."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._lock = asyncio.Lock()
        self._cache: dict[ipaddress.IPv4Network, tuple[float, list[str]]] = {}

    async def _scan(self, net: ipaddress.IPv4Network) -> list[str]:
        sem = asyncio.Semaphore(SCAN_CONCURRENCY)

        async def probe(ip: str) -> str | None:
            async with sem:
                dev = AdaxLocalDevice(ip, "", self._session, timeout=SCAN_TIMEOUT)
                try:
                    await dev.info()
                except AdaxLocalError:
                    return None
                return ip

        results = await asyncio.gather(*(probe(str(ip)) for ip in net.hosts()))
        return [ip for ip in results if ip]

    async def _candidates(self, net: ipaddress.IPv4Network) -> list[str]:
        async with self._lock:
            cached = self._cache.get(net)
            if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
                return cached[1]
            _LOGGER.debug("Skanner %s etter Adax-ovner", net)
            hosts = await self._scan(net)
            _LOGGER.debug("Fant %d Adax-kandidater i %s: %s", len(hosts), net, hosts)
            self._cache[net] = (time.monotonic(), hosts)
            return hosts

    async def locate(self, last_host: str, password: str) -> str | None:
        """Returner ny IP for ovnen med dette localPassword, eller None."""
        net = _subnet(last_host)
        if net is None:
            return None
        for ip in await self._candidates(net):
            if ip == last_host:
                continue
            dev = AdaxLocalDevice(ip, password, self._session, timeout=VERIFY_TIMEOUT)
            try:
                await dev.status()
            except AdaxLocalError:
                continue
            return ip
        return None
