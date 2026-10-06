# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


def _make_contact(first_name, email=None, links=None):
	contact = frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": first_name,
			"last_name": "Mailing",
		}
	).insert()
	if email:
		contact.append("email_ids", {"email_id": email, "is_primary": 1})
	if links:
		for link_doctype, link_name in links:
			contact.append("links", {"link_doctype": link_doctype, "link_name": link_name})
	contact.save()
	return contact


def _make_user(email):
	if frappe.db.exists("User", email):
		return frappe.get_doc("User", email)
	return frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Mailing",
			"send_welcome_email": 0,
		}
	).insert()


def _make_customer(email=None):
	group_name = f"Mailing {frappe.generate_hash(length=8)}"
	if not frappe.db.exists("Customer Group", group_name):
		frappe.get_doc(
			{
				"doctype": "Customer Group",
				"customer_group_name": group_name,
				"parent_customer_group": "All Customer Groups",
				"is_group": 0,
			}
		).insert()
	territory_name = f"Mailing {frappe.generate_hash(length=8)}"
	if not frappe.db.exists("Territory", territory_name):
		frappe.get_doc(
			{
				"doctype": "Territory",
				"territory_name": territory_name,
				"parent_territory": "All Territories",
				"is_group": 0,
			}
		).insert()
	return frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": f"Mailing {frappe.generate_hash(length=8)}",
			"customer_group": group_name,
			"territory": territory_name,
			"email_id": email,
		}
	).insert()


class TestEmailGroupResolver(IntegrationTestCase):
	# @dokos
	def test_same_call_handles_contact_user_and_direct_email(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver Mixed {frappe.generate_hash(length=8)}")
		contact = _make_contact("Mixed", email="mixed.contact@example.com")
		user = _make_user(f"mixed.user.{frappe.generate_hash(length=6)}@example.com")

		result = resolve_candidates(
			[
				{"reference_doctype": "Contact", "reference_name": contact.name},
				{"reference_doctype": "User", "reference_name": user.name},
			],
			email_group=group.name,
		)

		by_email = {row["canonical_email"]: row for row in result["results"] if row.get("canonical_email")}
		self.assertIn("mixed.contact@example.com", by_email)
		self.assertIn(user.email.casefold(), by_email)
		self.assertEqual(by_email["mixed.contact@example.com"]["contact"], contact.name)
		self.assertTrue(all(row["status"] == "admissible" for row in by_email.values()))

	# @dokos
	def test_primary_vs_all_contacts(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver Modes {frappe.generate_hash(length=8)}")
		# Note is the generic business document (Dynamic Link discovery).
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		primary = _make_contact("Primary", email="primary@example.com", links=[("Note", target.name)])
		primary.db_set("is_primary_contact", 1)
		secondary = _make_contact("Secondary", email="secondary@example.com", links=[("Note", target.name)])

		primary_result = resolve_candidates(
			[{"reference_doctype": "Note", "reference_name": target.name}],
			email_group=group.name,
			selection_mode="Primary Contact",
			contact_discovery="Dynamic Link",
		)
		primary_emails = [
			row["canonical_email"] for row in primary_result["results"] if row["status"] == "admissible"
		]
		self.assertEqual(primary_emails, ["primary@example.com"])

		all_result = resolve_candidates(
			[{"reference_doctype": "Note", "reference_name": target.name}],
			email_group=group.name,
			selection_mode="All Contacts",
			contact_discovery="Dynamic Link",
		)
		all_emails = sorted(
			row["canonical_email"] for row in all_result["results"] if row["status"] == "admissible"
		)
		self.assertEqual(all_emails, ["primary@example.com", "secondary@example.com"])
		self.assertNotEqual(primary.name, secondary.name)

	# @dokos
	def test_contact_without_email_has_no_silent_fallback(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver NoEmail {frappe.generate_hash(length=8)}")
		contact = _make_contact("NoEmail", email=None)

		result = resolve_candidates(
			[{"reference_doctype": "Contact", "reference_name": contact.name}],
			email_group=group.name,
			generic_email_field="email",
			allow_generic_fallback=True,
		)

		self.assertEqual(result["results"][0]["status"], "no_email")
		self.assertFalse(any(row.get("is_fallback") for row in result["results"]))

	# @dokos
	def test_explicit_generic_vs_automatic_fallback(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver Generic {frappe.generate_hash(length=8)}")
		# Generic address stored in the Note title.
		generic_email = f"generic.{frappe.generate_hash(length=6)}@example.com"
		target = frappe.get_doc({"doctype": "Note", "title": generic_email}).insert()
		ref = [{"reference_doctype": "Note", "reference_name": target.name}]
		# @dokos: the resolver only reads Email fields the user can read, so declare the title as one
		self.enterContext(patch.object(frappe.get_meta("Note").get_field("title"), "options", "Email"))

		without_fallback = resolve_candidates(
			ref,
			email_group=group.name,
			selection_mode="Primary Contact",
			contact_discovery="Dynamic Link",
			generic_email_field="title",
			allow_generic_fallback=False,
		)
		self.assertTrue(all(row["status"] == "no_contact" for row in without_fallback["results"]))

		explicit = resolve_candidates(
			ref,
			email_group=group.name,
			selection_mode="Primary Contact",
			contact_discovery="Dynamic Link",
			generic_email_field="title",
			allow_generic_fallback=False,
			explicit_generic_emails=[generic_email],
		)
		explicit_row = next(row for row in explicit["results"] if row.get("canonical_email"))
		self.assertEqual(explicit_row["status"], "admissible")
		self.assertEqual(explicit_row["origin"], "generic_explicit")
		self.assertFalse(explicit_row.get("is_fallback"))

		auto = resolve_candidates(
			ref,
			email_group=group.name,
			selection_mode="Primary Contact",
			contact_discovery="Dynamic Link",
			generic_email_field="title",
			allow_generic_fallback=True,
		)
		auto_row = next(row for row in auto["results"] if row.get("canonical_email"))
		self.assertEqual(auto_row["status"], "admissible")
		self.assertEqual(auto_row["origin"], "generic_fallback")
		self.assertTrue(auto_row.get("is_fallback"))

	# @dokos
	def test_ineligible_candidates_are_identified(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		group = make_email_group(f"_Test Resolver Eligibility {frappe.generate_hash(length=8)}")
		no_email = _make_contact("EligibilityNoEmail", email=None)
		duplicate = _make_contact("EligibilityDup", email="dup@example.com")
		blocked = _make_contact("EligibilityBlocked", email="blocked@example.com")
		add_members(group.name, ["dup@example.com"])
		create_opposition("blocked@example.com", scope="List", email_group=group.name)

		result = resolve_candidates(
			[
				{"reference_doctype": "Contact", "reference_name": no_email.name},
				{"reference_doctype": "Contact", "reference_name": duplicate.name},
				{"reference_doctype": "Contact", "reference_name": blocked.name},
			],
			email_group=group.name,
		)

		by_ref = {row["reference_name"]: row for row in result["results"]}
		self.assertEqual(by_ref[no_email.name]["status"], "no_email")
		self.assertEqual(by_ref[duplicate.name]["status"], "duplicate")
		self.assertEqual(by_ref[blocked.name]["status"], "excluded")
		self.assertEqual(by_ref[blocked.name]["reason"], "email_group")

	# @dokos
	def test_resolver_creates_nothing(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver Pure {frappe.generate_hash(length=8)}")
		contact = _make_contact("Pure", email="pure@example.com")
		before = frappe.db.count("Email Group Member", {"email_group": group.name})

		resolve_candidates(
			[{"reference_doctype": "Contact", "reference_name": contact.name}],
			email_group=group.name,
		)

		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), before)
		self.assertFalse(frappe.db.exists("Contact", {"first_name": "PureCreatedByResolver"}))

	# @dokos
	def test_contact_selection_mode_uses_all_email_addresses(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"_Test Resolver ContactModes {frappe.generate_hash(length=8)}")
		contact = _make_contact("Multi", email="primary.only@example.com")
		contact.append("email_ids", {"email_id": "secondary.only@example.com", "is_primary": 0})
		contact.save()
		reference = [{"reference_doctype": "Contact", "reference_name": contact.name}]

		primary = resolve_candidates(reference, email_group=group.name)
		self.assertEqual(
			[row["canonical_email"] for row in primary["results"] if row.get("canonical_email")],
			["primary.only@example.com"],
		)

		all_addresses = resolve_candidates(reference, email_group=group.name, selection_mode="All Contacts")
		self.assertEqual(
			sorted(row["canonical_email"] for row in all_addresses["results"]),
			["primary.only@example.com", "secondary.only@example.com"],
		)
		self.assertEqual(
			{row["canonical_email"]: row["is_primary_email"] for row in all_addresses["results"]},
			{"primary.only@example.com": True, "secondary.only@example.com": False},
		)

		add_members(group.name, ["secondary.only@example.com"])
		with_member = resolve_candidates(reference, email_group=group.name, selection_mode="All Contacts")
		self.assertEqual(
			{row["canonical_email"]: row["status"] for row in with_member["results"]},
			{"primary.only@example.com": "admissible", "secondary.only@example.com": "duplicate"},
		)

	# @dokos
	def test_shared_address_across_contacts_is_deduplicated(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver Shared {frappe.generate_hash(length=8)}")
		first = _make_contact("SharedOne", email="shared@example.com")
		second = _make_contact("SharedTwo", email="SHARED@example.com")

		result = resolve_candidates(
			[
				{"reference_doctype": "Contact", "reference_name": first.name},
				{"reference_doctype": "Contact", "reference_name": second.name},
			],
			email_group=group.name,
		)

		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in result["results"]],
			[("shared@example.com", "admissible"), ("shared@example.com", "duplicate")],
		)
		self.assertEqual(result["results"][1]["reason"], "duplicate_in_batch")

	# @dokos
	def test_commercially_opposed_contact_is_excluded(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver Opposed {frappe.generate_hash(length=8)}")
		opposed = _make_contact("Opposed", email="opposed@example.com")
		frappe.db.set_value("Contact", opposed.name, "unsubscribed", 1)
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		linked = _make_contact(
			"OpposedLinked", email="opposed.linked@example.com", links=[("Note", target.name)]
		)
		frappe.db.set_value("Contact", linked.name, "unsubscribed", 1)

		direct = resolve_candidates(
			[{"reference_doctype": "Contact", "reference_name": opposed.name}],
			email_group=group.name,
		)
		linked_result = resolve_candidates(
			[{"reference_doctype": "Note", "reference_name": target.name}],
			email_group=group.name,
		)

		for row in (direct["results"][0], linked_result["results"][0]):
			self.assertEqual((row["status"], row["reason"]), ("excluded", "contact_unsubscribed"))
		self.assertEqual(direct["results"][0]["contact"], opposed.name)
		self.assertEqual(linked_result["results"][0]["contact"], linked.name)

	# @dokos
	def test_customer_with_several_contacts(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		if not frappe.db.exists("DocType", "Customer"):
			self.skipTest("Customer requires the ERPNext app")

		group = make_email_group(f"_Test Resolver Customer {frappe.generate_hash(length=8)}")
		customer = _make_customer()
		primary = _make_contact(
			"CustomerPrimary", email="customer.primary@example.com", links=[("Customer", customer.name)]
		)
		primary.db_set("is_primary_contact", 1)
		_make_contact(
			"CustomerSecondary",
			email="customer.secondary@example.com",
			links=[("Customer", customer.name)],
		)
		ref = [{"reference_doctype": "Customer", "reference_name": customer.name}]

		primary_result = resolve_candidates(ref, email_group=group.name)
		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in primary_result["results"]],
			[("customer.primary@example.com", "admissible")],
		)

		all_result = resolve_candidates(ref, email_group=group.name, selection_mode="All Contacts")
		self.assertEqual(
			sorted(row["canonical_email"] for row in all_result["results"]),
			["customer.primary@example.com", "customer.secondary@example.com"],
		)

	# @dokos
	def test_customer_without_contact_uses_record_address_only_as_fallback(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		if not frappe.db.exists("DocType", "Customer"):
			self.skipTest("Customer requires the ERPNext app")

		group = make_email_group(f"_Test Resolver Lonely {frappe.generate_hash(length=8)}")
		customer = _make_customer(email="lonely.customer@example.com")
		for contact_name in frappe.get_all(
			"Contact",
			filters=[
				["Dynamic Link", "link_doctype", "=", "Customer"],
				["Dynamic Link", "link_name", "=", customer.name],
			],
			pluck="name",
		):
			frappe.delete_doc("Contact", contact_name, force=True)
		ref = [{"reference_doctype": "Customer", "reference_name": customer.name}]

		without_fallback = resolve_candidates(ref, email_group=group.name, generic_email_field="email_id")
		self.assertEqual(without_fallback["results"][0]["status"], "no_contact")

		with_fallback = resolve_candidates(
			ref, email_group=group.name, generic_email_field="email_id", allow_generic_fallback=True
		)
		row = with_fallback["results"][0]
		self.assertEqual(
			(row["canonical_email"], row["status"]), ("lonely.customer@example.com", "admissible")
		)
		self.assertEqual((row["origin"], row["is_fallback"]), ("generic_fallback", True))
