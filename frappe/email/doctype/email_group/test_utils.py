# @dokos
import frappe


# @dokos
def make_email_group(title):
	email_group_type = "_Test Distribution List Type"
	legal_basis = "_Test Distribution List Legal Basis"

	if not frappe.db.exists("Email Group Type", email_group_type):
		frappe.get_doc({"doctype": "Email Group Type", "title": email_group_type}).insert()
	else:
		frappe.db.set_value("Email Group Type", email_group_type, "enabled", 1)
	if not frappe.db.exists("Email Legal Basis", legal_basis):
		frappe.get_doc({"doctype": "Email Legal Basis", "title": legal_basis}).insert()
	else:
		frappe.db.set_value("Email Legal Basis", legal_basis, "enabled", 1)

	return frappe.get_doc(
		{
			"doctype": "Email Group",
			"title": title,
			"email_group_type": email_group_type,
			"default_legal_basis": legal_basis,
		}
	).insert()
