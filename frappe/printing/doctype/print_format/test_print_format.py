# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import os
import re
import unittest
from typing import TYPE_CHECKING

import frappe
from frappe.tests import IntegrationTestCase

if TYPE_CHECKING:
	from frappe.printing.doctype.print_format.print_format import PrintFormat


class TestPrintFormat(IntegrationTestCase):
	def test_print_user(self, style=None):
		print_html = frappe.get_print("User", "Administrator", style=style)
		self.assertTrue("<label>First Name: </label>" in print_html)
		self.assertTrue(re.findall(r'<div class="col-xs-[^"]*">[\s]*administrator[\s]*</div>', print_html))
		return print_html

	def test_print_user_standard(self):
		print_html = self.test_print_user("Standard")
		self.assertTrue(re.findall(r"\.print-format {[\s]*font-size: 9.0pt;", print_html))
		self.assertFalse(re.findall(r"th {[\s]*background-color: #eee;[\s]*}", print_html))
		self.assertFalse("font-family: serif;" in print_html)

	def test_print_user_modern(self):
		print_html = self.test_print_user("Modern")
		self.assertTrue("/* modern format: for-test */" in print_html)

	def test_print_user_classic(self):
		print_html = self.test_print_user("Classic")
		self.assertTrue("/* classic format: for-test */" in print_html)

	@unittest.skipUnless(
		os.access(frappe.get_app_path("frappe"), os.W_OK), "Only run if frappe app paths is writable"
	)
	def test_export_doc(self):
		doc: PrintFormat = frappe.get_doc("Print Format", self.globalTestRecords["Print Format"][0]["name"])

		# this is only to make export_doc happy
		doc.standard = "Yes"
		_before = frappe.conf.developer_mode
		frappe.conf.developer_mode = True
		export_path = doc.export_doc()
		frappe.conf.developer_mode = _before

		exported_doc_path = f"{export_path}.json"
		doc.reload()
		doc_dict = doc.as_dict(no_nulls=True, convert_dates_to_str=True)

		self.assertTrue(os.path.exists(exported_doc_path))

		with open(exported_doc_path) as f:
			exported_doc = frappe.parse_json(f.read())

		for key, value in exported_doc.items():
			if key in doc_dict:
				with self.subTest(key=key):
					self.assertEqual(value, doc_dict[key])

		self.addCleanup(os.remove, exported_doc_path)


class TestPrintTracking(IntegrationTestCase):
	"""@dokos: the first print of a track_print document is stamped in `_printed`."""

	def test_the_stamp_is_committed_with_the_request(self):
		from types import SimpleNamespace
		from unittest.mock import MagicMock, patch

		tracked = SimpleNamespace(meta=frappe._dict(track_print=1), _printed=None, db_set=MagicMock())
		previous = frappe.local.flags.commit
		self.addCleanup(setattr, frappe.local.flags, "commit", previous)
		frappe.local.flags.commit = False
		response = SimpleNamespace(data=b"<p>printed</p>")
		with (
			patch("frappe.website.serve.get_response_without_exception_handling", return_value=response),
			patch.object(frappe, "get_doc", return_value=tracked),
			patch.object(frappe.db, "commit", side_effect=AssertionError("committed mid-request")),
		):
			frappe.get_print("User", "Administrator", print_format="Standard", pdf_generator="wkhtmltopdf")

		# Committing on the spot would commit whatever the request wrote before printing.
		self.assertEqual(tracked.db_set.call_args.args[0], "_printed")
		self.assertFalse(tracked.db_set.call_args.kwargs.get("commit"))
		self.assertTrue(frappe.local.flags.commit)
