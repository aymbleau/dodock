# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.core.doctype.communication.communication import parse_email
from frappe.desk.form.load import get_document_email
from frappe.tests import IntegrationTestCase


class TestLoad(IntegrationTestCase):
	# @dokos
	def test_docinfo_keeps_share_logs_apart_from_current_shares(self):
		from frappe.desk.form.load import get_docinfo
		from frappe.share import add as add_share
		from frappe.share import remove as remove_share

		todo = frappe.get_doc(doctype="ToDo", description="share log test " + frappe.generate_hash()).insert()
		add_share("ToDo", todo.name, "test1@example.com", read=1, notify=0)
		add_share("ToDo", todo.name, "test2@example.com", read=1, notify=0)
		remove_share("ToDo", todo.name, "test2@example.com")

		get_docinfo(doctype="ToDo", name=todo.name)
		docinfo = frappe.response.docinfo

		self.assertEqual({s.user for s in docinfo.shared}, {"test1@example.com"})
		self.assertEqual(sorted(c.comment_type for c in docinfo.share_logs), ["Shared", "Shared", "Unshared"])

	def test_get_document_email(self):
		with patch(
			"frappe.email.doctype.email_account.email_account.get_automatic_email_link",
			return_value="erpnext@example.com",
		):
			address = get_document_email("Purchase Order", "PO-26465-002")
			address_with_separator_in_name = get_document_email("Purchase Order", "PO/2026/002")

		self.assertEqual(address, "erpnext+Purchase%20Order=PO-26465-002@example.com")
		self.assertEqual(
			address_with_separator_in_name, "erpnext+Purchase%20Order=PO%2F2026%2F002@example.com"
		)
		self.assertEqual([("Purchase Order", "PO-26465-002")], list(parse_email([address])))
		self.assertEqual(
			[("Purchase Order", "PO/2026/002")], list(parse_email([address_with_separator_in_name]))
		)
