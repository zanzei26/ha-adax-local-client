"""En ovn som ikke svarer: ingen trafikk mot andre adresser, og de andre ovnene virker."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.adax_local_client.const import DOMAIN


async def test_offline_heater_does_not_touch_network(hass: HomeAssistant, heaters) -> None:
    """Død ovn på .21 skal ikke føre til forespørsler mot andre verter (ingen skann)."""
    hits: list[str] = []
    await heaters("127.0.0.20", "pwOther", {"currTemp": 2000, "targTemp": 2000}, hits)
    live: list[str] = []
    await heaters("127.0.0.22", "pwLive", {"currTemp": 2100, "targTemp": 2200}, live)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="1",
        data={
            "heaters": [
                {"host": "127.0.0.21", "password": "pwDead", "name": "Garasje", "uid": "7"},
                {"host": "127.0.0.22", "password": "pwLive", "name": "Stue", "uid": "8"},
            ]
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("climate.garasje").state == "unavailable"
    assert hass.states.get("climate.stue").state == "heat"
    assert hass.states.get("climate.stue").attributes["current_temperature"] == 21.0

    for coordinator in hass.data[DOMAIN][entry.entry_id]:
        await coordinator.async_refresh()
    assert hits == []  # ovnen på .20 hører ikke til oppføringen og skal aldri kontaktes
    assert live and set(live) == {"stat"}


async def test_legacy_entry_uses_host_as_unique_id(hass: HomeAssistant, heaters) -> None:
    """Oppføring uten uid: unique_id bygger på IP-en, som før."""
    await heaters("127.0.0.30", "pwC", {"currTemp": 2000, "targTemp": 2000})
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="2",
        data={"heaters": [{"host": "127.0.0.30", "password": "pwC", "name": "Bad"}]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("climate.bad").state == "heat"
    assert er.async_get(hass).async_get_entity_id("climate", DOMAIN, "adax_local_127.0.0.30")
