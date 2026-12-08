"""Binary sensor Setecna."""
from __future__ import annotations
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .runtime import SetecnaConfigEntry
from .entity import SetecnaEntity


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry, add: AddEntitiesCallback) -> None:
    data = entry.runtime_data
    pmap = data.params
    add(SetecnaBinarySensor(data, p) for p in pmap.values() if p.entity_type == "binary_sensor")


class SetecnaBinarySensor(SetecnaEntity, BinarySensorEntity):
    @property
    def is_on(self):
        return self._param.decode(self._raw)
