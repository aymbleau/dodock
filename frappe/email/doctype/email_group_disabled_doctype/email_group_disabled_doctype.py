# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from frappe.model.document import Document


# @dokos
class EmailGroupDisabledDoctype(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		target_doctype: DF.Link
	# end: auto-generated types
