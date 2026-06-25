# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Calendar (PlanningView drag-to-reschedule / reassign).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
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
