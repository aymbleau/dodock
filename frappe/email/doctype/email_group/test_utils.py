# @dokos
import frappe


# @dokos
def make_email_group(title):
	email_group_type = "_Test Distribution List Type"
	legal_basis = "_Test Distribution List Legal Basis"

	return frappe.get_doc(
		{
			"doctype": "Email Group",
			"title": title,
			"email_group_type": email_group_type,
			"default_legal_basis": legal_basis,
		}
	).insert()
