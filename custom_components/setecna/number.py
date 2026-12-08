"""Number Setecna (setpoint scrivibili)."""
from __future__ import annotations
from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .runtime import SetecnaConfigEntry, SetecnaData
from .entity import SetecnaEntity


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry, add: AddEntitiesCallback) -> None:
    data = entry.runtime_data
    pmap = data.params
    add(SetecnaNumber(data, p) for p in pmap.values() if p.entity_type == "number")


class SetecnaNumber(SetecnaEntity, NumberEntity):
    def __init__(self, data: SetecnaData, param) -> None:
        super().__init__(data, param)
        self._attr_device_class = param.device_class
        self._attr_native_unit_of_measurement = param.unit
        self._attr_native_min_value = param.min
        self._attr_native_max_value = param.max
        self._attr_native_step = param.step
        self._attr_mode = "box"

    @property
    def native_value(self):
        return self._param.decode(self._raw)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_push(self._param.key, self._param.encode(value))
