"""Lesbare feil ved styring og ved oppsett."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.adax_local_client import cloud, config_flow
from custom_components.adax_local_client.const import DOMAIN


async def test_set_temperature_on_dead_heater(hass: HomeAssistant, heaters) -> None:
    """Ovnen svarte ved oppstart, men er nede når brukeren styrer den."""
    runner = await heaters("127.0.0.12", "pwE", {"currTemp": 2000, "targTemp": 2000})
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="4",
        data={"heaters": [{"host": "127.0.0.12", "password": "pwE", "name": "Gang", "uid": "8"}]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("climate.gang").state == "heat"

    await runner.cleanup()  # ovnen går ned
    with pytest.raises(HomeAssistantError, match="Kunne ikke sette temperatur på Gang"):
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": "climate.gang", "temperature": 21},
            blocking=True,
        )


async def test_flow_cloud_down_vs_wrong_password(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nettverksfeil mot skyen gir cannot_connect, ikke 'feil passord'."""

    async def cloud_down(*args, **kwargs):
        raise cloud.AdaxCloudConnectionError("nede")

    async def wrong_password(*args, **kwargs):
        raise cloud.AdaxCloudError("feil passord")

    login = {"email": "a@b.c", "password": "x"}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "email"}
    )

    monkeypatch.setattr(config_flow.AdaxCloud, "login_password", cloud_down)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], login)
    assert result["errors"] == {"base": "cannot_connect"}

    monkeypatch.setattr(config_flow.AdaxCloud, "login_password", wrong_password)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], login)
    assert result["errors"] == {"base": "auth"}


async def test_flow_select_step(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    """Alle enheter er forhåndsvalgt; brukeren kan velge bort, men ikke velge ingen."""
    devices = [
        {
            "host": "192.0.2.1",
            "password": "a",
            "name": "Kjøkken",
            "id": 1,
            "type": 1,
        },
        {
            "host": "192.0.2.2",
            "password": "b",
            "name": "Kaffe",
            "id": 2,
            "type": 2,
        },
    ]

    async def login(*args, **kwargs):
        return 208, "key"

    async def heaters(*args, **kwargs):
        return devices

    monkeypatch.setattr(config_flow.AdaxCloud, "login_password", login)
    monkeypatch.setattr(config_flow.AdaxCloud, "heaters", heaters)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "email"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"email": "a@b.c", "password": "x"}
    )
    assert result["step_id"] == "select"
    schema = result["data_schema"].schema
    key = next(iter(schema))
    assert key.default() == ["1", "2"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"heaters": []})
    assert result["errors"] == {"base": "none_selected"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"heaters": ["1"]})
    assert result["type"] == "create_entry"
    assert result["data"]["heaters"] == [
        {"host": "192.0.2.1", "password": "a", "name": "Kjøkken", "uid": "1"}
    ]
