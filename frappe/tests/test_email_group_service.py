# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group import email_group_service
from frappe.email.doctype.email_group.email_group_service import (
	add_members,
	create_opposition,
	deactivate_origin,
	get_eligibility,
	revoke_opposition,
	synchronize_members,
)
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


# @dokos
class TestEmailGroupService(IntegrationTestCase):
	MANAGER = "ld05-manager@example.com"
	UNAUTHORIZED_USER = "ld05-user@example.com"

	# @dokos
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.make_user(self.MANAGER, roles=["Newsletter Manager"])
		self.make_user(self.UNAUTHORIZED_USER, user_type="Website User")

	# @dokos
	def test_add_results_and_permissions(self):
		group = make_email_group(f"_Test Service Add {frappe.generate_hash(length=8)}")

		frappe.set_user(self.UNAUTHORIZED_USER)
		with self.assertRaises(frappe.PermissionError):
			add_members(group.name, ["forbidden@example.com"])

		frappe.set_user(self.MANAGER)
		result = add_members(group.name, ["member@example.com", "invalid address"])
		self.assertEqual(result["counts"], {"added": 1, "duplicate": 0, "excluded": 0, "error": 1})

		duplicate = add_members(group.name, [" MEMBER@example.com "])
		self.assertEqual(duplicate["results"][0]["status"], "duplicate")
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), 1)

	# @dokos
	def test_concurrent_insert_returns_duplicate(self):
		group = make_email_group(f"_Test Service Concurrent {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		member_name = add_members(group.name, ["concurrent@example.com"])["results"][0]["member"]
		member = frappe.get_doc("Email Group Member", member_name)

		with patch.object(email_group_service, "get_member", side_effect=[None, member]):
			result = add_members(group.name, ["CONCURRENT@example.com"])["results"][0]

		self.assertEqual(result["status"], "duplicate")
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), 1)

	# @dokos
	def test_deactivation_preserves_member_and_allows_reactivation(self):
		group = make_email_group(f"_Test Service Reactivate {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		added = add_members(group.name, ["reactivate@example.com"])["results"][0]

		removed = deactivate_origin(group.name, member_name=added["member"])
		self.assertTrue(removed["changed"])
		self.assertEqual(removed["membership_status"], "Inactive")
		self.assertTrue(frappe.db.exists("Email Group Member", added["member"]))

		# @dokos
		opposition = create_opposition(
			"reactivate@example.com", scope="List", email_group=group.name, source="Manual"
		)
		excluded = add_members(group.name, ["reactivate@example.com"])["results"][0]
		self.assertEqual((excluded["status"], excluded["reason"]), ("excluded", "email_group"))
		revoke_opposition(opposition.name, "Explicit subscription")
		self.assertEqual(
			frappe.db.get_value("Email Group Member", added["member"], "membership_status"),
			"Inactive",
		)

		reactivated = add_members(group.name, ["reactivate@example.com"])["results"][0]
		self.assertEqual(reactivated["status"], "added")
		self.assertTrue(reactivated["reactivated"])

	# @dokos
	def test_execution_rechecks_opposition_after_preview(self):
		group = make_email_group(f"_Test Service Stale Preview {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		preview = get_eligibility(group.name, "stale.preview@example.com", require_active_membership=False)
		self.assertTrue(preview["eligible"])

		opposition = create_opposition(
			"stale.preview@example.com", scope="List", email_group=group.name, source="Manual"
		)
		result = add_members(group.name, ["stale.preview@example.com"])["results"][0]
		self.assertEqual(result["status"], "excluded")
		self.assertEqual(result["reason"], "email_group")

		revoke_opposition(opposition.name, "Explicit subscription")
		result = add_members(group.name, ["stale.preview@example.com"])["results"][0]
		self.assertEqual(result["status"], "added")

	# @dokos
	def test_all_opposition_scopes_and_global_legacy_block(self):
		group = make_email_group(f"_Test Service Exclusions {frappe.generate_hash(length=8)}")
		cases = (
			("list.block@example.com", {"scope": "List", "email_group": group.name}, "email_group"),
			(
				"type.block@example.com",
				{"scope": "Type", "email_group_type": group.email_group_type},
				"email_group_type",
			),
			("all.block@example.com", {"scope": "All Email Groups"}, "all_email_groups"),
		)
		# @dokos
		for email, target, _reason in cases:
			frappe.get_doc(
				{
					"doctype": "Email Group Unsubscribe",
					"email": email,
					"status": "Active",
					"source": "Manual",
					**target,
				}
			).insert()

		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": "global.block@example.com",
				"global_unsubscribe": 1,
			}
		).insert()

		frappe.set_user(self.MANAGER)
		for email, _, reason in cases:
			result = add_members(group.name, [email])["results"][0]
			self.assertEqual((result["status"], result["reason"]), ("excluded", reason))
		global_result = add_members(group.name, ["GLOBAL.BLOCK@example.com"])["results"][0]
		self.assertEqual(
			(global_result["status"], global_result["reason"]),
			("excluded", "global_email_unsubscribe"),
		)

	# @dokos
	def test_synchronization_preserves_manual_origin_and_failed_run(self):
		group = make_email_group(f"_Test Service Sync {frappe.generate_hash(length=8)}")
		manual_email = "manual.source@example.com"
		add_members(group.name, [manual_email])

		first = [
			{
				"email": manual_email,
				"reference_name": "Administrator",
			},
			{
				"email": "legacy.only@example.com",
				"reference_name": self.MANAGER,
			},
		]
		synchronize_members(group.name, first, origin_type="Legacy", reference_doctype="User")

		frappe.set_user(self.MANAGER)
		with self.assertRaises(frappe.PermissionError):
			synchronize_members(
				group.name,
				[{"email": manual_email, "reference_name": "Administrator"}],
				origin_type="Legacy",
				reference_doctype="User",
			)

		frappe.set_user("Administrator")
		legacy_only = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": "legacy.only@example.com"},
				"name",
			),
		)
		self.assertEqual(legacy_only.membership_status, "Active")

		synchronize_members(group.name, [], origin_type="Legacy", reference_doctype="User")
		legacy_only.reload()
		manual_member = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": manual_email},
				"name",
			),
		)
		self.assertEqual(legacy_only.membership_status, "Inactive")
		self.assertEqual(manual_member.membership_status, "Active")
		self.assertTrue(
			any(source.origin_type == "Manual" and source.active for source in manual_member.sources)
		)

		# @dokos
		failed = synchronize_members(
			group.name,
			[
				{"email": "rolled.back@example.com", "reference_name": "Administrator"},
				{"email": "invalid address", "reference_name": self.MANAGER},
			],
			origin_type="Legacy",
			reference_doctype="User",
		)
		self.assertEqual(failed["counts"]["error"], 2)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": "rolled.back@example.com"},
			)
		)

	# @dokos
	def test_new_python_blocks_keep_dokos_markers(self):
		root = Path(frappe.get_app_path("frappe"))
		expected = {
			root / "email/doctype/email_group/email_group_service.py": (
				"add_members",
				"deactivate_origin",
				"synchronize_members",
				"create_opposition",
				"get_eligibility",
			),
			root / "patches/dokos/v5_0/migrate_legacy_email_groups.py": (
				"execute",
				"migrate_legacy_members",
				"ensure_list_opposition",
			),
		}
		for path, names in expected.items():
			source = path.read_text()
			for name in names:
				self.assertRegex(source, rf"# @dokos\s+def {re.escape(name)}\b")

	# @dokos
	def make_user(self, email, *, roles=None, user_type="System User"):
		if frappe.db.exists("User", email):
			return frappe.get_doc("User", email)
		return frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Email Group",
				"send_welcome_email": 0,
				"user_type": user_type,
				"roles": [{"role": role} for role in roles or []],
			}
		).insert()
