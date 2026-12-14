"""Diagnostikk viser rå stat-svar, men aldri passord."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.adax_local_client.const import DOMAIN
from custom_components.adax_local_client.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_diagnostics_shows_raw_fields_without_password(hass: HomeAssistant, heaters) -> None:
    await heaters("127.0.0.40", "hemmelig1", {"currTemp": 2100, "targTemp": 2200, "energ": 1234})
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="1",
        data={
            "heaters": [
                {"host": "127.0.0.40", "password": "hemmelig1", "name": "Stue", "uid": "1"},
                {"host": "127.0.0.41", "password": "hemmelig2", "name": "Garasje", "uid": "2"},
            ]
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, entry)
    stue, garasje = diag["heaters"]
    assert stue["stat"] == {
        "ok": True,
        "response": {"currTemp": 2100, "targTemp": 2200, "energ": 1234},
    }
    assert stue["info"]["ok"] is True
    assert garasje["stat"]["ok"] is False
    assert garasje["last_update_success"] is False
    text = json.dumps(diag)
    assert "hemmelig" not in text
