# @dokos
"""Remove the document sealing records. The Certification Caisse app replaces them.

Only the metadata goes: the `Data Integrity` report and the `Archived Document` DocType
definition. The `tabArchived Document` table and the `_seal` columns keep their rows, because
they are fiscal evidence. The DocType is removed by hand: `delete_doc` would drop its table.
"""

import frappe

DOCTYPE = "Archived Document"


def execute():
	frappe.delete_doc("Report", "Data Integrity", ignore_missing=True, force=True)

	for child in ("DocField", "DocPerm", "DocType Action", "DocType Link", "DocType State"):
		table = frappe.qb.DocType(child)
		frappe.qb.from_(table).delete().where(
			(table.parent == DOCTYPE) & (table.parenttype == "DocType")
		).run()

	doctype = frappe.qb.DocType("DocType")
	frappe.qb.from_(doctype).delete().where(doctype.name == DOCTYPE).run()

	frappe.clear_cache(doctype=DOCTYPE)
