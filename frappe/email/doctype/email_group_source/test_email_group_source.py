# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_contact, make_email_group
from frappe.tests import IntegrationTestCase


class TestEmailGroupSource(IntegrationTestCase):
	# @dokos
	def test_sync_failure_reports_permission_and_validation_errors(self):
		from unittest.mock import patch

		from frappe.email.doctype.email_group_source.email_group_source import synchronize_sources

		source = self.make_source().insert()
		cases = [
			(frappe.PermissionError("internal details"), "lacks permission"),
			(frappe.ValidationError("Choose an email field"), "Choose an email field"),
		]
		for error, expected in cases:
			with self.subTest(error=error), patch(
				"frappe.email.doctype.email_group_source.email_group_source.synchronize_source",
				side_effect=error,
			):
				result = synchronize_sources(self.email_group.name)[0]
			self.assertIn(expected, result["error"])
			self.assertEqual(frappe.db.get_value("Email Group Source", source.name, "last_sync_error"), result["error"])

	# @dokos
	def test_disabled_source_cleanup_failure_has_specific_message(self):
		from unittest.mock import patch

		from frappe.email.doctype.email_group_source.email_group_source import synchronize_sources

		self.make_source(enabled=0).insert()
		with patch(
			"frappe.email.doctype.email_group.email_group_service.deactivate_source_origins",
			side_effect=RuntimeError("internal details"),
		):
			result = synchronize_sources(self.email_group.name)[0]
		self.assertIn("disabled source", result["error"])
		self.assertNotIn("internal details", result["error"])

	# @dokos
	def test_failed_source_rolls_back_partial_changes_and_records_failure(self):
		from unittest.mock import patch

		from frappe.email.doctype.email_group_source.email_group_source import synchronize_sources

		source = self.make_source().insert()

		def fail_after_change(_source):
			frappe.db.set_value("Email Group", self.email_group.name, "title", "Partial change")
			raise RuntimeError("Source synchronization failed")

		with patch(
			"frappe.email.doctype.email_group_source.email_group_source.synchronize_source",
			side_effect=fail_after_change,
		):
			results = synchronize_sources(self.email_group.name)

		source.reload()
		self.assertEqual(results[0]["status"], "Failed")
		self.assertEqual(source.last_sync_status, "Failed")
		self.assertIn("See the error log", source.last_sync_error)
		self.assertEqual(
			frappe.db.get_value("Email Group", self.email_group.name, "title"), self.email_group.title
		)

	def setUp(self):
		self.email_group = make_email_group(f"_Test Source Group {frappe.generate_hash(length=8)}")

	def make_source(self, **overrides):
		data = {
			"doctype": "Email Group Source",
			"email_group": self.email_group.name,
			"source_doctype": "User",
			"contact_discovery": "None",
			"selection_mode": "Direct Email",
			"generic_email_field": "email",
			"responsible_user": "Administrator",
		}
		data.update(overrides)
		return frappe.get_doc(data)

	# @dokos
	def run_sync(self, email_group):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		log = frappe.get_doc(
			{
				"doctype": "Email Group Sync Log",
				"email_group": email_group.name,
				"trigger": "Scheduled",
				"status": "Queued",
			}
		).insert()
		return process_email_group_sync_task(email_group.name, log.name)

	def test_direct_email_source_accepts_user_email(self):
		self.make_source().insert()

	# @dokos
	def test_new_source_defaults_to_current_user(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"source.creator.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Source Creator",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		with self.set_user(user.name):
			source = frappe.new_doc("Email Group Source")
			self.assertEqual(source.responsible_user, user.name)

	def test_direct_email_source_requires_email_field(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(generic_email_field=None).insert()

	# @dokos
	def test_source_without_contact_discovery_can_be_saved(self):
		self.make_source(selection_mode="Primary Contact").insert()

	# @dokos
	def test_source_without_discovery_or_email_cannot_synchronize(self):
		from frappe.email.doctype.email_group_source.email_group_source import synchronize_source

		source = self.make_source(selection_mode="Primary Contact", generic_email_field=None).insert()
		with self.assertRaisesRegex(frappe.ValidationError, "Choose an email field"):
			synchronize_source(source)

	def test_filters_reject_unknown_fields(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(filters='[["missing_field", "=", 1]]').insert()

	# @dokos
	def test_resolution_error_preserves_existing_origin_and_adds_valid_member(self):
		from unittest.mock import patch

		from frappe.email.doctype.email_group import email_group_resolver as resolver
		from frappe.email.doctype.email_group_source.email_group_source import preview_sources, synchronize_source

		users = []
		for label in ("existing", "new"):
			users.append(frappe.get_doc({
				"doctype": "User",
				"email": f"{label}.{frappe.generate_hash(length=8)}@example.com",
				"first_name": label,
				"send_welcome_email": 0,
			}).insert(ignore_permissions=True))
		source = self.make_source(filters=frappe.as_json([["name", "=", users[0].name]])).insert()
		synchronize_source(source)
		source.filters = frappe.as_json([["name", "in", [user.name for user in users]]])
		source.save()
		original = resolver.resolve_reference

		def resolve_with_error(reference, **kwargs):
			if reference["reference_name"] == users[0].name:
				return [resolver.make_status_row(reference, None, None, "error", reason="invalid_email")]
			return original(reference, **kwargs)

		with patch.object(resolver, "resolve_reference", side_effect=resolve_with_error):
			result = synchronize_source(source)
			preview = preview_sources(self.email_group.name)

		self.assertEqual(result["resolution_counts"]["error"], 1)
		expected = {"reference_doctype": "User", "reference_name": users[0].name, "reason": "invalid_email"}
		self.assertEqual(result["resolution_errors"], [expected])
		self.assertEqual(preview["resolution_errors"], [expected])
		self.assertEqual(preview["counts"]["errors"], 1)
		self.assertIsNone(preview["projection"])
		self.assertIn("1 error", result["summary"])
		for user in users:
			member = frappe.db.get_value("Email Group Member", {"email_group": self.email_group.name, "email": user.email}, "name")
			self.assertTrue(member)
			self.assertTrue(frappe.db.exists("Email Group Member Source", {"parent": member, "source": source.name, "active": 1}))

	# @dokos
	def test_filter_change_preserves_other_source_and_opposition(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data, remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition
		from frappe.email.doctype.email_group_source.email_group_source import synchronize_source

		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"source.filters.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Source Filter",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		filters = frappe.as_json([["name", "=", user.name]])
		first = self.make_source(filters=filters).insert()
		second = self.make_source(filters=filters).insert()
		synchronize_source(first)
		synchronize_source(second)
		member_name = frappe.db.get_value(
			"Email Group Member", {"email_group": self.email_group.name, "email": user.email}, "name"
		)
		remove_email_group_members(self.email_group.name, [member_name], action="remove")
		synchronize_source(first)
		self.assertEqual(frappe.db.get_value("Email Group Member", member_name, "membership_status"), "Inactive")
		self.assertEqual(add_members(self.email_group.name, [user.email])["counts"]["added"], 1)
		synchronize_source(first)
		synchronize_source(second)
		create_opposition(user.email, scope="List", email_group=self.email_group.name)

		first.filters = frappe.as_json([["name", "=", "no-matching-user@example.com"]])
		first.save()
		synchronize_source(first)
		synchronize_source(second)

		origins = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": member_name, "source": ["in", [first.name, second.name]]},
			fields=["source", "active", "filter_snapshot", "started_on", "started_by"],
		)
		self.assertEqual({row.source: row.active for row in origins}, {first.name: 0, second.name: 1})
		member = next(
			row for row in get_dashboard_data(self.email_group.name)["members"] if row["name"] == member_name
		)
		self.assertEqual(
			{row["source"]: row["active"] for row in member["sources"] if row["source"]},
			{first.name: False, second.name: True},
		)
		self.assertTrue(all(frappe.parse_json(row.filter_snapshot) == frappe.parse_json(filters) for row in origins))
		self.assertTrue(all(row.started_on and row.started_by == frappe.session.user for row in origins))
		self.assertEqual(member["legal_basis_source"], "List Default")
		self.assertTrue(frappe.db.get_value("Email Group Member", member_name, "unsubscribed"))
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"email_group": self.email_group.name, "email": user.email, "status": "Active"},
			)
		)

	# @dokos
	def test_newsletter_manager_can_manage_multiple_sources(self):
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"source.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Source Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			user_source = self.make_source(filters='[["enabled", "=", 1]]').insert()
			contact_source = self.make_source(
				source_doctype="Contact",
				contact_discovery="Contact",
				selection_mode="All Contacts",
				generic_email_field=None,
				filters="[]",
			).insert()

			source_names = frappe.get_list(
				"Email Group Source",
				filters={"email_group": self.email_group.name},
				pluck="name",
			)
			self.assertCountEqual(source_names, [user_source.name, contact_source.name])

			user_source.filters = '[["enabled", "=", 0]]'
			user_source.save()
			self.assertEqual(
				frappe.db.get_value("Email Group Source", user_source.name, "filters"),
				'[["enabled", "=", 0]]',
			)
			frappe.delete_doc("Email Group Source", contact_source.name)
			self.assertFalse(frappe.db.exists("Email Group Source", contact_source.name))

	# @dokos
	def test_preview_aggregates_sources_exclusions_and_manual_members_without_writing(self):
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition
		from frappe.email.doctype.email_group_source.email_group_source import preview_sources

		source_group = make_email_group(f"_Test Preview Source {frappe.generate_hash(length=8)}")
		hash_value = frappe.generate_hash(length=8)
		shared_email = f"shared.{hash_value}@example.com"
		excluded_email = f"excluded.{hash_value}@example.com"
		new_email = f"new.{hash_value}@example.com"
		manual_email = f"manual.{hash_value}@example.com"
		add_members(source_group.name, [shared_email, excluded_email, new_email])
		add_members(self.email_group.name, [shared_email, excluded_email, manual_email])
		create_opposition(excluded_email, scope="List", email_group=self.email_group.name)

		contacts = [
			make_contact("Preview", last_name="Contact", email=email)
			for email in (shared_email, excluded_email, new_email)
		]
		self.assertEqual(
			frappe.db.count("Contact", {"email_id": ["in", [shared_email, excluded_email, new_email]]}), 3
		)

		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"preview.manager.{hash_value}@example.com",
				"first_name": "Preview Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		for contact in contacts:
			frappe.share.add("Contact", contact.name, manager.name, read=1)
		member_count = frappe.db.count("Email Group Member", {"email_group": self.email_group.name})

		with self.set_user(manager.name):
			self.make_source(
				source_doctype="Email Group Member",
				contact_discovery="None",
				selection_mode="Direct Email",
				generic_email_field="email",
				filters=frappe.as_json([["email_group", "=", source_group.name]]),
				responsible_user=manager.name,
			).insert()
			self.make_source(
				source_doctype="Contact",
				contact_discovery="Contact",
				selection_mode="Primary Contact",
				generic_email_field=None,
				filters=frappe.as_json([["email_id", "in", [shared_email, excluded_email, new_email]]]),
				responsible_user=manager.name,
			).insert()
			first_page = preview_sources(self.email_group.name, start=0, page_length=2)
			second_page = preview_sources(self.email_group.name, start=2, page_length=2)

		self.assertEqual(first_page["total"], 4)
		self.assertTrue(first_page["has_more"])
		self.assertEqual(len(second_page["rows"]), 2)
		rows = {row["canonical_email"]: row for row in first_page["rows"] + second_page["rows"]}
		self.assertEqual(rows[shared_email]["status"], "active")
		self.assertCountEqual(
			[source["source_doctype"] for source in rows[shared_email]["sources"]],
			["Contact", "Email Group Member", "Manual"],
		)
		self.assertEqual(rows[excluded_email]["status"], "excluded")
		self.assertEqual(rows[new_email]["status"], "new")
		self.assertEqual(rows[manual_email]["status"], "manual_retained")
		self.assertEqual(first_page["counts"]["manual_retained"], 1)
		self.assertEqual(first_page["projection"], {"current": 2, "entries": 1, "exits": 0, "total": 3})
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": self.email_group.name}),
			member_count,
		)

	# @dokos
	def test_preview_projects_entries_and_exits_without_changing_members(self):
		from frappe.email.doctype.email_group.email_group_service import add_members
		from frappe.email.doctype.email_group_source.email_group_source import preview_sources, synchronize_sources

		users = []
		for label in ("retained", "leaving", "entering"):
			users.append(frappe.get_doc({
				"doctype": "User",
				"email": f"projection.{label}.{frappe.generate_hash(length=8)}@example.com",
				"first_name": label,
				"send_welcome_email": 0,
			}).insert(ignore_permissions=True))
		source = self.make_source(filters=frappe.as_json([["name", "in", [users[0].name, users[1].name]]])).insert()
		synchronize_sources(self.email_group.name)
		add_members(self.email_group.name, [users[0].email])
		source.filters = frappe.as_json([["name", "=", users[2].name]])
		source.save()

		preview = preview_sources(self.email_group.name)
		self.assertEqual(preview["projection"], {"current": 2, "entries": 1, "exits": 1, "total": 2})
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": self.email_group.name, "membership_status": "Active"}), 2)
		self.assertIn(users[1].email, [row["email"] for row in preview["rows"] if row.get("change") == "exit"])
		synchronize_sources(self.email_group.name)
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": self.email_group.name, "membership_status": "Active"}), preview["projection"]["total"])

		source.db_set("enabled", 0)
		self.make_source(filters=frappe.as_json([["name", "=", "missing-user"]])).insert()
		preview = preview_sources(self.email_group.name)
		self.assertEqual(preview["projection"], {"current": 2, "entries": 0, "exits": 1, "total": 1})
		synchronize_sources(self.email_group.name)
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": self.email_group.name, "membership_status": "Active"}), 1)

	# @dokos
	def test_preview_returns_empty_result_when_no_sources_are_enabled(self):
		from frappe.email.doctype.email_group_source.email_group_source import preview_sources

		result = preview_sources(self.email_group.name)

		self.assertEqual(result["sources"], [])
		self.assertEqual(result["rows"], [])
		self.assertEqual(result["total"], 0)
		self.assertIsNone(result["projection"])

	# @dokos
	def test_synchronization_preserves_source_unsubscribe_flags(self):
		from frappe.email.doctype.email_group_source.email_group_source import synchronize_source

		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"source.optout.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Source Opt Out",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.db_set("unsubscribed", 1)
		source = self.make_source(filters=frappe.as_json([["name", "=", user.name]])).insert()

		result = synchronize_source(source)
		self.assertEqual(result["new_active_addresses"], 0)

		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"email_group": self.email_group.name,
					"email": user.email,
					"scope": "List",
					"status": "Active",
				},
			)
		)
		member_name = frappe.db.get_value(
			"Email Group Member", {"email_group": self.email_group.name, "email": user.email}, "name"
		)
		self.assertTrue(member_name)
		self.assertTrue(frappe.db.get_value("Email Group Member", member_name, "unsubscribed"))
