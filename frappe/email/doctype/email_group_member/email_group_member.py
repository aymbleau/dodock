# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import frappe
from frappe.model.document import Document


class EmailGroupMember(Document):
	_DOCTYPE_NAME = "Email Group Member"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		contact: DF.Link | None
		email: DF.Data
		email_group: DF.Link
		unsubscribed: DF.Check
		user: DF.Link | None
	# end: auto-generated types

	def before_insert(self):
		self._resolve_contact_and_user()

	def before_save(self):
		self._resolve_contact_and_user()

	def _resolve_contact_and_user(self):
		from frappe.contacts.doctype.contact.contact import get_contact_name

		if self.email:
			self.contact = get_contact_name(self.email)
			self.user = frappe.db.get_value("User", {"email": self.email}, "name")

	def after_delete(self):
		email_group = frappe.get_doc("Email Group", self.email_group)
		email_group.update_total_subscribers()

	def after_insert(self):
		email_group = frappe.get_doc("Email Group", self.email_group)
		email_group.update_total_subscribers()


def after_doctype_insert():
	frappe.db.add_unique("Email Group Member", ("email_group", "email"))
