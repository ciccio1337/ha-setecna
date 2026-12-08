"""Coordinator: scritture in sospeso, errori del portale, credenziali scadute; termostato."""
from unittest.mock import patch

import pytest

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.setecna import coordinator as coord_mod
from custom_components.setecna.api import SetecnaApiError, SetecnaAuthError
from custom_components.setecna.const import DOMAIN
from .common import SID, setup_integration


def _eid(hass, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{SID}_{key}")


class _Clock:
    """time.monotonic controllabile."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    c = _Clock()
    with patch.object(coord_mod.time, "monotonic", c):
        yield c


async def _set_number(hass, eid, value):
    await hass.services.async_call("number", "set_value", {"entity_id": eid, "value": value},
                                   blocking=True)


async def test_written_value_survives_early_poll(hass: HomeAssistant, portal, clock) -> None:
    """Il polling che arriva prima che il controller applichi il comando non lo 'annulla'."""
    raw, _ = portal
    entry = await setup_integration(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    eid = _eid(hass, "number", "Z1_SET_CW")
    before = float(hass.states.get(eid).state)
    await _set_number(hass, eid, before + 1)

    clock.now += 10
    await coord.async_refresh()  # il portale restituisce ancora il valore vecchio
    assert float(hass.states.get(eid).state) == before + 1

    raw["Z1_SET_CW"] = str(int((before + 1) * 10))  # il controller ha applicato
    await coord.async_refresh()
    assert float(hass.states.get(eid).state) == before + 1
    assert coord._pending == {}


async def test_unapplied_write_reverts_after_ttl(hass: HomeAssistant, portal, clock) -> None:
    """Se il controller scarta il comando, dopo PENDING_TTL si torna al valore reale."""
    entry = await setup_integration(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    eid = _eid(hass, "number", "Z1_SET_CW")
    before = float(hass.states.get(eid).state)
    await _set_number(hass, eid, before + 1)

    clock.now += coord_mod.PENDING_TTL + 1
    await coord.async_refresh()
    assert float(hass.states.get(eid).state) == before
    assert coord._pending == {}


async def test_push_failure_is_reported(hass: HomeAssistant, portal) -> None:
    """Comando non inviato: errore visibile all'utente e nessun valore ottimistico."""
    _, push = portal
    await setup_integration(hass)
    eid = _eid(hass, "number", "Z1_SET_CW")
    before = hass.states.get(eid).state
    push.side_effect = SetecnaApiError("portale giù")
    with pytest.raises(HomeAssistantError):
        await _set_number(hass, eid, 25)
    assert hass.states.get(eid).state == before


async def test_push_many_keeps_what_was_written(hass: HomeAssistant, portal) -> None:
    """Errore a metà di più scritture: le prime restano (sono già sulla centralina)."""
    _, push = portal
    entry = await setup_integration(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    push.side_effect = [None, SetecnaApiError("timeout")]
    with patch.object(coord_mod, "PUSH_INTERVAL", 0), pytest.raises(HomeAssistantError):
        await coord.async_push_many({"Z1_SET_CW": "230", "Z1_SET_EW": "170"})
    assert coord.data["Z1_SET_CW"] == "230"
    assert set(coord._pending) == {"Z1_SET_CW"}


async def test_network_error_marks_unavailable(hass: HomeAssistant, portal) -> None:
    from custom_components.setecna.api import SetecnaClient

    entry = await setup_integration(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    with patch.object(SetecnaClient, "fetch", side_effect=SetecnaApiError("timeout")):
        await coord.async_refresh()
    assert coord.last_update_success is False
    assert hass.states.get(_eid(hass, "sensor", "Z1_TEMP")).state == "unavailable"


async def test_auth_error_starts_reauth(hass: HomeAssistant, portal) -> None:
    from custom_components.setecna.api import SetecnaClient

    entry = await setup_integration(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    with patch.object(SetecnaClient, "fetch", side_effect=SetecnaAuthError("password cambiata")):
        await coord.async_refresh()
        await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


# -------------------------------------------------------------------- termostato
async def test_climate_missing_probe(hass: HomeAssistant, portal) -> None:
    """Sonda appena collegata (32768): nessuna temperatura, non 3276,8 °C."""
    raw, _ = portal
    raw["Z1_TEMP"] = "32768"
    await setup_integration(hass)
    st = hass.states.get(_eid(hass, "climate", "zone_1"))
    assert st.attributes["current_temperature"] is None


async def test_climate_set_temperature(hass: HomeAssistant, portal) -> None:
    _, push = portal
    await setup_integration(hass)
    with patch.object(coord_mod, "PUSH_INTERVAL", 0):
        await hass.services.async_call("climate", "set_temperature", {
            "entity_id": _eid(hass, "climate", "zone_1"),
            "target_temp_low": 18, "target_temp_high": 21.5}, blocking=True)
    # inverno: banda economy (EW) – comfort (CW)
    assert [c.args for c in push.await_args_list] == [("Z1_SET_EW", "180"), ("Z1_SET_CW", "215")]
