"""Vista tipizzata dei parametri grezzi: cosa è configurato sull'impianto.

Tutte le regole "questo elemento esiste?" e "che stagione è?" stanno qui, così catalogo
delle entità, termostati, servizi ed editor orologi rispondono allo stesso modo.
"""
from __future__ import annotations

from .codec import present
from .descriptors import descr_label

ZONE_IDS = range(1, 33)
CIRCUIT_IDS = range(1, 9)
CLOCK_IDS = range(1, 9)
DEHUMIDIFIER_IDS = range(1, 9)
SOURCE_IDS = range(1, 4)
ENERGY_METER_IDS = range(1, 5)
ANALOG_INPUT_IDS = range(1, 9)
DIGITAL_INPUT_IDS = range(1, 9)
ALARM_IDS = range(1, 6)

WINTER, SUMMER = "winter", "summer"
SEASON = {"0": WINTER, "1": SUMMER}  # GLOBAL_SEASON
# forzatura di zone (Z{i}_FORCING) e orologi (MT{i}_FORCING)
FORCING = {"0": "automatic", "1": "forced off", "2": "forced economy", "3": "forced comfort"}
FORCING_AUTOMATIC, FORCING_OFF = "0", "1"


def unique_names(names: dict[int, str]) -> dict[int, str]:
    """Nomi ripetuti resi univoci col numero: {1: "Camera", 2: "Camera"} → "Camera (1)", "Camera (2)"."""
    seen: dict[str, int] = {}
    for n in names.values():
        seen[n] = seen.get(n, 0) + 1
    return {i: (n if seen[n] == 1 else f"{n} ({i})") for i, n in names.items()}


def _set(v) -> bool:
    """Riferimento/descrittore configurato (0 o vuoto = non usato)."""
    return v not in ("0", "", None)


class SystemView:
    """Domande sull'impianto a partire dal dizionario {param_id: valore} del portale."""

    def __init__(self, raw: dict[str, str] | None) -> None:
        self.raw = raw or {}

    def has(self, key: str) -> bool:
        """Il parametro è stato letto davvero (non assente, non 32768/32769)."""
        return present(self.raw.get(key))

    # ---------------------------------------------------------------- stagione
    @property
    def season(self) -> str:
        return SUMMER if self.raw.get("GLOBAL_SEASON") == "1" else WINTER

    @property
    def is_summer(self) -> bool:
        return self.season == SUMMER

    # ------------------------------------------------------------------- zone
    def zones(self) -> list[int]:
        """Zone con una sonda associata (regolate o di sola lettura)."""
        return [i for i in ZONE_IDS if _set(self.raw.get(f"Z{i}_SENSOR_CHN"))]

    def zone_regulated(self, i: int) -> bool:
        """La zona pilota un circuito (CFG2 = circuito×16); 0 = sola sonda di lettura."""
        return self.raw.get(f"Z{i}_CFG2", "0") != "0"

    def regulated_zones(self) -> list[int]:
        return [i for i in self.zones() if self.zone_regulated(i)]

    def zone_label(self, i: int) -> str | None:
        return descr_label(self.raw, f"Z{i}_DESCR")

    def zone_names(self) -> dict[int, str]:
        """Nome di ogni zona dal portale (Z{i}_DESCR), univoco; "Z{i}" se non descritta."""
        return unique_names({i: self.zone_label(i) or f"Z{i}" for i in self.zones()})

    def zone_has_humidity(self, i: int) -> bool:
        return self.has(f"Z{i}_RH")

    def zone_dehumidifier(self, i: int) -> int:
        """Deumidificatore della zona (nibble basso di Z{i}_DEUM; 0 = nessuno).

        Il nibble alto è il deumidificatore per l'integrazione (es. 17 = D1/D1, 51 = D3/D3).
        """
        try:
            return int(self.raw.get(f"Z{i}_DEUM") or 0) & 0x0F
        except (TypeError, ValueError):
            return 0

    # ------------------------------------------------------- altri elementi
    def circuits(self) -> list[int]:
        return [i for i in CIRCUIT_IDS if _set(self.raw.get(f"C{i}_XREF"))]

    def clocks(self) -> list[int]:
        return [i for i in CLOCK_IDS if _set(self.raw.get(f"MT{i}_XREF"))]

    def dehumidifiers(self) -> list[int]:
        """Presenti se OUTPUT_DEUM != 255 (filtrare su SPEED_* escludeva i tipi on/off)."""
        return [i for i in DEHUMIDIFIER_IDS if self.raw.get(f"D{i}_OUTPUT_DEUM", "255") != "255"]

    def sources(self) -> list[int]:
        return [i for i in SOURCE_IDS if self.raw.get(f"S{i}_DESCR", "0") != "0"]

    def energy_meters(self) -> list[int]:
        return [i for i in ENERGY_METER_IDS if self.raw.get(f"EM{i}_DESCR", "0") != "0"]

    def label(self, key: str) -> str | None:
        """Nome dal descrittore `key` (es. C1_DESCR, MT2_DESCR, D3_DESCR)."""
        return descr_label(self.raw, key)
