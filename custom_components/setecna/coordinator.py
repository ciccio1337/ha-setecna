"""Coordinator: askrefresh + fetch periodico con re-login (no MQTT)."""
from __future__ import annotations
import asyncio
from datetime import timedelta
import logging
import time
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api import SetecnaClient, SetecnaApiError, SetecnaAuthError
from .const import DOMAIN, DEFAULT_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

# dopo una scrittura il controller impiega ~10 s ad applicarla; si conferma col valore reale
CONFIRM_DELAY = 30
# per quanto tempo il valore scritto prevale su quello letto dal portale: copre almeno un
# polling "in anticipo" senza nascondere a lungo una scrittura che il controller ha scartato
PENDING_TTL = 120
PUSH_INTERVAL = 0.3  # pausa tra scritture consecutive, per non sommergere il portale


class SetecnaCoordinator(DataUpdateCoordinator):
    """Tiene aggiornati i parametri del sistema Setecna."""

    def __init__(self, hass: HomeAssistant, client: SetecnaClient, entry=None) -> None:
        # config_entry esplicita: obbligatoria da HA 2026.8 (prima era dedotta dal ContextVar)
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry,
                         update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL))
        self.client = client
        self._pending: dict[str, tuple[str, float]] = {}  # chiave -> (valore scritto, scadenza)
        self._unsub_confirm = None

    async def _async_update_data(self) -> dict[str, str]:
        try:
            await self.client.async_refresh_station()
            data = await self.client.fetch()
        except SetecnaAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SetecnaApiError as err:
            raise UpdateFailed(str(err)) from err
        return self._apply_pending(data)

    def _apply_pending(self, data: dict[str, str]) -> dict[str, str]:
        """Le scritture non ancora confermate dal portale prevalgono sul valore letto."""
        now = time.monotonic()
        for key, (raw, deadline) in list(self._pending.items()):
            if data.get(key) == raw or now >= deadline:
                del self._pending[key]  # confermata, oppure il controller non l'ha applicata
            else:
                data[key] = raw
        return data

    async def async_push(self, key: str, raw: str) -> None:
        """Invia un comando, aggiorna ottimisticamente e conferma dopo la propagazione."""
        await self.async_push_many({key: raw})

    async def async_push_many(self, items: dict[str, str]) -> None:
        """Più comandi in sequenza (come "Applica Modifiche" del portale, uno per parametro)."""
        written: dict[str, str] = {}
        try:
            for i, (key, raw) in enumerate(items.items()):
                if i:
                    await asyncio.sleep(PUSH_INTERVAL)
                await self.client.push(key, raw)
                written[key] = raw
        except SetecnaAuthError as err:
            if self.config_entry is not None:
                self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(f"Credenziali Setecna non più valide: {err}") from err
        except SetecnaApiError as err:
            raise HomeAssistantError(f"Comando Setecna non inviato: {err}") from err
        finally:
            if written:
                self._mark_written(written)

    def _mark_written(self, written: dict[str, str]) -> None:
        deadline = time.monotonic() + PENDING_TTL
        for key, raw in written.items():
            self._pending[key] = (raw, deadline)
        if self.data is not None:
            self.data.update(written)  # ottimistico: la UI riflette subito
            self.async_set_updated_data(self.data)
        if self._unsub_confirm:
            self._unsub_confirm()
        self._unsub_confirm = async_call_later(self.hass, CONFIRM_DELAY, self._delayed_refresh)

    @callback
    def _delayed_refresh(self, _now) -> None:
        self._unsub_confirm = None
        self.hass.async_create_task(self.async_request_refresh())

    async def async_shutdown(self) -> None:
        if self._unsub_confirm:
            self._unsub_confirm()
            self._unsub_confirm = None
        await super().async_shutdown()
