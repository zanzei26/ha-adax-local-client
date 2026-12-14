"""Automatisk gjenfinning av ovner som har fått ny IP."""

from __future__ import annotations

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.adax_local_client.const import DOMAIN
from custom_components.adax_local_client.discovery import AdaxHeaterLocator


def _entry(unique_id: str, heater: dict) -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, unique_id=unique_id, data={"heaters": [heater]})


async def test_locate_after_ip_swap(heaters) -> None:
    """Ovn A har tatt B sin gamle IP; B er på ny IP og skal finnes via passordet."""
    await heaters("127.0.0.5", "pwA", {"currTemp": 2100, "targTemp": 2000})
    await heaters("127.0.0.77", "pwB", {"currTemp": 1900, "targTemp": 2200})
    async with aiohttp.ClientSession() as session:
        locator = AdaxHeaterLocator(session)
        assert await locator.locate("127.0.0.5", "pwB") == "127.0.0.77"
        assert await locator.locate("127.0.0.5", "pwA") is None  # gammel IP er aldri kandidat
        assert await locator.locate("127.0.0.5", "ukjent") is None
        assert await locator.locate("ovn.local", "pwB") is None  # ikke IPv4: ingen skann


async def test_setup_finds_moved_heater(hass: HomeAssistant, heaters) -> None:
    """Lagret IP svarer ikke: ovnen finnes på ny IP, IP lagres og styring går dit."""
    await heaters("127.0.0.88", "pwB", {"currTemp": 1950, "targTemp": 2150, "pow": 0})
    entry = _entry("1", {"host": "127.0.0.9", "password": "pwB", "name": "Stue", "uid": "42"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("climate.stue")
    assert state is not None
    assert state.state == "heat"
    assert state.attributes["current_temperature"] == 19.5
    assert entry.data["heaters"][0]["host"] == "127.0.0.88"
    assert er.async_get(hass).async_get_entity_id("climate", DOMAIN, "adax_local_42")

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": "climate.stue", "temperature": 18.5},
        blocking=True,
    )
    assert hass.states.get("climate.stue").attributes["temperature"] == 18.5


async def test_legacy_entry_keeps_unique_id(hass: HomeAssistant, heaters) -> None:
    """Oppføring uten uid: unique_id basert på opprinnelig IP endres ikke ved flytting."""
    await heaters("127.0.0.66", "pwC", {"currTemp": 2000, "targTemp": 2000})
    entry = _entry("2", {"host": "127.0.0.10", "password": "pwC", "name": "Bad"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("climate.bad").state == "heat"
    heater = entry.data["heaters"][0]
    assert heater["host"] == "127.0.0.66"
    assert heater["uid"] == "127.0.0.10"
    assert er.async_get(hass).async_get_entity_id("climate", DOMAIN, "adax_local_127.0.0.10")


async def test_switched_off_heater_backs_off(hass: HomeAssistant, heaters) -> None:
    """Avslått ovn: ett skann ved oppstart, deretter ingen nye skann før backoff utløper."""
    entry = _entry("3", {"host": "127.0.0.11", "password": "pwD", "name": "Kontor", "uid": "7"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("climate.kontor").state == "unavailable"

    coordinator = hass.data[DOMAIN][entry.entry_id][0]
    calls = 0
    original = coordinator._locator.locate

    async def counting_locate(*args):
        nonlocal calls
        calls += 1
        return await original(*args)

    coordinator._locator.locate = counting_locate
    await coordinator.async_refresh()
    assert calls == 0
