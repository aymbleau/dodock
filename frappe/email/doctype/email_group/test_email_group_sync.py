# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

from rq.job import JobStatus

import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase
from frappe.tests.test_api import FrappeAPITestCase

# @dokos
GET_JOB = "frappe.utils.background_jobs.get_job"


# @dokos
class TestEmailGroupSyncAPI(FrappeAPITestCase):
	# @dokos
	def test_legacy_manual_import_accepts_http_request_with_type_checking(self):
		method = "frappe.email.doctype.email_group.email_group.run_import_now"
		with patch(
			"frappe.email.doctype.email_group.email_group.synchronize_email_group_now",
			return_value={"queued": True, "log_name": "test-log"},
		) as synchronize:
			response = self.post(self.method(method), {"sid": self.sid, "name": "test-group"})

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.json["message"], {"queued": True, "log_name": "test-log"})
		synchronize.assert_called_once_with("test-group")


class TestEmailGroupSync(IntegrationTestCase):
	# @dokos
	def test_direct_manual_sync_rejects_user_without_write_access(self):
		from frappe.email.doctype.email_group.email_group import synchronize_email_group_now

		group = make_email_group(f"Sync Direct Permission {frappe.generate_hash(length=8)}")
		reader = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.direct.reader.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Reader",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		reader.add_roles("Desk User")
		with self.set_user(reader.name), patch("frappe.enqueue") as enqueue:
			self.assertFalse(frappe.has_permission("Email Group", "write", doc=group.name))
			with self.assertRaises(frappe.PermissionError):
				synchronize_email_group_now(group.name)
			enqueue.assert_not_called()
		self.assertFalse(frappe.db.exists("Email Group Sync Log", {"email_group": group.name}))

	# @dokos
	def test_sync_uses_sources_without_running_an_unmatched_legacy_import(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Source With Legacy Config {frappe.generate_hash(length=8)}")
		group.db_set({"import_doctype": "Note", "import_filters": '[["name", "=", "old"]]'})
		self.make_empty_source(group)
		log = self.make_log(group, status="Queued")
		with patch("frappe.email.doctype.email_group.email_group.EmailGroup.import_data") as legacy_import:
			process_email_group_sync_task(group.name, log.name)

		legacy_import.assert_not_called()
		group.reload()
		self.assertEqual(group.import_doctype, "Note")
		self.assertEqual(group.import_filters, '[["name", "=", "old"]]')
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Succeeded")

	# @dokos
	def test_manual_legacy_sync_without_source_fails_without_changing_old_filters(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Manual Legacy No Source {frappe.generate_hash(length=8)}")
		filters = '[["name", "=", "old"]]'
		group.db_set({"import_doctype": "User", "import_filters": filters})
		log = self.make_log(group, status="Queued")
		with patch("frappe.email.doctype.email_group.email_group.EmailGroup.import_data") as legacy_import:
			process_email_group_sync_task(group.name, log.name)

		legacy_import.assert_not_called()
		group.reload()
		log.reload()
		self.assertEqual(log.status, "Failed")
		self.assertIn("Configure a dynamic source", log.error_details)
		self.assertEqual(group.import_doctype, "User")
		self.assertEqual(group.import_filters, filters)

	# @dokos
	def make_empty_source(self, group):
		return frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "User",
				"filters": '[["name", "=", "missing@example.invalid"]]',
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
			}
		).insert()

	# @dokos
	def test_cancelled_delayed_job_does_not_change_state_when_another_job_holds_lock(self):
		from frappe.email.doctype.email_group.email_group import (
			_get_email_group_sync_lock,
			process_email_group_sync_task,
		)

		group = make_email_group(f"Cancelled Delayed Sync {frappe.generate_hash(length=8)}")
		cancelled = self.make_log(group, status="Queued")
		cancelled.db_set("status", "Cancelled")
		lock = _get_email_group_sync_lock(group.name)
		self.assertTrue(lock.acquire(blocking=False))
		try:
			result = process_email_group_sync_task(group.name, cancelled.name)
			self.assertEqual(result["status"], "Cancelled")
			self.assertEqual(
				frappe.db.get_value("Email Group Sync Log", cancelled.name, "status"), "Cancelled"
			)
		finally:
			lock.release()

	# @dokos
	def test_scheduled_sync_requires_a_source_even_without_legacy_import(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Scheduled No Source {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Queued")
		log.db_set("trigger", "Scheduled")
		process_email_group_sync_task(group.name, log.name)

		log.reload()
		self.assertEqual(log.status, "Failed")
		self.assertIn("Configure a dynamic source", log.error_details)

	# @dokos
	def test_scheduled_sync_rejects_responsible_without_group_write_permission(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Scheduled Group Rights {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "User",
				"filters": "[]",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": manager.name,
			}
		).insert()
		manager.remove_roles("Newsletter Manager")
		log = self.make_log(group, status="Queued")
		log.db_set("trigger", "Scheduled")
		process_email_group_sync_task(group.name, log.name)

		self.assertEqual(frappe.db.get_value("Email Group Source", source.name, "last_sync_status"), "Failed")
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Failed")

	# @dokos
	def test_scheduled_sync_succeeds_for_a_permitted_non_admin_responsible(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task
		from frappe.email.doctype.email_group.test_utils import make_contact

		suffix = frappe.generate_hash(length=8)
		group = make_email_group(f"Scheduled Source Manager {suffix}")
		manager = self.make_manager()
		contact = make_contact("Scheduled Source", email=f"scheduled.{suffix}@example.invalid")
		frappe.share.add("Contact", contact.name, manager.name, read=1)
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "Contact",
				"filters": frappe.as_json([["name", "=", contact.name]]),
				"contact_discovery": "Contact",
				"selection_mode": "Primary Contact",
				"responsible_user": manager.name,
			}
		).insert()
		log = self.make_log(group, status="Queued")
		log.db_set("trigger", "Scheduled")

		process_email_group_sync_task(group.name, log.name)

		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Succeeded")
		self.assertEqual(
			frappe.db.get_value("Email Group Source", source.name, "last_sync_status"), "Succeeded"
		)
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": group.name, "email": contact.email_id})
		)
		member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": contact.email_id})
		origin = next(row for row in member.sources if row.source == source.name)
		self.assertEqual(origin.origin_type, "Dynamic")
		self.assertEqual(origin.started_by, manager.name)
		self.assertTrue(origin.started_on)
		self.assertEqual(frappe.parse_json(origin.filter_snapshot), [["name", "=", contact.name]])
		self.assertEqual(member.legal_basis_source, "List Default")
		self.assertEqual(frappe.session.user, "Administrator")
		# @dokos
		source.db_set("filters", '[["name", "=", "missing"]]')
		second_log = self.make_log(group, status="Queued")
		second_log.db_set("trigger", "Scheduled")
		process_email_group_sync_task(group.name, second_log.name)
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", second_log.name, "status"), "Succeeded")
		self.assertEqual(
			frappe.db.get_value(
				"Email Group Member",
				{"email_group": group.name, "email": contact.email_id},
				"membership_status",
			),
			"Inactive",
		)
		member.reload()
		origin = next(row for row in member.sources if row.source == source.name)
		self.assertFalse(origin.active)
		self.assertEqual(origin.started_by, manager.name)
		self.assertEqual(frappe.parse_json(origin.filter_snapshot), [["name", "=", contact.name]])

	# @dokos
	def test_scheduled_sync_preserves_members_when_a_source_document_becomes_inaccessible(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		suffix = frappe.generate_hash(length=8)
		group = make_email_group(f"Scheduled Lost Access {suffix}")
		manager = self.make_manager()
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.lost.access.{suffix}@example.invalid",
				"first_name": "Sync Lost Access",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "User",
				"filters": frappe.as_json([["name", "=", user.name]]),
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
			}
		).insert()
		first_log = self.make_log(group, status="Queued")
		first_log.db_set("trigger", "Scheduled")
		process_email_group_sync_task(group.name, first_log.name)
		member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": user.email})
		self.assertEqual(member.membership_status, "Active")
		source.db_set("responsible_user", manager.name)
		second_log = self.make_log(group, status="Queued")
		second_log.db_set("trigger", "Scheduled")
		get_list = frappe.get_list
		has_permission = frappe.has_permission

		def filtered_list(doctype, *args, **kwargs):
			if doctype == "User" and frappe.session.user == manager.name:
				return []
			return get_list(doctype, *args, **kwargs)

		def denied_document(doctype, *args, **kwargs):
			if doctype == "User" and kwargs.get("doc") == user.name and frappe.session.user == manager.name:
				return False
			return has_permission(doctype, *args, **kwargs)

		with (
			patch("frappe.get_list", side_effect=filtered_list),
			patch("frappe.has_permission", side_effect=denied_document),
		):
			process_email_group_sync_task(group.name, second_log.name)

		member.reload()
		self.assertEqual(member.membership_status, "Active")
		self.assertTrue(any(origin.source == source.name and origin.active for origin in member.sources))
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", second_log.name, "status"), "Failed")
		# @dokos
		error = frappe.db.get_value("Email Group Source", source.name, "last_sync_error")
		self.assertTrue(
			"no longer accessible" in error
			or "The user running the synchronization lacks permission to access this source or its records." in error
		)

	# @dokos
	def test_scheduled_sources_use_each_responsible_users_permissions(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Scheduled Source Rights {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		self.assertFalse(frappe.has_permission("Personal Data Deletion Request", "read", user=manager.name))
		base = {
			"doctype": "Email Group Source",
			"email_group": group.name,
			"filters": "[]",
			"contact_discovery": "None",
			"selection_mode": "Direct Email",
			"generic_email_field": "email",
		}
		allowed = frappe.get_doc(
			{
				**base,
				"source_doctype": "User",
				"filters": '[["name", "=", "missing"]]',
				"responsible_user": "Administrator",
			}
		).insert()
		denied = frappe.get_doc(
			{**base, "source_doctype": "Personal Data Deletion Request", "responsible_user": manager.name}
		).insert()
		log = self.make_log(group, status="Queued")
		log.db_set("trigger", "Scheduled")

		process_email_group_sync_task(group.name, log.name)

		self.assertEqual(frappe.session.user, "Administrator")
		self.assertEqual(
			frappe.db.get_value("Email Group Source", allowed.name, "last_sync_status"), "Succeeded"
		)
		self.assertEqual(frappe.db.get_value("Email Group Source", denied.name, "last_sync_status"), "Failed")
		log.reload()
		self.assertEqual(log.status, "Failed")
		self.assertEqual(log.errors, 1)
		# @dokos
		error = frappe.db.get_value("Email Group Source", denied.name, "last_sync_error")
		self.assertTrue(
			"PermissionError" in error
			or "The user running the synchronization lacks permission to access this source or its records." in error
		)

	# @dokos
	def test_scheduled_retry_still_checks_source_responsible(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Scheduled Retry Rights {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "Personal Data Deletion Request",
				"filters": "[]",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": manager.name,
			}
		).insert()
		log = self.make_log(group, status="Queued")
		log.db_set({"trigger": "Retry", "scheduled_for": "2026-10-08"})

		process_email_group_sync_task(group.name, log.name)

		self.assertEqual(frappe.db.get_value("Email Group Source", source.name, "last_sync_status"), "Failed")
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Failed")

	# @dokos
	def test_scheduled_source_rejects_a_missing_or_disabled_responsible(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Scheduled Source User {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "User",
				"filters": "[]",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": manager.name,
			}
		).insert()
		manager.db_set("enabled", 0)
		for responsible in (manager.name, None, "missing@example.invalid"):
			with self.subTest(responsible=responsible):
				source.db_set("responsible_user", responsible)
				log = self.make_log(group, status="Queued")
				log.db_set("trigger", "Scheduled")
				process_email_group_sync_task(group.name, log.name)
				self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Failed")
				self.assertIn(
					"enabled responsible user",
					frappe.db.get_value("Email Group Source", source.name, "last_sync_error"),
				)

	# @dokos
	def test_scheduled_legacy_import_requires_a_configured_source(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Scheduled Legacy Source {frappe.generate_hash(length=8)}")
		group.db_set("import_doctype", "User")
		log = self.make_log(group, status="Queued")
		log.db_set("trigger", "Scheduled")
		with patch("frappe.email.doctype.email_group.email_group.EmailGroup.import_data") as legacy_import:
			process_email_group_sync_task(group.name, log.name)

		legacy_import.assert_not_called()
		log.reload()
		self.assertEqual(log.status, "Failed")
		self.assertIn("Configure a dynamic source", log.error_details)

	# @dokos
	def test_running_rq_job_is_not_interrupted_due_to_age(self):
		from frappe.email.doctype.email_group.email_group import mark_stale_email_group_syncs

		group = make_email_group(f"Long Running Sync {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Running")
		log.db_set("started_at", frappe.utils.now_datetime() - timedelta(days=2))
		job = self.link_job(log, JobStatus.STARTED)
		with patch(GET_JOB, return_value=job):
			mark_stale_email_group_syncs(group.name)
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Running")

	# @dokos
	def test_manual_sync_cannot_read_a_source_without_permission(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Sync Source Permission {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "Personal Data Deletion Request",
				"filters": "[]",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": manager.name,
			}
		).insert()
		log = self.make_log(group, status="Queued")
		with self.set_user(manager.name):
			self.assertFalse(frappe.has_permission("Personal Data Deletion Request", "read"))
			process_email_group_sync_task(group.name, log.name)

		source.reload()
		log.reload()
		self.assertEqual(source.last_sync_status, "Failed")
		self.assertEqual(log.status, "Failed")
		self.assertEqual(frappe.db.count("Email Group Member", {"email_group": group.name}), 0)

	# @dokos
	def test_source_failure_keeps_existing_members_and_records_source_error(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		suffix = frappe.generate_hash(length=8)
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.source.{suffix}@example.com",
				"first_name": "Sync Source",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		group = make_email_group(f"Sync Source Failure {suffix}")
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "User",
				"filters": frappe.as_json([["name", "=", user.name]]),
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
			}
		).insert()
		process_email_group_sync_task(group.name, self.make_log(group, status="Queued").name)
		member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": user.email})
		self.assertEqual(member.membership_status, "Active")

		source.db_set("filters", "{")
		log = self.make_log(group, status="Queued")
		process_email_group_sync_task(group.name, log.name)
		source.reload()
		log.reload()
		member.reload()

		self.assertEqual(source.last_sync_status, "Failed")
		self.assertTrue(source.last_sync_error)
		self.assertEqual(log.status, "Failed")
		self.assertEqual(log.errors, 1)
		self.assertEqual(member.membership_status, "Active")
		self.assertTrue(any(origin.source == source.name and origin.active for origin in member.sources))
		self.assertTrue(
			frappe.db.exists(
				"Error Log", {"reference_doctype": "Email Group Source", "reference_name": source.name}
			)
		)

	# @dokos
	def test_worker_unavailable_preserves_a_queued_job_until_it_can_resume(self):
		from frappe.email.doctype.email_group.email_group import mark_stale_email_group_syncs

		group = make_email_group(f"Sync Worker Offline {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Queued")
		job = self.link_job(log, JobStatus.QUEUED)
		with patch(GET_JOB, return_value=job):
			mark_stale_email_group_syncs(group.name)
			self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Queued")
			frappe.db.set_value(
				"Email Group Sync Log",
				log.name,
				"creation",
				frappe.utils.now_datetime() - timedelta(days=2),
				update_modified=False,
			)
			mark_stale_email_group_syncs(group.name)

		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Queued")

	# @dokos
	def test_delayed_job_does_not_restart_an_interrupted_synchronization(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Sync Interrupted Job {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Interrupted")
		result = process_email_group_sync_task(group.name, log.name)

		self.assertEqual(result["status"], "Interrupted")
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Interrupted")

	# @dokos
	def test_scheduler_waits_until_six_and_does_not_queue_twice(self):
		from frappe.email.doctype.email_group.email_group import schedule_due_email_group_syncs

		group = make_email_group(f"Sync Six AM {frappe.generate_hash(length=8)}")
		group.db_set({"auto_update": 1, "daily_sync_time": "06:00:00"})
		with (
			patch("frappe.utils.get_datetime_in_timezone", return_value=datetime(2026, 10, 8, 5, 59)) as now,
			patch("frappe.utils.get_system_timezone", return_value="Europe/Paris"),
			patch("frappe.email.doctype.email_group.email_group.queue_email_group_sync") as queue_sync,
		):
			schedule_due_email_group_syncs()
			self.assertNotIn(((group.name,), {"trigger": "Scheduled"}), queue_sync.call_args_list)
			now.return_value = datetime(2026, 10, 8, 6, 0)
			schedule_due_email_group_syncs()
			queue_sync.assert_any_call(group.name, trigger="Scheduled")
			log = self.make_log(group)
			log.db_set({"trigger": "Scheduled", "scheduled_for": "2026-10-08"})
			queue_sync.reset_mock()
			now.return_value = datetime(2026, 10, 8, 10, 0)
			schedule_due_email_group_syncs()
			self.assertNotIn(((group.name,), {"trigger": "Scheduled"}), queue_sync.call_args_list)

	# @dokos
	def test_legacy_manual_import_uses_the_shared_queue_and_checks_permissions(self):
		from frappe.email.doctype.email_group.email_group import run_import_now

		group = make_email_group(f"Sync Legacy {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		with self.set_user(manager.name), patch("frappe.enqueue") as enqueue:
			result = run_import_now(group.name)

		self.assertTrue(result["queued"])
		self.assertEqual(enqueue.call_count, 1)
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", result["log_name"], "trigger"), "Manual")

		reader = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.legacy.reader.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Reader",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		reader.add_roles("Desk User")
		with self.set_user(reader.name), self.assertRaises(frappe.PermissionError):
			run_import_now(group.name)

	# @dokos
	def test_unexpected_sync_error_rolls_back_changes_and_records_failure(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Sync Failure {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Queued")

		def fail_after_change(_email_group):
			frappe.db.set_value("Email Group", group.name, "title", "Partial change")
			raise RuntimeError("Unexpected synchronization error")

		with patch(
			"frappe.email.doctype.email_group_source.email_group_source.synchronize_sources",
			side_effect=fail_after_change,
		):
			result = process_email_group_sync_task(group.name, log.name)

		log.reload()
		self.assertEqual(result["status"], "Failed")
		self.assertEqual(log.status, "Failed")
		self.assertIn("Unexpected synchronization error", log.error_details)
		self.assertEqual(frappe.db.get_value("Email Group", group.name, "title"), group.title)

	# @dokos
	def make_manager(self):
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		return manager

	# @dokos
	def make_log(self, email_group, status="Succeeded"):
		return frappe.get_doc(
			{
				"doctype": "Email Group Sync Log",
				"email_group": email_group.name,
				"trigger": "Manual",
				"status": status,
				"details": '{"sources": []}',
			}
		).insert()

	# @dokos: v5 syncs are plain RQ jobs (no Background Task DocType), so tests fake the job.
	def link_job(self, log, status):
		log.db_set("background_task_id", f"email_group_sync::{log.name}")
		return SimpleNamespace(
			id=f"site||email_group_sync||{log.name}", get_status=lambda refresh=False: status, cancel=Mock()
		)

	# @dokos
	def test_newsletter_manager_can_queue_manual_sync_once(self):
		from frappe.email.doctype.email_group.email_group import synchronize_email_group_now

		group = make_email_group(f"Sync Queue {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		with patch(
			"frappe.enqueue",
		) as enqueue:
			with self.set_user(manager.name):
				first = synchronize_email_group_now(group.name)
				second = synchronize_email_group_now(group.name)

		self.assertTrue(first["queued"])
		self.assertFalse(second["queued"])
		self.assertEqual(enqueue.call_count, 1)
		self.assertEqual(frappe.db.count("Email Group Sync Log", {"email_group": group.name}), 1)

	# @dokos
	def test_sync_log_list_is_limited_to_five_and_detail_is_permission_checked(self):
		from frappe.email.doctype.email_group.email_group import (
			get_email_group_sync_log,
			get_email_group_sync_logs,
		)

		group = make_email_group(f"Sync History {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		logs = [self.make_log(group) for _ in range(6)]
		with self.set_user(manager.name):
			recent = get_email_group_sync_logs(group.name)
			detail = get_email_group_sync_log(logs[-1].name)

		self.assertEqual(len(recent), 5)
		self.assertEqual(detail["email_group"], group.name)
		self.assertEqual(detail["details"], '{"sources": []}')

		reader = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.reader.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Reader",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		reader.add_roles("Desk User")
		with self.set_user(reader.name), self.assertRaises(frappe.PermissionError):
			get_email_group_sync_logs(group.name)

	# @dokos
	def test_retry_requeues_a_failed_sync_log(self):
		from frappe.email.doctype.email_group.email_group import retry_email_group_sync

		group = make_email_group(f"Sync Retry {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		log = self.make_log(group, status="Failed")
		log.db_set({"trigger": "Scheduled", "scheduled_for": "2026-10-08"})
		with patch(
			"frappe.enqueue",
		):
			with self.set_user(manager.name):
				result = retry_email_group_sync(log.name)

		self.assertTrue(result["queued"])
		self.assertNotEqual(result["log_name"], log.name)
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Failed")
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", result["log_name"], "trigger"), "Retry")
		self.assertEqual(
			frappe.db.get_value("Email Group Sync Log", result["log_name"], "retry_of"), log.name
		)
		self.assertEqual(
			frappe.db.get_value("Email Group Sync Log", result["log_name"], "scheduled_for"),
			date(2026, 10, 8),
		)

	# @dokos
	def test_stopped_job_updates_sync_log_and_remains_in_history(self):
		from frappe.email.doctype.email_group.email_group import get_email_group_sync_logs

		group = make_email_group(f"Sync Cancelled History {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		log = self.make_log(group, status="Running")
		job = self.link_job(log, JobStatus.STOPPED)

		with self.set_user(manager.name), patch(GET_JOB, return_value=job):
			runs = get_email_group_sync_logs(group.name)

		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Cancelled")
		self.assertEqual(runs[0].name, log.name)
		self.assertEqual(runs[0].status, "Cancelled")
		self.assertFalse(runs[0].can_cancel)
		self.assertFalse(any(run.status in ("Queued", "Running") for run in runs))

	# @dokos
	def test_active_job_is_offered_for_cancellation(self):
		from frappe.email.doctype.email_group.email_group import get_email_group_sync_logs

		group = make_email_group(f"Sync Can Cancel {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		log = self.make_log(group, status="Running")
		job = self.link_job(log, JobStatus.STARTED)

		with self.set_user(manager.name), patch(GET_JOB, return_value=job):
			runs = get_email_group_sync_logs(group.name)

		self.assertTrue(runs[0].can_cancel)

	# @dokos
	def test_newsletter_manager_can_cancel_list_syncs_owned_by_another_user_or_scheduler(self):
		from frappe.email.doctype.email_group.email_group import cancel_email_group_sync

		group = make_email_group(f"Sync Cancel {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		for status, job_status in (("Queued", JobStatus.QUEUED), ("Running", JobStatus.STARTED)):
			log = self.make_log(group, status=status)
			log.db_set("trigger", "Scheduled")
			job = self.link_job(log, job_status)
			with (
				self.set_user(manager.name),
				patch(GET_JOB, return_value=job) as get_job,
				patch("rq.command.send_stop_job_command") as stop_job,
			):
				result = cancel_email_group_sync(log.name)

			self.assertTrue(result["cancelled"])
			self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Cancelled")
			get_job.assert_called_with(f"email_group_sync::{log.name}")
			if job_status == JobStatus.STARTED:
				stop_job.assert_called_once()
				self.assertEqual(stop_job.call_args.kwargs["job_id"], job.id)
				job.cancel.assert_not_called()
			else:
				stop_job.assert_not_called()
				job.cancel.assert_called_once()

	# @dokos
	def test_user_without_group_write_cannot_cancel_sync(self):
		from frappe.email.doctype.email_group.email_group import cancel_email_group_sync

		group = make_email_group(f"Sync Cancel Permission {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Queued")
		job = self.link_job(log, JobStatus.QUEUED)
		reader = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.cancel.reader.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Reader",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		reader.add_roles("Desk User")

		with (
			self.set_user(reader.name),
			patch(GET_JOB, return_value=job),
			self.assertRaises(frappe.PermissionError),
		):
			cancel_email_group_sync(log.name)

		job.cancel.assert_not_called()

	# @dokos
	def test_sync_cancellation_rejects_a_job_queued_for_another_log(self):
		from frappe.email.doctype.email_group.email_group import cancel_email_group_sync

		group = make_email_group(f"Sync Cancel Target {frappe.generate_hash(length=8)}")
		other_group = make_email_group(f"Sync Cancel Other {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		other_log = self.make_log(other_group, status="Queued")
		log = self.make_log(group, status="Queued")
		log.db_set("background_task_id", f"email_group_sync::{other_log.name}")

		with (
			self.set_user(manager.name),
			patch(GET_JOB) as get_job,
			self.assertRaises(frappe.ValidationError),
		):
			cancel_email_group_sync(log.name)

		get_job.assert_not_called()

	# @dokos
	def test_finished_job_cannot_be_cancelled(self):
		from frappe.email.doctype.email_group.email_group import cancel_email_group_sync

		group = make_email_group(f"Sync Cancel Finished {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		log = self.make_log(group, status="Running")
		job = self.link_job(log, JobStatus.FINISHED)

		with (
			self.set_user(manager.name),
			patch(GET_JOB, return_value=job),
			self.assertRaises(frappe.ValidationError),
		):
			cancel_email_group_sync(log.name)

		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Running")

	# @dokos
	def test_retry_requeues_a_cancelled_sync_log(self):
		from frappe.email.doctype.email_group.email_group import retry_email_group_sync

		group = make_email_group(f"Sync Retry Cancelled {frappe.generate_hash(length=8)}")
		manager = self.make_manager()
		log = self.make_log(group, status="Queued")
		log.db_set("status", "Cancelled")
		with patch("frappe.enqueue"), self.set_user(manager.name):
			result = retry_email_group_sync(log.name)

		self.assertTrue(result["queued"])
		self.assertEqual(
			frappe.db.get_value("Email Group Sync Log", result["log_name"], "retry_of"), log.name
		)
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Cancelled")

	# @dokos
	def test_stale_sync_without_cancelled_task_remains_interrupted(self):
		from frappe.email.doctype.email_group.email_group import mark_stale_email_group_syncs

		group = make_email_group(f"Sync Stale {frappe.generate_hash(length=8)}")
		log = self.make_log(group, status="Running")
		frappe.db.set_value(
			"Email Group Sync Log",
			log.name,
			"creation",
			frappe.utils.now_datetime() - timedelta(days=2),
			update_modified=False,
		)

		mark_stale_email_group_syncs(group.name)

		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Interrupted")

	# @dokos
	def test_scheduler_uses_site_local_time_and_catches_up_after_configured_time(self):
		from frappe.email.doctype.email_group.email_group import schedule_due_email_group_syncs

		group = make_email_group(f"Sync Schedule {frappe.generate_hash(length=8)}")
		group.db_set({"auto_update": 1, "daily_sync_time": "06:00:00"})
		local_now = datetime(2026, 10, 8, 6, 4)
		with (
			patch("frappe.utils.get_datetime_in_timezone", return_value=local_now),
			patch("frappe.utils.get_system_timezone", return_value="Europe/Paris"),
			patch("frappe.email.doctype.email_group.email_group.queue_email_group_sync") as queue_sync,
		):
			schedule_due_email_group_syncs()

		queue_sync.assert_any_call(group.name, trigger="Scheduled")

	# @dokos
	def test_scheduled_run_records_the_site_local_date(self):
		from frappe.email.doctype.email_group.email_group import queue_email_group_sync

		group = make_email_group(f"Sync Scheduled Date {frappe.generate_hash(length=8)}")
		local_now = datetime(2026, 10, 8, 6, 0)
		with (
			patch("frappe.utils.get_datetime_in_timezone", return_value=local_now),
			patch("frappe.utils.get_system_timezone", return_value="Europe/Paris"),
			patch(
				"frappe.enqueue",
			),
		):
			result = queue_email_group_sync(group.name, trigger="Scheduled")

		self.assertTrue(result["queued"])
		self.assertEqual(
			frappe.db.get_value("Email Group Sync Log", result["log_name"], "scheduled_for"),
			date(2026, 10, 8),
		)

	# @dokos
	def test_processing_writes_a_complete_success_log(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		group = make_email_group(f"Sync Process {frappe.generate_hash(length=8)}")
		# @dokos
		self.make_empty_source(group)
		log = self.make_log(group, status="Queued")
		process_email_group_sync_task(group.name, log.name)
		log.reload()

		self.assertEqual(log.status, "Succeeded")
		self.assertIsNotNone(log.started_at)
		self.assertIsNotNone(log.ended_at)
		self.assertEqual((log.entries, log.exits, log.exclusions, log.errors), (0, 0, 0, 0))

	# @dokos
	def test_processing_recovers_the_lock_of_a_killed_sync(self):
		from frappe.email.doctype.email_group.email_group import (
			_get_email_group_sync_lock,
			process_email_group_sync_task,
		)

		group = make_email_group(f"Sync Stale Lock {frappe.generate_hash(length=8)}")
		# @dokos
		self.make_empty_source(group)
		# A cancelled run was killed before its `finally`: its lock is still held.
		self.make_log(group, status="Queued").db_set("status", "Cancelled")
		killed = _get_email_group_sync_lock(group.name)
		self.assertTrue(killed.acquire(blocking=False))
		retry = self.make_log(group, status="Queued")

		process_email_group_sync_task(group.name, retry.name)

		self.assertEqual(frappe.db.get_value("Email Group Sync Log", retry.name, "status"), "Succeeded")
		self.assertFalse(killed.locked(), "The retry must release the lock it took over.")

	# @dokos
	def test_processing_waits_for_a_live_sync_lock(self):
		from frappe.email.doctype.email_group.email_group import (
			_get_email_group_sync_lock,
			process_email_group_sync_task,
		)

		group = make_email_group(f"Sync Live Lock {frappe.generate_hash(length=8)}")
		self.make_log(group, status="Running")
		holder = _get_email_group_sync_lock(group.name)
		self.assertTrue(holder.acquire(blocking=False))
		log = self.make_log(group, status="Queued")
		try:
			result = process_email_group_sync_task(group.name, log.name)
		finally:
			holder.release()

		self.assertEqual(result, {"status": "Interrupted"})
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Interrupted")

	# @dokos
	def test_processing_logs_entries_exclusions_and_removed_origins(self):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task
		from frappe.email.doctype.email_group.email_group_service import create_opposition

		group = make_email_group(f"Sync Counts {frappe.generate_hash(length=8)}")
		entry_user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.entry.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Entry",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		excluded_user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sync.excluded.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Sync Excluded",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		create_opposition(excluded_user.email, scope="List", email_group=group.name)
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": "User",
				"filters": frappe.as_json([["name", "in", [entry_user.name, excluded_user.name]]]),
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
			}
		).insert()
		first_log = self.make_log(group, status="Queued")
		process_email_group_sync_task(group.name, first_log.name)
		first_log.reload()

		self.assertEqual(first_log.status, "Succeeded")
		self.assertEqual(first_log.entries, 1)
		self.assertEqual(first_log.exclusions, 1)
		self.assertEqual(first_log.errors, 0)

		source.filters = frappe.as_json([["name", "=", "missing-user"]])
		source.save()
		second_log = self.make_log(group, status="Queued")
		process_email_group_sync_task(group.name, second_log.name)
		second_log.reload()

		self.assertEqual(second_log.exits, 1)

	# @dokos
	def test_saved_import_source_preserves_generic_fallback_choice(self):
		from frappe.email.doctype.email_group.email_group import save_import_source_config

		group = make_email_group(f"Source Fallback {frappe.generate_hash(length=8)}")
		filters = [["User", "name", "=", "Administrator"]]
		with_fallback = save_import_source_config(group.name, "User", filters)
		without_fallback = save_import_source_config(
			group.name, "User", filters, allow_generic_fallback=False
		)
		self.assertNotEqual(with_fallback, without_fallback)
		self.assertTrue(frappe.db.get_value("Email Group Source", with_fallback, "generic_email_field"))
		self.assertFalse(frappe.db.get_value("Email Group Source", without_fallback, "generic_email_field"))
		self.assertEqual(
			without_fallback,
			save_import_source_config(group.name, "User", filters, allow_generic_fallback=False),
		)

	# @dokos
	def test_saved_import_configuration_is_synchronized_as_a_source(self):
		from frappe.email.doctype.email_group.email_group import (
			process_email_group_sync_task,
			save_import_source_config,
		)

		suffix = frappe.generate_hash(length=8)
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"source.import.{suffix}@example.com",
				"first_name": "Source Import",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		group = make_email_group(f"Form Import Source {suffix}")
		manager = self.make_manager()
		filters = [["User", "name", "=", user.name]]
		with self.set_user(manager.name):
			source_name = save_import_source_config(group.name, "User", filters)

		source = frappe.get_doc("Email Group Source", source_name)
		self.assertEqual(source.email_group, group.name)
		self.assertEqual(source.source_doctype, "User")
		self.assertEqual(source.contact_discovery, "Dynamic Link")
		self.assertEqual(source.selection_mode, "Primary Contact")
		self.assertEqual(frappe.db.count("Email Group Source", {"email_group": group.name}), 1)

		with self.set_user(manager.name):
			second_source_name = save_import_source_config(
				group.name, "User", [["User", "name", "=", "missing-user"]]
			)
		self.assertNotEqual(second_source_name, source_name)
		self.assertEqual(frappe.db.count("Email Group Source", {"email_group": group.name}), 2)

		with self.set_user(manager.name):
			repeated_source_name = save_import_source_config(group.name, "User", filters)
		self.assertEqual(repeated_source_name, source_name)
		self.assertEqual(frappe.db.count("Email Group Source", {"email_group": group.name}), 2)
		group.reload()
		self.assertFalse(group.import_doctype)
		self.assertFalse(group.import_filters)
		self.assertEqual(group.membership_mode, "Dynamic")
		self.assertTrue(group.auto_update)
		log = self.make_log(group, status="Queued")
		process_email_group_sync_task(group.name, log.name)
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": group.name, "email": user.email})
		)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Member Source",
				{
					"reference_doctype": "User",
					"reference_name": user.name,
					"source": source_name,
					"origin_type": "Dynamic",
				},
			)
		)

	# @dokos
	def test_new_source_preserves_legacy_configuration_and_existing_responsible(self):
		from frappe.email.doctype.email_group.email_group import save_import_source_config

		group = make_email_group(f"Source Legacy Preservation {frappe.generate_hash(length=8)}")
		group.db_set({"import_doctype": "Contact", "import_filters": '[["name", "=", "old"]]'})
		manager = self.make_manager()
		filters = [["User", "enabled", "=", 1]]
		with self.set_user(manager.name):
			source_name = save_import_source_config(group.name, "User", filters)
		with self.set_user("Administrator"):
			repeated = save_import_source_config(group.name, "User", filters)

		group.reload()
		self.assertEqual(group.import_doctype, "Contact")
		self.assertEqual(group.import_filters, '[["name", "=", "old"]]')
		self.assertEqual(repeated, source_name)
		self.assertEqual(
			frappe.db.get_value("Email Group Source", source_name, "responsible_user"), manager.name
		)
