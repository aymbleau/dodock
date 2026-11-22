# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

# @dokos
import csv
from collections import Counter
from datetime import date
from io import StringIO
from typing import Any

import frappe
from frappe import _
from frappe.model.document import Document

# @dokos
from frappe.email.doctype.email_group.member_dashboard_filters import MemberDashboardFilters

# @dokos
from frappe.query_builder.functions import Lower, Trim
from frappe.utils import split_emails, validate_email_address


class EmailGroup(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		add_query_parameters: DF.Check
		auto_update: DF.Check
		confirmation_email_template: DF.Link | None
		daily_sync_time: DF.Time | None
		default_legal_basis: DF.Literal[
			"Consent (Opt-In)", "Legitimate Interest", "Contractual Necessity", "Legacy - Undocumented"
		]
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
		if not self.is_new():
			self.total_subscribers = self.get_total_subscribers()
			self.validate_nature_lock()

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
	def validate_nature_lock(self):
		frappe.db.get_value("Email Group", self.name, "name", for_update=True)
		previous = self.get_doc_before_save()
		if previous and previous.email_group_type != self.email_group_type and previous.has_been_used():
			frappe.throw(_("The list nature cannot be changed after an email has been sent.", context="Email Group"))
		self.nature_locked = bool(previous and previous.nature_locked)

	# @dokos
	def has_been_used(self):
		return bool(self.nature_locked or frappe.db.exists("Email Queue", {
			"reference_doctype": "Email Group", "reference_name": self.name,
		}))

	def onload(self):
		singles = [d.name for d in frappe.get_all("DocType", "name", {"issingle": 1})]
		import_types = [
			{"value": d.parent, "label": f"{_(d.parent)} ({_(d.label)})"}
			for d in frappe.get_all("DocField", ("parent", "label"), {"options": "Email"})
			if d.parent not in singles
		]
		import_types.sort(key=lambda x: x["label"])
		self.get("__onload").import_types = import_types
		# @dokos
		self.get("__onload").nature_locked = not self.is_new() and self.has_been_used()

	# @dokos
	def import_from(self, doctype, filters=None, auto_update=False):
		if auto_update:
			from frappe.email.doctype.email_group_source.email_group_source import synchronize_source

			source_name = save_import_source_config(self.name, doctype, filters)
			source = frappe.get_doc("Email Group Source", source_name)
			result = synchronize_source(source)
			source.db_set(
				{
					"last_sync_status": "Succeeded",
					"last_sync_at": frappe.utils.now_datetime(),
					"last_sync_summary": result["summary"],
					"last_sync_error": None,
				},
				update_modified=False,
			)
			self.reload()
			added = result["counts"]["added"]
		else:
			added = self.import_data(doctype=doctype, filters=filters or {}, auto_update=False)
		self.update_total_subscribers()
		return added

	# @dokos
	def import_data(self, *, doctype=None, filters=None, auto_update=None):
		from frappe.email.doctype.email_group.email_group_resolver import (
			_first_email_field,
			get_discovery_handlers,
			resolve_candidates,
		)
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		# @dokos
		doctype = doctype or self.import_doctype
		filters = self.import_filters if filters is None else filters
		auto_update = self.auto_update if auto_update is None else auto_update
		frappe.has_permission(doctype, "read", throw=True)
		generic_email_field = _first_email_field(doctype)
		# @dokos: a source that can never yield an address must fail loudly, so auto_update_email_groups logs it
		if not generic_email_field and not (
			get_discovery_handlers(doctype)
			or frappe.db.exists("Dynamic Link", {"parenttype": "Contact", "link_doctype": doctype})
		):
			frappe.throw(
				_("No Email field found in {0}").format(doctype),
				title=_("Invalid Doctype"),
			)

		import_filters = frappe.parse_json(filters) if isinstance(filters, str) else filters or {}
		# @dokos: carry the source's own opt-out so synchronize_members records a List opposition
		unsubscribed_field = "unsubscribed" if frappe.get_meta(doctype).get_field("unsubscribed") else None
		rows = frappe.get_list(
			doctype,
			fields=["name", unsubscribed_field] if unsubscribed_field else ["name"],
			filters=import_filters,
		)
		unsubscribed = {row.name for row in rows if unsubscribed_field and row.get(unsubscribed_field)}
		references = [{"reference_doctype": doctype, "reference_name": row.name} for row in rows]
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
			origin_type="Synchronized" if auto_update else "Import",
			reference_doctype=doctype,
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

	# @dokos
	def update_total_subscribers(self):
		self.total_subscribers = self.get_total_subscribers()
		self.db_set("total_subscribers", self.total_subscribers, update_modified=False)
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
	column_mapping: Any = None,
):
	return _build_csv_import_preview(
		email_group,
		csv_content,
		email_column,
		start=start,
		page_length=page_length,
		column_mapping=column_mapping,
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
	column_mapping: Any = None,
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
	except csv.Error, UnicodeError:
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
			}
	else:
		try:
			column = int(email_column)
		except TypeError, ValueError:
			frappe.throw(_("Choose an email column."))
		if column < 0 or column >= len(headers):
			frappe.throw(_("Choose a valid email column."))

	# @dokos
	mapping = frappe.parse_json(column_mapping) if isinstance(column_mapping, str) else column_mapping or {}
	allowed_fields = ("first_name", "last_name", "subscription_status", "consent_date", "consent_origin")
	for field, index in mapping.items():
		if field not in allowed_fields:
			frappe.throw(_("Invalid CSV column mapping."))
		try:
			mapping[field] = int(index)
		except (TypeError, ValueError):
			frappe.throw(_("Invalid CSV column mapping."))
		if mapping[field] < 0 or mapping[field] >= len(headers):
			frappe.throw(_("Invalid CSV column mapping."))
	if len(set(mapping.values()) | {column}) != len(mapping) + 1:
		frappe.throw(_("Each field must use a different CSV column."))

	# @dokos
	email_counts = (
		Counter(str(row[column] or "").strip().casefold() for row in rows[1:] if column < len(row))
		if "subscription_status" in mapping
		else Counter()
	)
	counts = Counter()
	results = []
	seen = set()
	total_rows = 0
	for row_number, row in enumerate(rows[1:], start=2):
		if not any(str(value or "").strip() for value in row):
			continue

		value = str(row[column] or "").strip() if column < len(row) else ""
		result = {"row": row_number, "email": value, "status": "admissible", "reason": None}
		valid_email = False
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
				valid_email = True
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

		# @dokos
		for field, index in mapping.items():
			result[field] = str(row[index] or "").strip() if index < len(row) else ""
		if email_counts.get(value.casefold(), 0) > 1:
			result.update(
				status="invalid", reason=_("Repeated email: resolve conflicting rows before import.")
			)
		if "subscription_status" in mapping:
			status = result["subscription_status"].casefold()
			if status in (
				"subscribed",
				"inscrit",
				"inscrite",
				"active",
				"actif",
				"active",
				"1",
				"yes",
				"oui",
			):
				result["subscription_status"] = "subscribed"
			elif status in (
				"unsubscribed",
				"désinscrit",
				"désinscrite",
				"desinscrit",
				"desinscrite",
				"inactive",
				"inactif",
				"0",
				"no",
				"non",
			):
				result["subscription_status"] = "unsubscribed"
			else:
				result.update(status="invalid", reason=_("Unknown subscription status."))
		if (
			valid_email
			and result.get("subscription_status") == "unsubscribed"
			and email_counts.get(value.casefold(), 0) > 1
		):
			result.update(
				status="unsubscribe",
				reason=_("Repeated email: unsubscribe will be recorded; review conflicting rows."),
			)
		if result.get("consent_date"):
			try:
				date.fromisoformat(result["consent_date"])
			except ValueError:
				if result.get("subscription_status") == "unsubscribed" and result["status"] in (
					"admissible",
					"already_member",
					"excluded",
					"unsubscribe",
				):
					result["metadata_warning"] = _("Consent date must use YYYY-MM-DD; it will not be saved.")
					result["consent_date"] = ""
				else:
					result.update(status="invalid", reason=_("Consent date must use YYYY-MM-DD."))
		if result.get("subscription_status") == "unsubscribed" and result["status"] in (
			"admissible",
			"already_member",
			"excluded",
		):
			result["status"] = "unsubscribe"

		if result["status"] == "excluded" and any(
			result.get(field) for field in ("first_name", "last_name", "consent_date", "consent_origin")
		):
			result["metadata_warning"] = _("This row is excluded; its member details will not be imported.")

		if result["status"] in ("already_member", "unsubscribe"):
			member = get_member(group.name, result["email"].casefold())
			if member:
				conflicts = [
					field
					for field in ("first_name", "last_name", "consent_date", "consent_origin")
					if result.get(field) and member.get(field) and str(member.get(field)) != result[field]
				]
				if conflicts:
					result["metadata_conflicts"] = conflicts
		counts[result["status"]] += 1
		if include_all_rows or start <= total_rows < start + page_length:
			results.append(result)
		total_rows += 1

	return {
		"needs_column_selection": False,
		"columns": choices,
		"column_mapping": mapping,
		"email_column": column,
		"email_column_label": headers[column] or _("Column {0}").format(column + 1),
		"start": start,
		"page_length": page_length,
		"total_rows": total_rows,
		"counts": {
			"admissible": counts["admissible"],
			**({"unsubscribe": counts["unsubscribe"]} if "subscription_status" in mapping else {}),
			"internal_duplicate": counts["internal_duplicate"],
			"already_member": counts["already_member"],
			"excluded": counts["excluded"],
			"invalid": counts["invalid"],
		},
		"rows": results,
	}


# @dokos
@frappe.whitelist()
def add_csv_import(
	email_group: str,
	csv_content: str,
	email_column: int | str | None = None,
	column_mapping: Any = None,
	confirm_missing_status: bool = False,
	import_filename: str | None = None,
):
	from frappe.email.doctype.email_group.email_group_service import (
		add_members,
		create_opposition,
		get_member,
	)

	preview = _build_csv_import_preview(
		email_group, csv_content, email_column, include_all_rows=True, column_mapping=column_mapping
	)
	if preview["needs_column_selection"]:
		frappe.throw(_("Choose the column that contains email addresses."))
	if (
		"subscription_status" not in preview["column_mapping"]
		and frappe.utils.cint(confirm_missing_status) != 1
	):
		frappe.throw(_("Confirm that the file has no selected subscription status column."))

	candidates = [row for row in preview["rows"] if row["status"] == "admissible"]
	result = {"results": [], "counts": {"added": 0, "duplicate": 0, "excluded": 0, "error": 0}}
	if candidates:
		result = add_members(
			email_group,
			[row["email"] for row in candidates],
			origin={"origin_type": "Import", "active": 1, "import_filename": (import_filename or "")[:140]},
		)

	for row, outcome in zip(candidates, result["results"], strict=True):
		row["status"] = "imported" if outcome["status"] == "added" else outcome["status"]
		row["reason"] = outcome.get("reason")

	# @dokos
	for row in preview["rows"]:
		if row["status"] == "unsubscribe":
			create_opposition(row["email"], scope="List", email_group=email_group, source="Migration")
			if not get_member(email_group, row["email"].casefold()):
				frappe.get_doc(
					{
						"doctype": "Email Group Member",
						"email_group": email_group,
						"email": row["email"],
						"unsubscribed": 1,
						"sources": [{"origin_type": "Import", "active": 1}],
					}
				).insert()
			row["status"] = "unsubscribed"
		# @dokos
		if row["status"] in ("imported", "unsubscribed", "already_member"):
			member = get_member(email_group, row["email"].casefold())
			if member:
				for field in ("first_name", "last_name", "consent_date", "consent_origin"):
					if row.get(field) and not member.get(field):
						member.set(field, row[field])
				member.save()

	return {
		"email_column_label": preview["email_column_label"],
		"counts": {
			"imported": result["counts"]["added"],
			"unsubscribed": sum(row["status"] == "unsubscribed" for row in preview["rows"]),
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
def _normalize_csv_header(value: str) -> str:
	return "".join(character for character in value.casefold() if character.isalnum())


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
	dashboard_filters: str = "",
) -> dict:
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("read")
	start = max(int(start or 0), 0)
	page_length = min(max(int(page_length or 20), 1), 500)  # @dokos

	members = frappe.get_list(
		"Email Group Member",
		filters={"email_group": email_group},
		fields=[
			"name",
			"creation",
			"email",
			"first_name",
			"last_name",
			"canonical_email",
			"contact",
			"user",
			"membership_status",
			"unsubscribed",
			"mailbox_not_found",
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
				"filter_snapshot",
				"import_filename",
				"active",
				"started_on",
				"started_by",
			],
			limit=0,
		)
	sources_by_member = get_readable_member_sources(email_group, member_sources)

	visible_members = [member for member in members if sources_by_member.get(member.name)]
	rows = []
	counts = {"all": len(visible_members), "active": 0, "unsubscribed": 0, "generic": 0, "error": 0}

	for member in visible_members:
		member_sources = sources_by_member[member.name]
		is_unsubscribed = bool(member.unsubscribed)
		is_active = member.membership_status == "Active" and not is_unsubscribed and not member.mailbox_not_found
		is_generic = is_generic_email(member.email, member_sources)
		counts["active"] += int(is_active)
		counts["unsubscribed"] += int(is_unsubscribed)
		counts["generic"] += int(is_generic)
		counts["error"] += int(bool(member.mailbox_not_found))
		row = {
			"name": member.name,
			"creation": member.creation,
			"email": member.email,
			"member_label": " ".join(filter(None, (member.first_name, member.last_name)))
			if not member.contact
			else "",
			"contact_label": (contact_details.get(member.contact) or {}).get("label"),
			"contact_image": (contact_details.get(member.contact) or {}).get("image"),
			"user_label": (user_details.get(member.user) or {}).get("label"),
			"user_image": (user_details.get(member.user) or {}).get("image"),
			"membership_status": member.membership_status,
			"unsubscribed": is_unsubscribed,
			"mailbox_not_found": bool(member.mailbox_not_found),
			"generic": is_generic,
			"legal_basis": member.legal_basis,
			"legal_basis_recorded_on": member.legal_basis_recorded_on,
			"legal_basis_source": member.legal_basis_source,
			"relationship": "Contact" if member.contact else "User" if member.user else "Unlinked",
			"canonical_email": member.canonical_email,
			"sources": [
				{
					"origin_type": source.origin_type,
					"reference_doctype": source.reference_doctype,
					"reference_name": source.reference_name,
					"filter_snapshot": source.filter_snapshot,
					"import_filename": source.import_filename,
					"source": source.source,
					"active": bool(source.active),
					"started_on": source.started_on if source.origin_type != "Legacy" else None,
					"started_by": source.started_by
					if user_readable and source.origin_type != "Legacy"
					else None,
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
			if any(
				(
					"Filter"
					if source["origin_type"] in ("Manual", "Generic") and source["filter_snapshot"]
					else source["origin_type"]
				)
				== origin_type
				for source in row["sources"]
			)
		]

	if relationship:
		filtered_rows = [row for row in filtered_rows if row["relationship"] == relationship]
	# @dokos
	member_filters = MemberDashboardFilters(frappe.parse_json(dashboard_filters) if dashboard_filters else [])
	filtered_rows = [row for row in filtered_rows if member_filters.matches(row)]
	if search:
		needle = search.strip().casefold()
		filtered_rows = [
			row
			for row in filtered_rows
			if needle in (row["email"] or "").casefold()
			or needle in row["member_label"].casefold()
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
		fields=["name", "email", "canonical_email", "membership_status", "unsubscribed", "mailbox_not_found"],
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
		# @dokos
		canonical_email = (member.canonical_email or member.email or "").strip().casefold()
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
		if member.membership_status != "Active":
			counts["inactive"] += 1
			continue
		counts["active"] += 1
		# @dokos
		if member.mailbox_not_found:
			continue
		address = (member.email or "").strip()
		validated = validate_email_address(address, throw=False)
		valid_address = (
			bool(validated) and "," not in validated and validated.casefold() == address.casefold()
		)
		if not valid_address:
			counts["invalid"] += 1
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
		return member["membership_status"] == "Active" and not member["unsubscribed"] and not member["mailbox_not_found"]
	if category == "Unsubscribed":
		return member["unsubscribed"]
	if category == "Error":
		return member["mailbox_not_found"]
	if category == "Generic":
		return member["generic"]
	return True


# @dokos
@frappe.whitelist(methods=["POST"])
def reset_mailbox_error(email_group: str, member_name: str):
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("write")
	member = frappe.get_doc("Email Group Member", member_name)
	member.check_permission("write")
	if member.email_group != group.name or not get_readable_member_sources(group.name, member.sources).get(member.name):
		frappe.throw(_("Email group member not found."), frappe.PermissionError)
	if not member.mailbox_not_found:
		frappe.throw(_("This address is not marked as unavailable."))
	member.db_set("mailbox_not_found", 0)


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
		except frappe.DoesNotExistError, frappe.PermissionError, frappe.ValidationError:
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
		if source.source and source.source not in readable_source_names:
			continue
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
def save_import_source_config(
	name: str, doctype: str, filters: Any = None, selection_mode: str = "Primary Contact", allow_generic_fallback: bool = True
) -> str:
	group = frappe.get_doc("Email Group", name)
	group.check_permission("write")
	from frappe.email.doctype.email_group.email_group_resolver import _first_email_field

	frappe.has_permission(doctype, "read", throw=True)
	parsed_filters = frappe.parse_json(filters) if isinstance(filters, str) else filters or []
	filters = frappe.as_json(parsed_filters)
	generic_field = _first_email_field(doctype) if allow_generic_fallback else None
	sources = frappe.get_list(
		"Email Group Source",
		filters={"email_group": group.name, "source_doctype": doctype, "enabled": 1},
		fields=["name", "filters", "contact_discovery", "selection_mode", "generic_email_field"],
		limit=0,
	)
	source_name = None
	for row in sources:
		try:
			same_filters = frappe.parse_json(row.filters or "[]") == parsed_filters
		except (ValueError, TypeError):
			continue
		if (
			same_filters
			and row.contact_discovery == "Dynamic Link"
			and row.selection_mode == selection_mode
			and (row.generic_email_field or None) == (generic_field or None)
		):
			source_name = row.name
			break
	source = (
		frappe.get_doc("Email Group Source", source_name)
		if source_name
		else frappe.new_doc("Email Group Source")
	)
	values = {
		"email_group": group.name,
		"source_doctype": doctype,
		"filters": filters or "[]",
		"contact_discovery": "Dynamic Link",
		"selection_mode": selection_mode,
		"generic_email_field": generic_field,
		"enabled": 1,
		"responsible_user": frappe.session.user,
	}
	if source.is_new():
		source.update(values)
		source.save()
	group.db_set({"auto_update": 1, "membership_mode": "Dynamic"}, update_modified=False)
	return source.name


@frappe.whitelist()
def add_subscribers(  # @dokos
	name: str | int, email_list: str | list[str] | tuple[str, ...], legal_basis: str | None = None
):
	# @dokos
	from frappe.email.doctype.email_group.email_group_service import add_members

	if not isinstance(email_list, list | tuple):
		email_list = email_list.replace(",", "\n").split("\n")

	template = frappe.db.get_value("Email Group", name, "welcome_email_template")
	welcome_email = frappe.get_doc("Email Template", template) if template else None

	# @dokos
	result = add_members(name, list(email_list), legal_basis=legal_basis)
	# @dokos: an address that was already an active member only gains a Manual source — keep
	# reporting it as already subscribed and don't resend the welcome email (dokos/dodock!9146).
	added = [item for item in result["results"] if item["status"] == "added" and not item["already_active"]]
	already_subscribed = result["counts"]["duplicate"] + result["counts"]["added"] - len(added)
	for item in added:
		send_welcome_email(welcome_email, item["email"], name)

	# @dokos
	messages = [_("{0} subscribers added", context="Email Group").format(len(added))]
	if already_subscribed:
		messages.append(_("{0} already subscribed to this group", context="Email Group").format(already_subscribed))
	if result["counts"]["excluded"]:
		messages.append(_("{0} excluded", context="Email Group").format(result["counts"]["excluded"]))
	if result["counts"]["error"]:
		messages.append(_("{0} invalid", context="Email Group").format(result["counts"]["error"]))

	# @dokos
	frappe.msgprint("<br>".join(messages), alert=True, indicator="green")

	return frappe.get_doc("Email Group", name).update_total_subscribers()


# @dokos
@frappe.whitelist()
def remove_email_group_members(
	email_group: str, member_names: list[str] | str, reason: str | None = None, action: str = "unsubscribe"
) -> dict:
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("write")
	if action not in ("remove", "unsubscribe"):
		frappe.throw(_("Invalid member action."))
	if action == "unsubscribe" and group.email_group_type == "Service":
		if not isinstance(reason, str) or not reason.strip():
			frappe.throw(_("A reason is required to remove members from a Service mailing list."))
		reason = reason.strip()
	elif action == "unsubscribe":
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
		if action == "remove":
			member_doc = frappe.get_doc("Email Group Member", member.name)
			member_doc.manually_removed = 1
			for source in member_doc.sources:
				if source.active:
					source.active = 0
					source.ended_on = frappe.utils.now_datetime()
					frappe.db.set_value(
						"Email Group Member Source", source.name,
						{"active": 0, "ended_on": source.ended_on}, update_modified=False,
					)
			member_doc.save()
			continue
		create_opposition(
			member.email,
			scope="List",
			email_group=group.name,
			source="Manual",
			reason=reason,
		)
	if action == "remove":
		group.update_total_subscribers()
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
		job_id = f"email_group_sync::{log.name}"
		frappe.enqueue(
			"frappe.email.doctype.email_group.email_group.process_email_group_sync_task",
			queue="long",
			job_id=job_id,
			enqueue_after_commit=True,
			email_group=group.name,
			log_name=log.name,
		)
		log.db_set("background_task_id", job_id)
		return {"queued": True, "log_name": log.name, "task_id": job_id}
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
	# @dokos
	if log.status != "Queued":
		return {"status": log.status}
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
	# @dokos
	log.reload()
	if log.status != "Queued":
		lock.release()
		return {"status": log.status}
	log.db_set({"status": "Running", "started_at": frappe.utils.now_datetime()})
	frappe.db.savepoint("email_group_sync_task")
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
		# @dokos
		scheduled = log.trigger == "Scheduled" or bool(log.scheduled_for)
		results = (
			synchronize_sources(group.name, run_as_responsible=True)
			if scheduled
			else synchronize_sources(group.name)
		)
		# @dokos
		configuration_error = None
		if not frappe.db.exists("Email Group Source", {"email_group": group.name, "enabled": 1}):
			configuration_error = _(
				"Configure a dynamic source with a responsible user before synchronization."
			)
			frappe.log_error(
				title=_("Mailing list synchronization failed"),
				message=configuration_error,
				reference_doctype="Email Group",
				reference_name=group.name,
			)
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
		) + int(bool(configuration_error))
		details = {
			"configuration_error": configuration_error,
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
				"error_details": configuration_error,
			}
		)
		return details
	except Exception:
		error = frappe.get_traceback()
		frappe.db.rollback(save_point="email_group_sync_task")
		log.db_set(
			{
				"status": "Failed",
				"ended_at": frappe.utils.now_datetime(),
				"errors": 1,
				"error_details": error,
			}
		)
		frappe.log_error(title=_("Email Group synchronization failed"), message=error)
		return {"status": "Failed"}
	finally:
		lock.release()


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
	can_write = frappe.has_permission("Email Group", "write", doc=email_group)
	for row in rows:
		row["can_cancel"] = bool(
			can_write
			and row.status in ("Queued", "Running")
			and _get_email_group_sync_job_status(row) in _CANCELLABLE_SYNC_JOB_STATUSES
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
		# @dokos: a job stopped outside the dashboard (e.g. from RQ Job) never writes its log.
		# @dokos
		job_status = _get_email_group_sync_job_status(row)
		if job_status in _STOPPED_SYNC_JOB_STATUSES:
			frappe.db.set_value(
				"Email Group Sync Log",
				row.name,
				{"status": "Cancelled", "ended_at": now},
				update_modified=False,
			)
			continue
		# @dokos
		if job_status in _CANCELLABLE_SYNC_JOB_STATUSES:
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
	job = _get_email_group_sync_job(log) if log.status in ("Queued", "Running") else None
	if not job or not _stop_email_group_sync_job(job):
		frappe.throw(_("This synchronization cannot be cancelled."))
	log.db_set({"status": "Cancelled", "ended_at": frappe.utils.now_datetime()})
	return {"cancelled": True, "log_name": log.name}


# @dokos: v5 has no Background Task DocType (develop only). A sync is a plain RQ job
# enqueued as f"email_group_sync::{log.name}" and its id is kept in background_task_id.
_CANCELLABLE_SYNC_JOB_STATUSES = ("queued", "started", "deferred", "scheduled")
_STOPPED_SYNC_JOB_STATUSES = ("stopped", "canceled")


# @dokos
def _get_email_group_sync_job(log):
	# Only the job queued for this log can be stopped through it.
	if not log.background_task_id or log.background_task_id != f"email_group_sync::{log.name}":
		return None
	from frappe.utils.background_jobs import get_job

	return get_job(log.background_task_id)


# @dokos
def _get_email_group_sync_job_status(log) -> str | None:
	job = _get_email_group_sync_job(log)
	status = job.get_status(refresh=False) if job else None
	return getattr(status, "value", status)


# @dokos
def _stop_email_group_sync_job(job) -> bool:
	from rq.command import send_stop_job_command
	from rq.exceptions import InvalidJobOperation, NoSuchJobError
	from rq.job import JobStatus

	from frappe.utils.background_jobs import get_redis_conn

	try:
		status = job.get_status(refresh=True)
		if status == JobStatus.STARTED:
			send_stop_job_command(connection=get_redis_conn(), job_id=job.id)
		elif status in _CANCELLABLE_SYNC_JOB_STATUSES:
			job.cancel()
		else:
			return False
	except InvalidJobOperation, NoSuchJobError:
		# The job finished or vanished in the meantime.
		return False
	return True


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


# @dokos
@frappe.whitelist()
def run_import_now(name: str) -> dict:
	return synchronize_email_group_now(name)
