# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json  # @dokos

import frappe  # @dokos
from frappe import _  # @dokos
from frappe.model.document import Document
from frappe.utils import nowdate  # @dokos
from frappe.utils.data import evaluate_filters  # @dokos

PRINT_HEADING_FIELD = "select_print_heading"  # @dokos


class PrintHeading(Document):
	_DOCTYPE_NAME = "Print Heading"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		condition: DF.Code | None
		condition_type: DF.Literal["Filters", "Python"]
		description: DF.SmallText | None
		document_type: DF.Link | None
		filters: DF.Code | None
		print_heading: DF.Data
	# end: auto-generated types

	# @dokos: optional condition to set the heading automatically on save
	def validate(self):
		if not self.document_type:
			self.condition = self.filters = None
			return

		if not frappe.get_meta(self.document_type).has_field(PRINT_HEADING_FIELD):
			frappe.throw(
				_("Document Type {0} has no print heading field").format(frappe.bold(_(self.document_type)))
			)

		if self.condition_type == "Filters":
			self.condition = None
		else:
			self.filters = None

		self.validate_condition()

	def validate_condition(self):
		try:
			if self.condition_type == "Python":
				if self.condition:
					compile(self.condition, "<condition>", "eval")
			else:
				evaluate_filters(frappe.new_doc(self.document_type), json.loads(self.filters or "[]"))
		except Exception:
			frappe.throw(_("The condition of this print heading is invalid"))

	def has_condition(self) -> bool:
		if self.condition_type == "Python":
			return bool((self.condition or "").strip())
		return bool(json.loads(self.filters or "[]"))

	def matches(self, doc: Document) -> bool:
		if self.condition_type == "Python":
			return bool(frappe.safe_eval(self.condition, None, {"doc": doc, "nowdate": nowdate}))
		return evaluate_filters(doc, json.loads(self.filters or "[]"))


# @dokos: doc_events "*" validate hook
def set_print_heading(doc: Document, method: str | None = None) -> None:
	"""Fill `select_print_heading` with the first Print Heading (by name) whose condition matches.

	The field is only filled when it is empty: a heading chosen by the user, or set by the
	document's own code, is never replaced. Headings without a condition are never applied.
	"""
	if not doc.meta.has_field(PRINT_HEADING_FIELD) or doc.get(PRINT_HEADING_FIELD):
		return

	if not frappe.db.has_column("Print Heading", "document_type"):
		return  # not migrated yet

	for name in frappe.get_all(
		"Print Heading", filters={"document_type": doc.doctype}, order_by="name asc", pluck="name"
	):
		heading: PrintHeading = frappe.get_cached_doc("Print Heading", name)
		if heading.has_condition() and _matches(heading, doc):
			doc.set(PRINT_HEADING_FIELD, heading.name)
			return


def _matches(heading: PrintHeading, doc: Document) -> bool:
	"""A condition that fails at run time must not block the save: log it and skip the heading."""
	try:
		return heading.matches(doc)
	except Exception:
		frappe.log_error(title=_("Print heading condition failed: {0}").format(heading.name))
		return False


# @dokos: only document types with a print heading field can have a condition
@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_document_types(doctype, txt, searchfield, start, page_len, filters):
	doctypes = set(
		frappe.get_all("DocField", filters={"fieldname": PRINT_HEADING_FIELD}, pluck="parent")
	) | set(frappe.get_all("Custom Field", filters={"fieldname": PRINT_HEADING_FIELD}, pluck="dt"))
	txt = (txt or "").lower()
	matches = sorted(d for d in doctypes if txt in d.lower() or txt in _(d).lower())
	return [[d] for d in matches[start : start + page_len]]
