# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt

from unittest import TestCase
from unittest.mock import MagicMock, patch

import frappe


class TestDokosRoleDeskSettingsMigration(TestCase):
	"""@dokos: migrate legacy role settings after Role metadata is synchronized."""

	def test_legacy_settings_are_copied_without_overwriting_dock_mode(self):
		from frappe.patches.v16_0.move_role_desk_settings_to_user import execute

		role = frappe._dict(name="Legacy Role", search_bar=0, notifications=1)
		db = MagicMock()
		with (
			patch("frappe.get_all", return_value=[role]),
			patch("frappe.get_list", return_value=[frappe._dict(name="user@example.com")]),
			patch("frappe.get_roles", return_value=["Legacy Role"]),
			patch("frappe.get_meta", return_value=frappe._dict(fields=[])),
			patch("frappe.db", db),
		):
			execute()

		settings = db.set_value.call_args.args[2]
		self.assertEqual(settings["search_bar"], 0)
		self.assertEqual(settings["notifications"], 1)
		self.assertNotIn("dock_mode", settings)
