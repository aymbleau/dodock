# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE

# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


class TestEmailGroupMember(IntegrationTestCase):
	# @dokos
	def test_canonical_email_is_unique_per_group(self):
		email_group = make_email_group(f"_Test Canonical {frappe.generate_hash(length=8)}")
		frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": "Member@Example.com",
			}
		).insert()

		# @dokos
		with self.assertRaises((frappe.DuplicateEntryError, frappe.UniqueValidationError)):
			frappe.get_doc(
				{
					"doctype": "Email Group Member",
					"email_group": email_group.name,
					"email": "member@example.com",
				}
			).insert()

	# @dokos
	def test_canonical_email_can_belong_to_two_groups(self):
		email = "generic@example.com"
		first_group = make_email_group(f"_Test First {frappe.generate_hash(length=8)}")
		second_group = make_email_group(f"_Test Second {frappe.generate_hash(length=8)}")

		for email_group in (first_group, second_group):
			frappe.get_doc(
				{"doctype": "Email Group Member", "email_group": email_group.name, "email": email}
			).insert()

		self.assertEqual(frappe.db.count("Email Group Member", {"canonical_email": email}), 2)

	# @dokos
	def test_new_member_records_legal_basis_and_manual_source(self):
		email_group = make_email_group(f"_Test Metadata {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": "generic@example.com",
			}
		).insert()

		self.assertEqual(member.canonical_email, "generic@example.com")
		self.assertEqual(member.membership_status, "Active")
		self.assertEqual(member.legal_basis, email_group.default_legal_basis)
		self.assertTrue(member.legal_basis_recorded_on)
		self.assertEqual(member.legal_basis_source, "List Default")
		self.assertEqual(member.sources[0].origin_type, "Manual")
		self.assertIsNone(member.contact)

		# @dokos
		replacement_basis = frappe.get_doc(
			{"doctype": "Email Legal Basis", "title": f"_Test Replacement {frappe.generate_hash(length=8)}"}
		).insert()
		email_group.default_legal_basis = replacement_basis.name
		email_group.save()
		member.reload()
		self.assertNotEqual(member.legal_basis, replacement_basis.name)

	# @dokos
	def test_member_status_follows_active_sources(self):
		email_group = make_email_group(f"_Test Status {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": "status@example.com",
			}
		).insert()
		member.sources[0].active = 0
		member.save()

		self.assertEqual(member.membership_status, "Inactive")
