from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.somtoday import (
    _configured_calendar_targets,
    async_options_updated,
)
from custom_components.somtoday.const import DOMAIN
from custom_components.somtoday.coordinator import SomtodayCoordinator


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["holidays", "assessments"])
async def test_optional_source_expired_login_requests_reauthentication(source):
    from homeassistant.exceptions import ConfigEntryAuthFailed
    from custom_components.somtoday.api import SomtodayAuthenticationError
    coordinator = object.__new__(SomtodayCoordinator)
    coordinator.entry = SimpleNamespace(entry_id="test", data={"token": {}}, options={})
    coordinator.client = SimpleNamespace(
        token={}, students=AsyncMock(return_value=[{"links": [{"id": "a"}]}]),
        appointments=AsyncMock(return_value=[]), grades=AsyncMock(return_value=[]),
        grade_averages=AsyncMock(return_value=[]), holidays=AsyncMock(return_value=[]),
        assessments=AsyncMock(return_value=[]),
    )
    coordinator._holidays_checked = None
    getattr(coordinator.client, source).side_effect = SomtodayAuthenticationError("expired")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


def test_configured_calendar_targets_are_unique_and_ignore_disabled_exports():
    entry = SimpleNamespace(
        options={
            "exports": {
                "a": {
                    "day_calendar": "calendar.family",
                    "lesson_calendar": "calendar.family",
                    "holiday_calendar": "",
                    "schedule_test_calendar": "calendar.tests",
                    "other_calendar": "calendar.other",
                },
                "b": {"holiday_calendar": "calendar.holidays"},
            }
        }
    )

    assert _configured_calendar_targets(entry) == {
        "calendar.family",
        "calendar.holidays",
        "calendar.tests",
        "calendar.other",
    }


@pytest.mark.asyncio
async def test_token_update_does_not_reload_but_options_change_does():
    reload_entry = AsyncMock()
    entry = SimpleNamespace(entry_id="test", options={"days_ahead": 14})
    coordinator = SimpleNamespace(options_snapshot={"days_ahead": 14})
    hass = SimpleNamespace(
        data={DOMAIN: {entry.entry_id: coordinator}},
        config_entries=SimpleNamespace(async_reload=reload_entry),
    )

    await async_options_updated(hass, entry)
    reload_entry.assert_not_awaited()

    entry.options = {"days_ahead": 1}
    await async_options_updated(hass, entry)
    reload_entry.assert_awaited_once_with(entry.entry_id)


@pytest.mark.asyncio
async def test_startup_defers_export_but_preserves_source(monkeypatch):
    import custom_components.somtoday.coordinator as module

    coordinator = object.__new__(SomtodayCoordinator)
    coordinator.entry = SimpleNamespace(
        entry_id="test", data={"token": {}},
        options={"exports": {"a": {"day_calendar": "calendar.family"}}},
    )
    coordinator.hass = SimpleNamespace()
    coordinator.client = SimpleNamespace(
        token={}, students=AsyncMock(return_value=[{"links": [{"id": "a"}]}]),
        appointments=AsyncMock(return_value=[]), grades=AsyncMock(return_value=[]),
        grade_averages=AsyncMock(return_value=[]), holidays=AsyncMock(return_value=[]),
        assessments=AsyncMock(return_value=[]),
    )
    coordinator._holidays = {}
    coordinator._holidays_checked = None
    coordinator.export_ready = False
    coordinator.calendar_sync = SimpleNamespace(run=AsyncMock(return_value={"mode": "enabled"}))
    create_issue = Mock()
    monkeypatch.setattr(module.ir, "async_create_issue", create_issue)
    monkeypatch.setattr(module.ir, "async_delete_issue", Mock())

    result = await coordinator._async_update_data()
    assert result["sync_status"]["mode"] == "starting"
    assert len(result["students"]) == 1
    coordinator.calendar_sync.run.assert_not_called()
    create_issue.assert_not_called()

    coordinator.export_ready = True
    result = await coordinator._async_update_data()
    assert result["sync_status"]["mode"] == "enabled"
    assert coordinator.calendar_sync.run.call_args.args[-1] is False

    coordinator.calendar_sync.run.side_effect = ValueError("Target unavailable")
    result = await coordinator._async_update_data()
    assert result["sync_status"]["mode"] == "error"
    create_issue.assert_called_once()


@pytest.mark.asyncio
async def test_optional_source_failure_exposes_safe_details_and_recovers(monkeypatch, caplog):
    import custom_components.somtoday.coordinator as module
    from custom_components.somtoday.api import SomtodayAssignmentsError

    coordinator = object.__new__(SomtodayCoordinator)
    coordinator.entry = SimpleNamespace(entry_id="test", data={"token": {}}, options={})
    coordinator.hass = SimpleNamespace()
    failure = {"source": "day", "category": "http_error", "http_status": 403}
    coordinator.client = SimpleNamespace(
        token={}, students=AsyncMock(return_value=[{"links": [{"id": "private-child"}]}]),
        appointments=AsyncMock(return_value=[]), grades=AsyncMock(return_value=[]),
        grade_averages=AsyncMock(return_value=[]), holidays=AsyncMock(return_value=[]),
        assessments=AsyncMock(side_effect=SomtodayAssignmentsError([failure])),
    )
    coordinator._holidays = {}
    coordinator._holidays_checked = None
    coordinator.export_ready = False
    monkeypatch.setattr(module.ir, "async_delete_issue", Mock())
    result = await coordinator._async_update_data()
    assert result["homework_sync_status"]["source_errors"] == [failure]
    assert coordinator._assessment_assignments == {"private-child": None}
    assert "private-child" not in caplog.text
    assert "http_error" in caplog.text
    coordinator.client.assessments.side_effect = None
    coordinator.client.assessments.return_value = []
    result = await coordinator._async_update_data()
    assert result["homework_sync_status"]["source_errors"] == []
    assert coordinator._assessment_assignments == {"private-child": []}


@pytest.mark.asyncio
async def test_rotated_token_is_recorded_before_followup_api_failure():
    from custom_components.somtoday.api import SomtodayClient, SomtodayApiError
    coordinator = object.__new__(SomtodayCoordinator)
    entry = SimpleNamespace(data={"token": {"refresh_token": "old"}, "school": "school"})
    update = Mock(side_effect=lambda _, data: setattr(entry, "data", data))
    coordinator.entry = entry
    coordinator.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))
    client = SomtodayClient(None, {"refresh_token": "old", "expires_at": 0})
    client.token_updated = coordinator._persist_token
    client._token_request = AsyncMock(return_value={
        "access_token": "new", "refresh_token": "rotated", "expires_at": 9999999999,
    })
    client._get_once = AsyncMock(side_effect=SomtodayApiError("offline"))
    with pytest.raises(SomtodayApiError):
        await client._get("/students")
    assert entry.data["token"]["refresh_token"] == "rotated"
    assert entry.data["school"] == "school"
    update.assert_called_once()
