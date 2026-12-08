"""Codec dei valori del portale e SystemView."""
import pytest

from custom_components.setecna.model import codec as X
from custom_components.setecna.model.catalog import CMODE
from custom_components.setecna.model.descriptors import descr_label
from custom_components.setecna.model.system import SystemView
from .common import load_raw


@pytest.mark.parametrize("codec, raw_value, shown", [
    (X.SDIV10, "215", 21.5), (X.SDIV10, "65486", -5.0), (X.SDIV10, "32768", None),
    (X.DIV10, "555", 55.5), (X.DIV10, "32769", None),
    (X.MUL10, "12", 120), (X.BINARY, "1", True), (X.BINARY, "0", False),
    (X.SIGNED_POWER, "150", 1.5), (X.SIGNED_POWER, "65386", -1.5),
    (X.UINT16, "65535", None), (X.UINT16, "120", 120),
    (CMODE, "6", "economy (forzato)"), (X.SDIV10, "", None), (X.SDIV10, None, None),
    (X.DIV10, "abc", None), (X.RAW, "7", "7"),
])
def test_decode(codec, raw_value, shown):
    assert codec.decode(raw_value) == shown


def test_encode():
    assert X.SDIV10.encode(21.5) == "215"
    assert X.SDIV10.encode(-5) == str(65536 - 50)  # int16 complemento a due
    assert X.SDIV10.decode(X.SDIV10.encode(-5)) == -5.0
    assert X.DIV10.encode(55.5) == "555"
    assert X.MUL10.encode(120) == "12"
    assert X.RAW.encode(60) == "60"
    assert X.INT.encode(70.0) == "70" and X.INT.encode(69.6) == "70"
    assert X.INT.decode("70") == "70"  # lettura invariata (stato e storico identici)


def test_enum():
    e = X.enum({"0": "automatica", "1": "bassa"})
    assert e.labels == ("automatica", "bassa")
    assert e.decode("1") == "bassa" and e.decode("9") == "9"
    assert e.encode("bassa") == "1" and e.encode("sconosciuta") == "0"


@pytest.mark.parametrize("code, expected", [
    (24, "Cucina"), (168, "Studio"), (42, "Camera 2"), (0, None),
])
def test_descr_label_fixed_table(code, expected):
    assert descr_label({"X_DESCR": str(code)}, "X_DESCR") == expected


def test_descr_label_free_names():
    raw = {"A": "247", "_FREEDESC8": "Fancoil Taverna", "B": "192", "_XFREEDESC1": "Ripostiglio"}
    assert descr_label(raw, "A") == "Fancoil Taverna"
    assert descr_label(raw, "B") == "Ripostiglio"


def test_system_view_snapshot():
    v = SystemView(load_raw())
    names = {i: v.zone_label(i) for i in v.zones()}
    assert names == {1: "Soggiorno", 2: "Cucina", 3: "Matrimoniale", 4: "Camera", 5: "Cameretta",
                     6: "Studio", 7: "Bagno", 8: "Fancoil Taverna", 9: "Fancoil Magaz"}
    assert v.regulated_zones() == v.zones()
    assert [i for i in v.zones() if v.zone_has_humidity(i)] == [1, 2, 3, 4, 5, 6]
    assert v.season == "winter" and not v.is_summer
    assert v.circuits() == [1, 2, 3, 4]
    assert v.dehumidifiers() == [1, 2, 3, 4, 5]
    assert v.clocks() == [1, 2, 3, 4, 5, 6, 7]


def test_system_view_rules():
    v = SystemView({"Z1_SENSOR_CHN": "2", "Z1_CFG2": "0", "Z2_SENSOR_CHN": "0",
                    "Z3_SENSOR_CHN": "4", "Z3_CFG2": "16", "Z3_DEUM": "51", "Z3_RH": "32768",
                    "GLOBAL_SEASON": "1"})
    assert v.zones() == [1, 3] and v.regulated_zones() == [3]
    assert v.zone_dehumidifier(3) == 3 and v.zone_dehumidifier(1) == 0
    assert not v.zone_has_humidity(3)  # 32768 = sonda assente
    assert v.is_summer
    assert SystemView(None).zones() == []


def test_zone_names_unique():
    v = SystemView({"Z1_SENSOR_CHN": "1", "Z1_DESCR": "40", "Z2_SENSOR_CHN": "1", "Z2_DESCR": "40",
                    "Z3_SENSOR_CHN": "1", "Z3_DESCR": "24", "Z4_SENSOR_CHN": "1"})
    assert v.zone_names() == {1: "Camera (1)", 2: "Camera (2)", 3: "Cucina", 4: "Z4"}
