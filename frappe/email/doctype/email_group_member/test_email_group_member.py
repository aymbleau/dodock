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
		member.save()
		self.assertEqual([event.event_type for event in member.events], ["Subscribed", "Unsubscribed"])

		member.unsubscribed = 0
		member.save()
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
