# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Calendar (PlanningView drag-to-reschedule / reassign).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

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
