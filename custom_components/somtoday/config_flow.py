"""Config flow for Somtoday."""

from __future__ import annotations

import secrets
from typing import Any
from urllib.parse import parse_qs, urlparse

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components.calendar.const import CalendarEntityFeature
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import config_entry_oauth2_flow as oauth2
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig, SelectSelectorMode
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig

from .api import (
    SomtodayApiError,
    SomtodayAuthenticationError,
    SomtodayClient,
    build_authorize_url,
    generate_pkce,
)
from .const import (
    AUTHORIZE_URL,
    CLIENT_ID,
    CONF_ORGANIZATION,
    CONF_PROVIDER,
    CONF_TOKEN,
    DOMAIN,
    HOLIDAY_MODE_DAILY,
    HOLIDAY_MODE_FULL_WEEKS,
    HOLIDAY_MODE_SCHOOL_DAYS,
    TOKEN_URL,
)

# Only the automatic flow opts into the browser rewrite. The extension strips
# this marker before returning HA's unmodified, signed state to its callback.
STATE_PREFIX = "ha-somtoday-v1."
MANUAL_LOGIN = "manual_login"
EXTENSION_LINKS = {
    "download_url": (
        "https://raw.githubusercontent.com/digital-IMEI/home-assistant-somtoday/"
        "02bb06d6c5ed18a8130f9f17dd95358359c95c2e/downloads/Somtoday-inloghulp-1.1.0.zip"
    ),
    "guide_base": (
        "https://github.com/digital-IMEI/home-assistant-somtoday/blob/v0.12.0/oauth_rewriter"
    ),
}
INSTALL_HELP = {
    **EXTENSION_LINKS,
    "edge_settings": "edge://extensions",
    "chrome_settings": "chrome://extensions",
}

HOLIDAY_MODE_CHOICES = {
    HOLIDAY_MODE_SCHOOL_DAYS: "One event · Somtoday dates",
    HOLIDAY_MODE_FULL_WEEKS: "One event · include surrounding weekends",
    HOLIDAY_MODE_DAILY: "One all-day event per Somtoday date",
}


class SomtodayConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a Somtoday config flow."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SomtodayOptionsFlow()

    def __init__(self) -> None:
        self._client: SomtodayClient | None = None
        self._organizations: list[dict[str, Any]] = []
        self._organization: dict[str, Any] | None = None
        self._providers: list[dict[str, Any]] = []
        self._provider: dict[str, Any] | None = None
        self._verifier = ""
        self._state = ""
        self._authorize_url = ""
        self._manual = False
        self._external_code: str | None = None

    async def async_step_reauth(self, entry_data):
        """Renew credentials in place, retaining calendar ownership and options."""
        self._client = SomtodayClient(async_get_clientsession(self.hass))
        self._organization = entry_data[CONF_ORGANIZATION]
        self._provider = entry_data.get(CONF_PROVIDER)
        if "my" not in self.hass.config.components:
            return await self._start_authorization()
        return await self.async_step_login()

    async def async_step_login(self, user_input=None, *, error=None):
        """Start reauth on confirmation, or retry with a fresh PKCE pair."""
        if user_input is not None:
            self._manual = user_input.get(MANUAL_LOGIN, False)
            return await self._start_authorization()
        return self.async_show_form(
            step_id="login",
            description_placeholders=dict(INSTALL_HELP),
            data_schema=vol.Schema({vol.Optional(MANUAL_LOGIN, default=False): bool}),
            errors={"base": error} if error else {},
        )

    async def async_step_user(self, user_input=None):
        """Show all available Somtoday organizations in a dropdown."""
        errors: dict[str, str] = {}
        if self._client is None:
            self._client = SomtodayClient(async_get_clientsession(self.hass))

        if not self._organizations:
            try:
                organizations = await self._client.organizations()
            except SomtodayApiError:
                errors["base"] = "cannot_connect"
            else:
                self._organizations = sorted(
                    organizations,
                    key=lambda item: (
                        str(item.get("naam", "")).casefold(),
                        str(item.get("plaats", "")).casefold(),
                    ),
                )

        if user_input is not None and self._organizations:
            selected_uuid = user_input[CONF_ORGANIZATION]
            selected = next(
                (
                    item
                    for item in self._organizations
                    if item.get("uuid") == selected_uuid
                ),
                None,
            )
            if selected is None:
                errors["base"] = "organization_not_found"
            else:
                self._manual = user_input.get(MANUAL_LOGIN, False)
                return await self._select_organization(selected)

        choices = {
            str(item["uuid"]): self._organization_label(item)
            for item in self._organizations
            if item.get("uuid")
        }
        fields = {}
        if choices:
            fields[vol.Required(CONF_ORGANIZATION)] = vol.In(choices)
            if "my" in self.hass.config.components:
                fields[vol.Optional(MANUAL_LOGIN, default=False)] = bool
        return self.async_show_form(
            step_id="user",
            description_placeholders=dict(INSTALL_HELP),
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    @staticmethod
    def _organization_label(organization: dict[str, Any]) -> str:
        """Build a readable organization label."""
        name = str(organization.get("naam", "Onbekende school"))
        place = str(organization.get("plaats", "")).strip()
        return f"{name} — {place}" if place and place.casefold() != name.casefold() else name

    async def _select_organization(self, organization: dict[str, Any]):
        self._organization = organization
        self._providers = organization.get("oidcurls") or []
        self._provider = self._providers[0] if self._providers else None
        return await self._start_authorization()

    async def async_step_provider(self, user_input=None):
        """Select an SSO provider when a school advertises more than one."""
        choices = {
            str(index): provider.get("omschrijving", provider.get("url", str(index)))
            for index, provider in enumerate(self._providers)
        }
        if user_input is not None:
            self._provider = self._providers[int(user_input[CONF_PROVIDER])]
            return await self._start_authorization()
        return self.async_show_form(
            step_id="provider",
            data_schema=vol.Schema({vol.Required(CONF_PROVIDER): vol.In(choices)}),
        )

    async def _start_authorization(self):
        """Use HA's callback when available, keeping Somtoday's registered URI."""
        self._external_code = None
        self._verifier, challenge = generate_pkce()
        if self._manual or "my" not in self.hass.config.components:
            self._state = secrets.token_urlsafe(16)
            self._authorize_url = build_authorize_url(
                self._organization["uuid"], challenge, self._state
            )
            return await self.async_step_authorize()

        # HA signs the flow ID and My Home Assistant destination. Somtoday
        # requires the same native redirect URI at authorization and exchange.
        implementation = oauth2.LocalOAuth2Implementation(
            self.hass, DOMAIN, CLIENT_ID, "", AUTHORIZE_URL, TOKEN_URL
        )
        ha_url = await implementation.async_generate_authorize_url(self.flow_id)
        signed_state = parse_qs(urlparse(ha_url).query)["state"][0]
        self._authorize_url = build_authorize_url(
            self._organization["uuid"], challenge, STATE_PREFIX + signed_state
        )
        return await self.async_step_auth()

    async def async_step_auth(self, user_input=None):
        """HA verifies the signed state before dispatching its decoded payload."""
        if user_input is None:
            return self.async_external_step(
                step_id="auth",
                url=self._authorize_url,
                description_placeholders=dict(EXTENSION_LINKS),
            )

        state = user_input.get("state")
        code = user_input.get("code")
        if (
            isinstance(state, dict)
            and state.get("flow_id") == self.flow_id
            and state.get("redirect_uri") == oauth2.MY_AUTH_CALLBACK_PATH
            and "error" not in user_input
            and isinstance(code, str)
            and code
        ):
            self._external_code = code
        else:
            self._external_code = None
        return self.async_external_step_done(next_step_id="finish")

    async def async_step_finish(self, user_input=None):
        """Resume in the original dialog after HA closes the OAuth window."""
        code, self._external_code = self._external_code, None
        if not code:
            return await self.async_step_login(error="login_interrupted")
        return await self._finish_login(code, manual=False)

    async def async_step_authorize(self, user_input=None):
        """Support the existing manual flow without the redirect extension."""
        if user_input is None:
            return self._manual_form()
        try:
            query = parse_qs(
                urlparse(user_input["callback_url"].strip()).query,
                keep_blank_values=True,
            )
        except ValueError:
            return self._manual_form("invalid_callback")
        codes = query.get("code", [])
        if (
            not self._state
            or query.get("state") != [self._state]
            or len(codes) != 1
            or not codes[0]
            or "error" in query
        ):
            return self._manual_form("invalid_callback")
        return await self._finish_login(codes[0], manual=True)

    def _manual_form(self, error=None):
        return self.async_show_form(
            step_id="authorize",
            description_placeholders={"authorize_url": self._authorize_url},
            data_schema=vol.Schema({vol.Required("callback_url"): str}),
            errors={"base": error} if error else {},
        )

    async def _finish_login(self, code: str, *, manual: bool):
        """Both paths share PKCE exchange and the existing account check."""
        try:
            await self._client.exchange_code(code, self._verifier)
            students = await self._client.students()
            # Checking the students can itself refresh and rotate the grant.
            token = dict(self._client.token)
        except SomtodayAuthenticationError:
            error = "invalid_auth"
        except SomtodayApiError:
            error = "cannot_connect"
        else:
            student_ids = sorted(
                str((item.get("links") or [{}])[0].get("id", ""))
                for item in students
                if (item.get("links") or [{}])[0].get("id")
            )
            unique_id = f"{self._organization['uuid']}:{','.join(student_ids)}"
            if self.context.get("source") == "reauth":
                entry = self._get_reauth_entry()
                if entry.unique_id == unique_id and student_ids:
                    return self.async_update_reload_and_abort(
                        entry, data_updates={CONF_TOKEN: token}
                    )
                error = "wrong_account"
            elif not student_ids:
                error = "no_students"
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                title = ", ".join(
                    str(item.get("roepnaam") or item.get("achternaam") or "Leerling")
                    for item in students
                )
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_ORGANIZATION: self._organization,
                        CONF_PROVIDER: self._provider,
                        CONF_TOKEN: token,
                    },
                )

        if manual:
            return self._manual_form(error)
        return await self.async_step_login(error=error)


class SomtodayOptionsFlow(config_entries.OptionsFlow):
    """Configure independent school-day and lesson calendar exports."""

    def _students(self) -> dict[str, str]:
        """Return the currently available children."""
        from .export import item_id

        coordinator = self.hass.data[DOMAIN][self.config_entry.entry_id]
        return {
            item_id(student): str(
                student.get("roepnaam")
                or student.get("achternaam")
                or item_id(student)
            )
            for student in coordinator.data.get("students", [])
            if item_id(student)
        }

    def _old_options(self) -> dict[str, Any]:
        """Combine account defaults with this child's saved route."""
        return {
            **self.config_entry.options,
            **self.config_entry.options.get("exports", {}).get(self.student, {}),
        }

    def _calendar_choices(self) -> dict[str, str]:
        """Return calendars that support both creation and deletion."""
        choices = {}
        required = (
            CalendarEntityFeature.CREATE_EVENT | CalendarEntityFeature.DELETE_EVENT
        )
        for state in self.hass.states.async_all("calendar"):
            if getattr(state, "state", None) in ("unavailable", "unknown"):
                continue
            supported = state.attributes.get("supported_features", 0)
            if isinstance(supported, int) and (supported & required) == required:
                choices[state.entity_id] = state.name
        return choices

    def _todo_choices(self):
        from .homework import compatible
        return {state.entity_id: state.name for state in self.hass.states.async_all("todo")
                if state.entity_id.startswith("todo.") and compatible(state)}

    def _save_options(self, route: dict[str, Any]):
        """Save this child's route without changing routes for other children."""
        options = dict(self.config_entry.options)
        options.pop("preview", None)
        routes = dict(options.get("exports", {}))
        route["automatic_day_title"] = self._automatic_day_title
        for kind in ("appointment", "day", "week"):
            key = f"homework_include_{kind}"
            route[key] = self._old_options().get(key, True)
        if "homework_weekly_friday" in self._old_options():
            route["homework_weekly_friday"] = self._old_options()["homework_weekly_friday"]
        if getattr(self, "_enable_homework", False):
            route.update(self._homework_route)
        if getattr(self, "_enable_absences", False):
            route.update(getattr(self, "_absence_route", {}))
        else:
            # Removed rather than set to false, so switching the overview off
            # cannot leave a stale enabled flag that keeps the fetch alive.
            route.pop("absences_enabled", None)
            route.pop("absence_remarks", None)

        if getattr(self, "_enable_live_activity", False):
            route.update(self._live_activity_route)

        routes[self.student] = route
        options.update(self._pending_settings)
        options["exports"] = routes
        return self.async_create_entry(title="", data=options)

    async def async_step_init(self, user_input=None):
        students = self._students()
        old = self.config_entry.options
        defaults = {
            "days_ahead": old.get("days_ahead", 14),
            "scan_interval": old.get("scan_interval", 15),
            "morning_poll_enabled": old.get("morning_poll_enabled", False),
            "morning_poll_interval": old.get("morning_poll_interval", 5),
            "morning_poll_start_hour": old.get("morning_poll_start_hour", 7),
            "morning_poll_end_hour": old.get("morning_poll_end_hour", 8),
        }
        schema = vol.Schema({
            vol.Required("synchronization", default=defaults): section(vol.Schema({
                vol.Required("days_ahead", default=defaults["days_ahead"]): NumberSelector(NumberSelectorConfig(min=1, max=60, step=1, mode=NumberSelectorMode.BOX)),
                vol.Required("scan_interval", default=defaults["scan_interval"]): NumberSelector(NumberSelectorConfig(min=5, max=120, step=1, mode=NumberSelectorMode.BOX)),
                vol.Required("morning_poll_enabled", default=defaults["morning_poll_enabled"]): bool,
                vol.Required("morning_poll_interval", default=defaults["morning_poll_interval"]): NumberSelector(NumberSelectorConfig(min=5, max=120, step=1, mode=NumberSelectorMode.BOX)),
                vol.Required("morning_poll_start_hour", default=defaults["morning_poll_start_hour"]): NumberSelector(NumberSelectorConfig(min=0, max=23, step=1, mode=NumberSelectorMode.BOX)),
                vol.Required("morning_poll_end_hour", default=defaults["morning_poll_end_hour"]): NumberSelector(NumberSelectorConfig(min=1, max=24, step=1, mode=NumberSelectorMode.BOX)),
            }), {"collapsed": False}),
            vol.Required("student_id"): vol.In(students),
        })
        if user_input is not None:
            student = user_input.get("student_id")
            if student not in students:
                return self.async_show_form(
                    step_id="init",
                    data_schema=schema,
                    errors={"base": "invalid_student"},
                )
            self.student = student
            self._pending_settings = {key: (bool(value) if key == "morning_poll_enabled" else int(value)) for key, value in user_input.get("synchronization", defaults).items()}
            return await self.async_step_settings()
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
        )

    async def async_step_calendar_settings(self, user_input=None):
        return await self.async_step_settings(user_input)

    async def async_step_calendar_destinations(self, user_input=None):
        return await self.async_step_destinations(user_input)

    async def async_step_settings(self, user_input=None):
        students = self._students()
        old = self._old_options()
        schema = vol.Schema(
            {
                vol.Required("enable_homework", default=bool(old.get("homework_list"))): bool,
                vol.Required("enable_live_activity", default=bool(old.get("live_activity_targets"))): bool,
                # Opt-in: absence reports and measures carry staff remarks, so
                # nothing is fetched until this is switched on for the child.
                vol.Required(
                    "enable_absences", default=bool(old.get("absences_enabled"))
                ): bool,
                vol.Required(
                    "enable_day", default=bool(old.get("day_calendar"))
                ): bool,
                vol.Required(
                    "enable_lessons", default=bool(old.get("lesson_calendar"))
                ): bool,
                vol.Required("enable_schedule_tests", default=bool(old.get("schedule_test_calendar"))): bool,
                vol.Required("enable_other", default=bool(old.get("other_calendar"))): bool,
                vol.Required(
                    "enable_holidays", default=bool(old.get("holiday_calendar"))
                ): bool,
                vol.Required(
                    "enable_assessments",
                    default=bool(old.get("assessment_calendar")),
                ): bool,
                vol.Required(
                    "days_ahead", default=old.get("days_ahead", 14)
                ): NumberSelector(NumberSelectorConfig(min=1, max=60, step=1, mode=NumberSelectorMode.BOX)),
                vol.Required(
                    "scan_interval", default=old.get("scan_interval", 15)
                ): NumberSelector(NumberSelectorConfig(min=5, max=120, step=1, mode=NumberSelectorMode.BOX)),
            }
        )
        groups = {
            "exports": ("enable_day", "enable_lessons", "enable_schedule_tests", "enable_other", "enable_holidays", "enable_assessments", "enable_homework", "enable_absences", "enable_live_activity"),
        }
        schema = vol.Schema({
            vol.Required(name, default={key.schema: key.default() for key in schema.schema if key.schema in fields}): section(
                vol.Schema({key: value for key, value in schema.schema.items() if key.schema in fields}),
                {"collapsed": False},
            )
            for name, fields in groups.items()
        })
        if user_input is not None:
            # Sections are presentation only; retain the existing option storage format.
            user_input = dict(user_input)
            for name in groups:
                user_input.update(user_input.pop(name, {}))
            if self.student not in students:
                return self.async_show_form(
                    step_id="calendar_settings",
                    data_schema=schema,
                    errors={"base": "invalid_student"},
                    description_placeholders={"student": self.student},
                )
            self._enable_homework = user_input.get("enable_homework", False)
            self._enable_live_activity = user_input.get("enable_live_activity", False)
            self._enable_absences = user_input.get("enable_absences", False)
            self._enable_day = user_input["enable_day"]
            self._enable_lessons = user_input["enable_lessons"]
            self._enable_schedule_tests = user_input.get("enable_schedule_tests", False)
            self._enable_other = user_input.get("enable_other", False)
            self._enable_holidays = user_input["enable_holidays"]
            self._enable_assessments = user_input.get("enable_assessments", False)
            self._automatic_day_title = old.get("automatic_day_title", False)
            # Retain values from the account page; accept legacy flat submissions.
            for key in ("days_ahead", "scan_interval"):
                if key in user_input:
                    self._pending_settings[key] = int(user_input[key])
            return await self.async_step_destinations()

        return self.async_show_form(
            step_id="calendar_settings",
            data_schema=schema,
            description_placeholders={
                "student": students.get(self.student, self.student)
            },
        )

    async def async_step_destinations(self, user_input=None):
        """Choose destination calendars and event titles."""
        students = self._students()
        choices = self._calendar_choices()
        todo_choices = self._todo_choices()
        old = self._old_options()
        services = getattr(self.hass, "services", None)
        notify_services = services.async_services().get("notify", {}) if services else {}
        phone_choices = [f"notify.{name}" for name in notify_services if name.startswith("mobile_app_")]
        errors = {}
        enabled_fields = []
        if self._enable_day:
            enabled_fields.append("day_calendar")
        if self._enable_lessons:
            enabled_fields.append("lesson_calendar")
        if self._enable_holidays:
            enabled_fields.append("holiday_calendar")
        if self._enable_assessments:
            enabled_fields.append("assessment_calendar")
        if self._enable_schedule_tests:
            enabled_fields.append("schedule_test_calendar")
        if self._enable_other:
            enabled_fields.append("other_calendar")

        if user_input is not None:
            # Sections are presentation-only. Accept both the sectioned form used by
            # current HA and the flat form used by older clients/tests.
            user_input = dict(user_input)
            for name in ("calendar_destinations", "event_titles", "school_days", "lessons", "schedule_tests", "other_appointments", "holidays", "holiday_layout", "tests", "homework", "absences", "live_activity"):
                nested = user_input.pop(name, None)
                if isinstance(nested, dict):
                    user_input.update(nested)
            if self.student not in students:
                errors["base"] = "invalid_student"
            elif any(user_input.get(field) not in choices for field in enabled_fields):
                errors["base"] = "invalid_calendar"
            elif getattr(self, "_enable_homework", False) and user_input.get("homework_list") not in todo_choices:
                errors["base"] = "invalid_todo"
            elif getattr(self, "_enable_live_activity", False) and (
                not user_input.get("live_activity_targets")
                or any(target not in phone_choices for target in user_input["live_activity_targets"])
                or user_input.get("live_activity_language", "nl") not in ("nl", "en")
            ):
                errors["base"] = "invalid_live_activity_target"
            else:
                self._live_activity_route = {
                    "live_activity_targets": user_input.get("live_activity_targets", []),
                    "live_activity_language": user_input.get("live_activity_language", old.get("live_activity_language", "nl")),
                    "live_activity_first_line_limit": int(user_input.get("live_activity_first_line_limit", old.get("live_activity_first_line_limit", 28))),
                    "live_activity_second_line_limit": int(user_input.get("live_activity_second_line_limit", old.get("live_activity_second_line_limit", 28))),
                }
                self._homework_route = {
                    "homework_list": user_input.get("homework_list", ""),
                    "homework_title": user_input.get("homework_title", old.get("homework_title", "{student} · {subject} · {topic}")),
                    "homework_bidirectional": user_input.get("homework_bidirectional", False),
                    "homework_weekly_friday": user_input.get(
                        "homework_weekly_friday", old.get("homework_weekly_friday", True)
                    ),
                    **{f"homework_include_{kind}": user_input.get(f"homework_include_{kind}", old.get(f"homework_include_{kind}", True)) for kind in ("appointment", "day", "week")},
                }
                self._absence_route = {
                    "absences_enabled": bool(getattr(self, "_enable_absences", False)),
                    "absence_remarks": user_input.get("absence_remarks", False),
                }
                self._automatic_day_title = user_input.get(
                    "automatic_day_title", old.get("automatic_day_title", False)
                )
                return self._save_options(
                    {
                        "day_calendar": user_input.get("day_calendar", ""),
                        "day_excluded_names": user_input.get("day_excluded_names", "").strip(),
                        "day_exclusion_match": user_input.get("day_exclusion_match", old.get("day_exclusion_match", "exact")),
                        "lesson_homework": user_input.get("lesson_homework", old.get("lesson_homework", False)),
                        "lesson_calendar": user_input.get("lesson_calendar", ""),
                        "schedule_test_calendar": user_input.get("schedule_test_calendar", "") if self._enable_schedule_tests else "",
                        "other_calendar": user_input.get("other_calendar", "") if self._enable_other else "",
                        "schedule_test_prefix": user_input.get("schedule_test_prefix", "" if self._enable_schedule_tests else old.get("schedule_test_prefix", "{student} · ")),
                        "other_prefix": user_input.get("other_prefix", "" if self._enable_other else old.get("other_prefix", "{student} · ")),
                        "holiday_calendar": user_input.get("holiday_calendar", ""),
                        "assessment_calendar": user_input.get(
                            "assessment_calendar", ""
                        ),
                        "day_title": user_input.get(
                            "day_title", old.get("day_title", "School · {student}")
                        ),
                        "lesson_prefix": user_input.get(
                            "lesson_prefix", "" if self._enable_lessons else old.get("lesson_prefix", "{student} · ")
                        ),
                        "holiday_title": user_input.get(
                            "holiday_title",
                            old.get("holiday_title", "{student} · {holiday}"),
                        ),
                        "holiday_mode": user_input.get(
                            "holiday_mode",
                            old.get("holiday_mode", HOLIDAY_MODE_SCHOOL_DAYS),
                        ),
                        "assessment_title": user_input.get(
                            "assessment_title",
                            old.get(
                                "assessment_title",
                                "{student} · {subject} · {type}",
                            ),
                        ),
                    }
                )

        calendar_schema = {}
        for enabled, field in ((self._enable_schedule_tests, "schedule_test_calendar"), (self._enable_other, "other_calendar")):
            if enabled:
                key = vol.Required(field, default=old[field]) if old.get(field) in choices else vol.Required(field)
                calendar_schema[key] = vol.In(choices)
        if self._enable_day:
            day_default = old.get("day_calendar")
            day_key = vol.Required("day_calendar")
            if day_default in choices:
                day_key = vol.Required("day_calendar", default=day_default)
            calendar_schema[day_key] = vol.In(choices)
        if self._enable_lessons:
            lesson_default = old.get("lesson_calendar")
            lesson_key = vol.Required("lesson_calendar")
            if lesson_default in choices:
                lesson_key = vol.Required("lesson_calendar", default=lesson_default)
            calendar_schema[lesson_key] = vol.In(choices)
        if self._enable_holidays:
            holiday_default = old.get("holiday_calendar")
            holiday_key = vol.Required("holiday_calendar")
            if holiday_default in choices:
                holiday_key = vol.Required("holiday_calendar", default=holiday_default)
            calendar_schema[holiday_key] = vol.In(choices)
        if self._enable_assessments:
            assessment_default = old.get("assessment_calendar")
            assessment_key = vol.Required("assessment_calendar")
            if assessment_default in choices:
                assessment_key = vol.Required(
                    "assessment_calendar", default=assessment_default
                )
            calendar_schema[assessment_key] = vol.In(choices)

        title_schema = {
            vol.Optional("day_excluded_names", description={"suggested_value": old.get("day_excluded_names", "")}): TextSelector(TextSelectorConfig(multiline=True)),
            vol.Required("day_exclusion_match", default=old.get("day_exclusion_match", "exact")): SelectSelector(SelectSelectorConfig(options=["exact", "contains"], translation_key="day_exclusion_match", mode=SelectSelectorMode.DROPDOWN)),
            vol.Required(
                "day_title", default=old.get("day_title", "School · {student}")
            ): vol.All(str, vol.Length(min=1, max=100)),
            vol.Required(
                "automatic_day_title", default=old.get("automatic_day_title", False)
            ): bool,
        }
        if getattr(self, "_enable_live_activity", False):
            title_schema[vol.Required("live_activity_targets", default=old.get("live_activity_targets", []))] = SelectSelector(
                SelectSelectorConfig(options=phone_choices, multiple=True, mode=SelectSelectorMode.DROPDOWN)
            )
            title_schema[vol.Required("live_activity_language", default=old.get("live_activity_language", "nl"))] = SelectSelector(
                SelectSelectorConfig(options=[{"value": "nl", "label": "Nederlands"}, {"value": "en", "label": "English"}], mode=SelectSelectorMode.DROPDOWN)
            )
            title_schema[vol.Required("live_activity_first_line_limit", default=old.get("live_activity_first_line_limit", 28))] = NumberSelector(
                NumberSelectorConfig(min=24, max=60, step=1, mode=NumberSelectorMode.BOX)
            )
            title_schema[vol.Required("live_activity_second_line_limit", default=old.get("live_activity_second_line_limit", 28))] = NumberSelector(
                NumberSelectorConfig(min=24, max=60, step=1, mode=NumberSelectorMode.BOX)
            )
        # The native HA timetable always contains individual lessons, so this
        # option is useful even when external lesson export is disabled.
        title_schema[vol.Required(
            "lesson_homework", default=old.get("lesson_homework", False)
        )] = bool
        if self._enable_lessons:
            title_schema[vol.Optional(
                "lesson_prefix", description={"suggested_value": old.get("lesson_prefix", "{student} · ")}
            )] = str
        if self._enable_holidays:
            title_schema[vol.Required(
                "holiday_title", default=old.get("holiday_title", "{student} · {holiday}")
            )] = vol.All(str, vol.Length(min=1, max=100))
            title_schema[vol.Required(
                "holiday_mode", default=old.get("holiday_mode", HOLIDAY_MODE_SCHOOL_DAYS)
            )] = SelectSelector(SelectSelectorConfig(
                options=list(HOLIDAY_MODE_CHOICES), translation_key="holiday_mode",
                mode=SelectSelectorMode.DROPDOWN,
            ))
        if self._enable_assessments:
            title_schema[vol.Required(
                "assessment_title",
                default=old.get("assessment_title", "{student} · {subject} · {type}"),
            )] = vol.All(str, vol.Length(min=1, max=100))
        for enabled, field in ((self._enable_schedule_tests, "schedule_test_prefix"), (self._enable_other, "other_prefix")):
            if enabled:
                title_schema[vol.Optional(field, description={"suggested_value": old.get(field, "{student} · ")})] = str

        if getattr(self, "_enable_homework", False):
            for kind in ("appointment", "day", "week"):
                title_schema[vol.Required(f"homework_include_{kind}", default=old.get(f"homework_include_{kind}", True))] = bool
            title_schema[vol.Required(
                "homework_weekly_friday", default=old.get("homework_weekly_friday", True)
            )] = bool
            todo_key = vol.Required("homework_list")
            if old.get("homework_list") in todo_choices:
                todo_key = vol.Required("homework_list", default=old["homework_list"])
            title_schema[todo_key] = vol.In(todo_choices)
            title_schema[vol.Required("homework_title", default=old.get("homework_title", "{student} · {subject} · {topic}"))] = vol.All(str, vol.Length(min=1, max=200))
            title_schema[vol.Required("homework_bidirectional", default=old.get("homework_bidirectional", False))] = bool
        if getattr(self, "_enable_absences", False):
            # Second, narrower opt-in. Date and reason are useful on a family
            # dashboard; the staff wording about an incident usually is not, and
            # a dashboard is often visible to visitors.
            title_schema[vol.Required("absence_remarks", default=old.get("absence_remarks", False))] = bool
        schema = {}
        fields = {**calendar_schema, **title_schema}
        groups = {
            "school_days": ("day_calendar", "day_title", "automatic_day_title", "day_excluded_names", "day_exclusion_match"),
            "lessons": ("lesson_calendar", "lesson_prefix", "lesson_homework"),
            "schedule_tests": ("schedule_test_calendar", "schedule_test_prefix"),
            "other_appointments": ("other_calendar", "other_prefix"),
            "holidays": ("holiday_calendar", "holiday_title", "holiday_mode"),
            "tests": ("assessment_calendar", "assessment_title"),
            "homework": ("homework_list", "homework_title", "homework_bidirectional", "homework_include_appointment", "homework_include_day", "homework_include_week", "homework_weekly_friday"),
            "absences": ("absence_remarks",),
            "live_activity": ("live_activity_targets", "live_activity_language", "live_activity_first_line_limit", "live_activity_second_line_limit"),
        }
        for name, names in groups.items():
            group = {key: value for key, value in fields.items() if key.schema in names}
            if not group:
                continue
            defaults = {
                key.schema: (user_input[key.schema] if user_input and key.schema in user_input else key.default())
                for key in group
                if (user_input and key.schema in user_input) or key.default is not vol.UNDEFINED
            }
            schema[vol.Required(name, default=defaults)] = section(
                vol.Schema(group), {"collapsed": False}
            )
        if getattr(self, "_enable_homework", False) and not todo_choices:
            errors["base"] = "invalid_todo"
        if getattr(self, "_enable_live_activity", False) and not phone_choices:
            errors["base"] = "invalid_live_activity_target"
        if enabled_fields and not choices:
            errors["base"] = "no_writable_calendars"
        return self.async_show_form(
            step_id="calendar_destinations",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={
                "student": students.get(self.student, self.student),
                "student_placeholder": "{student}",
                "holiday_placeholder": "{holiday}",
                "subject_placeholder": "{subject}",
                "type_placeholder": "{type}",
                "topic_placeholder": "{topic}",
                "help_url": "https://github.com/digital-IMEI/home-assistant-somtoday#calendar-provider-compatibility",
            },
        )
