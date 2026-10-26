# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

# @dokos
import csv
from collections import Counter
from io import StringIO
from typing import Any

import frappe
from frappe import _
from frappe.model.document import Document

# @dokos
from frappe.query_builder.functions import Lower, Trim
from frappe.utils import split_emails, validate_email_address


class EmailGroup(Document):
	_DOCTYPE_NAME = "Email Group"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		add_query_parameters: DF.Check
		auto_update: DF.Check
		confirmation_email_template: DF.Link | None
		daily_sync_time: DF.Time | None
		default_legal_basis: DF.Literal["Consent (Opt-In)", "Legitimate Interest", "Contractual Necessity", "Legacy - Undocumented"]
		email_group_type: DF.Literal["Service", "Marketing", "Legacy"]
		import_doctype: DF.Link | None
		import_filters: DF.SmallText | None
		membership_mode: DF.Literal["Static", "Dynamic"]
		title: DF.Data
		total_subscribers: DF.Int
		welcome_email_template: DF.Link | None
		welcome_url: DF.Data | None
	# end: auto-generated types

	# @dokos
	def validate(self):
		# @dokos
		if self.email_group_type == "Legacy":
			previous = self.get_doc_before_save()
			if not previous or previous.email_group_type != "Legacy":
				frappe.throw(_("Legacy mailing lists cannot be created."))

		if self.flags.ignore_mandatory:
			return

		if self.is_new():
			if not self.email_group_type:
				frappe.throw(_("A mailing list type is required."))
			if not self.default_legal_basis:
				frappe.throw(_("A default legal basis is required."))

		if self.email_group_type == "Marketing":
			self.default_legal_basis = "Consent (Opt-In)"

	# @dokos
	def after_insert(self):
		self.sync_import_source()

	# @dokos
	def on_update(self):
		self.sync_import_source()

	# @dokos
	def sync_import_source(self):
		if not self.import_source and not self.import_doctype:
			return

		from frappe.email.doctype.email_group.email_group_resolver import _first_email_field

		source = (
			frappe.get_doc("Email Group Source", self.import_source)
			if self.import_source and frappe.db.exists("Email Group Source", self.import_source)
			else frappe.new_doc("Email Group Source")
		)
		if not self.import_doctype:
			if source.enabled:
				source.enabled = 0
				source.save()
			self.db_set("import_source", None, update_modified=False)
			return

		frappe.has_permission(self.import_doctype, "read", throw=True)
		is_new_source = source.is_new()
		doctype_changed = source.source_doctype != self.import_doctype
		values = {
			"email_group": self.name,
			"source_doctype": self.import_doctype,
			"filters": self.import_filters or "[]",
		}
		if is_new_source or doctype_changed:
			values.update(
				{
					"contact_discovery": "Dynamic Link",
					"selection_mode": "Primary Contact",
					"generic_email_field": _first_email_field(self.import_doctype),
				}
			)
		if is_new_source:
			values.update(
				{
					"enabled": 1,
					"responsible_user": frappe.session.user,
				}
			)
		if source.is_new() or any(source.get(field) != value for field, value in values.items()):
			source.update(values)
			source.save()
		self.db_set("import_source", source.name, update_modified=False)

	def onload(self):
		singles = [d.name for d in frappe.get_all("DocType", "name", {"issingle": 1})]
		import_types = [
			{"value": d.parent, "label": f"{_(d.parent)} ({_(d.label)})"}
			for d in frappe.get_all("DocField", ("parent", "label"), {"options": "Email"})
			if d.parent not in singles
		]
		import_types.sort(key=lambda x: x["label"])
		self.get("__onload").import_types = import_types

	def import_from(self, doctype, filters=None, auto_update=False):
		"""Extract Email Addresses from given doctype and add them to the current list"""
		self.import_doctype = doctype  # @dokos
		self.import_filters = filters or None  # @dokos
		self.auto_update = auto_update  # @dokos

		added = self.import_data()  # @dokos

		self.update_total_subscribers()  # @dokos
		return added  # @dokos

	# @dokos
	def import_data(self):
		from frappe.email.doctype.email_group.email_group_resolver import (
			_first_email_field,
			get_discovery_handlers,
			resolve_candidates,
		)
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		frappe.has_permission(self.import_doctype, "read", throw=True)
		generic_email_field = _first_email_field(self.import_doctype)
		# @dokos: a source that can never yield an address must fail loudly, so auto_update_email_groups logs it
		if not generic_email_field and not (
			get_discovery_handlers(self.import_doctype)
			or frappe.db.exists(
				"Dynamic Link", {"parenttype": "Contact", "link_doctype": self.import_doctype}
			)
		):
			frappe.throw(
				_("No Email field found in {0}").format(self.import_doctype),
				title=_("Invalid Doctype"),
			)

		import_filters = frappe.parse_json(self.import_filters) if self.import_filters else {}
		# @dokos: carry the source's own opt-out so synchronize_members records a List opposition
		unsubscribed_field = (
			"unsubscribed" if frappe.get_meta(self.import_doctype).get_field("unsubscribed") else None
		)
		rows = frappe.get_list(
			self.import_doctype,
			fields=["name", unsubscribed_field] if unsubscribed_field else ["name"],
			filters=import_filters,
		)
		unsubscribed = {row.name for row in rows if unsubscribed_field and row.get(unsubscribed_field)}
		references = [{"reference_doctype": self.import_doctype, "reference_name": row.name} for row in rows]
		resolved = resolve_candidates(
			references,
			email_group=self.name,
			selection_mode="Primary Contact",
			contact_discovery="Dynamic Link",
			generic_email_field=generic_email_field,
			allow_generic_fallback=True,
		)
		candidates = [
			{
				"email": row["email"],
				"reference_doctype": row["reference_doctype"],
				"reference_name": row["reference_name"],
				"contact": row.get("contact"),
				"user": row.get("user"),
				"unsubscribed": row["reference_name"] in unsubscribed,  # @dokos
			}
			for row in resolved["results"]
			if row["status"] in ("admissible", "duplicate")
		]

		# @dokos
		result = synchronize_members(
			self.name,
			candidates,
			origin_type="Synchronized" if self.auto_update else "Import",
			reference_doctype=self.import_doctype,
		)
		# @dokos: synchronize_members rolls the whole batch back on any error and returns normally;
		# raise so run_import_now shows it and auto_update_email_groups logs it in the Error Log.
		rolled_back = _("The synchronization was rolled back because a candidate failed.")
		if errors := [
			row for row in result["results"] if row["status"] == "error" and row["reason"] != rolled_back
		]:
			frappe.throw(
				_("The import was rolled back: {0}").format(
					"; ".join(f"{row['email']}: {row['reason']}" for row in errors[:5])
				),
				title=_("Import failed"),
			)
		return result["counts"]["added"]

	def update_total_subscribers(self):
		self.total_subscribers = self.get_total_subscribers()
		self.db_update()
		return self.total_subscribers

	def get_total_subscribers(self):
		# @dokos
		return frappe.db.count(
			"Email Group Member", {"email_group": self.name, "membership_status": "Active"}
		)

	@frappe.whitelist()
	def preview_welcome_url(self, email: str | None = None) -> str | None:
		"""Get Welcome URL for the email group."""
		return self.get_welcome_url(email)

	def get_welcome_url(self, email: str | None = None) -> str | None:
		"""Get Welcome URL for the email group."""
		if not self.welcome_url:
			return None

		return (
			add_query_params(self.welcome_url, {"email": email, "email_group": self.name})
			if self.add_query_parameters
			else self.welcome_url
		)

	def on_trash(self):
		for d in frappe.get_all("Email Group Member", "name", {"email_group": self.name}):
			frappe.delete_doc("Email Group Member", d.name, force=True)


# @dokos
GENERIC_EMAIL_PREFIXES = {
	"accueil",
	"admin",
	"administration",
	"billing",
	"compta",
	"comptabilite",
	"contact",
	"facturation",
	"info",
	"sav",
	"secretariat",
	"service-client",
	"serviceclient",
	"support",
}

# @dokos
CSV_IMPORT_BACKGROUND_THRESHOLD = 1000
CSV_IMPORT_BATCH_SIZE = 100
CSV_EMAIL_HEADERS = {
	"email",
	"mail",
	"courriel",
	"emailaddress",
	"adresseemail",
	"adressemail",
	"adressecourriel",
	"adresseeemail",
}


# @dokos
@frappe.whitelist()
def preview_csv_import(
	email_group: str,
	csv_content: str,
	email_column: int | str | None = None,
	start: int = 0,
	page_length: int = 50,
):
	return _build_csv_import_preview(
		email_group,
		csv_content,
		email_column,
		start=start,
		page_length=page_length,
	)


# @dokos
def _build_csv_import_preview(
	email_group: str,
	csv_content: str,
	email_column: int | str | None = None,
	*,
	start: int = 0,
	page_length: int = 50,
	include_all_rows: bool = False,
):
	from frappe.email.doctype.email_group.email_group_service import (
		get_exclusion,
		get_member,
		get_writable_group,
		normalize_email,
	)

	group = get_writable_group(email_group)
	start = max(int(start or 0), 0)
	page_length = min(max(int(page_length or 50), 1), 100)
	if not isinstance(csv_content, str) or not csv_content.strip():
		frappe.throw(_("The CSV file is empty."))

	content = csv_content.lstrip("\ufeff")
	try:
		try:
			delimiter = csv.Sniffer().sniff(content[:8192], delimiters=",;").delimiter
		except csv.Error:
			delimiter = ","
		rows = list(csv.reader(StringIO(content), delimiter=delimiter, strict=True))
	except (csv.Error, UnicodeError):
		frappe.throw(_("The CSV file could not be read."))

	if not rows or not any(value and value.strip() for value in rows[0]):
		frappe.throw(_("The CSV file must contain a header row."))

	headers = [str(value or "").strip() for value in rows[0]]
	if not any(headers):
		frappe.throw(_("The CSV file must contain a header row."))
	if len(rows) < 2:
		frappe.throw(_("The CSV file does not contain any data rows."))

	choices = [
		{"value": index, "label": header or _("Column {0}").format(index + 1)}
		for index, header in enumerate(headers)
	]
	detected = [
		index for index, header in enumerate(headers) if _normalize_csv_header(header) in CSV_EMAIL_HEADERS
	]

	if email_column in (None, ""):
		if len(detected) == 1:
			column = detected[0]
		else:
			return {
				"needs_column_selection": True,
				"columns": choices,
				"suggested_columns": detected,
				"background_threshold": CSV_IMPORT_BACKGROUND_THRESHOLD,
			}
	else:
		try:
			column = int(email_column)
		except (TypeError, ValueError):
			frappe.throw(_("Choose an email column."))
		if column < 0 or column >= len(headers):
			frappe.throw(_("Choose a valid email column."))

	counts = Counter()
	results = []
	seen = set()
	total_rows = 0
	for row_number, row in enumerate(rows[1:], start=2):
		if not any(str(value or "").strip() for value in row):
			continue

		value = str(row[column] or "").strip() if column < len(row) else ""
		result = {"row": row_number, "email": value, "status": "admissible", "reason": None}
		if not value:
			result.update(status="invalid", reason=_("No email address was found in this row."))
		else:
			try:
				email = normalize_email(value)
			except frappe.ValidationError as error:
				frappe.clear_last_message()
				result.update(status="invalid", reason=str(error))
			else:
				canonical_email = email.casefold()
				result["email"] = email
				if canonical_email in seen:
					result.update(
						status="internal_duplicate",
						reason=_("This address is repeated in the CSV file."),
					)
				else:
					seen.add(canonical_email)
					member = get_member(group.name, canonical_email)
					exclusion = get_exclusion(group, canonical_email, member=member, include_inactive=False)
					if exclusion:
						result.update(
							status="excluded",
							reason=_("An unsubscribe or opposition applies to this address."),
						)
					elif member and member.membership_status == "Active":
						result.update(
							status="already_member",
							reason=_("This address is already in the list."),
						)

		counts[result["status"]] += 1
		if include_all_rows or start <= total_rows < start + page_length:
			results.append(result)
		total_rows += 1

	return {
		"needs_column_selection": False,
		"email_column": column,
		"email_column_label": headers[column] or _("Column {0}").format(column + 1),
		"background_threshold": CSV_IMPORT_BACKGROUND_THRESHOLD,
		"start": start,
		"page_length": page_length,
		"total_rows": total_rows,
		"counts": {
			"admissible": counts["admissible"],
			"internal_duplicate": counts["internal_duplicate"],
			"already_member": counts["already_member"],
			"excluded": counts["excluded"],
			"invalid": counts["invalid"],
		},
		"rows": results,
	}


# @dokos
@frappe.whitelist()
def add_csv_import(email_group: str, csv_content: str, email_column: int | str | None = None):
	from frappe.email.doctype.email_group.email_group_service import add_members

	preview = _build_csv_import_preview(email_group, csv_content, email_column, include_all_rows=True)
	if preview["needs_column_selection"]:
		frappe.throw(_("Choose the column that contains email addresses."))

	candidates = [row for row in preview["rows"] if row["status"] == "admissible"]
	result = {"results": [], "counts": {"added": 0, "duplicate": 0, "excluded": 0, "error": 0}}
	if candidates:
		result = add_members(
			email_group,
			[row["email"] for row in candidates],
			origin={"origin_type": "Import", "active": 1},
		)

	for row, outcome in zip(candidates, result["results"], strict=True):
		row["status"] = "imported" if outcome["status"] == "added" else outcome["status"]
		row["reason"] = outcome.get("reason")

	return {
		"email_column_label": preview["email_column_label"],
		"counts": {
			"imported": result["counts"]["added"],
			"duplicate": result["counts"]["duplicate"],
			"excluded": preview["counts"]["excluded"] + result["counts"]["excluded"],
			"invalid": preview["counts"]["invalid"],
			"internal_duplicate": preview["counts"]["internal_duplicate"],
			"already_member": preview["counts"]["already_member"],
			"error": result["counts"]["error"],
		},
		"rows": preview["rows"],
	}


# @dokos
@frappe.whitelist()
def queue_csv_import(email_group: str, csv_content: str, email_column: int | str | None = None):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.task_queue import enqueue_task

	group = get_writable_group(email_group)
	metadata = _get_csv_import_metadata(csv_content, email_column)
	if metadata["needs_column_selection"]:
		return metadata

	if metadata["total_rows"] < CSV_IMPORT_BACKGROUND_THRESHOLD:
		return {"queued": False, "result": add_csv_import(email_group, csv_content, email_column)}

	source_file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"email-group-import-{frappe.generate_hash(length=12)}.csv",
			"attached_to_doctype": "Email Group",
			"attached_to_name": group.name,
			"content": csv_content,
			"is_private": 1,
		}
	).insert()
	task = enqueue_task(
		"frappe.email.doctype.email_group.email_group.process_csv_import_task",
		task_name=_("CSV import for {0}").format(group.title or group.name),
		queue="long",
		ref_doctype="Email Group",
		ref_docname=group.name,
		on_success=notify_csv_import_task,
		on_failure=notify_csv_import_task,
		allow_user_retry=False,
		email_group=group.name,
		source_file_name=source_file.name,
		email_column=metadata["email_column"],
	)
	return {"queued": True, "task_id": task.task_id, "task_name": task.task_name}


# @dokos
def _get_csv_import_metadata(csv_content: str, email_column: int | str | None) -> dict:
	if not isinstance(csv_content, str) or not csv_content.strip():
		frappe.throw(_("The CSV file is empty."))
	content = csv_content.lstrip("\ufeff")
	try:
		delimiter = csv.Sniffer().sniff(content[:8192], delimiters=",;").delimiter
	except csv.Error:
		delimiter = ","
	reader = csv.reader(StringIO(content), delimiter=delimiter, strict=True)
	try:
		headers = [str(value or "").strip() for value in next(reader)]
		if not any(headers):
			frappe.throw(_("The CSV file must contain a header row."))
		detected = [
			index
			for index, header in enumerate(headers)
			if _normalize_csv_header(header) in CSV_EMAIL_HEADERS
		]
		if email_column in (None, ""):
			if len(detected) != 1:
				return {
					"needs_column_selection": True,
					"columns": [
						{"value": index, "label": header or _("Column {0}").format(index + 1)}
						for index, header in enumerate(headers)
					],
					"suggested_columns": detected,
					"background_threshold": CSV_IMPORT_BACKGROUND_THRESHOLD,
				}
			column = detected[0]
		else:
			column = int(email_column)
			if column < 0 or column >= len(headers):
				frappe.throw(_("Choose a valid email column."))
		total_rows = sum(1 for row in reader if any(str(value or "").strip() for value in row))
	except StopIteration:
		frappe.throw(_("The CSV file must contain a header row."))
	except (csv.Error, TypeError, ValueError):
		frappe.throw(_("The CSV file could not be read."))
	if not total_rows:
		frappe.throw(_("The CSV file does not contain any data rows."))
	return {"needs_column_selection": False, "email_column": column, "total_rows": total_rows}


# @dokos
@frappe.whitelist()
def queue_csv_preview(email_group: str, csv_content: str, email_column: int | str | None = None):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.task_queue import enqueue_task

	group = get_writable_group(email_group)
	metadata = _get_csv_import_metadata(csv_content, email_column)
	if metadata["needs_column_selection"]:
		return metadata
	if metadata["total_rows"] < CSV_IMPORT_BACKGROUND_THRESHOLD:
		return {
			"queued": False,
			"result": _build_csv_import_preview(group.name, csv_content, email_column),
		}

	source_file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"email-group-preview-{frappe.generate_hash(length=12)}.csv",
			"attached_to_doctype": "Email Group",
			"attached_to_name": group.name,
			"content": csv_content,
			"is_private": 1,
		}
	).insert()
	task = enqueue_task(
		"frappe.email.doctype.email_group.email_group.process_csv_preview_task",
		task_name=_("CSV preview for {0}").format(group.title or group.name),
		queue="long",
		ref_doctype="Email Group",
		ref_docname=group.name,
		email_group=group.name,
		source_file_name=source_file.name,
		email_column=metadata["email_column"],
	)
	return {"queued": True, "task_id": task.task_id, "task_name": task.task_name}


# @dokos
def process_csv_preview_task(email_group: str, source_file_name: str, email_column: int):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.task_queue import get_current_task

	group = get_writable_group(email_group)
	source_file = frappe.get_doc("File", source_file_name)
	if source_file.attached_to_doctype != "Email Group" or source_file.attached_to_name != group.name:
		frappe.throw(_("The CSV file is not attached to this mailing list."))
	content = source_file.get_content()
	csv_content = content.decode("utf-8-sig") if isinstance(content, bytes) else content.lstrip("\ufeff")
	task = get_current_task()
	if task:
		task.update_stage(_("Preparing CSV preview"))
	preview = _build_csv_import_preview(group.name, csv_content, email_column, include_all_rows=True)
	if preview["needs_column_selection"]:
		frappe.throw(_("Choose the column that contains email addresses."))
	if task:
		task.store_result(preview)
		task.publish_progress(100, _("CSV preview is ready"))
	frappe.db.commit()
	return preview


# @dokos
@frappe.whitelist()
def queue_csv_import_from_preview(task_id: str):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.task_queue import enqueue_task

	preview_task = frappe.get_doc("Background Task", {"task_id": task_id})
	if preview_task.method != "frappe.email.doctype.email_group.email_group.process_csv_preview_task":
		frappe.throw(_("This task does not contain a CSV preview."))
	if preview_task.status != "Completed":
		frappe.throw(_("The CSV preview is not ready."))
	if preview_task.user != frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	group = get_writable_group(preview_task.ref_docname)
	arguments = frappe.parse_json(preview_task.arguments)
	result = frappe.parse_json(preview_task.result)
	if not result.get("counts", {}).get("admissible"):
		frappe.throw(_("The CSV preview has no eligible email addresses."))
	task = enqueue_task(
		"frappe.email.doctype.email_group.email_group.process_csv_import_task",
		task_name=_("CSV import for {0}").format(group.title or group.name),
		queue="long",
		ref_doctype="Email Group",
		ref_docname=group.name,
		on_success=notify_csv_import_task,
		on_failure=notify_csv_import_task,
		allow_user_retry=False,
		email_group=group.name,
		source_file_name=arguments["source_file_name"],
		email_column=arguments["email_column"],
	)
	return {"queued": True, "task_id": task.task_id, "task_name": task.task_name}


# @dokos
def _normalize_csv_header(value: str) -> str:
	return "".join(character for character in value.casefold() if character.isalnum())


# @dokos
def notify_csv_import_task(task, result=None, exception=None):
	from frappe.utils import get_url_to_form

	result = result or (frappe.parse_json(task.result) if task.result else {})
	counts = result.get("counts", {})
	summary = _("Imported: {0}; duplicates: {1}; excluded: {2}; errors: {3}").format(
		counts.get("imported", 0),
		counts.get("duplicate", 0) + counts.get("already_member", 0),
		counts.get("excluded", 0),
		counts.get("error", 0) + counts.get("invalid", 0),
	)
	title = _("CSV import finished") if not exception else _("CSV import stopped")
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": task.user,
			"type": "Alert",
			"title": title,
			"subject": title,
			"description": summary,
			"document_type": "Background Task",
			"document_name": task.name,
			"link": get_url_to_form("Background Task", task.name),
		}
	).insert(ignore_permissions=True)


# @dokos
def process_csv_import_task(email_group: str, source_file_name: str, email_column: int):
	from frappe.email.doctype.email_group.email_group_service import add_members, get_writable_group
	from frappe.utils.task_queue import get_current_task

	group = get_writable_group(email_group)
	if not frappe.has_permission("Email Group", "write", doc=group.name):
		frappe.throw(_("You no longer have permission to import members into this mailing list."))

	source_file = frappe.get_doc("File", source_file_name)
	if source_file.attached_to_doctype != "Email Group" or source_file.attached_to_name != group.name:
		frappe.throw(_("The CSV file is not attached to this mailing list."))
	content = source_file.get_content()
	csv_content = content.decode("utf-8-sig") if isinstance(content, bytes) else content.lstrip("\ufeff")
	preview = _build_csv_import_preview(group.name, csv_content, email_column, include_all_rows=True)
	if preview["needs_column_selection"]:
		frappe.throw(_("Choose the column that contains email addresses."))

	task = get_current_task()
	checkpoint = frappe.parse_json(task.result) if task and task.result else {}
	counts = checkpoint.get(
		"counts",
		{
			"imported": 0,
			"duplicate": 0,
			"excluded": 0,
			"invalid": 0,
			"internal_duplicate": 0,
			"already_member": 0,
			"error": 0,
		},
	)
	# @dokos
	report_rows = [row for row in checkpoint.get("rows", []) if row.get("status") != "imported"]
	last_row = checkpoint.get("last_row", 1)
	processed_count = checkpoint.get("processed_count")
	if processed_count is None:
		processed_count = sum(1 for row in preview["rows"] if row["row"] <= last_row)
	remaining_rows = [row for row in preview["rows"] if row["row"] > last_row]
	total_rows = len(preview["rows"])

	for offset in range(0, len(remaining_rows), CSV_IMPORT_BATCH_SIZE):
		batch = remaining_rows[offset : offset + CSV_IMPORT_BATCH_SIZE]
		candidates = [row for row in batch if row["status"] == "admissible"]
		result = (
			add_members(
				group.name,
				[row["email"] for row in candidates],
				origin={"origin_type": "Import", "active": 1},
			)
			if candidates
			else {"results": []}
		)
		for row, outcome in zip(candidates, result["results"]):
			row["status"] = "imported" if outcome["status"] == "added" else outcome["status"]
			row["reason"] = outcome.get("reason")
		for row in batch:
			counts[row["status"]] = counts.get(row["status"], 0) + 1
			if row["status"] != "imported":
				report_rows.append(row)
		processed_count += len(batch)
		last_row = batch[-1]["row"]
		if task:
			task.store_result(
				{
					"email_column_label": preview["email_column_label"],
					"counts": counts,
					"rows": report_rows,
					"processed_count": processed_count,
					"last_row": last_row,
				}
			)
			task.publish_progress(
				min(100, (processed_count / max(total_rows, 1)) * 100),
				_("Processed {0} of {1} rows").format(processed_count, total_rows),
			)
		frappe.db.commit()

	result = {
		"email_column_label": preview["email_column_label"],
		"counts": counts,
		"rows": report_rows,
	}
	if task:
		task.store_result(result)
	frappe.db.commit()
	return result


# @dokos
@frappe.whitelist()
def resume_csv_import_task(task_id: str):
	task_name = frappe.db.get_value("Background Task", {"task_id": task_id}, "name")
	if not task_name:
		frappe.throw(_("Background task not found."), frappe.DoesNotExistError)
	from frappe.utils.task_queue import _execute_task

	task = frappe.get_doc("Background Task", task_name)
	if task.method not in {
		"frappe.email.doctype.email_group.email_group.process_csv_import_task",
		"frappe.email.doctype.email_group.email_group.process_csv_preview_task",
	}:
		frappe.throw(_("This task does not contain a CSV import or preview."))
	if task.user != frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if task.status not in ("Failed", "Cancelled"):
		frappe.throw(_("Only failed or cancelled CSV imports can be resumed."))
	frappe.has_permission("Email Group", "write", doc=task.ref_docname, throw=True)
	task.db_set(
		{
			"status": "Queued",
			"exception": None,
			"progress": 0,
			"stage": None,
			"started_at": None,
			"ended_at": None,
		}
	)
	frappe.db.commit()
	import json

	arguments = json.loads(task.arguments) if task.arguments else {}
	frappe.enqueue(
		_execute_task,
		queue=task.queue or "long",
		job_id=task.job_id or task.task_id,
		task_id=task.task_id,
		target_method=task.method,
		task_user=task.user,
		task_on_success=task.on_success_callback,
		task_on_failure=task.on_failure_callback,
		**arguments,
	)
	return task.task_id


# @dokos
@frappe.whitelist()
def get_csv_import_report(task_id: str, start: int = 0, page_length: int = 50):
	task = frappe.get_doc("Background Task", {"task_id": task_id})
	if task.method not in {
		"frappe.email.doctype.email_group.email_group.process_csv_import_task",
		"frappe.email.doctype.email_group.email_group.process_csv_preview_task",
	}:
		frappe.throw(_("This task does not contain a CSV import or preview."))
	frappe.has_permission("Email Group", "read", doc=task.ref_docname, throw=True)

	result = frappe.parse_json(task.result) if task.result else {}
	rows = result.get("rows", [])
	if task.method == "frappe.email.doctype.email_group.email_group.process_csv_import_task":
		rows = [row for row in rows if row.get("status") != "imported"]
	start = max(int(start or 0), 0)
	page_length = min(max(int(page_length or 50), 1), 100)
	return {
		"status": task.status,
		"is_import": task.method == "frappe.email.doctype.email_group.email_group.process_csv_import_task",
		"email_column_label": result.get("email_column_label"),
		"counts": result.get("counts", {}),
		"rows": rows[start : start + page_length],
		"start": start,
		"page_length": page_length,
		"total_rows": len(rows),
	}


# @dokos
def get_dashboard_origin_type(group, source) -> str:
	if (
		source.origin_type == "Legacy"
		and group.import_doctype
		and source.reference_doctype == group.import_doctype
	):
		return "Synchronized" if group.auto_update else "Import"
	return source.origin_type


# @dokos
@frappe.whitelist()
def get_dashboard_data(
	email_group: str,
	category: str = "All",
	search: str = "",
	start: int = 0,
	page_length: int = 20,
	legal_basis: str = "",
	legal_basis_source: str = "",
	origin_type: str = "",
	relationship: str = "",
) -> dict:
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("read")
	start = max(int(start or 0), 0)
	page_length = min(max(int(page_length or 20), 1), 100)

	members = frappe.get_list(
		"Email Group Member",
		filters={"email_group": email_group},
		fields=[
			"name",
			"email",
			"canonical_email",
			"contact",
			"user",
			"membership_status",
			"unsubscribed",
			"legal_basis",
			"legal_basis_recorded_on",
			"legal_basis_source",
		],
		limit=0,
		order_by="email asc",
	)
	member_names = [member.name for member in members]
	contact_names = {member.contact for member in members if member.contact}
	user_names = {member.user for member in members if member.user}
	contact_details = get_linked_member_details("Contact", contact_names, "full_name")
	user_details = get_linked_member_details("User", user_names, "full_name")
	user_readable = frappe.has_permission("User", "read")
	member_sources = []
	if member_names:
		member_sources = frappe.get_all(
			"Email Group Member Source",
			filters={"parenttype": "Email Group Member", "parent": ["in", member_names]},
			fields=[
				"parent",
				"origin_type",
				"source",
				"reference_doctype",
				"reference_name",
				"active",
				"started_on",
				"started_by",
			],
			limit=0,
		)
	sources_by_member = get_readable_member_sources(email_group, member_sources)

	visible_members = [member for member in members if sources_by_member.get(member.name)]
	rows = []
	counts = {"all": len(visible_members), "active": 0, "unsubscribed": 0, "generic": 0}

	for member in visible_members:
		member_sources = sources_by_member[member.name]
		is_unsubscribed = bool(member.unsubscribed)
		is_active = member.membership_status == "Active" and not is_unsubscribed
		is_generic = is_generic_email(member.email, member_sources)
		counts["active"] += int(is_active)
		counts["unsubscribed"] += int(is_unsubscribed)
		counts["generic"] += int(is_generic)
		row = {
			"name": member.name,
			"email": member.email,
			"contact_label": (contact_details.get(member.contact) or {}).get("label"),
			"contact_image": (contact_details.get(member.contact) or {}).get("image"),
			"user_label": (user_details.get(member.user) or {}).get("label"),
			"user_image": (user_details.get(member.user) or {}).get("image"),
			"membership_status": member.membership_status,
			"unsubscribed": is_unsubscribed,
			"generic": is_generic,
			"legal_basis": member.legal_basis,
			"legal_basis_recorded_on": member.legal_basis_recorded_on,
			"legal_basis_source": member.legal_basis_source,
			"relationship": "Contact" if member.contact else "User" if member.user else "Unlinked",
			"canonical_email": member.canonical_email,
			"sources": [
				{
					"origin_type": get_dashboard_origin_type(group, source),
					"reference_doctype": source.reference_doctype,
					"reference_name": source.reference_name,
					"source": source.source,
					"started_on": source.started_on,
					"started_by": source.started_by if user_readable else None,
				}
				for source in member_sources
			],
		}
		rows.append(row)

	filtered_rows = [row for row in rows if dashboard_category_matches(row, category)]
	if legal_basis:
		filtered_rows = [row for row in filtered_rows if row["legal_basis"] == legal_basis]
	if legal_basis_source:
		filtered_rows = [row for row in filtered_rows if row["legal_basis_source"] == legal_basis_source]
	if origin_type:
		filtered_rows = [
			row
			for row in filtered_rows
			if any(source["origin_type"] == origin_type for source in row["sources"])
		]
	if relationship:
		filtered_rows = [row for row in filtered_rows if row["relationship"] == relationship]
	if search:
		needle = search.strip().casefold()
		filtered_rows = [
			row
			for row in filtered_rows
			if needle in (row["email"] or "").casefold()
			or needle in (row["contact_label"] or "").casefold()
			or needle in (row["user_label"] or "").casefold()
			or any(
				needle in (source.get("reference_name") or "").casefold()
				or needle in (source.get("reference_doctype") or "").casefold()
				for source in row["sources"]
			)
		]

	group_sources = []
	if frappe.has_permission("Email Group Source", "read"):
		group_sources = frappe.get_list(
			"Email Group Source",
			filters={"email_group": email_group},
			fields=[
				"name",
				"source_doctype",
				"filters",
				"last_sync_status",
				"last_sync_at",
				"last_sync_summary",
				"last_sync_error",
			],
			limit=0,
			order_by="last_sync_at desc",
		)
	failed_sources = sum(source.last_sync_status == "Failed" for source in group_sources)
	# @dokos
	synchronization = get_email_group_sync_status(email_group)
	newsletter = get_linked_newsletters(email_group)

	page = filtered_rows[start : start + page_length]
	unsubscribed_on = get_member_unsubscribe_dates(
		group, [row["canonical_email"] for row in page if row["unsubscribed"]]
	)
	for row in page:
		row["unsubscribed_on"] = unsubscribed_on.get(row["canonical_email"])
		row.pop("canonical_email")
	return {
		"counts": counts,
		"failed_sources": failed_sources,
		"synchronization": synchronization,
		"sources": group_sources,
		"newsletters": newsletter["items"],
		"newsletters_available": newsletter["available"],
		"members": page,
		"total": len(filtered_rows),
		"start": start,
		"page_length": page_length,
	}


# @dokos
def is_generic_email(email: str, member_sources: list) -> bool:
	local_part = (email or "").split("@", 1)[0].casefold()
	return local_part in GENERIC_EMAIL_PREFIXES or any(
		source.origin_type == "Generic" for source in member_sources
	)


# @dokos
@frappe.whitelist()
def get_copy_addresses_data(
	email_group: str,
	include_generic: bool = True,
	selected_emails: list[str] | str | None = None,
	for_sending: bool = False,
) -> dict:
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("read")
	if frappe.utils.cint(for_sending):
		frappe.has_permission("Email Group", doc=email_group, ptype="email", throw=True)
	members = frappe.get_list(
		"Email Group Member",
		filters={"email_group": email_group},
		fields=["name", "email", "canonical_email", "membership_status", "unsubscribed"],
		limit=0,
		order_by="email asc",
	)
	member_names = [member.name for member in members]
	member_sources = (
		frappe.get_all(
			"Email Group Member Source",
			filters={"parenttype": "Email Group Member", "parent": ["in", member_names]},
			fields=["parent", "origin_type", "source", "reference_doctype", "reference_name"],
			limit=0,
		)
		if member_names
		else []
	)
	sources_by_member = get_readable_member_sources(email_group, member_sources)
	visible_members = [member for member in members if sources_by_member.get(member.name)]
	canonical_emails = list({member.canonical_email for member in visible_members if member.canonical_email})
	global_unsubscribes = set()
	active_oppositions = {}
	email_unsubscribe = frappe.qb.DocType("Email Unsubscribe")
	for start in range(0, len(canonical_emails), 500):
		batch = canonical_emails[start : start + 500]
		global_unsubscribes.update(
			frappe.qb.from_(email_unsubscribe)
			.select(Lower(Trim(email_unsubscribe.email)))
			.where(email_unsubscribe.global_unsubscribe == 1)
			.where(Lower(Trim(email_unsubscribe.email)).isin(batch))
			.run(pluck=True)
		)
		for opposition in frappe.get_all(
			"Email Group Unsubscribe",
			filters={"canonical_email": ["in", batch], "status": "Active"},
			fields=["canonical_email", "scope", "email_group", "email_group_type"],
			limit=0,
		):
			active_oppositions.setdefault(opposition.canonical_email, []).append(opposition)

	counts = {
		"active": 0,
		"inactive": 0,
		"unsubscribed": 0,
		"invalid": 0,
		"generic": 0,
		"recipients": 0,
	}
	eligible_addresses = []
	include_generic = frappe.utils.cint(include_generic)
	for member in visible_members:
		if member.membership_status != "Active":
			counts["inactive"] += 1
			continue
		counts["active"] += 1
		address = (member.email or "").strip()
		validated = validate_email_address(address, throw=False)
		valid_address = (
			bool(validated) and "," not in validated and validated.casefold() == address.casefold()
		)
		if not valid_address:
			counts["invalid"] += 1
			continue

		canonical_email = (member.canonical_email or address).strip().casefold()
		is_unsubscribed = bool(member.unsubscribed or canonical_email in global_unsubscribes)
		is_unsubscribed = is_unsubscribed or any(
			opposition.scope == "All Email Groups"
			or (opposition.scope == "List" and opposition.email_group == group.name)
			or (opposition.scope == "Type" and opposition.email_group_type == group.email_group_type)
			for opposition in active_oppositions.get(canonical_email, [])
		)
		if is_unsubscribed:
			counts["unsubscribed"] += 1
			continue

		is_generic = is_generic_email(address, sources_by_member[member.name])
		if is_generic:
			counts["generic"] += 1
		if is_generic and not include_generic:
			continue
		eligible_addresses.append(address)

	if frappe.utils.cint(for_sending) and selected_emails is not None:
		if isinstance(selected_emails, str):
			selected_emails = split_emails(selected_emails)
		eligible_by_canonical = {email.strip().casefold(): email for email in eligible_addresses}
		requested = list(
			dict.fromkeys(email.strip().casefold() for email in selected_emails if email and email.strip())
		)
		if any(email not in eligible_by_canonical for email in requested):
			frappe.throw(_("One or more selected addresses are no longer eligible. Refresh the list."))
		eligible_addresses = [eligible_by_canonical[email] for email in requested]

	counts["recipients"] = len(eligible_addresses)
	return {"emails": eligible_addresses, "counts": counts}


# @dokos
def validate_email_group_recipients(email_group: str, recipients: str, cc: str, bcc: str):
	if isinstance(recipients, list):
		recipients = ", ".join(recipients)
	if isinstance(cc, list):
		cc = ", ".join(cc)
	if isinstance(bcc, list):
		bcc = ", ".join(bcc)
	if split_emails(recipients) or split_emails(cc):
		frappe.throw(_("Mailing list addresses must be sent in BCC."))
	if not (addresses := split_emails(bcc)):
		frappe.throw(_("Select at least one mailing list address."))
	get_copy_addresses_data(email_group, selected_emails=addresses, for_sending=True)


# @dokos
@frappe.whitelist()
def get_dashboard_emails(email_group: str) -> list[str]:
	return get_copy_addresses_data(email_group)["emails"]


# @dokos
def dashboard_category_matches(member: dict, category: str) -> bool:
	if category == "Active":
		return member["membership_status"] == "Active" and not member["unsubscribed"]
	if category == "Unsubscribed":
		return member["unsubscribed"]
	if category == "Generic":
		return member["generic"]
	return True


# @dokos
def get_readable_member_sources(email_group: str, member_sources: list) -> dict:
	readable_references = {}
	references_by_doctype = {}
	for source in member_sources:
		if source.reference_doctype and source.reference_name:
			references_by_doctype.setdefault(source.reference_doctype, set()).add(source.reference_name)

	for doctype, names in references_by_doctype.items():
		try:
			if not frappe.has_permission(doctype, "read"):
				continue
			readable_references[doctype] = {
				row.name
				for row in frappe.get_list(
					doctype,
					filters={"name": ["in", list(names)]},
					fields=["name"],
					limit=0,
				)
			}
		except (frappe.DoesNotExistError, frappe.PermissionError, frappe.ValidationError):
			continue

	readable_source_names = set()
	source_names = {source.source for source in member_sources if source.source}
	if source_names and frappe.has_permission("Email Group Source", "read"):
		readable_source_names = {
			row.name
			for row in frappe.get_list(
				"Email Group Source",
				filters={"name": ["in", list(source_names)], "email_group": email_group},
				fields=["name"],
				limit=0,
			)
		}

	group_readable = frappe.has_permission("Email Group", "read", doc=email_group)
	result = {}
	for source in member_sources:
		if source.reference_doctype and source.reference_name:
			readable = source.reference_name in readable_references.get(source.reference_doctype, set())
		elif source.source:
			readable = source.source in readable_source_names
		else:
			# @dokos
			readable = group_readable and source.origin_type in (
				"Manual",
				"Import",
				"Synchronized",
				"Legacy",
			)
		if readable:
			result.setdefault(source.parent, []).append(source)
	return result


# @dokos
def get_member_unsubscribe_dates(group, canonical_emails: list[str]) -> dict:
	if not canonical_emails or not frappe.has_permission("Email Group Unsubscribe", "read"):
		return {}
	oppositions = frappe.get_list(
		"Email Group Unsubscribe",
		filters={"canonical_email": ["in", canonical_emails], "status": "Active"},
		fields=["canonical_email", "scope", "email_group", "email_group_type", "creation"],
		limit=0,
		order_by="creation desc",
	)
	result = {}
	for opposition in oppositions:
		applies = (
			opposition.scope == "All Email Groups"
			or (opposition.scope == "List" and opposition.email_group == group.name)
			or (opposition.scope == "Type" and opposition.email_group_type == group.email_group_type)
		)
		if applies:
			result.setdefault(opposition.canonical_email, opposition.creation)
	return result


# @dokos
def get_linked_member_details(doctype: str, names: set[str], label_field: str) -> dict:
	if not names or not frappe.has_permission(doctype, "read"):
		return {}
	meta = frappe.get_meta(doctype)
	if not meta.get_field(label_field):
		label_field = "name"
	image_field = "user_image" if doctype == "User" else "image"
	fields = ["name", label_field]
	if meta.get_field(image_field):
		fields.append(image_field)
	return {
		row.name: {"label": row.get(label_field), "image": row.get(image_field)}
		for row in frappe.get_list(
			doctype,
			filters={"name": ["in", list(names)]},
			fields=fields,
			limit=0,
		)
	}


# @dokos
def get_linked_newsletters(email_group: str) -> dict:
	if not frappe.db.exists("DocType", "Newsletter") or not frappe.has_permission("Newsletter", "read"):
		return {"available": False, "items": []}
	meta = frappe.get_meta("Newsletter")
	group_field = next(
		(
			field.fieldname
			for field in meta.fields
			if field.fieldtype == "Link" and field.options == "Email Group"
		),
		None,
	)
	if not group_field:
		return {"available": False, "items": []}
	fields = ["name", "modified"]
	if meta.title_field and meta.title_field != "name":
		fields.append(meta.title_field)
	if meta.get_field("status"):
		fields.append("status")
	rows = frappe.get_list(
		"Newsletter",
		filters={group_field: email_group},
		fields=fields,
		limit=50,
		order_by="modified desc",
	)
	return {
		"available": True,
		"items": [
			{
				"name": row.name,
				"title": row.get(meta.title_field) if meta.title_field else row.name,
				"status": row.get("status"),
				"modified": row.modified,
			}
			for row in rows
		],
	}


@frappe.whitelist()
# @dokos
def import_from(name: str | int, doctype: str, filters: Any = None, auto_update: bool = False):
	nlist = frappe.get_doc("Email Group", name)
	# @dokos
	nlist.check_permission("write")
	return nlist.import_from(doctype, filters, auto_update)


# @dokos
@frappe.whitelist()
def save_import_source_config(name: str, doctype: str, filters: Any = None) -> str:
	group = frappe.get_doc("Email Group", name)
	group.check_permission("write")
	group.import_doctype = doctype
	group.import_filters = filters if isinstance(filters, str) else frappe.as_json(filters or [])
	group.auto_update = 1
	group.membership_mode = "Dynamic"
	group.save()
	return group.import_source


@frappe.whitelist()
def add_subscribers(name: str | int, email_list: str | list[str] | tuple[str, ...]):
	# @dokos
	from frappe.email.doctype.email_group.email_group_service import add_members

	if not isinstance(email_list, list | tuple):
		email_list = email_list.replace(",", "\n").split("\n")

	template = frappe.db.get_value("Email Group", name, "welcome_email_template")
	welcome_email = frappe.get_doc("Email Template", template) if template else None

	# @dokos
	result = add_members(name, list(email_list))
	# @dokos: an address that was already an active member only gains a Manual source — keep
	# reporting it as already subscribed and don't resend the welcome email (dokos/dodock!9146).
	added = [item for item in result["results"] if item["status"] == "added" and not item["already_active"]]
	already_subscribed = result["counts"]["duplicate"] + result["counts"]["added"] - len(added)
	for item in added:
		send_welcome_email(welcome_email, item["email"], name)

	# @dokos
	messages = [_("{0} subscribers added").format(len(added))]
	if already_subscribed:
		messages.append(_("{0} already subscribed to this group").format(already_subscribed))
	if result["counts"]["excluded"]:
		messages.append(_("{0} excluded").format(result["counts"]["excluded"]))
	if result["counts"]["error"]:
		messages.append(_("{0} invalid").format(result["counts"]["error"]))

	# @dokos
	frappe.msgprint("<br>".join(messages))

	return frappe.get_doc("Email Group", name).update_total_subscribers()


# @dokos
@frappe.whitelist()
def remove_email_group_members(
	email_group: str, member_names: list[str] | str, reason: str | None = None
) -> dict:
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("write")
	if group.email_group_type == "Service":
		if not isinstance(reason, str) or not reason.strip():
			frappe.throw(_("A reason is required to remove members from a Service mailing list."))
		reason = reason.strip()
	else:
		reason = _("Removed by a mailing list manager.")
	if isinstance(member_names, str):
		member_names = frappe.parse_json(member_names)
	if not isinstance(member_names, list) or not member_names:
		frappe.throw(_("Select at least one mailing list member."))
	member_names = list(dict.fromkeys(member_names))
	if not all(isinstance(name, str) and name for name in member_names):
		frappe.throw(_("Invalid mailing list member selection."))
	members = frappe.get_all(
		"Email Group Member",
		filters={"name": ["in", member_names], "email_group": group.name},
		fields=["name", "email"],
		limit=0,
	)
	if len(members) != len(member_names):
		frappe.throw(
			_("One or more selected members do not belong to this mailing list."),
			frappe.PermissionError,
		)
	from frappe.email.doctype.email_group.email_group_service import create_opposition

	for member in members:
		create_opposition(
			member.email,
			scope="List",
			email_group=group.name,
			source="Manual",
			reason=reason,
		)
	return {"removed": len(members)}


def send_welcome_email(welcome_email, email, email_group):
	"""Send welcome email for the subscribers of a given email group."""
	if not welcome_email:
		return

	args = dict(email=email, email_group=email_group)
	message = frappe.render_template(welcome_email.response_, args, restrict_globals=True)
	frappe.sendmail(email, subject=welcome_email.subject, message=message)


def add_query_params(url: str, params: dict) -> str:
	from urllib.parse import urlencode, urlparse, urlunparse

	if not params:
		return url

	query_string = urlencode(params)
	parsed = list(urlparse(url))
	if parsed[4]:
		parsed[4] += f"&{query_string}"
	else:
		parsed[4] = query_string

	return urlunparse(parsed)


# @dokos
def queue_email_group_sync(email_group: str, trigger: str = "Manual", log_name: str | None = None) -> dict:
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.task_queue import enqueue_task

	if trigger == "Manual" or trigger == "Retry":
		group = get_writable_group(email_group)
	else:
		group = frappe.get_doc("Email Group", email_group)
	lock = frappe.cache.lock(f"email_group_sync_enqueue:{group.name}", timeout=30)
	if not lock.acquire(blocking=False):
		return {"queued": False, "reason": "busy"}
	try:
		mark_stale_email_group_syncs(group.name)
		active_log = frappe.db.get_value(
			"Email Group Sync Log",
			{"email_group": group.name, "status": ["in", ["Queued", "Running"]]},
			"name",
		)
		if active_log and active_log != log_name:
			return {"queued": False, "log_name": active_log}
		if log_name:
			retry_source = frappe.get_doc("Email Group Sync Log", log_name)
			if retry_source.email_group != group.name or retry_source.status not in (
				"Failed",
				"Interrupted",
				"Cancelled",
			):
				frappe.throw(_("This synchronization cannot be retried."))
			scheduled_for = retry_source.scheduled_for
		else:
			retry_source = None
			scheduled_for = None
			if trigger == "Scheduled":
				from frappe.utils import get_datetime_in_timezone, get_system_timezone

				scheduled_for = get_datetime_in_timezone(get_system_timezone()).date()
		log = frappe.get_doc(
			{
				"doctype": "Email Group Sync Log",
				"email_group": group.name,
				"trigger": "Retry" if retry_source else trigger,
				"scheduled_for": scheduled_for,
				"retry_of": retry_source.name if retry_source else None,
				"status": "Queued",
			}
		).insert()
		task = enqueue_task(
			"frappe.email.doctype.email_group.email_group.process_email_group_sync_task",
			task_name=_("Synchronize mailing list: {0}").format(group.title),
			queue="long",
			ref_doctype="Email Group",
			ref_docname=group.name,
			allow_user_retry=False,
			on_failure=mark_email_group_sync_failed,
			email_group=group.name,
			log_name=log.name,
		)
		log.db_set("background_task_id", task.task_id)
		return {"queued": True, "log_name": log.name, "task_id": task.task_id}
	finally:
		lock.release()


# @dokos
@frappe.whitelist()
def synchronize_email_group_now(email_group: str) -> dict:
	frappe.has_permission("Email Group", "write", doc=email_group, throw=True)
	return queue_email_group_sync(email_group, trigger="Manual")


# @dokos
def schedule_due_email_group_syncs():
	from frappe.utils import get_datetime_in_timezone, get_system_timezone, get_time

	local_now = get_datetime_in_timezone(get_system_timezone())
	for row in frappe.get_all(
		"Email Group",
		filters={"auto_update": 1},
		fields=["name", "daily_sync_time"],
		limit=0,
	):
		scheduled_time = get_time(row.daily_sync_time or "06:00:00")
		if scheduled_time > local_now.time().replace(tzinfo=None):
			continue
		if frappe.db.exists(
			"Email Group Sync Log", {"email_group": row.name, "scheduled_for": local_now.date()}
		):
			continue
		queue_email_group_sync(row.name, trigger="Scheduled")


# @dokos
def process_email_group_sync_task(email_group: str, log_name: str) -> dict:
	from frappe.email.doctype.email_group_source.email_group_source import synchronize_sources

	group = frappe.get_doc("Email Group", email_group)
	log = frappe.get_doc("Email Group Sync Log", log_name)
	lock = _get_email_group_sync_lock(group.name)
	if not _acquire_email_group_sync_lock(lock, group.name, log.name):
		log.db_set(
			{
				"status": "Interrupted",
				"ended_at": frappe.utils.now_datetime(),
				"error_details": _("Another synchronization is already running."),
			}
		)
		return {"status": "Interrupted"}
	log.db_set({"status": "Running", "started_at": frappe.utils.now_datetime()})
	try:
		frappe.has_permission("Email Group", "write", doc=group.name, throw=True)
		before_active_emails = set(
			frappe.get_all(
				"Email Group Member",
				filters={"email_group": group.name, "membership_status": "Active"},
				pluck="canonical_email",
				limit=0,
			)
		)
		legacy_result = None
		legacy_error = None
		if group.import_doctype and not group.import_source:
			frappe.db.savepoint("email_group_sync_legacy_import")
			try:
				legacy_result = group.import_data()
			except Exception:
				legacy_error = frappe.get_traceback()
				frappe.db.rollback(save_point="email_group_sync_legacy_import")
		results = synchronize_sources(group.name)
		group.update_total_subscribers()
		after_active_emails = set(
			frappe.get_all(
				"Email Group Member",
				filters={"email_group": group.name, "membership_status": "Active"},
				pluck="canonical_email",
				limit=0,
			)
		)
		entries = len(after_active_emails - before_active_emails)
		exits = len(before_active_emails - after_active_emails)
		exclusions = sum(
			counts.get("excluded", 0)
			for result in results
			for counts in (result.get("counts", {}), result.get("resolution_counts", {}))
		)
		errors = sum(
			max(
				result.get("counts", {}).get("error", 0)
				+ result.get("resolution_counts", {}).get("error", 0)
				+ result.get("resolution_counts", {}).get("no_permission", 0),
				int(result.get("status") == "Failed"),
			)
			for result in results
		) + int(bool(legacy_error))
		details = {
			"legacy_import_added": legacy_result or 0,
			"legacy_import_error": legacy_error,
			"sources": results,
		}
		log.db_set(
			{
				"status": "Failed" if errors else "Succeeded",
				"ended_at": frappe.utils.now_datetime(),
				"entries": entries,
				"exits": exits,
				"exclusions": exclusions,
				"errors": errors,
				"details": frappe.as_json(details),
				"error_details": legacy_error or None,
			}
		)
		return details
	except Exception:
		log.db_set(
			{
				"status": "Failed",
				"ended_at": frappe.utils.now_datetime(),
				"errors": 1,
				"error_details": frappe.get_traceback(),
			}
		)
		raise
	finally:
		lock.release()


# @dokos
def mark_email_group_sync_failed(log_name: str, task=None, exception=None, **kwargs):
	if not frappe.db.exists("Email Group Sync Log", log_name):
		return
	log = frappe.get_doc("Email Group Sync Log", log_name)
	if log.status in ("Queued", "Running"):
		log.db_set(
			{
				"status": "Failed",
				"ended_at": frappe.utils.now_datetime(),
				"errors": max(log.errors or 0, 1),
				"error_details": getattr(task, "exception", None) or log.error_details,
			}
		)


# @dokos
@frappe.whitelist()
def retry_email_group_sync(log_name: str) -> dict:
	log = frappe.get_doc("Email Group Sync Log", log_name)
	frappe.has_permission("Email Group", "write", doc=log.email_group, throw=True)
	return queue_email_group_sync(log.email_group, trigger="Retry", log_name=log.name)


# @dokos
@frappe.whitelist()
def get_email_group_sync_logs(email_group: str) -> list[dict]:
	frappe.has_permission("Email Group", "read", doc=email_group, throw=True)
	mark_stale_email_group_syncs(email_group)
	rows = frappe.get_all(
		"Email Group Sync Log",
		filters={"email_group": email_group},
		fields=[
			"name",
			"trigger",
			"status",
			"started_at",
			"ended_at",
			"entries",
			"exits",
			"exclusions",
			"errors",
			"background_task_id",
		],
		order_by="creation desc",
		limit=5,
	)
	for row in rows:
		task = None
		if row.background_task_id:
			task = frappe.db.get_value(
				"Background Task",
				{"task_id": row.background_task_id},
				["status", "ref_doctype", "ref_docname"],
				as_dict=True,
			)
		row["can_cancel"] = bool(
			frappe.has_permission("Email Group", "write", doc=email_group)
			and row.status in ("Queued", "Running")
			and task
			and task.status in ("Queued", "Running")
			and task.ref_doctype == "Email Group"
			and task.ref_docname == email_group
		)
	return rows


# @dokos
def get_email_group_sync_status(email_group: str) -> dict:
	mark_stale_email_group_syncs(email_group)
	rows = frappe.get_all(
		"Email Group Sync Log",
		filters={"email_group": email_group},
		fields=[
			"name",
			"status",
			"started_at",
			"ended_at",
			"entries",
			"exits",
			"exclusions",
			"errors",
		],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else {}


# @dokos: keyed by site, so that freeing a stale lock never touches another site's sync.
def _get_email_group_sync_lock(email_group: str):
	return frappe.cache.lock(frappe.cache.make_key(f"email_group_sync:{email_group}"), timeout=86400)


# @dokos: a sync killed while it runs (cancelled, stopped from its task or RQ job, worker
# crash) never reaches its `finally`, so its lock stays held for 24 hours and every retry
# ends as "Interrupted". The lock is stale once no other sync of the list is active.
def _acquire_email_group_sync_lock(lock, email_group: str, log_name: str) -> bool:
	if lock.acquire(blocking=False):
		return True
	mark_stale_email_group_syncs(email_group)
	if frappe.db.exists(
		"Email Group Sync Log",
		{
			"email_group": email_group,
			"status": ["in", ["Queued", "Running"]],
			"name": ["!=", log_name],
		},
	):
		return False
	lock.redis.delete(lock.name)
	return lock.acquire(blocking=False)


# @dokos
def mark_stale_email_group_syncs(email_group: str):
	rows = frappe.get_all(
		"Email Group Sync Log",
		filters={"email_group": email_group, "status": ["in", ["Queued", "Running"]]},
		fields=["name", "creation", "started_at", "background_task_id"],
		limit=0,
	)
	now = frappe.utils.now_datetime()
	for row in rows:
		task_status = None
		if row.background_task_id:
			task_status = frappe.db.get_value(
				"Background Task", {"task_id": row.background_task_id}, "status"
			)
		if task_status == "Cancelled":
			frappe.db.set_value(
				"Email Group Sync Log",
				row.name,
				{"status": "Cancelled", "ended_at": now},
				update_modified=False,
			)
			continue
		last_activity = row.started_at or row.creation
		if frappe.utils.time_diff_in_seconds(now, last_activity) <= 86400:
			continue
		frappe.db.set_value(
			"Email Group Sync Log",
			row.name,
			{
				"status": "Interrupted",
				"ended_at": now,
				"error_details": _("The background task stopped before the synchronization completed."),
			},
			update_modified=False,
		)


# @dokos
@frappe.whitelist()
def cancel_email_group_sync(log_name: str) -> dict:
	log = frappe.get_doc("Email Group Sync Log", log_name)
	frappe.has_permission("Email Group", "write", doc=log.email_group, throw=True)
	if log.status not in ("Queued", "Running") or not log.background_task_id:
		frappe.throw(_("This synchronization cannot be cancelled."))
	task_name = frappe.db.get_value("Background Task", {"task_id": log.background_task_id}, "name")
	if not task_name:
		frappe.throw(_("This synchronization cannot be cancelled."))
	task = frappe.get_doc("Background Task", task_name)
	if task.ref_doctype != "Email Group" or task.ref_docname != log.email_group:
		frappe.throw(_("This synchronization cannot be cancelled."))
	from frappe.core.doctype.background_task.background_task import _stop_task

	_stop_task(task)
	log.db_set({"status": "Cancelled", "ended_at": frappe.utils.now_datetime()})
	return {"cancelled": True, "log_name": log.name}


# @dokos
@frappe.whitelist()
def get_email_group_sync_log(log_name: str) -> dict:
	log = frappe.get_doc("Email Group Sync Log", log_name)
	frappe.has_permission("Email Group", "read", doc=log.email_group, throw=True)
	return {
		field: log.get(field)
		for field in (
			"name",
			"email_group",
			"trigger",
			"scheduled_for",
			"retry_of",
			"status",
			"started_at",
			"ended_at",
			"entries",
			"exits",
			"exclusions",
			"errors",
			"details",
			"error_details",
		)
	}


@frappe.whitelist()
def run_import_now(name):
	frappe.has_permission("Email Group", "write", doc=name, throw=True)
	nlist = frappe.get_doc("Email Group", name)
	if not nlist.import_doctype:
		frappe.throw(_("No import source configured"))
	if nlist.import_source:
		from frappe.email.doctype.email_group_source.email_group_source import synchronize_source

		result = synchronize_source(frappe.get_doc("Email Group Source", nlist.import_source))
		nlist.update_total_subscribers()
		return result["counts"]["added"]
	count = nlist.import_data()
	nlist.update_total_subscribers()
	return count
