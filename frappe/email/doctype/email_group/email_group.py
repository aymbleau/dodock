# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

import contextlib
from typing import Any

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import parse_addr, validate_email_address


class EmailGroup(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		add_query_parameters: DF.Check
		auto_update: DF.Check
		confirmation_email_template: DF.Link | None
		import_doctype: DF.Link | None
		import_filters: DF.SmallText | None
		title: DF.Data
		total_subscribers: DF.Int
		welcome_email_template: DF.Link | None
		welcome_url: DF.Data | None
	# end: auto-generated types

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

	def import_data(self):  # @dokos
		meta = frappe.get_meta(self.import_doctype)  # type: ignore

		email_field = next(
			(
				d.fieldname
				for d in meta.fields
				# @dokos: Read Only too, since onload offers every Email-option field (e.g. Customer.email_id)
				if d.fieldtype in ("Data", "Small Text", "Text", "Code", "Read Only") and d.options == "Email"
			),
			None,
		)
		if not email_field:
			frappe.throw(
				_("No Email field found in {0}").format(self.import_doctype),  # @dokos
				title=_("Invalid Doctype"),
			)

		import_filters = frappe.parse_json(self.import_filters) if self.import_filters else {}  # @dokos

		unsubscribed_field = "unsubscribed" if meta.get_field("unsubscribed") else None
		emails = set()
		added = 0
		for user in frappe.get_all(
			self.import_doctype, [email_field, unsubscribed_field or "name"], filters=import_filters
		):
			try:
				if email := parse_addr(user.get(email_field))[1] if user.get(email_field) else None:
					emails.add(email)
					frappe.get_doc(
						{
							"doctype": "Email Group Member",
							"email_group": self.name,
							"email": email,
							"unsubscribed": user.get(unsubscribed_field) if unsubscribed_field else 0,
						}
					).insert(ignore_permissions=True, ignore_if_duplicate=True)
					added += 1
			except (frappe.UniqueValidationError, frappe.InvalidEmailAddressError):
				frappe.clear_last_message()

		if emails:
			for user in frappe.get_all(
				"Email Group Member", filters={"email_group": self.name, "email": ("not in", list(emails))}
			):
				frappe.delete_doc("Email Group Member", user.name)

		return added

	def update_total_subscribers(self):
		self.total_subscribers = self.get_total_subscribers()
		self.db_update()
		return self.total_subscribers

	def get_total_subscribers(self):
		return frappe.db.count("Email Group Member", {"email_group": self.name})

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
def import_from(name: str | int, doctype: str, filters: Any = None, auto_update: bool = False):  # @dokos
	nlist = frappe.get_doc("Email Group", name)
	if nlist.has_permission("write"):
		return nlist.import_from(doctype, filters, auto_update)  # @dokos


@frappe.whitelist()
def add_subscribers(name: str | int, email_list: str | list[str] | tuple[str, ...]):
	if not isinstance(email_list, list | tuple):
		email_list = email_list.replace(",", "\n").split("\n")

	template = frappe.db.get_value("Email Group", name, "welcome_email_template")
	welcome_email = frappe.get_doc("Email Template", template) if template else None

	count = 0
	already_subscribed = 0  # @dokos
	for email in email_list:
		email = email.strip()
		parsed_email = validate_email_address(email, False)

		if parsed_email:
			if not frappe.db.get_value("Email Group Member", {"email_group": name, "email": parsed_email}):
				frappe.get_doc(
					{"doctype": "Email Group Member", "email_group": name, "email": parsed_email}
				).insert(ignore_permissions=frappe.flags.ignore_permissions)

				send_welcome_email(welcome_email, parsed_email, name)

				count += 1
			else:
				already_subscribed += 1  # @dokos (upstream: `pass`)
		else:
			frappe.msgprint(_("{0} is not a valid Email Address").format(email))

	# @dokos: report the already-subscribed count separately. Upstream swallows that case in a
	# bare `else: pass` and always prints "0 subscribers added", which is what users saw when
	# re-adding a contact to a group from the Contact form's Email Groups card.
	messages = [_("{0} subscribers added").format(count)]  # @dokos
	if already_subscribed:  # @dokos
		messages.append(_("{0} already subscribed to this group").format(already_subscribed))  # @dokos

	frappe.msgprint("<br>".join(messages))  # @dokos

	return frappe.get_doc("Email Group", name).update_total_subscribers()


def send_welcome_email(welcome_email, email, email_group):
	"""Send welcome email for the subscribers of a given email group."""
	if not welcome_email:
		return

	args = dict(email=email, email_group=email_group)
	message = frappe.render_template(welcome_email.response_, args)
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
