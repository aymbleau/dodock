# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE

# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_contact, make_email_group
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
		self.assertEqual(member.sources[0].started_by, frappe.session.user)
		self.assertEqual(len(member.events), 1)
		self.assertEqual(member.events[0].event_type, "Subscribed")
		self.assertEqual(member.events[0].actor, frappe.session.user)
		self.assertTrue(member.events[0].occurred_on)
		self.assertIsNone(member.contact)

		member.save()
		self.assertEqual(len(member.events), 1)

	# @dokos
	def test_changing_default_legal_basis_preserves_existing_member_history(self):
		email_group = make_email_group(f"_Test Legal Basis History {frappe.generate_hash(length=8)}")
		email_group.email_group_type = "Service"
		email_group.save()
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": "basis.history@example.com",
			}
		).insert()

		original_basis = member.legal_basis
		original_basis_source = member.legal_basis_source
		original_basis_recorded_on = member.legal_basis_recorded_on
		original_sources = [
			(source.origin_type, source.started_on, source.started_by) for source in member.sources
		]
		original_events = [(event.event_type, event.occurred_on, event.actor) for event in member.events]
		replacement_basis = "Contractual Necessity"
		email_group.default_legal_basis = replacement_basis
		email_group.save()
		member.reload()
		self.assertEqual(email_group.default_legal_basis, replacement_basis)
		self.assertEqual(member.legal_basis, original_basis)
		self.assertEqual(member.legal_basis_source, original_basis_source)
		self.assertEqual(member.legal_basis_recorded_on, original_basis_recorded_on)
		self.assertEqual(
			[(source.origin_type, source.started_on, source.started_by) for source in member.sources],
			original_sources,
		)
		self.assertEqual(
			[(event.event_type, event.occurred_on, event.actor) for event in member.events],
			original_events,
		)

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
	def test_member_subscription_events_record_status_transitions_once(self):
		email_group = make_email_group(f"_Test Events {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": "events@example.com",
			}
		).insert()

		member.unsubscribed = 1
		member.save()
		self.assertEqual(member.membership_status, "Inactive")
		member.save()
		self.assertEqual([event.event_type for event in member.events], ["Subscribed", "Unsubscribed"])

		member.unsubscribed = 0
		member.save()
		self.assertEqual(member.membership_status, "Active")
		self.assertEqual(
			[event.event_type for event in member.events], ["Subscribed", "Unsubscribed", "Subscribed"]
		)

	# @dokos
	def test_member_history_requires_member_read_permission(self):
		from frappe.client import get as get_document

		email_group = make_email_group(f"_Test History Permissions {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": "history.permissions@example.com",
			}
		).insert()

		with self.set_user("Guest"), self.assertRaises(frappe.PermissionError):
			get_document("Email Group Member", name=member.name)

	# @dokos
	def test_member_can_read_own_memberships_by_user_email(self):
		from frappe.email.doctype.email_group_member.email_group_member import (
			get_my_email_group_memberships,
		)

		user_email = f"member.{frappe.generate_hash(length=8)}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": user_email,
				"first_name": "Mailing List Member",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles("Desk User")
		group = make_email_group(f"_Test Own Membership {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": user_email}
		).insert()
		other_group = make_email_group(f"_Test Other Membership {frappe.generate_hash(length=8)}")
		other_member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": other_group.name,
				"email": f"other.{frappe.generate_hash(length=8)}@example.com",
			}
		).insert()
		frappe.permissions.add_permission("Email Group Member", "All", ptype="read")

		with self.set_user(user.name):
			memberships = get_my_email_group_memberships()
			self.assertEqual([row["name"] for row in memberships], [member.name])
			self.assertTrue(frappe.get_doc("Email Group Member", member.name).has_permission("read"))
			self.assertFalse(frappe.get_doc("Email Group Member", other_member.name).has_permission("read"))
			self.assertEqual(frappe.get_list("Email Group Member", pluck="name", limit=0), [member.name])

		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Mailing List Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		with self.set_user(manager.name):
			self.assertTrue(frappe.get_doc("Email Group Member", other_member.name).has_permission("read"))
			self.assertGreaterEqual(len(frappe.get_list("Email Group Member", pluck="name", limit=0)), 2)

	# @dokos
	def test_member_membership_lookup_falls_back_to_linked_contact(self):
		from frappe.email.doctype.email_group_member.email_group_member import (
			get_my_email_group_memberships,
		)

		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"no.membership.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Contact Membership Member",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles("Desk User")
		contact_email = f"contact.membership.{frappe.generate_hash(length=8)}@example.com"
		contact = make_contact("Contact Membership", user=user.name, email=contact_email)
		group = make_email_group(f"_Test Contact Membership {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": contact_email}
		).insert()

		with self.set_user(user.name):
			memberships = get_my_email_group_memberships()

		self.assertEqual([row["name"] for row in memberships], [member.name])
		self.assertEqual(memberships[0]["email_group"], group.name)
		self.assertEqual(contact.user, user.name)

	# @dokos
	def test_contact_and_user_created_later_are_linked_to_member(self):
		email = f"later.{frappe.generate_hash(length=8)}@example.com"
		group = make_email_group(f"_Test Later Link {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": email}
		).insert()
		self.assertFalse(member.contact)
		self.assertFalse(member.user)

		contact = make_contact("Later Link", email=email.upper())
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Later Link", "send_welcome_email": 0}
		).insert(ignore_permissions=True)

		member.reload()
		self.assertEqual(member.contact, contact.name)
		self.assertEqual(member.user, user.name)

	# @dokos
	def test_existing_member_link_is_not_replaced(self):
		email = f"kept.{frappe.generate_hash(length=8)}@example.com"
		first_contact = make_contact("Kept Link", email=email)
		group = make_email_group(f"_Test Kept Link {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": email}
		).insert()
		self.assertEqual(member.contact, first_contact.name)

		make_contact("Kept Link Duplicate", email=email)

		member.reload()
		self.assertEqual(member.contact, first_contact.name)
