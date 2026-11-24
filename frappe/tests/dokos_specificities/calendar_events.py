# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Calendar and Events.

Covers the PlanningView drag-to-reschedule / reassign endpoint, the daily event reminder
digest, the Google Calendar deletion path, the desk calendar's fork-only status legend,
and the fork-only doctype asset scripts.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import inspect
import json
import re
from pathlib import Path

import frappe
import frappe.desk.form.meta
from frappe.tests.utils import FrappeTestCase


class TestDokosCalendarUpdateEvent(FrappeTestCase):
	"""update_event() must persist the dragged event and honour the dokos PlanningView
	`_assign`-as-resource block.

	Follow-up PR #40075 (commit ad8af38b03), meant only to move the ERPNext-only
	get_match_conditions_qb / get_filter_conditions_qb helpers out of frappe, over-deleted:
	it stripped the *entire* body of the whitelisted `frappe.desk.calendar.update_event`
	endpoint — the `end` handling, the dokos PlanningView `_assign` ToDo reassignment
	(origin bf774a1b8f) and the final `w.save()`. The JS calendar still POSTs to this
	endpoint on every drag/resize, so the function became a silent no-op: reschedules and
	resource reassignments looked successful but were never written.
	"""

	def _source(self):
		import inspect

		from frappe.desk import calendar

		return inspect.getsource(calendar.update_event)

	def test_update_event_persists_the_change(self):
		source = self._source()
		self.assertIn(
			"w.save()",
			source,
			"@dokos: update_event() must persist the dragged event via w.save(); the body was "
			"over-deleted by the #39974 follow-up, turning the endpoint into a silent no-op.",
		)
		self.assertIn(
			"for_update=True",
			source,
			"@dokos: update_event() must reload the event doc (frappe.get_doc(..., "
			"for_update=True)) before setting start/end.",
		)

	def test_update_event_keeps_assign_resource_block(self):
		source = self._source()
		self.assertIn(
			'resourceId == "_assign"',
			source,
			"@dokos: update_event() must keep the PlanningView `_assign`-as-resource branch "
			"(origin bf774a1b8f) that reassigns the underlying ToDo when an event is dragged "
			"onto a user's resource row.",
		)
		self.assertIn(
			"from frappe.desk.form.assign_to import add, remove",
			source,
			"@dokos: the `_assign` resource branch reassigns ToDos via assign_to.add/remove; "
			"dropping it breaks PlanningView drag-to-reassign.",
		)

	def test_update_event_normalizes_tz_aware_datetimes(self):
		source = self._source()
		self.assertIn(
			"get_datetime(args[field_map.start])",
			source,
			"@dokos: update_event() must normalize the posted start/end through get_datetime() "
			"+ .replace(tzinfo=None) so FullCalendar/PlanningView tz-aware ISO datetimes are "
			"stored naive; the JSON-body port #40237 collapsed this to raw string values, "
			"shifting reschedules by the client's UTC offset.",
		)
		self.assertIn(
			"tzinfo=None",
			source,
			"@dokos: update_event() must strip tzinfo from start/end before saving (Frappe "
			"stores Datetime fields naive).",
		)


class TestDokosGetEventsFieldMap(FrappeTestCase):
	"""get_events(... field_map=...) must inject the mapped columns into the SELECT.

	get_events (a `# @dokos` function) builds `additional_fields` from field_map and the SQL
	consumes it via the `{additional_fields}` placeholder + `.format(additional_fields=...)`.
	The JSON-request-body port #40237 dropped the `additional_fields` assignment while leaving
	both consumers in place, so *every* get_events() call raised
	`NameError: name 'additional_fields' is not defined`. Both the website events feed and the
	calendar/PlanningView pass field_map, so this broke the calendar feed entirely — not just
	the extra-columns feature.
	"""

	def test_get_events_with_field_map_selects_extra_columns(self):
		from frappe.desk.doctype.event.event import get_events
		from frappe.utils import add_days, today

		event = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "Dokos field_map guard",
				"starts_on": today() + " 09:00:00",
				"ends_on": today() + " 10:00:00",
				"event_type": "Public",
				"send_reminder": 1,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Event", event.name, force=True)

		# Without the fix this raises NameError before the query even runs.
		rows = get_events(
			add_days(today(), -1),
			add_days(today(), 1),
			field_map={"start": "starts_on", "end": "ends_on", "reminder": "send_reminder"},
		)

		row = next((r for r in rows if r.get("name") == event.name), None)
		self.assertIsNotNone(
			row,
			"@dokos: get_events() must return the event; it raised NameError when the #40237 "
			"port dropped the additional_fields assignment (the SQL still references it).",
		)
		self.assertIn(
			"send_reminder",
			row,
			"@dokos: field_map must inject the mapped Event columns (`tabEvent`.send_reminder) "
			"into the SELECT via additional_fields, so calendar/website callers get their "
			"extra fields back.",
		)


class TestDokosEventReminderGuards(FrappeTestCase):
	"""@dokos: the daily event digest must not report events that are over or cancelled.

	`get_events()` deliberately has no status filter of its own — the calendar view, the
	website event list and `get_prepared_events()` all have to keep showing cancelled
	events. The reminder guard therefore lives in `send_event_digest()`, and an upstream
	port of either function can silently drop it.
	"""

	def test_inactive_statuses_cover_every_terminal_state(self):
		from frappe.desk.doctype.event.event import INACTIVE_EVENT_STATUSES

		self.assertEqual(sorted(INACTIVE_EVENT_STATUSES), ["Cancelled", "Closed", "Completed"])

	def test_set_status_of_events_closes_series_on_repeat_till_not_ends_on(self):
		from frappe.desk.doctype.event.event import set_status_of_events

		source = inspect.getsource(set_status_of_events)
		self.assertIn(
			"repeat_this_event",
			source,
			"@dokos: set_status_of_events() must branch on whether the event repeats. A repeating "
			"event's ends_on is the end of its *first* occurrence, and Google-pulled recurring "
			"events have no repeat_till, so closing on ends_on would close every one of them and "
			"silence all recurring reminders.",
		)

	def test_scheduler_runs_both_daily_event_jobs(self):
		daily = frappe.get_hooks("scheduler_events")["daily"]
		self.assertIn(
			"frappe.desk.doctype.event.event.set_status_of_events",
			daily,
			"@dokos: set_status_of_events() was defined but hooked nowhere, so stale events were "
			"never closed.",
		)
		self.assertIn("frappe.desk.doctype.event.event.send_event_digest", daily)

	def test_reconciliation_job_is_scheduled(self):
		daily_long = frappe.get_hooks("scheduler_events")["daily_long"]
		self.assertIn(
			"frappe.integrations.doctype.google_calendar.google_calendar.reconcile_deleted_events",
			daily_long,
			"@dokos: without the reconciliation job, an Event whose Google tombstone was lost "
			"stays alive and keeps reminding for ever — nothing else ever re-checks.",
		)


class TestDokosGoogleCalendarSyncGuards(FrappeTestCase):
	"""@dokos: a lost Google Calendar deletion is unrecoverable, so both holes must stay shut."""

	def test_sync_token_is_advanced_only_after_the_batch_is_applied(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			sync_events_from_google_calendar,
		)

		source = inspect.getsource(sync_events_from_google_calendar)
		self.assertIn(
			"if pending_sync_token and not failed:",
			source,
			"@dokos: next_sync_token must be persisted only once every event was applied. "
			"Writing it as soon as the last page is fetched (upstream's shape) means a single "
			"swallowed failure loses the delta for good: Google never resends a tombstone, so "
			"the local document stays alive and keeps reminding.",
		)
		self.assertIn(
			"frappe.db.savepoint(savepoint)",
			source,
			"@dokos: each event needs its own savepoint; on Postgres a failed statement poisons "
			"the whole transaction, so every later event in the batch would fail too.",
		)

	def test_exclusions_are_not_stored_as_exdate_in_rrule(self):
		"""The desk recurrence editor cannot round-trip EXDATE inside Event.rrule."""
		self.assertTrue(
			frappe.get_meta("Event").has_field("excluded_occurrences"),
			"@dokos: cancelled occurrences must live in their own field. Putting EXDATE into "
			"Event.rrule breaks calendar_recurrence.js, which parses it with RRule.fromString() "
			"(throws on EXDATE) and reassigns rrule = rule.toString() on save (wipes it).",
		)


class TestDokosGoogleCalendarScaleGuards(FrappeTestCase):
	"""@dokos: the scheduled sync must fan out, not serialize, once hundreds of calendars
	are enabled - and must degrade gracefully under Google API rate limits instead of
	throwing away every other calendar queued behind the one that hit them.
	"""

	def test_scheduler_dispatches_through_the_enqueueing_entry_point(self):
		all_bucket = frappe.get_hooks("scheduler_events")["all"]
		self.assertIn(
			"frappe.integrations.doctype.google_calendar.google_calendar.enqueue_calendar_sync",
			all_bucket,
			"@dokos: the 'all' bucket must call enqueue_calendar_sync(), not sync() directly - "
			"sync() loops every enabled calendar serially in the scheduler's own job, so one "
			"slow or failing calendar blocks (or aborts) every calendar queued behind it.",
		)
		self.assertNotIn(
			"frappe.integrations.doctype.google_calendar.google_calendar.sync",
			all_bucket,
			"@dokos: sync() must not be scheduled directly - it stays synchronous for the "
			"'Sync Calendar' button, which needs a message back for one specific calendar.",
		)

	def test_enqueue_calendar_sync_dispatches_one_job_per_calendar(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			enqueue_calendar_sync,
		)

		source = inspect.getsource(enqueue_calendar_sync)
		self.assertIn(
			"frappe.enqueue(",
			source,
			"@dokos: enqueue_calendar_sync() must enqueue one background job per calendar "
			"instead of calling sync_events_from_google_calendar() inline in a loop - that's "
			"the only way hundreds of calendars sync in parallel across the worker pool "
			"instead of one job serializing all of them.",
		)

	def test_access_token_is_cached_between_syncs(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import GoogleCalendar

		source = inspect.getsource(GoogleCalendar.get_access_token)
		self.assertIn(
			"frappe.cache.get_value(cache_key)",
			source,
			"@dokos: get_access_token() must check a cache before refreshing - a Google access "
			"token lives roughly an hour, sync runs every ~4 minutes, so refreshing on every "
			"single call is a wasted network round trip well over 90% of the time at scale.",
		)

	def test_calendar_existence_check_is_skipped_once_the_id_is_known(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			get_google_calendar_object,
		)

		source = inspect.getsource(get_google_calendar_object)
		self.assertIn(
			"if not account.google_calendar_id:",
			source,
			"@dokos: check_google_calendar() must only be called when google_calendar_id is "
			"unset. Calling it unconditionally means every sync run, for every calendar, does "
			"a live GET that almost always just confirms what was already known - it doesn't "
			"scale to hundreds of calendars, and a genuinely deleted calendar still surfaces "
			"via events().list() below regardless.",
		)

	def test_rate_limited_polling_backs_off_instead_of_throwing(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			sync_events_from_google_calendar,
		)

		source = inspect.getsource(sync_events_from_google_calendar)
		self.assertIn(
			'classify_gcal_error(err) == "backoff"',
			source,
			"@dokos: the events().list() error handler must treat a rate-limited/backoff-"
			"classified error differently from a fatal one. classify_gcal_error() already "
			"exists and is used by reconcile_deleted_events(), but the far more frequent "
			"polling loop (every ~4 minutes, one call per calendar) is exactly where rate "
			"limiting first shows up once many calendars sync concurrently - throwing here "
			"also aborts every other calendar queued behind this one in the same sync() call.",
		)


class TestDokosGoogleCalendarPullOwnerGuard(FrappeTestCase):
	"""@dokos: a document pulled from someone's calendar must be attributed to them.

	GoogleCalendarSyncController.pull_insert() runs inside a background job, where
	frappe.session.user is "Administrator" - without an explicit owner assignment, every
	document pulled from every enabled calendar silently ends up owned by Administrator
	instead of the calendar's actual linked user. Upstream fixed the same class of bug in
	frappe/frappe@addf682a ("Sync events based on calendar user not who created it"); the
	fork's generalised controller/doctype split (Event's logic lives in EventGCalSync, not
	in this file) never carried an equivalent fix forward.
	"""

	def test_pull_insert_attributes_the_document_to_the_calendar_user(self):
		from frappe.integrations.doctype.google_calendar.google_calendar_sync import (
			GoogleCalendarSyncController,
		)

		source = inspect.getsource(GoogleCalendarSyncController.pull_insert)
		self.assertIn(
			"doc.owner = account.user",
			source,
			"@dokos: pull_insert() must set doc.owner from account.user (an explicit 'owner' "
			"returned by build_frappe_doc_fields() should still win) - otherwise every pulled "
			"document is silently owned by whichever user the background job runs as, not by "
			"the calendar's actual user.",
		)


class TestDokosCalendarViewHeaderLegend(FrappeTestCase):
	"""@dokos: frappe.views.Calendar renders a secondary-status legend above the grid.

	``add_header()`` (called from the constructor) inserts a ``.calendar-view-header``
	with a ``.pm-legend-container``, and ``show_secondary_status_legend()`` (called from
	``make()`` when the Calendar View defines ``secondary_status_field``) fills it with
	``indicator-pill`` swatches. Neither method exists upstream.

	ft-pr-41278 (#41278, "clean up tab buttons and calendar UI") rewrote calendar.js
	against upstream's file and deleted **both** methods while leaving the constructor's
	``this.add_header()`` call in place — Mode A: every calendar view died on
	``TypeError: this.add_header is not a function`` before FullCalendar was ever built.

	The guard asserts the definitions *and* their call sites, because either half alone
	is the bug: an orphaned call crashes, an orphaned definition silently drops the legend.
	"""

	def _calendar_js(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/calendar/calendar.js"
		return path.read_text(encoding="utf-8")

	def test_legend_methods_are_defined_and_called(self):
		source = self._calendar_js()
		for definition, call in (
			("add_header() {", "this.add_header();"),
			("show_secondary_status_legend() {", "this.show_secondary_status_legend();"),
		):
			self.assertIn(
				definition,
				source,
				f"@dokos: calendar.js must define {definition!r} — it is a fork-only method with "
				"no upstream equivalent, and its call site would dangle without it.",
			)
			self.assertIn(
				call,
				source,
				f"@dokos: calendar.js must still call {call!r}; dropping the call silently "
				"removes the secondary-status legend from every Calendar View.",
			)

	def test_legend_container_is_wired(self):
		source = self._calendar_js()
		self.assertIn(
			"pm-legend-container",
			source,
			"@dokos: add_header() must create the .pm-legend-container that "
			"show_secondary_status_legend() writes into.",
		)

	def test_fullcalendar_instance_is_built_and_named_consistently(self):
		"""make() must instantiate FullCalendar, and every reference must use that name.

		#41278 renamed the property ``fullcalendar`` -> ``fullCalendar`` upstream. The port
		dropped the ``new frappe.FullCalendar(...)`` construction entirely *and* only
		half-applied the rename, leaving the fork-only methods (``refresh()``,
		``set_min_max_times()``, the weekend toggle in ``bind()``) reaching for a property
		nobody assigns — an undefined-property TypeError on the fork's own code paths.
		"""
		source = self._calendar_js()
		self.assertIn(
			"this.fullCalendar = new frappe.FullCalendar(",
			source,
			"calendar.js make() must construct the FullCalendar instance; without it the "
			"calendar never renders and set_calendar_height() throws immediately.",
		)
		self.assertNotIn(
			"fullcalendar",
			source,
			"@dokos: calendar.js must use `fullCalendar` everywhere. A half-applied rename "
			"leaves the fork-only methods (refresh, set_min_max_times, bind's weekend "
			"toggle) pointing at an unassigned property.",
		)

	def test_exclusive_end_date_rule_still_runs(self):
		"""prepare_events() must convert the fork's inclusive end date to fc's exclusive one.

		Upstream does it inline (``if (d.allDay) d.end = add_days(d.end, 1)``); the fork
		routes it through ``fix_end_date_for_event_render()`` so the shifted value goes
		back through ``get_system_datetime()``. #41278 rewrote ``prepare_events()`` around
		upstream's copy and kept **neither**: it dropped the fork's call and never picked
		up upstream's inline rule, while still porting the all-day inference whose comment
		promises "the exclusive-end rule below". Mode A, silent — the method stayed defined
		so nothing threw; every all-day and multi-day event simply drew one day short.
		"""
		source = self._calendar_js()
		self.assertIn(
			"fix_end_date_for_event_render(event) {",
			source,
			"@dokos: calendar.js must keep fix_end_date_for_event_render() — it is the "
			"fork's replacement for upstream's inline exclusive-end conversion.",
		)
		self.assertIn(
			"me.fix_end_date_for_event_render(d);",
			source,
			"@dokos: prepare_events() must call fix_end_date_for_event_render(); without it "
			"nothing converts the fork's inclusive end date and every all-day/multi-day "
			"event renders one day short.",
		)

	def test_all_day_fallback_honours_no_all_day_opt_out(self):
		"""prepare_events()'s all-day fallback must still respect `no_all_day`.

		Upstream PR #41439 fixed a real bug (its own fallback assigned a `field_map.allDay`
		*fieldname string* straight to `d.allDay`, so any doctype mapping allDay to a column
		the default get_events doesn't fetch drew every event as all-day). Porting that fix
		by rewriting the fork's differently-shaped condition
		(``!me.field_map.allDay && !me.no_all_day``) into upstream's
		(``typeof d.allDay === "undefined" && typeof me.field_map.allDay !== "string"``)
		drops the `!me.no_all_day` clause entirely — bookings' Event Slot / Event Slot
		Booking calendars (`no_all_day: true`, no `allDay` in field_map at all) rely on it
		to keep their Datetime-backed events from defaulting to all-day.
		"""
		source = self._calendar_js()
		self.assertIn(
			"!me.no_all_day",
			source,
			"@dokos: prepare_events()'s all-day fallback must keep checking `me.no_all_day`; "
			"without it a calendar config's `no_all_day: true` opt-out (used by bookings' "
			"Event Slot / Event Slot Booking) has no effect.",
		)

	def test_desk_calendar_scss_keeps_fork_only_imports(self):
		"""desk/calendar.scss is the only importer of calendar-base and event_popup.

		#41278 rewrote the stylesheet from upstream's copy and dropped both ``@import``s,
		orphaning ``desk/event_popup.scss`` entirely (nothing else imports it), so the
		dokos event popup used by calendar.js and planning_view.js lost all its styling.
		"""
		path = Path(frappe.get_app_path("frappe")) / "public/scss/desk/calendar.scss"
		source = path.read_text(encoding="utf-8")
		for imported in ("../calendar-base", "./event_popup"):
			self.assertRegex(
				source,
				r'@import\s+"' + re.escape(imported) + r'(?:\.scss)?"\s*;',
				f'@dokos: desk/calendar.scss must @import "{imported}" — the desk bundle is '
				"its only importer, so dropping the line silently unstyles the fork's calendar.",
			)


class TestDokosDoctypeAssetScripts(FrappeTestCase):
	"""@dokos: init_doctype() must execute the fork-only ``__tour_js`` / ``__timeline_js`` assets.

	``frappe/desk/form/meta.py`` builds both keys (``_add_code`` for ``<doctype>_tour.js`` and
	``<doctype>_timeline.js``, plus the ``doctype_timeline_js`` hook) — they have no upstream
	equivalent. #41278 reordered the asset loop in model.js so custom scripts run last and
	took upstream's list verbatim, dropping both keys: every Tour and Timeline client script
	stopped running, while the server kept shipping them in the meta payload (Mode A).
	The kanban v2 port #41412 did it again when adding ``__kanban_js`` to the same list.
	"""

	ASSET_KEYS = ("__tour_js", "__timeline_js")

	def test_meta_still_ships_the_fork_only_assets(self):
		source = inspect.getsource(frappe.desk.form.meta)
		for key in self.ASSET_KEYS:
			self.assertIn(
				key,
				source,
				f"@dokos: desk/form/meta.py must keep building {key}; it is the producer half "
				"of the contract model.js consumes.",
			)

	def test_model_js_executes_the_fork_only_assets(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/model/model.js"
		source = path.read_text(encoding="utf-8")
		loop = re.search(r"for \(const asset_key of \[(.*?)\]", source, re.S)
		self.assertIsNotNone(loop, "init_doctype()'s asset_key loop must stay recognisable.")
		for key in self.ASSET_KEYS:
			self.assertIn(
				key,
				loop.group(1),
				f"@dokos: model.js init_doctype() must run {key}. meta.py still ships it, so "
				"dropping it here silently disables every Tour/Timeline client script.",
			)


class TestDokosCalendarPyForkSurface(FrappeTestCase):
	"""frappe/desk/calendar.py carries a large fork-only tail with no upstream equivalent.

	Upstream's calendar.py is ~73 lines — ``update_event``, ``get_event_conditions`` and
	``get_events``. The fork adds ~270 more: the RRULE vocabulary, the recurring-event
	expansion inside ``get_events``, ``process_recurring_events``, the legacy ``get_rrule``
	helpers, and the two whitelisted PlanningView endpoints.

	ft-pr-41804 (#41804, "respect calendar sorting and missing times") rewrote the file from
	upstream's copy to land a three-line change and deleted the entire tail. Mode A, fatal:
	``frappe/desk/doctype/event/event.py`` imports ``process_recurring_events`` at module
	scope, so *every* Event import died with ImportError; ``google_calendar.py`` reaches for
	the RRULE tables; ``planning_view.js`` xcalls both endpoints by dotted path; and the
	surviving ``update_event`` lost the ``get_datetime`` import its @dokos tz-normalisation
	needs (F821).
	"""

	def _source(self) -> str:
		from frappe.desk import calendar

		return inspect.getsource(calendar)

	def test_planning_view_endpoints_are_defined_and_whitelisted(self):
		"""Both endpoints are reached from planning_view.js by dotted path only."""
		from frappe.desk import calendar

		planning_js = (
			Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/planning/planning_view.js"
		).read_text(encoding="utf-8")

		for name in ("get_resource_ids", "get_resources_for_doctype"):
			method = getattr(calendar, name, None)
			self.assertIsNotNone(
				method,
				f"@dokos: frappe.desk.calendar.{name}() is a fork-only PlanningView endpoint "
				"with no upstream equivalent; planning_view.js calls it by dotted path, so "
				"deleting it is a runtime 404 rather than an import error.",
			)
			self.assertIn(
				method,
				frappe.whitelisted,
				f"@dokos: frappe.desk.calendar.{name}() must stay @frappe.whitelist()'d — "
				"planning_view.js reaches it over HTTP.",
			)
			self.assertIn(
				f"frappe.desk.calendar.{name}",
				planning_js,
				f"@dokos: planning_view.js must keep calling frappe.desk.calendar.{name}; "
				"the definition and the call site are two halves of one contract.",
			)

	def test_get_resource_ids_accepts_native(self):
		"""planning_view.js posts filter_area.get() as a native list, never a JSON string."""
		from frappe.desk.calendar import get_resource_ids

		resources = get_resource_ids(
			doctype="ToDo", resource="status", filters=[["ToDo", "status", "=", "Open", False]]
		)

		self.assertIn(
			"Open",
			[resource["id"] for resource in resources],
			"@dokos: frappe opts into JSON request bodies, so get_resource_ids() must accept the "
			"filter list PlanningView posts; a str-only annotation makes every resource load raise "
			"FrappeTypeError.",
		)

	def test_recurring_expansion_is_importable_by_event_controller(self):
		"""event.py imports process_recurring_events at module scope."""
		from frappe.desk.calendar import process_recurring_events

		self.assertTrue(callable(process_recurring_events))

		event_py = (Path(frappe.get_app_path("frappe")) / "desk/doctype/event/event.py").read_text(
			encoding="utf-8"
		)
		self.assertIn(
			"from frappe.desk.calendar import process_recurring_events",
			event_py,
			"@dokos: event.py imports process_recurring_events at module scope — dropping the "
			"function makes every `frappe.get_doc('Event', ...)` fail with ImportError.",
		)

	def test_rrule_vocabulary_and_legacy_helpers_survive(self):
		from frappe.desk import calendar

		for table in ("RRULE_FREQUENCIES", "RRULE_DAYS", "FRAMEWORK_FREQUENCIES", "FRAMEWORK_DAYS"):
			self.assertTrue(
				getattr(calendar, table, None),
				f"@dokos: calendar.{table} is the fork's RRULE vocabulary; google_calendar.py "
				"and the recurrence helpers read it.",
			)
		for helper in ("get_rrule", "get_rrule_frequency", "get_week_number"):
			self.assertTrue(
				callable(getattr(calendar, helper, None)),
				f"@dokos: calendar.{helper}() is fork-only and kept for legacy callers.",
			)

	def test_update_event_keeps_its_datetime_import(self):
		"""The @dokos tz-normalisation in update_event needs get_datetime imported."""
		from frappe.desk import calendar

		self.assertTrue(
			callable(getattr(calendar, "get_datetime", None)),
			"@dokos: update_event() normalises the tz-aware ISO datetimes FullCalendar posts "
			"via get_datetime(); a port that trims the imports to upstream's set leaves the "
			"call undefined (F821) and every drag-to-reschedule raises NameError.",
		)

	def test_get_events_still_expands_recurring_events(self):
		source = self._source()
		self.assertIn(
			"excluded_occurrences",
			source,
			"@dokos: get_events() must keep the excluded_occurrences branch — occurrences "
			"cancelled upstream (e.g. deleted in Google Calendar) must not be rendered.",
		)
		self.assertIn(
			"process_recurring_events(",
			source,
			"@dokos: get_events() expands recurring events server-side; upstream returns the "
			"stored rows only.",
		)

	def test_get_events_applies_order_by_to_both_queries(self):
		"""#41804 added order_by; the fork has a second get_list the port must not skip."""
		source = self._source()
		get_list_calls = re.findall(r"frappe\.get_list\(\s*doctype,.*?\)", source, re.S)
		self.assertEqual(
			len(get_list_calls),
			2,
			"get_events() should run exactly two get_list queries (events + recurring events).",
		)
		for call in get_list_calls:
			self.assertIn(
				"order_by=order_by",
				call,
				"@dokos: both get_events() queries must honour the caller's order_by. The "
				"fork appends the expanded recurring occurrences to the main result, so "
				"ordering only the first query leaves half the calendar unsorted.",
			)


class TestDokosCalendarSortingPortGuards(FrappeTestCase):
	"""JS half of the #41804 port — the places it damaged calendar.js.

	The port rewrote hunks of calendar.js against upstream's copy. It deleted the
	``prepare_events(events) {`` signature and its ``const me = this;`` outright (a bare
	SyntaxError that failed the bundle), dropped ``get_args()``'s ``return``, reverted the
	fork's case-insensitive default-calendar match, and added a *second* ``eventDidMount``
	key to a cal_options literal that already declares one.
	"""

	def _calendar_js(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/calendar/calendar.js"
		return path.read_text(encoding="utf-8")

	def _method_body(self, source: str, signature: str, next_signature: str) -> str:
		start = source.index(signature)
		return source[start : source.index(next_signature, start)]

	def test_default_calendar_name_is_matched_case_insensitively(self):
		self.assertIn(
			'calendar_name.toLowerCase() === "default"',
			self._calendar_js(),
			"@dokos: the default-calendar route is matched case-insensitively (origin "
			"f6c5bf4eec, 'fix: Default calendar view'). Upstream compares the raw string, "
			"which sends /view/calendar/Default through the 'not a valid Calendar' redirect.",
		)

	def test_event_did_mount_is_declared_once_and_keeps_both_behaviours(self):
		"""A duplicate key in the same literal silently drops one of the two handlers."""
		source = self._calendar_js()
		self.assertEqual(
			source.count("eventDidMount:"),
			1,
			"@dokos: calendar.js must declare eventDidMount exactly once. The fork owns the "
			"key for the hover card + event popup; #41804 wants it for the missing-time label. "
			"Two keys in one object literal means the later one silently wins.",
		)
		handler = self._method_body(source, "eventDidMount:", "eventWillUnmount:")
		for behaviour, why in (
			("me.add_hover_card(info)", "the fork's event hover card"),
			("me.addEventPopup(info)", "the fork's event popup"),
			("_calendar_missing_time", "#41804's missing-boundary time label"),
		):
			self.assertIn(
				behaviour,
				handler,
				f"@dokos: the merged eventDidMount must keep {why}.",
			)

	def test_get_args_returns_its_arguments_with_ordering(self):
		source = self._calendar_js()
		body = self._method_body(source, "\tget_args(start, end) {", "\trefresh() {")
		self.assertIn(
			"return {",
			body,
			"get_args() must return the args object; #41804 rewrote it to `var args = {...}` "
			"and dropped the return, so every event fetch posted undefined.",
		)
		self.assertIn(
			"order_by: this.list_view.sort_selector?.get_sql_string()",
			body,
			"get_args() must forward the list view's sort order — that is the point of #41804.",
		)

	def test_prepare_events_keeps_its_signature_and_ordering_index(self):
		source = self._calendar_js()
		self.assertIn(
			"prepare_events(events) {\n\t\tconst me = this;",
			source,
			"prepare_events() must keep its signature and `const me = this;`. #41804 deleted "
			"both while keeping the body, which references `me` throughout — a SyntaxError "
			"that took the whole desk bundle down.",
		)
		body = self._method_body(source, "\tprepare_events(events) {", "\tprepare_colors(d) {")
		self.assertIn(
			"d._calendar_order = index",
			body,
			"prepare_events() must stamp the server's ordering onto each event; cal_options "
			"sorts on _calendar_order with eventOrderStrict.",
		)


class TestDokosCalendarEventColorStyle(FrappeTestCase):
	"""@dokos: the "show event colours as a border" option survives a test-file rewrite.

	Origin 26febab27a, ``feat(calendar): option to display event colors as a border``: the fork
	lets an instance render calendar events outlined instead of filled, system-wide
	(``System Settings.calendar_event_color_style``) with a per-view override
	(``Calendar View.event_color_style``, whose empty first option means "inherit").

	The whole feature was covered by ``desk/doctype/calendar_view/test_calendar_view.py`` — an
	upstream-owned path. The icon/documentation port (#43092, dokos/dodock!11110) replaced that
	file with upstream's empty boilerplate stub, deleting every assertion while leaving the
	feature itself in the DocType JSON. Nothing failed; the coverage simply vanished.

	So the guard lives here instead: this module is fork-owned, and a port that rewrites the
	upstream test file cannot take it down as collateral.
	"""

	def test_system_settings_event_color_style_defaults_to_background(self):
		field = frappe.get_meta("System Settings").get_field("calendar_event_color_style")
		self.assertIsNotNone(
			field,
			"@dokos: System Settings lost 'calendar_event_color_style' — the system-wide "
			"default for how calendar events are coloured.",
		)
		self.assertEqual(field.default, "Background")
		self.assertEqual(
			field.options.split("\n"),
			["Background", "Border"],
			"@dokos: the system-wide option must offer exactly Background and Border.",
		)

	def test_system_settings_event_color_style_is_exported_to_defaults(self):
		# The desk reads this off frappe.boot.sysdefaults, so it has to be a default, not
		# just a field on the Single.
		settings = frappe.get_single("System Settings")
		previous = settings.calendar_event_color_style or "Background"
		self.addCleanup(self._set_system_color_style, previous)

		self._set_system_color_style("Border")
		self.assertEqual(
			frappe.defaults.get_defaults().get("calendar_event_color_style"),
			"Border",
			"@dokos: calendar_event_color_style must reach frappe.boot.sysdefaults — that is "
			"how the desk calendar picks the colour style.",
		)

	def test_calendar_view_event_color_style_override(self):
		for value in ("", "Background", "Border"):
			with self.subTest(value=value or "<inherit>"):
				doc = frappe.get_doc(
					{
						"doctype": "Calendar View",
						"name": f"_Test Calendar Color Style {value or 'Default'}",
						"reference_doctype": "Event",
						"subject_field": "subject",
						"start_date_field": "starts_on",
						"end_date_field": "ends_on",
						"event_color_style": value,
					}
				).insert()
				self.addCleanup(frappe.delete_doc, "Calendar View", doc.name, force=True)
				self.assertEqual(doc.reload().event_color_style or "", value)

	def test_calendar_view_override_keeps_its_inherit_option(self):
		field = frappe.get_meta("Calendar View").get_field("event_color_style")
		self.assertIsNotNone(field, "@dokos: Calendar View lost its 'event_color_style' override.")
		self.assertEqual(
			field.options.split("\n"),
			["", "Background", "Border"],
			"@dokos: the per-view override must keep its empty first option — that empty "
			"value is what 'inherit the System Settings style' means.",
		)

	@staticmethod
	def _set_system_color_style(value):
		settings = frappe.get_single("System Settings")
		settings.calendar_event_color_style = value
		settings.flags.ignore_mandatory = True
		settings.save()


class TestDokosEventWebView(FrappeTestCase):
	"""@dokos: Event keeps its public website view.

	The fork's Event is a ``WebsiteGenerator`` (origin fb3c5b6e33, ``feat: Event registrations``):
	it ships ``desk/doctype/event/templates/``, a ``get_context``, a ``published`` flag and
	``has_website_permission``. Upstream's Event is a plain ``Document`` with no web view, so
	``has_web_view: 1`` is fork-only state in an upstream-owned DocType JSON — exactly the kind
	of key a wholesale rewrite reverts without leaving a marker. #43092 dropped it while adding
	an icon; the route silently stops being registered and templates/ becomes dead code.
	"""

	def test_event_json_keeps_has_web_view(self):
		fixture = json.loads(
			(Path(frappe.get_app_path("frappe")) / "desk/doctype/event/event.json").read_text(
				encoding="utf-8"
			)
		)
		self.assertTrue(
			fixture.get("has_web_view"),
			"@dokos: Event lost `has_web_view` — without it the public event route is never "
			"registered and desk/doctype/event/templates/ becomes dead code.",
		)
		self.assertEqual(
			fixture.get("is_published_field"),
			"published",
			"@dokos: Event.is_published_field must stay 'published' — has_website_permission "
			"and the public events feed both gate on it.",
		)

	def test_event_controller_is_a_website_generator(self):
		from frappe.desk.doctype.event.event import Event
		from frappe.website.website_generator import WebsiteGenerator

		self.assertTrue(
			issubclass(Event, WebsiteGenerator),
			"@dokos: Event must stay a WebsiteGenerator — a port that reverts it to "
			"Document deletes the public event pages.",
		)


class TestDokosEventSharedParticipantCommunication(FrappeTestCase):
	"""@dokos: an Event keeps one Communication shared by all its participants.

	Event Participants links a Contact through `contact`, and update_communication() adds
	and removes that Communication's timeline links as participants change. Upstream keeps
	one Communication per participant and deletes it when the participant goes
	(frappe#46534). Ported onto the fork, that deletion removes the shared entry from every
	remaining participant's timeline. The frappe#46534 port (!12912) also dropped
	after_insert(), which gives an event created on someone's Google Calendar to that user.
	"""

	def _contact(self, first_name):
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": first_name,
				"email_ids": [
					{"email_id": f"{first_name.lower().replace(' ', '.')}@example.com", "is_primary": 1}
				],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Contact", contact.name, force=True)
		return contact.name

	def test_removing_a_participant_keeps_the_shared_communication(self):
		first, second = self._contact("Alpha Guard"), self._contact("Beta Guard")
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user("test@example.com")
		event = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "Guard shared communication",
				"starts_on": frappe.utils.now_datetime(),
				"event_participants": [{"contact": first}, {"contact": second}],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Event", event.name, force=True)
		communications = frappe.get_all(
			"Communication",
			filters={"reference_doctype": "Event", "reference_name": event.name},
			pluck="name",
		)
		self.assertEqual(len(communications), 1)

		event.event_participants = [p for p in event.event_participants if p.contact == first]
		event.save(ignore_permissions=True)

		self.assertTrue(
			frappe.db.exists("Communication", communications[0]),
			"@dokos: removing one participant must not delete the Communication the other "
			"participants share.",
		)
		links = frappe.get_all(
			"Communication Link",
			filters={"parent": communications[0], "link_doctype": "Contact"},
			pluck="link_name",
		)
		self.assertEqual(links, [first])

	def test_after_insert_gives_the_event_to_the_calendar_user(self):
		from unittest.mock import MagicMock, patch

		from frappe.desk.doctype.event.event import Event

		doc = MagicMock(google_calendar="Guard Calendar", owner="Administrator")
		calendar = frappe._dict(reference_document="Event", user="calendar.user@example.com")
		with patch.object(frappe.db, "get_value", return_value=calendar):
			Event.after_insert(doc)

		doc.db_set.assert_called_once_with("owner", "calendar.user@example.com")


class TestDokosEventParticipantContactMatch(FrappeTestCase):
	"""Event participants match a user through their Contact, never through upstream's
	reference_doctype/reference_docname columns, which the dokos Event Participants lacks.

	The frappe#47563 port (!13281) brought upstream's `_is_participant` and
	`_participant_condition`, which read `ep.reference_doctype`: every Event list query
	failed with an unknown column. The -Xtheirs resolution also replaced the fork's
	query-builder `_get_events` with upstream's raw SQL. The frappe#48163 port (!13474)
	resolved `_is_participant` to upstream's side again and dropped the Contact match.
	"""

	def test_contact_user_and_email_match(self):
		from frappe.core.doctype.user.test_user import test_user
		from frappe.desk.doctype.event.event import (
			_is_participant,
			get_events,
			get_permission_query_conditions,
			has_permission,
		)

		with test_user(roles=[], generated_id=True) as user:
			linked = frappe.get_doc(
				doctype="Contact", first_name=frappe.generate_hash(length=8), user=user.name
			).insert(ignore_permissions=True)
			event = frappe.get_doc(
				doctype="Event",
				subject="_Test Contact Participant",
				event_type="Private",
				starts_on="2025-06-10 10:00:00",
				event_participants=[{"contact": linked.name}],
			).insert()

			self.assertTrue(_is_participant(frappe._dict(contact=linked.name), user.name, user.email))
			self.assertTrue(
				_is_participant(frappe._dict(contact=None, email=user.email.upper()), user.name, user.email)
			)
			self.assertTrue(has_permission(event, "read", user.name))
			self.assertFalse(has_permission(event, "write", user.name))
			self.assertNotIn("reference_doc", get_permission_query_conditions(user.name))

			with self.set_user(user.name):
				self.assertIn(event.name, frappe.get_list("Event", pluck="name"))
				self.assertIn(event.name, [e.name for e in get_events(start="2025-06-01", end="2025-06-30")])


class TestDokosPlanningInactiveResources(FrappeTestCase):
	"""PlanningView rows skip disabled records and records excluded by `active_record_filters`."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.active_user = cls._make_user("planning-active@example.com", enabled=1)
		cls.disabled_user = cls._make_user("planning-disabled@example.com", enabled=0)
		for user in (cls.active_user, cls.disabled_user):
			frappe.get_doc(
				{
					"doctype": "ToDo",
					"description": "Planning resource test",
					"allocated_to": user,
					"reference_type": "Event",
				}
			).insert(ignore_permissions=True)

	@staticmethod
	def _make_user(email, enabled):
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)
		frappe.db.set_value("User", email, "enabled", enabled)
		return email

	def _resource_ids(self, doctype, resource):
		from frappe.desk.calendar import get_resource_ids

		with self.set_user("test@example.com"):
			return [r["id"] for r in get_resource_ids(doctype=doctype, resource=resource)]

	def test_link_resource_skips_disabled_records(self):
		ids = self._resource_ids("ToDo", "allocated_to")
		self.assertIn(self.active_user, ids)
		self.assertNotIn(self.disabled_user, ids)

	def test_assign_resource_skips_disabled_users(self):
		ids = self._resource_ids("Event", "_assign")
		self.assertIn(self.active_user, ids)
		self.assertNotIn(self.disabled_user, ids)

	def test_active_record_filters_hook_is_applied(self):
		from frappe.tests.classes.context_managers import patch_hooks

		hook = {"User": [["User", "name", "!=", self.active_user]]}
		with patch_hooks({"active_record_filters": hook}):
			ids = self._resource_ids("ToDo", "allocated_to")
		self.assertNotIn(self.active_user, ids)


class TestDokosGoogleCalendarUpstreamHelpers(FrappeTestCase):
	"""@dokos: apps written for upstream Frappe import the Event push helpers from the
	google_calendar module. LMS imports delete_event_from_google_calendar at module level, so
	without these names its doctype fails to load and every migration of the site aborts."""

	def test_upstream_helpers_delegate_to_the_event_sync_controller(self):
		from unittest.mock import patch

		from frappe.desk.doctype.event import event
		from frappe.integrations.doctype.google_calendar import google_calendar

		doc = frappe._dict(name="_Test Dokos GCal Event")
		for name, push in (
			("insert_event_in_google_calendar", "push_insert"),
			("update_event_in_google_calendar", "push_update"),
			("delete_event_from_google_calendar", "push_delete"),
		):
			with self.subTest(helper=name), patch.object(event._gcal_sync, push) as pushed:
				getattr(google_calendar, name)(doc)
				pushed.assert_called_once_with(doc)
