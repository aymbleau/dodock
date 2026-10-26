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
def _replace_note_refiner(candidates, context):
	kept = [c for c in candidates if c.get("reference_doctype") != "Note"]
	kept.append(
		{
			"email": "primary-from-app@example.com",
			"canonical_email": "primary-from-app@example.com",
			"reference_doctype": "Note",
			"reference_name": None,
			"contact": None,
			"user": None,
			"origin": "contact",
			"is_fallback": False,
			"status": "admissible",
			"reason": None,
			"member": None,
		}
	)
	return kept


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
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Generic",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "generic.mailing@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Note", "link_name": target.name}],
			}
		).insert()

		result = resolve_candidates(
			[{"reference_doctype": "Note", "reference_name": target.name}],
			email_group=group.name,
		)

		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in result["results"]],
			[("generic.mailing@example.com", "admissible")],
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
				"last_name": "Mailing",
				"email_ids": [{"email_id": "refined.mailing@example.com", "is_primary": 1}],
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
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "HookDiscovered",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "hooked.mailing@example.com", "is_primary": 1}],
			}
		).insert()

		with patch("frappe.get_hooks", side_effect=fake_get_hooks):
			result = resolve_candidates(
				[{"reference_doctype": "Note", "reference_name": target.name}],
				email_group=group.name,
			)

		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in result["results"]],
			[("hooked.mailing@example.com", "admissible")],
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
			{"doctype": "Role", "role_name": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		self.assertEqual(
			check_doctype_eligibility("Role", target.name),
			{"eligible": False, "reason": "no_email_source"},
		)

		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Linked",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "linked.mailing@example.com", "is_primary": 1}],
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
				"last_name": "Mailing",
				"email_ids": [{"email_id": "disabled.mailing@example.com", "is_primary": 1}],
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

	# @dokos
	def test_same_add_call_serves_contact_user_and_generic(self):
		from frappe.email.doctype.email_group.email_group_resolver import add_candidate_selection

		group = make_email_group(f"_Test Single Add {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Single",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "single.contact@example.com", "is_primary": 1}],
			}
		).insert()
		user_email = f"single.user.{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": user_email,
				"first_name": "Single",
				"send_welcome_email": 0,
			}
		).insert()
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "SingleLinked",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "single.linked@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Note", "link_name": target.name}],
			}
		).insert()

		result = add_candidate_selection(
			[
				{"reference_doctype": "Contact", "reference_name": contact.name},
				{"reference_doctype": "User", "reference_name": user_email},
				{"reference_doctype": "Note", "reference_name": target.name},
			],
			group.name,
			["single.contact@example.com", user_email, "single.linked@example.com"],
		)

		self.assertEqual(result["counts"], {"added": 3, "duplicate": 0, "excluded": 0, "error": 0})
		for email in ("single.contact@example.com", user_email, "single.linked@example.com"):
			member = frappe.db.get_value(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": email},
				("name", "membership_status"),
				as_dict=True,
			)
			self.assertEqual(member.membership_status, "Active")

	# @dokos
	def test_add_selection_rechecks_eligibility_at_execution(self):
		from frappe.email.doctype.email_group.email_group_resolver import (
			add_candidate_selection,
			preview_candidates,
		)
		from frappe.email.doctype.email_group.email_group_service import create_opposition

		group = make_email_group(f"_Test Stale Add {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Stale",
				"last_name": "Mailing",
				"email_ids": [
					{"email_id": "stale.ok@example.com", "is_primary": 1},
				],
			}
		).insert()
		preview = preview_candidates(
			[{"reference_doctype": "Contact", "reference_name": contact.name}], group.name
		)
		self.assertEqual(preview["results"][0]["status"], "admissible")

		create_opposition("stale.ok@example.com", scope="List", email_group=group.name)
		result = add_candidate_selection(
			[{"reference_doctype": "Contact", "reference_name": contact.name}],
			group.name,
			["stale.ok@example.com", "never.resolved@example.com", "not-an-email"],
		)

		by_email = {row["email"]: row for row in result["results"]}
		self.assertEqual(by_email["stale.ok@example.com"]["status"], "excluded")
		self.assertEqual(by_email["never.resolved@example.com"]["status"], "error")
		self.assertEqual(by_email["never.resolved@example.com"]["reason"], "not_resolved")
		self.assertEqual(by_email["not-an-email"]["status"], "error")
		self.assertFalse(
			frappe.db.exists(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": "stale.ok@example.com"},
			)
		)

	# @dokos
	def test_add_selection_without_rights_is_refused(self):
		from frappe.email.doctype.email_group.email_group_resolver import add_candidate_selection

		group = make_email_group(f"_Test Add Refused {frappe.generate_hash(length=8)}")
		email = f"refused.{frappe.generate_hash(length=6)}@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Refused",
					"send_welcome_email": 0,
					"user_type": "Website User",
				}
			).insert()

		frappe.set_user(email)
		with self.assertRaises(frappe.PermissionError):
			add_candidate_selection(
				[{"reference_doctype": "User", "reference_name": email}],
				group.name,
				[email],
			)

	# @dokos
	def test_refiner_replaces_doctype_behavior(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		real_get_hooks = frappe.get_hooks

		def fake_get_hooks(hook, *args, **kwargs):
			if hook == "email_group_candidate_refiners":
				return ["frappe.tests.test_email_group_activation._replace_note_refiner"]
			return real_get_hooks(hook, *args, **kwargs)

		group = make_email_group(f"_Test Replace {frappe.generate_hash(length=8)}")
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Replaced",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "replaced.mailing@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Note", "link_name": target.name}],
			}
		).insert()

		with patch("frappe.get_hooks", side_effect=fake_get_hooks):
			result = resolve_candidates(
				[{"reference_doctype": "Note", "reference_name": target.name}],
				email_group=group.name,
			)

		emails = [row.get("canonical_email") for row in result["results"]]
		self.assertEqual(emails, ["primary-from-app@example.com"])

	# @dokos
	def test_resolver_defaults_hold_without_hooks(self):
		from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates

		group = make_email_group(f"_Test No Hooks {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Default",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "default.mailing@example.com", "is_primary": 1}],
			}
		).insert()

		with patch("frappe.get_hooks", return_value=[]):
			result = resolve_candidates(
				[{"reference_doctype": "Contact", "reference_name": contact.name}],
				email_group=group.name,
			)

		self.assertEqual(
			[(row["canonical_email"], row["status"]) for row in result["results"]],
			[("default.mailing@example.com", "admissible")],
		)

	# @dokos
	def test_double_submit_creates_no_duplicate(self):
		from frappe.email.doctype.email_group.email_group_resolver import add_candidate_selection

		group = make_email_group(f"_Test Double Submit {frappe.generate_hash(length=8)}")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Double",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "double.mailing@example.com", "is_primary": 1}],
			}
		).insert()
		refs = [{"reference_doctype": "Contact", "reference_name": contact.name}]

		first = add_candidate_selection(refs, group.name, ["double.mailing@example.com"])
		second = add_candidate_selection(refs, group.name, ["double.mailing@example.com"])

		self.assertEqual(first["counts"]["added"], 1)
		self.assertEqual(second["counts"]["added"], 0)
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), 1)

	# @dokos
	def membership_reader(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"membership.reader.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Membership Reader",
				"send_welcome_email": 0,
				"roles": [{"role": "Desk User"}, {"role": "Newsletter Manager"}],
			}
		).insert()
		frappe.set_user(user.name)
		return user.name

	# @dokos
	def test_memberships_report_counts_and_nature(self):
		from frappe.email.doctype.email_group.email_group_resolver import get_document_memberships
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		first_group = make_email_group(f"_Test Card One {frappe.generate_hash(length=8)}")
		second_group = make_email_group(f"_Test Card Two {frappe.generate_hash(length=8)}")
		self.membership_reader()
		target = frappe.get_doc(
			{"doctype": "Note", "title": f"Mailing {frappe.generate_hash(length=8)}"}
		).insert()
		for first_name, email in (("CardOne", "card.one@example.com"), ("CardTwo", "card.two@example.com")):
			frappe.get_doc(
				{
					"doctype": "Contact",
					"first_name": first_name,
					"last_name": "Mailing",
					"email_ids": [{"email_id": email, "is_primary": 1}],
					"links": [{"link_doctype": "Note", "link_name": target.name}],
				}
			).insert()
		add_members(first_group.name, ["card.one@example.com", "card.two@example.com"])
		add_members(second_group.name, ["card.one@example.com"])

		result = get_document_memberships("Note", target.name)

		self.assertEqual(sorted(result["emails"]), ["card.one@example.com", "card.two@example.com"])
		by_group = {row["email_group"]: row for row in result["lists"]}
		self.assertEqual(by_group[first_group.name]["active_count"], 2)
		self.assertEqual(by_group[second_group.name]["active_count"], 1)
		self.assertEqual(by_group[first_group.name]["type"], first_group.email_group_type)
		create_opposition("card.one@example.com", scope="List", email_group=first_group.name)
		updated = get_document_memberships("Note", target.name)
		by_group = {row["email_group"]: row for row in updated["lists"]}
		self.assertEqual(by_group[first_group.name]["active_count"], 1)
		self.assertEqual(by_group[second_group.name]["active_count"], 1)

	# @dokos
	def test_memberships_show_contact_status(self):
		from frappe.email.doctype.email_group.email_group_resolver import get_document_memberships
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		group = make_email_group(f"_Test Card Status {frappe.generate_hash(length=8)}")
		other_group = make_email_group(f"_Test Card Other {frappe.generate_hash(length=8)}")
		self.membership_reader()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "CardStatus",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "card.status@example.com", "is_primary": 1}],
			}
		).insert()
		add_members(group.name, ["card.status@example.com"])
		add_members(other_group.name, ["card.status@example.com"])
		create_opposition("card.status@example.com", scope="List", email_group=other_group.name)

		result = get_document_memberships("Contact", contact.name)
		by_group = {row["email_group"]: row for row in result["lists"]}

		self.assertEqual(by_group[group.name]["active_count"], 1)
		self.assertTrue(by_group[group.name]["can_read"])
		self.assertTrue(by_group[group.name]["can_write"])
		active_entry = by_group[group.name]["entries"][0]
		self.assertEqual((active_entry["status"], active_entry["unsubscribed"]), ("Active", False))
		self.assertEqual(by_group[other_group.name]["entries"][0]["unsubscribed"], True)
		self.assertEqual(by_group[other_group.name]["active_count"], 0)

	# @dokos
	def test_memberships_include_secondary_addresses_after_primary_changes(self):
		from frappe.email.doctype.email_group.email_group_resolver import (
			get_document_memberships,
			preview_candidates,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"_Test Multiple Addresses {frappe.generate_hash(length=8)}")
		self.membership_reader()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Multiple Addresses",
				"email_ids": [
					{"email_id": "primary.membership@example.com", "is_primary": 1},
					{"email_id": "SECONDARY.membership@example.com"},
				],
			}
		).insert()
		add_members(group.name, ["SECONDARY.membership@example.com"])
		result = get_document_memberships("Contact", contact.name)
		self.assertEqual(
			result["emails"], ["primary.membership@example.com", "secondary.membership@example.com"]
		)
		self.assertEqual(result["lists"][0]["email_group"], group.name)
		self.assertEqual(result["lists"][0]["active_count"], 1)
		self.assertEqual(
			len(frappe.get_list("Email Group Member", filters={"canonical_email": ["in", result["emails"]]})),
			1,
		)
		preview = preview_candidates(
			[{"reference_doctype": "Contact", "reference_name": contact.name}], group.name
		)
		self.assertEqual(
			[row["canonical_email"] for row in preview["results"]], ["primary.membership@example.com"]
		)
		contact.email_ids[0].is_primary = 0
		contact.email_ids[1].is_primary = 1
		contact.save()
		self.assertEqual(get_document_memberships("Contact", contact.name), result)

	# @dokos
	def test_memberships_respect_permissions(self):
		from frappe.email.doctype.email_group.email_group_resolver import get_document_memberships
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"_Test Card Perms {frappe.generate_hash(length=8)}")
		hidden_group = make_email_group(f"_Test Hidden Card {frappe.generate_hash(length=8)}")
		reader_email = self.membership_reader()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "CardPerms",
				"last_name": "Mailing",
				"email_ids": [{"email_id": "card.perms@example.com", "is_primary": 1}],
			}
		).insert()
		add_members(group.name, ["card.perms@example.com"])
		add_members(hidden_group.name, ["card.perms@example.com"])
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": reader_email,
				"allow": "Email Group",
				"for_value": group.name,
				"apply_to_all_doctypes": 1,
			}
		).insert()
		stranger_email = f"card.stranger.{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": stranger_email,
				"first_name": "Stranger",
				"send_welcome_email": 0,
				"user_type": "Website User",
			}
		).insert()

		frappe.set_user(reader_email)
		reader_result = get_document_memberships("Contact", contact.name)
		self.assertEqual([row["email_group"] for row in reader_result["lists"]], [group.name])
		self.assertEqual(reader_result["lists"][0]["active_count"], 1)
		self.assertEqual(
			frappe.get_list(
				"Email Group Member", filters={"email": "card.perms@example.com"}, pluck="email_group"
			),
			[group.name],
		)

		frappe.set_user(stranger_email)
		with self.assertRaises(frappe.PermissionError):
			get_document_memberships("Contact", contact.name)

		frappe.set_user("Administrator")
		admin_result = get_document_memberships("Contact", contact.name)
		self.assertEqual(admin_result["emails"], ["card.perms@example.com"])
		self.assertCountEqual(
			[row["email_group"] for row in admin_result["lists"]], [group.name, hidden_group.name]
		)

	# @dokos
	def test_member_sees_only_own_contact_memberships_in_desk_panel(self):
		from frappe.email.doctype.email_group.email_group_resolver import get_document_memberships
		from frappe.email.doctype.email_group.email_group_service import add_members

		user_email = f"desk.member.{frappe.generate_hash(length=8)}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": user_email,
				"first_name": "Desk Member",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles("Desk User")
		contact_email = f"desk.contact.{frappe.generate_hash(length=8)}@example.com"
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Desk Member Contact",
				"user": user.name,
				"email_ids": [{"email_id": contact_email, "is_primary": 1}],
			}
		).insert(ignore_permissions=True)
		group = make_email_group(f"_Test Desk Membership {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{"doctype": "Email Group Member", "email_group": group.name, "email": contact_email}
		).insert()
		add_members(group.name, [f"stranger.{frappe.generate_hash(length=8)}@example.com"])

		with self.set_user(user.name):
			result = get_document_memberships("Contact", contact.name)

		self.assertEqual(result["emails"], [contact_email])
		self.assertEqual(len(result["lists"]), 1)
		self.assertEqual(result["lists"][0]["email_group"], group.name)
		self.assertEqual(result["lists"][0]["entries"][0]["member"], member.name)
		self.assertFalse(result["lists"][0]["can_read"])
		self.assertFalse(result["lists"][0]["can_write"])
