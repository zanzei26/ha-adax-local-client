"""Klima-entiteten: temperaturer, av/på og at hvac_action ikke gjettes fra pow."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.adax_local_client.const import DOMAIN


async def _setup(hass: HomeAssistant, heaters, state: dict) -> str:
    await heaters("127.0.0.50", "hemmelig5", state)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Adax lokal (1 ovner)",
        data={
            "heaters": [
                {"host": "127.0.0.50", "password": "hemmelig5", "uid": "500", "name": "Stue"}
            ]
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return "climate.stue"


async def test_temperatures_and_no_hvac_action(hass: HomeAssistant, heaters) -> None:
    """Temperaturene vises; pow=0 skal ikke gi 'idle' (ovnen rapporterer aldri pow)."""
    ent = await _setup(hass, heaters, {"currTemp": 2125, "targTemp": 2200, "energ": 0, "pow": 0})
    st = hass.states.get(ent)
    assert st is not None
    assert st.state == "heat"
    assert st.attributes["current_temperature"] == 21.2
    assert st.attributes["temperature"] == 22.0
    assert "hvac_action" not in st.attributes


async def test_off_and_on(hass: HomeAssistant, heaters) -> None:
    """Av = 5 °C; på igjen gir forrige komforttemperatur."""
    state = {"currTemp": 2100, "targTemp": 2200}
    ent = await _setup(hass, heaters, state)
    await hass.services.async_call("climate", "turn_off", {"entity_id": ent}, blocking=True)
    assert state["targTemp"] == 500
    assert hass.states.get(ent).state == "off"
    await hass.services.async_call(
        "climate", "set_temperature", {"entity_id": ent, "temperature": 23}, blocking=True
    )
    assert state["targTemp"] == 2300
    await hass.services.async_call("climate", "turn_off", {"entity_id": ent}, blocking=True)
    await hass.services.async_call("climate", "turn_on", {"entity_id": ent}, blocking=True)
    assert state["targTemp"] == 2300
