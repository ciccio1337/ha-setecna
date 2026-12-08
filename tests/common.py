"""Dati di prova condivisi: istantanea reale di getres (sistema TGREG_3878, inverno)."""
import json
import pathlib

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "getres.json"
SID = "TGREG_TEST"


async def setup_integration(hass):
    """Configura l'integrazione con il portale simulato (fixture `portal`) e attende le entità."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.setecna.const import DOMAIN

    entry = MockConfigEntry(domain=DOMAIN, unique_id=SID, title=f"Setecna {SID}",
                            data={"system_id": SID, "username": "u@example.com", "password": "x"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def load_raw() -> dict[str, str]:
    """{param_id: valore} come lo restituisce SetecnaClient.fetch() (valori stringa)."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))
