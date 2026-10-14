# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Website Contact Us form.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from email import message_from_string
from email.policy import default

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.www.contact import send_message


class TestDokosContactFormRevealsSenderEmail(FrappeTestCase):
	"""@dokos: the staff notification email names the real visitor, not just a header.

	``frappe.www.contact.send_message`` forwards a Contact Us submission to
	``Contact Us Settings.forward_to_email`` with ``reply_to=sender`` — the visitor's
	address only ever reached the ``Reply-To`` header, never the visible body. A staff
	member reading the notification (or forwarding it on again, which drops Reply-To
	entirely) had no way to see who actually submitted the query; they only saw the
	site's internal outgoing account as "From". Dokos prepends a translated
	``From: <email>`` line to the forwarded body so the sender's address always travels
	with the message text itself, independent of any header.
	"""

	def setUp(self):
		self.settings = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		self._original = self.settings.as_dict()
		self.settings.is_disabled = 0
		self.settings.forward_to_email = "staff@example.com"
		self.settings.send_acknowledgement_email = 0
		self.settings.save()
		frappe.db.delete("Email Queue")
		frappe.db.delete("Email Queue Recipient")

	def tearDown(self):
		doc = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		doc.is_disabled = self._original.is_disabled
		doc.forward_to_email = self._original.forward_to_email
		doc.send_acknowledgement_email = self._original.send_acknowledgement_email
		doc.save()

	def test_forwarded_email_body_contains_sender_address(self):
		visitor_email = "morgane.batigne@example.com"
		send_message(sender=visitor_email, message="We need a room for 150 people.")

		queued = frappe.get_all("Email Queue", fields=["message"], order_by="creation desc", limit=1)
		self.assertTrue(queued, "@dokos: send_message did not queue the forwarded email.")
		self.assertIn(
			visitor_email,
			queued[0].message,
			"@dokos: the forwarded Contact Us email no longer names the real sender's "
			"address in its body — it is only reachable via the Reply-To header, which "
			"most mail clients hide and which forwarding drops entirely.",
		)


class TestDokosContactFormAcknowledgementTemplate(FrappeTestCase):
	"""@dokos: the acknowledgement sent to the visitor can use a site Email Template.

	Upstream ``send_message`` sends a fixed, translated "We've received your query!"
	message, so a site cannot adapt the reply to its own tone or add useful details.
	Dokos adds ``Contact Us Settings.acknowledgement_email_template``: when it is set,
	the template is rendered with ``sender``, ``subject`` and ``message`` and used
	instead of the default text. When it is empty, the default text is still sent.
	"""

	template_name = "_Test Contact Acknowledgement"

	def setUp(self):
		self.settings = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		self._original = self.settings.as_dict()
		if not frappe.db.exists("Email Template", self.template_name):
			frappe.get_doc(
				doctype="Email Template",
				name=self.template_name,
				subject="Re: {{ subject }}",
				response="Hello {{ sender }}, we read your message: {{ message }}",
			).insert()
		self.settings.is_disabled = 0
		self.settings.forward_to_email = None
		self.settings.send_acknowledgement_email = 1
		self.settings.save()
		frappe.db.delete("Email Queue")
		frappe.db.delete("Email Queue Recipient")

	def tearDown(self):
		doc = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		doc.is_disabled = self._original.is_disabled
		doc.forward_to_email = self._original.forward_to_email
		doc.send_acknowledgement_email = self._original.send_acknowledgement_email
		doc.acknowledgement_email_template = self._original.acknowledgement_email_template
		doc.save()

	def _last_queued_email(self):
		"""Return the decoded subject and body of the last queued email."""
		queued = frappe.get_all("Email Queue", fields=["message"], order_by="creation desc", limit=1)
		self.assertTrue(queued, "@dokos: send_message did not queue the acknowledgement email.")
		mail = message_from_string(queued[0].message, policy=default)
		body = "".join(part.get_content() for part in mail.walk() if part.get_content_type() == "text/html")
		return mail["Subject"], body

	def test_acknowledgement_uses_email_template(self):
		self.settings.acknowledgement_email_template = self.template_name
		self.settings.save()

		visitor_email = "camille.durand@example.com"
		send_message(sender=visitor_email, message="Is the room free on Monday?", subject="Room booking")

		subject, body = self._last_queued_email()
		self.assertIn(
			f"Hello {visitor_email}, we read your message: Is the room free on Monday?",
			body,
			"@dokos: the acknowledgement no longer uses the Email Template set in Contact Us Settings.",
		)
		self.assertEqual(subject, "Re: Room booking")

	def test_acknowledgement_falls_back_to_default_text(self):
		self.settings.acknowledgement_email_template = None
		self.settings.save()

		send_message(sender="camille.durand@example.com", message="Hello")

		self.assertIn(
			"Thank you for reaching out to us",
			self._last_queued_email()[1],
			"@dokos: without an Email Template, the default acknowledgement text must still be sent.",
		)
