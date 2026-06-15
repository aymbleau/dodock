# @dokos
import frappe

# Dodock v5 does not define an `impersonate` permission. Sites that previously ran a
# build carrying it (upstream Frappe, or a pre-v5 interim build) keep a vestigial
# `impersonate` column on the permission tables plus a stale DocField in their metadata.
# Frappe's migrate never drops columns, so the remnant survives the upgrade and breaks
# `copy_perms`: it reads `DocPerm.*` (which still includes `impersonate`) and re-inserts
# the value into `tabCustom DocPerm`, whose definition no longer has that column. The
# first `add_permission()` call after the upgrade — e.g. HRMS's
# `add_default_hr_role_permissions` post-model-sync patch — then dies with
# `(1054, "Unknown column 'impersonate' in 'INSERT INTO'")`.
#
# Running this in pre_model_sync strips the remnant before model sync and before any
# app's post-model-sync patch can hit it, so the schema is consistent for every site
# upgrading to v5.

PERM_DOCTYPES = ("DocPerm", "Custom DocPerm")


def execute():
	for doctype in PERM_DOCTYPES:
		if frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, "impersonate"):
			frappe.db.sql_ddl(f"ALTER TABLE `tab{doctype}` DROP COLUMN `impersonate`")

	# Drop the stale field definition so the in-memory meta stops listing the column.
	frappe.db.delete("DocField", {"fieldname": "impersonate", "parent": ("in", PERM_DOCTYPES)})
