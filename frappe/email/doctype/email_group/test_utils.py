# @dokos
import frappe


# @dokos
def make_email_group(title):
	email_group_type = "_Test Distribution List Type"
	legal_basis = "_Test Distribution List Legal Basis"

	if not frappe.db.exists("Email Group Type", email_group_type):
		frappe.get_doc({"doctype": "Email Group Type", "title": email_group_type}).insert()
	if not frappe.db.exists("Email Legal Basis", legal_basis):
		frappe.get_doc({"doctype": "Email Legal Basis", "title": legal_basis}).insert()

	return frappe.get_doc(
		{
			"doctype": "Email Group",
			"title": title,
			"email_group_type": email_group_type,
			"default_legal_basis": legal_basis,
		}
	).insert()
