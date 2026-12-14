"""DataUpdateCoordinator som poller én Adax-ovn lokalt via stat."""

from __future__ import annotations

from datetime import timedelta
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AdaxLocalAuthError, AdaxLocalConnectionError, AdaxLocalDevice, AdaxLocalError
from .const import CONF_HEATERS, CONF_HOST, CONF_UID, DEFAULT_SCAN_INTERVAL
from .discovery import AdaxHeaterLocator

_LOGGER = logging.getLogger(__name__)

# Backoff for nettverksskann når en ovn ikke svarer (f.eks. avslått ovn): 10 min, dobles
# opp til 4 t, nullstilles når ovnen svarer igjen.
RELOCATE_BACKOFF_MIN = 600
RELOCATE_BACKOFF_MAX = 4 * 3600


class AdaxLocalCoordinator(DataUpdateCoordinator):
    """Holder siste status (currTemp/targTemp) for én ovn."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        device: AdaxLocalDevice,
        locator: AdaxHeaterLocator,
        uid: str,
        name: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"Adax Local {name}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self._entry = entry
        self._locator = locator
        self.device = device
        self.heater_uid = uid
        self.heater_name = name
        self._next_relocate = 0.0  # monotonic; 0 = lov å skanne med en gang
        self._relocate_backoff = RELOCATE_BACKOFF_MIN

    @property
    def heater_host(self) -> str:
        return self.device.host

    async def _async_update_data(self) -> dict:
        try:
            data = await self.device.status()
        except (AdaxLocalConnectionError, AdaxLocalAuthError) as err:
            # Ovnen svarer ikke, eller en annen ovn har tatt IP-en: kan ha fått ny IP.
            if not await self._try_relocate():
                raise UpdateFailed(str(err)) from err
            try:
                data = await self.device.status()
            except AdaxLocalError as err2:
                raise UpdateFailed(str(err2)) from err2
        except AdaxLocalError as err:
            raise UpdateFailed(str(err)) from err
        self._next_relocate = 0.0
        self._relocate_backoff = RELOCATE_BACKOFF_MIN
        return data

    async def _try_relocate(self) -> bool:
        """Skann LAN etter ovnen (med backoff). True hvis den ble funnet på ny IP."""
        now = time.monotonic()
        if now < self._next_relocate:
            return False
        self._next_relocate = now + self._relocate_backoff
        self._relocate_backoff = min(self._relocate_backoff * 2, RELOCATE_BACKOFF_MAX)

        old_host = self.device.host
        new_host = await self._locator.locate(old_host, self.device.password)
        if new_host is None:
            _LOGGER.debug("%s: fant ikke ovnen på nettet (sist kjent %s)", self.name, old_host)
            return False

        _LOGGER.info("%s: ovnen har flyttet fra %s til %s", self.name, old_host, new_host)
        self.device.set_host(new_host)
        self._persist_host(new_host)
        return True

    def _persist_host(self, new_host: str) -> None:
        """Lagre ny IP i config entry, så den overlever omstart."""
        heaters = []
        for heater in self._entry.data[CONF_HEATERS]:
            heater = dict(heater)
            if (heater.get(CONF_UID) or heater[CONF_HOST]) == self.heater_uid:
                # Lås uid før host endres, så unique_id holder seg stabil for eldre oppføringer.
                heater[CONF_UID] = self.heater_uid
                heater[CONF_HOST] = new_host
            heaters.append(heater)
        self.hass.config_entries.async_update_entry(
            self._entry, data={**self._entry.data, CONF_HEATERS: heaters}
        )
