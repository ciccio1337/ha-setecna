"""Calendar Setecna: il programma settimanale di ogni orologio come eventi (sola lettura)."""
from __future__ import annotations
from datetime import datetime, timedelta
from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util
from .model.clocks import MODE_LABELS, segments
from .runtime import SetecnaConfigEntry, SetecnaData
from .entity import SetecnaExtraEntity


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry, add: AddEntitiesCallback) -> None:
    data = entry.runtime_data
    add(ClockCalendar(data, c, n) for c, n in data.editor.names.items())


class ClockCalendar(SetecnaExtraEntity, CalendarEntity):
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, data: SetecnaData, clock: int, name: str) -> None:
        super().__init__(data, f"clock_{clock}_calendar", "clock_calendar", {"clock": name})
        self._clock = clock
        self._label = name

    def _events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        start, end = dt_util.as_local(start), dt_util.as_local(end)
        return [
            CalendarEvent(start=a, end=b, summary=MODE_LABELS[m].capitalize(),
                          description=f"Orologio {self._label}")
            for a, b, m in segments(self._d, self._clock, start, end)
        ]

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        ev = self._events(now, now + timedelta(seconds=1))
        return ev[0] if ev else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime,
                               end_date: datetime) -> list[CalendarEvent]:
        return self._events(start_date, end_date)
