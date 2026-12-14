"""Config flow for Adax Local Client.

Logger inn på Adax-skyen ÉN gang (Google eller e-post/passord) kun for å hente hver
ovns localPassword + IP, og setter deretter opp lokale climate-entiteter. Kontopassord
og privatnøkkel lagres aldri – bare per-ovn localPassword (som trengs for lokal styring).
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .cloud import AdaxCloud, AdaxCloudConnectionError, AdaxCloudError, parse_login_json
from .const import CLOUD_OAUTH_GOOGLE, CONF_HEATERS, CONF_HOST, CONF_NAME, CONF_UID, DOMAIN


class AdaxLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Oppsett: hent ovnene fra Adax-skyen, styr dem lokalt."""

    VERSION = 1

    def __init__(self) -> None:
        self._login_id: int | None = None
        self._private_key: str | None = None
        self._devices: list[dict] = []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["google", "email"])

    async def async_step_email(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cloud = AdaxCloud(async_get_clientsession(self.hass))
            try:
                self._login_id, self._private_key = await cloud.login_password(
                    user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD]
                )
            except AdaxCloudConnectionError:
                errors["base"] = "cannot_connect"
            except AdaxCloudError:
                errors["base"] = "auth"
            else:
                return await self._discover_and_create(errors)
        schema = vol.Schema({vol.Required(CONF_EMAIL): str, vol.Required(CONF_PASSWORD): str})
        return self.async_show_form(step_id="email", data_schema=schema, errors=errors)

    async def async_step_google(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._login_id, self._private_key = parse_login_json(user_input["response"])
            except AdaxCloudError:
                errors["base"] = "parse"
            else:
                return await self._discover_and_create(errors)
        schema = vol.Schema({vol.Required("response"): str})
        return self.async_show_form(
            step_id="google",
            data_schema=schema,
            errors=errors,
            description_placeholders={"url": CLOUD_OAUTH_GOOGLE},
        )

    async def _discover_and_create(self, errors: dict[str, str]) -> ConfigFlowResult:
        """Hent enhetslista med innlogget nøkkel, og la brukeren velge ovnene."""
        cloud = AdaxCloud(async_get_clientsession(self.hass))
        try:
            devices = await cloud.heaters(self._login_id, self._private_key)
        except AdaxCloudError:
            return self.async_abort(reason="cannot_fetch")
        if not devices:
            return self.async_abort(reason="no_heaters")

        await self.async_set_unique_id(str(self._login_id))
        self._abort_if_unique_id_configured()
        self._devices = devices
        return await self.async_step_select()

    @staticmethod
    def _key(device: dict) -> str:
        return str(device["id"]) if device.get("id") is not None else device["host"]

    async def async_step_select(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Velg hvilke enheter som er ovner (alle er forhåndsvalgt; fjern f.eks. smartplugger)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            chosen = set(user_input[CONF_HEATERS])
            heaters = [d for d in self._devices if self._key(d) in chosen]
            if heaters:
                return self._create(heaters)
            errors["base"] = "none_selected"

        options = {
            self._key(d): d["name"] if d.get("type") is None else f"{d['name']} (type {d['type']})"
            for d in self._devices
        }
        default = [self._key(d) for d in self._devices]
        schema = vol.Schema({vol.Required(CONF_HEATERS, default=default): cv.multi_select(options)})
        return self.async_show_form(step_id="select", data_schema=schema, errors=errors)

    def _create(self, heaters: list[dict]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=f"Adax lokal ({len(heaters)} ovner)",
            data={
                CONF_HEATERS: [
                    {
                        CONF_HOST: h["host"],
                        CONF_PASSWORD: h["password"],
                        CONF_NAME: h["name"],
                        # Adax-id gir stabil unique_id selv om IP endres; IP som reserve.
                        CONF_UID: self._key(h),
                    }
                    for h in heaters
                ]
            },
        )
