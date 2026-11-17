# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import copy  # @dokos

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, validate_email_address


class EmailGroupMember(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.email.doctype.email_group_member_event.email_group_member_event import (
			EmailGroupMemberEvent,
		)
		from frappe.email.doctype.email_group_member_source.email_group_member_source import (
			EmailGroupMemberSource,
		)
		from frappe.types import DF

		canonical_email: DF.Data | None
		contact: DF.Link | None
		email: DF.Data
		first_name: DF.Data | None
		last_name: DF.Data | None
		consent_date: DF.Date | None
		consent_origin: DF.Data | None
		email_group: DF.Link
		events: DF.Table[EmailGroupMemberEvent]
		legal_basis: DF.Data | None
		legal_basis_recorded_on: DF.Datetime | None
		legal_basis_source: DF.Literal["List Default", "Explicit", "Historical"]
		membership_status: DF.Literal["Active", "Inactive"]
		manually_removed: DF.Check
		mailbox_not_found: DF.Check
		sources: DF.Table[EmailGroupMemberSource]
		unsubscribed: DF.Check
		user: DF.Link | None
	# end: auto-generated types

	# @dokos
	def before_validate(self):
		self._normalize_email()
		if not self.is_new():
			self._preserve_unreadable_sources()
		if self.is_new():
			self._set_legal_basis()
			self._add_manual_source()
			self._record_initial_subscription()

	# @dokos
	def _readable_sources(self, sources):
		from frappe.email.doctype.email_group.email_group import get_readable_member_sources

		return get_readable_member_sources(self.email_group, sources).get(self.name, [])

	# @dokos
	def _preserve_unreadable_sources(self):
		previous = self.get_doc_before_save()
		if not previous or not previous.sources:
			return
		readable_names = {source.name for source in self._readable_sources(previous.sources)}
		unreadable = [source for source in previous.sources if source.name not in readable_names]
		if unreadable:
			unreadable_names = {source.name for source in unreadable}
			visible = [source.as_dict() for source in self.sources if source.name not in unreadable_names]
			self.set("sources", visible + [source.as_dict() for source in unreadable])

	# @dokos
	def apply_fieldlevel_read_permissions(self):
		super().apply_fieldlevel_read_permissions()
		if self.sources:
			self.set("sources", [source.as_dict() for source in self._readable_sources(self.sources)])

	# @dokos
	def copy_with_fieldlevel_read_permissions(self):
		doc = frappe.get_doc(copy.deepcopy(self.as_dict()))
		doc.apply_fieldlevel_read_permissions()
		return doc

	# @dokos
	def validate(self):
		# @dokos
		for source in self.sources:
			source.validate()
		self._record_subscription_transition()
		self.membership_status = (
			"Active" if not self.unsubscribed and any(source.active for source in self.sources) else "Inactive"
		)
		self._validate_event_history()

	# @dokos
	def _record_subscription_transition(self):
		previous = self.get_doc_before_save()
		if not previous:
			return

		if previous.unsubscribed and not self.unsubscribed:
			record_member_event(self, "Subscribed")
		elif not previous.unsubscribed and self.unsubscribed:
			record_member_event(self, "Unsubscribed")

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

	# @dokos
	def _record_initial_subscription(self):
		record_member_event(self, "Unsubscribed" if self.unsubscribed else "Subscribed")

	# @dokos
	def _validate_event_history(self):
		previous = self.get_doc_before_save()
		if not previous:
			return

		fields = ("event_type", "occurred_on", "actor", "reason", "reference_doctype", "reference_name")
		old_events = {event.name: event for event in previous.events}
		current_events = {event.name: event for event in self.events}
		if not old_events.keys() <= current_events.keys() or any(
			any(old.get(field) != current_events[name].get(field) for field in fields)
			for name, old in old_events.items()
		):
			frappe.throw(_("Mailing list member history cannot be changed."))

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
def record_member_event(
	member: EmailGroupMember,
	event_type: str,
	*,
	reason: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
	persist: bool = False,
) -> None:
	if (
		reference_doctype
		and reference_name
		and any(
			event.event_type == event_type
			and event.reference_doctype == reference_doctype
			and event.reference_name == reference_name
			for event in member.events
		)
	):
		return

	event = member.append(
		"events",
		{
			"event_type": event_type,
			"occurred_on": now_datetime(),
			"actor": frappe.session.user,
			"reason": reason,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
		},
	)
	event.flags.allow_event_creation = True
	if persist:
		event.db_insert()


# @dokos
def on_doctype_update():
	from frappe.database.utils import drop_index_if_exists

	drop_index_if_exists("tabEmail Group Member", "unique_email_group_email")
	frappe.db.add_unique("Email Group Member", ("email_group", "canonical_email"))


# @dokos
@frappe.whitelist()
def get_my_email_group_memberships() -> list[dict]:
	if frappe.session.user == "Guest":
		frappe.throw(_("Login required."), frappe.PermissionError)

	return get_memberships_for_emails(get_current_user_membership_emails())


# @dokos
def get_memberships_for_emails(canonical_emails: set[str]) -> list[dict]:
	if not canonical_emails:
		return []

	rows = frappe.get_all(
		"Email Group Member",
		filters={"canonical_email": ["in", sorted(canonical_emails)]},
		fields=["name", "email", "email_group", "membership_status", "unsubscribed"],
		limit=0,
	)
	groups = frappe.get_all(
		"Email Group",
		filters={"name": ["in", sorted({row.email_group for row in rows})]},
		fields=["name", "title", "email_group_type"],
		limit=0,
	)
	groups_by_name = {group.name: group for group in groups}
	return [
		{
			"name": row.name,
			"email": row.email,
			"email_group": row.email_group,
			"title": groups_by_name.get(row.email_group, {}).get("title", row.email_group),
			"type": groups_by_name.get(row.email_group, {}).get("email_group_type"),
			"membership_status": row.membership_status,
			"unsubscribed": bool(row.unsubscribed),
		}
		for row in rows
	]


# @dokos
def get_current_user_membership_emails(user: str | None = None) -> set[str]:
	user = user or frappe.session.user
	user_email = frappe.db.get_value("User", user, "email")
	user_emails = {user_email.strip().casefold()} if user_email and user_email.strip() else set()
	if user_emails and frappe.db.exists("Email Group Member", {"canonical_email": ["in", list(user_emails)]}):
		return user_emails

	contact = frappe.db.get_value("Contact", {"user": user}, ["name", "email_id"], as_dict=True)
	if not contact:
		return user_emails

	from frappe.contacts.doctype.contact.contact import get_contact_email_ids

	return {
		email.strip().casefold()
		for email in [contact.email_id, *get_contact_email_ids(contact.name)]
		if email and email.strip()
	}


# @dokos
def has_permission(doc, ptype="read", user=None, **kwargs):
	if ptype != "read":
		return True
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True
	if "Newsletter Manager" in frappe.get_roles(user):
		return True
	if user == "Guest":
		return False

	canonical_emails = get_current_user_membership_emails(user)
	return bool(doc.user == user or doc.canonical_email in canonical_emails)


# @dokos
def get_permission_query_conditions(user=None, **kwargs):
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return ""
	if "Newsletter Manager" in frappe.get_roles(user):
		return ""
	if user == "Guest":
		return "`tabEmail Group Member`.`name` = ''"

	conditions = [f"`tabEmail Group Member`.`user` = {frappe.db.escape(user)}"]
	canonical_emails = get_current_user_membership_emails(user)
	if canonical_emails:
		quoted_emails = ", ".join(frappe.db.escape(email) for email in sorted(canonical_emails))
		conditions.append(f"`tabEmail Group Member`.`canonical_email` in ({quoted_emails})")
	return "(" + " or ".join(conditions) + ")"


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
