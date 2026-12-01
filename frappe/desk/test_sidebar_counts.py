# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: counts beside the links of the desk sidebar (frappe/desk/sidebar_counts.py)."""

from unittest.mock import patch

import frappe
from frappe.desk import sidebar_counts
from frappe.tests import IntegrationTestCase

PATH = "frappe.desk.test_sidebar_counts."


def count_seven():
	return 7


def count_none():
	return None


def refuse():
	raise frappe.PermissionError


def fail():
	raise ValueError("broken count")


class TestSidebarCounts(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def user_without_roles(self) -> str:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		return (
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Counts", "send_welcome_email": 0}
			)
			.insert()
			.name
		)

	def counts(self, hooks, links, allowed=True):
		with (
			patch.object(sidebar_counts, "_hooks", return_value=hooks),
			patch.object(sidebar_counts, "is_item_allowed", return_value=allowed),
		):
			return sidebar_counts.get_counts(links)

	def test_counts_of_the_registered_links(self):
		hooks = {"Page": {"a": [PATH + "count_seven"], "b": [PATH + "count_none"]}}
		rows = self.counts(hooks, [["Page", "a"], ["Page", "b"], ["Page", "unknown"], ["Report", "a"]])
		self.assertEqual(
			{(r["link_type"], r["link_to"]): r["count"] for r in rows}, {("Page", "a"): 7, ("Page", "b"): 0}
		)

	def test_links_come_as_json_and_bad_ones_are_ignored(self):
		hooks = {"Page": {"a": [PATH + "count_seven"]}}
		rows = self.counts(hooks, '[["Page", "a"], ["Page", "a"], "Page", ["Page"], [1, 2], [["Page"], "a"]]')
		self.assertEqual([row["count"] for row in rows], [7])

	def test_the_last_app_wins(self):
		hooks = {"Page": {"a": [PATH + "fail", PATH + "count_seven"]}}
		self.assertEqual(self.counts(hooks, [["Page", "a"]])[0]["count"], 7)

	def test_a_link_the_user_cannot_open_is_not_counted(self):
		hooks = {"Page": {"a": [PATH + "fail"]}}
		with patch.object(frappe, "log_error") as log_error:
			self.assertEqual(self.counts(hooks, [["Page", "a"]], allowed=False), [])
		log_error.assert_not_called()

	def test_a_method_that_fails_does_not_stop_the_others(self):
		hooks = {
			"Page": {"a": [PATH + "fail"], "b": [PATH + "refuse"], "c": [PATH + "count_seven"]},
		}
		with patch.object(frappe, "log_error") as log_error:
			rows = self.counts(hooks, [["Page", "a"], ["Page", "b"], ["Page", "c"]])
		self.assertEqual([row["link_to"] for row in rows], ["c"])
		self.assertEqual(log_error.call_count, 1)  # a refusal is not an error

	def test_page_roles_are_checked(self):
		hooks = {"Page": {"permission-manager": [PATH + "count_seven"]}}
		with patch.object(sidebar_counts, "_hooks", return_value=hooks):
			self.assertEqual(len(sidebar_counts.get_counts([["Page", "permission-manager"]])), 1)
			frappe.set_user(self.user_without_roles())
			self.assertEqual(sidebar_counts.get_counts([["Page", "permission-manager"]]), [])

	def test_boot_names_the_counted_links(self):
		with patch.object(sidebar_counts, "_hooks", return_value={"Page": {"a": ["x"]}}):
			self.assertEqual(sidebar_counts.get_counted_links(), {"Page": ["a"]})

	def test_change_is_published_after_commit(self):
		with patch.object(frappe, "publish_realtime") as publish:
			sidebar_counts.publish_change("Page", "a")
		publish.assert_called_once_with(
			sidebar_counts.EVENT, {"link_type": "Page", "link_to": "a"}, after_commit=True
		)
