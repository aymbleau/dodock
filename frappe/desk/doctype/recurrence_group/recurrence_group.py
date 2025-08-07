# Copyright (c) 2025, Dokos SAS and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class RecurrenceGroup(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		rrule: DF.SmallText | None
	# end: auto-generated types

	pass
