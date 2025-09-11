import frappe
from frappe.core.doctype.dynamic_link.dynamic_link import DynamicLink


def execute():
	for row in frappe.get_all("Event Reference", fields=["parent", "reference_doctype", "reference_docname"]):
		link: DynamicLink = frappe.new_doc("Dynamic Link")  # type: ignore
		link.link_doctype = row.reference_doctype
		link.link_name = row.reference_docname
		link.parenttype = "Event"
		link.parent = row.parent
		link.parentfield = "links"
		link.insert()
