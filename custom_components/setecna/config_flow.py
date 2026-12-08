"""Config flow Setecna REG."""
from __future__ import annotations
from collections.abc import Mapping
from typing import Any
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .api import SetecnaClient, SetecnaAuthError, SetecnaApiError
from .const import DOMAIN, CONF_SYSTEM_ID


class SetecnaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, data: Mapping[str, Any]) -> str | None:
        """Prova login e lettura; ritorna la chiave d'errore o None se tutto ok."""
        client = SetecnaClient(async_get_clientsession(self.hass), data[CONF_SYSTEM_ID],
                               data[CONF_USERNAME], data[CONF_PASSWORD])
        try:
            await client.login()
            await client.fetch()
        except SetecnaAuthError:
            return "invalid_auth"
        except SetecnaApiError:
            return "cannot_connect"
        except Exception:  # noqa: BLE001
            return "unknown"
        return None

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            if (err := await self._validate(user_input)) is not None:
                errors["base"] = err
            else:
                await self.async_set_unique_id(user_input[CONF_SYSTEM_ID])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Setecna {user_input[CONF_SYSTEM_ID]}", data=user_input)
        schema = vol.Schema({
            vol.Required(CONF_SYSTEM_ID): str,
            vol.Required(CONF_USERNAME): str,
            vol.Required(CONF_PASSWORD): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Il portale rifiuta le credenziali salvate (es. password cambiata)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            if (err := await self._validate(data)) is not None:
                errors["base"] = err
            else:
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        schema = vol.Schema({
            vol.Required(CONF_USERNAME, default=entry.data[CONF_USERNAME]): str,
            vol.Required(CONF_PASSWORD): str,
        })
        return self.async_show_form(step_id="reauth_confirm", data_schema=schema, errors=errors,
                                    description_placeholders={"system_id": entry.data[CONF_SYSTEM_ID]})
