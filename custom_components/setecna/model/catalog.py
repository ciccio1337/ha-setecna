"""Catalogo parametri Setecna → entità HA.

Porting di models/attributes.go dell'addon Ingordigia. Ogni parametro porta con sé il
proprio Codec (lettura e scrittura), il tipo di entità e i metadati per HA.
Chiavi e nomi sono parte del contratto con le installazioni esistenti (unique_id,
entity_id): vedi tests/test_entity_catalog.py prima di cambiarli.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import circuits as circ
from .codec import BINARY, DIV10, INT, RAW, SDIV10, SIGNED_POWER, TIMESTAMP, UINT16, Codec, enum
from .system import FORCING, SEASON, SystemView

# limiti dei setpoint di zona (number e termostato)
ZONE_SET_MIN, ZONE_SET_MAX = 15, 30

# modo dell'orologio (MT{i}_MODE)
CAL_MODE = {"1": "off", "2": "economy", "3": "comfort"}
# forzatura velocità deumidificatore (D{i}_USER_SPEED_CONTROL)
FORCE_SPEED = {"0": "automatica", "1": "bassa", "2": "media", "3": "alta"}

# Z{i}_ZONE_MODE / C{i}_MODE: bitfield, bit 0-1 = off/antigelo/economy/comfort, bit 2 = forzato
CMODE = Codec("cmode", circ.mode_label, labels=tuple(circ.MODE_OPTIONS))
VOUTPUT = Codec("voutput", circ.valve_percent)
REGTYPE = Codec("regtype", circ.reg_type)


@dataclass
class ParamDef:
    key: str
    name: str
    entity_type: str                       # sensor|binary_sensor|number|select
    codec: Codec = RAW
    device_class: str | None = None
    unit: str | None = None
    state_class: str | None = None
    options: list[str] | None = None       # stati possibili (select ed enum)
    min: float | None = None
    max: float | None = None
    step: float | None = None
    zone: int | None = None                # indice zona

    def decode(self, raw) -> Any:
        """Valore grezzo → valore mostrato/usato da HA."""
        return self.codec.decode(raw)

    def encode(self, value) -> str:
        """Valore HA → valore grezzo da inviare (putmprop)."""
        return self.codec.encode(value)


def _temp(key, name, **kw):
    return ParamDef(key, name, "sensor", SDIV10, device_class="temperature", unit="°C",
                    state_class="measurement", **kw)


def _temp_num(key, name, mn, mx, step=0.1, **kw):
    return ParamDef(key, name, "number", SDIV10, device_class="temperature", unit="°C",
                    state_class="measurement", min=mn, max=mx, step=step, **kw)


def _humidity(key, name, **kw):
    return ParamDef(key, name, "sensor", DIV10, device_class="humidity", unit="%",
                    state_class="measurement", **kw)


def _binary(key, name, **kw):
    return ParamDef(key, name, "binary_sensor", BINARY, **kw)


def _enum_sensor(key, name, mapping, **kw):
    codec = enum(mapping)
    return ParamDef(key, name, "sensor", codec, device_class="enum", options=list(codec.labels), **kw)


def _select(key, name, mapping, **kw):
    codec = enum(mapping)
    return ParamDef(key, name, "select", codec, options=list(codec.labels), **kw)


def build_param_map(raw: dict[str, str]) -> dict[str, ParamDef]:
    """Costruisce la mappa Id→ParamDef di ciò che è configurato sull'impianto."""
    view = SystemView(raw)
    m: dict[str, ParamDef] = {}

    def put(p: ParamDef):
        m[p.key] = p

    # --- last update ---
    put(ParamDef("LAST_UPDATE", "Last update", "sensor", TIMESTAMP, device_class="timestamp"))

    # --- globals ---
    put(_binary("GLOBAL_ENABLE", "Global state"))
    put(_temp("GLOBAL_T_EXT", "Global external temperature"))
    # PATCH 2026-09-03: stagione scrivibile (estate/inverno) — usata dai profili "Fuori casa"
    put(_select("GLOBAL_SEASON", "Global season", SEASON))
    put(_binary("GLOBAL_DEICING", "Global de-ice state"))
    put(_temp("GLOBAL_EXPECTED_DEWP", "Global dewpoint"))
    put(_temp_num("GLOBAL_ZONE_T_HYST", "Global zone temperature hysteresis", 0.1, 1))
    put(ParamDef("GLOBAL_ZONE_RH_HYST", "Global zone humidity hysteresis", "number", DIV10,
                 device_class="humidity", unit="%", state_class="measurement",
                 min=1, max=5, step=0.1))
    put(_temp_num("GLOBAL_ZONE_DEICE_TRESH", "Global zone de-ice threshold", 6, 10))

    # --- domestic hot water ---
    put(_binary("ACS_MAIN_OUTPUT", "DHW state"))
    put(_binary("GLOBAL_ACS_ENABLE", "DHW enabled"))
    put(_temp("GLOBAL_T_ACS", "DHW temperature"))
    put(_temp("GLOBAL_SET_ACS", "DHW temperature setpoint"))
    put(_temp_num("ACS_SET_ECONOMY", "DHW economy setpoint", 30, 60))
    put(_temp_num("ACS_SET_COMFORT", "DHW comfort setpoint", 30, 60))
    put(_temp_num("ACS_SET_HYST", "DHW setpoint hysteresis", 0, 10))
    put(_temp_num("ACS_SET_DELTA", "DHW second stage deviation", 0, 10))

    # --- ingressi analogici, digitali e allarmi ---
    for i in range(1, 9):
        if view.has(f"FAIN{i}_TEMP"):
            put(_temp(f"FAIN{i}_TEMP", f"Analog input {i}"))
    for i in range(1, 9):
        put(_binary(f"FDIN{i}_STATUS", f"Digital input {i}"))
    for i in range(1, 6):
        put(_binary(f"FALDIN{i}_STATUS", f"Alarm {i}"))

    # --- zones ---
    for i in view.zones():
        put(_temp(f"Z{i}_TEMP", f"Zone {i} temperature", zone=i))
        if not view.zone_regulated(i):
            # sonda che legge ma non pilota (es. touchscreen spostato a "Ripostiglio")
            if view.zone_has_humidity(i):
                put(_humidity(f"Z{i}_RH", f"Zone {i} humidity", zone=i))
            continue
        put(_binary(f"Z{i}_OUTPUT", f"Zone {i} state", zone=i))
        # Z{i}_ZONE_MODE è un bitfield come C{i}_MODE (verificato: 19/147 → comfort,
        # 2 → economy, 4 → off forzato)
        put(ParamDef(f"Z{i}_ZONE_MODE", f"Zone {i} mode", "sensor", CMODE, device_class="enum",
                     options=list(CMODE.labels), zone=i))
        put(_temp(f"Z{i}_ZONE_SET", f"Zone {i} setpoint", zone=i))
        put(_select(f"Z{i}_FORCING", f"Zone {i} preset", FORCING, zone=i))
        put(_temp_num(f"Z{i}_SET_CW", f"Zone {i} C.W. setpoint", ZONE_SET_MIN, ZONE_SET_MAX, zone=i))
        put(_temp_num(f"Z{i}_SET_EW", f"Zone {i} E.W. setpoint", ZONE_SET_MIN, ZONE_SET_MAX, zone=i))
        put(_temp_num(f"Z{i}_SET_CS", f"Zone {i} C.S. setpoint", ZONE_SET_MIN, ZONE_SET_MAX, zone=i))
        put(_temp_num(f"Z{i}_SET_ES", f"Zone {i} E.S. setpoint", ZONE_SET_MIN, ZONE_SET_MAX, zone=i))
        if view.zone_has_humidity(i):
            put(_humidity(f"Z{i}_RH", f"Zone {i} humidity", zone=i))
            put(ParamDef(f"Z{i}_SET_RH", f"Zone {i} humidity setpoint", "number", DIV10,
                         device_class="humidity", unit="%", state_class="measurement",
                         min=40, max=70, step=0.1, zone=i))

    # --- circuiti --- nome dal descrittore C{i}_DESCR
    # (le chiavi C{i}_TEMP/C{i}_SET restano quelle di prima: stessi unique_id)
    for i in view.circuits():
        cn = f"Circuito {view.label(f'C{i}_DESCR') or i}"
        put(ParamDef(f"C{i}_MODE", f"{cn} modo", "sensor", CMODE, device_class="enum",
                     options=list(CMODE.labels)))
        if view.has(f"C{i}_TEMP"):
            put(_temp(f"C{i}_TEMP", f"{cn} temperatura mandata"))
        put(_temp(f"C{i}_SET", f"{cn} set mandata"))
        if view.has(f"C{i}_RET_TEMP"):
            put(_temp(f"C{i}_RET_TEMP", f"{cn} temperatura ritorno"))
        put(ParamDef(f"C{i}_OUTPUT", f"{cn} apertura valvola", "sensor", VOUTPUT, unit="%",
                     state_class="measurement"))
        put(ParamDef(f"C{i}_CCW_TYPE", f"{cn} regolazione invernale", "sensor", REGTYPE))
        put(ParamDef(f"C{i}_CCS_TYPE", f"{cn} regolazione estiva", "sensor", REGTYPE))
        # limite di sicurezza mandata dell'impianto (C{i}_LIMIT_TEMP), se configurato
        lim = circ.d10(raw.get(f"C{i}_LIMIT_TEMP")) or 0
        hi_w = lim if lim >= 20 else 80
        put(_temp_num(f"C{i}_WINTER_CORR", f"{cn} correzione inverno", -10, 10, step=0.5))
        put(_temp_num(f"C{i}_SUMMER_CORR", f"{cn} correzione estate", -10, 10, step=0.5))
        for se, lvl in circ.CURVE_KEYS:
            for key, x in circ.curve_param_keys(i, se, lvl):
                fixed = key.endswith("_M")
                lbl = (f"{cn} curva {circ.SEASON_LABEL[se]} {lvl} "
                       + ("esterna -10 (punto fisso)" if fixed else f"esterna {x:+d}"))
                mn, mx = (5, 30) if se == "summer" else (10, hi_w)
                put(_temp_num(key, lbl, mn, mx, step=0.5))

    # --- sorgenti ---
    for i in view.sources():
        put(_binary(f"S{i}_ENABLED", f"Source {i} enabled"))
        put(_binary(f"S{i}_OUTPUT", f"Source {i} state"))
        put(_binary(f"S{i}_AUXOUTPUT", f"Source {i} auxiliary state"))

    # --- deumidificatori ---
    fan_speeds = {"LOW": "low", "MED": "medium", "HIGH": "high",
                  "BOOST": "boost", "ECONOMY": "economy", "COMFORT": "comfort"}
    for i in view.dehumidifiers():
        # nome reale dal descrittore (come il portale), es. "VMC", "Cucina"
        nm = view.label(f"D{i}_DESCR") or f"Deumidificatore {i}"
        put(_binary(f"D{i}_OUTPUT_DEUM", f"{nm} deumidificazione"))
        put(_binary(f"D{i}_OUTPUT_RENEW", f"{nm} rinnovo aria"))
        put(_binary(f"D{i}_OUTPUT_VALV", f"{nm} valvola acqua"))
        put(_binary(f"D{i}_OUTPUT_INTG", f"{nm} integrazione"))
        put(ParamDef(f"D{i}_REQ", f"{nm} richiesta", "sensor", state_class="measurement"))
        # velocità corrente del ventilatore (uscita 0-10V; 65535 = uscita non configurata).
        # Stessa scala delle portate D{i}_SPEED_*: l'unità dipende da come l'installatore
        # ha configurato il dispositivo (m³/h su una VMC, % su un fancoil) → nessuna unità qui.
        if raw.get(f"D{i}_OUTPUT_010", "65535") != "65535":
            put(ParamDef(f"D{i}_OUTPUT_010", f"{nm} velocità corrente", "sensor", UINT16,
                         state_class="measurement"))
        put(_select(f"D{i}_USER_SPEED_CONTROL", f"{nm} forzatura velocità", FORCE_SPEED))
        # portate solo se realmente configurate (0/254/255 = non usate). Valore grezzo così
        # come impostato sulla centralina (byte, 254/255 riservati): % per un ventilatore
        # (es. MTIO0300: 50/70/100), m³/h per una VMC (es. 60/80/140) → nessuna unità.
        for code, lbl in fan_speeds.items():
            key = f"D{i}_SPEED_{code}"
            if raw.get(key, "0") not in ("0", "254", "255"):
                put(ParamDef(key, f"{nm} velocità {lbl}", "number", INT,
                             state_class="measurement", min=0, max=253, step=5))

    # --- contatori di energia (solo se configurati: DESCR != 0) ---
    for i in view.energy_meters():
        put(ParamDef(f"EM{i}_INSTANT", f"Energy meter {i} power", "sensor", SIGNED_POWER,
                     device_class="power", unit="kW", state_class="measurement"))
        put(ParamDef(f"EM{i}_ACCLO", f"Energy meter {i} total energy import", "sensor", DIV10,
                     device_class="energy", unit="kWh", state_class="total_increasing"))
        if i == 4:
            put(ParamDef(f"EM{i}_ACC2LO", f"Energy meter {i} total energy export", "sensor", DIV10,
                         device_class="energy", unit="kWh", state_class="total_increasing"))

    # --- orologi --- nome reale dal descrittore MTx_DESCR
    for i in view.clocks():
        cn = f"Orologio {view.label(f'MT{i}_DESCR') or i}"
        put(_enum_sensor(f"MT{i}_MODE", f"{cn} modo attuale", CAL_MODE))
        put(_select(f"MT{i}_FORCING", f"{cn} forzatura", FORCING))

    return m
