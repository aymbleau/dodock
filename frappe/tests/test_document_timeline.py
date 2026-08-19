# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.document_timeline import get_document_timeline


class TestDocumentTimeline(IntegrationTestCase):
	def test_get_document_timeline_accepts_native(self):
		# document_timeline.js posts frm.doc and its config as native dict/list payloads
		todo = frappe.get_doc({"doctype": "ToDo", "description": "document timeline native args"}).insert()
		configuration = [{"doctype": "ToDo", "fields": ["description"], "timeline_date": "creation"}]

		for document, config in (
			(todo.as_dict(), configuration),
			(frappe.as_json(todo.as_dict()), frappe.as_json(configuration)),
		):
			with self.subTest(argument_type=type(document).__name__):
				timeline = get_document_timeline(document=document, configuration=config)
				self.assertEqual([entry["docname"] for entry in timeline], [todo.name])
