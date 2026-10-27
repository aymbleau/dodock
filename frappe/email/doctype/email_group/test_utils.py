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


# @dokos
def make_contact(first_name="Email Group", last_name=None, email=None, emails=None, **fields):
	return frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": first_name,
			"last_name": last_name,
			"email_id": email
			or next((address["email_id"] for address in emails or [] if address.get("is_primary")), None),
			"email_ids": emails or ([{"email_id": email, "is_primary": 1}] if email else []),
			**fields,
		}
	).insert()
