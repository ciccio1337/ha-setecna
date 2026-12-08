"""Base entity Setecna."""
from __future__ import annotations
from typing import TYPE_CHECKING
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN
from .coordinator import SetecnaCoordinator
from .model.catalog import ParamDef

if TYPE_CHECKING:
    from .runtime import SetecnaData


def system_device(system_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, system_id)},
        manufacturer="Setecna",
        model="REG system",
        name=f"Setecna {system_id}",
    )


class SetecnaExtraEntity(CoordinatorEntity[SetecnaCoordinator]):
    """Base: entità del sistema, con unique_id "<system_id>_<suffix>".

    Il nome viene dalle traduzioni (entity.<piattaforma>.<translation_key>.name) con i
    segnaposto dati; HA lo mostra preceduto dal nome del dispositivo. L'entity_id delle
    installazioni esistenti resta quello del registro.
    """

    _attr_has_entity_name = True

    def __init__(self, data: SetecnaData, suffix: str, translation_key: str,
                 placeholders: dict[str, str] | None = None) -> None:
        super().__init__(data.coordinator)
        self._sid = data.system_id
        self._attr_unique_id = f"{data.system_id}_{suffix}"
        self._attr_translation_key = translation_key
        self._attr_translation_placeholders = placeholders or {}
        self._attr_device_info = system_device(data.system_id)

    @property
    def _d(self) -> dict:
        return self.coordinator.data or {}


class SetecnaEntity(SetecnaExtraEntity):
    """Entità legata a un singolo parametro del catalogo (unique_id = sistema + chiave)."""

    def __init__(self, data: SetecnaData, param: ParamDef) -> None:
        super().__init__(data, param.key, param.tkey, param.ph)
        self._param = param

    @property
    def _raw(self) -> str | None:
        return self._d.get(self._param.key)

    @property
    def available(self) -> bool:
        return super().available and self._raw is not None


class EditorEntity(SetecnaExtraEntity):
    """Entità dell'editor orologi: si aggiorna anche quando cambia la bozza."""

    def __init__(self, data: SetecnaData, suffix: str, translation_key: str,
                 placeholders: dict[str, str] | None = None) -> None:
        super().__init__(data, suffix, translation_key, placeholders)
        self._ed = data.editor

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._ed.add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return super().available and self._ed.clock is not None
