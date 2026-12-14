"""Sletting av én enhet (f.eks. en smartplugg valgt ved oppsett)."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.adax_local_client import async_remove_config_entry_device
from custom_components.adax_local_client.const import DOMAIN


async def _setup(hass: HomeAssistant, heaters) -> MockConfigEntry:
    await heaters("127.0.0.21", "pwA", {"currTemp": 2000, "targTemp": 2000})
    await heaters("127.0.0.22", "pwB", {"currTemp": 2000, "targTemp": 2000})
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="5",
        title="Adax lokal (2 ovner)",
        data={
            "heaters": [
                {"host": "127.0.0.21", "password": "pwA", "name": "Ovn", "uid": "100"},
                {"host": "127.0.0.22", "password": "pwB", "name": "Kaffe", "uid": "200"},
            ]
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_remove_one_device(hass: HomeAssistant, heaters) -> None:
    entry = await _setup(hass, heaters)
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, "200")})
    assert device is not None

    assert await async_remove_config_entry_device(hass, entry, device)
    await hass.async_block_till_done()

    assert [h["uid"] for h in entry.data["heaters"]] == ["100"]
    assert entry.title == "Adax lokal (1 ovner)"
    assert hass.states.get("climate.ovn").state == "heat"


async def test_last_device_cannot_be_removed(hass: HomeAssistant, heaters) -> None:
    entry = await _setup(hass, heaters)
    registry = dr.async_get(hass)
    first = registry.async_get_device(identifiers={(DOMAIN, "100")})
    second = registry.async_get_device(identifiers={(DOMAIN, "200")})
    assert await async_remove_config_entry_device(hass, entry, second)
    await hass.async_block_till_done()
    assert not await async_remove_config_entry_device(hass, entry, first)
    assert [h["uid"] for h in entry.data["heaters"]] == ["100"]
