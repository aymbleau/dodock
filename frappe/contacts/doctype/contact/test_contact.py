# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
from unittest import skipIf

import frappe
from frappe.contacts.doctype.contact.contact import (  # @dokos
	contact_query,
	get_contact_display_list,
	get_default_contact,
	get_full_name,
)
from frappe.email import get_contact_list, get_recipient_avatars
from frappe.permissions import add_permission, update_permission_property
from frappe.tests import IntegrationTestCase, timeout

EXTRA_TEST_RECORD_DEPENDENCIES = ["Contact", "Salutation"]


class TestContact(IntegrationTestCase):
	def test_check_default_email(self):
		emails = [
			{"email": "test1@example.com", "is_primary": 0},
			{"email": "test2@example.com", "is_primary": 0},
			{"email": "test3@example.com", "is_primary": 0},
			{"email": "test4@example.com", "is_primary": 1},
			{"email": "test5@example.com", "is_primary": 0},
		]
		contact = create_contact("Email", "Mr", emails=emails)

		self.assertEqual(contact.email_id, "test4@example.com")

	def test_contact_with_administrators_email_is_not_linked_to_it(self):
		admin_email = frappe.db.get_value("User", "Administrator", "email")
		contact = frappe.get_doc(
			doctype="Contact",
			first_name="_Test Admin Mail",
			email_ids=[{"email_id": admin_email, "is_primary": 1}],
		).insert()
		self.assertFalse(contact.user)

	def test_check_default_phone_and_mobile(self):
		phones = [
			{"phone": "+91 0000000010", "is_primary_phone": 0, "is_primary_mobile_no": 0},
			{"phone": "+91 0000000011", "is_primary_phone": 0, "is_primary_mobile_no": 0},
			{"phone": "+91 0000000012", "is_primary_phone": 1, "is_primary_mobile_no": 0},
			{"phone": "+91 0000000013", "is_primary_phone": 0, "is_primary_mobile_no": 1},
		]
		contact = create_contact("Phone", "Mr", phones=phones)

		self.assertEqual(contact.phone, "+91 0000000012")
		self.assertEqual(contact.mobile_no, "+91 0000000013")

	def test_attach_field_url_scheme_validation(self):
		with self.set_user("test@example.com"):
			contact = frappe.new_doc("Contact", first_name="_Test Contact", image="javascript:void(0)")
			self.assertRaises(frappe.ValidationError, contact.insert)

	def test_get_full_name(self):
		self.assertEqual(get_full_name(first="John"), "John")
		self.assertEqual(get_full_name(last="Doe"), "Doe")
		self.assertEqual(get_full_name(company="Doe Pvt Ltd"), "Doe Pvt Ltd")
		self.assertEqual(get_full_name(first="John", last="Doe"), "John Doe")
		self.assertEqual(get_full_name(first="John", middle="Jane"), "John Jane")
		self.assertEqual(get_full_name(first="John", last="Doe", company="Doe Pvt Ltd"), "John Doe")
		self.assertEqual(
			get_full_name(first="John", middle="Jane", last="Doe", company="Doe Pvt Ltd"),
			"John Jane Doe",
		)

	def test_address_query_accepts_native_list(self):
		from frappe.contacts.doctype.contact.contact import address_query

		# links as a native list of dicts instead of a JSON string (frappe.parse_json passthrough)
		result = address_query(links=[{"link_doctype": "User", "link_name": "Administrator"}])
		self.assertIsInstance(result, list)

	def test_contact_query_for_linked_contact(self):
		contact = create_contact("Contact Query Match", "Mr", save=False)
		contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		contact.insert()

		filters = {"link_doctype": "User", "link_name": "Administrator"}
		self.assertIsInstance(contact_query("Contact", "", "name", 0, 10, filters), list | tuple)

		results = contact_query("Contact", "Contact Query Match", "name", 0, 10, filters)
		self.assertEqual(results[0][0], contact.name)

	def test_contact_query_without_link_filters(self):
		contact = create_contact("Unlinked Contact Query", "Mr")

		results = contact_query("Contact", contact.name, "name", 0, 10, {})
		self.assertEqual(results, [])

	def test_contact_query_with_only_select_permission(self):
		contact = create_contact("Select Only Contact Query", "Mr", save=False)
		contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		contact.insert()

		role = frappe.new_doc("Role", role_name=frappe.generate_hash()).insert().name
		add_permission("Contact", role, 0, ptype="select")
		update_permission_property("Contact", role, 0, "read", 0, validate=False)
		# "All" grants owner-only read, which would lift the user above select
		update_permission_property("Contact", "All", 0, "read", 0, validate=False)
		user = frappe.get_doc(
			doctype="User",
			email=f"select-{frappe.generate_hash(length=8)}@example.com",
			first_name="Select Only",
			send_welcome_email=0,
			roles=[{"role": role}],
		).insert()

		filters = {"link_doctype": "User", "link_name": "Administrator"}
		with self.set_user(user.name):
			results = contact_query("Contact", contact.name, "name", 0, 10, filters)
		self.assertEqual(results[0][0], contact.name)

	def test_contact_query_ranks_company_name_matches(self):
		later_match = create_contact("A Company Contact", "Mr", save=False)
		later_match.company_name = "Supplier Company Match"
		later_match.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		later_match.insert()

		prefix_match = create_contact("Z Company Contact", "Mr", save=False)
		prefix_match.company_name = "Company Match Supplier"
		prefix_match.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		prefix_match.insert()

		results = contact_query(
			"Contact",
			"Company Match",
			"company_name",
			0,
			1,
			{"link_doctype": "User", "link_name": "Administrator"},
		)
		self.assertEqual(results[0][0], prefix_match.name)

	def test_contact_query_uses_best_name_match(self):
		full_name_match = create_contact("A Match Contact", "Mr", save=False)
		full_name_match.company_name = "Supplier Match"
		full_name_match.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		full_name_match.insert()

		company_name_match = create_contact("Z Supplier Match", "Mr", save=False)
		company_name_match.company_name = "Match Supplier"
		company_name_match.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		company_name_match.insert()

		results = contact_query(
			"Contact",
			"Match",
			"company_name",
			0,
			1,
			{"link_doctype": "User", "link_name": "Administrator"},
		)
		self.assertEqual(results[0][0], company_name_match.name)

	def test_contact_query_ranks_matches_regardless_of_case(self):
		later_match = create_contact("A Mixedcase Rank", "Mr", save=False)
		later_match.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		later_match.insert()

		prefix_match = create_contact("Mixedcase Rank", "Mr", save=False)
		prefix_match.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		prefix_match.insert()

		results = contact_query(
			"Contact",
			"mixedcase rank",
			"full_name",
			0,
			1,
			{"link_doctype": "User", "link_name": "Administrator"},
		)
		self.assertEqual(results[0][0], prefix_match.name)

	def test_get_contact_list(self):
		# First time from database
		results = get_contact_list("_Test Supplier")
		self.assertEqual(results[0].label, "test_contact@example.com")
		self.assertEqual(results[0].value, "test_contact@example.com")
		self.assertEqual(results[0].description, "_Test Contact For _Test Supplier")

		# Second time from cache
		results = get_contact_list("_Test Supplier")
		self.assertEqual(results[0].label, "test_contact@example.com")
		self.assertEqual(results[0].value, "test_contact@example.com")
		self.assertEqual(results[0].description, "_Test Contact For _Test Supplier")

	def test_get_recipient_avatars(self):
		suffix = frappe.generate_hash(length=8)
		with_photo = f"avatar-user-{suffix}@example.com"
		without_photo = f"avatar-nophoto-{suffix}@example.com"
		contact_only = f"avatar-contact-{suffix}@example.com"
		unknown = f"avatar-unknown-{suffix}@example.com"

		for email, image in ((with_photo, "/files/user.png"), (without_photo, None)):
			frappe.get_doc(
				doctype="User", email=email, first_name="Avatar", user_image=image, send_welcome_email=0
			).insert()

		for email, image in (
			(with_photo, "/files/contact-for-user.png"),
			(without_photo, "/files/contact-for-nophoto.png"),
			(contact_only, "/files/contact.png"),
		):
			contact = create_contact(
				"Avatar Contact", "Mr", emails=[{"email": email, "is_primary": 1}], save=False
			)
			contact.image = image
			contact.insert()

		def make_caller(can_read_contacts):
			role = frappe.new_doc("Role", role_name=frappe.generate_hash()).insert().name
			if can_read_contacts:
				add_permission("Contact", role, 0, ptype="read")
			return frappe.get_doc(
				doctype="User",
				email=f"caller-{frappe.generate_hash(length=8)}@example.com",
				first_name="Caller",
				send_welcome_email=0,
				roles=[{"role": role}],
			).insert()

		emails = frappe.as_json([with_photo.upper(), without_photo, contact_only, unknown])

		with self.set_user(make_caller(can_read_contacts=True).name):
			result = get_recipient_avatars(emails)

		# a user's own photo is never replaced by a contact's; contacts only fill the gaps
		self.assertEqual(result["user_info"][with_photo]["image"], "/files/user.png")
		self.assertEqual(
			result["contact_images"],
			{without_photo: "/files/contact-for-nophoto.png", contact_only: "/files/contact.png"},
		)
		self.assertNotIn(unknown, result["user_info"])

		# "All" grants owner-only read, which would still count as Contact access
		update_permission_property("Contact", "All", 0, "read", 0, validate=False)
		# @dokos: every desk user gets "Desk User", which dokos grants full Contact read
		update_permission_property("Contact", "Desk User", 0, "read", 0, validate=False)
		# desk sends a native list
		with self.set_user(make_caller(can_read_contacts=False).name):
			result = get_recipient_avatars(frappe.parse_json(emails))

		self.assertEqual(result["user_info"][with_photo]["image"], "/files/user.png")
		self.assertEqual(result["contact_images"], {})

	def test_only_one_primary_contact_per_link(self):
		first_contact = create_contact("First Primary Contact", "Mr", save=False)
		first_contact.is_primary_contact = 1
		first_contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		first_contact.insert()

		second_contact = create_contact("Second Primary Contact", "Mr", save=False)
		second_contact.is_primary_contact = 1
		second_contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		second_contact.insert()

		self.assertFalse(first_contact.reload().is_primary_contact)
		self.assertTrue(second_contact.is_primary_contact)

	def test_promoting_contact_clears_existing_primary_contact(self):
		first_contact = create_contact("Existing Primary Contact", "Mr", save=False)
		first_contact.is_primary_contact = 1
		first_contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		first_contact.insert()

		second_contact = create_contact("Promoted Primary Contact", "Mr", save=False)
		second_contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		second_contact.insert()
		second_contact.is_primary_contact = 1
		second_contact.save()

		self.assertFalse(first_contact.reload().is_primary_contact)
		self.assertTrue(second_contact.is_primary_contact)

	@skipIf(frappe.conf.db_type == "sqlite", "SQLite does not support row-level locks.")
	@timeout(5, "Primary Contact validation did not lock the linked party")
	def test_primary_contact_locks_linked_party(self):
		contact = create_contact("Locking Primary Contact", "Mr", save=False)
		contact.is_primary_contact = 1
		contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})

		with self.primary_connection():
			contact.insert()

			with self.secondary_connection():
				self.assertRaises(
					frappe.QueryTimeoutError,
					lambda: frappe.db.get_value("User", "Administrator", for_update=True, wait=False),
				)

	def test_primary_contact_fetches_existing_primaries_once(self):
		contact = create_contact("Multi-link Primary Contact", "Mr", save=False)
		contact.is_primary_contact = 1
		contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
		contact.append("links", {"link_doctype": "User", "link_name": "Guest"})

		with self.assertQueryCount(2):
			contact.validate_primary_contact()

	# @dokos: a disabled (former) contact is listed last, not suggested and never the default
	def test_disabled_contact(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "Disabled contact link"}).insert()
		filters = {"link_doctype": "ToDo", "link_name": todo.name}

		def make_contact(name, is_primary_contact=0):
			contact = create_contact(f"{name} {frappe.generate_hash(length=6)}", "Mr", save=False)
			contact.is_primary_contact = is_primary_contact
			contact.append("links", filters)
			return contact.insert()

		active = make_contact("Active Contact")
		former = make_contact("Former Contact", is_primary_contact=1)
		self.assertEqual(get_default_contact("ToDo", todo.name), former.name)

		former.disabled = 1
		former.save()
		self.assertFalse(former.is_primary_contact)
		self.assertEqual(get_default_contact("ToDo", todo.name), active.name)

		suggested = [row[0] for row in contact_query("Contact", "", "name", 0, 10, filters)]
		self.assertEqual(suggested, [active.name])

		listed = get_contact_display_list("ToDo", todo.name)
		self.assertEqual([contact.name for contact in listed], [active.name, former.name])
		self.assertTrue(listed[1].disabled)

		active.disabled = 1
		active.save()
		self.assertIsNone(get_default_contact("ToDo", todo.name))


def create_contact(name, salutation, emails=None, phones=None, save=True):
	doc = frappe.get_doc(
		{"doctype": "Contact", "first_name": name, "status": "Open", "salutation": salutation}
	)

	if emails:
		for d in emails:
			doc.add_email(d.get("email"), d.get("is_primary"))

	if phones:
		for d in phones:
			doc.add_phone(d.get("phone"), d.get("is_primary_phone"), d.get("is_primary_mobile_no"))

	if save:
		doc.flags.ignore_permissions = True
		doc.insert()

	return doc
