"""Config flow: reinserimento delle credenziali quando il portale le rifiuta."""
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.setecna.api import SetecnaAuthError, SetecnaClient
from .common import setup_integration


async def test_reauth_updates_password(hass: HomeAssistant, portal) -> None:
    entry = await setup_integration(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "u@example.com", "password": "nuova"})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data["password"] == "nuova"
    assert entry.data["system_id"] == entry.unique_id  # il resto resta invariato


async def test_reauth_wrong_password(hass: HomeAssistant, portal) -> None:
    entry = await setup_integration(hass)
    result = await entry.start_reauth_flow(hass)
    SetecnaClient.login.side_effect = SetecnaAuthError("no")  # patchato dalla fixture portal
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": "u@example.com", "password": "sbagliata"})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "invalid_auth"}
    assert entry.data["password"] == "x"
