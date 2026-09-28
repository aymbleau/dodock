# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

import frappe
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


def _make_contact(first_name, email=None, links=None):
	contact = frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": first_name,
			"last_name": "LD06",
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
			"first_name": "LD06",
			"send_welcome_email": 0,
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
		target = frappe.get_doc({"doctype": "Note", "title": f"LD06 {frappe.generate_hash(length=8)}"}).insert()
		primary = _make_contact(
			"Primary", email="primary@example.com", links=[("Note", target.name)]
		)
		primary.db_set("is_primary_contact", 1)
		secondary = _make_contact(
			"Secondary", email="secondary@example.com", links=[("Note", target.name)]
		)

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
		target = frappe.get_doc(
			{"doctype": "Note", "title": generic_email}
		).insert()
		ref = [{"reference_doctype": "Note", "reference_name": target.name}]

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
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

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
	def test_only_primary_email_is_used(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Resolver PrimaryOnly {frappe.generate_hash(length=8)}")
		contact = _make_contact("Multi", email="primary.only@example.com")
		contact.append("email_ids", {"email_id": "secondary.only@example.com", "is_primary": 0})
		contact.save()

		result = resolve_candidates(
			[{"reference_doctype": "Contact", "reference_name": contact.name}],
			email_group=group.name,
		)

		emails = [row.get("canonical_email") for row in result["results"] if row.get("canonical_email")]
		self.assertEqual(emails, ["primary.only@example.com"])
