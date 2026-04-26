import frappe
from frappe.query_builder import DocType


def execute():
	EGM = DocType("Email Group Member")
	CE = DocType("Contact Email")
	User = DocType("User")

	# Populate contact link via Contact Email child table
	(
		frappe.qb.update(EGM)
		.join(CE)
		.on((CE.email_id == EGM.email) & (CE.parenttype == "Contact"))
		.set(EGM.contact, CE.parent)
	).run()

	# Populate user link via User email field
	(frappe.qb.update(EGM).join(User).on(User.email == EGM.email).set(EGM.user, User.name)).run()
