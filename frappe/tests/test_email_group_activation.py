# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


# @dokos
def _tag_refiner(candidates, context):
	for candidate in candidates:
		candidate["refined_by_hook"] = True
	return candidates


# @dokos
def _note_discovery(doctype, name):
	return frappe.get_all("Contact", filters={"first_name": "HookDiscovered"}, pluck="name")


# @dokos
class TestEmailGroupActivation(IntegrationTestCase):
	# @dokos
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")

	# @dokos
	def disable_lists(self):
		settings = frappe.get_single("Email Group Settings")
		settings.enabled = 0
		settings.save()
		self.addCleanup(self.enable_lists)

	# @dokos
	def enable_lists(self):
		settings = frappe.get_single("Email Group Settings")
		settings.enabled = 1
		settings.save()

	# @dokos
	def test_settings_enabled_by_default(self):
		self.assertTrue(frappe.get_single("Email Group Settings").enabled)

	# @dokos
	def test_disabled_settings_block_everything(self):
		from frappe.email.doctype.email_group.email_group_resolver import (
			check_doctype_eligibility,
			preview_candidates,
			resolve_candidates,
		)

		group = make_email_group(f"_Test Activation Off {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc({"doctype": "Contact", "first_name": "Off"}).insert()
		refs = [{"reference_doctype": "Contact", "reference_name": contact.name}]

		self.disable_lists()

		with self.assertRaises(frappe.ValidationError):
			resolve_candidates(refs, email_group=group.name)
		with self.assertRaises(frappe.ValidationError):
			preview_candidates(refs, group.name)
		self.assertEqual(check_doctype_eligibility("Contact"), {"eligible": False, "reason": "disabled"})

	# @dokos
	def test_custom_doctype_resolves_without_core_change(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test Activation Generic {frappe.generate_hash(length=8)}")
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"LD07 {frappe.generate_hash(length=8)}"}
		).insert()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Generic",
				"last_name": "LD07",
				"email_ids": [{"email_id": "generic.ld07@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Note", "link_name": target.name}],
			}
		).insert()

		result = resolve_candidates(
			[{"reference_doctype": "Note", "reference_name": target.name}],
			email_group=group.name,
		)

		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in result["results"]],
			[("generic.ld07@example.com", "admissible")],
		)
		self.assertEqual(result["results"][0]["contact"], contact.name)

	# @dokos
	def test_refiner_hook_adjusts_candidates(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		real_get_hooks = frappe.get_hooks

		def fake_get_hooks(hook, *args, **kwargs):
			if hook == "email_group_candidate_refiners":
				return ["frappe.tests.test_email_group_activation._tag_refiner"]
			return real_get_hooks(hook, *args, **kwargs)

		group = make_email_group(f"_Test Activation Refiner {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Refined",
				"last_name": "LD07",
				"email_ids": [{"email_id": "refined.ld07@example.com", "is_primary": 1}],
			}
		).insert()

		with patch("frappe.get_hooks", side_effect=fake_get_hooks):
			result = resolve_candidates(
				[{"reference_doctype": "Contact", "reference_name": contact.name}],
				email_group=group.name,
			)

		self.assertTrue(all(row.get("refined_by_hook") for row in result["results"]))

	# @dokos
	def test_discovery_hook_serves_unlinked_contacts(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		real_get_hooks = frappe.get_hooks

		def fake_get_hooks(hook, *args, **kwargs):
			if hook == "email_group_contact_discovery":
				return {"Note": ["frappe.tests.test_email_group_activation._note_discovery"]}
			return real_get_hooks(hook, *args, **kwargs)

		group = make_email_group(f"_Test Activation Discovery {frappe.generate_hash(length=8)}")
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"LD07 {frappe.generate_hash(length=8)}"}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "HookDiscovered",
				"last_name": "LD07",
				"email_ids": [{"email_id": "hooked.ld07@example.com", "is_primary": 1}],
			}
		).insert()

		with patch("frappe.get_hooks", side_effect=fake_get_hooks):
			result = resolve_candidates(
				[{"reference_doctype": "Note", "reference_name": target.name}],
				email_group=group.name,
			)

		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in result["results"]],
			[("hooked.ld07@example.com", "admissible")],
		)

	# @dokos
	def test_preview_requires_write_permission(self):
		from frappe.email.doctype.email_group.email_group_resolver import preview_candidates

		group = make_email_group(f"_Test Activation Perms {frappe.generate_hash(length=8)}")
		email = f"noperm.{frappe.generate_hash(length=6)}@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "NoPerm",
					"send_welcome_email": 0,
					"user_type": "Website User",
				}
			).insert()

		frappe.set_user(email)
		with self.assertRaises(frappe.PermissionError):
			preview_candidates([{"reference_doctype": "User", "reference_name": email}], group.name)

	# @dokos
	def test_check_eligibility_matrix(self):
		from frappe.email.doctype.email_group.email_group_resolver import check_doctype_eligibility

		self.assertEqual(check_doctype_eligibility("Contact"), {"eligible": True, "reason": None})
		self.assertEqual(check_doctype_eligibility("User"), {"eligible": True, "reason": None})
		self.assertEqual(
			check_doctype_eligibility("Missing Doctype"),
			{"eligible": False, "reason": "unknown_doctype"},
		)
		self.assertEqual(
			check_doctype_eligibility("Email Group Member Source"),
			{"eligible": False, "reason": "unsuitable_doctype"},
		)
		self.assertEqual(check_doctype_eligibility("Note"), {"eligible": False, "reason": "no_email_source"})

		group = make_email_group(f"_Test Activation Source {frappe.generate_hash(length=8)}")
		frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"source_doctype": "Note",
				"email_group": group.name,
				"contact_discovery": "Dynamic Link",
				"selection_mode": "Primary Contact",
				"responsible_user": "Administrator",
			}
		).insert()
		self.assertEqual(check_doctype_eligibility("Note"), {"eligible": True, "reason": None})

	# @dokos
	def test_linked_contacts_reveal_custom_doctype_action(self):
		from frappe.email.doctype.email_group.email_group_resolver import check_doctype_eligibility

		target = frappe.get_doc(
			{"doctype": "Role", "role_name": f"LD07 {frappe.generate_hash(length=8)}"}
		).insert()
		self.assertEqual(
			check_doctype_eligibility("Role", target.name),
			{"eligible": False, "reason": "no_email_source"},
		)

		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Linked",
				"last_name": "LD07",
				"email_ids": [{"email_id": "linked.ld07@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Role", "link_name": target.name}],
			}
		).insert()
		self.assertEqual(check_doctype_eligibility("Role", target.name), {"eligible": True, "reason": None})

	# @dokos
	def test_doctype_disable_hides_action_and_blocks_resolve(self):
		from frappe.email.doctype.email_group.email_group_resolver import (
			check_doctype_eligibility,
			resolve_candidates,
		)

		group = make_email_group(f"_Test Activation Disable {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Disabled",
				"last_name": "LD07",
				"email_ids": [{"email_id": "disabled.ld07@example.com", "is_primary": 1}],
			}
		).insert()
		ref = [{"reference_doctype": "Contact", "reference_name": contact.name}]

		self.assertEqual(check_doctype_eligibility("Contact"), {"eligible": True, "reason": None})

		settings = frappe.get_single("Email Group Settings")
		settings.append("disabled_doctypes", {"target_doctype": "Contact"})
		settings.save()
		self.addCleanup(self.clear_disabled_doctypes)

		self.assertEqual(
			check_doctype_eligibility("Contact"),
			{"eligible": False, "reason": "disabled_for_doctype"},
		)
		result = resolve_candidates(ref, email_group=group.name)
		self.assertEqual(
			[(row["status"], row["reason"]) for row in result["results"]],
			[("excluded", "doctype_disabled")],
		)

		self.clear_disabled_doctypes()
		self.assertEqual(check_doctype_eligibility("Contact"), {"eligible": True, "reason": None})
		result = resolve_candidates(ref, email_group=group.name)
		self.assertEqual(result["results"][0]["status"], "admissible")

	# @dokos
	def clear_disabled_doctypes(self):
		settings = frappe.get_single("Email Group Settings")
		settings.set("disabled_doctypes", [])
		settings.save()
