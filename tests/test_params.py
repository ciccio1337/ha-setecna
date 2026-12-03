"""Mappa parametri → entità e trasformazioni valore/comando, sull'istantanea reale."""
import pytest

from custom_components.setecna import params as P
from .common import load_raw

ZONES = {1: "Soggiorno", 2: "Cucina", 3: "Matrimoniale", 4: "Camera", 5: "Cameretta",
         6: "Studio", 7: "Bagno", 8: "Fancoil Taverna", 9: "Fancoil Magaz"}


@pytest.fixture(scope="module")
def raw():
    return load_raw()


@pytest.fixture(scope="module")
def pmap(raw):
    return P.build_param_map(raw)


def test_zone_names(raw):
    assert {i: P.zone_label(raw, i) for i in ZONES} == ZONES
    assert all(P.zone_regulated(raw, i) for i in ZONES)


@pytest.mark.parametrize("code, expected", [
    (24, "Cucina"), (168, "Studio"), (42, "Camera 2"), (0, None),
])
def test_descr_label_fixed_table(code, expected):
    assert P.descr_label({"X_DESCR": str(code)}, "X_DESCR") == expected


def test_descr_label_free_names():
    raw = {"A": "247", "_FREEDESC8": "Fancoil Taverna", "B": "192", "_XFREEDESC1": "Ripostiglio"}
    assert P.descr_label(raw, "A") == "Fancoil Taverna"
    assert P.descr_label(raw, "B") == "Ripostiglio"


def test_zone_entities(pmap):
    for i in ZONES:
        assert pmap[f"Z{i}_TEMP"].entity_type == "sensor"
        assert pmap[f"Z{i}_ZONE_MODE"].transform == "cmode"
        assert pmap[f"Z{i}_FORCING"].entity_type == "select"
        for s in ("CW", "EW", "CS", "ES"):
            assert pmap[f"Z{i}_SET_{s}"].entity_type == "number"
    # umidità solo dove c'è la sonda (zone 1-6)
    assert {i for i in ZONES if f"Z{i}_RH" in pmap} == {1, 2, 3, 4, 5, 6}


def test_zone_mode_values(raw, pmap):
    modes = {i: P.display_value(pmap[f"Z{i}_ZONE_MODE"], raw[f"Z{i}_ZONE_MODE"]) for i in ZONES}
    assert modes[8] == modes[9] == "off (forzato)"
    assert all(m in pmap["Z1_ZONE_MODE"].options for m in modes.values())


def test_read_only_has_no_writable(raw):
    ro = P.build_param_map(raw, read_only=True)
    assert {p.entity_type for p in ro.values()} <= {"sensor", "binary_sensor"}
    assert ro.keys() == P.build_param_map(raw).keys()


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
    assert pmap["MT1_FORCING"].entity_type == "select"


def test_circuit_valve_entity(raw, pmap):
    p = pmap["C1_OUTPUT"]
    assert p.transform == "voutput" and p.unit == "%"
    assert P.display_value(p, raw["C1_OUTPUT"]) >= 0


@pytest.mark.parametrize("transform, raw_value, shown", [
    ("sdiv10", "215", 21.5), ("sdiv10", "65486", -5.0), ("sdiv10", "32768", None),
    ("div10", "555", 55.5), ("div10", "32769", None),
    ("mul10", "12", 120), ("binary", "1", True), ("binary", "0", False),
    ("signed_power", "150", 1.5), ("signed_power", "65386", -1.5),
    ("uint16", "65535", None), ("uint16", "120", 120),
    ("cmode", "6", "economy (forzato)"), ("sdiv10", "", None),
])
def test_display_value(transform, raw_value, shown):
    assert P.display_value(P.ParamDef("K", "K", "sensor", transform=transform), raw_value) == shown


def test_command_value_roundtrip():
    t = P.ParamDef("K", "K", "number", transform="sdiv10")
    assert P.command_value(t, 21.5) == "215"
    assert P.command_value(t, -5) == str(65536 - 50)  # int16 complemento a due
    assert P.display_value(t, P.command_value(t, -5)) == -5.0
    assert P.command_value(P.ParamDef("K", "K", "number", transform="div10"), 55.5) == "555"
    sel = P.ParamDef("K", "K", "select", transform="enum", enum_map=P.FORCING, cmd_map=P.FORCING_CMD)
    assert P.command_value(sel, "forced comfort") == "3"
    assert P.display_value(sel, "3") == "forced comfort"
