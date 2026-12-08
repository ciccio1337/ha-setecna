"""Configurazione pytest per i test dell'integrazione (Home Assistant + pytest-homeassistant-custom-component)."""
from unittest.mock import AsyncMock, patch

import pytest
import pytest_socket

import custom_components.setecna.api  # noqa: F401  (patch() risolve il modulo per attributo)

from .common import load_raw

# Windows: il ProactorEventLoop usa socket.socketpair() → non bloccare i socket nei test
pytest_socket.disable_socket = lambda *a, **k: None
pytest_socket.socket_allow_hosts = lambda *a, **k: None
pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def portal():
    """SetecnaClient finto: login ok, fetch = istantanea reale, push registrate."""
    raw = load_raw()
    raw["LAST_UPDATE"] = "2026-12-03T15:31:00+01:00"
    with patch("custom_components.setecna.api.SetecnaClient.login", AsyncMock()), \
         patch("custom_components.setecna.api.SetecnaClient.async_refresh_station", AsyncMock()), \
         patch("custom_components.setecna.api.SetecnaClient.fetch",
               AsyncMock(side_effect=lambda: dict(raw))), \
         patch("custom_components.setecna.api.SetecnaClient.push", AsyncMock()) as push:
        yield raw, push
