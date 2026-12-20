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
        token=dict(TOKEN),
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


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["success", "denied"])
async def test_browser_roundtrip(tmp_path, outcome):
    """Test a local-only copy of the packaged worker in a throwaway browser."""
    import asyncio
    import json
    import os
    from pathlib import Path
    from urllib.parse import urlencode
    from zipfile import ZipFile

    from aiohttp import web
    from aiohttp.test_utils import TestServer

    if os.getenv("SOMTODAY_BROWSER_TEST") != "1":
        pytest.skip("Set SOMTODAY_BROWSER_TEST=1 with Playwright Chromium installed")

    from playwright.async_api import async_playwright

    root = Path(__file__).resolve().parents[1]
    flow = make_flow()
    external = await flow.async_step_login({})
    original = signed_state(external)
    state = parse_qs(urlparse(external["url"]).query)["state"][0]
    returned = asyncio.Event()
    calls = []

    async def configure(flow_id, user_input):
        assert flow_id == flow.flow_id
        result = await flow.async_step_auth(user_input)
        assert result["type"] == "external_done" and result["step_id"] == "finish"
        calls.append("callback")
        returned.set()

    flow.hass.config_entries = SimpleNamespace(
        flow=SimpleNamespace(async_configure=configure)
    )

    async def start(request):
        return web.Response(
            text='<a href="/school" target="_blank">Open school</a>',
            content_type="text/html",
        )

    async def school(request):
        return web.Response(
            text='<form method="post" action="/result"><button>Simulate</button></form>',
            content_type="text/html",
        )

    async def result(request):
        calls.append("school")
        if outcome == "success":
            query = {"state": state, "code": "demo +&="}
            location = REDIRECT_URI + "?" + urlencode(query)
            return web.Response(status=302, headers={"Location": location})
        query = {"state": state, "error": "access_denied"}
        location = REDIRECT_URI.replace("/oauth/", ":443/oauth/") + "?" + urlencode(query)
        return web.Response(status=303, headers={"Location": location})

    async def relay(request):
        assert request.query["state"] == original
        calls.append("relay")
        return web.Response(
            status=302,
            headers={"Location": "/auth/external/callback?" + urlencode(request.query)},
        )

    app = web.Application()
    app[http.KEY_HASS] = flow.hass
    app.router.add_get("/", start)
    app.router.add_get("/school", school)
    app.router.add_post("/result", result)
    app.router.add_get("/relay", relay)
    app.router.add_get("/auth/external/callback", oauth2.OAuth2AuthorizeCallbackView().get)

    async with TestServer(app, host="127.0.0.1") as server, async_playwright() as pw:
        # Never connect the test profile to a real school or HA instance.
        # Substitute only test host permissions, listener URLs and relay address.
        ext = tmp_path / "loopback"
        ext.mkdir()
        version = json.loads((root / "oauth_rewriter/manifest.json").read_text())["version"]
        with ZipFile(root / "downloads" / f"Somtoday-inloghulp-{version}.zip") as archive:
            manifest = json.loads(archive.read("manifest.json"))
            worker = archive.read("worker.js").decode()
            for filename in ("help.html", "help.js", "style.css"):
                (ext / filename).write_bytes(archive.read(filename))
        hosts = manifest["host_permissions"]
        manifest["host_permissions"] = ["http://127.0.0.1/*"]
        assert json.dumps(hosts) in worker
        worker = worker.replace(json.dumps(hosts), json.dumps(manifest["host_permissions"]))
        worker = worker.replace(oauth2.MY_AUTH_CALLBACK_PATH, str(server.make_url("/relay")))
        assert "https://" not in worker
        (ext / "manifest.json").write_text(json.dumps(manifest))
        (ext / "worker.js").write_text(worker)
        context = await pw.chromium.launch_persistent_context(
            str(tmp_path / "profile"), channel="chromium", headless=True,
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"],
        )
        try:
            if not context.service_workers:
                await context.wait_for_event("serviceworker", timeout=10000)
            page = await context.new_page()
            await page.goto(str(server.make_url("/")))
            async with page.expect_popup(timeout=5000) as popup:
                await page.get_by_text("Open school").click()
            login = await popup.value
            async with login.expect_event("close", timeout=12000):
                await login.get_by_role("button", name="Simulate").click(no_wait_after=True)
                await asyncio.wait_for(returned.wait(), 10)
            assert calls == ["school", "relay", "callback"]
            assert not page.is_closed() and page.url == str(server.make_url("/"))
            finished = await flow.async_step_finish()
            if outcome == "success":
                flow._client.exchange_code.assert_awaited_once_with("demo +&=", flow._verifier)
                flow.async_update_reload_and_abort.assert_called_once()
            else:
                assert finished["errors"]["base"] == "login_interrupted"
                flow._client.exchange_code.assert_not_called()
                flow.async_update_reload_and_abort.assert_not_called()
        finally:
            await context.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("reauth", [True, False])
async def test_login_saves_rotation_during_student_lookup(reauth):
    from custom_components.somtoday.api import SomtodayClient

    flow = make_flow()
    flow.context = {"source": "reauth" if reauth else "user"}
    flow.async_create_entry = Mock()
    flow._client = SomtodayClient(None)
    latest = {"access_token": "new", "refresh_token": "rotated", "expires_at": 9999999999}
    flow._client._token_request = AsyncMock(side_effect=[
        {"access_token": "first", "refresh_token": "used", "expires_at": 0},
        latest,
    ])
    flow._client._get_once = AsyncMock(return_value={"items": [{"links": [{"id": "a"}]}]})
    await flow._finish_login("demo", manual=False)
    assert flow._client._token_request.await_count == 2
    if reauth:
        stored = flow.async_update_reload_and_abort.call_args.kwargs["data_updates"]
    else:
        stored = flow.async_create_entry.call_args.kwargs["data"]
    assert stored["token"] == latest
    assert stored["token"] is not flow._client.token


@pytest.mark.asyncio
async def test_setup_and_reauth_render_download_and_localized_guide():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    flow = make_flow()
    flow._organizations = [SCHOOL]
    steps = [await flow.async_step_user(), await flow.async_step_login(), await flow.async_step_login({})]
    for lang, guide in (("en", "README.en.md"), ("nl", "README.md")):
        path = root / "custom_components" / "somtoday" / "translations" / f"{lang}.json"
        translations = json.loads(path.read_text())["config"]["step"]
        for step in steps:
            name = step["step_id"]
            text = translations[name]["description"].format(**step["description_placeholders"])
            url = step["description_placeholders"]["download_url"]
            assert url.startswith("https://raw.githubusercontent.com/digital-IMEI/home-assistant-somtoday/")
            assert f"]({url})" in text
            assert (root / "downloads" / url.rsplit("/", 1)[1]).is_file()
            assert f"/oauth_rewriter/{guide})" in text
            assert (root / "oauth_rewriter" / guide).is_file()
            if name != "auth":
                assert "edge://extensions" in text and "chrome://extensions" in text
