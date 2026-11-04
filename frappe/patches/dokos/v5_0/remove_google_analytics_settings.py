# @dokos: Universal Analytics stopped on 1 July 2024, so the Website Settings fields are removed.
import frappe


def execute():
	frappe.db.delete(
		"Singles",
		{
			"doctype": "Website Settings",
			"field": ("in", ("google_analytics_id", "google_analytics_anonymize_ip")),
		},
	)
