"""Adax Local Client – lokal styring av Adax WiFi-panelovner uten sky."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AdaxLocalDevice
from .const import CONF_HEATERS, CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_UID, DOMAIN
from .coordinator import AdaxLocalCoordinator
from .discovery import AdaxHeaterLocator

PLATFORMS: list[Platform] = [Platform.CLIMATE]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Sett opp alle ovnene i en config entry."""
    session = async_get_clientsession(hass)
    locator = AdaxHeaterLocator(session)
    coordinators: list[AdaxLocalCoordinator] = []
    for heater in entry.data[CONF_HEATERS]:
        device = AdaxLocalDevice(heater[CONF_HOST], heater[CONF_PASSWORD], session)
        name = heater.get(CONF_NAME) or heater[CONF_HOST]
        uid = heater.get(CONF_UID) or heater[CONF_HOST]
        coordinator = AdaxLocalCoordinator(hass, entry, device, locator, uid, name)
        # async_refresh (ikke first_refresh): en avslått ovn skal ikke blokkere de andre –
        # entiteten vises som utilgjengelig til ovnen svarer.
        await coordinator.async_refresh()
        coordinators.append(coordinator)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinators
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Fjern en config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """La brukeren slette én enhet (f.eks. en smartplugg som ble valgt ved oppsett)."""
    uids = {ident for domain, ident in device_entry.identifiers if domain == DOMAIN}
    current = entry.data[CONF_HEATERS]
    heaters = [h for h in current if (h.get(CONF_UID) or h[CONF_HOST]) not in uids]
    if len(heaters) == len(current):
        return True  # enheten finnes ikke lenger i oppføringen: trygg å fjerne
    if not heaters:
        return False  # siste ovn: slett heller hele integrasjonen
    hass.config_entries.async_update_entry(
        entry,
        title=f"Adax lokal ({len(heaters)} ovner)",
        data={**entry.data, CONF_HEATERS: heaters},
    )
    hass.config_entries.async_schedule_reload(entry.entry_id)
    return True
