"""Catalogo delle entità: rete di sicurezza per refactoring e aggiornamenti.

Carica l'integrazione con l'istantanea reale del portale, a un istante fisso, e
confronta ogni entità con il file di riferimento `fixtures/entity_catalog.json`.

Il catalogo ha due parti, verificate da due test distinti:

* **contratto** — ciò da cui dipendono storico, statistiche, automazioni e template
  di chi ha già installato l'integrazione: unique_id, piattaforma, dispositivo,
  categoria, stato, attributi (device_class, unità, state_class, opzioni, min/max,
  attributi extra…). Non deve cambiare con un refactoring.
* **presentazione** — entity_id suggerito, nome e icona. Nelle installazioni
  esistenti l'entity_id resta quello del registro anche se questi cambiano, quindi
  possono evolvere (es. nomi tradotti), ma solo intenzionalmente.

Per rigenerare il riferimento dopo una modifica VOLUTA (e rivedere il diff in git):

    $env:SETECNA_UPDATE_CATALOG = "1"; .venv\\Scripts\\python -m pytest tests/test_entity_catalog.py; Remove-Item Env:SETECNA_UPDATE_CATALOG
"""
from __future__ import annotations

import json
import os
import pathlib

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .common import SID, setup_integration

CATALOG = pathlib.Path(__file__).parent / "fixtures" / "entity_catalog.json"
UPDATE = os.environ.get("SETECNA_UPDATE_CATALOG") == "1"
NOW = "2026-12-03 15:31:00+01:00"  # stesso istante di LAST_UPDATE dell'istantanea

# attributi di sola presentazione o che cambiano a ogni avvio
_PRESENTATION_ATTRS = {"friendly_name", "icon"}
_VOLATILE_ATTRS = {"access_token", "entity_picture"}


def _jsonable(v):
    return json.loads(json.dumps(v, default=str))


async def _build_catalog(hass: HomeAssistant) -> dict[str, dict]:
    entry = await setup_integration(hass)
    ent_reg, dev_reg = er.async_get(hass), dr.async_get(hass)
    contract: dict[str, dict] = {}
    presentation: dict[str, dict] = {}
    for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        key = e.unique_id.removeprefix(f"{SID}_")
        st = hass.states.get(e.entity_id)
        attrs = dict(st.attributes) if st else {}
        dev = dev_reg.async_get(e.device_id) if e.device_id else None
        contract[key] = _jsonable({
            "platform": e.domain,
            "device": sorted(list(i) for i in dev.identifiers) if dev else None,
            "entity_category": e.entity_category,
            "state": st.state if st else None,
            "attributes": {k: v for k, v in sorted(attrs.items())
                           if k not in _PRESENTATION_ATTRS | _VOLATILE_ATTRS},
        })
        presentation[key] = _jsonable({
            "entity_id": e.entity_id,
            "name": attrs.get("friendly_name"),
            "icon": attrs.get("icon"),
        })
    return {"contract": dict(sorted(contract.items())),
            "presentation": dict(sorted(presentation.items()))}


@pytest.fixture
async def catalog(hass: HomeAssistant, portal, freezer):
    await hass.config.async_set_time_zone("Europe/Rome")
    freezer.move_to(NOW)
    current = await _build_catalog(hass)
    if UPDATE:
        CATALOG.write_text(json.dumps(current, indent=1, ensure_ascii=False, sort_keys=False) + "\n",
                           encoding="utf-8")
    expected = json.loads(CATALOG.read_text(encoding="utf-8"))
    return current, expected


def _diff(cur: dict, exp: dict) -> list[str]:
    """Differenze leggibili: entità sparite/nuove e campi cambiati."""
    out = [f"- sparita: {k}" for k in exp.keys() - cur.keys()]
    out += [f"+ nuova:   {k}" for k in cur.keys() - exp.keys()]
    for k in sorted(cur.keys() & exp.keys()):
        a, b = exp[k], cur[k]
        for field in sorted(a.keys() | b.keys()):
            if field == "attributes":
                for at in sorted(a[field].keys() | b[field].keys()):
                    if a[field].get(at, "∅") != b[field].get(at, "∅"):
                        out.append(f"~ {k}.{at}: {a[field].get(at, '∅')!r} → {b[field].get(at, '∅')!r}")
            elif a.get(field) != b.get(field):
                out.append(f"~ {k}.{field}: {a.get(field)!r} → {b.get(field)!r}")
    return sorted(out)


async def test_entity_contract_unchanged(catalog) -> None:
    """Storico, statistiche e automazioni degli utenti restano validi."""
    cur, exp = catalog
    diff = _diff(cur["contract"], exp["contract"])
    assert not diff, "Contratto delle entità cambiato:\n" + "\n".join(diff[:80])


async def test_entity_presentation_unchanged(catalog) -> None:
    """Nomi, icone ed entity_id suggeriti cambiano solo intenzionalmente."""
    cur, exp = catalog
    diff = _diff(cur["presentation"], exp["presentation"])
    assert not diff, "Presentazione delle entità cambiata:\n" + "\n".join(diff[:80])
