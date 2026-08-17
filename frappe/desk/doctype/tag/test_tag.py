import frappe
from frappe.desk.doctype.tag.tag import add_tag, add_tags
from frappe.desk.reportview import get_stats
from frappe.tests import IntegrationTestCase


class TestTag(IntegrationTestCase):
	def setUp(self) -> None:
		frappe.db.delete("Tag")
		frappe.db.sql("UPDATE `tabDocType` set _user_tags=''")

	def test_add_tags_accepts_native(self):
		# bulk_operations.js posts the MultiSelectPills value as a native list
		frappe.db.set_value("User", frappe.session.user, "bulk_actions", 1)
		self.addCleanup(frappe.clear_document_cache, "User", frappe.session.user)

		add_tags(["Standard"], "DocType", ["User"])

		self.assertIn("Standard", frappe.db.get_value("DocType", "User", "_user_tags"))

	def test_tag_count_query(self):
		self.assertDictEqual(
			get_stats('["_user_tags"]', "DocType"),
			{"_user_tags": [["No Tags", frappe.db.count("DocType")]]},
		)
		add_tag("Standard", "DocType", "User")
		add_tag("Standard", "DocType", "ToDo")

		# count with no filter
		self.assertDictEqual(
			get_stats('["_user_tags"]', "DocType"),
			{"_user_tags": [["Standard", 2], ["No Tags", frappe.db.count("DocType") - 2]]},
		)

		# count with child table field filter
		self.assertDictEqual(
			get_stats(
				'["_user_tags"]',
				"DocType",
				filters='[["DocField", "fieldname", "like", "%last_name%"], ["DocType", "name", "like", "%use%"]]',
			),
			{"_user_tags": [["Standard", 1], ["No Tags", 0]]},
		)
