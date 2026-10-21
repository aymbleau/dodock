# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
import frappe
from frappe import _
from frappe.model.document import Document


# @dokos
class EmailGroupMemberEvent(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		actor: DF.Link | None
		event_type: DF.Literal[
			"Subscribed", "Unsubscribed", "Commercial Opposition", "Opposition Revoked", "Delivery Error"
		]
		occurred_on: DF.Datetime
		reason: DF.SmallText | None
		reference_doctype: DF.Link | None
		reference_name: DF.DynamicLink | None
	# end: auto-generated types

	# @dokos
	def validate(self):
		if self.is_new() and not self.flags.allow_event_creation:
			frappe.throw(_("Mailing list member history can only be recorded by the system."))
