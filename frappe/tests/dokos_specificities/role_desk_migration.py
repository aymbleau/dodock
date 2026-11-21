import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe
from frappe.patches.v16_0 import move_role_desk_settings_to_user


class TestDokosRoleDeskMigration(TestCase):
	def test_legacy_role_checkboxes_are_copied_without_dock_mode(self):
		app = Path(__file__).resolve().parents[2]
		user_fields = json.loads((app / "core/doctype/user/user.json").read_text())["fields"]
		role_fields = json.loads((app / "core/doctype/role/role.json").read_text())["fields"]
		meta = {
			"User": SimpleNamespace(fields=[SimpleNamespace(**field) for field in user_fields]),
			"Role": SimpleNamespace(fields=[SimpleNamespace(**field) for field in role_fields]),
		}
		role = frappe._dict(name="Example Role", search_bar=0)
		db = Mock()
		framework = SimpleNamespace(
			get_meta=meta.get,
			get_all=lambda *args, **kwargs: [role],
			get_list=lambda *args, **kwargs: [SimpleNamespace(name="user@example.com")],
			get_roles=lambda **kwargs: ["Example Role"],
			db=db,
		)
		with patch.object(move_role_desk_settings_to_user, "frappe", framework):
			move_role_desk_settings_to_user.execute()
		settings = db.set_value.call_args.args[2]
		self.assertEqual(settings["search_bar"], 0)
		self.assertNotIn("dock_mode", settings)
