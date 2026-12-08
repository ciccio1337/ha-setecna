"""Dati di una config entry caricata (entry.runtime_data)."""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .clock_editor import ClockEditor
from .coordinator import SetecnaCoordinator
from .model.catalog import ParamDef


@dataclass
class SetecnaData:
    """Tutto ciò che serve a piattaforme e servizi per un sistema Setecna."""

    system_id: str
    coordinator: SetecnaCoordinator
    editor: ClockEditor
    # catalogo calcolato una volta al setup: le entità di un impianto non cambiano
    # finché l'integrazione non viene ricaricata
    params: dict[str, ParamDef]


type SetecnaConfigEntry = ConfigEntry[SetecnaData]
