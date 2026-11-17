# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, validate_email_address


# @dokos
class EmailGroupUnsubscribe(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		active_key: DF.Data | None
		canonical_email: DF.Data | None
		email: DF.Data
		email_group: DF.Link | None
		email_group_type: DF.Literal["Service", "Marketing", "Legacy"]
		reason: DF.SmallText | None
		revocation_reason: DF.SmallText | None
		revoked_by: DF.Link | None
		revoked_on: DF.Datetime | None
		scope: DF.Literal["List", "Type", "All Email Groups"]
		source: DF.Literal["Self Service", "Manual", "Migration", "API"]
		status: DF.Literal["Active", "Revoked"]
	# end: auto-generated types

	def validate(self):
		self.email = validate_email_address(self.email, throw=True)
		self.canonical_email = self.email.strip().casefold()
		self._validate_scope_target()
		self._check_target_permission()
		self._validate_revocation()
		self.active_key = self._get_active_key() if self.status == "Active" else None

	def _validate_scope_target(self):
		if self.scope == "List":
			if self.email_group_type in ("Service", "Marketing"):
				self.email_group_type = None
			if not self.email_group or self.email_group_type:
				frappe.throw(_("List scope requires only an email group."))
		elif self.scope == "Type":
			if not self.email_group_type or self.email_group:
				frappe.throw(_("Type scope requires only an email group type."))
		elif self.scope == "All Email Groups":
			if self.email_group_type in ("Service", "Marketing"):
				self.email_group_type = None
			if self.email_group or self.email_group_type:
				frappe.throw(_("All Email Groups scope cannot target a group or type."))

	def _check_target_permission(self):
		# Desk and REST inserts skip email_group_service, so the target check must live here too.
		if self.flags.ignore_permissions:
			return
		from frappe.email.doctype.email_group.email_group_service import check_opposition_groups_permission

		check_opposition_groups_permission(self.scope, self.email_group, self.email_group_type)
		# @dokos
		previous = self.get_doc_before_save()
		if previous and self._target_changed(previous):
			check_opposition_groups_permission(
				previous.scope, previous.email_group, previous.email_group_type
			)

	def _validate_revocation(self):
		if self.status == "Revoked":
			if not self.revocation_reason:
				frappe.throw(_("A revocation reason is required."))
			if not self.revoked_on:
				self.revoked_on = now_datetime()
			if not self.revoked_by:
				self.revoked_by = frappe.session.user
		else:
			self.revoked_on = None
			self.revoked_by = None
			self.revocation_reason = None

	def _get_active_key(self):
		target = self.email_group or self.email_group_type or ""
		return "|".join([self.canonical_email, self.scope, target])

	def revoke(self, reason: str):
		if self.status == "Revoked":
			frappe.throw(_("This opposition is already revoked."))
		if not reason or not reason.strip():
			frappe.throw(_("A revocation reason is required."))

		self.status = "Revoked"
		self.revocation_reason = reason.strip()
		self.save()

	# @dokos
	def after_insert(self):
		from frappe.email.doctype.email_group.email_group_service import record_opposition_events

		record_opposition_events(self, "created")
		if self.status == "Active":
			self._refresh_members()

	# @dokos
	def on_update(self):
		previous = self.get_doc_before_save()
		if previous and self._target_changed(previous):
			if previous.status == "Active":
				previous._refresh_members()
			if self.status == "Active":
				self._refresh_members()
		elif previous and previous.status == "Revoked" and self.status == "Active":
			self._refresh_members()
		if previous and previous.status == "Active" and self.status == "Revoked":
			from frappe.email.doctype.email_group.email_group_service import record_opposition_events

			record_opposition_events(self, "revoked")
			if not self._target_changed(previous):
				self._refresh_members()

	# @dokos
	def _target_changed(self, previous):
		return any(
			self.get(field) != previous.get(field)
			for field in ("canonical_email", "scope", "email_group", "email_group_type")
		)

	# @dokos
	def _refresh_members(self):
		from frappe.email.doctype.email_group.email_group_service import refresh_legacy_unsubscribed

		refresh_legacy_unsubscribed(
			self.canonical_email,
			email_group=self.email_group if self.scope == "List" else None,
			email_group_type=self.email_group_type if self.scope == "Type" else None,
		)
