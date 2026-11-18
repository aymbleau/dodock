# @dokos
"""Lift the restrictions of the domains that no installed app declares any more.

Dokos used to declare its own domains (for example the ERPNext Stocks, Buying or Manufacturing
domains). They are gone, like upstream. Their `restrict_to_domain` values would keep hiding
doctypes, pages, reports, roles and workspaces, and the roles of an inactive domain were
disabled and taken away from every user.

Domains that an installed app still declares (`domains` hook) are left alone. Domain Settings
is not changed here: the app patches that run after this one still read which domains were
inactive.
"""

import frappe

RESTRICTED_DOCTYPES = ("DocType", "Module Def", "Page", "Report", "Role", "Workspace", "Workspace Shortcut")


def execute():
	declared = set(frappe.get_hooks("domains") or {})
	lift_domain_restrictions(
		[domain for domain in frappe.get_all("Domain", pluck="name") if domain not in declared]
	)


def lift_domain_restrictions(domains: list[str]) -> None:
	"""Also called by the app that stops declaring `domains`, in case this patch ran before it."""
	if not domains:
		return

	enable_restricted_roles(domains)

	for doctype in RESTRICTED_DOCTYPES:
		clear_restriction(doctype, domains)

	frappe.clear_cache()


def enable_restricted_roles(orphans: list[str]) -> None:
	"""Enable the roles an inactive domain disabled, and give them back to the System Managers."""
	roles = frappe.get_all(
		"Role", filters={"restrict_to_domain": ("in", orphans), "disabled": 1}, pluck="name"
	)
	if not roles:
		return

	for role in roles:
		frappe.db.set_value("Role", role, "disabled", 0, update_modified=False)

	system_managers = frappe.get_all(
		"Has Role",
		filters={
			"role": "System Manager",
			"parenttype": "User",
			"parent": ("not in", ("Administrator", "Guest")),
		},
		pluck="parent",
		distinct=True,
	)
	for user in frappe.get_all("User", filters={"name": ("in", system_managers), "enabled": 1}, pluck="name"):
		frappe.get_doc("User", user).add_roles(*roles)


def clear_restriction(doctype: str, orphans: list[str]) -> None:
	# Report lost its dokos `restrict_to_domain` field, but the column stays in the table
	if not frappe.db.has_column(doctype, "restrict_to_domain"):
		return

	table = frappe.qb.DocType(doctype)
	(
		frappe.qb.update(table)
		.set(table.restrict_to_domain, None)
		.where(table.restrict_to_domain.isin(orphans))
	).run()
