# Copyright (c) 2022, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
import hashlib
import secrets
from datetime import timedelta

import frappe
from frappe import _, msgprint
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, cstr, escape_html, get_url, now_datetime
from frappe.utils.data import add_to_date, getdate
from frappe.utils.password import decrypt, encrypt
from frappe.utils.verified_command import get_signed_params, verify_request

# After this percent of failures in every batch, entire batch is aborted.
# This usually indicates a systemic failure so we shouldn't keep trying to send emails.
EMAIL_QUEUE_BATCH_FAILURE_THRESHOLD_PERCENT = 0.33
EMAIL_QUEUE_BATCH_FAILURE_THRESHOLD_COUNT = 10

# @dokos
MAILING_LIST_PREFERENCE_TOKEN_TTL = 1800
MAILING_LIST_PREFERENCE_REQUEST_TTL = 300

UNSUBSCRIBE_METHOD = "/api/method/frappe.email.queue.unsubscribe"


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
			`creation` > (NOW() - INTERVAL '24' HOUR)
	"""

	q_args = {}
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
	recipient = (
		{"token": encrypt(cstr(email))}
		if unsubscribe_method == UNSUBSCRIBE_METHOD
		else {"email": cstr(email)}
	)
	params = {
		**recipient,
		"doctype": cstr(reference_doctype),
		"name": cstr(reference_name),
	}
	if unsubscribe_params:
		params.update(frappe.parse_json(unsubscribe_params))

	return get_url(unsubscribe_method + "?" + get_signed_params(params))


# @dokos: GET and POST, the mailing-list preference forms post back here
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])  # nosemgrep: guest-whitelisted-method
def unsubscribe(doctype: str, name: str, email: str | None = None, token: str | None = None):
	# unsubsribe from comments and communications
	# @dokos
	request_method = getattr(getattr(frappe.local, "request", None), "method", "GET")
	# @dokos
	action = frappe.form_dict.get("action")
	if doctype == "Email Group" and action == "request":
		if not verify_shared_mailing_list_link(doctype, name):
			return invalid_mailing_list_link()
		if request_method == "POST":
			return request_mailing_list_verification(name, frappe.form_dict.get("email"))
		return return_mailing_list_email_form(name)
	if doctype == "Email Group" and action == "verify":
		token = frappe.form_dict.get("token")
		if request_method == "POST":
			return apply_mailing_list_preference(
				name,
				token,
				frappe.form_dict.get("choice"),
				frappe.form_dict.get("intent"),
			)
		if not verify_request():
			return
		return return_mailing_list_preference_form(name, token)
	# @dokos: decrypt after the "request"/"verify" actions above, whose `token` is a
	# preference-verification cache token, not an encrypted address.
	if token:
		email = decrypt(token)
	if not email:
		return invalid_mailing_list_link()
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
		if (not group and not (not name and action == "confirm-marketing")) or (
			group and group.email_group_type != "Marketing"
		):
			frappe.throw(_("This unsubscribe link is invalid."))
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
		if not name and action == "confirm-marketing":
			return frappe.respond_as_web_page(
				_("Unsubscribed"),
				_("This email address has been opted out of all commercial communications."),
				indicator_color="green",
			)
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


# @dokos
@frappe.whitelist(methods=["POST"])
def get_mailing_list_preference_url(email_group: str) -> str:
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("read")
	if group.email_group_type != "Marketing":
		frappe.throw(_("Preference links are only available for Marketing mailing lists."))
	params = {"doctype": "Email Group", "name": group.name, "action": "request"}
	return get_url("api/method/frappe.email.queue.unsubscribe?" + get_signed_params(params))


# @dokos
def verify_shared_mailing_list_link(doctype: str, name: str) -> bool:
	query_string = frappe.safe_decode(frappe.request.query_string)
	params = {"doctype": doctype, "name": name, "action": "request"}
	return query_string == get_signed_params(params) and bool(
		frappe.db.exists("Email Group", {"name": name, "email_group_type": "Marketing"})
	)


# @dokos
@rate_limit(limit=10, seconds=60 * 60, methods="POST")
def request_mailing_list_verification(email_group: str, email: str | None):
	from frappe.email.doctype.email_group.email_group_service import normalize_email

	group_title = frappe.db.get_value("Email Group", email_group, "title") or email_group
	message = _(
		"If this address can receive preferences for {0}, we have sent a verification link. Check your inbox to continue."
	).format(escape_html(group_title))
	try:
		normalized_email = normalize_email(email or "")
	except frappe.ValidationError:
		return frappe.respond_as_web_page(_("Check your inbox"), message, indicator_color="blue")

	canonical_email = normalized_email.casefold()
	request_hash = hashlib.sha256(canonical_email.encode()).hexdigest()
	request_key = f"mailing-list-preference-request:{email_group}:{request_hash}"
	if not frappe.cache.set(
		name=frappe.cache.make_key(request_key),
		value="1",
		ex=MAILING_LIST_PREFERENCE_REQUEST_TTL,
		nx=True,
	):
		return frappe.respond_as_web_page(_("Check your inbox"), message, indicator_color="blue")

	token = secrets.token_urlsafe(32)
	token_key = f"mailing-list-preference-token:{token}"
	frappe.cache.set(
		name=frappe.cache.make_key(token_key),
		value=frappe.as_json({"email": normalized_email, "email_group": email_group}),
		ex=MAILING_LIST_PREFERENCE_TOKEN_TTL,
	)
	verification_params = {
		"doctype": "Email Group",
		"name": email_group,
		"action": "verify",
		"token": token,
	}
	verification_url = get_url(
		"api/method/frappe.email.queue.unsubscribe?" + get_signed_params(verification_params)
	)
	try:
		frappe.sendmail(
			recipients=[normalized_email],
			subject=_("Verify your email preferences for {0}").format(group_title),
			message=_("Open this link to manage preferences for {0}: {1}").format(
				escape_html(group_title), escape_html(verification_url)
			),
			add_unsubscribe_link=0,
		)
	except frappe.OutgoingEmailError:
		frappe.cache.delete(name=frappe.cache.make_key(token_key))
		frappe.cache.delete(name=frappe.cache.make_key(request_key))
		return frappe.respond_as_web_page(
			_("Email could not be sent"),
			_("Your preferences were not changed. Please try again later."),
			indicator_color="red",
		)
	return frappe.respond_as_web_page(_("Check your inbox"), message, indicator_color="blue")


# @dokos
def return_mailing_list_email_form(email_group: str):
	if not frappe.db.exists("Email Group", {"name": email_group, "email_group_type": "Marketing"}):
		return invalid_mailing_list_link()
	group_title = escape_html(frappe.db.get_value("Email Group", email_group, "title") or email_group)
	brand_name, company_details = get_mailing_list_company_identity()
	request_url = get_url(
		"api/method/frappe.email.queue.unsubscribe?"
		+ get_signed_params({"doctype": "Email Group", "name": email_group, "action": "request"})
	)
	from frappe.sessions import get_csrf_token

	footer_links = get_mailing_list_footer_links()

	html = '{0}<p>{1}</p><form method="post" action="{2}"><input type="hidden" name="csrf_token" value="{3}"><label for="email">{4}</label><input id="email" name="email" type="email" required><button type="submit">{5}</button></form>{6}'.format(
		company_details,
		_("Manage preferences for {0}.").format(group_title),
		escape_html(request_url),
		escape_html(get_csrf_token()),
		_("Email address"),
		_("Continue"),
		footer_links,
	)
	return frappe.respond_as_web_page(brand_name or group_title, html, indicator_color="blue")


# @dokos
def return_mailing_list_preference_form(email_group: str, token: str | None):
	from frappe.sessions import get_csrf_token

	verification = get_mailing_list_verification(token)
	if not verification or verification["email_group"] != email_group:
		return invalid_mailing_list_link()
	group_title = escape_html(frappe.db.get_value("Email Group", email_group, "title") or email_group)
	company_name, company_details = get_mailing_list_company_identity()
	footer_links = get_mailing_list_footer_links()
	confirmation_url = get_url(
		"api/method/frappe.email.queue.unsubscribe?"
		+ get_signed_params(
			{"doctype": "Email Group", "name": email_group, "action": "verify", "token": token}
		)
	)
	html = '{0}<p>{1}</p><p>{2}</p><form method="post" action="{3}"><input type="hidden" name="csrf_token" value="{4}"><fieldset><legend>{5}</legend><label><input type="radio" name="choice" value="list" required>{6}</label><label><input type="radio" name="choice" value="marketing">{7}</label></fieldset><p>{8}</p><button name="intent" value="confirm" type="submit">{9}</button><button name="intent" value="cancel" type="submit">{10}</button></form>{11}'.format(
		company_details,
		_("You receive {0} at {1}.").format(group_title, escape_html(verification["email"])),
		_("Manage your email preferences."),
		escape_html(confirmation_url),
		escape_html(get_csrf_token()),
		_("Choose what you want to do"),
		_("Unsubscribe from this list"),
		_("Opt out of all commercial communications"),
		_("Service messages required for your relationship with us will continue."),
		_("Confirm"),
		_("Cancel"),
		footer_links,
	)
	return frappe.respond_as_web_page(company_name or group_title, html, indicator_color="blue")


# @dokos
def get_mailing_list_verification(token: str | None):
	if not token:
		return None
	value = frappe.cache.get(name=frappe.cache.make_key(f"mailing-list-preference-token:{token}"))
	return frappe.parse_json(frappe.safe_decode(value)) if value else None


# @dokos
def get_mailing_list_footer_links() -> str:
	from frappe.utils import validate_url

	links = []
	for item in frappe.get_website_settings("footer_items") or []:
		label = item.get("label")
		url = item.get("url")
		if not label or not url:
			continue
		if not (url.startswith("/") and not url.startswith("//")) and not validate_url(
			url, valid_schemes=("http", "https")
		):
			continue
		links.append('<li><a href="{0}">{1}</a></li>'.format(escape_html(url), escape_html(label)))
	return "<ul>{}</ul>".format("".join(links)) if links else ""


# @dokos
def get_mailing_list_company_identity() -> tuple[str, str]:
	name = frappe.get_website_settings("app_name") or frappe.get_system_settings("app_name") or ""
	details = [
		frappe.get_website_settings("copyright"),
		frappe.get_website_settings("address"),
	]
	company_details = "".join("<p>{}</p>".format(escape_html(detail)) for detail in details if detail)
	return escape_html(name) or escape_html(details[0] if details[0] else ""), company_details


# @dokos
def apply_mailing_list_preference(
	email_group: str, token: str | None, choice: str | None, intent: str | None
):
	from frappe.email.doctype.email_group.email_group_service import (
		normalize_email,
		preserve_legacy_unsubscribes,
		refresh_legacy_unsubscribed,
	)

	query_string = frappe.safe_decode(frappe.request.query_string)
	params = {
		"doctype": "Email Group",
		"name": email_group,
		"action": "verify",
		"token": token,
	}
	if query_string != get_signed_params(params):
		return invalid_mailing_list_link()
	cache_key = frappe.cache.make_key(f"mailing-list-preference-token:{token}")
	verification = frappe.cache.getdel(cache_key)
	verification = frappe.parse_json(frappe.safe_decode(verification)) if verification else None
	if not verification or verification["email_group"] != email_group:
		return invalid_mailing_list_link()
	if intent == "cancel":
		return frappe.respond_as_web_page(_("No changes made"), _("Your preferences were not changed."))
	if intent != "confirm" or choice not in ("list", "marketing"):
		return invalid_mailing_list_link()
	group = frappe.db.get_value("Email Group", email_group, ["name", "email_group_type"], as_dict=True)
	if not group or group.email_group_type != "Marketing":
		return invalid_mailing_list_link()
	normalized_email = normalize_email(verification["email"])
	canonical_email = normalized_email.casefold()
	scope = "List" if choice == "list" else "Type"
	target = email_group if scope == "List" else "Marketing"
	active_key = "|".join([canonical_email, scope, target])
	if not frappe.db.exists("Email Group Unsubscribe", {"active_key": active_key}):
		preserve_legacy_unsubscribes(canonical_email)
		frappe.db.savepoint("mailing_list_preference")
		try:
			frappe.get_doc(
				{
					"doctype": "Email Group Unsubscribe",
					"email": normalized_email,
					"scope": scope,
					"email_group": email_group if scope == "List" else None,
					"email_group_type": "Marketing" if scope == "Type" else None,
					"status": "Active",
					"source": "Self Service",
				}
			).insert(ignore_permissions=True)
		except frappe.DuplicateEntryError:
			frappe.db.rollback(save_point="mailing_list_preference")
		else:
			refresh_legacy_unsubscribed(canonical_email)
	frappe.db.commit()
	return frappe.respond_as_web_page(
		_("Preferences updated"), _("Your email preferences have been updated.")
	)


# @dokos
def invalid_mailing_list_link():
	return frappe.respond_as_web_page(
		_("Invalid or expired link"),
		_("This link is invalid or expired. No preferences were changed."),
		indicator_color="red",
		http_status_code=403,
	)


def return_unsubscribed_page(email, doctype, name):
	frappe.respond_as_web_page(
		_("Unsubscribed"),
		_("{0} has left the conversation in {1} {2}").format(email, _(doctype), name),
		indicator_color="green",
	)


# @dokos
def return_mailing_list_preferences(email: str, email_group: str):
	# @dokos
	list_url = get_mailing_list_action_url(email, email_group, "list")
	marketing_url = get_mailing_list_action_url(email, email_group, "marketing")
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
	confirmed_action = "confirm-list" if action == "list" else "confirm-marketing"
	confirmation_url = get_mailing_list_action_url(email, email_group, confirmed_action)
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
def get_mailing_list_action_url(email: str, email_group: str, action: str) -> str:
	"""Signed link to a mailing-list preference action, with the address encrypted (frappe#48305)."""
	params = {"doctype": "Email Group", "name": email_group, "token": encrypt(email), "action": action}
	return get_url(UNSUBSCRIBE_METHOD.lstrip("/") + "?" + get_signed_params(params))


# @dokos
def verify_mailing_list_confirmation(doctype: str, name: str, email: str) -> bool:
	query_string = frappe.safe_decode(frappe.request.query_string)
	# @dokos: encryption is randomised, so check the token that was signed, not a new one.
	# Links sent before the address was encrypted carry `email` and stay valid.
	token = frappe.request.args.get("token")
	params = {
		"doctype": doctype,
		"name": name,
		**({"token": token} if token else {"email": email}),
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
