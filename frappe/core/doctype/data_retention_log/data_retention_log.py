# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class DataRetentionLog(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		action_type: DF.Literal["", "Delete", "Anonymize", "Notice"]
		data_retention_policy: DF.Link | None
		doc_type: DF.Link | None
		document_name: DF.DynamicLink | None
		name: DF.Int | None
		user: DF.Link | None
	# end: auto-generated types

	pass
