# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Website Contact Us form.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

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
