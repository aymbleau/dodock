# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: AI-generated notification messages.

Frappe ships no AI model. An app provides one with the hook `notification_ai_generator`, a
dotted path to a function:

	def generate(notification, prompt: str, data: str, context: dict) -> str

`prompt` is the rendered "AI Instructions" of the notification, `data` the document or the data
sources as Markdown. The function returns the message in Markdown. It raises to report a failure.
When several apps define the hook, the last one wins.
"""

import frappe
from frappe.email.doctype.notification.notification_data import data_to_markdown, doc_to_markdown
from frappe.utils import md_to_html
from frappe.utils.html_utils import sanitize_html


def get_ai_generator():
	if hooks := frappe.get_hooks("notification_ai_generator"):
		return frappe.get_attr(hooks[-1])
	return None


def is_ai_generator_available() -> bool:
	return bool(frappe.get_hooks("notification_ai_generator"))


def generate_ai_message(notification, context: dict) -> str | None:
	"""Return the AI message as HTML, or None when it cannot be generated (the error is logged)."""
	try:
		generator = get_ai_generator()
		if not generator:
			frappe.throw(frappe._("No AI model is available to write notification messages"))

		prompt = frappe.render_template(notification.ai_prompt or "", context, restrict_globals=True)
		if context.get("doc"):
			data = doc_to_markdown(context["doc"])
		else:
			data = data_to_markdown(context.get("data") or {})

		message = generator(notification=notification, prompt=prompt, data=data, context=context)
		if not (message or "").strip():
			frappe.throw(frappe._("The AI model returned an empty message"))

		return sanitize_html(md_to_html(message))
	except Exception:
		notification.log_error(frappe._("AI message generation failed"))
		return None
