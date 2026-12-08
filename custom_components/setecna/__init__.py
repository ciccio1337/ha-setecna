"""Setecna REG integration (cloud s5a.eu, no MQTT)."""
from __future__ import annotations
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from .api import SetecnaClient
from .clock_editor import ClockEditor
from .coordinator import SetecnaCoordinator
from .const import DOMAIN, CONF_SYSTEM_ID
from .model.catalog import build_param_map
from .runtime import SetecnaConfigEntry, SetecnaData
from .services import async_register_services

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT,
             Platform.CLIMATE, Platform.CALENDAR, Platform.TIME, Platform.BUTTON,
             Platform.DATE, Platform.SWITCH, Platform.IMAGE]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Servizi registrati una volta: scelgono il sistema a ogni chiamata."""
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SetecnaConfigEntry) -> bool:
    system_id = entry.data[CONF_SYSTEM_ID]
    client = SetecnaClient(async_get_clientsession(hass), system_id,
                           entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    coordinator = SetecnaCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()
    editor = ClockEditor(coordinator)
    entry.async_on_unload(coordinator.async_add_listener(editor.on_coordinator_update))
    entry.runtime_data = SetecnaData(system_id, coordinator, editor, build_param_map(coordinator.data))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SetecnaConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
