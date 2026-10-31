# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
import json
from unittest.mock import patch  # @dokos

import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase
from frappe.utils import validate_url


# @dokos
def eligible_user_emails(filters=None):
	"""User emails minus legacy global unsubscribes, which the import excludes."""
	emails = frappe.get_all("User", filters=filters or [["email", "!=", ""]], pluck="email")
	unsubscribed = {
		email.strip().casefold()
		for email in frappe.get_all("Email Unsubscribe", filters={"global_unsubscribe": 1}, pluck="email")
		if email and email.strip()
	}
	return [email for email in emails if email.strip().casefold() not in unsubscribed]


class TestEmailGroup(IntegrationTestCase):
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

	# @dokos
	def test_csv_preview_reports_rows_without_writing_members(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"CSV Preview {frappe.generate_hash(length=8)}")
		existing_email = f"existing.{frappe.generate_hash(length=8)}@example.com"
		excluded_email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		ready_email = f"ready.{frappe.generate_hash(length=8)}@example.com"
		add_members(email_group.name, [existing_email])
		create_opposition(excluded_email, scope="List", email_group=email_group.name)
		csv_content = (
			"Email;Name\n"
			f"{ready_email};Ready\n"
			"not-an-email;Invalid\n"
			f"{ready_email.upper()};Repeated\n"
			f"{existing_email};Existing\n"
			f"{excluded_email};Excluded\n"
		)
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		member_count = frappe.db.count("Email Group Member", {"email_group": email_group.name})

		with self.set_user(manager.name):
			result = preview_csv_import(email_group.name, csv_content)

		self.assertEqual(
			result["counts"],
			{
				"admissible": 1,
				"internal_duplicate": 1,
				"already_member": 1,
				"excluded": 1,
				"invalid": 1,
			},
		)
		self.assertEqual([row["row"] for row in result["rows"]], [2, 3, 4, 5, 6])
		invalid_row = next(row for row in result["rows"] if row["status"] == "invalid")
		self.assertEqual(invalid_row["email"], "not-an-email")
		self.assertTrue(invalid_row["reason"])
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": email_group.name}), member_count
		)

	# @dokos
	def test_csv_preview_requires_column_choice_when_headers_are_ambiguous(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Column {frappe.generate_hash(length=8)}")
		first_email = f"first.{frappe.generate_hash(length=8)}@example.com"
		second_email = f"second.{frappe.generate_hash(length=8)}@example.com"
		csv_content = f"Email,Mail\n{first_email},{second_email}\n"

		result = preview_csv_import(email_group.name, csv_content)

		self.assertTrue(result["needs_column_selection"])
		self.assertEqual(result["suggested_columns"], [0, 1])
		selected = preview_csv_import(email_group.name, csv_content, email_column=1)
		self.assertFalse(selected["needs_column_selection"])
		self.assertEqual(selected["rows"][0]["email"], second_email)
		self.assertEqual(selected["counts"]["admissible"], 1)

	# @dokos
	def test_csv_import_uses_auto_detected_email_column(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import, preview_csv_import

		email_group = make_email_group(f"CSV Auto Column {frappe.generate_hash(length=8)}")
		wrong_value = f"not-an-email-{frappe.generate_hash(length=8)}"
		email = f"auto-column.{frappe.generate_hash(length=8)}@example.com"
		csv_content = f"Reference,Mail\n{wrong_value},{email}\n"

		preview = preview_csv_import(email_group.name, csv_content)
		self.assertEqual(preview["email_column"], 1)
		self.assertEqual(preview["rows"][0]["email"], email)

		result = add_csv_import(email_group.name, csv_content, email_column=preview["email_column"])

		self.assertEqual(result["counts"]["imported"], 1)
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": email})
		)
		self.assertFalse(
			frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": wrong_value})
		)

	# @dokos
	def test_csv_preview_returns_pages_with_file_wide_counts(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Pages {frappe.generate_hash(length=8)}")
		emails = [f"page.{frappe.generate_hash(length=8)}@example.com" for _ in range(53)]
		csv_content = "Email\n" + "\n".join(emails) + "\n"

		first_page = preview_csv_import(email_group.name, csv_content, page_length=20)
		second_page = preview_csv_import(email_group.name, csv_content, start=20, page_length=20)
		last_page = preview_csv_import(email_group.name, csv_content, start=40, page_length=20)

		self.assertEqual(first_page["total_rows"], len(emails))
		self.assertEqual(first_page["counts"]["admissible"], len(emails))
		self.assertEqual(len(first_page["rows"]), 20)
		self.assertEqual(len(second_page["rows"]), 20)
		self.assertEqual(len(last_page["rows"]), 13)
		self.assertEqual(
			[row["email"] for page in (first_page, second_page, last_page) for row in page["rows"]],
			emails,
		)

	# @dokos
	def test_csv_preview_rejects_empty_malformed_and_header_only_files(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Invalid {frappe.generate_hash(length=8)}")
		for csv_content in ("", 'Email\n"unterminated', "Email\n"):
			with self.subTest(csv_content=csv_content):
				with self.assertRaises(frappe.ValidationError):
					preview_csv_import(email_group.name, csv_content)

	# @dokos
	def test_csv_import_requires_column_choice_and_imports_selected_column(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import

		email_group = make_email_group(f"CSV Selected Column {frappe.generate_hash(length=8)}")
		first_email = f"first.{frappe.generate_hash(length=8)}@example.com"
		selected_email = f"selected.{frappe.generate_hash(length=8)}@example.com"
		csv_content = f"Email,Mail\n{first_email},{selected_email}\n"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.selected.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Selected Column Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			with self.assertRaises(frappe.ValidationError):
				add_csv_import(email_group.name, csv_content)
			result = add_csv_import(email_group.name, csv_content, email_column=1)

		self.assertEqual(result["counts"]["imported"], 1)
		self.assertEqual(result["email_column_label"], "Mail")
		self.assertEqual(result["rows"][0]["email"], selected_email)
		self.assertEqual(result["rows"][0]["status"], "imported")
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": selected_email})
		)

	# @dokos
	def test_csv_preview_requires_write_permission(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Permission {frappe.generate_hash(length=8)}")
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				preview_csv_import(email_group.name, "Email\nreader@example.com\n")
		finally:
			frappe.set_user("Administrator")

	# @dokos
	def test_csv_import_adds_stable_import_origins_and_respects_oppositions(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import
		from frappe.email.doctype.email_group.email_group_service import create_opposition

		email_group = make_email_group(f"CSV Import {frappe.generate_hash(length=8)}")
		first_email = f"first.{frappe.generate_hash(length=8)}@example.com"
		second_email = f"second.{frappe.generate_hash(length=8)}@example.com"
		excluded_email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		create_opposition(excluded_email, scope="List", email_group=email_group.name)
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.import.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Import Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		csv_content = (
			"Email;Name\n"
			f"{first_email};First\n"
			f"{first_email.upper()};Repeated\n"
			f"{second_email};Second\n"
			f"{excluded_email};Excluded\n"
			"not-an-email;Invalid\n"
		)

		with self.set_user(manager.name):
			first_import = add_csv_import(email_group.name, csv_content)
			second_import = add_csv_import(email_group.name, csv_content)

		self.assertEqual(first_import["counts"]["imported"], 2)
		self.assertEqual(first_import["counts"]["internal_duplicate"], 1)
		self.assertEqual(first_import["counts"]["excluded"], 1)
		self.assertEqual(first_import["counts"]["invalid"], 1)
		self.assertEqual(second_import["counts"]["imported"], 0)
		self.assertEqual(second_import["counts"]["already_member"], 2)
		self.assertEqual(email_group.membership_mode, "Static")
		members = frappe.get_all(
			"Email Group Member",
			filters={"email_group": email_group.name},
			fields=["name", "email"],
		)
		self.assertEqual({member.email for member in members}, {first_email, second_email})
		origins = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": ["in", [member.name for member in members]], "origin_type": "Import"},
			fields=["origin_key", "reference_doctype", "reference_name"],
		)
		self.assertEqual(len(origins), 2)
		self.assertEqual({origin.origin_key for origin in origins}, {"import"})
		self.assertTrue(all(not origin.reference_doctype and not origin.reference_name for origin in origins))

	# @dokos
	def test_csv_import_members_survive_later_synchronization(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		email_group = make_email_group(f"CSV Sync {frappe.generate_hash(length=8)}")
		email = f"csv.member.{frappe.generate_hash(length=8)}@example.com"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.sync.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Sync Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			result = add_csv_import(email_group.name, f"Email\n{email}\n")
			synchronize_members(
				email_group.name,
				[],
				origin_type="Synchronized",
				reference_doctype="User",
			)

		self.assertEqual(result["counts"]["imported"], 1)
		member = frappe.get_doc("Email Group Member", {"email_group": email_group.name, "email": email})
		self.assertEqual(member.membership_status, "Active")
		self.assertEqual(
			[(source.origin_type, source.active) for source in member.sources],
			[("Import", 1)],
		)

	# @dokos
	def test_large_csv_import_runs_in_a_background_task(self):
		from frappe.email.doctype.email_group import email_group as email_group_module
		from frappe.email.doctype.email_group.email_group import (
			get_csv_import_report,
			process_csv_import_task,
			queue_csv_import,
			resume_csv_import_task,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members
		from frappe.utils.task_queue import _execute_task

		email_group = make_email_group(f"CSV Background {frappe.generate_hash(length=8)}")
		emails = [f"background.{frappe.generate_hash(length=8)}@example.com" for _ in range(3)]
		# @dokos
		csv_content = "Email\n" + "\n".join([*emails, "broken-address"]) + "\n"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.background.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Background Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with (
			self.set_user(manager.name),
			patch.object(email_group_module, "CSV_IMPORT_BACKGROUND_THRESHOLD", 3),
			patch("frappe.utils.task_queue.frappe.enqueue"),
			patch.object(frappe.db, "commit"),
		):
			queued = queue_csv_import(email_group.name, csv_content)
			self.assertTrue(queued["queued"])
			task = frappe.get_doc("Background Task", {"task_id": queued["task_id"]})
			arguments = frappe.parse_json(task.arguments)
			self.assertEqual(task.status, "Queued")
			self.assertEqual(arguments["email_group"], email_group.name)
			self.assertTrue(
				frappe.db.exists(
					"File",
					{
						"name": arguments["source_file_name"],
						"is_private": 1,
						"attached_to_name": email_group.name,
					},
				)
			)
			add_members(
				email_group.name,
				[emails[0]],
				origin={"origin_type": "Import", "active": 1},
			)
			task.db_set(
				{
					"status": "Failed",
					"result": frappe.as_json(
						{
							"email_column_label": "Email",
							"counts": {"imported": 1},
							"rows": [{"row": 2, "email": emails[0], "status": "imported", "reason": None}],
							"last_row": 2,
						}
					),
				}
			)
			resume_csv_import_task(task.task_id)
			task.reload()
			self.assertEqual(task.status, "Queued")
			self.assertEqual(frappe.parse_json(task.result)["last_row"], 2)
			_execute_task(
				task.task_id,
				process_csv_import_task,
				manager.name,
				task_on_success=task.on_success_callback,
				task_on_failure=task.on_failure_callback,
				**arguments,
			)

		task.reload()
		self.assertEqual(task.status, "Completed")
		# @dokos
		result = frappe.parse_json(task.result)
		self.assertEqual(result["counts"]["imported"], 3)
		self.assertEqual(result["counts"]["invalid"], 1)
		self.assertEqual(len(result["rows"]), 1)
		self.assertEqual(result["rows"][0]["email"], "broken-address")
		notification = frappe.get_doc(
			"Notification Log",
			{"for_user": manager.name, "document_type": "Background Task", "document_name": task.name},
		)
		self.assertIn(f"/desk/background-task/{task.name}", notification.link)
		report_page = get_csv_import_report(task.task_id, start=0, page_length=1)
		self.assertTrue(report_page["is_import"])
		self.assertEqual(report_page["total_rows"], 1)
		self.assertEqual(report_page["rows"][0]["email"], "broken-address")
		self.assertEqual(
			set(
				frappe.get_all(
					"Email Group Member",
					filters={"email_group": email_group.name},
					pluck="email",
				)
			),
			set(emails),
		)

	# @dokos
	def test_large_csv_import_checks_write_permission_in_worker(self):
		from frappe.email.doctype.email_group.email_group import (
			process_csv_import_task,
			process_csv_preview_task,
		)

		email_group = make_email_group(f"CSV Permission {frappe.generate_hash(length=8)}")
		reader = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.reader.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Reader",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		reader.add_roles("Desk User")
		source_file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "members.csv",
				"attached_to_doctype": "Email Group",
				"attached_to_name": email_group.name,
				"content": f"Email\nworker.{frappe.generate_hash(length=8)}@example.com\n",
				"is_private": 1,
			}
		).insert(ignore_permissions=True)

		with self.set_user(reader.name), self.assertRaises(frappe.PermissionError):
			process_csv_import_task(email_group.name, source_file.name, 0)
		with self.set_user(reader.name), self.assertRaises(frappe.PermissionError):
			process_csv_preview_task(email_group.name, source_file.name, 0)

	# @dokos
	def test_csv_report_returns_only_requested_page(self):
		from frappe.email.doctype.email_group.email_group import get_csv_import_report

		email_group = make_email_group(f"CSV Report Page {frappe.generate_hash(length=8)}")
		task = frappe.get_doc(
			{
				"doctype": "Background Task",
				"task_id": frappe.generate_hash(length=16),
				"task_name": "CSV import report",
				"method": "frappe.email.doctype.email_group.email_group.process_csv_import_task",
				"user": frappe.session.user,
				"status": "Completed",
				"ref_doctype": "Email Group",
				"ref_docname": email_group.name,
				"result": frappe.as_json(
					{
						"email_column_label": "Email",
						"counts": {"imported": 148, "invalid": 1, "duplicate": 1},
						"rows": [
							{
								"row": index + 2,
								"email": "broken-address" if index == 50 else f"page.{index}@example.com",
								"status": "invalid"
								if index == 50
								else "duplicate"
								if index == 51
								else "imported",
								"reason": "Invalid email address" if index == 50 else None,
							}
							for index in range(150)
						],
					}
				),
			}
		).insert(ignore_permissions=True)

		with self.set_user(frappe.session.user):
			page = get_csv_import_report(task.task_id, start=0, page_length=1)

		self.assertEqual(page["total_rows"], 2)
		self.assertTrue(page["is_import"])
		self.assertEqual(len(page["rows"]), 1)
		self.assertEqual(page["rows"][0]["email"], "broken-address")
		self.assertEqual(page["rows"][0]["status"], "invalid")
		self.assertEqual(page["rows"][0]["reason"], "Invalid email address")
		second_page = get_csv_import_report(task.task_id, start=1, page_length=1)
		self.assertEqual(second_page["rows"][0]["status"], "duplicate")

	# @dokos
	def test_large_csv_preview_runs_in_a_background_task(self):
		from frappe.email.doctype.email_group import email_group as email_group_module
		from frappe.email.doctype.email_group.email_group import (
			get_csv_import_report,
			process_csv_preview_task,
			queue_csv_preview,
		)
		from frappe.utils.task_queue import _execute_task

		email_group = make_email_group(f"CSV Preview Background {frappe.generate_hash(length=8)}")
		emails = [f"preview.{frappe.generate_hash(length=8)}@example.com" for _ in range(3)]
		csv_content = "Email\n" + "\n".join(emails) + "\n"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.preview.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Preview Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with (
			self.set_user(manager.name),
			patch.object(email_group_module, "CSV_IMPORT_BACKGROUND_THRESHOLD", 3),
			patch("frappe.utils.task_queue.frappe.enqueue"),
			patch.object(frappe.db, "commit"),
		):
			queued = queue_csv_preview(email_group.name, csv_content)
			self.assertTrue(queued["queued"])
			task = frappe.get_doc("Background Task", {"task_id": queued["task_id"]})
			arguments = frappe.parse_json(task.arguments)
			self.assertEqual(arguments["email_column"], 0)
			self.assertEqual(task.status, "Queued")
			_execute_task(task.task_id, process_csv_preview_task, manager.name, **arguments)

		task.reload()
		self.assertEqual(task.status, "Completed")
		result = frappe.parse_json(task.result)
		self.assertEqual(result["counts"]["admissible"], 3)
		self.assertEqual([row["email"] for row in result["rows"]], emails)
		self.assertEqual(
			get_csv_import_report(task.task_id, start=1, page_length=1)["rows"][0]["email"], emails[1]
		)
		self.assertFalse(get_csv_import_report(task.task_id)["is_import"])
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))
		from frappe.email.doctype.email_group.email_group import queue_csv_import_from_preview

		with (
			self.set_user(manager.name),
			patch("frappe.utils.task_queue.frappe.enqueue"),
			patch.object(frappe.db, "commit"),
		):
			import_task = queue_csv_import_from_preview(task.task_id)
		queued_import = frappe.get_doc("Background Task", {"task_id": import_task["task_id"]})
		import_arguments = frappe.parse_json(queued_import.arguments)
		self.assertEqual(import_arguments["source_file_name"], arguments["source_file_name"])

	# @dokos
	def test_group_cannot_be_changed_to_legacy(self):
		email_group = make_email_group(f"_Test Legacy Group {frappe.generate_hash(length=8)}")
		email_group.email_group_type = "Legacy"
		with self.assertRaises(frappe.ValidationError):
			email_group.save()

	# @dokos
	def test_existing_legacy_group_remains_editable(self):
		email_group = make_email_group(f"_Test Historical Legacy {frappe.generate_hash(length=8)}")
		frappe.db.set_value("Email Group", email_group.name, "email_group_type", "Legacy")
		email_group.reload()
		email_group.title = f"{email_group.title} Updated"
		email_group.save()

	# @dokos
	def test_existing_group_can_remain_unqualified_until_migration(self):
		email_group = make_email_group(f"_Test Historical {frappe.generate_hash(length=8)}")
		# @dokos
		frappe.db.set_value(
			"Email Group",
			email_group.name,
			{"email_group_type": None, "default_legal_basis": None},
			update_modified=False,
		)
		email_group.reload()

		self.assertFalse(email_group.email_group_type)
		self.assertFalse(email_group.default_legal_basis)

	def test_import_with_filters(self):  # @dokos
		"""Import should only fetch records matching the stored filters."""
		email_group = make_email_group("Filtered Import")

		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=False)

		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		all_users = frappe.get_all("User", pluck="email")

		self.assertEqual(sorted(members), sorted(website_users))
		# Filters must have excluded some users
		self.assertLess(len(members), len(all_users))

	def test_import_without_filters(self):  # @dokos
		"""Import without filters should fetch all records."""
		email_group = make_email_group("Unfiltered Import")

		email_group.import_from("User")
		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		all_user_emails = eligible_user_emails()
		self.assertEqual(set(members), set(all_user_emails))
		member_names = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="name"
		)
		origin_rows = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": ["in", member_names], "reference_doctype": "User"},
			fields=["name", "origin_type"],
		)
		self.assertEqual({row.origin_type for row in origin_rows}, {"Import"})
		from frappe.email.doctype.email_group.email_group import get_dashboard_data

		# @dokos
		imports = get_dashboard_data(email_group.name, origin_type="Import")
		self.assertEqual(imports["total"], len(all_user_emails))
		# @dokos
		frappe.db.set_value(
			"Email Group Member Source",
			{"name": ["in", [row.name for row in origin_rows]]},
			"origin_type",
			"Legacy",
		)
		self.assertEqual(
			get_dashboard_data(email_group.name, origin_type="Import")["total"], len(all_user_emails)
		)
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Legacy")["total"], 0)
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Synchronized")["total"], 0)

	def test_import_stores_config_for_auto_update(self):  # @dokos
		"""import_from should persist doctype, filters, and auto_update flag."""
		email_group = make_email_group("Auto Update Config")

		filters = [["User", "user_type", "=", "System User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=True)

		email_group.reload()
		self.assertEqual(email_group.import_doctype, "User")
		self.assertEqual(json.loads(email_group.import_filters), filters)
		self.assertTrue(email_group.auto_update)

	def test_auto_update_applies_filters(self):  # @dokos
		"""auto_update_email_groups should respect stored filters."""
		email_group = make_email_group("Auto Update Test")

		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=True)

		# Clear members and re-run auto update
		frappe.db.delete("Email Group Member", {"email_group": email_group.name})
		self.run_sync(email_group)

		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		self.assertEqual(sorted(members), sorted(website_users))
		member_names = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="name"
		)
		origin_rows = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": ["in", member_names], "reference_doctype": "User"},
			fields=["name", "origin_type"],
		)
		self.assertEqual({row.origin_type for row in origin_rows}, {"Synchronized"})
		from frappe.email.doctype.email_group.email_group import get_dashboard_data

		# @dokos
		synchronized = get_dashboard_data(email_group.name, origin_type="Synchronized")
		self.assertEqual(synchronized["total"], len(website_users))
		self.assertTrue(
			all(
				source["origin_type"] == "Synchronized"
				for member in synchronized["members"]
				for source in member["sources"]
				if source["reference_doctype"] == "User"
			)
		)
		# @dokos
		frappe.db.set_value(
			"Email Group Member Source",
			{"name": ["in", [row.name for row in origin_rows]]},
			"origin_type",
			"Legacy",
		)
		self.assertEqual(
			get_dashboard_data(email_group.name, origin_type="Synchronized")["total"],
			len(website_users),
		)
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Legacy")["total"], 0)
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Import")["total"], 0)

	def test_auto_update_continues_past_a_broken_group(self):  # @dokos
		"""One group with an unusable import source must not block the other groups."""
		# @dokos
		broken_group = make_email_group("Broken Source")
		broken_group.db_set({"auto_update": 1, "import_doctype": "Note"})

		# @dokos
		healthy_group = make_email_group("Healthy Source")
		healthy_group.import_from("User", auto_update=True)
		frappe.db.delete("Email Group Member", {"email_group": healthy_group.name})

		self.run_sync(broken_group)
		self.run_sync(healthy_group)

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": healthy_group.name}))
		self.assertEqual(
			frappe.db.get_value("Email Group Sync Log", {"email_group": broken_group.name}, "status"),
			"Failed",
		)

	def test_import_from_read_only_email_field(self):  # @dokos
		"""The import picker offers any Email-option field, so a Read Only one must import too."""
		email_field = frappe.get_meta("User").get_field("email")
		# @dokos
		email_group = make_email_group("Read Only Email")

		with patch.object(email_field, "fieldtype", "Read Only"):
			email_group.import_from("User")

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))

	def test_reimport_deactivates_non_matching_members(self):  # @dokos
		"""Re-importing keeps membership history while narrowing active members."""
		email_group = make_email_group("Cleanup Test")

		# Import all users first
		email_group.import_from("User")
		all_members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)

		# Re-import with a filter — members outside the filter should be removed
		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters))

		# @dokos
		remaining = frappe.get_all(
			"Email Group Member",
			filters={"email_group": email_group.name, "membership_status": "Active"},
			pluck="email",
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		self.assertEqual(sorted(remaining), sorted(website_users))
		# @dokos
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": email_group.name}),
			len(all_members),
		)

	def test_import_excludes_globally_unsubscribed_email(self):  # @dokos
		"""A globally unsubscribed address must never become a member, even via import."""
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		frappe.get_doc({"doctype": "Email Unsubscribe", "email": email, "global_unsubscribe": 1}).insert(
			ignore_permissions=True
		)
		try:
			email_group = make_email_group(f"Exclusion {frappe.generate_hash(length=8)}")
			result = synchronize_members(email_group.name, [{"email": email}], origin_type="Manual")
			self.assertEqual(result["results"][0]["status"], "excluded")
			self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))
		finally:
			frappe.db.delete("Email Unsubscribe", {"email": email})

	def test_add_subscribers_reports_already_subscribed(self):  # @dokos
		"""A second add of the same address must not silently report "0 subscribers added"."""
		from frappe.email.doctype.email_group.email_group import add_subscribers

		email_group = make_email_group("Duplicate Subscriber")
		email = "duplicate.subscriber@example.com"

		self.assertEqual(add_subscribers(email_group.name, [email]), 1)

		frappe.clear_messages()
		self.assertEqual(add_subscribers(email_group.name, [email]), 1)

		messages = " ".join(msg.get("message", "") for msg in frappe.get_message_log())
		self.assertIn("0 subscribers added", messages)
		self.assertIn("1 already subscribed to this group", messages)

	def test_welcome_url(self):
		email_group = make_email_group("Test")
		email_group.welcome_url = "http://example.com/welcome?hello=world"
		email_group.add_query_parameters = 1
		email_group.save()

		welcome_url = email_group.get_welcome_url("mail@example.org")
		self.assertTrue(validate_url(welcome_url))
		self.assertIn(email_group.welcome_url, welcome_url)
		self.assertIn("email_group=Test", welcome_url)
		self.assertIn("email=mail%40example.org", welcome_url)

		email_group.add_query_parameters = 0
		welcome_url = email_group.get_welcome_url("mail@example.org")
		self.assertTrue(validate_url(welcome_url))
		self.assertIn(email_group.welcome_url, welcome_url)
		self.assertNotIn("email_group=Test", welcome_url)
		self.assertNotIn("email=mail%40example.org", welcome_url)

		email_group.welcome_url = ""
		self.assertEqual(email_group.get_welcome_url(), None)

	def test_url_field_rejects_script_schemes(self):
		for url in (
			"javascript:alert(1)",
			" JaVaScRiPt:alert(1)",
			"java\tscript:alert(1)",
			"data:text/html,x",
		):
			email_group = frappe.new_doc("Email Group")
			email_group.title = "Test"
			email_group.welcome_url = url
			self.assertRaises(frappe.ValidationError, email_group.insert)

	# @dokos
	def test_copy_addresses_uses_admissible_members_for_preview_copy_and_export(self):
		from frappe.email.doctype.email_group.email_group import (
			get_copy_addresses_data,
			get_dashboard_emails,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"Copy Addresses {frappe.generate_hash(length=8)}")
		normal_email = f"member.{frappe.generate_hash(length=8)}@example.com"
		role_email = f"contact@{frappe.generate_hash(length=8)}.example.com"
		generic_origin_email = f"direct.{frappe.generate_hash(length=8)}@example.com"
		list_opt_out = f"list.optout.{frappe.generate_hash(length=8)}@example.com"
		type_opt_out = f"type.optout.{frappe.generate_hash(length=8)}@example.com"
		global_opt_out = f"global.optout.{frappe.generate_hash(length=8)}@example.com"
		invalid_email = f"invalid.source.{frappe.generate_hash(length=8)}@example.com"
		inactive_email = f"inactive.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			email_group.name,
			[
				normal_email,
				role_email,
				list_opt_out,
				type_opt_out,
				global_opt_out,
				invalid_email,
				inactive_email,
			],
			origin={"origin_type": "Manual", "active": 1},
		)
		add_members(
			email_group.name,
			[
				{
					"email": generic_origin_email,
					"origin": {
						"origin_type": "Generic",
						"reference_doctype": "Email Group",
						"reference_name": email_group.name,
						"active": 1,
					},
				}
			],
			origin={"origin_type": "Manual", "active": 1},
		)
		create_opposition(list_opt_out, scope="List", email_group=email_group.name)
		create_opposition(type_opt_out, scope="Type", email_group_type=email_group.email_group_type)
		create_opposition(global_opt_out, scope="All Email Groups")
		frappe.get_doc(
			{"doctype": "Email Unsubscribe", "email": global_opt_out, "global_unsubscribe": 1}
		).insert(ignore_permissions=True)
		invalid_member = frappe.db.get_value(
			"Email Group Member",
			{"email_group": email_group.name, "canonical_email": invalid_email.casefold()},
			"name",
		)
		inactive_member = frappe.db.get_value(
			"Email Group Member",
			{"email_group": email_group.name, "canonical_email": inactive_email.casefold()},
			"name",
		)
		frappe.db.set_value("Email Group Member", invalid_member, "email", "invalid-address")
		frappe.db.set_value("Email Group Member", inactive_member, "membership_status", "Inactive")

		included = get_copy_addresses_data(email_group.name)
		excluded_generic = get_copy_addresses_data(email_group.name, include_generic=False)

		self.assertEqual(set(included["emails"]), {normal_email, role_email, generic_origin_email})
		self.assertEqual(
			included["counts"],
			{
				"active": 7,
				"inactive": 1,
				"unsubscribed": 3,
				"invalid": 1,
				"generic": 2,
				"recipients": 3,
			},
		)
		self.assertEqual(set(excluded_generic["emails"]), {normal_email})
		self.assertEqual(excluded_generic["counts"]["generic"], 2)
		self.assertEqual(get_dashboard_emails(email_group.name), included["emails"])

	# @dokos
	def test_copy_addresses_requires_group_read_permission(self):
		from frappe.email.doctype.email_group.email_group import get_copy_addresses_data

		email_group = make_email_group(f"Copy Address Permission {frappe.generate_hash(length=8)}")
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				get_copy_addresses_data(email_group.name)
		finally:
			frappe.set_user("Administrator")

	# @dokos
	def test_write_to_list_returns_only_currently_eligible_recipients(self):
		from frappe.email.doctype.email_group.email_group import (
			get_copy_addresses_data,
			validate_email_group_recipients,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"Write To List {frappe.generate_hash(length=8)}")
		eligible_email = f"eligible.{frappe.generate_hash(length=8)}@example.com"
		blocked_email = f"blocked.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			email_group.name,
			[eligible_email, blocked_email],
			origin={"origin_type": "Manual", "active": 1},
		)
		create_opposition(blocked_email, scope="List", email_group=email_group.name)

		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"write.to.list.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "List Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			# @dokos
			with patch(
				"frappe.core.doctype.communication.email._make",
				return_value={"name": "_test_communication"},
			):
				self.assertEqual(
					frappe.get_attr("frappe.core.doctype.communication.email.make")(
						doctype="Email Group",
						name=email_group.name,
						send_email=1,
						bcc=eligible_email,
					),
					{"name": "_test_communication"},
				)
			self.assertEqual(
				get_copy_addresses_data(email_group.name, for_sending=True)["emails"], [eligible_email]
			)
			self.assertEqual(
				get_copy_addresses_data(
					email_group.name,
					selected_emails=[eligible_email.upper()],
					for_sending=True,
				)["emails"],
				[eligible_email],
			)
			validate_email_group_recipients(email_group.name, "", "", eligible_email)
			with self.assertRaises(frappe.ValidationError):
				get_copy_addresses_data(
					email_group.name,
					selected_emails=[blocked_email],
					for_sending=True,
				)
			with self.assertRaises(frappe.ValidationError):
				validate_email_group_recipients(email_group.name, eligible_email, "", eligible_email)

	# @dokos
	def test_communication_requires_mailing_list_recipients_in_bcc(self):
		from frappe.email.doctype.email_group.email_group_service import add_members

		email_group = make_email_group(f"BCC validation {frappe.generate_hash(length=8)}")
		email = f"bcc.validation.{frappe.generate_hash(length=8)}@example.com"
		add_members(email_group.name, [email], origin={"origin_type": "Manual", "active": 1})
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"bcc.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "BCC Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			with self.assertRaises(frappe.ValidationError):
				frappe.get_doc(
					{
						"doctype": "Communication",
						"communication_type": "Communication",
						"communication_medium": "Email",
						"sent_or_received": "Sent",
						"reference_doctype": "Email Group",
						"reference_name": email_group.name,
						"recipients": email,
						"subject": "BCC validation",
					}
				).insert(ignore_permissions=True)

			communication = frappe.get_doc(
				{
					"doctype": "Communication",
					"communication_type": "Communication",
					"communication_medium": "Email",
					"sent_or_received": "Sent",
					"reference_doctype": "Email Group",
					"reference_name": email_group.name,
					"bcc": email,
					"subject": "BCC validation",
				}
			).insert(ignore_permissions=True)

		self.assertEqual(communication.bcc, email)

	# @dokos
	def test_marketing_list_unsubscribe_message_is_disabled_for_service_lists(self):
		marketing_group = make_email_group(f"Marketing unsubscribe {frappe.generate_hash(length=8)}")
		service_group = make_email_group(f"Service unsubscribe {frappe.generate_hash(length=8)}")
		service_group.email_group_type = "Service"
		service_group.save()

		marketing_communication = frappe.new_doc(
			"Communication", reference_doctype="Email Group", reference_name=marketing_group.name
		)
		service_communication = frappe.new_doc(
			"Communication", reference_doctype="Email Group", reference_name=service_group.name
		)

		self.assertEqual(
			marketing_communication.get_unsubscribe_message(), "Unsubscribe from this mailing list"
		)
		self.assertEqual(service_communication.get_unsubscribe_message(), "")
		self.assertTrue(
			frappe.new_doc(
				"Email Queue", reference_doctype="Email Group", reference_name=marketing_group.name
			).is_newsletter_email()
		)
		self.assertFalse(
			frappe.new_doc(
				"Email Queue", reference_doctype="Email Group", reference_name=service_group.name
			).is_newsletter_email()
		)

		from frappe.email.queue import unsubscribe

		unsubscribe_email = f"unsubscribe.{frappe.generate_hash(length=8)}@example.com"
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		frappe.local.form_dict = frappe._dict(action="confirm-list")
		frappe.local.request = frappe._dict(method="POST")
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		with self.set_user("Guest"), patch.object(frappe.db, "commit"):
			frappe.form_dict.action = "confirm-list"
			unsubscribe("Email Group", marketing_group.name, unsubscribe_email)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": unsubscribe_email,
					"scope": "List",
					"email_group": marketing_group.name,
					"source": "Self Service",
					"status": "Active",
				},
			)
		)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"canonical_email": unsubscribe_email, "email_group": service_group.name},
			)
		)

	# @dokos
	def test_mailing_list_preferences_require_final_confirmation(self):
		from frappe.email.queue import unsubscribe

		marketing_group = make_email_group(f"Preferences {frappe.generate_hash(length=8)}")
		service_group = make_email_group(f"Service preferences {frappe.generate_hash(length=8)}")
		service_group.email_group_type = "Service"
		service_group.save()
		email = f"preferences.{frappe.generate_hash(length=8)}@example.com"
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		responses = []
		frappe.local.form_dict = frappe._dict()
		frappe.local.request = frappe._dict(method="GET")
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)

		with (
			self.set_user("Guest"),
			patch.object(frappe.db, "commit"),
			patch("frappe.respond_as_web_page", side_effect=lambda *args, **kwargs: responses.append(args)),
			patch("frappe.email.queue.get_url", side_effect=lambda url: url),
		):
			unsubscribe("Email Group", marketing_group.name, email)
			self.assertFalse(
				frappe.db.exists("Email Group Unsubscribe", {"canonical_email": email.casefold()})
			)

			frappe.form_dict.action = "list"
			unsubscribe("Email Group", marketing_group.name, email)
			self.assertIn('<form method="post"', responses[-1][1])
			self.assertIn('name="csrf_token"', responses[-1][1])
			self.assertFalse(
				frappe.db.exists("Email Group Unsubscribe", {"canonical_email": email.casefold()})
			)

			frappe.form_dict.action = "confirm-list"
			unsubscribe("Email Group", marketing_group.name, email)
			self.assertFalse(
				frappe.db.exists("Email Group Unsubscribe", {"canonical_email": email.casefold()})
			)

			frappe.local.request.method = "POST"
			unsubscribe("Email Group", marketing_group.name, email)
			unsubscribe("Email Group", marketing_group.name, email)

			frappe.local.request.method = "GET"
			frappe.form_dict.action = "marketing"
			unsubscribe("Email Group", marketing_group.name, email)
			frappe.form_dict.action = "confirm-marketing"
			frappe.local.request.method = "POST"
			unsubscribe("Email Group", marketing_group.name, email)

		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": email.casefold(),
					"scope": "List",
					"email_group": marketing_group.name,
				},
			)
		)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"canonical_email": email.casefold(), "email_group": service_group.name},
			)
		)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": email.casefold(),
					"scope": "Type",
					"email_group_type": "Marketing",
				},
			)
		)
		self.assertEqual(frappe.db.count("Email Group Unsubscribe", {"canonical_email": email.casefold()}), 2)
		self.assertEqual(len(responses), 7)

	# @dokos
	def test_mailing_list_confirmation_post_requires_valid_signed_link(self):
		from frappe.email.queue import verify_mailing_list_confirmation
		from frappe.utils.verified_command import get_signed_params

		params = {
			"doctype": "Email Group",
			"name": f"List {frappe.generate_hash(length=8)}",
			"email": f"signed.{frappe.generate_hash(length=8)}@example.com",
			"action": "confirm-list",
		}
		query_string = get_signed_params(params)
		previous_request = getattr(frappe.local, "request", None)
		frappe.local.request = frappe._dict(query_string=query_string.encode(), args=frappe._dict(params))
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		self.assertTrue(verify_mailing_list_confirmation(params["doctype"], params["name"], params["email"]))

		frappe.local.request.query_string = query_string.replace("confirm-list", "confirm-marketing").encode()
		self.assertFalse(verify_mailing_list_confirmation(params["doctype"], params["name"], params["email"]))

	# @dokos
	def test_dashboard_data_uses_visible_member_counts_and_source_failures(self):
		from frappe.client import get as get_document
		from frappe.email.doctype.email_group.email_group import get_dashboard_data, get_dashboard_emails
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"Dashboard {frappe.generate_hash(length=8)}")
		active_email = f"active.{frappe.generate_hash(length=8)}@example.com"
		generic_email = f"generic.{frappe.generate_hash(length=8)}@example.com"
		add_members(email_group.name, [active_email], origin={"origin_type": "Manual", "active": 1})
		generic_result = add_members(
			email_group.name,
			[generic_email],
			origin={
				"origin_type": "Generic",
				"reference_doctype": "Email Group",
				"reference_name": email_group.name,
				"active": 1,
			},
		)
		self.assertEqual(generic_result["results"][0]["status"], "added")
		create_opposition(generic_email, scope="List", email_group=email_group.name)
		frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": email_group.name,
				"source_doctype": "User",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
				"last_sync_status": "Failed",
				"last_sync_error": "Connection unavailable",
			}
		).insert()

		manager_email = f"dashboard.manager.{frappe.generate_hash(length=8)}@example.com"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": manager_email,
				"first_name": "Dashboard Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			data = get_dashboard_data(email_group.name)
			emails = get_dashboard_emails(email_group.name)
			generic_data = get_dashboard_data(email_group.name, category="Generic")
			legal_basis_data = get_dashboard_data(
				email_group.name, legal_basis=email_group.default_legal_basis
			)
			other_legal_basis_data = get_dashboard_data(email_group.name, legal_basis="Legacy - Undocumented")
			generic_origin_data = get_dashboard_data(email_group.name, origin_type="Generic")
			unlinked_data = get_dashboard_data(email_group.name, relationship="Unlinked")
			search_data = get_dashboard_data(email_group.name, search=active_email)
			page_data = get_dashboard_data(email_group.name, start=1, page_length=1)
			active_row = next(member for member in data["members"] if member["email"] == active_email)
			member_details = get_document("Email Group Member", name=active_row["name"])

		self.assertEqual(data["counts"]["all"], 2)
		self.assertEqual(data["counts"]["active"], 1)
		self.assertEqual(data["counts"]["unsubscribed"], 1)
		self.assertEqual(data["counts"]["generic"], 1)
		self.assertEqual(data["failed_sources"], 1)
		self.assertEqual(emails, [active_email])
		self.assertEqual([member["email"] for member in generic_data["members"]], [generic_email])
		self.assertEqual(legal_basis_data["total"], 2)
		self.assertEqual(other_legal_basis_data["total"], 0)
		self.assertEqual([member["email"] for member in generic_origin_data["members"]], [generic_email])
		self.assertEqual(unlinked_data["total"], 2)
		self.assertTrue(generic_data["members"][0]["unsubscribed_on"])
		self.assertEqual([member["email"] for member in search_data["members"]], [active_email])
		self.assertEqual(len(page_data["members"]), 1)
		self.assertEqual(page_data["start"], 1)
		self.assertEqual(active_row["legal_basis"], email_group.default_legal_basis)
		self.assertEqual(active_row["legal_basis_source"], "List Default")
		self.assertTrue(active_row["legal_basis_recorded_on"])
		self.assertEqual(active_row["sources"][0]["origin_type"], "Manual")
		self.assertTrue(active_row["sources"][0]["started_on"])
		self.assertEqual(active_row["sources"][0]["started_by"], "Administrator")
		self.assertEqual(member_details["events"][0]["event_type"], "Subscribed")

	# @dokos
	def test_dashboard_marks_common_role_addresses_as_generic(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		email_group = make_email_group(f"Role Addresses {frappe.generate_hash(length=8)}")
		generic_email = f"contact@{frappe.generate_hash(length=8)}.example.com"
		personal_email = f"person.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			email_group.name,
			[generic_email, personal_email],
			origin={"origin_type": "Manual", "active": 1},
		)

		data = get_dashboard_data(email_group.name, category="Generic")

		self.assertEqual(data["counts"]["generic"], 1)
		self.assertEqual([member["email"] for member in data["members"]], [generic_email])
		self.assertTrue(data["members"][0]["generic"])

	# @dokos
	def test_dashboard_data_requires_group_read_permission(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data

		email_group = make_email_group(f"Dashboard Permission {frappe.generate_hash(length=8)}")
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				get_dashboard_data(email_group.name)
		finally:
			frappe.set_user("Administrator")

	# @dokos
	def test_remove_member_creates_list_opposition_and_blocks_readdition(self):
		from frappe.email.doctype.email_group.email_group import (
			get_dashboard_data,
			remove_email_group_members,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members, synchronize_members

		email_group = make_email_group(f"Remove Members {frappe.generate_hash(length=8)}")
		email = f"removed.{frappe.generate_hash(length=8)}@example.com"
		member = add_members(email_group.name, [email])["results"][0]["member"]
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"remove.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Remove Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			result = remove_email_group_members(email_group.name, [member])
			data = get_dashboard_data(email_group.name)
			added = add_members(email_group.name, [email])
			synchronized = synchronize_members(
				email_group.name,
				[{"email": email}],
				origin_type="Dynamic",
			)

		self.assertEqual(result, {"removed": 1})
		self.assertEqual(data["counts"]["active"], 0)
		self.assertEqual(data["counts"]["unsubscribed"], 1)
		self.assertEqual(added["counts"]["excluded"], 1)
		self.assertEqual(synchronized["counts"]["excluded"], 1)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"email": email, "scope": "List", "email_group": email_group.name, "status": "Active"},
			)
		)
		opposition_name = frappe.db.get_value(
			"Email Group Unsubscribe",
			{"email": email, "scope": "List", "email_group": email_group.name},
			"name",
		)
		opposition = frappe.get_doc("Email Group Unsubscribe", opposition_name)
		self.assertEqual(opposition.reason, "Removed by a mailing list manager.")
		member_doc = frappe.get_doc("Email Group Member", member)
		event = next(event for event in member_doc.events if event.reference_name == opposition.name)
		self.assertEqual(event.event_type, "Commercial Opposition")
		self.assertEqual(event.reason, opposition.reason)

	# @dokos
	def test_service_member_removal_requires_reason_and_records_event(self):
		from frappe.email.doctype.email_group.email_group import remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Service removal {frappe.generate_hash(length=8)}")
		group.email_group_type = "Service"
		group.save()
		email = f"service.removed.{frappe.generate_hash(length=8)}@example.com"
		member_name = add_members(group.name, [email])["results"][0]["member"]
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"service.remove.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Service Remove Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			for reason in (None, "   "):
				with self.assertRaises(frappe.ValidationError):
					remove_email_group_members(group.name, [member_name], reason)
			self.assertFalse(
				frappe.db.exists(
					"Email Group Unsubscribe",
					{"email": email, "scope": "List", "email_group": group.name},
				)
			)
			result = remove_email_group_members(group.name, [member_name], "Requested by the member")

		self.assertEqual(result, {"removed": 1})
		opposition_name = frappe.db.get_value(
			"Email Group Unsubscribe",
			{"email": email, "scope": "List", "email_group": group.name},
			"name",
		)
		opposition = frappe.get_doc("Email Group Unsubscribe", opposition_name)
		self.assertEqual(opposition.reason, "Requested by the member")
		member_doc = frappe.get_doc("Email Group Member", member_name)
		event = next(event for event in member_doc.events if event.reference_name == opposition.name)
		self.assertEqual(event.event_type, "Unsubscribed")
		self.assertEqual(event.reason, opposition.reason)
		self.assertEqual(event.reference_doctype, "Email Group Unsubscribe")

	# @dokos
	def test_remove_email_group_members_checks_list_write_and_membership(self):
		from frappe.email.doctype.email_group.email_group import remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members

		target_group = make_email_group(f"Remove Target {frappe.generate_hash(length=8)}")
		other_group = make_email_group(f"Remove Other {frappe.generate_hash(length=8)}")
		other_member = add_members(
			other_group.name,
			[f"other.{frappe.generate_hash(length=8)}@example.com"],
		)["results"][0]["member"]
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"remove.permission.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Remove Permission",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user("Guest"), self.assertRaises(frappe.PermissionError):
			remove_email_group_members(target_group.name, [other_member])
		with self.set_user(manager.name), self.assertRaises(frappe.PermissionError):
			remove_email_group_members(target_group.name, [other_member])

	# @dokos
	def test_add_from_sources_require_group_write_permission(self):
		from frappe.email.doctype.email_group.email_group_resolver import get_add_from_sources

		email_group = make_email_group(f"Add From Source {frappe.generate_hash(length=8)}")
		manager_email = f"add.from.manager.{frappe.generate_hash(length=8)}@example.com"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": manager_email,
				"first_name": "Add From Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		registered_sources = [
			{
				"key": "test_source",
				"label": "Test Source",
				"doctype": "User",
				"reference_doctype": "User",
				"method": "frappe.client.get_list",
			}
		]
		get_hooks = frappe.get_hooks
		with patch(
			"frappe.get_hooks",
			side_effect=lambda hook=None, *args, **kwargs: registered_sources
			if hook == "email_group_add_from_sources"
			else get_hooks(hook, *args, **kwargs),
		):
			with self.set_user(manager.name):
				sources = get_add_from_sources(email_group.name)
			self.assertEqual([source["label"] for source in sources], ["Test Source"])
			frappe.set_user("Guest")
			try:
				with self.assertRaises(frappe.PermissionError):
					get_add_from_sources(email_group.name)
			finally:
				frappe.set_user("Administrator")
