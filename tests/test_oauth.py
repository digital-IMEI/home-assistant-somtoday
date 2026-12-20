"""Contract tests for the Somtoday OAuth return through My Home Assistant."""

import base64
import hashlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from homeassistant.helpers import config_entry_oauth2_flow as oauth2
from homeassistant.helpers import http

from custom_components.somtoday.config_flow import SomtodayConfigFlow
from custom_components.somtoday.const import REDIRECT_URI

SCHOOL = {"uuid": "school"}
TOKEN = {"access_token": "fixture"}


def make_flow():
    flow = SomtodayConfigFlow()
    flow.flow_id = "fixture-flow"
    flow.handler = "somtoday"
    flow.hass = SimpleNamespace(data={}, config=SimpleNamespace(components={"my"}))
    flow.context = {"source": "reauth"}
    flow._organization = SCHOOL
    flow._client = SimpleNamespace(
        exchange_code=AsyncMock(return_value=TOKEN),
        students=AsyncMock(return_value=[{"links": [{"id": "a"}]}]),
    )
    flow._get_reauth_entry = Mock(return_value=SimpleNamespace(unique_id="school:a"))
    flow.async_update_reload_and_abort = Mock(return_value={"type": "abort"})
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()
    return flow


async def deliver(flow, signed_state, **data):
    """Use HA's real callback view, including its signature verification."""
    async def configure(flow_id, user_input):
        assert flow_id == flow.flow_id
        result = await flow.async_step_auth(user_input)
        assert result["type"] == "external_done"
        assert result["step_id"] == "finish"

    flow.hass.config_entries = SimpleNamespace(
        flow=SimpleNamespace(async_configure=configure)
    )
    request = SimpleNamespace(
        app={http.KEY_HASS: flow.hass}, query={"state": signed_state, **data}
    )
    return await oauth2.OAuth2AuthorizeCallbackView().get(request)


def signed_state(result):
    assert result["type"] == "external"
    query = parse_qs(urlparse(result["url"]).query)
    assert query["redirect_uri"] == [REDIRECT_URI]
    assert query["tenant_uuid"] == ["school"]
    assert query["code_challenge_method"] == ["S256"]
    state = query["state"][0]
    assert state.startswith("ha-somtoday-v1.")
    return state.removeprefix("ha-somtoday-v1.")


@pytest.mark.asyncio
async def test_reauth_returns_through_ha_once():
    flow = make_flow()
    with patch("custom_components.somtoday.config_flow.async_get_clientsession"), patch(
        "custom_components.somtoday.config_flow.SomtodayClient", return_value=flow._client
    ):
        result = await flow.async_step_reauth({"organization": SCHOOL})
    assert result["step_id"] == "login"
    external = await flow.async_step_login({})
    state = signed_state(external)
    digest = hashlib.sha256(flow._verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    assert parse_qs(urlparse(external["url"]).query)["code_challenge"] == [challenge]
    assert (await deliver(flow, state + "x", code="fake")).status == 400
    assert flow._external_code is None
    response = await deliver(flow, state, code="one-time")
    assert response.status == 200 and "window.close" in response.text
    flow._client.exchange_code.assert_not_called()
    await flow.async_step_finish()
    flow._client.exchange_code.assert_awaited_once_with("one-time", flow._verifier)
    flow.async_update_reload_and_abort.assert_called_once_with(
        flow._get_reauth_entry.return_value, data_updates={"token": TOKEN}
    )
    assert flow._external_code is None
    await flow.async_step_finish()
    flow._client.exchange_code.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancel_wrong_account_and_retry():
    flow = make_flow()
    state = signed_state(await flow.async_step_login({}))
    verifier = flow._verifier
    await deliver(flow, state, error="access_denied")
    assert (await flow.async_step_finish())["errors"]["base"] == "login_interrupted"
    flow._client.exchange_code.assert_not_called()
    state = signed_state(await flow.async_step_login({}))
    assert flow._verifier != verifier
    flow._get_reauth_entry.return_value.unique_id = "school:b"
    await deliver(flow, state, code="wrong")
    assert (await flow.async_step_finish())["errors"]["base"] == "wrong_account"
    flow.async_update_reload_and_abort.assert_not_called()


@pytest.mark.asyncio
async def test_new_account_uses_external_login_by_default():
    flow = make_flow()
    flow.context = {"source": "user"}
    flow._organizations = [SCHOOL]
    flow.async_create_entry = Mock()
    state = signed_state(await flow.async_step_user({"organization": "school"}))
    await deliver(flow, state, code="example")
    await flow.async_step_finish()
    flow.async_set_unique_id.assert_awaited_once_with("school:a")
    flow._abort_if_unique_id_configured.assert_called_once()
    assert flow.async_create_entry.call_args.kwargs["data"]["token"] == TOKEN


@pytest.mark.asyncio
@pytest.mark.parametrize("has_my", [True, False])
async def test_manual_is_unmarked_and_checks_state(has_my):
    flow = make_flow()
    if not has_my:
        flow.hass.config.components.clear()
    result = await flow.async_step_login({"manual_login": has_my})
    assert result["step_id"] == "authorize"
    assert not flow._state.startswith("ha-somtoday-v1.")
    result = await flow.async_step_authorize(
        {"callback_url": REDIRECT_URI + "?state=other&code=wrong"}
    )
    assert result["errors"]["base"] == "invalid_callback"
    flow._client.exchange_code.assert_not_called()
