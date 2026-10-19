# Copyright (c) 2022, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
from datetime import timedelta

import frappe
from frappe import _, msgprint
from frappe.utils import cint, cstr, escape_html, get_url, now_datetime
from frappe.utils.data import add_to_date, getdate
from frappe.utils.verified_command import get_signed_params, verify_request

# After this percent of failures in every batch, entire batch is aborted.
# This usually indicates a systemic failure so we shouldn't keep trying to send emails.
EMAIL_QUEUE_BATCH_FAILURE_THRESHOLD_PERCENT = 0.33
EMAIL_QUEUE_BATCH_FAILURE_THRESHOLD_COUNT = 10


def get_emails_sent_this_month(email_account=None):
	"""Get count of emails sent from a specific email account.
	:param email_account: name of the email account used to send mail
	if email_account=None, email account filter is not applied while counting
	"""
	today = getdate()
	month_start = today.replace(day=1)
	filters = {
		"status": "Sent",
		"creation": [">=", str(month_start)],
	}
	if email_account:
		filters["email_account"] = email_account

	return frappe.db.count("Email Queue", filters=filters)


def get_emails_sent_today(email_account=None):
	"""Get count of emails sent from a specific email account.
	:param email_account: name of the email account used to send mail
	if email_account=None, email account filter is not applied while counting
	"""
	q = """
		SELECT
			COUNT(`name`)
		FROM
			`tabEmail Queue`
		WHERE
			`status` in ('Sent', 'Not Sent', 'Sending')
			AND
			`creation` > %(since)s
	"""

	q_args = {"since": add_to_date(now_datetime(), hours=-24)}
	if email_account is not None:
		if email_account:
			q += " AND email_account = %(email_account)s"
			q_args["email_account"] = email_account
		else:
			q += " AND (email_account is null OR email_account='')"

	return frappe.db.sql(q, q_args)[0][0]


def get_unsubscribe_message(unsubscribe_message: str, expose_recipients: str) -> "frappe._dict[str, str]":
	unsubscribe_message = unsubscribe_message or _("Unsubscribe")
	unsubscribe_link = f'<a href="<!--unsubscribe_url-->" target="_blank">{unsubscribe_message}</a>'
	unsubscribe_html = _("{0} to stop receiving emails of this type").format(unsubscribe_link)
	html = f"""<div class="email-unsubscribe">
			<!--cc_message-->
			<div>
				{unsubscribe_html}
			</div>
		</div>"""

	text = f"\n\n{unsubscribe_message}: <!--unsubscribe_url-->\n"
	if expose_recipients == "footer":
		text = f"\n<!--cc_message-->{text}"

	return frappe._dict(html=html, text=text)


def get_unsubcribed_url(reference_doctype, reference_name, email, unsubscribe_method, unsubscribe_params):
	params = {
		"email": cstr(email),
		"doctype": cstr(reference_doctype),
		"name": cstr(reference_name),
	}
	if unsubscribe_params:
		params.update(frappe.parse_json(unsubscribe_params))

	return get_url(unsubscribe_method + "?" + get_signed_params(params))


# @dokos
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def unsubscribe(doctype: str, name: str, email: str):
	# unsubsribe from comments and communications
	# @dokos
	request_method = getattr(getattr(frappe.local, "request", None), "method", "GET")
	if request_method == "POST":
		if not frappe.in_test and not verify_mailing_list_confirmation(doctype, name, email):
			return frappe.respond_as_web_page(
				_("Invalid Link"),
				_("This link is invalid or expired. Please make sure you have pasted correctly."),
				indicator_color="red",
				http_status_code=403,
			)
	elif not frappe.in_test and not verify_request():
		return

	# @dokos
	if doctype == "Email Group":
		group = frappe.db.get_value("Email Group", name, ["name", "email_group_type"], as_dict=True)
		if not group or group.email_group_type != "Marketing":
			frappe.throw(_("This unsubscribe link is invalid."))
		action = frappe.form_dict.get("action")
		if action in ("confirm-list", "confirm-marketing") and request_method != "POST":
			return return_mailing_list_confirmation(
				email, name, "list" if action == "confirm-list" else "marketing"
			)
		if action in ("list", "marketing"):
			return return_mailing_list_confirmation(email, name, action)
		if action not in ("confirm-list", "confirm-marketing"):
			return return_mailing_list_preferences(email, name)

		from frappe.email.doctype.email_group.email_group_service import (
			normalize_email,
			preserve_legacy_unsubscribes,
			refresh_legacy_unsubscribed,
		)

		normalized_email = normalize_email(email)
		canonical_email = normalized_email.casefold()
		scope = "List" if action == "confirm-list" else "Type"
		target = name if scope == "List" else "Marketing"
		active_key = "|".join([canonical_email, scope, target])
		if not frappe.db.exists("Email Group Unsubscribe", {"active_key": active_key}):
			preserve_legacy_unsubscribes(canonical_email)
			try:
				frappe.get_doc(
					{
						"doctype": "Email Group Unsubscribe",
						"email": normalized_email,
						"scope": scope,
						"email_group": name if scope == "List" else None,
						"email_group_type": "Marketing" if scope == "Type" else None,
						"status": "Active",
						"source": "Self Service",
					}
				).insert(ignore_permissions=True)
			except frappe.DuplicateEntryError:
				frappe.db.rollback()
			else:
				refresh_legacy_unsubscribed(canonical_email)
				frappe.db.commit()
		return return_unsubscribed_page(email, doctype, name)

	try:
		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": email,
				"reference_doctype": doctype,
				"reference_name": name,
			}
		).insert(ignore_permissions=True)

	except frappe.DuplicateEntryError:
		frappe.db.rollback()

	else:
		frappe.db.commit()

	return_unsubscribed_page(email, doctype, name)


def return_unsubscribed_page(email, doctype, name):
	frappe.respond_as_web_page(
		_("Unsubscribed"),
		_("{0} has left the conversation in {1} {2}").format(email, _(doctype), name),
		indicator_color="green",
	)


# @dokos
def return_mailing_list_preferences(email: str, email_group: str):
	params = {"doctype": "Email Group", "name": email_group, "email": email}
	# @dokos
	list_url = get_url(
		"api/method/frappe.email.queue.unsubscribe?" + get_signed_params({**params, "action": "list"})
	)
	marketing_url = get_url(
		"api/method/frappe.email.queue.unsubscribe?" + get_signed_params({**params, "action": "marketing"})
	)
	group_title = escape_html(frappe.db.get_value("Email Group", email_group, "title") or email_group)
	html = '<p>{0}</p><ul><li><a href="{1}">{2}</a></li><li><a href="{3}">{4}</a></li></ul>'.format(
		_("Choose how you want to update your email preferences for {0}.").format(group_title),
		escape_html(list_url),
		_("Unsubscribe from this mailing list"),
		escape_html(marketing_url),
		_("Opt out of all commercial communications"),
	)
	frappe.respond_as_web_page(_("Email Preferences"), html, indicator_color="blue")


# @dokos
def return_mailing_list_confirmation(email: str, email_group: str, action: str):
	params = {"doctype": "Email Group", "name": email_group, "email": email}
	confirmed_action = "confirm-list" if action == "list" else "confirm-marketing"
	confirmation_url = get_url(
		"api/method/frappe.email.queue.unsubscribe?"
		+ get_signed_params({**params, "action": confirmed_action})
	)
	group_title = escape_html(frappe.db.get_value("Email Group", email_group, "title") or email_group)
	if action == "list":
		message = _("Confirm that you want to unsubscribe {0} from {1}.").format(
			escape_html(email), group_title
		)
	else:
		message = _("Confirm that you want to opt {0} out of all commercial communications.").format(
			escape_html(email)
		)
	# @dokos
	from frappe.sessions import get_csrf_token

	html = '<p>{0}</p><form method="post" action="{1}"><input type="hidden" name="csrf_token" value="{2}"><button type="submit">{3}</button></form>'.format(
		message,
		escape_html(confirmation_url),
		escape_html(get_csrf_token()),
		_("Confirm unsubscribe"),
	)
	frappe.respond_as_web_page(_("Confirm email preferences"), html, indicator_color="orange")


# @dokos
def verify_mailing_list_confirmation(doctype: str, name: str, email: str) -> bool:
	query_string = frappe.safe_decode(frappe.request.query_string)
	params = {
		"doctype": doctype,
		"name": name,
		"email": email,
		"action": frappe.request.args.get("action"),
	}
	return query_string == get_signed_params(params) and params["action"] in (
		"confirm-list",
		"confirm-marketing",
	)


def flush():
	"""flush email queue, every time: called from scheduler.

	This should not be called outside of background jobs.
	"""
	from frappe.email.doctype.email_queue.email_queue import EmailQueue

	# To avoid running jobs inside unit tests
	if frappe.are_emails_muted():
		msgprint(_("Emails are muted"))

	if cint(frappe.db.get_default("suspend_email_queue")) == 1:
		return

	email_queue_batch = get_queue()
	if not email_queue_batch:
		return

	failed_email_queues = []
	for row in email_queue_batch:
		try:
			email_queue: EmailQueue = frappe.get_doc("Email Queue", row.name, for_update=True)
			email_queue.send()
		except Exception:
			frappe.get_doc("Email Queue", row.name).log_error()
			failed_email_queues.append(row.name)

			if (
				len(failed_email_queues) / len(email_queue_batch)
				> EMAIL_QUEUE_BATCH_FAILURE_THRESHOLD_PERCENT
				and len(failed_email_queues) > EMAIL_QUEUE_BATCH_FAILURE_THRESHOLD_COUNT
			):
				frappe.throw(_("Email Queue flushing aborted due to too many failures."))


def get_queue():
	batch_size = cint(frappe.conf.email_queue_batch_size) or 500
	undo_window = add_to_date(now_datetime(), seconds=-10)

	return frappe.db.sql(
		"""select
			name, sender
		from
			`tabEmail Queue`
		where
			(status='Not Sent' or status='Partially Sent') and
			(send_after is null or send_after < %(now)s) and
			(creation < %(undo_window)s)
		order
			by priority desc, retry asc, creation asc
		limit %(batch_size)s""",
		{"now": now_datetime(), "undo_window": undo_window, "batch_size": batch_size},
		as_dict=True,
	)


def retry_sending_emails():
	from frappe.email.doctype.email_queue.email_queue import get_email_retry_limit

	emails_in_sending = frappe.get_all(
		"Email Queue", filters={"status": "Sending"}, fields=["name", "modified"]
	)
	for e in emails_in_sending:
		if now_datetime() - e["modified"] > timedelta(minutes=15):
			update_fields = {}
			email_queue = frappe.get_doc("Email Queue", e["name"])
			sent_to_atleast_one_recipient = any(
				rec.recipient for rec in email_queue.recipients if rec.is_mail_sent()
			)
			if email_queue.retry < get_email_retry_limit():
				update_fields.update(
					{
						"status": "Partially Sent" if sent_to_atleast_one_recipient else "Not Sent",
						"retry": email_queue.retry + 1,
					}
				)
			else:
				update_fields.update({"status": "Error"})
				update_fields.update({"error": "Retry Limit Exceeded"})
			email_queue.update_status(**update_fields, commit=True)
