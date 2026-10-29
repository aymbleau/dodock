# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, validate_email_address


class EmailGroupMember(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		# @dokos
		from frappe.email.doctype.email_group_member_source.email_group_member_source import (
			EmailGroupMemberSource,
		)
		from frappe.types import DF

		contact: DF.Link | None
		canonical_email: DF.Data | None
		email: DF.Data
		email_group: DF.Link
		legal_basis: DF.Data | None
		legal_basis_recorded_on: DF.Datetime | None
		legal_basis_source: DF.Literal["List Default", "Explicit", "Historical"] | None
		membership_status: DF.Literal["Active", "Inactive"]
		# @dokos
		sources: DF.Table[EmailGroupMemberSource]
		unsubscribed: DF.Check
		user: DF.Link | None
	# end: auto-generated types

	# @dokos
	def before_validate(self):
		self._normalize_email()
		if self.is_new():
			self._set_legal_basis()
			self._add_manual_source()

	# @dokos
	def validate(self):
		# @dokos
		for source in self.sources:
			source.validate()
		self.membership_status = "Active" if any(source.active for source in self.sources) else "Inactive"

	def before_save(self):
		self._resolve_contact_and_user()

	# @dokos
	def _normalize_email(self):
		self.email = validate_email_address(self.email, throw=True)
		self.canonical_email = self.email.strip().casefold()

	# @dokos
	def _set_legal_basis(self):
		if self.legal_basis:
			return

		legal_basis = frappe.db.get_value("Email Group", self.email_group, "default_legal_basis")
		if legal_basis:
			self.legal_basis = legal_basis
			self.legal_basis_recorded_on = now_datetime()
			self.legal_basis_source = "List Default"

	# @dokos
	def _add_manual_source(self):
		if not self.sources:
			self.append("sources", {"origin_type": "Manual", "active": 1})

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


# @dokos
def on_doctype_update():
	from frappe.database.utils import drop_index_if_exists

	drop_index_if_exists("tabEmail Group Member", "unique_email_group_email")
	frappe.db.add_unique("Email Group Member", ("email_group", "canonical_email"))


# @dokos
def link_members_to_contact(doc, method=None):
	"""Link mailing list members that have no Contact yet to this Contact, by email address."""
	emails = {row.email_id.strip().casefold() for row in doc.email_ids if row.email_id}
	if emails:
		fill_empty_member_link("contact", doc.name, emails)


# @dokos
def link_members_to_user(doc, method=None):
	"""Link mailing list members that have no User yet to this User, by email address."""
	if doc.email:
		fill_empty_member_link("user", doc.name, {doc.email.strip().casefold()})


# @dokos
def fill_empty_member_link(fieldname: str, value: str, canonical_emails: set[str]) -> None:
	# A member is linked when it is saved. A Contact or User created later must fill the
	# empty link, but never replace a link that is already set.
	member = frappe.qb.DocType("Email Group Member")
	(
		frappe.qb.update(member)
		.set(member[fieldname], value)
		.where(member.canonical_email.isin(list(canonical_emails)))
		.where(member[fieldname].isnull() | (member[fieldname] == ""))
	).run()
