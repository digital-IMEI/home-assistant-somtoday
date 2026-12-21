"""Latest grades from the pupil's progress file (voortgangsdossier).

The pupil portal's "Laatste cijfers" page reads
``/rest/v1/geldendvoortgangsdossierresultaten/leerling/{id}`` with these column
types and sorts by entry date, newest first. Each item carries the formatted
result as shown in the app ("5,8", or a label such as "+"), the weight and
whether it counts as sufficient.

The same endpoint returns the averages Somtoday keeps per subject when asked
for the average column types: one period average per period ("P1") and a
report average ("R1") that carries on into the periods that follow.
"""

from __future__ import annotations

from typing import Any

GRADE_TYPES = ("Toetskolom", "DeeltoetsKolom", "Werkstukcijferkolom", "Advieskolom")
# Averages Somtoday calculates with the school's own weighting rules. They are
# read as published; nothing is reconstructed from the individual grades.
PERIOD_AVERAGE = "PeriodeGemiddeldeKolom"
REPORT_AVERAGE = "RapportGemiddeldeKolom"
AVERAGE_TYPES = (PERIOD_AVERAGE, REPORT_AVERAGE)


def grade_params() -> list[tuple[str, str]]:
    params = [("type", value) for value in GRADE_TYPES]
    params += [("additional", "vaknaam"), ("additional", "resultaatkolom")]
    params.append(("sort", "desc-geldendResultaatCijferInvoer"))
    return params


def normalize_grades(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return compact grade dicts, newest first; items without a result are skipped."""
    result = []
    for item in items:
        if not isinstance(item, dict):
            continue
        shown = str(item.get("formattedResultaat") or "").strip()
        if not shown:
            continue
        value = item.get("cijfer")
        result.append({
            "vak": str((item.get("additionalObjects") or {}).get("vaknaam") or ""),
            "resultaat": shown,
            "cijfer": None if item.get("isLabel") or value is None else float(value),
            "voldoende": bool(item.get("isVoldoende", True)),
            "weging": item.get("weging"),
            "omschrijving": str(item.get("omschrijving") or ""),
            "toetscode": item.get("toetscode"),
            "periode": item.get("periode"),
            "herkansing": item.get("herkansing"),
            "datum": item.get("datumInvoerEerstePoging"),
        })
    result.sort(key=lambda grade: str(grade["datum"] or ""), reverse=True)
    return result


def average_params() -> list[tuple[str, str]]:
    params = [("type", value) for value in AVERAGE_TYPES]
    params.append(("additional", "vaknaam"))
    return params


def _shown_average(item: dict[str, Any]) -> dict[str, Any] | None:
    shown = str(item.get("formattedResultaat") or "").strip()
    if not shown:
        return None
    value = item.get("cijfer")
    number = None
    if not item.get("isLabel") and isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
    return {"resultaat": shown, "cijfer": number}


def normalize_averages(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the published averages per subject, sorted by subject name.

    ``periodes`` lists the periods that have an average of their own. Somtoday
    carries the report average into every period without grades of its own,
    the running one included, and those report-only rows are left out. ``gemiddelde`` follows the last period
    in that list: its report average, otherwise its own period average, so the
    headline never comes from a period the list does not show. Only a subject
    with report averages alone falls back to the latest of those. Rows that do
    not have the expected shape and subjects without a published average are
    skipped rather than estimated.
    """
    subjects: dict[str, dict[int, dict[str, dict[str, Any]]]] = {}
    for item in items:
        if not isinstance(item, dict) or item.get("type") not in AVERAGE_TYPES:
            continue
        extra = item.get("additionalObjects")
        subject = str(extra.get("vaknaam") or "").strip() if isinstance(extra, dict) else ""
        period = item.get("periode")
        shown = _shown_average(item)
        if not subject or shown is None or isinstance(period, bool) or not isinstance(period, int):
            continue
        subjects.setdefault(subject, {}).setdefault(period, {})[item["type"]] = shown
    result = []
    for subject in sorted(subjects, key=str.casefold):
        periods = []
        for period in sorted(subjects[subject]):
            columns = subjects[subject][period]
            if PERIOD_AVERAGE not in columns:
                continue
            periods.append({
                "periode": period,
                "periode_gemiddelde": columns[PERIOD_AVERAGE]["resultaat"],
                "rapport_gemiddelde": (columns.get(REPORT_AVERAGE) or {}).get("resultaat"),
            })
        headline = periods[-1]["periode"] if periods else max(subjects[subject])
        latest = subjects[subject][headline]
        current = latest.get(REPORT_AVERAGE) or latest.get(PERIOD_AVERAGE)
        result.append({
            "vak": subject,
            "gemiddelde": current["resultaat"],
            "cijfer": current["cijfer"],
            "periodes": periods,
        })
    return result
