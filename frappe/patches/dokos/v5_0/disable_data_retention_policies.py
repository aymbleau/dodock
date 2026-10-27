# @dokos
"""Disable every Data Retention Policy once, before the daily job starts running them.

The policies never ran before, so an enabled policy was not a choice to delete data. An admin
enables again the policies they want.
"""

import frappe


def execute():
	policy = frappe.qb.DocType("Data Retention Policy")
	frappe.qb.update(policy).set(policy.disabled, 1).where(policy.disabled == 0).run()
