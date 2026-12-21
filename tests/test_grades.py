from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.somtoday.coordinator import SomtodayCoordinator
from custom_components.somtoday.grades import (
    average_params,
    grade_params,
    normalize_averages,
    normalize_grades,
)
from custom_components.somtoday.sensor import SomtodayLatestGradeSensor


def raw(vak, shown, cijfer, datum, weging=2, label=False, voldoende=True):
    item = {
        "$type": "resultaten.RGeldendVoortgangsdossierResultaat",
        "links": [{"id": hash(datum)}],
        "additionalObjects": {"vaknaam": vak, "resultaatkolom": "1"},
        "cijfer": cijfer, "isVoldoende": voldoende, "periode": 1,
        "formattedResultaat": shown, "type": "Toetskolom", "toetscode": "SO",
        "omschrijving": f"SO {vak}", "weging": weging,
        "datumInvoerEerstePoging": datum, "isLabel": label, "isCijfer": True, "herkansing": "Geen",
    }
    if label:
        item["label"] = shown
    return item


ITEMS = [
    raw("Frans", "+", 1.0, "2026-09-29T20:10:27", weging=0, label=True),
    raw("Nederlands", "5,8", 5.8, "2026-10-16T15:21:04"),
    raw("Latijn", "10,0", 10.0, "2026-10-14T11:45:40"),
    raw("wiskunde", "4,2", 4.2, "2026-10-14T16:39:01", voldoende=False),
    raw("Engels", "", None, "2026-10-20T10:00:00"),  # nog geen resultaat
]


def test_params_match_the_pupil_portal():
    params = grade_params()
    assert [v for k, v in params if k == "type"] == [
        "Toetskolom", "DeeltoetsKolom", "Werkstukcijferkolom", "Advieskolom"]
    assert ("additional", "vaknaam") in params
    assert ("sort", "desc-geldendResultaatCijferInvoer") in params


def test_normalized_newest_first_labels_have_no_number():
    grades = normalize_grades(ITEMS)
    assert [g["vak"] for g in grades] == ["Nederlands", "wiskunde", "Latijn", "Frans"]
    frans = grades[-1]
    assert frans["resultaat"] == "+" and frans["cijfer"] is None and frans["weging"] == 0
    assert grades[1]["voldoende"] is False and grades[1]["cijfer"] == 4.2


def test_sensor_shows_latest_and_lists_recent():
    sensor = object.__new__(SomtodayLatestGradeSensor)
    sensor.student = "a"
    sensor.coordinator = SimpleNamespace(data={"grades_by_student": {"a": normalize_grades(ITEMS)}})
    assert sensor.native_value == "5,8"
    attributes = sensor.extra_state_attributes
    assert attributes["vak"] == "Nederlands" and attributes["weging"] == 2
    assert len(attributes["cijfers"]) == 4
    assert "cijfers" in SomtodayLatestGradeSensor._unrecorded_attributes


def test_sensor_without_grades_yet():
    sensor = object.__new__(SomtodayLatestGradeSensor)
    sensor.student = "a"
    sensor.coordinator = SimpleNamespace(data={"grades_by_student": {"a": []}})
    assert sensor.native_value is None
    assert sensor.extra_state_attributes == {"cijfers": []}


def average(vak, kind, periode, shown, cijfer, label=False):
    code = ("P" if kind == "PeriodeGemiddeldeKolom" else "R") + str(periode)
    return {
        "$type": "resultaten.RGeldendVoortgangsdossierResultaat",
        "links": [{"id": hash((vak, kind, periode))}],
        "additionalObjects": {"vaknaam": vak},
        "cijfer": cijfer, "isVoldoende": True, "periode": periode,
        "formattedResultaat": shown, "type": kind, "toetscode": code,
        "datumInvoerEerstePoging": "2026-09-17T10:06:49", "isLabel": label, "isCijfer": not label,
    }


P, R = "PeriodeGemiddeldeKolom", "RapportGemiddeldeKolom"
AVERAGES = [
    # wiskunde: two periods with grades, the report average repeats in 3 and 4
    average("wiskunde", P, 1, "7,1", 7.1), average("wiskunde", R, 1, "7,08", 7.08),
    average("wiskunde", P, 2, "5,4", 5.4), average("wiskunde", R, 2, "6,35", 6.35),
    average("wiskunde", R, 3, "6,35", 6.35), average("wiskunde", R, 4, "6,35", 6.35),
    # Engels: only the first period has grades so far
    average("Engels", P, 1, "6,8", 6.8), average("Engels", R, 1, "6,83", 6.83),
    average("Engels", R, 2, "6,83", 6.83),
    # lichamelijke opvoeding: the report average is a label
    average("lichamelijke opvoeding", P, 1, "8,0", 8.0),
    average("lichamelijke opvoeding", R, 1, "G", None, label=True),
]


def test_average_params_ask_for_the_average_columns_only():
    params = average_params()
    assert [v for k, v in params if k == "type"] == [P, R]
    assert ("additional", "vaknaam") in params


def test_averages_are_read_as_published_per_subject():
    averages = normalize_averages(AVERAGES)
    assert [a["vak"] for a in averages] == ["Engels", "lichamelijke opvoeding", "wiskunde"]
    wiskunde = averages[2]
    # The current average is the latest report average, not a recalculation.
    assert wiskunde["gemiddelde"] == "6,35" and wiskunde["cijfer"] == 6.35
    assert wiskunde["periodes"] == [
        {"periode": 1, "periode_gemiddelde": "7,1", "rapport_gemiddelde": "7,08"},
        {"periode": 2, "periode_gemiddelde": "5,4", "rapport_gemiddelde": "6,35"},
    ]
    engels = averages[0]
    assert engels["gemiddelde"] == "6,83" and [p["periode"] for p in engels["periodes"]] == [1]


def test_label_average_has_no_number():
    sport = normalize_averages(AVERAGES)[1]
    assert sport["gemiddelde"] == "G" and sport["cijfer"] is None
    assert sport["periodes"] == [
        {"periode": 1, "periode_gemiddelde": "8,0", "rapport_gemiddelde": "G"}]


def test_period_average_is_used_when_no_report_average_is_published():
    averages = normalize_averages([average("Frans", P, 1, "6,9", 6.9)])
    assert averages == [{
        "vak": "Frans", "gemiddelde": "6,9", "cijfer": 6.9,
        "periodes": [{"periode": 1, "periode_gemiddelde": "6,9", "rapport_gemiddelde": None}],
    }]


def test_unusable_average_rows_are_skipped_not_estimated():
    rows = [
        "not a dict",
        raw("Nederlands", "5,8", 5.8, "2026-10-16T15:21:04"),  # a grade, not an average
        average("", R, 1, "6,0", 6.0),  # no subject
        average("Latijn", R, 1, "", None),  # nothing published yet
        average("Latijn", R, True, "6,0", 6.0),  # period is not a number
        {**average("Duits", R, 1, "6,0", 6.0), "periode": None},
    ]
    assert normalize_averages(rows) == []
    assert normalize_averages([]) == []


def test_rows_with_unexpected_additional_objects_are_skipped():
    odd = [
        {**average("Latijn", R, 1, "6,0", 6.0), "additionalObjects": ["vaknaam"]},
        {**average("Latijn", P, 1, "6,0", 6.0), "additionalObjects": "Latijn"},
        {**average("Grieks", R, 1, "6,0", 6.0), "additionalObjects": 7},
    ]
    # The odd rows are dropped, the valid rows around them still come through.
    assert normalize_averages(odd[:1] + AVERAGES + odd[1:]) == normalize_averages(AVERAGES)


def test_headline_follows_the_last_listed_period_not_a_later_report_only_row():
    rows = [
        average("wiskunde", P, 1, "7,1", 7.1), average("wiskunde", R, 1, "7,08", 7.08),
        average("wiskunde", P, 2, "5,7", 5.7), average("wiskunde", R, 2, "6,44", 6.44),
        # report-only rows for periods without grades, one of them different
        average("wiskunde", R, 3, "6,44", 6.44), average("wiskunde", R, 4, "6,71", 6.71),
    ]
    wiskunde = normalize_averages(rows)[0]
    assert [p["periode"] for p in wiskunde["periodes"]] == [1, 2]
    assert wiskunde["gemiddelde"] == "6,44" and wiskunde["cijfer"] == 6.44


def test_subject_with_report_averages_only_shows_the_latest_one():
    rows = [average("Latijn", R, 1, "6,26", 6.26), average("Latijn", R, 2, "6,48", 6.48)]
    assert normalize_averages(rows) == [
        {"vak": "Latijn", "gemiddelde": "6,48", "cijfer": 6.48, "periodes": []}]


def grade_sensor(grades, averages):
    sensor = object.__new__(SomtodayLatestGradeSensor)
    sensor.student = "a"
    sensor.coordinator = SimpleNamespace(data={
        "grades_by_student": {"a": grades}, "grade_averages_by_student": {"a": averages}})
    return sensor


def test_sensor_lists_averages_outside_recorder_history():
    sensor = grade_sensor(normalize_grades(ITEMS), normalize_averages(AVERAGES))
    attributes = sensor.extra_state_attributes
    assert [a["vak"] for a in attributes["gemiddelden"]] == [
        "Engels", "lichamelijke opvoeding", "wiskunde"]
    assert sensor.native_value == "5,8" and len(attributes["cijfers"]) == 4
    assert "gemiddelden" in SomtodayLatestGradeSensor._unrecorded_attributes


def test_sensor_tells_no_averages_apart_from_unreadable_averages():
    # Read, but the school publishes none: an empty list.
    assert grade_sensor(normalize_grades(ITEMS), []).extra_state_attributes["gemiddelden"] == []
    # Not readable: the attribute is absent instead of looking empty.
    assert "gemiddelden" not in grade_sensor(normalize_grades(ITEMS), None).extra_state_attributes


def averages_coordinator(monkeypatch):
    import custom_components.somtoday.coordinator as module

    coordinator = object.__new__(SomtodayCoordinator)
    coordinator.entry = SimpleNamespace(entry_id="test", data={"token": {}}, options={})
    coordinator.hass = SimpleNamespace()
    coordinator.client = SimpleNamespace(
        token={}, students=AsyncMock(return_value=[{"links": [{"id": "a"}]}]),
        appointments=AsyncMock(return_value=[]), grades=AsyncMock(return_value=ITEMS),
        grade_averages=AsyncMock(return_value=AVERAGES), holidays=AsyncMock(return_value=[]),
        assessments=AsyncMock(return_value=[]),
    )
    coordinator._holidays = {}
    coordinator._holidays_checked = None
    coordinator.export_ready = False
    monkeypatch.setattr(module.ir, "async_delete_issue", Mock())
    return coordinator


@pytest.mark.asyncio
async def test_failed_averages_leave_grades_alone_and_keep_the_last_known(monkeypatch):
    from custom_components.somtoday.api import SomtodayApiError

    coordinator = averages_coordinator(monkeypatch)
    coordinator.client.grade_averages.side_effect = SomtodayApiError("HTTP 400")
    result = await coordinator._async_update_data()
    assert result["grade_averages_by_student"] == {"a": None}
    assert len(result["grades_by_student"]["a"]) == 4

    coordinator.client.grade_averages.side_effect = None
    result = await coordinator._async_update_data()
    assert len(result["grade_averages_by_student"]["a"]) == 3

    coordinator.client.grade_averages.side_effect = SomtodayApiError("HTTP 503")
    result = await coordinator._async_update_data()
    assert len(result["grade_averages_by_student"]["a"]) == 3


@pytest.mark.asyncio
async def test_expired_login_while_reading_averages_requests_reauthentication(monkeypatch):
    from homeassistant.exceptions import ConfigEntryAuthFailed

    from custom_components.somtoday.api import SomtodayAuthenticationError

    coordinator = averages_coordinator(monkeypatch)
    coordinator.client.grade_averages.side_effect = SomtodayAuthenticationError("expired")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()
