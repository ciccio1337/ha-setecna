"""Setup completo dell'integrazione in Home Assistant con il portale simulato."""
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.setecna.const import DOMAIN
from .common import load_raw

SID = "TGREG_TEST"


@pytest.fixture
def portal():
    """SetecnaClient finto: login ok, fetch = istantanea reale, push registrate."""
    raw = load_raw()
    raw["LAST_UPDATE"] = "2026-12-03T15:31:00+01:00"
    with patch("custom_components.setecna.api.SetecnaClient.login", AsyncMock()), \
         patch("custom_components.setecna.api.SetecnaClient.async_refresh_station", AsyncMock()), \
         patch("custom_components.setecna.api.SetecnaClient.fetch",
               AsyncMock(side_effect=lambda: dict(raw))), \
         patch("custom_components.setecna.api.SetecnaClient.push", AsyncMock()) as push:
        yield raw, push


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=SID, title=f"Setecna {SID}",
                            data={"system_id": SID, "username": "u@example.com", "password": "x"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _eid(hass, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{SID}_{key}")


async def test_setup_and_unload(hass: HomeAssistant, portal) -> None:
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    domains = {e.domain for e in ents}
    assert {"sensor", "binary_sensor", "number", "select", "climate", "calendar"} <= domains
    assert len(ents) > 300
    # nessuna entità parte già rotta
    broken = [e.entity_id for e in ents
              if (st := hass.states.get(e.entity_id)) is not None and st.state == "unavailable"]
    assert broken == []

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_zone_values(hass: HomeAssistant, portal) -> None:
    raw, _ = portal
    await _setup(hass)
    # modo zona (bitfield): Fancoil Taverna forzata spenta
    st = hass.states.get(_eid(hass, "sensor", "Z8_ZONE_MODE"))
    assert st.state == "off (forzato)"
    # setpoint comfort invernale in decimi → °C
    st = hass.states.get(_eid(hass, "number", "Z1_SET_CW"))
    assert float(st.state) == int(raw["Z1_SET_CW"]) / 10
    # valvola circuito 1 (-100 % grezzo) mostrata come 0 %
    assert raw["C1_OUTPUT"] == "49152"
    assert float(hass.states.get(_eid(hass, "sensor", "C1_OUTPUT")).state) == 0.0


async def test_write_setpoint(hass: HomeAssistant, portal) -> None:
    _, push = portal
    await _setup(hass)
    eid = _eid(hass, "number", "Z1_SET_CW")
    await hass.services.async_call("number", "set_value", {"entity_id": eid, "value": 21.5},
                                   blocking=True)
    push.assert_awaited_with("Z1_SET_CW", "215")
    assert float(hass.states.get(eid).state) == 21.5  # aggiornamento ottimistico


async def test_write_forcing(hass: HomeAssistant, portal) -> None:
    _, push = portal
    await _setup(hass)
    eid = _eid(hass, "select", "Z1_FORCING")
    await hass.services.async_call("select", "select_option",
                                   {"entity_id": eid, "option": "forced economy"}, blocking=True)
    push.assert_awaited_with("Z1_FORCING", "2")


async def test_set_clock_program_service(hass: HomeAssistant, portal) -> None:
    raw, push = portal
    await _setup(hass)
    await hass.services.async_call(DOMAIN, "set_clock_program", {
        "clock": "zona giorno", "days": ["mon"],
        "slots": [{"time": "06:30", "mode": "comfort"}, {"time": "22:00", "mode": "economy"}],
    }, blocking=True)
    writes = {c.args[0]: c.args[1] for c in push.await_args_list}
    assert writes.get("MT100", raw["MT100"]) == str(3 * 2048 + 6 * 64 + 30)
    assert writes.get("MT101", raw["MT101"]) == str(2 * 2048 + 22 * 64)
    assert all(k.startswith("MT10") for k in writes)  # solo lunedì dell'orologio 1
