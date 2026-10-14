# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.patches.dokos.v5_0 import migrate_legacy_email_groups as migration
from frappe.tests import IntegrationTestCase
from frappe.utils.logging import connection_for


# @dokos
class TestLegacyEmailGroupMigration(IntegrationTestCase):
	NORMAL_USER = "ld04-normal-user@example.com"

	# @dokos
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.get_doc(
			{
				"doctype": "User",
				"email": self.NORMAL_USER,
				"first_name": "LD04",
				"send_welcome_email": 0,
				"user_type": "Website User",
			}
		).insert(ignore_if_duplicate=True)

	# @dokos
	def test_migration_is_replayable_and_preserves_legacy_state(self):
		group = make_email_group(f"_Test Legacy Migration {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Legacy",
				"email_ids": [{"email_id": "member@example.com", "is_primary": 1}],
			}
		).insert()

		first = self.make_legacy_member(
			group.name,
			" Member@Example.com ",
			contact=contact.name,
			unsubscribed=0,
		)
		second = self.make_legacy_member(
			group.name,
			"member@example.com",
			user="Administrator",
			unsubscribed=1,
		)
		third = self.make_legacy_member(group.name, "MEMBER@example.com")
		invalid = self.make_legacy_member(group.name, "invalid address", unsubscribed=0)

		frappe.db.set_value(
			"Email Group",
			group.name,
			{"email_group_type": None, "default_legal_basis": None, "membership_mode": None},
			update_modified=False,
		)
		frappe.set_user(self.NORMAL_USER)
		self.run_patch()
		frappe.set_user("Administrator")
		modern_member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": group.name,
				"email": "added.after.migration@example.com",
			}
		).insert()
		frappe.set_user(self.NORMAL_USER)
		self.run_patch()

		group.reload()
		self.assertEqual(group.email_group_type, migration.LEGACY_GROUP_TYPE)
		self.assertEqual(group.default_legal_basis, migration.LEGACY_LEGAL_BASIS)
		self.assertEqual(group.membership_mode, "Static")
		self.assertEqual(group.total_subscribers, 3)

		self.assertTrue(frappe.db.exists("Email Group Member", first.name))
		self.assertTrue(frappe.db.exists("Email Group Member", second.name))
		survivor = frappe.get_doc("Email Group Member", first.name)
		duplicate = frappe.get_doc("Email Group Member", second.name)
		self.assertEqual(survivor.email, "Member@Example.com")
		self.assertEqual(survivor.canonical_email, "member@example.com")
		self.assertFalse(survivor.unsubscribed)
		self.assertEqual(survivor.legal_basis, migration.LEGACY_LEGAL_BASIS)
		self.assertEqual(survivor.legal_basis_source, migration.LEGACY_LEGAL_BASIS_SOURCE)
		# @dokos: the patch bypasses validation, so prove migrated members stay saveable.
		survivor._validate_selects()
		self.assertTrue(survivor.legal_basis_recorded_on)
		self.assertEqual(
			{(source.reference_doctype, source.reference_name) for source in survivor.sources},
			{("Contact", contact.name)},
		)
		self.assertIsNone(duplicate.canonical_email)
		self.assertEqual(duplicate.membership_status, "Inactive")
		self.assertTrue(duplicate.unsubscribed)
		self.assertEqual(
			{(source.reference_doctype, source.reference_name) for source in duplicate.sources},
			{("User", "Administrator")},
		)
		self.assertTrue(all(not source.active for source in duplicate.sources))

		self.assertEqual(
			frappe.db.count(
				"Email Group Unsubscribe",
				{
					"email_group": group.name,
					"canonical_email": "member@example.com",
					"scope": "List",
					"source": "Migration",
					"status": "Active",
				},
			),
			1,
		)

		invalid_member = frappe.get_doc("Email Group Member", invalid.name)
		self.assertEqual(invalid_member.canonical_email, "invalid address")
		self.assertTrue(invalid_member.unsubscribed)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe", {"email_group": group.name, "email": "invalid address"}
			)
		)
		# @dokos: Error Log rows live in the SQLite log database since #43000
		error_log_db = connection_for("Error Log")
		self.assertTrue(error_log_db.exists("Error Log", {"error": ["like", f"%member {invalid.name}%"]}))
		self.assertEqual(
			error_log_db.count(
				"Error Log",
				{
					"method": "Legacy email group migration requires duplicate review",
					"error": ["like", f"%Email Group {group.name}%"],
				},
			),
			2,
		)
		self.assertTrue(error_log_db.exists("Error Log", {"error": ["like", f"%{second.name}%"]}))
		self.assertTrue(error_log_db.exists("Error Log", {"error": ["like", f"%{third.name}%"]}))
		modern_member.reload()
		self.assertEqual(modern_member.legal_basis_source, "List Default")
		self.assertEqual([source.origin_type for source in modern_member.sources], ["Manual"])

	# @dokos
	def test_migration_does_not_reclassify_new_members(self):
		group = make_email_group(f"_Test Qualified Migration {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": group.name,
				"email": "qualified.member@example.com",
			}
		).insert()
		original_type = group.email_group_type
		original_basis = group.default_legal_basis

		frappe.set_user(self.NORMAL_USER)
		self.run_patch()

		group.reload()
		member.reload()
		self.assertEqual(group.email_group_type, original_type)
		self.assertEqual(group.default_legal_basis, original_basis)
		self.assertEqual(member.legal_basis_source, "List Default")
		self.assertEqual([source.origin_type for source in member.sources], ["Manual"])

	# @dokos
	def make_legacy_member(self, email_group, email, contact=None, user=None, unsubscribed=0):
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group,
				"email": f"seed-{frappe.generate_hash(length=8)}@example.com",
			}
		).insert()
		frappe.db.delete("Email Group Member Source", {"parent": member.name})
		# Seed legacy database state directly; Legacy origins cannot be created through Document validation.
		frappe.db.sql(
			"""
			insert into `tabEmail Group Member Source`
				(name, parent, parenttype, parentfield, idx, origin_type, reference_doctype,
				 reference_name, contact, user, active)
			values (%s, %s, 'Email Group Member', 'sources', 1, 'Legacy', %s, %s, %s, %s, 1)
			""",
			(
				f"legacy-{frappe.generate_hash(length=8)}",
				member.name,
				"Contact" if contact else "User" if user else None,
				contact or user,
				contact,
				user,
			),
		)
		frappe.db.set_value(
			"Email Group Member",
			member.name,
			{
				"email": email,
				"canonical_email": None,
				"contact": contact,
				"user": user,
				"membership_status": None,
				"legal_basis": None,
				"legal_basis_recorded_on": None,
				"legal_basis_source": None,
				"unsubscribed": unsubscribed,
			},
			update_modified=False,
		)
		return member

	# @dokos
	def run_patch(self):
		with patch("click.secho"):
			migration.execute()
