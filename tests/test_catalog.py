"""Catalogo parametri → entità, sull'istantanea reale."""
import pytest

from custom_components.setecna.model import catalog as P
from custom_components.setecna.model.system import FORCING
from .common import load_raw


@pytest.fixture(scope="module")
def raw():
    return load_raw()


@pytest.fixture(scope="module")
def pmap(raw):
    return P.build_param_map(raw)


ZONES = (1, 2, 3, 4, 5, 6, 7, 8, 9)


def test_zone_entities(pmap):
    for i in ZONES:
        assert pmap[f"Z{i}_TEMP"].entity_type == "sensor"
        assert pmap[f"Z{i}_ZONE_MODE"].codec is P.CMODE
        assert pmap[f"Z{i}_FORCING"].entity_type == "select"
        for s in ("CW", "EW", "CS", "ES"):
            assert pmap[f"Z{i}_SET_{s}"].entity_type == "number"
    # umidità solo dove c'è la sonda (zone 1-6)
    assert {i for i in ZONES if f"Z{i}_RH" in pmap} == {1, 2, 3, 4, 5, 6}


def test_zone_mode_values(raw, pmap):
    modes = {i: pmap[f"Z{i}_ZONE_MODE"].decode(raw[f"Z{i}_ZONE_MODE"]) for i in ZONES}
    assert modes[8] == modes[9] == "off (forzato)"
    assert all(m in pmap["Z1_ZONE_MODE"].options for m in modes.values())


def test_read_only_probe_zone():
    """Zona con sonda ma senza circuito (CFG2 = 0): solo temperatura e umidità."""
    raw = {"Z5_SENSOR_CHN": "3", "Z5_CFG2": "0", "Z5_TEMP": "201", "Z5_RH": "550", "Z5_FORCING": "0"}
    zone = {k for k, p in P.build_param_map(raw).items() if p.zone == 5}
    assert zone == {"Z5_TEMP", "Z5_RH"}


def test_dehumidifiers(pmap):
    names = {k: p.name for k, p in pmap.items() if k.endswith("_OUTPUT_DEUM")}
    assert names["D1_OUTPUT_DEUM"] == "VMC deumidificazione"
    assert names["D2_OUTPUT_DEUM"] == "Cucina deumidificazione"
    assert names["D3_OUTPUT_DEUM"] == "Studio deumidificazione"
    for k, p in pmap.items():  # portate senza unità e fino a 253
        if "_SPEED_" in k and p.entity_type == "number":
            assert p.unit is None and p.max == 253


def test_clocks(pmap):
    assert pmap["MT1_MODE"].name == "Orologio Zona giorno modo attuale"
    assert pmap["MT1_MODE"].options == ["off", "economy", "comfort"]
    assert pmap["MT1_FORCING"].entity_type == "select"


def test_circuit_valve_entity(raw, pmap):
    p = pmap["C1_OUTPUT"]
    assert p.codec is P.VOUTPUT and p.unit == "%"
    assert p.decode(raw["C1_OUTPUT"]) >= 0


def test_forcing_select(pmap):
    p = pmap["Z1_FORCING"]
    assert p.options == list(FORCING.values())
    assert p.encode("forced comfort") == "3"
    assert p.decode("3") == "forced comfort"


def test_setpoint_roundtrip(pmap):
    p = pmap["Z1_SET_CW"]
    assert (p.min, p.max) == (P.ZONE_SET_MIN, P.ZONE_SET_MAX)
    assert p.encode(21.5) == "215"
    assert p.decode(p.encode(21.5)) == 21.5
