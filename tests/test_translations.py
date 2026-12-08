"""Nomi delle entità tradotti (has_entity_name + translation_key) e installazioni esistenti."""
import json
import pathlib
import re

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.setecna.const import DOMAIN
from .common import SID, setup_integration

COMPONENT = pathlib.Path(__file__).parents[1] / "custom_components" / "setecna"
FIXTURES = pathlib.Path(__file__).parent / "fixtures"
DEVICE = f"Setecna {SID}"


def _load(path: str) -> dict:
    return json.loads((COMPONENT / path).read_text(encoding="utf-8"))


def _placeholders(text: str) -> set[str]:
    return set(re.findall(r"{(\w+)}", text))


def test_languages_have_same_keys_and_placeholders() -> None:
    it, en = _load("translations/it.json")["entity"], _load("translations/en.json")["entity"]
    assert _load("strings.json")["entity"] == en
    assert it.keys() == en.keys()
    for platform in it:
        assert it[platform].keys() == en[platform].keys(), platform
        for key in it[platform]:
            assert _placeholders(it[platform][key]["name"]) == _placeholders(en[platform][key]["name"]), key


async def _names(hass: HomeAssistant, language: str) -> dict[str, tuple[str, str]]:
    """{unique_id senza sistema: (translation_key, friendly_name)} dopo il setup."""
    hass.config.language = language
    entry = await setup_integration(hass)
    out = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        out[e.unique_id.removeprefix(f"{SID}_")] = (e.translation_key,
                                                    hass.states.get(e.entity_id).name)
    return out


@pytest.mark.parametrize("language", ["it", "en"])
async def test_every_entity_has_a_full_name(hass: HomeAssistant, portal, language) -> None:
    names = await _names(hass, language)
    assert len(names) == 383
    keys = {(k, platform) for platform, ks in _load(f"translations/{language}.json")["entity"].items()
            for k in ks}
    for key, (tkey, name) in names.items():
        assert tkey and any(t == tkey for t, _ in keys), f"{key}: translation_key {tkey!r} senza traduzione"
        assert name.startswith(f"{DEVICE} ") and name != DEVICE, f"{key}: {name!r}"
        assert "{" not in name, f"{key}: segnaposto non sostituito in {name!r}"
    friendly = [n for _, n in names.values()]
    assert len(friendly) == len(set(friendly)), "nomi duplicati"


async def test_italian_names(hass: HomeAssistant, portal) -> None:
    names = {k: n.removeprefix(f"{DEVICE} ") for k, (_, n) in (await _names(hass, "it")).items()}
    assert names["Z1_TEMP"] == "Soggiorno temperatura"
    assert names["Z1_SET_CW"] == "Soggiorno setpoint comfort inverno"
    assert names["Z8_FORCING"] == "Fancoil Taverna forzatura"
    assert names["zone_1"] == "Soggiorno"
    assert names["D1_OUTPUT_DEUM"] == "VMC deumidificazione"
    assert names["D1_SPEED_LOW"] == "VMC velocità bassa"
    assert names["C1_CCWC_M"].endswith("curva inverno comfort esterna -10 (punto fisso)")
    assert names["C1_CCWC_10"].endswith("curva inverno comfort esterna +10")
    assert names["MT1_MODE"] == "Orologio Zona giorno modo attuale"
    assert names["clock_editor_slot_3_time"] == "Editor orologi fascia 3 ora"
    assert names["GLOBAL_T_EXT"] == "Temperatura esterna"


async def test_existing_install_keeps_entity_ids(hass: HomeAssistant, portal) -> None:
    """Installazione esistente (≤ 0.5.4): gli entity_id del registro non cambiano, e con essi storico
    e automazioni; cambia solo il nome mostrato."""
    old_ids: dict[str, str] = json.loads((FIXTURES / "entity_ids_0.5.4.json").read_text(encoding="utf-8"))
    entry = MockConfigEntry(domain=DOMAIN, unique_id=SID, title=f"Setecna {SID}",
                            data={"system_id": SID, "username": "u@example.com", "password": "x"})
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    for key, entity_id in old_ids.items():
        domain, object_id = entity_id.split(".", 1)
        reg.async_get_or_create(domain, DOMAIN, f"{SID}_{key}", suggested_object_id=object_id,
                                config_entry=entry)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    now = {e.unique_id.removeprefix(f"{SID}_"): e.entity_id
           for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    assert now == old_ids
    st = hass.states.get(old_ids["Z1_TEMP"])
    assert st is not None and st.name == f"{DEVICE} Soggiorno temperature"
