"""Servizi: scelta del sistema a ogni chiamata, snapshot dopo un ricaricamento, formato vecchio."""
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.setecna.const import DOMAIN
from custom_components.setecna.services import STORE_KEY
from .common import SID, setup_integration


async def _call(hass, service, data=None):
    await hass.services.async_call(DOMAIN, service, data or {}, blocking=True)
    await hass.async_block_till_done()


async def test_snapshot_after_reload_uses_current_data(hass: HomeAssistant, portal, hass_storage) -> None:
    """Prima i servizi restavano legati al coordinator del primo setup (dati vecchi)."""
    raw, _ = portal
    entry = await setup_integration(hass)
    raw["Z1_SET_CW"] = "230"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _call(hass, "snapshot_save", {"name": "fuori_casa"})
    snap = hass_storage[STORE_KEY]["data"]["fuori_casa"]
    assert snap["params"]["Z1_SET_CW"] == "230"
    assert snap["system_id"] == SID


async def test_restore_snapshot_saved_by_older_version(hass: HomeAssistant, portal, hass_storage) -> None:
    """Snapshot senza system_id (≤ 0.5.2): si ripristina sull'unico sistema configurato."""
    raw, push = portal
    hass_storage[STORE_KEY] = {"version": 1, "key": STORE_KEY, "data": {
        "casa": {"ts": 0, "params": {"Z1_SET_CW": "230", "Z1_SET_EW": raw["Z1_SET_EW"]}, "extra": {}}}}
    await setup_integration(hass)
    await _call(hass, "snapshot_restore", {"name": "casa"})
    # solo i parametri diversi dal valore attuale
    assert [c.args for c in push.await_args_list] == [("Z1_SET_CW", "230")]


async def test_two_systems_require_system_id(hass: HomeAssistant, portal, hass_storage) -> None:
    await setup_integration(hass)
    other = MockConfigEntry(domain=DOMAIN, unique_id="TGREG_ALTRO", title="Setecna TGREG_ALTRO",
                            data={"system_id": "TGREG_ALTRO", "username": "u@example.com", "password": "x"})
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await _call(hass, "snapshot_save", {"name": "x"})
    with pytest.raises(ServiceValidationError):
        await _call(hass, "snapshot_save", {"name": "x", "system_id": "NON_ESISTE"})
    await _call(hass, "snapshot_save", {"name": "x", "system_id": "TGREG_ALTRO"})
    assert hass_storage[STORE_KEY]["data"]["x"]["system_id"] == "TGREG_ALTRO"
    with pytest.raises(ServiceValidationError):
        await _call(hass, "set_clock_program", {"clock": "1", "days": ["mon"], "slots": []})


async def test_services_without_systems(hass: HomeAssistant, portal) -> None:
    """Servizi registrati all'avvio: senza sistemi configurati danno un errore chiaro."""
    entry = await setup_integration(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.services.has_service(DOMAIN, "snapshot_save")
    with pytest.raises(ServiceValidationError):
        await _call(hass, "snapshot_save", {"name": "x"})
