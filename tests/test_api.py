"""Client s5a.eu: parsing di getres, aggiornamenti incrementali e re-login."""
import asyncio
from unittest.mock import AsyncMock

import aiohttp
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.setecna.api import BASE_URL, SetecnaApiError, SetecnaAuthError, SetecnaClient

SID = "TGREG_TEST"
LOGIN_HTML = '<meta name="csrf-token" content="tok123">'
GETRES = f"{BASE_URL}/station/{SID}/getres"


def _client(hass):
    return SetecnaClient(async_get_clientsession(hass), SID, "u@example.com", "x")


async def test_login_wrong_credentials(hass: HomeAssistant, aioclient_mock) -> None:
    """s5a resta su /login quando le credenziali sono sbagliate."""
    aioclient_mock.get(f"{BASE_URL}/login", text=LOGIN_HTML)
    aioclient_mock.post(f"{BASE_URL}/login", text="ko")
    with pytest.raises(SetecnaAuthError):
        await _client(hass).login()
    assert aioclient_mock.mock_calls[-1][2]["_token"] == "tok123"


async def test_login_without_csrf(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE_URL}/login", text="<html></html>")
    with pytest.raises(SetecnaApiError):
        await _client(hass).login()


async def test_fetch_incremental(hass: HomeAssistant, aioclient_mock) -> None:
    # prima il più specifico: il mock ignora i parametri vuoti (?timestamp=)
    aioclient_mock.get(GETRES + "?timestamp=T1", json={
        "Data": [{"Id": "Z1_TEMP", "V": 216}], "Timestamp": "T2"})
    aioclient_mock.get(GETRES + "?timestamp=", json={
        "Data": [{"Id": "Z1_TEMP", "V": 215}, {"Id": "GLOBAL_SEASON", "V": 0}],
        "Latest": "2026-12-03 15:31:00.12345+01", "Timestamp": "T1"})
    c = _client(hass)
    c.login = AsyncMock()
    first = await c.fetch()
    assert first["Z1_TEMP"] == "215" and first["GLOBAL_SEASON"] == "0"  # sempre stringhe
    assert first["LAST_UPDATE"] == "2026-12-03T15:31:00.123450+01:00"
    second = await c.fetch()
    assert second["Z1_TEMP"] == "216" and second["GLOBAL_SEASON"] == "0"  # delta fuso


async def test_fetch_relogin_fails(hass: HomeAssistant, aioclient_mock) -> None:
    """Sessione scaduta (HTML al posto del JSON): re-login e, se non basta, errore."""
    aioclient_mock.get(GETRES + "?timestamp=", text="<html>login</html>",
                       headers={"content-type": "text/html"})
    c = _client(hass)
    c.login = AsyncMock()
    with pytest.raises(SetecnaApiError):
        await c.fetch()
    assert c.login.await_count == 2  # login iniziale + re-login


@pytest.mark.parametrize("value, expected", [
    ("2026-12-03 15:31:00+01", "2026-12-03T15:31:00+01:00"),
    ("2026-12-03 15:31:00.1+01", "2026-12-03T15:31:00.100000+01:00"),
    ("boh", "boh"),
])
def test_parse_ts(value, expected):
    assert SetecnaClient._parse_ts(value) == expected


# ---------------------------------------------------------------- errori e scritture
PUSH = f"{BASE_URL}/station/{SID}/putmprop"


def _responses(*statuses):
    """side_effect per aioclient_mock: una risposta per chiamata, nell'ordine dato."""
    from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

    queue = list(statuses)

    async def _next(method, url, data):
        return AiohttpClientMockResponse(method, url, status=queue.pop(0))
    return _next


async def test_fetch_network_error(hass: HomeAssistant, aioclient_mock) -> None:
    """Errori di rete → SetecnaApiError (il coordinator lo trasforma in UpdateFailed)."""
    aioclient_mock.get(GETRES + "?timestamp=", exc=aiohttp.ClientConnectionError("down"))
    c = _client(hass)
    c.login = AsyncMock()
    with pytest.raises(SetecnaApiError):
        await c.fetch()


async def test_login_timeout(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE_URL}/login", exc=asyncio.TimeoutError())
    with pytest.raises(SetecnaApiError):
        await _client(hass).login()


async def test_push_ok(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(PUSH, status=200)
    c = _client(hass)
    c.login = AsyncMock()
    await c.push("Z1_SET_CW", "215")
    url = aioclient_mock.mock_calls[-1][1]
    assert url.query["p0"] == "Z1_SET_CW" and url.query["nb0"] == "215"
    assert c.login.await_count == 1


async def test_push_relogin_when_session_expired(hass: HomeAssistant, aioclient_mock) -> None:
    """Sessione scaduta durante una scrittura: re-login e il comando viene ripetuto."""
    aioclient_mock.get(PUSH, side_effect=_responses(419, 200))
    c = _client(hass)
    c.login = AsyncMock()
    await c.push("Z1_SET_CW", "215")
    assert c.login.await_count == 2  # login iniziale + re-login
    assert aioclient_mock.call_count == 2


async def test_push_rejected_after_relogin(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(PUSH, side_effect=_responses(401, 401))
    c = _client(hass)
    c.login = AsyncMock()
    with pytest.raises(SetecnaApiError):
        await c.push("Z1_SET_CW", "215")


async def test_push_server_error(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(PUSH, status=500)
    c = _client(hass)
    c.login = AsyncMock()
    with pytest.raises(SetecnaApiError):
        await c.push("Z1_SET_CW", "215")
    assert c.login.await_count == 1  # un errore del server non è una sessione scaduta
