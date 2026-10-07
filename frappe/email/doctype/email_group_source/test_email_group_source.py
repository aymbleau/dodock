# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


class TestEmailGroupSource(IntegrationTestCase):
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

	def test_direct_email_source_accepts_user_email(self):
		self.make_source().insert()

	def test_direct_email_source_requires_email_field(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(generic_email_field=None).insert()

	def test_contact_source_requires_contact_discovery(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(selection_mode="Primary Contact").insert()

	def test_filters_reject_unknown_fields(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(filters='[["missing_field", "=", 1]]').insert()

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

		for email in (shared_email, excluded_email, new_email):
			frappe.get_doc(
				{
					"doctype": "Contact",
					"first_name": f"Preview {frappe.generate_hash(length=5)}",
					"last_name": "Contact",
					"email_id": email,
				}
			).insert(ignore_permissions=True)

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
		self.assertEqual(len(rows[shared_email]["sources"]), 2)
		self.assertEqual(rows[excluded_email]["status"], "excluded")
		self.assertEqual(rows[new_email]["status"], "new")
		self.assertEqual(rows[manual_email]["status"], "manual_retained")
		self.assertEqual(first_page["counts"]["manual_retained"], 1)
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": self.email_group.name}),
			member_count,
		)

	# @dokos
	def test_preview_returns_empty_result_when_no_sources_are_enabled(self):
		from frappe.email.doctype.email_group_source.email_group_source import preview_sources

		result = preview_sources(self.email_group.name)

		self.assertEqual(result["sources"], [])
		self.assertEqual(result["rows"], [])
		self.assertEqual(result["total"], 0)

	# @dokos
	def test_daily_update_synchronizes_dynamic_sources_and_records_status(self):
		from frappe.email.doctype.email_group.email_group import auto_update_email_groups

		hash_value = frappe.generate_hash(length=8)
		email = f"daily.source.{hash_value}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": f"Daily {hash_value}",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		self.email_group.db_set("auto_update", 1)
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"daily.manager.{hash_value}@example.com",
				"first_name": "Daily Source Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		with self.set_user(manager.name):
			source = self.make_source(
				source_doctype="User",
				contact_discovery="None",
				selection_mode="Direct Email",
				generic_email_field="email",
				filters=frappe.as_json([["name", "=", user.name]]),
			).insert()

		auto_update_email_groups()

		source.reload()
		self.assertEqual(source.last_sync_status, "Succeeded")
		self.assertTrue(source.last_sync_at)
		self.assertIn("1 added", source.last_sync_summary)
		with self.set_user(manager.name):
			from frappe.email.doctype.email_group.email_group import get_dashboard_data

			source_log = next(
				row for row in get_dashboard_data(self.email_group.name)["sources"] if row.name == source.name
			)
			self.assertEqual(source_log.last_sync_status, "Succeeded")
			self.assertIn("1 added", source_log.last_sync_summary)
		member_name = frappe.db.get_value(
			"Email Group Member", {"email_group": self.email_group.name, "email": email}, "name"
		)
		member = frappe.get_doc("Email Group Member", member_name)
		self.assertEqual(member.membership_status, "Active")
		self.assertTrue(
			any(
				origin.origin_type == "Dynamic" and origin.source == source.name
				for origin in member.sources
			)
		)

		source.filters = frappe.as_json([["name", "=", "missing-user"]])
		source.save()
		auto_update_email_groups()
		source.reload()
		self.assertIn("1 origins removed", source.last_sync_summary)
		member.reload()
		self.assertEqual(member.membership_status, "Inactive")
