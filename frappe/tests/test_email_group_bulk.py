# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group.email_group_resolver import (
	add_candidate_selection,
	check_doctype_eligibility,
	get_matching_document_names,
	preview_candidates,
)
from frappe.email.doctype.email_group.email_group_service import create_opposition
from frappe.email.doctype.email_group.test_utils import make_contact, make_email_group
from frappe.tests import IntegrationTestCase


# @dokos
class TestEmailGroupBulk(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.enterContext(
			patch(
				"frappe.email.doctype.email_group.email_group_resolver.BULK_ADD_BACKGROUND_THRESHOLD", 100000
			)
		)
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.group = make_email_group(f"_Test Bulk {frappe.generate_hash(length=8)}")
		self.reader = (
			frappe.get_doc(
				{
					"doctype": "User",
					"email": f"bulk.reader.{frappe.generate_hash(length=8)}@example.com",
					"first_name": "Bulk Reader",
					"send_welcome_email": 0,
					"roles": [{"role": "Desk User"}, {"role": "Newsletter Manager"}],
				}
			)
			.insert()
			.name
		)
		frappe.set_user(self.reader)

	def contact(self, email=None, note=None):
		return make_contact(
			"Bulk",
			email=email,
			links=[{"link_doctype": "Note", "link_name": note.name}] if note else [],
		)

	def note(self):
		return frappe.get_doc({"doctype": "Note", "title": f"Bulk {frappe.generate_hash(length=8)}"}).insert()

	def references(self, *docs):
		return [{"reference_doctype": doc.doctype, "reference_name": doc.name} for doc in docs]

	# @dokos
	def test_large_preview_is_queued_and_job_is_restricted(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver

		contact = self.contact(f"preview-{frappe.generate_hash(length=8)}@example.com")
		with patch.object(resolver, "BULK_PREVIEW_BACKGROUND_THRESHOLD", 1), patch("frappe.enqueue") as enqueue:
			result = resolver.start_candidate_preview(self.references(contact), self.group.name)
		self.assertTrue(result["queued"])
		arguments = enqueue.call_args.kwargs["arguments"]
		self.assertEqual(arguments["email_group"], self.group.name)
		with patch("frappe.utils.background_jobs.get_job") as get_job:
			job = get_job.return_value
			job.kwargs = {"method": resolver.BULK_PREVIEW_JOB_METHOD, "user": self.reader,
				"kwargs": {"arguments": arguments}}
			job.get_status.return_value = "started"
			job.meta = {"preview_progress": {"processed": 25, "total": 100}}
			with patch.object(resolver, "candidate_selection_job_has_live_execution", return_value=True):
				status = resolver.get_candidate_preview_job(self.group.name, result["job_id"])
			self.assertEqual(status["progress"], {"processed": 25, "total": 100})
			job.get_status.return_value = "finished"
			job.return_value.return_value = {"results": [{"email": "test@example.com"}]}
			self.assertEqual(resolver.get_candidate_preview_job(self.group.name, result["job_id"])["status"], "finished")
			job.kwargs["user"] = "another@example.com"
			with self.assertRaises(frappe.PermissionError):
				resolver.get_candidate_preview_job(self.group.name, result["job_id"])
			job.kwargs["user"] = self.reader
			job.kwargs["kwargs"]["arguments"]["email_group"] = "another group"
			with self.assertRaises(frappe.PermissionError):
				resolver.get_candidate_preview_job(self.group.name, result["job_id"])

	# @dokos
	def test_background_preview_matches_regular_preview_and_reports_progress(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver

		email = f"preview-{frappe.generate_hash(length=8)}@example.com"
		contacts = [self.contact(email), self.contact(email)]
		arguments = {"references": self.references(*contacts), "email_group": self.group.name}
		expected = resolver.preview_candidates(**arguments, sample_limit=200)
		with patch("rq.get_current_job") as current_job:
			current_job.return_value.meta = {}
			result = resolver.run_background_candidate_preview(arguments)
		self.assertEqual(result, expected)
		self.assertEqual(current_job.return_value.meta["preview_progress"], {"processed": 2, "total": 2})
		self.assertEqual(result["counts"]["admissible"], 1)
		self.assertEqual(result["counts"]["duplicate"], 1)

	# @dokos
	def test_large_selection_is_queued_and_rechecks_access(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver

		contacts = [self.contact(f"queue-{frappe.generate_hash(length=8)}@example.com") for _ in range(2)]
		with patch.object(resolver, "BULK_ADD_BACKGROUND_THRESHOLD", 2), patch("frappe.enqueue") as enqueue:
			result = add_candidate_selection(self.references(*contacts), self.group.name, [])
		self.assertTrue(result["queued"])
		self.assertEqual(enqueue.call_args.kwargs["arguments"]["email_group"], self.group.name)
		with patch("frappe.utils.background_jobs.get_job") as get_job:
			get_job.return_value.kwargs = {
				"method": resolver.BULK_ADD_JOB_METHOD,
				"user": "another@example.com",
				"kwargs": {"arguments": {"email_group": self.group.name}},
			}
			with self.assertRaises(frappe.PermissionError):
				resolver.get_candidate_selection_job(self.group.name, result["job_id"])
			get_job.return_value.kwargs["user"] = self.reader
			get_job.return_value.get_status.return_value = "finished"
			get_job.return_value.return_value.return_value = {"summary": {"added": 0}}
			self.assertEqual(
				resolver.get_candidate_selection_job(self.group.name, result["job_id"])["status"], "finished"
			)
			get_job.return_value.get_status.return_value = "failed"
			self.assertEqual(
				resolver.get_candidate_selection_job(self.group.name, result["job_id"])["status"], "failed"
			)
		with patch.object(resolver, "BULK_ADD_BACKGROUND_THRESHOLD", 2), patch("frappe.enqueue") as enqueue:
			result = add_candidate_selection([], self.group.name, ["one@example.com", "two@example.com"])
		self.assertTrue(result["queued"])
		enqueue.assert_called_once()

	# @dokos
	def test_background_status_distinguishes_live_and_uncertain_execution(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver

		with patch("frappe.utils.background_jobs.get_job") as get_job:
			job = get_job.return_value
			job.id = "site||email_group_add_test"
			job.kwargs = {
				"method": resolver.BULK_ADD_JOB_METHOD,
				"user": self.reader,
				"kwargs": {"arguments": {"email_group": self.group.name}},
			}
			job.get_status.return_value = "started"
			job.execution_registry.key = "executions"
			job.started_job_registry.key = "started"
			job.connection.zrange.return_value = [b"execution"]
			job.connection.zscore.return_value = datetime.now(UTC).timestamp() + 90

			def get_status():
				return resolver.get_candidate_selection_job(self.group.name, "email_group_add_test")

			self.assertEqual(get_status()["status"], "started")
			job.connection.zscore.return_value = datetime.now(UTC).timestamp() - 1
			self.assertEqual(get_status()["status"], "uncertain")
			job.connection.zrange.return_value = []
			job.started_at = datetime.now(UTC)
			self.assertEqual(get_status()["status"], "started")
			job.started_at -= timedelta(seconds=31)
			self.assertEqual(get_status()["status"], "uncertain")
			job.started_at = None
			self.assertEqual(get_status()["status"], "uncertain")
			job.get_status.side_effect = ["started", "finished"]
			job.return_value.return_value = {"summary": {"added": 1}}
			self.assertEqual(get_status()["status"], "finished")

	# @dokos
	def test_background_execution_uses_rq_registry_expiry(self):
		from rq.job import Job

		from frappe.email.doctype.email_group.email_group_resolver import (
			candidate_selection_job_has_live_execution,
		)
		from frappe.utils.background_jobs import get_redis_conn

		connection = get_redis_conn()
		job = Job.create("frappe.utils.background_jobs.execute_job", connection=connection)
		job.origin = f"email-group-test-{frappe.generate_hash(length=12)}"
		executions = job.execution_registry.key
		started = job.started_job_registry.key
		execution_key = f"{job.id}:execution"
		now = datetime.now(UTC).timestamp()
		try:
			connection.zadd(executions, {"execution": now + 150})
			connection.zadd(started, {execution_key: now + 90})
			self.assertTrue(candidate_selection_job_has_live_execution(job))
			connection.zadd(started, {execution_key: now - 1})
			self.assertFalse(candidate_selection_job_has_live_execution(job))
		finally:
			connection.delete(executions, started)

	# @dokos
	def test_add_members_reports_processed_candidates(self):
		from frappe.email.doctype.email_group.email_group_service import add_members

		progress = []
		result = add_members(
			self.group.name,
			["progress-one@example.com", "progress-two@example.com"],
			progress_callback=lambda processed, total: progress.append((processed, total)),
		)
		self.assertEqual(progress, [(0, 2), (2, 2)])
		self.assertEqual(result["counts"]["added"], 2)

	# @dokos
	def test_background_progress_is_available_to_authorized_user(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver

		with (
			patch("rq.get_current_job") as current_job,
			patch.object(resolver, "_add_candidate_selection") as add,
		):
			job = current_job.return_value
			job.meta = {}
			add.side_effect = lambda **kwargs: kwargs["progress_callback"]("adding", 1, 2)
			resolver.run_background_candidate_selection({"email_group": self.group.name})
			self.assertEqual(
				job.meta["email_group_add_progress"], {"phase": "adding", "processed": 1, "total": 2}
			)
			self.assertEqual(job.save_meta.call_count, 2)
		with (
			patch("frappe.utils.background_jobs.get_job", return_value=job),
			patch.object(resolver, "candidate_selection_job_has_live_execution", return_value=True),
		):
			job.kwargs = {
				"method": resolver.BULK_ADD_JOB_METHOD,
				"user": self.reader,
				"kwargs": {"arguments": {"email_group": self.group.name}},
			}
			job.get_status.return_value = "started"
			status = resolver.get_candidate_selection_job(self.group.name, "email_group_add_test")
			self.assertEqual(status["progress"], {"phase": "adding", "processed": 1, "total": 2})

	# @dokos
	def test_matching_document_names_reads_every_page_and_propagates_errors(self):
		for total in (499, 500, 501, 1504):
			rows = [frappe._dict(name=f"contact-{index:04}") for index in range(total)]

			def get_page(doctype, **kwargs):
				self.assertEqual(kwargs["order_by"], "name asc")
				cursor = kwargs["filters"][-1][3] if kwargs["filters"] else ""
				return [row for row in rows if row.name > cursor][: kwargs["limit_page_length"]]

			with patch("frappe.client.get_list", side_effect=get_page):
				self.assertEqual(
					get_matching_document_names(self.group.name, "Contact"),
					[row.name for row in rows],
				)

		with patch("frappe.client.get_list", side_effect=[rows[:500], RuntimeError("page failed")]):
			with self.assertRaisesRegex(RuntimeError, "page failed"):
				get_matching_document_names(self.group.name, "Contact")

	# @dokos
	def test_matching_document_pagination_does_not_skip_after_removal(self):
		rows = [frappe._dict(name=f"contact-{index:04}") for index in range(501)]

		def get_page(doctype, **kwargs):
			if kwargs["filters"]:
				rows.pop(0)
				cursor = kwargs["filters"][-1][3]
				return [row for row in rows if row.name > cursor]
			return rows[:500]

		with patch("frappe.client.get_list", side_effect=get_page):
			names = get_matching_document_names(self.group.name, "Contact")
		self.assertEqual(len(names), 501)
		self.assertEqual(names[-1], "contact-0500")

	# @dokos
	def test_pagination_uses_consistent_snapshot_during_concurrent_insert(self):
		if frappe.db.db_type != "mariadb":
			self.skipTest("This concurrency test uses MariaDB connections.")
		marker = f"_Test Snapshot {frappe.generate_hash(length=10)}"
		writer = frappe.db.get_connection()
		reader = frappe.db.get_connection()
		try:
			with writer.cursor() as cursor:
				cursor.executemany(
					"INSERT INTO `tabContact` (name, first_name) VALUES (%s, %s)",
					[(f"{marker}-{index:04}", marker) for index in range(501)],
				)
			writer.commit()
			with reader.cursor() as cursor:
				cursor.execute(
					"SELECT name FROM `tabContact` WHERE first_name = %s ORDER BY name LIMIT 500",
					(marker,),
				)
				first_page = cursor.fetchall()
				with writer.cursor() as writer_cursor:
					writer_cursor.execute(
						"INSERT INTO `tabContact` (name, first_name) VALUES (%s, %s)",
						(f"{marker}-new", marker),
					)
				writer.commit()
				cursor.execute(
					"SELECT name FROM `tabContact` WHERE first_name = %s AND name > %s ORDER BY name",
					(marker, first_page[-1][0]),
				)
				second_page = cursor.fetchall()
			self.assertEqual(len(first_page), 500)
			self.assertEqual(second_page, ((f"{marker}-0500",),))
		finally:
			reader.rollback()
			reader.close()
			writer.rollback()
			with writer.cursor() as cursor:
				cursor.executemany(
					"DELETE FROM `tabContact` WHERE name = %s AND first_name = %s",
					[(f"{marker}-{index:04}", marker) for index in range(501)] + [(f"{marker}-new", marker)],
				)
			writer.commit()
			writer.close()

	# @dokos
	def test_matching_source_list_members_across_pages(self):
		source = make_email_group(f"_Test Source Pages {frappe.generate_hash(length=8)}")
		members = [
			frappe.get_doc(
				{
					"doctype": "Email Group Member",
					"email_group": source.name,
					"email": f"page-{index:04}@example.com",
				}
			).insert()
			for index in range(501)
		]
		names = get_matching_document_names(
			self.group.name, "Email Group Member", source_email_group=source.name
		)
		self.assertEqual(set(names), {member.name for member in members})
		references = [{"reference_doctype": "Email Group Member", "reference_name": name} for name in names]
		preview = preview_candidates(
			references,
			self.group.name,
			generic_email_field="email",
			allow_generic_fallback=True,
			source_email_group=source.name,
		)
		self.assertEqual(preview["summary"]["documents"], 501)
		last_email = frappe.db.get_value("Email Group Member", names[-1], "email")
		self.assertTrue(
			any(row["email"] == last_email and row["status"] == "admissible" for row in preview["results"])
		)
		result = add_candidate_selection(
			references,
			self.group.name,
			[last_email],
			generic_email_field="email",
			allow_generic_fallback=True,
			source_email_group=source.name,
		)
		self.assertEqual(result["summary"]["added"], 1)

	# @dokos
	def test_matching_contacts_across_pages_are_previewed_and_added(self):
		marker = f"Bulk pages {frappe.generate_hash(length=8)}"
		contacts = [make_contact(marker) for _ in range(501)]
		names = get_matching_document_names(self.group.name, "Contact", {"first_name": marker})
		self.assertEqual(set(names), {contact.name for contact in contacts})
		for name in (names[0], names[-1]):
			contact = frappe.get_doc("Contact", name)
			contact.append("email_ids", {"email_id": "shared.pages@example.com", "is_primary": 1})
			contact.save()
		references = [{"reference_doctype": "Contact", "reference_name": name} for name in names]
		preview = preview_candidates(references, self.group.name)
		self.assertEqual(preview["summary"]["documents"], 501)
		self.assertEqual(preview["counts"]["admissible"], 1)
		self.assertEqual(preview["counts"]["duplicate"], 1)
		result = add_candidate_selection(references, self.group.name, ["shared.pages@example.com"])
		self.assertEqual(result["summary"]["added"], 1)
		member = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member", {"email_group": self.group.name, "email": "shared.pages@example.com"}
			),
		)
		self.assertEqual({source.reference_name for source in member.sources}, {names[0], names[-1]})

	# @dokos
	def test_matching_1504_contacts_preserves_duplicates_and_oppositions_across_pages(self):
		from frappe.email.doctype.email_group.email_group_resolver import run_background_candidate_preview

		marker = f"Bulk 1504 {frappe.generate_hash(length=8)}"
		for _ in range(1504):
			make_contact(marker)
		names = get_matching_document_names(self.group.name, "Contact", {"first_name": marker})
		self.assertEqual(len(names), 1504)
		addresses = {
			0: "shared.1504@example.com",
			499: "before.1504@example.com",
			500: "opposed.1504@example.com",
			1000: "shared.1504@example.com",
			1502: "opposed.1504@example.com",
			1503: "last.1504@example.com",
		}
		for index, email in addresses.items():
			contact = frappe.get_doc("Contact", names[index])
			contact.append("email_ids", {"email_id": email, "is_primary": 1})
			contact.save()
		create_opposition("opposed.1504@example.com", scope="List", email_group=self.group.name)
		references = [{"reference_doctype": "Contact", "reference_name": name} for name in names]
		with patch("rq.get_current_job") as current_job:
			current_job.return_value.meta = {}
			preview = run_background_candidate_preview({"references": references, "email_group": self.group.name})
		self.assertEqual(current_job.return_value.meta["preview_progress"], {"processed": 200, "total": 200})
		self.assertEqual(preview["preview"], {"truncated": True, "total_documents": 1504, "sampled_documents": 200})
		self.assertEqual(preview["summary"]["documents"], 200)
		self.assertEqual(preview["summary"]["candidates"], 1)
		self.assertEqual(preview["counts"]["admissible"], 1)
		result = add_candidate_selection(
			references,
			self.group.name,
			["shared.1504@example.com", "before.1504@example.com", "last.1504@example.com"],
		)
		self.assertEqual(result["summary"]["added"], 3)
		self.assertEqual(result["summary"]["not_added"], 0)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Member", {"email_group": self.group.name, "email": "opposed.1504@example.com"}
			)
		)
		member = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member", {"email_group": self.group.name, "email": "shared.1504@example.com"}
			),
		)
		self.assertEqual({source.reference_name for source in member.sources}, {names[0], names[1000]})

	def test_selection_summary_distinguishes_no_contact_and_no_email(self):
		with_email, without_email, without_contact = self.note(), self.note(), self.note()
		self.contact("selected@example.com", with_email)
		self.contact(note=without_email)
		names = [with_email.name, without_email.name, without_contact.name, with_email.name]
		result = check_doctype_eligibility("Note", docnames=frappe.as_json(names))
		self.assertTrue(result["eligible"])
		self.assertEqual(result["summary"]["documents"], 3)
		self.assertEqual(result["summary"]["contacts"], 2)
		self.assertEqual(result["summary"]["no_contact"], 1)
		self.assertEqual(result["summary"]["candidates"], 1)
		preview = preview_candidates(
			self.references(with_email, without_email, without_contact), self.group.name
		)
		self.assertEqual(preview["summary"]["candidates"], 1)
		self.assertEqual(preview["summary"]["no_contact"], 1)
		self.assertEqual(preview["summary"]["no_email"], 1)

	def test_selection_summary_for_twelve_documents(self):
		documents = [self.note() for _ in range(12)]
		for document in documents[:-1]:
			self.contact(f"bulk-{document.name}@example.com", document)
		result = check_doctype_eligibility("Note", docnames=[document.name for document in documents])
		self.assertEqual(result["summary"]["documents"], 12)
		self.assertEqual(result["summary"]["contacts"], 11)
		self.assertEqual(result["summary"]["no_contact"], 1)
		self.assertEqual(result["summary"]["candidates"], 11)

	def test_contact_and_user_selection_summary(self):
		with_email, without_email = self.contact("person@example.com"), self.contact()
		result = check_doctype_eligibility("Contact", docnames=[with_email.name, without_email.name])
		self.assertEqual(result["summary"]["with_email"], 1)
		self.assertEqual(result["summary"]["no_email"], 1)
		self.assertEqual(result["summary"]["candidates"], 1)
		user = check_doctype_eligibility("User", docnames=[self.reader])
		self.assertEqual(user["summary"]["with_email"], 1)

	def test_only_explicit_selection_is_added_and_shared_addresses_are_unique(self):
		first, second, unselected = self.note(), self.note(), self.note()
		first_contact = self.contact("shared.bulk@example.com", first)
		second_contact = self.contact("SHARED.bulk@example.com", second)
		self.contact("unselected@example.com", unselected)
		refs = self.references(first, second)
		preview = preview_candidates(refs, self.group.name)
		self.assertEqual(preview["summary"]["documents"], 2)
		self.assertEqual(preview["summary"]["candidates"], 1)
		self.assertEqual(preview["counts"]["admissible"], 1)
		self.assertEqual(preview["results"][1]["reason"], "duplicate_in_batch")
		result = add_candidate_selection(refs, self.group.name, ["shared.bulk@example.com"] * 2)
		self.assertEqual(result["summary"]["added"], 1)
		self.assertEqual(result["summary"]["selected"], 1)
		self.assertEqual(
			frappe.get_list(
				"Email Group Member", filters={"email_group": self.group.name}, pluck="canonical_email"
			),
			["shared.bulk@example.com"],
		)
		member = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member", {"email_group": self.group.name, "email": "shared.bulk@example.com"}
			),
		)
		self.assertEqual(
			{(source.reference_doctype, source.reference_name) for source in member.sources},
			{("Note", first.name), ("Note", second.name)},
		)
		self.assertEqual({source.origin_type for source in member.sources}, {"Manual"})
		self.assertEqual(
			{source.contact for source in member.sources}, {first_contact.name, second_contact.name}
		)
		repeated = add_candidate_selection(refs, self.group.name, ["shared.bulk@example.com"])
		self.assertEqual(repeated["summary"]["added"], 0)
		self.assertEqual(repeated["summary"]["not_added"], 1)

	# @dokos
	def test_partial_validation_failure_reports_the_address_not_added(self):
		from frappe.email.doctype.email_group import email_group_service

		first = self.contact("failure.first@example.com")
		second = self.contact("failure.second@example.com")
		original_add_member = email_group_service.add_member

		def add_with_failure(group, email, **kwargs):
			if email == "failure.second@example.com":
				raise frappe.ValidationError("Simulated validation failure")
			return original_add_member(group, email, **kwargs)

		with patch.object(email_group_service, "add_member", side_effect=add_with_failure):
			result = add_candidate_selection(
				self.references(first, second), self.group.name, [first.email_id, second.email_id]
			)
		self.assertEqual(result["summary"]["added"], 1)
		self.assertEqual(result["summary"]["not_added"], 1)
		self.assertEqual(result["counts"]["error"], 1)
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": self.group.name, "email": first.email_id})
		)
		self.assertFalse(
			frappe.db.exists("Email Group Member", {"email_group": self.group.name, "email": second.email_id})
		)

	# @dokos
	def test_unexpected_failure_rolls_back_earlier_additions(self):
		from frappe.email.doctype.email_group import email_group_service

		first = self.contact("interrupt.first@example.com")
		second = self.contact("interrupt.second@example.com")
		original_add_member = email_group_service.add_member

		def add_with_interruption(group, email, **kwargs):
			if email == second.email_id:
				raise RuntimeError("Simulated interruption")
			return original_add_member(group, email, **kwargs)

		frappe.db.savepoint("test_interrupted_addition")
		with patch.object(email_group_service, "add_member", side_effect=add_with_interruption):
			with self.assertRaisesRegex(RuntimeError, "Simulated interruption"):
				add_candidate_selection(
					self.references(first, second), self.group.name, [first.email_id, second.email_id]
				)
		frappe.db.rollback(save_point="test_interrupted_addition")
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

	def test_permission_revoked_after_preview_excludes_only_that_document(self):
		allowed = self.note()
		self.contact("allowed.bulk@example.com", allowed)
		frappe.set_user("Administrator")
		restricted = self.note()
		frappe.share.add("Note", restricted.name, self.reader, read=1)
		frappe.set_user(self.reader)
		self.contact("restricted.bulk@example.com", restricted)
		refs = self.references(allowed, restricted)
		preview = preview_candidates(refs, self.group.name)
		self.assertEqual(preview["counts"]["admissible"], 2)
		frappe.set_user("Administrator")
		frappe.share.remove("Note", restricted.name, self.reader)
		frappe.set_user(self.reader)
		summary = check_doctype_eligibility("Note", docnames=[allowed.name, restricted.name])["summary"]
		self.assertEqual(summary["contacts"], 1)
		self.assertEqual(summary["no_permission"], 1)
		result = add_candidate_selection(
			refs, self.group.name, ["allowed.bulk@example.com", "restricted.bulk@example.com"]
		)
		self.assertEqual(result["summary"]["no_permission"], 1)
		self.assertEqual(result["summary"]["added"], 1)
		self.assertEqual(result["summary"]["not_added"], 1)
		self.assertEqual(
			frappe.get_list("Email Group Member", filters={"email_group": self.group.name}, pluck="email"),
			["allowed.bulk@example.com"],
		)
		member = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member", {"email_group": self.group.name, "email": "allowed.bulk@example.com"}
			),
		)
		self.assertEqual({source.reference_name for source in member.sources}, {allowed.name})

	def test_generic_fallback_keeps_its_document_reference(self):
		note = frappe.get_doc(
			{
				"doctype": "Note",
				"title": f"Bulk {frappe.generate_hash(length=8)}",
				"content": "fallback.bulk@example.com",
			}
		).insert()
		refs = self.references(note)
		# @dokos: the resolver only reads Email fields the user can read, so declare the content as one
		self.enterContext(patch.object(frappe.get_meta("Note").get_field("content"), "options", "Email"))
		result = add_candidate_selection(
			refs,
			self.group.name,
			["fallback.bulk@example.com"],
			generic_email_field="content",
			allow_generic_fallback=True,
		)
		self.assertEqual(result["summary"]["added"], 1)
		member = frappe.get_doc(
			"Email Group Member",
			frappe.db.get_value(
				"Email Group Member", {"email_group": self.group.name, "email": "fallback.bulk@example.com"}
			),
		)
		self.assertEqual(member.sources[0].reference_doctype, "Note")
		self.assertEqual(member.sources[0].reference_name, note.name)
		self.assertIsNone(member.sources[0].contact)
		self.assertEqual(member.sources[0].origin_type, "Generic")

	def test_filtered_documents_preview_exclusions_before_addition(self):
		allowed, excluded = self.note(), self.note()
		self.contact("filtered.allowed@example.com", allowed)
		self.contact("filtered.excluded@example.com", excluded)
		create_opposition("filtered.excluded@example.com", scope="List", email_group=self.group.name)
		filtered_names = frappe.get_list(
			"Note", filters={"name": ["in", [allowed.name, excluded.name]]}, pluck="name"
		)
		refs = [{"reference_doctype": "Note", "reference_name": name} for name in filtered_names]
		preview = preview_candidates(refs, self.group.name)
		self.assertEqual(
			{(row["email"], row["status"], row["reason"]) for row in preview["results"]},
			{
				("filtered.allowed@example.com", "admissible", None),
				("filtered.excluded@example.com", "excluded", "email_group"),
			},
		)
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

	def test_source_mailing_list_preview_exclusions_before_addition(self):
		source_group = make_email_group(f"_Test Source {frappe.generate_hash(length=8)}")
		allowed = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": source_group.name,
				"email": "source.allowed@example.com",
			}
		).insert()
		excluded = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": source_group.name,
				"email": "source.excluded@example.com",
			}
		).insert()
		create_opposition("source.excluded@example.com", scope="List", email_group=self.group.name)
		refs = self.references(allowed, excluded)
		preview = preview_candidates(
			refs,
			self.group.name,
			generic_email_field="email",
			allow_generic_fallback=True,
			source_email_group=source_group.name,
		)
		self.assertEqual(
			{(row["email"], row["status"], row["reason"]) for row in preview["results"]},
			{
				("source.allowed@example.com", "admissible", None),
				("source.excluded@example.com", "excluded", "email_group"),
			},
		)
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

	def test_unsubscribe_after_preview_and_exclusion_reasons_are_preserved(self):
		first, second = self.contact("opposed.bulk@example.com"), self.contact("opposed.bulk@example.com")
		refs = self.references(first, second)
		self.assertEqual(preview_candidates(refs, self.group.name)["counts"]["admissible"], 1)
		create_opposition("opposed.bulk@example.com", scope="List", email_group=self.group.name)
		preview = preview_candidates(refs, self.group.name)
		self.assertTrue(all(row["reason"] == "email_group" for row in preview["results"]))
		result = add_candidate_selection(refs, self.group.name, ["opposed.bulk@example.com"])
		self.assertEqual(result["summary"]["excluded"], 1)
		self.assertEqual(result["summary"]["added"], 0)
		self.assertEqual(result["counts"]["excluded"], 1)

	# @dokos
	def test_address_changed_after_preview_is_not_added(self):
		contact = self.contact("before.change@example.com")
		references = self.references(contact)
		self.assertEqual(preview_candidates(references, self.group.name)["counts"]["admissible"], 1)
		contact.email_ids[0].email_id = "after.change@example.com"
		contact.save()
		result = add_candidate_selection(references, self.group.name, ["before.change@example.com"])
		self.assertEqual(result["summary"]["added"], 0)
		self.assertEqual(result["summary"]["not_added"], 1)
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

	# @dokos
	def test_empty_filter_context_allows_addition(self):
		contact = self.contact("empty.filter@example.com")
		result = add_candidate_selection(
			self.references(contact), self.group.name, ["empty.filter@example.com"], filter_context=""
		)
		self.assertEqual(result["summary"]["added"], 1)

	# @dokos
	def test_changed_filter_results_stop_addition(self):
		marker = f"Filter Change {frappe.generate_hash(length=8)}"
		contact = make_contact(marker, email="filter.change@example.com")
		filters = {"first_name": marker}
		references = self.references(contact)
		context = {"doctype": "Contact", "filters": filters}
		make_contact(marker, email="new.filter.change@example.com")
		result = add_candidate_selection(
			references, self.group.name, ["filter.change@example.com"], filter_context=context
		)
		self.assertTrue(result["filter_changed"])
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

		matching = get_matching_document_names(self.group.name, "Contact", filters)
		references = [{"reference_doctype": "Contact", "reference_name": name} for name in matching]
		contact.first_name = "No longer matching"
		contact.save()
		result = add_candidate_selection(
			references, self.group.name, ["filter.change@example.com"], filter_context=context
		)
		self.assertTrue(result["filter_changed"])
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

	# @dokos
	def test_unchanged_filter_results_allow_addition(self):
		marker = f"Filter Unchanged {frappe.generate_hash(length=8)}"
		contact = make_contact(marker, email="filter.unchanged@example.com")
		result = add_candidate_selection(
			self.references(contact),
			self.group.name,
			["filter.unchanged@example.com"],
			filter_context={"doctype": "Contact", "filters": {"first_name": marker}},
		)
		self.assertEqual(result["summary"]["added"], 1)
		member = frappe.get_doc(
			"Email Group Member", {"email_group": self.group.name, "email": "filter.unchanged@example.com"}
		)
		self.assertEqual(frappe.parse_json(member.sources[0].filter_snapshot), {"first_name": marker})
		self.assertEqual(member.sources[0].reference_doctype, "Contact")
		self.assertTrue(member.sources[0].started_on)
		self.assertEqual(member.sources[0].started_by, frappe.session.user)
		self.assertEqual(member.legal_basis_source, "List Default")
		self.assertEqual(member.sources[0].origin_type, "Manual")
		from frappe.email.doctype.email_group.email_group import get_dashboard_data

		self.assertEqual(get_dashboard_data(self.group.name, origin_type="Filter")["total"], 1)
		self.assertEqual(get_dashboard_data(self.group.name, origin_type="Manual")["total"], 0)
		from frappe.email.doctype.email_group.email_group_service import add_members

		add_members(
			self.group.name,
			[member.email],
			origin={"origin_type": "Import"},
			legal_basis="Contractual Necessity",
		)
		member.reload()
		self.assertEqual(member.legal_basis_source, "List Default")
		self.assertEqual(member.legal_basis, self.group.default_legal_basis)

		member.delete()
		result = add_candidate_selection(
			self.references(contact),
			self.group.name,
			["filter.unchanged@example.com"],
			filter_context={"doctype": "Contact", "filters": {"first_name": marker}},
			keep_updated=True,
			legal_basis="Contractual Necessity",
		)
		self.assertEqual(result["summary"]["added"], 1)
		member = frappe.get_doc(
			"Email Group Member", {"email_group": self.group.name, "email": "filter.unchanged@example.com"}
		)
		self.assertEqual(member.sources[0].origin_type, "Dynamic")
		self.assertEqual(member.legal_basis, "Contractual Necessity")
		self.assertEqual(member.legal_basis_source, "Explicit")
		source = frappe.get_doc("Email Group Source", member.sources[0].source)
		self.assertEqual(source.selection_mode, "Primary Contact")
		from frappe.email.doctype.email_group_source.email_group_source import synchronize_source

		synchronize_source(source)
		member.reload()
		self.assertEqual(len(member.sources), 1)
		self.assertEqual(member.sources[0].source, source.name)
		result = add_candidate_selection(
			self.references(contact),
			self.group.name,
			[],
			filter_context={"doctype": "Contact", "filters": {"first_name": marker}},
			keep_updated=True,
		)
		self.assertEqual(result["counts"]["duplicate"], 1)

	# @dokos
	def test_source_member_deactivated_after_preview_is_rejected(self):
		source = make_email_group(f"_Test Source Changed {frappe.generate_hash(length=8)}")
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": source.name,
				"email": "changed.source@example.com",
			}
		).insert()
		references = self.references(member)
		preview_candidates(
			references,
			self.group.name,
			generic_email_field="email",
			allow_generic_fallback=True,
			source_email_group=source.name,
		)
		member.db_set("membership_status", "Inactive")
		with self.assertRaises(frappe.ValidationError):
			add_candidate_selection(
				references,
				self.group.name,
				[member.email],
				generic_email_field="email",
				allow_generic_fallback=True,
				source_email_group=source.name,
			)
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": self.group.name}))

	def test_disabled_doctype_selection_stays_disabled(self):
		contact = self.contact("disabled.bulk@example.com")
		frappe.set_user("Administrator")
		settings = frappe.get_single("Email Group Settings")
		previous = [row.as_dict() for row in settings.disabled_doctypes]
		settings.append("disabled_doctypes", {"target_doctype": "Contact"})
		settings.save()
		self.addCleanup(self.restore_disabled_doctypes, previous)
		frappe.set_user(self.reader)
		self.assertEqual(
			check_doctype_eligibility("Contact", docnames=[contact.name]),
			{"eligible": False, "reason": "disabled_for_doctype"},
		)

	def restore_disabled_doctypes(self, previous):
		frappe.set_user("Administrator")
		settings = frappe.get_single("Email Group Settings")
		settings.set("disabled_doctypes", previous)
		settings.save()

	def test_invalid_selection_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			check_doctype_eligibility("Contact", docnames='{"name": "not a list"}')

	def test_preview_rows_carry_contact_display_fields(self):
		contact = make_contact(
			"Display",
			last_name="Case",
			email="display.case@example.com",
			designation="Responsable comptable",
			is_primary_contact=1,
		)
		row = preview_candidates(self.references(contact), self.group.name)["results"][0]
		self.assertEqual(row["status"], "admissible")
		self.assertEqual(row["full_name"], "Display Case")
		self.assertEqual(row["designation"], "Responsable comptable")
		self.assertTrue(row["is_primary_contact"])
		without_email = make_contact("NoMail", last_name="Person")
		empty = preview_candidates(self.references(without_email), self.group.name)["results"][0]
		self.assertEqual(empty["status"], "no_email")
		self.assertEqual(empty["full_name"], "NoMail Person")

	def test_selection_summary_counts_generic_fallback_addresses(self):
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": self.group.name,
				"email": "generic.fallback@example.com",
			}
		).insert()
		result = check_doctype_eligibility("Email Group Member", docnames=[member.name])
		self.assertTrue(result["eligible"])
		self.assertEqual(result["summary"]["with_email"], 1)
		self.assertEqual(result["summary"]["candidates"], 1)
		self.assertEqual(result["summary"]["no_contact"], 1)

	# @dokos
	def test_preview_sample_limit_resolves_only_the_first_documents(self):
		contacts = [
			make_contact("Bulk sample", email=f"sample.{i}.{frappe.generate_hash(length=6)}@example.com")
			for i in range(5)
		]
		names = sorted(contact.name for contact in contacts)
		references = [{"reference_doctype": "Contact", "reference_name": name} for name in names]
		preview = preview_candidates(references, self.group.name, sample_limit=2)
		self.assertEqual(
			preview["preview"], {"truncated": True, "total_documents": 5, "sampled_documents": 2}
		)
		self.assertEqual(preview["summary"]["documents"], 2)
		small = preview_candidates(references, self.group.name, sample_limit=10)
		self.assertEqual(small["preview"], {"truncated": False, "total_documents": 5, "sampled_documents": 5})
		self.assertEqual(small["summary"]["documents"], 5)
		self.assertNotIn("preview", preview_candidates(references, self.group.name))

	# @dokos
	def test_select_all_adds_every_admissible_address_without_listing_them(self):
		emails = [f"all.{i}.{frappe.generate_hash(length=6)}@example.com" for i in range(3)]
		contacts = [make_contact("Bulk all", email=email) for email in emails]
		references = [{"reference_doctype": "Contact", "reference_name": c.name} for c in contacts]
		with patch("frappe.enqueue") as enqueue:
			result = add_candidate_selection(references, self.group.name, [], select_all=True)
		self.assertTrue(result["queued"])
		arguments = enqueue.call_args.kwargs["arguments"]
		self.assertTrue(arguments["select_all"])
		from frappe.email.doctype.email_group.email_group_resolver import run_background_candidate_selection

		added = run_background_candidate_selection(arguments)
		self.assertEqual(added["summary"]["added"], 3)
		self.assertEqual(added["summary"]["selected"], 3)
