# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE

from unittest.mock import patch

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


class TestDocumentTimelineLinkedEntries(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		from frappe.core.doctype.doctype.test_doctype import new_doctype

		cls.target_doctype = new_doctype(fields=[{"fieldname": "title", "fieldtype": "Data"}]).insert().name
		cls.row_doctype = (
			new_doctype(
				fields=[{"fieldname": "target", "fieldtype": "Link", "options": cls.target_doctype}],
				istable=1,
			)
			.insert()
			.name
		)
		cls.source_doctype = (
			new_doctype(
				fields=[
					{"fieldname": "currency", "fieldtype": "Link", "options": "Currency"},
					{"fieldname": "net_total", "fieldtype": "Currency"},  # @dokos
					{"fieldname": "grand_total", "fieldtype": "Currency"},  # @dokos
					{"fieldname": "rows", "fieldtype": "Table", "options": cls.row_doctype},
				]
			)
			.insert()
			.name
		)
		cls.currency = frappe.get_all("Currency", pluck="name", limit=1)[0]

	@classmethod
	def tearDownClass(cls):
		for doctype in (cls.source_doctype, cls.row_doctype, cls.target_doctype):
			frappe.delete_doc("DocType", doctype, force=True)
		super().tearDownClass()

	def make_source(self, *targets, **values):
		return frappe.get_doc(
			{
				"doctype": self.source_doctype,
				"currency": self.currency,
				**values,  # @dokos
				"rows": [{"target": target.name} for target in targets],
			}
		).insert()

	def make_target(self):
		return frappe.get_doc({"doctype": self.target_doctype, "title": frappe.generate_hash()}).insert()

	def test_linked_entries_respect_document_permission(self):
		readable, forbidden = self.make_target(), self.make_target()
		source = self.make_source(readable, forbidden)
		configuration = [
			{"doctype": self.source_doctype, "fields": ["currency"], "timeline_date": "creation"},
			{
				"doctype": self.target_doctype,
				"fields": ["title"],
				"timeline_date": "creation",
				"link_field": "target",
				"link_field_doctype": self.row_doctype,
			},
		]

		has_permission = frappe.has_permission

		def deny_forbidden(doctype, ptype="read", doc=None, *args, **kwargs):
			if doctype == self.target_doctype and doc == forbidden.name:
				return False
			return has_permission(doctype, ptype, doc, *args, **kwargs)

		with patch("frappe.has_permission", side_effect=deny_forbidden):
			timeline = get_document_timeline(document=source.as_dict(), configuration=configuration)

		self.assertCountEqual(
			[(entry["doctype"], entry["docname"]) for entry in timeline],
			[(self.source_doctype, source.name), (self.target_doctype, readable.name)],
		)

	def test_linked_entries_use_their_own_currency(self):
		target = self.make_target()
		source = self.make_source(target)
		configuration = [
			{
				"doctype": self.source_doctype,
				"fields": ["currency"],
				"timeline_date": "creation",
				"link_field": "target",
				"link_field_doctype": self.row_doctype,
			},
		]

		timeline = get_document_timeline(document=target.as_dict(), configuration=configuration)

		self.assertEqual(
			[(entry["docname"], entry["currency"]) for entry in timeline], [(source.name, self.currency)]
		)

	# @dokos: a config with `timeline_amount_with_tax` returns both amounts, one without it only the main one
	def test_linked_entries_return_amount_with_tax(self):
		target = self.make_target()
		source = self.make_source(target, net_total=100, grand_total=120)
		configuration = {
			"doctype": self.source_doctype,
			"fields": ["currency"],
			"timeline_date": "creation",
			"timeline_amount": "net_total",
			"link_field": "target",
			"link_field_doctype": self.row_doctype,
		}

		for with_tax_field, expected in (("grand_total", 120), (None, None)):
			with self.subTest(timeline_amount_with_tax=with_tax_field):
				config = {**configuration, "timeline_amount_with_tax": with_tax_field}
				timeline = get_document_timeline(document=target.as_dict(), configuration=[config])

				self.assertEqual(
					[(entry["docname"], entry["amount"], entry.get("amount_with_tax")) for entry in timeline],
					[(source.name, 100, expected)],
				)
