# @dokos
import frappe

# Dodock v5 does not define `impersonate` as a *standard* permission. Sites that
# previously ran a build carrying it (upstream Frappe, or a pre-v5 interim build) keep a
# vestigial `impersonate` column on the permission tables plus a stale DocField in their
# metadata. Frappe's migrate never drops columns, so the remnant survives the upgrade and
# breaks `copy_perms`: it reads `DocPerm.*` (which still includes `impersonate`) and
# re-inserts the value into `tabCustom DocPerm`, whose definition no longer has that
# column. The first `add_permission()` call after the upgrade — e.g. HRMS's
# `add_default_hr_role_permissions` post-model-sync patch — then dies with
# `(1054, "Unknown column 'impersonate' in 'INSERT INTO'")`.
#
# Running this in pre_model_sync strips the remnant before model sync and before any
# app's post-model-sync patch can hit it, so the schema is consistent for every site
# upgrading to v5.
#
# IMPORTANT: v5 *does* support an `impersonate` permission, but as a dynamic
# `Permission Type` (the `user_impersonate` fixture) that owns the column through a
# Custom Field on DocPerm / Custom DocPerm — see
# `core/doctype/permission_type/permission_type.py`. On a site that already imported that
# fixture, the `impersonate` column is legitimate, not vestigial. Dropping it
# unconditionally desyncs the table from the rebuilt meta (which still lists the column
# via the surviving Custom Field), so the very first DocPerm insert during *model sync*
# itself — long before any post-model-sync patch — fails with the same 1054 error.
# We must therefore only drop the column when no Permission Type Custom Field claims it.

PERM_DOCTYPES = ("DocPerm", "Custom DocPerm")


def execute():
	for doctype in PERM_DOCTYPES:
		if not (frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, "impersonate")):
			continue

		# A live Permission Type (e.g. `user_impersonate`) owns this column via a Custom
		# Field. Leave it: it is reused by the v5 implementation, and dropping it would
		# desync the table from the meta and break DocPerm inserts during model sync.
		if frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": "impersonate"}):
			continue

		frappe.db.sql_ddl(f"ALTER TABLE `tab{doctype}` DROP COLUMN `impersonate`")

	# The stale *standard* field definition is always vestigial (v5 docperm.json no longer
	# defines `impersonate`); removing it stops a cached meta from listing a column that no
	# longer exists. A surviving Custom Field, if any, re-adds it legitimately.
	frappe.db.delete("DocField", {"fieldname": "impersonate", "parent": ("in", PERM_DOCTYPES)})

	# Deleting the DB row does not clear an already-built meta object, so force a rebuild:
	# the rest of this migrate must see the reconciled definition (json + Custom Fields).
	for doctype in PERM_DOCTYPES:
		frappe.clear_cache(doctype=doctype)
