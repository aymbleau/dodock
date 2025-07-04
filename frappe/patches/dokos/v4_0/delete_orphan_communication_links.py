import frappe


def execute():
	Communication = frappe.qb.DocType("Communication")
	CommunicationLink = frappe.qb.DocType("Communication Link")

	subquery = frappe.qb.from_(Communication).select(Communication.name)
	query = (
		frappe.qb.from_(CommunicationLink)
		.delete()
		.where((CommunicationLink.parent.notin(subquery)) & (CommunicationLink.parenttype == "Communication"))
	)
	query.run()
