# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group import email_group_service
from frappe.email.doctype.email_group.email_group_service import (
	add_members,
	create_opposition,
	deactivate_origin,
	get_eligibility,
	revoke_opposition,
	synchronize_members,
	unsubscribe_email_from_commercial_groups,
)
from frappe.email.doctype.email_group.test_utils import make_contact, make_email_group
from frappe.tests import IntegrationTestCase
from frappe.utils.password import decrypt


# @dokos
class TestEmailGroupService(IntegrationTestCase):
	MANAGER = "newsletter-manager@example.com"
	UNAUTHORIZED_USER = "unauthorized-user@example.com"

	# @dokos
	def test_duplicate_first_origin_does_not_discard_other_origins(self):
		group = make_email_group(f"_Test Multiple Origins {frappe.generate_hash(length=8)}")
		email = f"origins.{frappe.generate_hash(length=8)}@example.com"
		member_name = add_members(group.name, [email])["results"][0]["member"]
		origins = [
			{"origin_type": "Manual"},
			{"origin_type": "Manual", "reference_doctype": "Email Group", "reference_name": group.name},
		]
		result = add_members(group.name, [{"email": email, "origins": origins}])
		self.assertEqual(result["results"][0]["status"], "duplicate")
		member = frappe.get_doc("Email Group Member", member_name)
		self.assertEqual(len(member.sources), 2)
		self.assertEqual({source.reference_name for source in member.sources}, {None, group.name})
		create_opposition(email, scope="List", email_group=group.name)
		result = add_members(group.name, [{"email": email, "origins": origins}])
		self.assertEqual(result["results"][0]["status"], "excluded")
		self.assertEqual(len(frappe.get_doc("Email Group Member", member_name).sources), 2)

	# @dokos
	def test_manual_and_filtered_origins_for_same_document_are_distinct(self):
		group = make_email_group(f"_Test Filter Origins {frappe.generate_hash(length=8)}")
		email = f"filter.origins.{frappe.generate_hash(length=8)}@example.com"
		manual = {"origin_type": "Manual", "reference_doctype": "Email Group", "reference_name": group.name}
		filtered = {**manual, "filter_snapshot": frappe.as_json([["name", "=", group.name]])}
		member_name = add_members(group.name, [{"email": email, "origins": [manual, filtered]}])["results"][0]["member"]
		member = frappe.get_doc("Email Group Member", member_name)
		self.assertEqual(len(member.sources), 2)
		self.assertEqual(len({source.origin_key for source in member.sources}), 2)
		self.assertEqual(sum(bool(source.filter_snapshot) for source in member.sources), 1)

	# @dokos
	def test_existing_filter_origin_with_old_key_remains_idempotent(self):
		group = make_email_group(f"_Test Filter Old Key {frappe.generate_hash(length=8)}")
		email = f"old.filter.{frappe.generate_hash(length=8)}@example.com"
		origin = {
			"origin_type": "Manual", "reference_doctype": "Email Group", "reference_name": group.name,
			"filter_snapshot": frappe.as_json([["name", "=", group.name]]),
		}
		member_name = add_members(group.name, [email], origin=origin)["results"][0]["member"]
		member = frappe.get_doc("Email Group Member", member_name)
		member.sources[0].db_set("origin_key", f"manual||Email Group|{group.name}")
		self.assertEqual(add_members(group.name, [email], origin=origin)["results"][0]["status"], "duplicate")
		self.assertEqual(len(frappe.get_doc("Email Group Member", member_name).sources), 1)

	# @dokos
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		manager = self.make_newsletter_manager()
		self.MANAGER = manager.name
		self.make_user(self.UNAUTHORIZED_USER, user_type="Website User")

	# @dokos
	def test_add_results_and_permissions(self):
		group = make_email_group(f"_Test Service Add {frappe.generate_hash(length=8)}")

		frappe.set_user(self.UNAUTHORIZED_USER)
		with self.assertRaises(frappe.PermissionError):
			add_members(group.name, ["forbidden@example.com"])

		frappe.set_user(self.MANAGER)
		result = add_members(group.name, ["member@example.com", "invalid address"])
		self.assertEqual(result["counts"], {"added": 1, "duplicate": 0, "excluded": 0, "error": 1})

		duplicate = add_members(group.name, [" MEMBER@example.com "])
		self.assertEqual(duplicate["results"][0]["status"], "duplicate")
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), 1)

	# @dokos
	def test_concurrent_insert_returns_duplicate(self):
		group = make_email_group(f"_Test Service Concurrent {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		member_name = add_members(group.name, ["concurrent@example.com"])["results"][0]["member"]
		member = frappe.get_doc("Email Group Member", member_name)

		with patch.object(email_group_service, "get_member", side_effect=[None, member]):
			result = add_members(group.name, ["CONCURRENT@example.com"])["results"][0]

		self.assertEqual(result["status"], "duplicate")
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), 1)

	# @dokos
	def test_deactivation_preserves_member_and_allows_reactivation(self):
		group = make_email_group(f"_Test Service Reactivate {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		added = add_members(group.name, ["reactivate@example.com"])["results"][0]

		removed = deactivate_origin(group.name, member_name=added["member"])
		self.assertTrue(removed["changed"])
		self.assertEqual(removed["membership_status"], "Inactive")
		self.assertTrue(frappe.db.exists("Email Group Member", added["member"]))

		# @dokos
		opposition = create_opposition(
			"reactivate@example.com", scope="List", email_group=group.name, source="Manual"
		)
		excluded = add_members(group.name, ["reactivate@example.com"])["results"][0]
		self.assertEqual((excluded["status"], excluded["reason"]), ("excluded", "email_group"))
		revoke_opposition(opposition.name, "Explicit subscription")
		self.assertEqual(
			frappe.db.get_value("Email Group Member", added["member"], "membership_status"),
			"Inactive",
		)

		reactivated = add_members(group.name, ["reactivate@example.com"])["results"][0]
		self.assertEqual(reactivated["status"], "added")
		self.assertTrue(reactivated["reactivated"])

	# @dokos
	def test_execution_rechecks_opposition_after_preview(self):
		group = make_email_group(f"_Test Service Stale Preview {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		preview = get_eligibility(group.name, "stale.preview@example.com", require_active_membership=False)
		self.assertTrue(preview["eligible"])

		opposition = create_opposition(
			"stale.preview@example.com", scope="List", email_group=group.name, source="Manual"
		)
		result = add_members(group.name, ["stale.preview@example.com"])["results"][0]
		self.assertEqual(result["status"], "excluded")
		self.assertEqual(result["reason"], "email_group")

		revoke_opposition(opposition.name, "Explicit subscription")
		self.assertFalse(
			frappe.db.exists(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": "stale.preview@example.com"},
			)
		)
		result = add_members(group.name, ["stale.preview@example.com"])["results"][0]
		self.assertEqual(result["status"], "added")

	# @dokos
	def test_revoking_opposition_keeps_members_unsubscribed_until_manual_add(self):
		group = make_email_group(f"_Test Service Revoked Opposition {frappe.generate_hash(length=8)}")
		email = f"revoked.opposition.{frappe.generate_hash(length=8)}@example.com"
		frappe.set_user(self.MANAGER)
		member_name = add_members(group.name, [email])["results"][0]["member"]
		opposition = create_opposition(email, scope="List", email_group=group.name)

		revoke_opposition(opposition.name, "Withdrawal revoked")
		self.assertEqual(frappe.db.get_value("Email Group Member", member_name, "unsubscribed"), 1)
		self.assertEqual(frappe.db.get_value("Email Group Member", member_name, "membership_status"), "Inactive")
		self.assertEqual(frappe.db.get_value("Email Group", group.name, "total_subscribers"), 0)
		self.assertEqual(
			get_eligibility(group.name, email, require_active_membership=False)["reason"],
			"legacy_unsubscribe",
		)

		sync_result = synchronize_members(
			group.name,
			[{"email": email, "reference_name": self.MANAGER}],
			origin_type="Dynamic",
			reference_doctype="User",
		)
		self.assertEqual(
			(sync_result["results"][0]["status"], sync_result["results"][0]["reason"]),
			("excluded", "legacy_unsubscribe"),
		)

		manual_result = add_members(group.name, [email])["results"][0]
		self.assertEqual(manual_result["status"], "added")
		self.assertFalse(manual_result["already_active"])
		self.assertTrue(manual_result["reactivated"])
		self.assertFalse(frappe.db.get_value("Email Group Member", member_name, "unsubscribed"))
		self.assertEqual(frappe.db.get_value("Email Group Member", member_name, "membership_status"), "Active")
		self.assertEqual(frappe.db.get_value("Email Group", group.name, "total_subscribers"), 1)
		self.assertTrue(get_eligibility(group.name, email, require_active_membership=False)["eligible"])

	# @dokos
	def test_opposition_events_are_distinct_and_idempotent(self):
		group = make_email_group(f"_Test Service Opposition Events {frappe.generate_hash(length=8)}")
		email = f"opposition.events.{frappe.generate_hash(length=8)}@example.com"
		frappe.set_user(self.MANAGER)
		member_name = add_members(group.name, [email])["results"][0]["member"]

		opposition = create_opposition(email, scope="List", email_group=group.name, reason="Requested")
		member = frappe.get_doc("Email Group Member", member_name)
		self.assertEqual(
			[event.event_type for event in member.events], ["Subscribed", "Commercial Opposition"]
		)
		self.assertEqual(member.events[-1].reference_name, opposition.name)

		create_opposition(email, scope="List", email_group=group.name, reason="Repeated")
		member.reload()
		self.assertEqual(len(member.events), 2)

		revoke_opposition(opposition.name, "Consent received")
		member.reload()
		self.assertEqual(
			[event.event_type for event in member.events],
			["Subscribed", "Commercial Opposition", "Opposition Revoked"],
		)

	# @dokos
	def test_manual_add_after_revocation_respects_other_active_blocks(self):
		group = make_email_group(f"_Test Service Revoked Opposition Blocks {frappe.generate_hash(length=8)}")
		frappe.set_user(self.MANAGER)
		blocked_by_type = f"revoked.type.{frappe.generate_hash(length=8)}@example.com"
		member_name = add_members(group.name, [blocked_by_type])["results"][0]["member"]
		list_opposition = create_opposition(blocked_by_type, scope="List", email_group=group.name)
		create_opposition(blocked_by_type, scope="Type", email_group_type="Marketing")
		revoke_opposition(list_opposition.name, "Withdrawal revoked")
		result = add_members(group.name, [blocked_by_type])["results"][0]
		self.assertEqual((result["status"], result["reason"]), ("excluded", "email_group_type"))
		self.assertTrue(frappe.db.get_value("Email Group Member", member_name, "unsubscribed"))

		globally_blocked = f"revoked.global.{frappe.generate_hash(length=8)}@example.com"
		global_member_name = add_members(group.name, [globally_blocked])["results"][0]["member"]
		global_opposition = create_opposition(globally_blocked, scope="List", email_group=group.name)
		revoke_opposition(global_opposition.name, "Withdrawal revoked")
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": globally_blocked,
				"global_unsubscribe": 1,
			}
		).insert()
		frappe.set_user(self.MANAGER)
		result = add_members(group.name, [globally_blocked])["results"][0]
		self.assertEqual((result["status"], result["reason"]), ("excluded", "global_email_unsubscribe"))
		self.assertTrue(frappe.db.get_value("Email Group Member", global_member_name, "unsubscribed"))

	# @dokos
	def test_all_opposition_scopes_and_global_legacy_block(self):
		group = make_email_group(f"_Test Service Exclusions {frappe.generate_hash(length=8)}")
		cases = (
			("list.block@example.com", {"scope": "List", "email_group": group.name}, "email_group"),
			(
				"type.block@example.com",
				{"scope": "Type", "email_group_type": group.email_group_type},
				"email_group_type",
			),
			("all.block@example.com", {"scope": "All Email Groups"}, "all_email_groups"),
		)
		# @dokos
		for email, target, _reason in cases:
			frappe.get_doc(
				{
					"doctype": "Email Group Unsubscribe",
					"email": email,
					"status": "Active",
					"source": "Manual",
					**target,
				}
			).insert()

		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": "global.block@example.com",
				"global_unsubscribe": 1,
			}
		).insert()

		frappe.set_user(self.MANAGER)
		for email, _, reason in cases:
			result = add_members(group.name, [email])["results"][0]
			self.assertEqual((result["status"], result["reason"]), ("excluded", reason))
		global_result = add_members(group.name, ["GLOBAL.BLOCK@example.com"])["results"][0]
		self.assertEqual(
			(global_result["status"], global_result["reason"]),
			("excluded", "global_email_unsubscribe"),
		)

	# @dokos
	def test_synchronization_preserves_manual_origin_and_failed_run(self):
		group = make_email_group(f"_Test Service Sync {frappe.generate_hash(length=8)}")
		manual_email = "manual.source@example.com"

		legacy_only = add_members(group.name, ["legacy.only@example.com"])["results"][0]
		legacy_member_name = legacy_only["member"]
		manual_member = add_members(group.name, [manual_email])["results"][0]["member"]
		frappe.db.sql(
			"""
			update `tabEmail Group Member Source`
			set origin_type = 'Legacy', reference_doctype = 'User', reference_name = %s,
				origin_key = %s
			where parent = %s and origin_type = 'Manual'
			""",
			(self.MANAGER, f"legacy||User|{self.MANAGER}", legacy_member_name),
		)

		frappe.set_user(self.MANAGER)
		with self.assertRaises(frappe.PermissionError):
			synchronize_members(
				group.name,
				[{"email": manual_email, "reference_name": "Administrator"}],
				origin_type="Legacy",
				reference_doctype="User",
			)

		frappe.set_user("Administrator")
		legacy_only = frappe.get_doc("Email Group Member", legacy_member_name)
		self.assertEqual(legacy_only.membership_status, "Active")

		synchronize_members(group.name, [], origin_type="Legacy", reference_doctype="User")
		legacy_only.reload()
		manual_member_doc = frappe.get_doc(
			"Email Group Member",
			manual_member,
		)
		self.assertEqual(legacy_only.membership_status, "Inactive")
		self.assertEqual(manual_member_doc.membership_status, "Active")
		self.assertFalse(
			any(source.origin_type == "Legacy" and source.active for source in manual_member_doc.sources)
		)

		# @dokos
		failed = synchronize_members(
			group.name,
			[
				{"email": "rolled.back@example.com", "reference_name": "Administrator"},
				{"email": "invalid address", "reference_name": self.MANAGER},
			],
			origin_type="Legacy",
			reference_doctype="User",
		)
		self.assertEqual(failed["counts"]["error"], 2)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Member",
				{"email_group": group.name, "canonical_email": "rolled.back@example.com"},
			)
		)

	# @dokos
	def test_new_python_blocks_keep_dokos_markers(self):
		root = Path(frappe.get_app_path("frappe"))
		expected = {
			root / "email/doctype/email_group/email_group_service.py": (
				"add_members",
				"deactivate_origin",
				"synchronize_members",
				"create_opposition",
				"get_eligibility",
			),
			root / "patches/dokos/v5_0/migrate_legacy_email_groups.py": (
				"execute",
				"migrate_legacy_members",
				"ensure_list_opposition",
			),
		}
		for path, names in expected.items():
			source = path.read_text()
			for name in names:
				self.assertRegex(source, rf"# @dokos\s+def {re.escape(name)}\b")

	# @dokos
	def make_user(self, email, *, roles=None, user_type="System User"):
		if frappe.db.exists("User", email):
			return frappe.get_doc("User", email)
		return frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Email Group",
				"send_welcome_email": 0,
				"user_type": user_type,
				"roles": [{"role": role} for role in roles or []],
			}
		).insert()

	# @dokos
	def make_newsletter_manager(self):
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"newsletter.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Newsletter Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		return manager

	# @dokos
	def test_email_type_withdrawal_covers_marketing_memberships_and_blocks_sync(self):
		suffix = frappe.generate_hash(length=8)
		first_email = f"email.first.{suffix}@example.com"
		second_email = f"email.second.{suffix}@example.com"
		first_group = make_email_group(f"Email Withdrawal First {suffix}")
		second_group = make_email_group(f"Email Withdrawal Second {suffix}")
		service_group = make_email_group(f"Email Withdrawal Service {suffix}")
		service_group.email_group_type = "Service"
		service_group.save()
		first_member = add_members(first_group.name, [first_email, second_email])["results"]
		add_members(second_group.name, [first_email])
		add_members(service_group.name, [first_email])
		frappe.db.set_value("Email Group Member", first_member[1]["member"], "membership_status", "Inactive")
		manager = self.make_newsletter_manager()

		with self.set_user(manager.name):
			for email in (first_email, second_email):
				self.assertEqual(
					unsubscribe_email_from_commercial_groups(email), {"created": 1, "existing": 0}
				)
				self.assertEqual(
					unsubscribe_email_from_commercial_groups(email), {"created": 0, "existing": 1}
				)
			sync_result = synchronize_members(
				first_group.name,
				[{"email": first_email, "reference_name": manager.name}],
				origin_type="Dynamic",
				reference_doctype="User",
			)

		self.assertEqual(sync_result["results"][0]["status"], "excluded")
		self.assertTrue(
			frappe.db.get_value(
				"Email Group Member",
				{"email_group": first_group.name, "canonical_email": first_email},
				"unsubscribed",
			)
		)
		self.assertTrue(get_eligibility(service_group.name, first_email)["eligible"])
		self.assertFalse(
			frappe.db.exists("Email Unsubscribe", {"email": first_email, "global_unsubscribe": 1})
		)
		self.assertEqual(
			frappe.db.count(
				"Email Group Unsubscribe",
				{
					"canonical_email": ["in", [first_email, second_email]],
					"scope": "Type",
					"email_group_type": "Marketing",
					"status": "Active",
				},
			),
			2,
		)

	# @dokos
	def test_email_withdrawal_targets_only_the_selected_marketing_list(self):
		suffix = frappe.generate_hash(length=8)
		first_email = f"email.target.first.{suffix}@example.com"
		second_email = f"email.target.second.{suffix}@example.com"
		target_group = make_email_group(f"Email Target {suffix}")
		other_group = make_email_group(f"Email Other {suffix}")
		service_group = make_email_group(f"Email Target Service {suffix}")
		service_group.email_group_type = "Service"
		service_group.save()
		target_members = add_members(target_group.name, [first_email, second_email])["results"]
		add_members(other_group.name, [first_email])
		add_members(service_group.name, [first_email])
		frappe.db.set_value(
			"Email Group Member", target_members[1]["member"], "membership_status", "Inactive"
		)
		manager = self.make_newsletter_manager()

		with self.set_user(manager.name):
			for email in (first_email, second_email):
				self.assertEqual(
					unsubscribe_email_from_commercial_groups(email, target_group.name),
					{"created": 1, "existing": 0},
				)
				self.assertEqual(
					unsubscribe_email_from_commercial_groups(email, target_group.name),
					{"created": 0, "existing": 1},
				)

		self.assertEqual(
			frappe.db.count(
				"Email Group Unsubscribe",
				{"email_group": target_group.name, "scope": "List", "status": "Active"},
			),
			2,
		)
		self.assertTrue(get_eligibility(other_group.name, first_email)["eligible"])
		self.assertTrue(get_eligibility(service_group.name, first_email)["eligible"])
		self.assertEqual(
			frappe.db.count(
				"Email Group Unsubscribe",
				{
					"canonical_email": ["in", [first_email, second_email]],
					"scope": "Type",
					"email_group_type": "Marketing",
					"status": "Active",
				},
			),
			0,
		)

	# @dokos
	def test_email_type_withdrawal_checks_all_group_permissions_before_writing(self):
		suffix = frappe.generate_hash(length=8)
		email = f"email.permission.{suffix}@example.com"
		first_group = make_email_group(f"Email Permission First {suffix}")
		make_email_group(f"Email Permission Second {suffix}")
		manager = self.make_newsletter_manager()
		frappe.permissions.clear_user_permissions_for_doctype("Email Group", manager.name)
		frappe.permissions.add_user_permission("Email Group", first_group.name, manager.name)

		with self.set_user(manager.name), self.assertRaises(frappe.PermissionError):
			unsubscribe_email_from_commercial_groups(email)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": email,
					"scope": "Type",
					"email_group_type": "Marketing",
				},
			)
		)

	# @dokos
	def test_email_withdrawal_blocks_future_marketing_membership(self):
		suffix = frappe.generate_hash(length=8)
		email = f"email.future.{suffix}@example.com"
		group = make_email_group(f"Email Future Marketing {suffix}")
		manager = self.make_newsletter_manager()

		with self.set_user(manager.name):
			self.assertEqual(unsubscribe_email_from_commercial_groups(email), {"created": 1, "existing": 0})
			self.assertEqual(unsubscribe_email_from_commercial_groups(email), {"created": 0, "existing": 1})
			result = add_members(group.name, [email])

		self.assertEqual(result["results"][0]["status"], "excluded")
		self.assertEqual(result["results"][0]["reason"], "email_group_type")

	# @dokos
	def test_email_withdrawal_requires_write_permission_for_selected_list(self):
		suffix = frappe.generate_hash(length=8)
		email = f"email.denied.{suffix}@example.com"
		group = make_email_group(f"Email Withdrawal Permission {suffix}")

		with self.set_user(self.UNAUTHORIZED_USER), self.assertRaises(frappe.PermissionError):
			unsubscribe_email_from_commercial_groups(email, group.name)

		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"canonical_email": email, "scope": "List", "email_group": group.name},
			)
		)

	# @dokos
	def test_member_unsubscribe_link_is_limited_to_own_marketing_memberships(self):
		from urllib.parse import parse_qs, urlparse

		from frappe.email.doctype.email_group.email_group_service import (
			get_my_email_group_unsubscribe_url,
		)

		user_email = f"self.service.{frappe.generate_hash(length=8)}@example.com"
		user = self.make_user(user_email, roles=["Desk User"])
		contact_email = f"self.service.contact.{frappe.generate_hash(length=8)}@example.com"
		contact = make_contact("Self Service Membership", user=user.name, email=contact_email)
		group = make_email_group(f"Self Service {frappe.generate_hash(length=8)}")
		member = add_members(group.name, [contact_email])["results"][0]
		other_group = make_email_group(f"Self Service Other {frappe.generate_hash(length=8)}")
		add_members(other_group.name, [f"other.{frappe.generate_hash(length=8)}@example.com"])
		opposition_count = frappe.db.count("Email Group Unsubscribe")

		with self.set_user(user.name), patch("frappe.utils.get_url", side_effect=lambda url: url):
			url = get_my_email_group_unsubscribe_url(contact_email, group.name)
			params = parse_qs(urlparse(url).query)
			self.assertNotIn("email", params)
			self.assertEqual(decrypt(params["token"][0]), contact_email)
			self.assertEqual(params["action"], ["confirm-list"])
			marketing_url = get_my_email_group_unsubscribe_url(contact_email)
			self.assertEqual(parse_qs(urlparse(marketing_url).query)["action"], ["confirm-marketing"])
			with self.assertRaises(frappe.PermissionError):
				get_my_email_group_unsubscribe_url(f"other.{frappe.generate_hash(length=8)}@example.com")
			with self.assertRaises(frappe.PermissionError):
				get_my_email_group_unsubscribe_url(contact_email, other_group.name)

		self.assertEqual(contact.user, user.name)
		self.assertTrue(frappe.db.exists("Email Group Member", member["member"]))
		self.assertEqual(frappe.db.count("Email Group Unsubscribe"), opposition_count)

	# @dokos
	def test_account_email_can_opt_out_without_membership(self):
		from urllib.parse import parse_qs, urlparse

		from frappe.email.doctype.email_group.email_group_service import (
			get_my_email_group_unsubscribe_url,
		)
		from frappe.email.queue import unsubscribe

		email = f"self.service.no.membership.{frappe.generate_hash(length=8)}@example.com"
		user = self.make_user(email, roles=["Desk User"])
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)

		# @dokos
		with (
			self.set_user(user.name),
			patch("frappe.utils.get_url", side_effect=lambda url: url),
			patch.object(frappe.db, "commit"),
		):
			url = get_my_email_group_unsubscribe_url(email)
			parsed_url = urlparse(url)
			params = {
				key: values[0] for key, values in parse_qs(parsed_url.query, keep_blank_values=True).items()
			}
			self.assertNotIn("email", params)
			self.assertEqual(decrypt(params["token"]), email)
			self.assertEqual(params["action"], "confirm-marketing")
			self.assertEqual(params["name"], "")
			frappe.local.form_dict = frappe._dict(params)
			frappe.local.request = frappe._dict(
				method="POST", query_string=parsed_url.query.encode(), args=frappe._dict(params)
			)
			with patch("frappe.respond_as_web_page"):
				unsubscribe("Email Group", "", token=params["token"])

		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": email,
					"scope": "Type",
					"email_group_type": "Marketing",
					"status": "Active",
				},
			)
		)
