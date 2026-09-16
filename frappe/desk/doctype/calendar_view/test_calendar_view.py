# Copyright (c) 2021, Dokos SAS and Contributors
# License: MIT. See LICENSE

import frappe
from frappe.tests.utils import FrappeTestCase


class TestCalendarView(FrappeTestCase):
	def test_system_settings_event_color_style_defaults_to_background(self):
		field = frappe.get_meta("System Settings").get_field("calendar_event_color_style")
		self.assertEqual(field.default, "Background")
		self.assertEqual(field.options.split("\n"), ["Background", "Border"])

	def test_system_settings_event_color_style_is_exported_to_defaults(self):
		# the desk reads it from frappe.boot.sysdefaults
		settings = frappe.get_single("System Settings")
		previous = settings.calendar_event_color_style or "Background"
		self.addCleanup(self._set_system_color_style, previous)

		self._set_system_color_style("Border")
		self.assertEqual(frappe.defaults.get_defaults().get("calendar_event_color_style"), "Border")

	def test_calendar_view_event_color_style_override(self):
		for value in ("", "Background", "Border"):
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
			self.assertEqual(doc.reload().event_color_style or "", value)

	@staticmethod
	def _set_system_color_style(value):
		settings = frappe.get_single("System Settings")
		settings.calendar_event_color_style = value
		settings.flags.ignore_mandatory = True
		settings.save()
