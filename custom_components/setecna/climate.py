"""Climate per-zona Setecna (porting di models/climate.go).

Una entità termostato per zona abilitata: temperatura corrente Z{i}_TEMP,
banda comfort/economy stagionale (estate=CS/ES, inverno=EW/CW), preset da
Z{i}_FORCING, umidità Z{i}_RH/SET_RH se presente.
"""
from __future__ import annotations
from homeassistant.components.climate import (
    ClimateEntity, ClimateEntityFeature, HVACMode, HVACAction, PRESET_NONE)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .const import DOMAIN, CONF_SYSTEM_ID
from .entity import SetecnaExtraEntity
from .model.catalog import ZONE_SET_MAX, ZONE_SET_MIN
from .model.codec import d10, e10
from .model.system import FORCING, FORCING_AUTOMATIC, FORCING_OFF, SystemView

# preset = forzatura della zona (stesse etichette del select Z{i}_FORCING), "none" = automatico
_FORCING_TO_PRESET = {raw: PRESET_NONE if raw == FORCING_AUTOMATIC else label
                      for raw, label in FORCING.items()}
_PRESET_TO_FORCING = {preset: raw for raw, preset in _FORCING_TO_PRESET.items()}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coord = hass.data[DOMAIN][entry.entry_id]
    sid = entry.data[CONF_SYSTEM_ID]
    view = SystemView(coord.data)
    # solo le zone che regolano: le sonde di sola lettura non hanno setpoint
    add(SetecnaZoneClimate(coord, sid, z, view.zone_has_humidity(z)) for z in view.regulated_zones())


class SetecnaZoneClimate(SetecnaExtraEntity, ClimateEntity):
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_min_temp = ZONE_SET_MIN
    _attr_max_temp = ZONE_SET_MAX
    _attr_min_humidity = 45
    _attr_max_humidity = 75
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.COOL, HVACMode.OFF]
    _attr_preset_modes = list(_FORCING_TO_PRESET.values())
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, coordinator, system_id: str, zone: int, has_humidity: bool) -> None:
        name = SystemView(coordinator.data).zone_label(zone) or f"Zone {zone}"
        super().__init__(coordinator, system_id, f"zone_{zone}", name)
        self._z = zone
        self._has_rh = has_humidity
        feats = ClimateEntityFeature.TARGET_TEMPERATURE_RANGE | ClimateEntityFeature.PRESET_MODE
        if has_humidity:
            feats |= ClimateEntityFeature.TARGET_HUMIDITY
        self._attr_supported_features = feats

    # --- helpers ---
    @property
    def _summer(self) -> bool:
        return SystemView(self._d).is_summer

    def _k(self, suffix: str) -> str:
        return f"Z{self._z}_{suffix}"

    @property
    def _low_key(self) -> str:
        return self._k("SET_CS") if self._summer else self._k("SET_EW")

    @property
    def _high_key(self) -> str:
        return self._k("SET_ES") if self._summer else self._k("SET_CW")

    # --- read ---
    @property
    def current_temperature(self):
        return d10(self._d.get(self._k("TEMP")))

    @property
    def current_humidity(self):
        return d10(self._d.get(self._k("RH"))) if self._has_rh else None

    @property
    def target_humidity(self):
        return d10(self._d.get(self._k("SET_RH"))) if self._has_rh else None

    @property
    def target_temperature_low(self):
        return d10(self._d.get(self._low_key))

    @property
    def target_temperature_high(self):
        return d10(self._d.get(self._high_key))

    @property
    def hvac_mode(self):
        if self._d.get(self._k("OUTPUT")) != "1":
            return HVACMode.OFF
        return HVACMode.COOL if self._summer else HVACMode.HEAT

    # --- deumidifica (PATCH 2026-09-03) ---
    @property
    def _deum_index(self) -> int:
        return SystemView(self._d).zone_dehumidifier(self._z)

    @property
    def _dehumidifying(self) -> bool:
        """True se la zona ha umidità sopra il setpoint e il suo deumidificatore sta lavorando."""
        if not self._has_rh:
            return False
        i = self._deum_index
        if i <= 0 or self._d.get(f"D{i}_OUTPUT_DEUM") != "1":
            return False
        rh, set_rh = d10(self._d.get(self._k("RH"))), d10(self._d.get(self._k("SET_RH")))
        return rh is not None and set_rh is not None and rh > set_rh

    @property
    def hvac_action(self):
        if self._d.get(self._k("OUTPUT")) == "1":
            return HVACAction.COOLING if self._summer else HVACAction.HEATING
        # Temperatura raggiunta ma umidità sopra target: il deumidificatore associato lavora
        # (e tiene attivi collettore + MAXA in economy) → mostriamo "deumidifica", non "idle".
        if self._dehumidifying:
            return HVACAction.DRYING
        return HVACAction.IDLE

    @property
    def extra_state_attributes(self):
        i = self._deum_index
        return {
            "deumidificatore": f"D{i}" if i else None,
            "deumidifica_attiva": self._dehumidifying,
            "temperatura_raggiunta": self._d.get(self._k("OUTPUT")) != "1",
        }

    @property
    def preset_mode(self):
        return _FORCING_TO_PRESET.get(self._d.get(self._k("FORCING")), PRESET_NONE)

    # --- write ---
    async def _push(self, key: str, raw: str) -> None:
        await self.coordinator.async_push(key, raw)

    async def async_set_temperature(self, **kwargs) -> None:
        low = kwargs.get("target_temp_low")
        high = kwargs.get("target_temp_high")
        if low is not None:
            await self._push(self._low_key, e10(low))
        if high is not None:
            await self._push(self._high_key, e10(high))

    async def async_set_humidity(self, humidity: int) -> None:
        if self._has_rh:
            await self._push(self._k("SET_RH"), e10(humidity))

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._push(self._k("FORCING"), _PRESET_TO_FORCING.get(preset_mode, FORCING_AUTOMATIC))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        # Il modo riscaldamento/raffrescamento segue la stagione del sistema
        # (non comandabile per-zona). OFF = preset "forced off".
        await self._push(self._k("FORCING"),
                         FORCING_OFF if hvac_mode == HVACMode.OFF else FORCING_AUTOMATIC)
