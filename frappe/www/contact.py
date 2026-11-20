# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

from contextlib import suppress

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import escape_html, strip_html, validate_email_address

sitemap = 1


def get_context(context):
	doc = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
	if doc.is_disabled:
		frappe.local.flags.redirect_location = "/404"
		raise frappe.Redirect

	query_options = []
	if doc.query_options:
		query_options = [opt.strip() for opt in doc.query_options.replace(",", "\n").split("\n") if opt]

	out = {}
	out.update(doc.as_dict())
	out.update({"query_options": query_options, "parents": [{"name": _("Home"), "route": "/"}]})

	return out


@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
@rate_limit(limit=100, seconds=60 * 60)
def send_message(sender: str, message: str, subject: str | None = None):
	doc = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
	if doc.is_disabled:
		return

	sender = validate_email_address(sender, throw=True)
	if not strip_html(message or "").strip():
		frappe.throw(_("{0} is required").format(frappe.bold(_("Message"))), frappe.MandatoryError)

	system_language = frappe.db.get_single_value("System Settings", "language")
	subject = subject or _("Website Query", system_language)

	message = escape_html(message)

	with suppress(frappe.OutgoingEmailError):
		if forward_to_email := frappe.db.get_single_value("Contact Us Settings", "forward_to_email"):
			sender_line = _("From: {0}", system_language).format(sender)
			frappe.sendmail(
				recipients=forward_to_email,
				reply_to=sender,
				content=f"{sender_line}<br><br>{message}",
				subject=subject,
			)

		if frappe.get_single_value("Contact Us Settings", "send_acknowledgement_email"):
			frappe.sendmail(recipients=sender, **get_acknowledgement_email(doc, sender, subject, message))

	# for clearing outgoing email error message
	frappe.clear_last_message()

	# add to to-do ?
	frappe.get_doc(
		doctype="Communication",
		sender=sender,
		subject=_("New Message from Website Contact Page", system_language),
		sent_or_received="Received",
		content=message,
		status="Open",
	).insert(ignore_permissions=True)


def get_acknowledgement_email(settings, sender: str, subject: str, message: str) -> dict:
	"""Return the subject and content of the email sent back to the visitor."""
	# @dokos: let the site use its own Email Template for the acknowledgement
	if settings.acknowledgement_email_template:
		email_template = frappe.get_cached_doc("Email Template", settings.acknowledgement_email_template)
		context = {"sender": escape_html(sender), "subject": escape_html(subject), "message": message}
		email = email_template.get_formatted_email(context)
		return {"subject": email["subject"], "content": email["message"]}

	reply = _("Thank you for reaching out to us. We will get back to you at the earliest.")
	return {
		"subject": _("We've received your query!"),
		"content": f"<div style='white-space: pre-wrap'>{reply}</div>",
	}
