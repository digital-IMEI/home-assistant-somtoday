# Somtoday for Home Assistant

An unofficial, community integration for school schedules. Runs inside Home Assistant,
including Home Assistant Green; no separate server, add-on or companion script is needed.
Not affiliated with Somtoday or Topicus. The underlying API is unofficial and may change.

[Download the Edge / Chrome sign-in extension (ZIP)](https://raw.githubusercontent.com/digital-IMEI/home-assistant-somtoday/02bb06d6c5ed18a8130f9f17dd95358359c95c2e/downloads/Somtoday-inloghulp-1.1.0.zip) · [English instructions](oauth_rewriter/README.en.md) · [Nederlandse installatiehulp](oauth_rewriter/README.md)

## Features

### Current features

Timetable Live Activities on iPhone and Live Updates on Android show the current
lesson, upcoming subject and next classroom. Compact text, subject icons and silent
updates keep the information easy to read without repeated alerts. Consecutive
lessons of the same subject in the same known classroom are shown as one block
when they meet without a break, using the final lesson's end time. If a break or
classroom change separates the lessons, the next line says the subject continues;
breaks retain the upcoming lesson time and classroom changes remain visible.

Per-child devices, improved token renewal, separate exports for Rooster, Toets and
other appointments, and readable HTML descriptions are included. See the
[release history](https://github.com/digital-IMEI/home-assistant-somtoday/releases)
for all changes since 0.10.

Update in HACS and restart Home Assistant. No account removal is needed.
Completion write-back remains **experimental and disabled by default**; support
depends on school/account permissions and has not been confirmed for all account types.

### Available features

- School dropdown and browser login (password stays on the school's login page).
- Per-child **Laatste cijfer** sensor with up to 20 recent results in the `cijfers` attribute and,
  when the school publishes them, the average per subject in `gemiddelden`. The averages are the
  ones Somtoday calculated; the integration does not work them out from the grades.
- Two source calendars per child: **Name · Rooster** with only category Rooster appointments and
  **Name · Schooldag** with one event from the first lesson start through the last lesson end.
- Export one event per school day, from the first lesson to the end of the last lesson.
- Independently export individual active lessons to another calendar, or the same calendar.
- Export published Somtoday holidays using one of three all-day event layouts.
- View explicit Somtoday tests per child, automate reminders and optionally export them.
- Choose the destination calendars separately **for each child in the account**.
- The account-level **Calendar sync** diagnostic
  sensor reports results, pending writes and errors. A diagnostic **Retry calendar sync**
  button can explicitly clear an uncertain write after the destination has been repaired.
- Optional absence overview per child, mirroring the portal's Afwezigheid page:
  absences, lates, and "Huiswerk niet gemaakt" / "Materiaal niet in orde" per lesson. Off by default.
- Optional per-child timetable Live Activity: current lesson, next lesson and the
  next classroom on the Lock Screen and Dynamic Island, controlled by a switch.
- Adjustable look-ahead (1–60 days; default 14) and polling (5–120 minutes, default 15).
- Optional faster morning refresh window with custom start/end hours and interval (off by default; e.g. every 5 minutes from 07:00–08:00).
- Default titles include the child's name: `School · Seth`, `Seth · Mathematics`.

## Installation and updates

In HACS, add `https://github.com/digital-IMEI/home-assistant-somtoday` as a custom
repository, category **Integration**. Download the latest numbered release and restart
Home Assistant. Add **Somtoday** under **Settings → Devices & services**.
For manual installation, copy `custom_components/somtoday` into your HA configuration.
After updates restart HA and reload the browser if setup text is cached.

## Timetable Live Activity

### Android support

The Android support uses the same per-child switch and school-day timing.
The Companion phone's registered operating system is detected automatically,
including when both Android and iPhone destinations are selected.

- On Android 16+ with a compatible Companion app, `live_update` requests the native
  Live Update on the Lock Screen/notification shade, with the next room as the
  short status-bar value. Chip visibility depends on the phone and app settings.
- On older Android versions, the persistent/sticky notification fields provide
  an ongoing timetable notification, without the Android 16 Live Update chip.
- The next classroom is also included in the notification body, so it remains
  readable when the compact chip is not displayed. The current/next line order stays consistent, including in the final five minutes.
- A dedicated **Somtoday timetable** channel starts at low importance (silent),
  while high-priority transport requests prompt delivery. The phone's channel
  settings can override its notification behavior. Updates use the same tag.
- Turning off the switch clears the Android notification. Android cards are not
  cleared/restarted at the iOS eight-hour activity limit.

Android support is included from 0.11.1.

### Phone setup

1. Open **Settings → Devices & services → Somtoday → Configure** and select the child.
2. Enable **Timetable Live Activity**. In the following **Live Activity** section,
   select the child's Home Assistant Companion phone and choose Dutch or English.
   Set **Maximum characters on first body line** and **Maximum characters on second body line**
   (each 24–60; default 28) to suit
   the phone's text size.
   You can select several phones. Calendar export is not required.
3. Save, then turn on **Name · Live Activity** (for Seth, normally
   `switch.seth_live_activity`). Add this switch to your dashboard if desired.

The switch stays armed across days and HA restarts. Turning it off clears the
activity immediately. Disabling the feature in Configure removes its phone selection.
Existing calendar exports and other children's settings are preserved.

The card uses the **fixed Home Assistant Companion layout**. The title stays
`Seth · Volgend lokaal`, the body shows the current lesson with its room and end time,
followed by the next subject and start time. The short value at the top right,
and in the compact Dynamic Island, is always the **next classroom**. No progress
bar or chronometer is sent, since those replace the room/body in the native layout.

| Time | Card content |
| --- | --- |
| 15 minutes before the first lesson | First subject, start time and classroom. |
| During a lesson | Current subject, room and end time; next subject and start time. Next room on the right. |
| Final 5 minutes, when another lesson follows | Current/next line order stays unchanged; the left icon stays with the current subject until the lesson ends. |
| Between lessons and during breaks | Next subject, start time and classroom. |
| Last lesson | Current lesson and “Last lesson today”; no next classroom. |
| After the last lesson | “Done for today”, then removed after 10 minutes. |
| No active lessons today | No card; the switch remains armed for the next school day. |

Cancelled appointments and explicit breaks are skipped. Missing rooms are shown
as unknown, not guessed. Lesson transitions are scheduled against the cached
timetable at their exact times, independently of the Somtoday polling interval.
Changes from Somtoday appear after the integration's next successful refresh.
Only changed content is pushed. Failed phones retry after one minute independently
of successful phones; the switch attributes report the phase and failed-target count.
On source failure, an already active card shows “Timetable temporarily unavailable”
and clears the displayed classroom until the source recovers.

Requires HA Core 2026.7 or later, an iPhone with iOS 17.2 or later and a Companion
version with Live Activities enabled and its tokens synchronized. HA must be
reachable from the phone at school. iOS may delay pushes, so scheduled transitions
are not a delivery guarantee. An unusually long school day renews the activity
after 7 h 55 min, before iOS's 8-hour expiry. Cards are sent with sound disabled.
Read the [Companion Live Activities documentation](https://companion.home-assistant.io/docs/notifications/live-activities/)
for supported app versions, configuration and platform limitations.

## Signing in with Edge or Chrome

Already connected? Keep your account and settings. There is no need to sign in again after updating.

1. [Download the Somtoday extension (ZIP)](https://raw.githubusercontent.com/digital-IMEI/home-assistant-somtoday/02bb06d6c5ed18a8130f9f17dd95358359c95c2e/downloads/Somtoday-inloghulp-1.1.0.zip). Extract it to a permanent folder.
2. In a regular desktop window, open `edge://extensions` or `chrome://extensions`.
   Disable older Somtoday helpers, enable **Developer mode** and choose **Load unpacked**.
   Select the folder containing `manifest.json`. Keep that folder in place.
3. In Home Assistant, open the sign-in repair or select a school during setup.
   Leave **Sign in manually** unchecked. Continue, click **Open website** and sign in.
4. If My Home Assistant asks for your instance, check the address and port.
   Return to the original dialog. No copying or toolbar click is required.

[English guide](oauth_rewriter/README.en.md) · [Nederlandse uitleg](oauth_rewriter/README.md)

The extension only listens for top-level redirects on two Somtoday hosts.
It routes marked callbacks to the fixed My Home Assistant OAuth destination.
It needs no access to the Home Assistant page, stores no codes and offers an optional
readiness check via the toolbar icon. HA verifies its signed state and uses PKCE for the exchange.
Never share a callback URL. Disable the extension after login if desired.

If the browser stays on Somtoday, check that the new extension is enabled
for Somtoday in the same browser profile. Close the pending flow and retry
with **Sign in manually** if needed. Without the `my` integration, Home
Assistant uses the manual flow automatically.

### Manual sign-in without the rewriter

The [legacy login helper](login_helper/) can copy the temporary callback
for manual sign-in. Alternatively, follow the steps below.

Use a desktop browser (Chrome, Edge or Firefox) for initial setup. A phone may open
the Somtoday app before you can copy the return URL.

1. Select the organization from the dropdown. Some schools appear under a school group
   rather than their location name. Do not assume all Sophianum or LVO users use the same tenant.
2. Click **Open the Somtoday sign-in page** in a new tab. Leave the HA setup dialog open.
   Always use the link in the **current Home Assistant setup popup**. Opening the
   regular Somtoday website can sign you in successfully but will not complete this flow.
3. **Before logging in**, open the browser's Developer Tools with **F12**.
   This means the browser tools, not Home Assistant's Developer Tools menu.
4. Open **Network**, enable **Preserve log** (Firefox: **Persist Logs**), and select **All**.
   Clear existing requests if helpful. Then complete the school login normally.
5. The server redirects to a URL beginning
   `somtoday://nl.topicus.somtoday.leerling/oauth/callback?code=…&state=…`.
   A browser may not display this in its address bar. That is expected.
6. In Network, inspect the final redirect requests. In **Headers → Response Headers**,
   find **Location** containing the `somtoday://` URL. Copy the **entire header value**.
   Depending on the browser it may instead appear as a failed request URL, or in a
   **Console** message reporting that the custom protocol cannot be opened.
7. Paste that complete URL into the HA **callback URL** field and submit.

The callback must contain both `code=` and `state=` from the current HA setup attempt.
An `https://inloggen.somtoday.nl/?auth=…` address is an intermediate login redirect,
not the callback to paste. Complete login using the popup's link and inspect the final redirect.
Do not enter the fixed callback prefix, the web timetable URL, a test link's callback,
or the authorization request URL. Codes are temporary and single-use.
If requests were not preserved, repeat login using the link in the still-open HA dialog;
if you restarted setup, use its new link. Never export or share a HAR, cookies, tokens,
passwords or callback URLs. A callback is a temporary credential.

If you only see a bare `callback_url` field with no login link, check your installed
version, restart HA and refresh the browser. English and Dutch translations are bundled
and tested. The callback flow has been verified by a Sophianum user; browser behavior
and other schools' identity providers may differ.

You can use a parent account to read children visible to that account, or a student
account for that student. On parent accounts with multiple children, study-guide
assignments are used only when Somtoday identifies the owning child. If that
metadata is missing, assessments/homework sync pauses instead of risking sibling
data exposure or deleting existing tasks. Report only redacted diagnostics. Reading homework does not prove permission to mark it completed.
Student-account write-back has not been verified; it is not a guaranteed workaround.

#### Where to find the callback

| Screen | Action |
| --- | --- |
| HA Somtoday setup popup | Open its **Open the Somtoday sign-in page** link. |
| New browser tab, Developer Tools → Network | Enable **Preserve log**, then sign in. |
| Final redirect → Headers → Response Headers → Location | Copy the complete `somtoday://…?code=…&state=…` value. |
| Original HA popup → callback URL | Paste that value and submit. |

This is a navigation guide, not a screenshot of a particular school's sign-in screen.

### Optional time-window polling

In **Configure → Account settings → Synchronization**, enable **Faster updates
during a time window** if desired. Set normal interval, faster interval and
start/end as local whole hours. Example: 15 minutes normally, 5 minutes
between 07:00 and 08:00. Starts are inclusive, ends exclusive. The setting
defaults to off and applies to all children on the account. Polling is not
instantaneous; a school may rate-limit frequent queries.

## Configure calendar export

1. First configure a writable destination calendar integration in Home Assistant. A Local
   Calendar works directly. For Google, complete the dedicated setup below first.
2. Open **Settings → Devices & services → Somtoday → Configure** (options).
3. Select a child and enable the school-day appointment, individual lesson appointments,
   published holiday appointments, or any combination. Submit to continue.
4. Choose a destination calendar for each enabled export. Only available calendars supporting
   create and delete are offered. Somtoday's own read-only calendars cannot be destinations.
5. Set titles. The literal `{student}` in a title or prefix is replaced with that child's
   first name. In holiday titles, `{holiday}` becomes Somtoday's published holiday name.
   You may enter a distinctive full name yourself if children share a first name.
   Clear **Lessons · title prefix** to export only the lesson title. Saving a blank
   prefix keeps it blank. Existing managed lesson events in the active export window
   are renamed on the next successful sync; entity names still identify the child.
6. **Write permissions are required** in the destination integration and at the provider.
   Start with **Days ahead = 1** and verify the actual events in your destination calendar.
   Enabled exports perform real writes; there is no Preview only mode.
7. Repeat configuration for other children. Their saved destinations remain intact.
8. Once the one-day test is correct, increase Days ahead as needed. Interval and days-ahead
   apply to the whole account. Options reload the integration; no HA restart is needed.

On a full Home Assistant start, Somtoday waits until HA is running and checks configured
destination calendars every five seconds. Reconciliation begins as soon as they are ready;
only an unavailable destination can consume the two-minute maximum startup grace period.
The source calendars remain available and Calendar sync shows `starting` without a Repairs
warning while waiting. A normal options reload starts reconciliation immediately because the
other calendar platforms are already running. Persistent destination failures still produce a
Repairs warning.
Rotated Somtoday tokens are saved without reloading the integration, so calendar entities do
not briefly become unavailable during normal polling. Changing Configure options still reloads
the integration once so the new settings and entities are applied.

**Upgrading from 0.5.0:** Preview only has been removed. Previously enabled destinations
will now receive real writes, even if the old Preview setting was enabled. Disable unwanted
exports before upgrading.

All outputs can use the same family calendar. Identity includes account, child, output
type and source appointment/day, so siblings and output types remain separate.

### Automatic school-day title

Optional, disabled by default and configured separately for each child. When enabled,
all active timetable appointments on a day must have exactly the same non-empty title
(ignoring surrounding whitespace). Breaks and cancelled appointments do not count.
The shared title then replaces the normal school-day title in both the HA Schooldag
calendar and the school-day export. Individual lessons and holidays are unchanged.

Text before the first underscore is removed; remaining underscores become spaces,
repeated whitespace is collapsed and capitalization is preserved. For example,
`PREFIX_Special_activity` becomes `Special activity`. `Sports day` remains `Sports day`.
The activity title replaces the entire title, including any configured child-name prefix;
calendar entity names still include the child name. Different or missing titles, or an
empty result after formatting, retain the normal title. A single appointment also qualifies.
This detects a shared title, not a confirmed excursion or special day; a day with only
one subject may qualify too. Begin/end times and event ownership do not change.
You can use the HA Schooldag calendar's event title in existing calendar-trigger automations;
no extra binary sensor is added.

### Google Calendar destination setup

1. Add Home Assistant's built-in
   [Google Calendar integration](https://www.home-assistant.io/integrations/google/) and
   select **read/write** in its options. Read-only calendars are deliberately not offered
   as Somtoday destinations.
2. Google Workspace administrators may also need to open **Admin console → Security →
   Access and data control → API controls → Manage App Access**. Locate the exact Home
   Assistant OAuth client ID used under **HA → Settings → Devices & services → Application
   credentials**. Grant **Specific Google data** access to its requested Google Calendar
   scopes for the relevant organizational unit. **Trusted** also works but grants broader
   access than this integration needs.
3. After changing Workspace policy, reauthorize or reload the Google Calendar integration.
   If its former entities say *This entity is no longer being provided*, make a Home
   Assistant backup, remove only the Google Calendar integration entry, and add it again
   with the same account and read/write access. Google Calendar data is not deleted by
   removing the HA integration. Do not manually delete the orphaned entities first.
4. Verify writes independently under **Developer Tools → Actions** before enabling the
   Somtoday export:

   ```yaml
   action: google.create_event
   target:
     entity_id: calendar.your_calendar
   data:
     summary: Home Assistant write test
     start_date_time: "2026-09-11 20:00:00"
     end_date_time: "2026-09-11 20:30:00"
   ```

Somtoday automatically uses `google.create_event` for Google Calendar entities and
`calendar.create_event` for other writable calendar integrations. Google may take time to
return a newly created event through Home Assistant's local calendar cache. A successful
write is completed immediately: Somtoday records it persistently, removes an outdated
version straight away and does not create a duplicate while HA's cache catches up.

## Synchronization behavior and limits

- Reads from today up to the selected look-ahead boundary. The source may not have
  published that far ahead. It does not fetch historical schedules or promise an entire term.
- Every published holiday overlapping that window uses the selected holiday layout. Somtoday's
  inclusive final holiday date is converted to the exclusive end date required by calendar
  providers, so the event covers the intended dates without adding a visible day.
- School-day events include gaps/tussenuren between the first and last lesson.
  Breaks do not define the boundaries. Only appointments classified as timetable/mandatory
  and active are exported; homework and personal appointments are not lesson exports.
- An opaque marker in the description identifies managed events. Do not remove that marker.
  Ordinary appointments and other children's disabled outputs are left alone.
- Identical events are not recreated. Changed events are **replaced**: the new version is
  created first and the old one is deleted as soon as the write action succeeds. Google
  Calendar's HA entity currently lacks an update operation. The event ID changes. Do not attach
  guests, custom reminders or personal notes to managed events; those edits are not preserved.
- Each target calendar is queried only once per synchronization. A slow provider cache is not
  queried again immediately after writing and therefore cannot hold up reconciliation. After
  a successful batch, Somtoday requests one delayed `homeassistant.update_entity` refresh in
  the background so HA can pick up provider changes sooner without blocking the export.
- Cancelled/removed lessons and empty school days remove corresponding managed events
  inside the current synchronization window. Past days are left intact. A failed source fetch
  or incomplete pagination prevents synchronization.
- **Changing or disabling a destination does not clean the old calendar.** Remove old
  exported events manually if needed. Reducing the look-ahead leaves events beyond the new
  boundary unchanged. Removing the integration also leaves exported events in place.
- Successful writes may temporarily report `awaiting_visibility` in the diagnostic sensor while
  Home Assistant still returns a stale provider cache. This does not delay or fail synchronization.
  If a calendar write times out, the integration records the uncertain operation persistently.
  It waits until that event is visible before retrying, to avoid duplicate creation after restart.
  If it never becomes visible, synchronization needs investigation; do not repeatedly
  reinstall or edit HA storage. After verifying that the destination contains no matching
  Somtoday event, press the diagnostic **Retry calendar sync** button once. This clears
  uncertain writes and immediately requests reconciliation. A definite provider rejection,
  such as an HA permission error, is cleared automatically and can be retried after repair.
- Target failures appear in **Calendar sync**; the source roster is kept available.
  Some calendar providers have delayed read-after-write behavior. Google Calendar and Local
  Calendar are supported routes; automated adapter tests do not prove live account permissions.
  Other providers need create, delete and UID-bearing event-query features.

## Calendar provider compatibility

Somtoday uses Home Assistant's calendar contract wherever possible. It lists available
entities advertising **CREATE_EVENT and DELETE_EVENT**; this is a capability check, not
proof that a remote server will accept a write. Providers check actual permissions during
creation. Somtoday has no access to your other accounts' credentials and does not create
test appointments in every calendar while you open the form.

| Calendar | Route | Setup and limitations |
| --- | --- | --- |
| Google / Workspace | Built-in Google Calendar; `google.create_event` | Enable read/write and grant OAuth Calendar access. Workspace policy may require explicitly permitting this OAuth client. See the Google destination section above. |
| Local Calendar | Built-in Local Calendar; `calendar.create_event` | Add a Local Calendar in HA; no external credentials. Supports full reconciliation. |
| Outlook / Microsoft 365 | [MS365 Calendar](https://github.com/RogerSelwyn/MS365-Calendar); `calendar.create_event` | Install the HA custom integration and follow its authentication instructions. Enable updates and grant `Calendars.ReadWrite`; shared calendars need `Calendars.ReadWrite.Shared` plus mailbox access. See [provider permissions](https://github.com/RogerSelwyn/MS365-Calendar/blob/main/docs/permissions.md). Read-only/basic-calendar configurations are unsuitable. |
| Apple iCloud | Built-in CalDAV | Configure `https://caldav.icloud.com/` with an Apple app-specific password. HA 2026.8.2 CalDAV advertises creation only, without deletion: **not a full-sync destination in this release**. Read-only ICS links also cannot receive writes. |
| Nextcloud / ownCloud / Synology / other CalDAV | Built-in CalDAV | Same deletion limitation as iCloud in HA 2026.8.2. A future or alternative HA calendar integration exposing create/delete and event UIDs will be eligible automatically. |
| Other providers | `calendar.create_event` | Eligible automatically when available and advertising create/delete. Provider-specific cloud behavior still needs testing. |

For Apple and CalDAV connection instructions, see the
[Home Assistant CalDAV guide](https://www.home-assistant.io/integrations/caldav/).
Apple Calendar and Outlook can also display a Google calendar: when choosing an export
destination, select the entity belonging to the underlying calendar service.

Verify a selected calendar in Developer Tools → Actions with `calendar.create_event`
(or `google.create_event` for Google), using a disposable event, then confirm it in the
provider's own app. Remove that test event afterwards. If the provider rejects a write,
repair its authentication/permissions first. Repeated creation attempts can make duplicates.
Google's cache normally refreshes every 15 minutes; this is not a guaranteed maximum during
an outage. A successful write and visibility in HA are separate checks.

Do not revoke a working Google grant as a routine setup step. If reauthentication is
required, use HA's reauthentication prompt first. Recreating an integration is a last resort:
take a backup and record entity IDs, then check automation and Somtoday destinations afterwards.
OAuth scopes shown in Google account settings alone do not establish the cause of a 403.

## Reauthentication, repairs and diagnostics

### How long does a session last?

Home Assistant renews the access token automatically when needed, using the
refresh token issued by Somtoday. The integration has no three-week timer.
Somtoday can expire or revoke the authorization and the integration cannot
extend it beyond the period Somtoday permits. There is no confirmed fixed
lifetime for all schools. If Somtoday rejects the refresh token, sign in
again with the same account. Do not remove the integration.

Expired Somtoday authorization raises HA's native reauthentication flow. Open the prompt
in Settings → Repairs, sign in again with the same account, and the
existing config entry is updated in place. Child identities must match; account changes are
rejected to avoid accidentally exporting another child's schedule. Existing entity IDs,
options and event markers are preserved. Temporary token-service/network outages retry
without requesting a fresh login.

Calendar export failures create a Repairs warning with a help link. Repair the destination
connection first. Only use **Retry calendar sync** after checking that an uncertain event
was not created remotely; a generic timeout/error does not prove rejection. Structured HTTP
rejections such as 403 can be retried automatically after permissions are repaired.

**Download diagnostics** contains only allowlisted counts, version and polling
settings. It excludes credentials, identifiers, names, event contents and raw exception text.

## Published holidays and school-free days

Each child has a **Published holiday** binary sensor (`mdi:beach`). It fetches Somtoday's
`/rest/v1/vakanties/leerling/[id]` every six hours and evaluates today's date on every roster
refresh. `on` means today falls inside a published holiday range (inclusive end date).
`off` means no returned range covers today, **not** proof that lessons are published.
`unavailable` means the optional endpoint was inaccessible or returned invalid data.
An empty timetable is never turned into a holiday. Study days are recognized only if the
school publishes them through this endpoint; no inferred weekends or national holidays.

To suppress a routine alarm on published holidays, require the sensor to be `off`; this
also prevents an alarm when holiday data is unavailable. Combine this with an actual
school-day event for alarms that require confirmed lessons. This release does not alter
your automations or remove lessons based on holiday information. Endpoint schema is tested
against the [documented sample](https://github.com/elisaado/somtoday-api-docs#vakanties-get-restv1vakantiesleerlingid);
live availability varies by school and parent/child account.

The same data can be exported through **Configure → Enable published holiday appointments**.
Choose a destination per child and optionally use `{student}` and `{holiday}` in the title.
Choose one of these layouts:

- **One event · Somtoday dates:** one continuous event from Somtoday's published first date
  through its published final date. This normally excludes the adjacent weekends. A continuous
  multi-week event necessarily still covers weekends inside that range.
- **One event · include surrounding weekends:** expands the published range to the Saturday
  before it and the Sunday after it.
- **One all-day event per Somtoday date:** creates a separate all-day event for every date in
  the published range.

Changing layout replaces managed events in the current synchronization window. It does not
touch ordinary calendar events.
Changing Somtoday options starts reconciliation immediately. During a full Home Assistant start,
Somtoday checks destination readiness every five seconds and starts as soon as all configured
calendars are available. Only an unavailable destination can consume the full two-minute safety
window before a repair is raised.
If the optional holiday endpoint becomes unavailable, existing exported holiday events are
preserved and no absence is inferred. The next valid Somtoday response resumes reconciliation.

## Absence overview (experimental)

Off by default. Switch on **Absence overview** for a child under **Configure**; nothing is
requested until you do. You then get two sensors for that child with the numbers the pupil
portal shows on its "Afwezigheid" page for the running school year:

| Entity (EN / NL) | State | Attributes, one per portal bucket |
| --- | --- | --- |
| `<child> · Absences` / `<child> · Absenties` | absence registrations this school year | `ongeoorloofd_afwezig`, `geoorloofd_afwezig`, `te_laat`, `verwijderd`, `afwezig_waarnemingen` |
| `<child> · Lesson registrations` / `<child> · Lesregistraties` | homework and materials registrations | `huiswerk_niet_gemaakt`, `materiaal_niet_in_orde` |

Every bucket is present as an attribute even when it is zero, so a template asking for lates
gets `0` rather than a missing attribute. Lesson registrations keep the subject, lesson hour
and room, because "Duits, Friday, third hour" is what the portal shows and what a parent
recognises. The lesson entity also exposes `outstanding_measures`, the count still to be made
good (`nagekomen: false`); it is `null`, not `0`, when that count cannot be read. Times are
given in Home Assistant's time zone.

**The school's wording is a second, narrower opt-in.** `omschrijving` can describe an incident
in plain words. Categories, dates and counts are always exposed; **Include the school's wording**
adds the reason text as a sensor attribute. Like every attribute, Home Assistant then stores it
in its history database, and with that in backups, not only on dashboards that show it.
Switching the option off stops new entries; what is already recorded stays until the recorder
purges it. To keep the entity out of the history altogether, exclude it from the
[recorder](https://www.home-assistant.io/integrations/recorder/).

**`geoorloofd` is bookkeeping, not a verdict.** The flag belongs to the configured reason, and
schools configure their own. On the verified school "Is er uit gestuurd" (sent out of the
lesson) is stored as authorised while "Terugkomklas" (detention) is not. It answers whether the
school books the absence as authorised and says nothing about fault, so category and flag are
exposed side by side and never combined. An automation treating `authorised: false` as trouble
would mislabel both of those.

**When the data cannot be read.** Both entities become unavailable rather than reporting zero
when the overview cannot be read or does not look like one: an error object, a bucket of the
wrong type, or a row without a usable date. A partial overview is never published, because a
lower count looks exactly like good news. An unreadable measure list only turns
`outstanding_measures` into `null`. Neither failure blocks the timetable, homework or calendar
export. **Download diagnostics** shows why: `absence_source_results` lists, per source
(`overview`, `measures`), the last attempt, `ok` or `failed`, and the failure class or HTTP
status. Response bodies and the school's wording are never logged or included.

### How the overview is read

The sensors use the one request the portal's own "Afwezigheid" page makes:

```
GET /rest/v1/leerlingen/{id}/registratieOverzicht?periode=SCHOOLJAAR
```

It answers with one object already grouped into the portal's buckets and already limited to the
running school year, so no client-side date arithmetic is involved. `periode=SCHOOLJAAR` is
required: every other value, and omitting it, answered HTTP 500 on the verified account. The
outstanding count comes from `/rest/v1/maatregeltoekenningen/actief/{id}`.

**Why not the list endpoints.** `/rest/v1/absentiemeldingen` carries only the absence side.
`/rest/v1/waarnemingen` looks like the obvious source for per-lesson registrations but held
nothing except `Aanwezig` (1014) and `Afwezig` (31) across all 1045 rows on the verified
account, so "Materiaal niet in orde" is not reachable there at all. An implementation built on
those two endpoints is missing exactly the rows a parent checks most often. That list also
returns oldest first and reported a `Content-Range` total of 200 for 1045 rows, so a paginated
read of it cannot be proven complete either.

## Appointment categories and separate exports

The native timetable calendar and regular lesson export include only appointments
whose Somtoday category is **Rooster**. Per child, two additional exports are
available and disabled by default:

- **Timetable tests** exports category **Toets**. Some schools use this instead of
  the study guide; others schedule recurring test periods that may actually be
  reading periods. Enabling this exports the source category without interpreting
  the title or colour.
- **Non-regular lessons and appointments** exports all other categories, such as
  individual appointments, activities or meetings. Schools may use or repurpose
  these for different events, including exams.

Each export has its own destination and optional title prefix. They may share a
calendar. Original times, descriptions and locations are preserved for the two
additional exports. Study-guide tests remain an independent export.

After updating, existing timetable exports are restricted to **Rooster**.
Enable the additional exports if you want the other categories included again.
School-day bounds continue to use all active non-break appointments, including
exam periods and other school activities.

## Tests and reminders

Each child receives three assessment-focused entities in addition to the timetable and
school-day calendars:

- **Tests** calendar (`mdi:clipboard-text-clock-outline`) with Somtoday items explicitly typed
  `TOETS` or `GROTE_TOETS`;
- **Next test** timestamp sensor with subject, type, topic, days remaining, all-day state,
  completed state and the number of test assignments for which Somtoday has not published an
  exact date;
- **Test change** event entity (`added`, `changed`, `removed`) for automations that should react
  when the school changes an assignment.

The integration never classifies an item by searching its title for words such as “test”.
Homework is excluded. An appointment assignment is timed only when its date/time and subject
match an actual timetable lesson exactly. Other dated assignments become all-day events. A
week assignment without an exact date is counted and can trigger a change event, but is not put
on a guessed calendar date.

The Somtoday tests calendar is read-only and updates its active HA calendar subscribers after
every successful Somtoday refresh. It is available when the study-guide endpoints are
available. To copy tests to Google Calendar, Outlook or another writable provider, enable
**Export tests to another calendar** per child. The export title supports `{student}`,
`{subject}`, `{type}` and `{topic}`.

Use the HA tests calendar for reminders. For example, this triggers two days before each dated
test; select your own notification action in the UI:

```yaml
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.seth_toetsen
    offset: "-2 00:00:00"
mode: queued
```

For an all-day test this fires at midnight two days earlier. Use `-1 06:00:00` to fire at
18:00 on the preceding day. Calendar triggers are preferable to watching the calendar's `on`
state because attributes represent only the next event. Home Assistant normally reads calendar
triggers every 15 minutes, so do not create a test event less than 15 minutes before it starts
when validating a reminder.

- Multiple children require the API to identify which child each appointment belongs to.
  If this metadata is missing, the integration pauses rather than mixing school days.
  Newly added children require an integration reload to create their entities.
- Existing first-child entity IDs are retained where possible. Additional entities use stable
  child IDs internally; first-name changes do not change event ownership.

### Account and child devices

Somtoday entities are grouped under one logical device per child. Each child's
calendars, assessment/registration/holiday sensors, assessment change event and
Live Activity switch belong to that child's device. Calendar sync, Homework sync
and the retry button belong to a separate Somtoday account device.

Existing entity IDs and unique IDs (including legacy first-child calendars) are
retained when updating. Dashboard references, automations, per-child export options,
and user-assigned entity names remain in place. Default friendly names use the child
device name as their prefix. Devices are identified by the account entry and fixed
student ID, so identical names, renaming or a different student order do not merge
siblings. This grouping does not require signing in again or adding each child
separately. Do not remove and re-add the integration to enable it.

Token renewal also retains the current refresh token and school API URL if Somtoday
omits replacements. Read requests receiving HTTP 401 attempt one coordinated token
renewal and one retry before asking for reauthentication. Rotated tokens are recorded
in the config entry immediately; malformed successful token responses are treated as
temporary service failures. A rejected refresh credential still requires signing in.

## Privacy and support

Tokens are stored in the HA configuration, never in this repository. Treat backups as private.
Export sends titles, lesson times, child names and locations to your chosen calendar provider.
Grades and messages are not fetched by this version. Ordinary homework may be present in the
study-guide response used to find tests. It is exposed in lesson descriptions or
sent to your selected to-do provider only when you enable those homework options.

For an issue include integration/HA version, browser, school organization, selected output
mode, sanitized error and whether source times match. Redact names, locations and all auth data.
Do not include raw API responses or HAR files. Only share the integration's redacted
diagnostics. Compatibility still depends on school/account and calendar-provider capabilities.

See [community roadmap](docs/ROADMAP.md) for researched follow-up features and limitations.

### Calendar settings layout

Select a child under **Configure**, then use the two sections:

- **Calendar export**: Export school days, lessons, holidays or tests. Choose the destination calendars on the next page; write permissions are required.
- **Synchronization · all children**: Days ahead and update interval apply to the whole account. Start with **1 day** to verify the result.

On the next page, **Calendar destinations and titles**, automatic school-day naming sits alongside the event titles. Automatic naming applies to the selected child’s HA school-day calendar and exported school-day events. It is independent of enabling exports.

The destination page groups school days, lessons, holidays and tests separately. Holiday layout has its own block with the explanation above the selector. Supported placeholders appear beneath each title field. School-day titles apply to both the HA calendar and exported events; automatic naming takes precedence when a shared title is available.

Calendar selection checks advertised event-creation/deletion capabilities, not actual provider access rights. Access is confirmed when synchronization succeeds. Start with one day and check the sync diagnostic sensor and destination calendar.

After updating through HACS, **restart Home Assistant** to load the new Python code and translations. Close any existing configuration dialog and refresh/reopen the frontend (including the mobile app). Reloading only the integration is not a substitute for a restart after a code update. The interface follows your HA profile language, English or Dutch. If labels still show internal keys, report the installed integration version, HA version and profile language; do not remove your account or calendar entities.

Existing per-child destinations and settings are retained when upgrading. Automated tests cover serialized form defaults, translation paths, holiday choices, saving and reopening settings, and preserving other children’s options. They do not replace a visual check on your actual HA frontend.


## Homework tasks

Version 0.9.0 supports per-child export to an existing Home Assistant to-do list.
Start with a separate **Local to-do** list and a 1-day export window. Configure Somtoday,
select a child, enable **Export homework**, then choose the list and title.
Supported placeholders: `{student}`, `{subject}`, `{topic}`.

- Lists must support creating/updating tasks and descriptions. Capability detection is
  not a permission test: provider write access is checked by the actual sync operation.
- Only HUISWERK assignments are included. Tests remain in the assessment calendar.
- Explicit lesson deadlines keep their time where the list supports it. Day assignments
  get a date. Weekly homework uses Friday of the last assigned week by default.
  If a list cannot display a due date, the date appears in the description.
- Progress is read only from a completion flag identifying the selected child. An unknown
  flag is not assumed to mean incomplete; no sibling's progress is copied.
- Optional **Write completion back to Somtoday** remains experimental and off by default. It sends only completion
  or reopening, never submissions/files. School/parent permissions may reject it.
  On first import or concurrent changes Somtoday wins. Newly created completed tasks may
  need another refresh to discover the destination UID before their status can be set.
- Sync runs at the configured update interval after startup. The previous 30 days are
  also fetched for overdue tasks. Older tasks are retained but not actively synchronized.
- Existing tasks are never bulk-deleted. Disabling export, switching lists or assignments
  disappearing from the source leaves the old tasks intact.
- Do not remove the ownership marker in task descriptions. A missing previously-created
  task or uncertain write pauses that task instead of blindly creating a duplicate.
  **Homework sync** exposes error/waiting counts without private task contents.
- A write-back awaiting confirmation is not repeatedly sent. If permissions are denied,
  turn off write-back to resume source-to-list synchronization; verify permissions before
  enabling it again.

Compatibility depends on school/account permissions and task-provider capabilities;
completion write-back remains experimental.

References: [HA to-do actions](https://www.home-assistant.io/integrations/todo/) and
[community Somtoday API documentation](https://github.com/elisaado/somtoday-api-docs/blob/master/Homework.md).

Unconfirmed task writes become an error after three checks; they are not blindly retried.

### Troubleshooting homework export

First identify the exact entity: **Homework sync** is a Somtoday diagnostic sensor;
the selected `todo.…` entity is provided by the task-list integration. They are different.
If Somtoday's source refresh fails after setup, Homework sync now stays readable with
`error` and `source_update_failed`, instead of losing the explanation to `unavailable`.
If setup itself never completed, check the integration's setup error and HA logs.

Open **Homework sync → Attributes** to see `homework_found`, operation counts and
`reasons`. These are counts for the latest run, not the total tasks in your list.

| Reason | What to check |
| --- | --- |
| `source_update_failed` | Somtoday source refresh failed. Check setup/reauth notifications and the HA log. |
| `homework_source_unavailable` | The optional homework source could not be read. An empty roster does not prove there is no homework. |
| `task_list_missing` | The configured `todo.…` entity no longer exists. Select the correct list in Configure. |
| `task_list_unavailable` | The task-list integration is not ready or is unavailable. Check that integration. |
| `task_list_unsupported` | Creating, updating and descriptions are required. Try a separate Local to-do list. |
| `task_list_read_failed` / `invalid_task_snapshot` | HA could not return a usable task list. Check `todo.get_items` for that entity. |
| `task_list_write_failed` | A task-list write failed; check the destination's permissions and availability. |
| `somtoday_write_failed` | Completion write-back failed. Turn write-back off while investigating; parent-account permissions are only one possible cause. |
| `task_creation_unconfirmed` / `task_update_unconfirmed` / `somtoday_write_unconfirmed` | A previous write has not been confirmed. Inspect the destination before retrying or removing anything. |
| `duplicate_task_marker` / `invalid_task_identity` | Task identity is ambiguous; no task is selected by guessing. |
| `task_sync_failed` / `homework_sync_failed` | An unexpected error occurred. Report the diagnostic result and the relevant HA log entry. |

If reporting a problem, include your HA and Somtoday versions, the affected entity,
task-list provider, parent/student account type and the diagnostic reason. Download
Somtoday diagnostics through the integration menu. Do not share callback URLs, tokens
or private homework descriptions. Logs from this homework exporter contain fixed failure
codes rather than provider exception text. Leave existing tasks and the account in place
while investigating; removing/recreating them can obscure the cause.

### School-day filters and homework types (beta.7)

In each child's **School days** block, enter **Excluded names**, one per line
(for example `Flexlessen`). Matching ignores case and compares both the subject
name and appointment title. **Exact name** is the default; **Contains text** is
optional. Leave the field empty to disable the filter. Only school-day bounds,
automatic school-day titles and school-day exports are affected; individual
lessons remain visible and exported. If every appointment is excluded, there is
no school-day event. Existing managed school-day exports are reconciled on sync.

In **Homework**, independently select lesson-linked, daily and weekly homework
for the to-do list. All three default to enabled, preserving existing behavior.
You can send only daily/weekly tasks to the list and keep lesson homework in
calendar descriptions. Disabling a type stops its synchronization (including
completion write-back); existing tasks are retained, not deleted. Re-enabling
resumes synchronization. These selections do not affect homework in lesson descriptions.

**Use Friday as the due date for weekly homework** is on by default for each student.
Friday is a planning date in Home Assistant. It is calculated from the final week
Somtoday supplies, falling back to the starting week when no end week is available.
Switch it off to show the week number in the description without setting a due date.
In both modes, the Friday determines whether a weekly task falls within the sync window.
Tasks without a usable week number remain undated. The integration leaves old tasks
outside the window untouched.

### Homework in lesson descriptions (beta.5)

Under the child's **Calendars and event titles → Lessons** block, enable
**Include homework in lesson descriptions**. This enriches the HA timetable and
exported individual lessons; a to-do list is not required. Existing descriptions
are retained, followed by homework topics, contents and known completion status.
The option is off by default and configured separately for each child.

Since beta.6, HTML homework is converted to readable plain text, preserving line
breaks and decoding entities (also in synchronized to-do tasks). School-day bounds
exclude breaks identified by appointment type, title or subject name. A trailing
break no longer extends the school day; breaks remain visible in the HA timetable.

Only appointment-scoped homework with exactly one matching lesson start time and
subject is included. This is a conservative match, not a confirmed appointment-ID
relationship. Ambiguous matches, day/week homework and unknown dates are omitted.
The source's per-child completion flag is used; unknown progress is not labelled
incomplete. Calendar text is read-only: editing it does not complete homework.

Description changes are synchronized like other event changes. If the homework
source fails, lesson export is paused for that child so existing exported homework
is not erased. The HA timetable still shows the available roster without homework
until the source recovers. A successful empty response removes old homework text.

### Diagnosing unavailable homework or tests

Since `0.9.0-beta.3`, the **Homework sync** attributes include `source_errors`.
These identify the failing assignment source (`appointment`, `day`, or `week`),
a safe error category, and the HTTP status when available. `authentication`
identifies a failure before the assignment requests. These details are also in
integration diagnostics. A warning is logged when the source failure changes;
request URLs, credentials, pupil names and assignment contents are not included.

`http_error` with 401/403 indicates an authorization response; it does not prove
that all parent accounts lack access. Other categories include `timeout`,
`connection_error`, `authentication_error`, and `invalid_response` (including
invalid pagination). An empty `source_errors` list means no assignment request
failure was recorded in that update, not necessarily that task export succeeded.

If reporting `homework_source_unavailable`, include your integration and HA
versions, whether you use a parent or student account, whether homework and tests
are visible in the Somtoday app/website **with that same account**, and the
**Homework sync** attributes. `homework_found: 0` during a source failure does not
mean there is no homework. Incomplete source snapshots are not synchronized.

For a complete support report, open **Settings → Devices & services → Somtoday**,
use the integration entry's three-dot menu and choose **Download diagnostics**.
The report includes the HA/integration versions, last assignment request time,
per-source success/failure and raw assignment counts, task-list availability and
supported features, write-back setting, and synchronization counts/reasons.
Counts are assignment counts before filtering for homework or tests. A successful
source may return zero items. Share this file along with your account type and
whether assignments are visible in Somtoday using that account. No task titles,
student names, destination IDs, passwords, tokens or response bodies are included.

### Readable calendar notes and timetable appearance

Somtoday HTML descriptions are converted to readable plain text in native calendar
entries, exported appointment notes and homework. Ordered lists retain numbering.
Existing managed exports are reconciled with the new descriptions.

Timetable Live Activities use a changing subject icon on the left, a coffee icon during
breaks, a backpack before school and a check mark after the final lesson. Individual
appointments are not classroom destinations: only Rooster and Toets categories are
used. iOS requests a transparent background and adaptive text colour. Android
retains its system notification background. Taps target the Somtoday app via
`somtoday://` on iOS and the installed Somtoday package on Android.

The app links and lock-screen appearance still require verification on a phone.

The Live Activity title is **Name · Next room** (or **Naam · Volgend lokaal**).
The top-right room always belongs to the next lesson. Body text contains no emoji:
**Now:** names the current subject, its room and end time; **Next:** names the next
subject and start time. The line order remains consistent in the final five minutes.
During breaks, the first line says when the break ends and the second names the next
subject. Older activity titles are migrated by ending and restarting the card once.

Back-to-back lessons of the same subject and appointment category in the same
known classroom appear as one continuous block. The next classroom then points
to the lesson after that block. A break is never merged into a lesson: repeated
subjects say `Hierna: muziek verder · 13:20` (English: `Next: music continues · 13:20`),
including during the break. A classroom change keeps the lessons separate.

Live Activity body text uses compact room/time fields, for example
`Nu: Latijn · 224 tot 10:35` and `Hierna: Gym · 10:40`. Known full subject names
are shortened on the current-lesson line; the upcoming line uses the full name
within its character limit; source calendars and exports keep the
original subject names. A configurable first-line limit shortens the subject with an ellipsis while
retaining the current room and end time. At very small limits, time labels and
exceptionally long room labels may also be shortened. A separate second-line limit
shortens the upcoming subject by character count, including spaces, with an ellipsis.
Any start time and classroom remain visible where space permits; multiword names
are allowed within the limit.
Character count cannot guarantee a single visual line with every font size; lower
the limit if needed. Calendar exports retain the full original text.

Timetable activity payloads explicitly request silent updates. iOS uses the Live
Activity silent flag, no notification sound and passive interruption level. Android
uses the same activity tag, alert-once, low channel importance and a zero-duration
vibration pattern. Device channel settings can override Android defaults, and iOS
may batch silent pushes.

When lessons are consecutive, the upcoming line omits the repeated start time
(e.g. `Hierna: Nederlands`). If there is a gap, its start time remains visible.
