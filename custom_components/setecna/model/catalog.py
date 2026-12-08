"""Catalogo parametri Setecna → entità HA.

Porting di models/attributes.go dell'addon Ingordigia. Ogni parametro porta con sé il
proprio Codec (lettura e scrittura), il tipo di entità e i metadati per HA.
Le chiavi sono parte del contratto con le installazioni esistenti (unique_id → entity_id,
storico): vedi tests/test_entity_catalog.py prima di cambiarle. I nomi mostrati non stanno
qui ma nelle traduzioni (translations/*.json → entity.<piattaforma>.<tkey>.name), con i
segnaposto in `ph` (nomi di zone, circuiti, deumidificatori e orologi presi dal portale).
"""
from __future__ import annotations

from dataclasses import dataclass, field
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
    tkey: str                              # translation_key del nome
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
    ph: dict[str, str] = field(default_factory=dict)  # segnaposto del nome

    def decode(self, raw) -> Any:
        """Valore grezzo → valore mostrato/usato da HA."""
        return self.codec.decode(raw)

    def encode(self, value) -> str:
        """Valore HA → valore grezzo da inviare (putmprop)."""
        return self.codec.encode(value)


def _temp(key, tkey, **kw):
    return ParamDef(key, tkey, "sensor", SDIV10, device_class="temperature", unit="°C",
                    state_class="measurement", **kw)


def _temp_num(key, tkey, mn, mx, step=0.1, **kw):
    return ParamDef(key, tkey, "number", SDIV10, device_class="temperature", unit="°C",
                    state_class="measurement", min=mn, max=mx, step=step, **kw)


def _humidity(key, tkey, **kw):
    return ParamDef(key, tkey, "sensor", DIV10, device_class="humidity", unit="%",
                    state_class="measurement", **kw)


def _binary(key, tkey, **kw):
    return ParamDef(key, tkey, "binary_sensor", BINARY, **kw)


def _enum_sensor(key, tkey, mapping, **kw):
    codec = enum(mapping)
    return ParamDef(key, tkey, "sensor", codec, device_class="enum", options=list(codec.labels), **kw)


def _select(key, tkey, mapping, **kw):
    codec = enum(mapping)
    return ParamDef(key, tkey, "select", codec, options=list(codec.labels), **kw)


# (stagione, livello) → chiave di traduzione dei punti della curva climatica
_CURVE_TKEY = {("winter", "comfort"): "curve_winter_comfort", ("winter", "economy"): "curve_winter_economy",
               ("summer", "comfort"): "curve_summer_comfort", ("summer", "economy"): "curve_summer_economy"}
# portate dei deumidificatori D{i}_SPEED_<code>
_FAN_SPEEDS = {"LOW": "speed_low", "MED": "speed_medium", "HIGH": "speed_high",
               "BOOST": "speed_boost", "ECONOMY": "speed_economy", "COMFORT": "speed_comfort"}


def build_param_map(raw: dict[str, str]) -> dict[str, ParamDef]:
    """Costruisce la mappa Id→ParamDef di ciò che è configurato sull'impianto."""
    view = SystemView(raw)
    m: dict[str, ParamDef] = {}

    def put(p: ParamDef):
        m[p.key] = p

    # --- last update ---
    put(ParamDef("LAST_UPDATE", "last_update", "sensor", TIMESTAMP, device_class="timestamp"))

    # --- globals ---
    put(_binary("GLOBAL_ENABLE", "system_state"))
    put(_temp("GLOBAL_T_EXT", "outdoor_temperature"))
    # PATCH 2026-09-03: stagione scrivibile (estate/inverno) — usata dai profili "Fuori casa"
    put(_select("GLOBAL_SEASON", "season", SEASON))
    put(_binary("GLOBAL_DEICING", "deicing"))
    put(_temp("GLOBAL_EXPECTED_DEWP", "dew_point"))
    put(_temp_num("GLOBAL_ZONE_T_HYST", "zone_temperature_hysteresis", 0.1, 1))
    put(ParamDef("GLOBAL_ZONE_RH_HYST", "zone_humidity_hysteresis", "number", DIV10,
                 device_class="humidity", unit="%", state_class="measurement",
                 min=1, max=5, step=0.1))
    put(_temp_num("GLOBAL_ZONE_DEICE_TRESH", "zone_deice_threshold", 6, 10))

    # --- domestic hot water ---
    put(_binary("ACS_MAIN_OUTPUT", "dhw_state"))
    put(_binary("GLOBAL_ACS_ENABLE", "dhw_enabled"))
    put(_temp("GLOBAL_T_ACS", "dhw_temperature"))
    put(_temp("GLOBAL_SET_ACS", "dhw_setpoint"))
    put(_temp_num("ACS_SET_ECONOMY", "dhw_economy_setpoint", 30, 60))
    put(_temp_num("ACS_SET_COMFORT", "dhw_comfort_setpoint", 30, 60))
    put(_temp_num("ACS_SET_HYST", "dhw_hysteresis", 0, 10))
    put(_temp_num("ACS_SET_DELTA", "dhw_second_stage_deviation", 0, 10))

    # --- ingressi analogici, digitali e allarmi ---
    for i in range(1, 9):
        if view.has(f"FAIN{i}_TEMP"):
            put(_temp(f"FAIN{i}_TEMP", "analog_input", ph={"index": str(i)}))
    for i in range(1, 9):
        put(_binary(f"FDIN{i}_STATUS", "digital_input", ph={"index": str(i)}))
    for i in range(1, 6):
        put(_binary(f"FALDIN{i}_STATUS", "alarm", ph={"index": str(i)}))

    # --- zones --- nome della zona dal portale (Z{i}_DESCR)
    zone_names = view.zone_names()
    for i in view.zones():
        z = {"zone": zone_names[i]}
        put(_temp(f"Z{i}_TEMP", "zone_temperature", zone=i, ph=z))
        if not view.zone_regulated(i):
            # sonda che legge ma non pilota (es. touchscreen spostato a "Ripostiglio")
            if view.zone_has_humidity(i):
                put(_humidity(f"Z{i}_RH", "zone_humidity", zone=i, ph=z))
            continue
        put(_binary(f"Z{i}_OUTPUT", "zone_state", zone=i, ph=z))
        # Z{i}_ZONE_MODE è un bitfield come C{i}_MODE (verificato: 19/147 → comfort,
        # 2 → economy, 4 → off forzato)
        put(ParamDef(f"Z{i}_ZONE_MODE", "zone_mode", "sensor", CMODE, device_class="enum",
                     options=list(CMODE.labels), zone=i, ph=z))
        put(_temp(f"Z{i}_ZONE_SET", "zone_setpoint", zone=i, ph=z))
        put(_select(f"Z{i}_FORCING", "zone_forcing", FORCING, zone=i, ph=z))
        # C/E = comfort/economy, W/S = inverno/estate
        put(_temp_num(f"Z{i}_SET_CW", "zone_setpoint_comfort_winter", ZONE_SET_MIN, ZONE_SET_MAX, zone=i, ph=z))
        put(_temp_num(f"Z{i}_SET_EW", "zone_setpoint_economy_winter", ZONE_SET_MIN, ZONE_SET_MAX, zone=i, ph=z))
        put(_temp_num(f"Z{i}_SET_CS", "zone_setpoint_comfort_summer", ZONE_SET_MIN, ZONE_SET_MAX, zone=i, ph=z))
        put(_temp_num(f"Z{i}_SET_ES", "zone_setpoint_economy_summer", ZONE_SET_MIN, ZONE_SET_MAX, zone=i, ph=z))
        if view.zone_has_humidity(i):
            put(_humidity(f"Z{i}_RH", "zone_humidity", zone=i, ph=z))
            put(ParamDef(f"Z{i}_SET_RH", "zone_humidity_setpoint", "number", DIV10,
                         device_class="humidity", unit="%", state_class="measurement",
                         min=40, max=70, step=0.1, zone=i, ph=z))

    # --- circuiti --- nome dal descrittore C{i}_DESCR
    # (le chiavi C{i}_TEMP/C{i}_SET restano quelle di prima: stessi unique_id)
    for i in view.circuits():
        c = {"circuit": view.label(f"C{i}_DESCR") or str(i)}
        put(ParamDef(f"C{i}_MODE", "circuit_mode", "sensor", CMODE, device_class="enum",
                     options=list(CMODE.labels), ph=c))
        if view.has(f"C{i}_TEMP"):
            put(_temp(f"C{i}_TEMP", "circuit_flow_temperature", ph=c))
        put(_temp(f"C{i}_SET", "circuit_flow_setpoint", ph=c))
        if view.has(f"C{i}_RET_TEMP"):
            put(_temp(f"C{i}_RET_TEMP", "circuit_return_temperature", ph=c))
        put(ParamDef(f"C{i}_OUTPUT", "circuit_valve", "sensor", VOUTPUT, unit="%",
                     state_class="measurement", ph=c))
        put(ParamDef(f"C{i}_CCW_TYPE", "circuit_winter_regulation", "sensor", REGTYPE, ph=c))
        put(ParamDef(f"C{i}_CCS_TYPE", "circuit_summer_regulation", "sensor", REGTYPE, ph=c))
        # limite di sicurezza mandata dell'impianto (C{i}_LIMIT_TEMP), se configurato
        lim = circ.d10(raw.get(f"C{i}_LIMIT_TEMP")) or 0
        hi_w = lim if lim >= 20 else 80
        put(_temp_num(f"C{i}_WINTER_CORR", "circuit_winter_correction", -10, 10, step=0.5, ph=c))
        put(_temp_num(f"C{i}_SUMMER_CORR", "circuit_summer_correction", -10, 10, step=0.5, ph=c))
        for se, lvl in circ.CURVE_KEYS:
            for key, x in circ.curve_param_keys(i, se, lvl):
                fixed = key.endswith("_M")  # -10 °C esterni, o unico punto se a punto fisso
                tkey = _CURVE_TKEY[(se, lvl)] + ("_fixed" if fixed else "")
                mn, mx = (5, 30) if se == "summer" else (10, hi_w)
                put(_temp_num(key, tkey, mn, mx, step=0.5, ph={**c, "outdoor": f"{x:+d}"}))

    # --- sorgenti ---
    for i in view.sources():
        s = {"index": str(i)}
        put(_binary(f"S{i}_ENABLED", "source_enabled", ph=s))
        put(_binary(f"S{i}_OUTPUT", "source_state", ph=s))
        put(_binary(f"S{i}_AUXOUTPUT", "source_aux_state", ph=s))

    # --- deumidificatori --- nome reale dal descrittore (come il portale), es. "VMC", "Cucina"
    for i in view.dehumidifiers():
        d = {"device": view.label(f"D{i}_DESCR") or f"D{i}"}
        put(_binary(f"D{i}_OUTPUT_DEUM", "dehumidifier_dehumidification", ph=d))
        put(_binary(f"D{i}_OUTPUT_RENEW", "dehumidifier_air_renewal", ph=d))
        put(_binary(f"D{i}_OUTPUT_VALV", "dehumidifier_water_valve", ph=d))
        put(_binary(f"D{i}_OUTPUT_INTG", "dehumidifier_integration", ph=d))
        put(ParamDef(f"D{i}_REQ", "dehumidifier_request", "sensor", state_class="measurement", ph=d))
        # velocità corrente del ventilatore (uscita 0-10V; 65535 = uscita non configurata).
        # Stessa scala delle portate D{i}_SPEED_*: l'unità dipende da come l'installatore
        # ha configurato il dispositivo (m³/h su una VMC, % su un fancoil) → nessuna unità qui.
        if raw.get(f"D{i}_OUTPUT_010", "65535") != "65535":
            put(ParamDef(f"D{i}_OUTPUT_010", "dehumidifier_current_speed", "sensor", UINT16,
                         state_class="measurement", ph=d))
        put(_select(f"D{i}_USER_SPEED_CONTROL", "dehumidifier_speed_override", FORCE_SPEED, ph=d))
        # portate solo se realmente configurate (0/254/255 = non usate). Valore grezzo così
        # come impostato sulla centralina (byte, 254/255 riservati): % per un ventilatore
        # (es. MTIO0300: 50/70/100), m³/h per una VMC (es. 60/80/140) → nessuna unità.
        for code, tkey in _FAN_SPEEDS.items():
            key = f"D{i}_SPEED_{code}"
            if raw.get(key, "0") not in ("0", "254", "255"):
                put(ParamDef(key, f"dehumidifier_{tkey}", "number", INT,
                             state_class="measurement", min=0, max=253, step=5, ph=d))

    # --- contatori di energia (solo se configurati: DESCR != 0) ---
    for i in view.energy_meters():
        e = {"index": str(i)}
        put(ParamDef(f"EM{i}_INSTANT", "energy_meter_power", "sensor", SIGNED_POWER,
                     device_class="power", unit="kW", state_class="measurement", ph=e))
        put(ParamDef(f"EM{i}_ACCLO", "energy_meter_import", "sensor", DIV10,
                     device_class="energy", unit="kWh", state_class="total_increasing", ph=e))
        if i == 4:
            put(ParamDef(f"EM{i}_ACC2LO", "energy_meter_export", "sensor", DIV10,
                         device_class="energy", unit="kWh", state_class="total_increasing", ph=e))

    # --- orologi --- nome reale dal descrittore MTx_DESCR
    for i in view.clocks():
        k = {"clock": view.label(f"MT{i}_DESCR") or str(i)}
        put(_enum_sensor(f"MT{i}_MODE", "clock_mode", CAL_MODE, ph=k))
        put(_select(f"MT{i}_FORCING", "clock_forcing", FORCING, ph=k))

    return m
