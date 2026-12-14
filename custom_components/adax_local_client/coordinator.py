"""DataUpdateCoordinator som poller én Adax-ovn lokalt via stat."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AdaxLocalDevice, AdaxLocalError
from .const import DEFAULT_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


class AdaxLocalCoordinator(DataUpdateCoordinator):
    """Holder siste status (currTemp/targTemp) for én ovn.

    Snakker bare med ovnens egen IP – ingen skanning av nettet.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        device: AdaxLocalDevice,
        uid: str,
        name: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"Adax Local {name}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.device = device
        self.heater_uid = uid
        self.heater_name = name

    @property
    def heater_host(self) -> str:
        return self.device.host

    async def _async_update_data(self) -> dict:
        try:
            return await self.device.status()
        except AdaxLocalError as err:
            raise UpdateFailed(str(err)) from err
