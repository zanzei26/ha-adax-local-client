"""Diagnostikk: rå svar fra hver ovn, så vi ser hvilke felt firmwaren faktisk sender."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import AdaxLocalError
from .const import CONF_PASSWORD, DOMAIN

# Fjern alt som kan være hemmelig, også i ukjente felt fra ovnen.
TO_REDACT = {CONF_PASSWORD, "localPassword", "token", "key", "privateKey", "secret"}


async def _probe(call) -> dict[str, Any]:
    try:
        return {"ok": True, "response": await call()}
    except AdaxLocalError as err:
        return {"ok": False, "error": str(err)}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Oppføringen (uten passord) og ferske info/stat-svar fra hver ovn."""
    heaters = []
    for coordinator in hass.data.get(DOMAIN, {}).get(entry.entry_id, []):
        device = coordinator.device
        heaters.append(
            {
                "name": coordinator.heater_name,
                "uid": coordinator.heater_uid,
                "host": device.host,
                "last_update_success": coordinator.last_update_success,
                "info": await _probe(device.info),
                "stat": await _probe(device.status),
            }
        )
    return async_redact_data(
        {"title": entry.title, "data": dict(entry.data), "heaters": heaters}, TO_REDACT
    )
