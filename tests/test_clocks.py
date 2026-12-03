"""Orologi (programmi settimanali) e calendario stagionale."""
from datetime import date, datetime, time

import pytest

from custom_components.setecna import clocks as K
from custom_components.setecna.clock_editor import clock_names
from .common import load_raw


@pytest.fixture(scope="module")
def raw():
    return load_raw()


def test_slot_roundtrip():
    s = K.Slot(K.MODE_COMFORT, time(6, 30))
    enc = K.encode_slot(s)
    assert enc == str(3 * 2048 + 6 * 64 + 30)
    assert K.decode_slot(enc) == s
    assert K.encode_slot(K.Slot(K.MODE_UNUSED, None)) == "0"
    assert not K.decode_slot("0").used
    assert not K.decode_slot("99999").used  # modo fuori range → vuota
    assert not K.decode_slot(None).used


def test_normalize_orders_and_dedups():
    a = K.Slot(K.MODE_ECO, time(22, 0))
    b = K.Slot(K.MODE_COMFORT, time(6, 0))
    b2 = K.Slot(K.MODE_OFF, time(6, 0))
    out = K.normalize([a, b, b2])
    assert out[:2] == [b2, a] and len(out) == K.SLOTS and not out[2].used


def test_program_writes_only_changes():
    raw = {K.slot_key(1, 0, 0): K.encode_slot(K.Slot(K.MODE_COMFORT, time(6, 0)))}
    slots = [K.Slot(K.MODE_COMFORT, time(6, 0)), K.Slot(K.MODE_ECO, time(22, 0))]
    w = K.program_writes(raw, 1, [0], slots)
    assert K.slot_key(1, 0, 0) not in w             # invariata → non riscritta
    assert w[K.slot_key(1, 0, 1)] == K.encode_slot(slots[1])
    assert len(w) == K.SLOTS - 1


def test_snapshot_clocks(raw):
    assert clock_names(raw) == {1: "Zona giorno", 2: "Zona notte", 3: "Bagno", 4: "VMC",
                                5: "Studio", 6: "Fancoil Taverna", 7: "Fancoil Magaz"}
    prog = K.week_program(raw, 1)
    assert list(prog) == K.DAY_LABELS
    # il programma riletto e riscritto non produce scritture
    for d in range(K.DAYS):
        assert K.program_writes(raw, 1, [d], K.day_slots(raw, 1, d)) == {}


def test_schedule_consistency(raw):
    now = datetime(2026, 12, 3, 12, 0)
    nxt = K.next_change(raw, 1, now)
    if nxt is not None:
        assert nxt[0] > now and nxt[1] in (K.MODE_OFF, K.MODE_ECO, K.MODE_COMFORT)
    segs = K.segments(raw, 1, now, now.replace(day=10))
    for (s0, e0, _), (s1, _e1, _) in zip(segs, segs[1:]):
        assert e0 == s1  # segmenti contigui


def test_season_slots(raw):
    s = K.decode_season(raw[K.season_key(1)])
    assert (s.day, s.month, s.clima, s.acs) == (15, 10, 1, True)  # 15/10 inverno + ACS
    assert K.decode_season(K.encode_season(s)) == s
    assert K.encode_season(K.SeasonSlot(0, 1, 0, False, False)) == "0"
    assert K.season_date(s, date(2026, 12, 3)) == date(2027, 10, 15)
    assert K.season_date(s, date(2026, 10, 15)) == date(2026, 10, 15)
