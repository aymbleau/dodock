# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import json

import frappe
import frappe.defaults
from frappe.desk.doctype.event.event import (
	INACTIVE_EVENT_STATUSES,
	get_events,
	set_status_of_events,
	update_participants_in_event,
)
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.tests.utils import make_test_objects, toggle_test_mode
from frappe.utils import get_user_by_email


class TestEvent(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Event")
		make_test_objects("Event", reset=True)
		self.test_user = get_user_by_email("test1@example.com")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_allowed_public(self):
		frappe.set_user(self.test_user)
		doc = frappe.get_doc("Event", frappe.db.get_value("Event", {"subject": "_Test Event 1"}))
		self.assertTrue(frappe.has_permission("Event", doc=doc))

	def test_not_allowed_private(self):
		frappe.set_user(self.test_user)
		doc = frappe.get_doc("Event", frappe.db.get_value("Event", {"subject": "_Test Event 2"}))
		self.assertFalse(frappe.has_permission("Event", doc=doc))

	def test_allowed_private_if_in_event_user(self):
		name = frappe.db.get_value("Event", {"subject": "_Test Event 3"})
		frappe.share.add("Event", name, self.test_user, "read")
		frappe.set_user(self.test_user)
		doc = frappe.get_doc("Event", name)
		self.assertTrue(frappe.has_permission("Event", doc=doc))
		frappe.set_user("Administrator")
		frappe.share.remove("Event", name, self.test_user)

	def test_event_list(self):
		frappe.set_user(self.test_user)
		res = frappe.get_list(
			"Event",
			filters=[["Event", "subject", "like", "_Test Event%"]],
			fields=["name", "subject"],
		)
		self.assertEqual(len(res), 1)
		subjects = [r.subject for r in res]
		self.assertTrue("_Test Event 1" in subjects)
		self.assertFalse("_Test Event 3" in subjects)
		self.assertFalse("_Test Event 2" in subjects)

	def test_get_events_includes_participant_events(self):
		# @dokos: Event Participants link a mandatory Contact and are matched on their email
		# (no reference_doctype/reference_docname as upstream)
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "_Test Event Participant",
				"email_ids": [{"email_id": self.test_user, "is_primary": 1}],
			}
		).insert()
		event = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Participant Event",
				"event_type": "Private",
				"starts_on": "2025-05-10 10:00:00",
				"event_participants": [
					{
						"reference_doctype": "User",
						"reference_docname": self.test_user,
						"email": "test1@example.com",
					}
				],
			}
		).insert()

		frappe.set_user(self.test_user)
		events = get_events(start="2025-05-01", end="2025-05-31")

		self.assertIn(event.name, [e.name for e in events])

	def test_participant_by_email_or_user_link(self):
		from frappe.core.doctype.user.test_user import test_user
		from frappe.desk.doctype.event.event import update_attending_status

		# @dokos: participants link a Contact; the Contact's user stands in for upstream's
		# reference_doctype="User" row
		def make_contact(email=None, user=None):
			return frappe.get_doc(
				doctype="Contact",
				first_name=frappe.generate_hash(length=8),
				user=user,
				email_ids=[{"email_id": email, "is_primary": 1}] if email else [],
			).insert(ignore_permissions=True)

		def make_event(contact, email=None):
			return frappe.get_doc(
				doctype="Event",
				subject="_Test Participant Event",
				event_type="Private",
				starts_on="2025-05-10 10:00:00",
				event_participants=[{"contact": contact.name, "email": email}],
			).insert()

		with test_user(roles=[], generated_id=True) as user:
			by_email = make_event(make_contact(), user.email.upper())
			by_link = make_event(make_contact(user=user.name))
			other = make_event(make_contact("someone_else@example.com"), "someone_else@example.com")

			with self.set_user(user.name):
				listed = frappe.get_list("Event", pluck="name")
				in_calendar = [e.name for e in get_events(start="2025-05-01", end="2025-05-31")]
				for event in (by_email, by_link):
					self.assertTrue(frappe.has_permission("Event", doc=event))
					self.assertIn(event.name, listed)
					self.assertIn(event.name, in_calendar)

				self.assertFalse(frappe.has_permission("Event", doc=other))
				self.assertNotIn(other.name, listed)
				self.assertNotIn(other.name, in_calendar)

				update_attending_status(by_email.name, user.email, "Yes")

			self.assertEqual(
				frappe.db.get_value("Event Participants", {"parent": by_email.name}, "attending"), "Yes"
			)

			update_attending_status(by_email.name, user.name, "No")

			self.assertEqual(
				frappe.db.get_value("Event Participants", {"parent": by_email.name}, "attending"), "No"
			)
			self.assertFalse(frappe.db.get_value("Event", by_email.name, "attending"))

	def test_get_events_for_different_timezone(self):
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Event Different Timezone",
				"event_type": "Public",
				"starts_on": "2025-05-10 10:00:00",
			}
		).insert()

		original_in_test = frappe.in_test
		toggle_test_mode(True)
		try:
			events = get_events(start="2025-04-30 23:00:00", end="2025-06-10 23:00:00", user="Administrator")
		finally:
			toggle_test_mode(original_in_test)

		self.assertIn("_Test Event Different Timezone", [event.subject for event in events])

	def test_get_events_accepts_native_filters(self):
		frappe.set_user("Administrator")
		# filters as a native list instead of a JSON string (frappe.parse_json passthrough)
		events = get_events(
			start="2014-01-01",
			end="2030-12-31",
			filters=[["Event", "subject", "=", "_Test Event 1"]],
		)
		self.assertIsInstance(events, list)

	def test_get_events_like_filter_with_percent(self):
		# the filter value used to be inlined into a %-parametrised raw query, so any `%`
		# raised "not enough arguments for format string"
		events = get_events(
			start="2014-01-01",
			end="2014-12-31",
			filters={"subject": ["like", "%Test Event%"]},
		)
		self.assertIn("_Test Event 1", [e.subject for e in events])

	def test_get_events_literal_percent_in_filter_value(self):
		frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "50% off",
				"starts_on": "2014-03-01 10:00:00",
				"event_type": "Public",
			}
		).insert()

		events = get_events(start="2014-03-01", end="2014-03-01", filters={"subject": "50% off"})
		self.assertEqual([e.subject for e in events], ["50% off"])

	def test_get_events_ignores_unknown_field_map_columns(self):
		events = get_events(
			start="2014-01-01",
			end="2014-12-31",
			field_map={"title": "subject", "x": "name`, (select 1) as `x"},
		)
		self.assertIn("_Test Event 1", [e.subject for e in events])
		self.assertTrue(all("x" not in e for e in events))

	def test_get_events_does_not_accept_raw_sql_conditions(self):
		import inspect

		self.assertNotIn("additional_condition", inspect.signature(get_events).parameters)

	def test_get_prepared_events_role_visibility(self):
		from frappe.desk.doctype.event.event import get_prepared_events

		event = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Role Event",
				"starts_on": "2014-04-01 10:00:00",
				"event_type": "Public",
				"published": 1,
				"visible_for": "Role",
				"role": "Administrator",
			}
		).insert()

		self.assertIn(event.name, [e.name for e in get_prepared_events("2014-04-01", "2014-04-01")])

		frappe.set_user(self.test_user)
		self.assertNotIn(event.name, [e.name for e in get_prepared_events("2014-04-01", "2014-04-01")])

	def test_revert_logic(self):
		ev = frappe.get_doc(self.globalTestRecords["Event"][0]).insert()
		name = ev.name

		frappe.delete_doc("Event", ev.name)

		# insert again
		ev = frappe.get_doc(self.globalTestRecords["Event"][0]).insert()

		# the name should be same!
		self.assertEqual(ev.name, name)

	def test_assign(self):
		from frappe.desk.form.assign_to import add

		ev = frappe.get_doc(self.globalTestRecords["Event"][0]).insert()
		user = get_user_by_email("test@example.com")

		add(
			{
				"assign_to": [user],
				"doctype": "Event",
				"name": ev.name,
				"description": "Test Assignment",
			}
		)

		ev = frappe.get_doc("Event", ev.name)

		self.assertEqual(ev._assign, json.dumps([user]))

		# add another one
		add(
			{
				"assign_to": [self.test_user],
				"doctype": "Event",
				"name": ev.name,
				"description": "Test Assignment",
			}
		)

		ev = frappe.get_doc("Event", ev.name)

		self.assertEqual(set(json.loads(ev._assign)), {user, self.test_user})

		# Remove an assignment
		todo = frappe.get_doc(
			"ToDo",
			{
				"reference_type": ev.doctype,
				"reference_name": ev.name,
				"allocated_to": self.test_user,
			},
		)
		todo.status = "Cancelled"
		todo.save()

		ev = frappe.get_doc("Event", ev.name)
		self.assertEqual(ev._assign, json.dumps([user]))

		# cleanup
		ev.delete()

	def test_recurring(self):  # @dokos
		ev = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Event",
				"starts_on": "2020-01-05",
				"event_type": "Public",
				"repeat_this_event": 1,
				"rrule": "RRULE:FREQ=YEARLY;COUNT=30;INTERVAL=1;WKST=MO",
			}
		)
		ev.insert()

		ev_list = get_events("2020-01-05", "2020-01-05", "Administrator", for_reminder=True)
		self.assertTrue(
			bool(
				list(
					filter(
						lambda e: (
							e.get("name") == ev.name and e.get("starts_on") == get_datetime("2020-01-05")
						),
						ev_list,
					)
				)
			)
		)

		ev_list1 = get_events("2021-01-20", "2021-01-20", "Administrator", for_reminder=True)
		self.assertFalse(
			bool(
				list(
					filter(
						lambda e: (
							e.get("name") == ev.name and e.get("starts_on") == get_datetime("2021-01-20")
						),
						ev_list1,
					)
				)
			)
		)

		ev_list2 = get_events("2020-01-20", "2020-01-20", "Administrator", for_reminder=True)
		self.assertFalse(
			bool(
				list(
					filter(
						lambda e: (
							e.get("name") == ev.name and e.get("starts_on") == get_datetime("2020-01-20")
						),
						ev_list2,
					)
				)
			)
		)

		ev_list3 = get_events("2023-01-05", "2023-01-05", "Administrator", for_reminder=True)
		self.assertTrue(
			bool(
				list(
					filter(
						lambda e: (
							e.get("name") == ev.name and e.get("starts_on") == get_datetime("2023-01-05")
						),
						ev_list3,
					)
				)
			)
		)


class TestRecurringEvents(UnitTestCase):
	# @dokos
	def setUp(self):
		super().setUp()
		for name in frappe.get_all("Event", pluck="name"):
			frappe.delete_doc("Event", name)

	def _make_event(self, **kwargs):
		from frappe.desk.doctype.event.event import Event

		if kwargs.get("rrule"):
			# TODO: Automatically set repeat_this_event if rrule is set in controller
			kwargs["repeat_this_event"] = True

		doc: Event = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Web Event 1",
				"starts_on": "2025-01-01 10:00:00",
				"ends_on": "2025-01-01 12:00:00",
				"event_type": "Public",
				"published": 1,
				"visible_for": "All",
				**kwargs,
			}
		)  # type: ignore
		return doc

	def _get_website_list(self):
		from frappe.desk.doctype.event.event import get_events_list

		# Result list might include the "Past Events" delimiter
		res = get_events_list("Event", "", {}, 0, limit_page_length=999)
		return [x for x in res if x.get("name")]

	def _get_website_list_unmerged(self):
		from frappe.desk.doctype.event.event import get_prepared_events

		return list(get_prepared_events("1900-01-01", "9999-01-01", 0, 999, merge_recurrences=False))

	def test_basic_website_list(self):
		self.assertEqual(len(self._get_website_list()), 0)

		ev = self._make_event()
		ev.insert()
		self.assertEqual(len(self._get_website_list()), 1)

		ev.delete()
		self.assertEqual(len(self._get_website_list()), 0)

	def test_unbounded_recurring_events(self):
		self.assertEqual(frappe.db.count("Event"), 0)
		ev = self._make_event(rrule="FREQ=DAILY;INTERVAL=1")  # Every day, forever
		ev.insert()

		# Only one event, cannot be instantiated as it is infinitely repeating
		self.assertEqual(frappe.db.count("Event"), 1)

		# However it is instantiated for the web list, there is 1 year limit on recurrences
		self.assertGreaterEqual(len(self._get_website_list_unmerged()), 365)

		ev.delete()
		self.assertEqual(frappe.db.count("Event"), 0)

	def test_bounded_recurring_events(self):
		from frappe.utils.data import get_datetime

		self.assertEqual(frappe.db.count("Event"), 0)
		ev = self._make_event(rrule="FREQ=DAILY;INTERVAL=1;COUNT=17")  # Every day, 17 times
		ev.insert()

		# Is instantiated as distinct events because it is bounded
		self.assertEqual(frappe.db.count("Event"), 17)
		self.assertEqual(len(self._get_website_list()), 17)

		# Check that dates are indeed correct
		expected_dates = {get_datetime(f"2025-01-{d:02} 10:00:00") for d in range(1, 17 + 1)}
		actual_dates = set(frappe.get_all("Event", pluck="starts_on"))
		self.assertSetEqual(actual_dates, expected_dates)
		del expected_dates, actual_dates

		# Unpublishing "one" event does not change the others
		ev2 = frappe.get_doc("Event", {"starts_on": "2025-01-05 10:00:00"})  # type: ignore
		ev2.published = False
		ev2.save()
		self.assertEqual(len(self._get_website_list()), 16)
		del ev2

		# Unpublishing the "next" events
		ev3 = frappe.get_doc("Event", {"starts_on": "2025-01-10 10:00:00"})  # type: ignore
		ev3.published = False
		ev3._recurrence_action = "next"
		ev3.save()
		self.assertEqual(len(self._get_website_list()), 8)
		del ev3

		# Unpublishing "all" events
		ev4 = frappe.get_doc("Event", {"starts_on": "2025-01-04 10:00:00"})  # type: ignore
		ev4.published = False
		ev4._recurrence_action = "all"
		ev4.save()
		self.assertEqual(len(self._get_website_list()), 0)
		del ev4

		# TODO: Delete all events
		# ev.delete()
		# ev._recurrence_action = "all"
		# self.assertEqual(frappe.db.count("Event"), 0)

	def test_updating_recurring_event_rrule(self):
		self.assertEqual(frappe.db.count("Event"), 0)
		ev = self._make_event(rrule="FREQ=DAILY;INTERVAL=2;COUNT=6")  # Every 2 days, 6 times
		ev.insert()
		# 2025-01-01, 2025-01-03, 2025-01-05, 2025-01-07, 2025-01-09, 2025-01-11

		# Is instantiated as distinct events because it is bounded
		self.assertEqual(frappe.db.count("Event"), 6)
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-05 10:00:00"}))
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-07 10:00:00"}))
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-09 10:00:00"}))
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-11 10:00:00"}))

		self.assertFalse(frappe.db.exists("Event", {"starts_on": "2025-01-06 10:00:00"}))
		self.assertFalse(frappe.db.exists("Event", {"starts_on": "2025-01-08 10:00:00"}))
		self.assertFalse(frappe.db.exists("Event", {"starts_on": "2025-01-10 10:00:00"}))

		# Updating the RRULE should instantiate new events
		# However the _recurrence_action defaults to "next", which deletes the original events
		ev2 = frappe.get_doc("Event", {"starts_on": "2025-01-05 10:00:00"})  # type: ignore
		ev2.starts_on = "2025-01-06 10:00:00"
		ev2.ends_on = "2025-01-06 12:00:00"
		ev2.rrule = "FREQ=DAILY;INTERVAL=2;COUNT=3"
		ev2.repeat_this_event = True

		ev2.save()

		# 2025-01-01, 2025-01-03, 2025-01-06, 2025-01-08, 2025-01-10
		# \__original_sequence__/ \________updated_sequence________/

		self.assertEqual(frappe.db.count("Event"), 5)
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-06 10:00:00"}))
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-08 10:00:00"}))
		self.assertTrue(frappe.db.exists("Event", {"starts_on": "2025-01-10 10:00:00"}))
		self.assertEqual(ev.rrule_group, ev2.rrule_group)  # Still the same Recurrence Group
		del ev2

	def test_with_bad_naming_rule(self):
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		ps1 = make_property_setter("Event", "", "naming_rule", "By fieldname", "Text", for_doctype=True)
		self.addCleanup(ps1.delete)
		ps2 = make_property_setter("Event", "", "autoname", "field:subject", "Text", for_doctype=True)
		self.addCleanup(ps2.delete)

		self.assertEqual(frappe.db.count("Event"), 0)
		ev = self._make_event(rrule="FREQ=DAILY;INTERVAL=1;COUNT=3")
		ev.insert()
		self.assertEqual(frappe.db.count("Event"), 3)

	def test_with_unique_field(self):
		self.assertEqual(frappe.db.count("Event"), 0)
		ev = self._make_event(rrule="FREQ=DAILY;INTERVAL=1;COUNT=3", route="events/my-original-route")
		ev.insert()
		self.assertEqual(frappe.db.count("Event"), 3)
		self.assertEqual(len(set(frappe.get_all("Event", pluck="route"))), 3)
		self.assertIn("events/my-original-route", set(frappe.get_all("Event", pluck="route")))

		ev._recurrence_action = "all"
		ev.route = "events/my-event"
		ev.description = "Test Description"
		ev.save()

		# Check that the description is updated for all instances.
		self.assertSetEqual({"Test Description"}, set(frappe.get_all("Event", pluck="description")))

		# Route is no_copy, it should not be updated in instances.
		self.assertIn("events/my-event", set(frappe.get_all("Event", pluck="route")))
		self.assertEqual(len(set(frappe.get_all("Event", pluck="route"))), 3)

	# @dokos


class TestEventReminders(UnitTestCase):
	"""The daily digest must not report events that are over or cancelled. @dokos"""

	def setUp(self):
		super().setUp()
		for name in frappe.get_all("Event", pluck="name"):
			frappe.delete_doc("Event", name, force=True)

	def _make_event(self, **kwargs):
		doc = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Reminder Event",
				"starts_on": "2025-01-01 10:00:00",
				"ends_on": "2025-01-01 12:00:00",
				"event_type": "Public",
				"send_reminder": 1,
				**kwargs,
			}
		)
		doc.insert()
		return doc

	def _reminders_on(self, day):
		return get_events(
			day,
			day,
			"Administrator",
			for_reminder=True,
			filters={"status": ["not in", INACTIVE_EVENT_STATUSES]},
		)

	def test_reminder_is_sent_for_an_open_event(self):
		self._make_event(status="Open")
		self.assertEqual(len(self._reminders_on("2025-01-01")), 1)

	def test_reminder_is_sent_for_a_confirmed_event(self):
		self._make_event(status="Confirmed")
		self.assertEqual(len(self._reminders_on("2025-01-01")), 1)

	def test_no_reminder_for_terminal_statuses(self):
		for status in INACTIVE_EVENT_STATUSES:
			with self.subTest(status=status):
				for name in frappe.get_all("Event", pluck="name"):
					frappe.delete_doc("Event", name, force=True)
				self._make_event(status=status)
				self.assertEqual(self._reminders_on("2025-01-01"), [])

	def test_no_reminder_when_send_reminder_is_off(self):
		self._make_event(status="Open", send_reminder=0)
		self.assertEqual(self._reminders_on("2025-01-01"), [])

	def test_excluded_occurrence_is_not_reminded(self):
		"""An occurrence cancelled in Google Calendar must disappear from the digest."""
		ev = self._make_event(
			starts_on="2025-01-01 10:00:00",
			ends_on="2025-01-01 11:00:00",
			rrule="FREQ=DAILY;INTERVAL=1",
			repeat_this_event=1,
			status="Open",
		)
		self.assertEqual(len(self._reminders_on("2025-01-08")), 1)

		frappe.db.set_value("Event", ev.name, "excluded_occurrences", "20250108100000")
		self.assertEqual(self._reminders_on("2025-01-08"), [])
		# Neighbouring occurrences are untouched.
		self.assertEqual(len(self._reminders_on("2025-01-09")), 1)

	def test_excluded_first_occurrence_does_not_leak_through_the_fallback(self):
		"""When every occurrence in the window is excluded, the master must not be returned."""
		ev = self._make_event(
			starts_on="2025-01-01 10:00:00",
			ends_on="2025-01-01 11:00:00",
			rrule="FREQ=WEEKLY",
			repeat_this_event=1,
			status="Open",
		)
		frappe.db.set_value("Event", ev.name, "excluded_occurrences", "20250101100000")
		self.assertEqual(self._reminders_on("2025-01-01"), [])


class TestSetStatusOfEvents(UnitTestCase):
	"""set_status_of_events must not close a series that is still running. @dokos"""

	def setUp(self):
		super().setUp()
		for name in frappe.get_all("Event", pluck="name"):
			frappe.delete_doc("Event", name, force=True)

	def _make_event(self, **kwargs):
		doc = frappe.get_doc(
			{
				"doctype": "Event",
				"subject": "_Test Status Event",
				"starts_on": "2020-01-01 10:00:00",
				"ends_on": "2020-01-01 12:00:00",
				"event_type": "Public",
				"status": "Open",
				**kwargs,
			}
		)
		doc.insert()
		return doc

	def test_closes_a_past_one_off_event(self):
		ev = self._make_event()
		set_status_of_events()
		self.assertEqual(frappe.db.get_value("Event", ev.name, "status"), "Closed")

	def test_keeps_a_future_one_off_event_open(self):
		ev = self._make_event(starts_on="2099-01-01 10:00:00", ends_on="2099-01-01 12:00:00")
		set_status_of_events()
		self.assertEqual(frappe.db.get_value("Event", ev.name, "status"), "Open")

	def test_does_not_close_an_unbounded_recurring_event(self):
		"""ends_on is the end of the *first* occurrence and says nothing about the series.

		Google-pulled recurring events never get repeat_till, so keying on ends_on would
		close every one of them and silence all recurring reminders.
		"""
		ev = self._make_event(rrule="FREQ=WEEKLY", repeat_this_event=1)
		set_status_of_events()
		self.assertEqual(frappe.db.get_value("Event", ev.name, "status"), "Open")

	def test_closes_a_recurring_event_past_its_repeat_till(self):
		ev = self._make_event(rrule="FREQ=WEEKLY", repeat_this_event=1, repeat_till="2020-06-01")
		set_status_of_events()
		self.assertEqual(frappe.db.get_value("Event", ev.name, "status"), "Closed")


class TestRemoveForcedOpenEventFilter(UnitTestCase):
	"""The list view used to force and save "Status = Open" for every user. @dokos"""

	user = "test1@example.com"

	def _seed(self, settings):
		frappe.db.delete("__UserSettings", {"user": self.user, "doctype": "Event"})
		frappe.db.sql(
			"insert into `__UserSettings` (`user`, `doctype`, `data`) values (%s, %s, %s)",
			(self.user, "Event", json.dumps(settings)),
		)

	def _saved(self):
		data = frappe.db.sql(
			"select `data` from `__UserSettings` where `user`=%s and `doctype`=%s",
			(self.user, "Event"),
		)
		return json.loads(data[0][0])

	def test_removes_only_the_forced_filter(self):
		from frappe.patches.dokos.v5_0.remove_forced_open_event_filter import execute

		self._seed(
			{
				"last_view": "Calendar",
				"Calendar": {"filters": [["Event", "status", "=", "Open"]], "last_calendar": "default"},
				"List": {
					"filters": [
						["Event", "status", "=", "Open", False],
						["Event", "event_type", "=", "Public", False],
					]
				},
			}
		)
		execute()

		saved = self._saved()
		self.assertEqual(saved["Calendar"]["filters"], [])
		self.assertEqual(saved["Calendar"]["last_calendar"], "default")
		self.assertEqual(saved["List"]["filters"], [["Event", "event_type", "=", "Public", False]])

	def test_keeps_other_status_filters(self):
		from frappe.patches.dokos.v5_0.remove_forced_open_event_filter import remove_open_status_filter

		raw = json.dumps({"List": {"filters": [["Event", "status", "=", "Closed"]]}})
		self.assertIsNone(remove_open_status_filter(raw))
		self.assertIsNone(remove_open_status_filter("not json"))


class TestUpdateParticipantsInEvent(IntegrationTestCase):
	def test_attendees_matching_a_contact_are_linked_once(self):
		email = f"gcal-attendee-{frappe.generate_hash(length=8)}@example.com"
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "GCal Attendee",
				"email_ids": [{"email_id": email, "is_primary": 1}],
			}
		).insert()
		event = frappe.get_doc(
			{"doctype": "Event", "subject": "GCal participants", "starts_on": "2026-11-03 14:00:00"}
		).insert()
		google_event = {
			"attendees": [
				{"email": email},
				{"email": "unknown@example.com"},
				{"email": "me@example.com", "self": True},
			]
		}

		update_participants_in_event(event, google_event)
		update_participants_in_event(frappe.get_doc("Event", event.name), google_event)

		participants = frappe.get_doc("Event", event.name).event_participants
		self.assertEqual([p.contact for p in participants], [contact.name])

	def test_event_without_attendees_is_left_alone(self):
		event = frappe.get_doc(
			{"doctype": "Event", "subject": "GCal no attendees", "starts_on": "2026-11-03 14:00:00"}
		).insert()

		update_participants_in_event(event, {})

		self.assertFalse(frappe.get_doc("Event", event.name).event_participants)
