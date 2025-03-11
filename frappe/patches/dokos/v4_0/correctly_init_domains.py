import frappe


def execute():
	domain_settings = frappe.get_single("Domain Settings")

	if domain_settings.modified_by == "Administrator":
		domain_settings.set_active_domains(frappe.get_all("Domain", pluck="name"))

