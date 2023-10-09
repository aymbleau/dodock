import frappe
from frappe.query_builder import Order


@frappe.whitelist()
def get_frequently_used_routes():
	RH = frappe.qb.DocType("Route History")

	user = frappe.session.user
	count_route = frappe.qb.functions("count", RH.route)

	query = (
		frappe.qb.from_(RH)
		.select(RH.route)
		.distinct()
		.where(RH.user == user)
		.groupby(RH.route)
		.orderby(count_route, order=Order.desc)
		.limit(5)
	)

	return query.run(pluck=True)


@frappe.whitelist()
def get_frequently_used_workspaces():
	RH = frappe.qb.DocType("Route History")

	user = frappe.session.user
	count_route = frappe.qb.functions("count", RH.route)

	query = (
		frappe.qb.from_(RH)
		.select(RH.route)
		.distinct()
		.where(RH.user == user)
		.where(RH.route.like("Workspaces/%"))
		.groupby(RH.route)
		.orderby(count_route, order=Order.desc)
		.limit(10)
	)

	return query.run(pluck=True)


@frappe.whitelist()
def get_frequently_used_lists():
	RH = frappe.qb.DocType("Route History")

	user = frappe.session.user
	count_route = frappe.qb.functions("count", RH.route)

	query = (
		frappe.qb.from_(RH)
		.select(RH.route)
		.distinct()
		.where(RH.user == user)
		.where(RH.route.like("List/%"))
		.groupby(RH.route)
		.orderby(count_route, order=Order.desc)
		.limit(10)
	)

	return query.run(pluck=True)


@frappe.whitelist()
def get_last_used_docs():
	V = frappe.qb.DocType("Version")
	doctype = V.ref_doctype
	docname = V.docname

	query = (
		frappe.qb.from_(V)
		.select(doctype, docname)
		.distinct()
		.where(V.owner == frappe.session.user)
		.where(doctype.notnull())
		.where(docname.notnull())
		.orderby(V.creation, order=Order.desc)
		.limit(5)
	)

	return query.run()
