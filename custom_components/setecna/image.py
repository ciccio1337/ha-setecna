"""Grafico della curva climatica di ogni circuito (immagine SVG generata dai parametri)."""
from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .model.circuits import curve_info, render_svg
from .runtime import SetecnaConfigEntry, SetecnaData
from .entity import SetecnaExtraEntity
from .model.system import SystemView


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry, add: AddEntitiesCallback) -> None:
    data = entry.runtime_data
    view = SystemView(data.coordinator.data)
    add(CircuitCurveImage(hass, data, i, view.label(f"C{i}_DESCR") or str(i))
        for i in view.circuits())


class CircuitCurveImage(SetecnaExtraEntity, ImageEntity):
    """Curva della stagione attiva (comfort + economy) con il punto di lavoro attuale."""

    _attr_content_type = "image/svg+xml"
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(self, hass, data: SetecnaData, circuit: int, name: str) -> None:
        SetecnaExtraEntity.__init__(self, data, f"circuit_{circuit}_curve",
                                    f"Circuito {name} curva climatica")
        ImageEntity.__init__(self, hass)
        self._circuit = circuit
        self._cname = name
        self._svg = render_svg(self._d, circuit, name)
        self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        svg = render_svg(self._d, self._circuit, self._cname)
        if svg != self._svg:  # nuova versione solo se il grafico cambia davvero
            self._svg = svg
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        return self._svg

    @property
    def extra_state_attributes(self):
        return {"circuito": self._circuit, **curve_info(self._d, self._circuit)}
