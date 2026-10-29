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
		replacement_basis = "Legitimate Interest"
		email_group.default_legal_basis = replacement_basis
		email_group.save()
		member.reload()
		self.assertNotEqual(member.legal_basis, replacement_basis)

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

	# @dokos
	def test_contact_and_user_created_later_are_linked_to_member(self):
		email = f"later.{frappe.generate_hash(length=8)}@example.com"
		group = make_email_group(f"_Test Later Link {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": email}
		).insert()
		self.assertFalse(member.contact)
		self.assertFalse(member.user)

		contact = make_contact("Later Link", email.upper())
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Later Link", "send_welcome_email": 0}
		).insert(ignore_permissions=True)

		member.reload()
		self.assertEqual(member.contact, contact.name)
		self.assertEqual(member.user, user.name)

	# @dokos
	def test_existing_member_link_is_not_replaced(self):
		email = f"kept.{frappe.generate_hash(length=8)}@example.com"
		first_contact = make_contact("Kept Link", email)
		group = make_email_group(f"_Test Kept Link {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": email}
		).insert()
		self.assertEqual(member.contact, first_contact.name)

		make_contact("Kept Link Duplicate", email)

		member.reload()
		self.assertEqual(member.contact, first_contact.name)


# @dokos
def make_contact(first_name, email):
	return frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": first_name,
			"email_ids": [{"email_id": email, "is_primary": 1}],
		}
	).insert()
