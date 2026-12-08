"""Time Setecna: ora delle 6 fasce dell'editor orologi."""
from __future__ import annotations
from datetime import time
from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .model.clocks import SLOTS
from .runtime import SetecnaConfigEntry, SetecnaData
from .entity import EditorEntity


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry, add: AddEntitiesCallback) -> None:
    data = entry.runtime_data
    if data.editor.names:
        add(EditorSlotTime(data, i) for i in range(SLOTS))


class EditorSlotTime(EditorEntity, TimeEntity):
    _attr_icon = "mdi:clock-outline"

    def __init__(self, data: SetecnaData, i: int) -> None:
        super().__init__(data, f"clock_editor_slot_{i + 1}_time",
                         f"Editor orologi fascia {i + 1} ora")
        self._i = i

    @property
    def native_value(self) -> time | None:
        return self._ed.times[self._i]

    async def async_set_value(self, value: time) -> None:
        self._ed.set_time(self._i, value)
