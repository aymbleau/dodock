# @dokos
import frappe

# A `Permission Type` (e.g. the `user_impersonate` fixture) owns its permission column
# through a Custom Field on DocPerm / Custom DocPerm / DocShare — see
# `core/doctype/permission_type/permission_type.py`. The column is created as a side
# effect of *inserting* that Custom Field; nothing re-creates it afterwards, and model
# sync skips a Permission Type fixture whose json has not changed.
#
# The first release of `remove_vestigial_impersonate_perm` dropped the `impersonate`
# column from `tabDocPerm` / `tabCustom DocPerm` unconditionally, without deleting the
# Custom Field that claimed it. Sites that migrated on that build are left with a Custom
# Field but no column, and the patch log stops the corrected version from ever repairing
# them. `Custom DocPerm` is not a special doctype, so its valid columns come from the
# meta (Custom Fields included): every write to it now dies with
# `(1054, "Unknown column 'impersonate' in 'SET'")` — HRMS's
# `add_leave_type_permission_for_ess` post-model-sync patch being the usual first
# casualty.
#
# Reconcile the tables with their metadata before model sync, so the schema is
# consistent before any app's post-model-sync patch can hit it. Written against Custom
# Fields in general rather than `impersonate` in particular, so any Permission Type whose
# column went missing is repaired too. A no-op on healthy sites.

PERM_DOCTYPES = ("DocPerm", "Custom DocPerm", "DocShare")


def execute():
	for doctype in PERM_DOCTYPES:
		if not frappe.db.table_exists(doctype):
			continue

		# `get_table_columns` is cached, and a raw `ALTER TABLE ... DROP COLUMN` (which is
		# how the column went missing) never invalidates it. Read the real schema.
		frappe.client_cache.delete_value(f"table_columns::tab{doctype}")
		columns = set(frappe.db.get_table_columns(doctype))
		claimed = frappe.get_all("Custom Field", filters={"dt": doctype}, pluck="fieldname", limit=0)

		if all(fieldname in columns for fieldname in claimed):
			continue

		# `updatedb` is the same reconciliation Custom Field insertion runs, so the restored
		# column is defined exactly as it would have been. It only ever adds.
		frappe.clear_cache(doctype=doctype)
		frappe.db.updatedb(doctype)
		frappe.clear_cache(doctype=doctype)
