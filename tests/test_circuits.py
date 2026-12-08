"""Circuiti di mandata: decodifica valori, curve climatiche, grafico."""
import pytest

from custom_components.setecna.model import circuits as C
from custom_components.setecna.model.codec import d10, s16
from custom_components.setecna.model.system import SystemView
from .common import load_raw


@pytest.fixture
def raw():
    return load_raw()


@pytest.mark.parametrize("value, expected", [
    ("0", 0), ("150", 150), ("65535", -1), ("32770", -32766), (None, None), ("x", None),
])
def test_s16(value, expected):
    assert s16(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("215", 21.5), ("65486", -5.0), ("32768", None), ("32769", None), (None, None),
])
def test_d10(value, expected):
    assert d10(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("0", "off"), ("1", "antigelo"), ("2", "economy"), ("3", "comfort"),
    ("19", "comfort"), ("147", "comfort"), ("4", "off (forzato)"), ("7", "comfort (forzato)"),
    ("35", "comfort"), (None, None),
])
def test_mode_label(value, expected):
    assert C.mode_label(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("16384", 100.0), ("8192", 50.0), ("0", 0.0),
    ("49152", 0.0),           # -16384 = -100 %: chiusura comandata → 0 %
    (str(65536 - 20000), 0.0),  # -20000 = "CHIUSURA"
    (None, None),
])
def test_valve_percent_never_negative(value, expected):
    assert C.valve_percent(value) == expected


def test_reg_type():
    assert C.reg_type("0") == "punto fisso"
    assert C.reg_type("1") == "curva climatica"
    assert C.reg_type("8") == "da zona 1"
    assert C.reg_type("99") == "sconosciuto"
    assert C.reg_type(None) is None


def test_interpolate():
    pts = [(-10, 40.0), (0, 35.0), (10, 30.0), (20, 25.0)]
    assert C.interpolate(pts, -20) == 40.0   # costante oltre gli estremi
    assert C.interpolate(pts, 30) == 25.0
    assert C.interpolate(pts, 5) == 32.5
    assert C.interpolate(pts, 0) == 35.0
    assert C.interpolate([], 5) is None


def test_curve_fixed_point_is_flat():
    raw = {"C1_CCW_TYPE": "0", "C1_CCWC_M": "300", "C1_CCWC_0": "350",
           "C1_CCWC_10": "400", "C1_CCWC_20": "450"}
    assert C.curve(raw, 1, "winter", "comfort") == [(-10, 30.0), (20, 30.0)]


def test_curve_keys():
    assert C.curve_param_keys(2, "winter", "economy") == [
        ("C2_CCWE_M", -10), ("C2_CCWE_0", 0), ("C2_CCWE_10", 10), ("C2_CCWE_20", 20)]
    assert C.curve_param_keys(3, "summer", "comfort")[-1] == ("C3_CCSC_40", 40)


def test_snapshot_circuits(raw):
    assert SystemView(raw).circuits() == [1, 2, 3, 4]
    assert SystemView(raw).season == "winter"
    info = C.curve_info(raw, 2)
    assert info["stagione"] == "inverno"
    assert info["temperatura_esterna"] == d10(raw["GLOBAL_T_EXT"])
    assert len(info["curva_comfort"]) == 4
    # punto di lavoro = curva interpolata + correzione
    pts = C.curve(raw, 2, "winter", "comfort")
    expected = round(C.interpolate(pts, info["temperatura_esterna"]) + info["correzione"], 1)
    assert info["set_curva_comfort"] == expected


def test_render_svg(raw):
    import xml.etree.ElementTree as ET
    svg = C.render_svg(raw, 2, "Piano Primo").decode()
    ET.fromstring(svg)  # SVG ben formato
    assert "esterna 10.6" in svg
    # senza curva il nome compare nel messaggio, sempre escapato
    empty = C.render_svg({"C9_CCW_TYPE": "0"}, 9, "A <b>").decode()
    ET.fromstring(empty)
    assert "A &lt;b&gt;: curva non disponibile" in empty
