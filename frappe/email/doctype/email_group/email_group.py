# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

from typing import Any

import frappe
from frappe import _
from frappe.model.document import Document


class EmailGroup(Document):
	_DOCTYPE_NAME = "Email Group"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		add_query_parameters: DF.Check
		auto_update: DF.Check
		confirmation_email_template: DF.Link | None
		default_legal_basis: DF.Literal[
			"Consent (Opt-In)", "Legitimate Interest", "Contractual Necessity", "Legacy - Undocumented"
		]
		email_group_type: DF.Literal["Service", "Marketing", "Legacy"]
		import_doctype: DF.Link | None
		import_filters: DF.SmallText | None
		membership_mode: DF.Literal["Static", "Dynamic"]
		title: DF.Data
		total_subscribers: DF.Int
		welcome_email_template: DF.Link | None
		welcome_url: DF.Data | None
	# end: auto-generated types

	# @dokos
	def validate(self):
		if self.flags.ignore_mandatory:
			return

		if self.is_new():
			if not self.email_group_type:
				frappe.throw(_("A mailing list type is required."))
			if not self.default_legal_basis:
				frappe.throw(_("A default legal basis is required."))

		if self.email_group_type == "Marketing":
			self.default_legal_basis = "Consent (Opt-In)"

	def onload(self):
		singles = [d.name for d in frappe.get_all("DocType", "name", {"issingle": 1})]
		import_types = [
			{"value": d.parent, "label": f"{_(d.parent)} ({_(d.label)})"}
			for d in frappe.get_all("DocField", ("parent", "label"), {"options": "Email"})
			if d.parent not in singles
		]
		import_types.sort(key=lambda x: x["label"])
		self.get("__onload").import_types = import_types

	def import_from(self, doctype, filters=None, auto_update=False):
		"""Extract Email Addresses from given doctype and add them to the current list"""
		self.import_doctype = doctype  # @dokos
		self.import_filters = filters or None  # @dokos
		self.auto_update = auto_update  # @dokos

		added = self.import_data()  # @dokos

		self.update_total_subscribers()  # @dokos
		return added  # @dokos

	# @dokos
	def import_data(self):
		from frappe.email.doctype.email_group.email_group_resolver import (
			_first_email_field,
			get_discovery_handlers,
			resolve_candidates,
		)
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		frappe.has_permission(self.import_doctype, "read", throw=True)
		generic_email_field = _first_email_field(self.import_doctype)
		# @dokos: a source that can never yield an address must fail loudly, so auto_update_email_groups logs it
		if not generic_email_field and not (
			get_discovery_handlers(self.import_doctype)
			or frappe.db.exists(
				"Dynamic Link", {"parenttype": "Contact", "link_doctype": self.import_doctype}
			)
		):
			frappe.throw(
				_("No Email field found in {0}").format(self.import_doctype),
				title=_("Invalid Doctype"),
			)

		import_filters = frappe.parse_json(self.import_filters) if self.import_filters else {}
		# @dokos: carry the source's own opt-out so synchronize_members records a List opposition
		unsubscribed_field = (
			"unsubscribed" if frappe.get_meta(self.import_doctype).get_field("unsubscribed") else None
		)
		rows = frappe.get_list(
			self.import_doctype,
			fields=["name", unsubscribed_field] if unsubscribed_field else ["name"],
			filters=import_filters,
		)
		unsubscribed = {row.name for row in rows if unsubscribed_field and row.get(unsubscribed_field)}
		references = [{"reference_doctype": self.import_doctype, "reference_name": row.name} for row in rows]
		resolved = resolve_candidates(
			references,
			email_group=self.name,
			selection_mode="Primary Contact",
			contact_discovery="Dynamic Link",
			generic_email_field=generic_email_field,
			allow_generic_fallback=True,
		)
		candidates = [
			{
				"email": row["email"],
				"reference_doctype": row["reference_doctype"],
				"reference_name": row["reference_name"],
				"contact": row.get("contact"),
				"user": row.get("user"),
				"unsubscribed": row["reference_name"] in unsubscribed,  # @dokos
			}
			for row in resolved["results"]
			if row["status"] in ("admissible", "duplicate")
		]

		result = synchronize_members(
			self.name,
			candidates,
			origin_type="Legacy",
			reference_doctype=self.import_doctype,
		)
		# @dokos: synchronize_members rolls the whole batch back on any error and returns normally;
		# raise so run_import_now shows it and auto_update_email_groups logs it in the Error Log.
		rolled_back = _("The synchronization was rolled back because a candidate failed.")
		if errors := [
			row for row in result["results"] if row["status"] == "error" and row["reason"] != rolled_back
		]:
			frappe.throw(
				_("The import was rolled back: {0}").format(
					"; ".join(f"{row['email']}: {row['reason']}" for row in errors[:5])
				),
				title=_("Import failed"),
			)
		return result["counts"]["added"]

	def update_total_subscribers(self):
		self.total_subscribers = self.get_total_subscribers()
		self.db_update()
		return self.total_subscribers

	def get_total_subscribers(self):
		# @dokos
		return frappe.db.count(
			"Email Group Member", {"email_group": self.name, "membership_status": "Active"}
		)

	@frappe.whitelist()
	def preview_welcome_url(self, email: str | None = None) -> str | None:
		"""Get Welcome URL for the email group."""
		return self.get_welcome_url(email)

	def get_welcome_url(self, email: str | None = None) -> str | None:
		"""Get Welcome URL for the email group."""
		if not self.welcome_url:
			return None

		return (
			add_query_params(self.welcome_url, {"email": email, "email_group": self.name})
			if self.add_query_parameters
			else self.welcome_url
		)

	def on_trash(self):
		for d in frappe.get_all("Email Group Member", "name", {"email_group": self.name}):
			frappe.delete_doc("Email Group Member", d.name, force=True)


@frappe.whitelist()
# @dokos
def import_from(name: str | int, doctype: str, filters: Any = None, auto_update: bool = False):
	nlist = frappe.get_doc("Email Group", name)
	# @dokos
	nlist.check_permission("write")
	return nlist.import_from(doctype, filters, auto_update)


@frappe.whitelist()
def add_subscribers(name: str | int, email_list: str | list[str] | tuple[str, ...]):
	# @dokos
	from frappe.email.doctype.email_group.email_group_service import add_members

	if not isinstance(email_list, list | tuple):
		email_list = email_list.replace(",", "\n").split("\n")

	template = frappe.db.get_value("Email Group", name, "welcome_email_template")
	welcome_email = frappe.get_doc("Email Template", template) if template else None

	# @dokos
	result = add_members(name, list(email_list))
	# @dokos: an address that was already an active member only gains a Manual source — keep
	# reporting it as already subscribed and don't resend the welcome email (dokos/dodock!9146).
	added = [item for item in result["results"] if item["status"] == "added" and not item["already_active"]]
	already_subscribed = result["counts"]["duplicate"] + result["counts"]["added"] - len(added)
	for item in added:
		send_welcome_email(welcome_email, item["email"], name)

	# @dokos
	messages = [_("{0} subscribers added").format(len(added))]
	if already_subscribed:
		messages.append(_("{0} already subscribed to this group").format(already_subscribed))
	if result["counts"]["excluded"]:
		messages.append(_("{0} excluded").format(result["counts"]["excluded"]))
	if result["counts"]["error"]:
		messages.append(_("{0} invalid").format(result["counts"]["error"]))

	# @dokos
	frappe.msgprint("<br>".join(messages))

	return frappe.get_doc("Email Group", name).update_total_subscribers()


def send_welcome_email(welcome_email, email, email_group):
	"""Send welcome email for the subscribers of a given email group."""
	if not welcome_email:
		return

	args = dict(email=email, email_group=email_group)
	message = frappe.render_template(welcome_email.response_, args, restrict_globals=True)
	frappe.sendmail(email, subject=welcome_email.subject, message=message)


def add_query_params(url: str, params: dict) -> str:
	from urllib.parse import urlencode, urlparse, urlunparse

	if not params:
		return url

	query_string = urlencode(params)
	parsed = list(urlparse(url))
	if parsed[4]:
		parsed[4] += f"&{query_string}"
	else:
		parsed[4] = query_string

	return urlunparse(parsed)


def auto_update_email_groups():
	email_groups = frappe.get_all("Email Group", filters={"auto_update": 1}, pluck="name")
	# @dokos: one group with a broken import source must not stop the others from updating
	savepoint = "auto_update_email_group"  # @dokos
	for email_group in email_groups:
		frappe.db.savepoint(savepoint)  # @dokos
		try:  # @dokos
			doc = frappe.get_doc("Email Group", email_group)  # @dokos
			doc.import_data()  # @dokos
			doc.update_total_subscribers()  # @dokos
		except Exception:  # @dokos
			frappe.db.rollback(save_point=savepoint)  # @dokos
			frappe.log_error(  # @dokos
				title=_("Email Group {0}: automatic update failed").format(email_group),  # @dokos
				reference_doctype="Email Group",  # @dokos
				reference_name=email_group,  # @dokos
			)  # @dokos


@frappe.whitelist()
def run_import_now(name):
	frappe.has_permission("Email Group", "write", doc=name, throw=True)
	nlist = frappe.get_doc("Email Group", name)
	if not nlist.import_doctype:
		frappe.throw(_("No import source configured"))
	count = nlist.import_data()
	nlist.update_total_subscribers()
	return count
