# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

import frappe
from frappe import _
from frappe.model.document import Document


# @dokos
class EmailGroupSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.email.doctype.email_group_disabled_doctype.email_group_disabled_doctype import (
			EmailGroupDisabledDoctype,
		)
		from frappe.types import DF

		disabled_doctypes: DF.Table[EmailGroupDisabledDoctype]
		enabled: DF.Check
	# end: auto-generated types


# @dokos
def is_enabled() -> bool:
	return bool(frappe.get_single("Email Group Settings").enabled)


# @dokos
def ensure_enabled():
	if not is_enabled():
		frappe.throw(_("Distribution lists are disabled."))


# @dokos
def is_doctype_enabled(doctype: str) -> bool:
	settings = frappe.get_single("Email Group Settings")
	return all(row.target_doctype != doctype for row in settings.disabled_doctypes)
