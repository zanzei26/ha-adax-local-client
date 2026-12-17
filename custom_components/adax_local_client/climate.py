"""Climate-entitet for en lokal Adax-ovn."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import AdaxLocalError
from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .coordinator import AdaxLocalCoordinator

# Under dette regnes ovnen som "av" (frostvakt). Effektvakta bruker 5 °C.
OFF_TEMP = 5.0

# HA 2026.x innførte native_*-navn for temperatur i klima-entiteter; de gamle
# navnene slutter å virke i HA 2027.11. Eldre HA kjenner ikke de nye, så vi
# velger variant etter hva den installerte HA-en har.
_NATIVE_TEMPS = hasattr(ClimateEntity, "native_current_temperature")


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinators: list[AdaxLocalCoordinator] = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(AdaxLocalClimate(c) for c in coordinators)


class AdaxLocalClimate(CoordinatorEntity[AdaxLocalCoordinator], ClimateEntity):
    """En Adax-panelovn styrt lokalt."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 0.5

    def __init__(self, coordinator: AdaxLocalCoordinator) -> None:
        super().__init__(coordinator)
        uid = coordinator.heater_uid
        self._attr_unique_id = f"adax_local_{uid}"
        self._comfort = 20.0
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            name=coordinator.heater_name,
            manufacturer="Adax",
            model="WiFi Heater (lokal)",
        )

    @property
    def _targ(self) -> float | None:
        data = self.coordinator.data or {}
        t = data.get("targTemp")
        return t / 100 if isinstance(t, (int, float)) else None

    @property
    def _curr(self) -> float | None:
        data = self.coordinator.data or {}
        t = data.get("currTemp")
        return t / 100 if isinstance(t, (int, float)) else None

    if _NATIVE_TEMPS:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

        @property
        def native_current_temperature(self) -> float | None:
            return self._curr

        @property
        def native_target_temperature(self) -> float | None:
            return self._targ

    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS

        @property
        def current_temperature(self) -> float | None:
            return self._curr

        @property
        def target_temperature(self) -> float | None:
            return self._targ

    @property
    def hvac_mode(self) -> HVACMode:
        t = self._targ
        if t is not None and t <= OFF_TEMP:
            return HVACMode.OFF
        return HVACMode.HEAT

    # Ingen hvac_action: ovnens lokale API sier ikke om reléet er på. Feltene
    # pow/energ i stat-svaret er udokumenterte og alltid 0, så de kan ikke brukes.

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        if temp > OFF_TEMP:
            self._comfort = temp
        await self._set_target(temp)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self._set_target(OFF_TEMP)
        else:
            cur = self._targ
            await self._set_target(cur if (cur and cur > OFF_TEMP) else self._comfort)

    async def _set_target(self, temp: float) -> None:
        """Send ny måltemperatur; vis lesbar feil i HA i stedet for traceback."""
        try:
            await self.coordinator.device.set_target(temp)
        except AdaxLocalError as err:
            raise HomeAssistantError(
                f"Kunne ikke sette temperatur på {self.coordinator.heater_name}: {err}"
            ) from err
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT)
