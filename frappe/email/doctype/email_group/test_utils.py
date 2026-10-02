# @dokos
import frappe


# @dokos
def make_email_group(title):
	email_group_type = "Marketing"
	legal_basis = "Consent (Opt-In)"

	return frappe.get_doc(
		{
			"doctype": "Email Group",
			"title": title,
			"email_group_type": email_group_type,
			"default_legal_basis": legal_basis,
		}
	).insert()
