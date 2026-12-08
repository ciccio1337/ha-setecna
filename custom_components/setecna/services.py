"""Servizi dell'integrazione: programma orologi e snapshot (PATCH 2026-09-03).

Registrati una sola volta in async_setup; a ogni chiamata si sceglie il sistema
(campo `system_id`, obbligatorio solo se ne sono configurati più d'uno), così i
servizi restano validi anche dopo il ricaricamento di una config entry.

snapshot_save / snapshot_restore salvano/ripristinano in modo PERSISTENTE (Store HA) i
parametri Setecna delle zone (forzatura, 4 setpoint, umidità), la stagione, il preset
calendario, la velocità dei deumidificatori, più lo stato di entità HA extra
(select/number/switch, es. MAXA). Usati dagli script "Fuori casa" / "In casa".
"""
from __future__ import annotations
import logging
import time
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from .clocks import DAY_GROUPS, DAY_KEYS, KEY_TO_MODE, LABEL_TO_MODE, SLOTS, Slot, program_writes
from .const import DOMAIN
from .coordinator import SetecnaCoordinator
from .params import zone_regulated

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}_snapshot"
STORE_VERSION = 1
ZONE_KEYS = ("FORCING", "SET_CS", "SET_ES", "SET_CW", "SET_EW", "SET_RH")
GLOBAL_KEYS = ("GLOBAL_SEASON", "MT1_FORCING", "D1_USER_SPEED_CONTROL", "D2_USER_SPEED_CONTROL",
               "D3_USER_SPEED_CONTROL")

_MODES = sorted((set(KEY_TO_MODE) | set(LABEL_TO_MODE)) - {"unused", "non usata"})
_DAYS = DAY_KEYS + list(DAY_GROUPS)

SET_PROGRAM_SCHEMA = vol.Schema({
    vol.Required("clock"): cv.string,
    vol.Optional("system_id"): cv.string,
    vol.Required("days"): vol.All(cv.ensure_list, [vol.In(_DAYS)]),
    vol.Required("slots"): vol.All(cv.ensure_list, vol.Length(max=SLOTS), [vol.Schema({
        vol.Required("time"): cv.time,
        vol.Required("mode"): vol.In(_MODES),
    })]),
})
SAVE_SCHEMA = vol.Schema({
    vol.Optional("name", default="default"): cv.string,
    vol.Optional("extra_entities", default=[]): cv.entity_ids,
    vol.Optional("system_id"): cv.string,
})
RESTORE_SCHEMA = vol.Schema({
    vol.Optional("name", default="default"): cv.string,
    vol.Optional("setecna", default=True): cv.boolean,
    vol.Optional("extra", default=True): cv.boolean,
    vol.Optional("system_id"): cv.string,
})


def get_coordinator(hass: HomeAssistant, system_id: str | None) -> SetecnaCoordinator:
    """Il coordinator del sistema richiesto (o l'unico configurato)."""
    coords: list[SetecnaCoordinator] = list(hass.data.get(DOMAIN, {}).values())
    if system_id:
        coords = [c for c in coords if c.client.system_id == system_id]
        if not coords:
            raise ServiceValidationError(f"Sistema Setecna '{system_id}' non configurato")
    if len(coords) != 1:
        raise ServiceValidationError("Indica system_id: ci sono più sistemi Setecna (o nessuno)")
    return coords[0]


def _zone_indexes(data: dict) -> list[int]:
    return [i for i in range(1, 33) if data.get(f"Z{i}_SENSOR_CHN", "0") not in ("0", None, "")
            and f"Z{i}_FORCING" in data and zone_regulated(data, i)]


def async_register_services(hass: HomeAssistant) -> None:
    store: Store = Store(hass, STORE_VERSION, STORE_KEY)

    async def set_clock_program(call: ServiceCall) -> None:
        coord = get_coordinator(hass, call.data.get("system_id"))
        names = coord.clock_editor.names
        wanted = call.data["clock"].strip()
        clock = next((c for c, n in names.items() if n.casefold() == wanted.casefold()), None)
        if clock is None and wanted.isdigit() and int(wanted) in names:
            clock = int(wanted)
        if clock is None:
            raise ServiceValidationError(f"Orologio '{wanted}' non trovato: {', '.join(names.values())}")
        days: list[int] = []
        for d in call.data["days"]:
            for i in (DAY_GROUPS[d] if d in DAY_GROUPS else [DAY_KEYS.index(d)]):
                if i not in days:
                    days.append(i)
        slots = [Slot(KEY_TO_MODE.get(s["mode"], LABEL_TO_MODE.get(s["mode"])), s["time"].replace(second=0))
                 for s in sorted(call.data["slots"], key=lambda s: s["time"])]
        await coord.async_push_many(program_writes(coord.data or {}, clock, days, slots))

    async def _load() -> dict:
        return (await store.async_load()) or {}

    async def snapshot_save(call: ServiceCall) -> None:
        coord = get_coordinator(hass, call.data.get("system_id"))
        data = coord.data or {}
        params: dict[str, str] = {}
        for i in _zone_indexes(data):
            for k in ZONE_KEYS:
                v = data.get(f"Z{i}_{k}")
                if v is not None:
                    params[f"Z{i}_{k}"] = v
        for k in GLOBAL_KEYS:
            if data.get(k) is not None:
                params[k] = data[k]
        extra: dict[str, dict] = {}
        for eid in call.data["extra_entities"]:
            st = hass.states.get(eid)
            if st is None or st.state in ("unknown", "unavailable"):
                continue
            extra[eid] = {"state": st.state}
        snaps = await _load()
        snaps[call.data["name"]] = {"ts": time.time(), "system_id": coord.client.system_id,
                                    "params": params, "extra": extra}
        await store.async_save(snaps)
        _LOGGER.info("Setecna snapshot '%s' salvato: %d parametri, %d entità extra",
                     call.data["name"], len(params), len(extra))

    async def snapshot_restore(call: ServiceCall) -> None:
        snaps = await _load()
        snap = snaps.get(call.data["name"])
        if not snap:
            _LOGGER.warning("Setecna snapshot '%s' non trovato", call.data["name"])
            return
        if call.data["setecna"]:
            # snapshot salvati prima della 0.5.3 non hanno system_id: valgono per l'unico sistema
            coord = get_coordinator(hass, call.data.get("system_id") or snap.get("system_id"))
            data = coord.data or {}
            changed = {k: v for k, v in snap["params"].items() if data.get(k) != v}
            await coord.async_push_many(changed)
            _LOGGER.info("Setecna snapshot '%s': %d parametri ripristinati", call.data["name"], len(changed))
        if call.data["extra"]:
            await _restore_extra(hass, snap.get("extra", {}))

    hass.services.async_register(DOMAIN, "set_clock_program", set_clock_program, schema=SET_PROGRAM_SCHEMA)
    hass.services.async_register(DOMAIN, "snapshot_save", snapshot_save, schema=SAVE_SCHEMA)
    hass.services.async_register(DOMAIN, "snapshot_restore", snapshot_restore, schema=RESTORE_SCHEMA)


async def _restore_extra(hass: HomeAssistant, extra: dict[str, dict]) -> None:
    for eid, info in extra.items():
        domain = eid.split(".")[0]
        val = info["state"]
        try:
            if domain in ("select", "input_select"):
                await hass.services.async_call(domain, "select_option",
                                               {"entity_id": eid, "option": val}, blocking=True)
            elif domain in ("number", "input_number"):
                await hass.services.async_call(domain, "set_value",
                                               {"entity_id": eid, "value": float(val)}, blocking=True)
            elif domain in ("switch", "input_boolean", "light", "fan", "automation"):
                await hass.services.async_call(domain, "turn_on" if val == "on" else "turn_off",
                                               {"entity_id": eid}, blocking=True)
            elif domain == "climate":
                await hass.services.async_call("climate", "set_hvac_mode",
                                               {"entity_id": eid, "hvac_mode": val}, blocking=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Ripristino %s=%s fallito: %s", eid, val, err)
