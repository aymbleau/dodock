import json
from io import BytesIO

from frappe.gettext.extractors.dashboard_chart import extract
from frappe.tests import UnitTestCase


class TestDashboardChartExtractor(UnitTestCase):
	def test_extracts_name_and_empty_state_message(self):
		data = {
			"doctype": "Dashboard Chart",
			"name": "Budget Variance",
			"empty_state_message": "No budget data yet.",
		}
		self.assertEqual(
			[message for _, _, message, _ in extract(BytesIO(json.dumps(data).encode()))],
			["Budget Variance", "No budget data yet."],
		)

	def test_skips_missing_or_empty_message(self):
		for extra in ({}, {"empty_state_message": None}, {"empty_state_message": ""}):
			with self.subTest(extra=extra):
				data = {"doctype": "Dashboard Chart", "name": "Budget Variance", **extra}
				self.assertEqual(
					[entry[2] for entry in extract(BytesIO(json.dumps(data).encode()))], ["Budget Variance"]
				)

	def test_skips_other_json(self):
		for data in ([{"doctype": "Dashboard Chart"}], {"doctype": "Number Card", "name": "Other"}):
			with self.subTest(data=data):
				self.assertEqual(list(extract(BytesIO(json.dumps(data).encode()))), [])
