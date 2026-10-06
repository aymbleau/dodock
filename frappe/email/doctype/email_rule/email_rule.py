# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

import frappe
from frappe.model.document import Document


class EmailRule(Document):
	_DOCTYPE_NAME = "Email Rule"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		email_id: DF.Data | None
		is_no_reply: DF.Check
		is_spam: DF.Check
	# end: auto-generated types

	# @dokos: is_a_noreply_email_address() caches the "No-reply address" rules
	def on_update(self):
		frappe.client_cache.delete_value("noreply_email_rules")

	def on_trash(self):
		frappe.client_cache.delete_value("noreply_email_rules")
