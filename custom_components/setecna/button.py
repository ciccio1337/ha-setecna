"""Button Setecna: applica / annulla le modifiche dell'editor orologi."""
from __future__ import annotations
import logging
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .runtime import SetecnaConfigEntry, SetecnaData
from .entity import EditorEntity

_LOGGER = logging.getLogger(__name__)

# (target, suffisso, nome, icona)
_APPLY = [
    ("day", "apply_day", "Editor orologi applica al giorno", "mdi:content-save"),
    ("weekdays", "apply_weekdays", "Editor orologi applica lun-ven", "mdi:briefcase-outline"),
    ("weekend", "apply_weekend", "Editor orologi applica sab-dom", "mdi:beach"),
    ("all", "apply_all", "Editor orologi applica a tutti i giorni", "mdi:calendar-sync"),
]


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry, add: AddEntitiesCallback) -> None:
    data = entry.runtime_data
    if data.editor.names:
        ents: list[ButtonEntity] = [EditorApplyButton(data, *a) for a in _APPLY]
        ents.append(EditorReloadButton(data))
        add(ents)


class EditorApplyButton(EditorEntity, ButtonEntity):
    def __init__(self, data: SetecnaData, target, suffix, name, icon) -> None:
        super().__init__(data, f"clock_editor_{suffix}", name)
        self._target = target
        self._attr_icon = icon

    async def async_press(self) -> None:
        n = await self._ed.apply(self._target)
        _LOGGER.info("Setecna orologio %s: %d fasce scritte (%s)",
                     self._ed.names.get(self._ed.clock), n, self._target)


class EditorReloadButton(EditorEntity, ButtonEntity):
    _attr_icon = "mdi:undo"

    def __init__(self, data: SetecnaData) -> None:
        super().__init__(data, "clock_editor_reload", "Editor orologi annulla modifiche")

    async def async_press(self) -> None:
        self._ed.reload()
