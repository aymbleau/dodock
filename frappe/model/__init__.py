# Copyright (c) 2021, Dokos and Contributors
# License: MIT. See LICENSE

# model __init__.py

import frappe
from frappe import _, _lt

data_fieldtypes = (
	"Currency",
	"Int",
	"Long Int",
	"Float",
	"Percent",
	"Check",
	"Small Text",
	"Long Text",
	"Code",
	"Text Editor",
	"Markdown Editor",
	"Block Editor",
	"HTML Editor",
	"Date",
	"Datetime",
	"Time",
	"Text",
	"Data",
	"Link",
	"Dynamic Link",
	"Password",
	"Select",
	"Rating",
	"Read Only",
	"Attach",
	"Attach Image",
	"Signature",
	"Color",
	"Barcode",
	"Geolocation",
	"Duration",
	"Icon",
	"Phone",
	"Autocomplete",
	"JSON",
)

float_like_fields = {"Float", "Currency", "Percent"}
datetime_fields = {"Datetime", "Date", "Time"}

attachment_fieldtypes = (
	"Attach",
	"Attach Image",
)

no_value_fields = (
	"Section Break",
	"Column Break",
	"Tab Break",
	"Attachment Gallery",
	"HTML",
	"Table",
	"Table MultiSelect",
	"Button",
	"Image",
	"Fold",
	"Heading",
	"Vue Component",
)
NO_VALUE_FIELDS = frozenset(no_value_fields)

display_fieldtypes = (
	"Section Break",
	"Column Break",
	"Tab Break",
	"Attachment Gallery",
	"HTML",
	"Button",
	"Image",
	"Fold",
	"Heading",
	"Vue Component",
)

numeric_fieldtypes = ("Currency", "Int", "Long Int", "Float", "Percent", "Check")

data_field_options = ("Email", "Name", "Phone", "URL", "Barcode", "IBAN")

default_fields = (
	"doctype",
	"name",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"docstatus",
	"idx",
)
DEFAULT_FIELDS = frozenset(default_fields)

child_table_fields = ("parent", "parentfield", "parenttype")

optional_fields = ("_user_tags", "_assign", "_liked_by", "_seen")
OPTIONAL_FIELDS = frozenset(optional_fields)

# @dokos: columns added by frappe/database/schema.py to submittable and print-tracked DocTypes
tracking_fields = ("_submitted", "_submitted_by", "_printed")
TRACKING_FIELDS = frozenset(tracking_fields)

table_fields = ("Table", "Table MultiSelect")

core_doctypes_list = (
	"DefaultValue",
	"DocType",
	"DocField",
	"DocPerm",
	"DocType Action",
	"DocType Link",
	"User",
	"Role",
	"Has Role",
	"Page",
	"Module Def",
	"Print Format",
	"Report",
	"Customize Form",
	"Customize Form Field",
	"Property Setter",
	"Custom Field",
	"Client Script",
)
CORE_DOCTYPES = frozenset(core_doctypes_list)

log_types = (
	"Version",
	"Error Log",
	"Scheduled Job Log",
	"Event Sync Log",
	"Event Update Log",
	"Access Log",
	"View Log",
	"Activity Log",
	"Energy Point Log",
	"Notification Log",
	"Email Queue",
	"DocShare",
	"Document Follow",
	"Console Log",
)

std_fields = [
	{"fieldname": "name", "fieldtype": "Link", "label": _lt("ID")},
	{"fieldname": "owner", "fieldtype": "Link", "label": _lt("Created By"), "options": "User"},
	{"fieldname": "idx", "fieldtype": "Int", "label": _lt("Index")},
	{"fieldname": "creation", "fieldtype": "Datetime", "label": _lt("Created On")},
	{"fieldname": "modified", "fieldtype": "Datetime", "label": _lt("Last Updated On")},
	{
		"fieldname": "modified_by",
		"fieldtype": "Link",
		"label": _lt("Last Updated By"),
		"options": "User",
	},
	{"fieldname": "_user_tags", "fieldtype": "Data", "label": _lt("Tags")},
	{"fieldname": "_liked_by", "fieldtype": "Data", "label": _lt("Liked By")},
	{"fieldname": "_assign", "fieldtype": "Text", "label": _lt("Assigned To")},
	{"fieldname": "docstatus", "fieldtype": "Int", "label": _lt("Document Status")},
]


def copytables(srctype, src, srcfield, tartype, tar, tarfield, srcfields, tarfields=None):
	if not tarfields:
		tarfields = srcfields
	l = []
	data = src.get(srcfield)
	for d in data:
		newrow = tar.append(tarfield)
		newrow.idx = d.idx

		for i in range(len(srcfields)):
			newrow.set(tarfields[i], d.get(srcfields[i]))

		l.append(newrow)
	return l


def db_exists(dt, dn):
	return frappe.db.exists(dt, dn)


def delete_fields(args_dict, delete=0):
	"""
	Delete a field.
	* Deletes record from `tabDocField`
	* If not single doctype: Drops column from table
	* If single, deletes record from `tabSingles`
	args_dict = { dt: [field names] }
	"""
	import frappe.utils

	for dt in args_dict:
		fields = args_dict[dt]
		if not fields:
			continue

		frappe.db.delete(
			"DocField",
			{
				"parent": dt,
				"fieldname": ("in", fields),
			},
		)

		# Delete the data/column only if delete is specified
		if not delete:
			continue

		if frappe.db.get_value("DocType", dt, "issingle"):
			frappe.db.delete(
				"Singles",
				{
					"doctype": dt,
					"field": ("in", fields),
				},
			)
		else:
			existing_fields = frappe.db.describe(dt)
			existing_fields = (existing_fields and [e[0] for e in existing_fields]) or []
			fields_need_to_delete = set(fields) & set(existing_fields)
			if not fields_need_to_delete:
				continue

			if frappe.conf.db_type == "mariadb" or frappe.conf.db_type is None:
				# mariadb implicitly commits before DDL, make it explicit
				frappe.db.commit()

			query = "ALTER TABLE `tab{}` ".format(dt) + ", ".join(
				"DROP COLUMN `{}`".format(f) for f in fields_need_to_delete
			)
			frappe.db.sql(query)

		if frappe.conf.db_type == "postgres":
			# commit the results to db
			frappe.db.commit()


# @dokos
def get_tracking_fields(meta) -> tuple[str, ...]:
	"""Return the Dokos tracking columns that exist on the table of `meta`.

	`_submitted` and `_submitted_by` exist on submittable DocTypes, `_printed` on DocTypes with Track Print.
	The table is checked too: a flag set without a schema sync has no column yet.
	"""
	if meta.istable or meta.issingle or meta.is_virtual:
		return ()
	fields = []
	if meta.is_submittable:
		fields.extend(("_submitted", "_submitted_by"))
	if meta.track_print:
		fields.append("_printed")
	if not fields:
		return ()
	try:
		columns = frappe.db.get_table_columns(meta.name)
	except frappe.db.TableMissingError:
		return ()
	return tuple(fieldname for fieldname in fields if fieldname in columns)


def get_permitted_fields(
	doctype: str,
	parenttype: str | None = None,
	user: str | None = None,
	permission_type: str | None = None,
	*,
	ignore_virtual=False,
) -> list[str]:
	meta = frappe.get_meta(doctype)
	valid_columns = meta.get_valid_columns()

	# note: any change here should also be made in _get_filterable_fields in query.py
	if doctype in CORE_DOCTYPES and doctype != "User":
		return valid_columns

	# DocType has only fields of type Table (Table, Table MultiSelect)
	if DEFAULT_FIELDS.issuperset(valid_columns):
		return valid_columns

	if permission_type is None:
		permission_type = "select" if frappe.only_has_select_perm(doctype, user=user) else "read"

	permitted_fields = meta.get_permitted_fieldnames(
		parenttype=parenttype,
		user=user,
		permission_type=permission_type,
		with_virtual_fields=not ignore_virtual,
	)

	if permission_type == "select":
		select_fields = [*meta.default_fields, *permitted_fields]
		# the User list needs this to show the status; at permlevel 0 it can already be filtered on
		if doctype == "User" and meta.get_field("enabled").permlevel == 0:
			select_fields.append("enabled")
		return select_fields

	valid_columns = set(valid_columns)
	result = [
		*meta.default_fields,
		*(fieldname for fieldname in optional_fields if fieldname in valid_columns),
		*get_tracking_fields(meta),  # @dokos
	]

	if not permitted_fields:
		return result

	if meta.istable:
		result.extend(child_table_fields)

	result.extend(permitted_fields)

	return result


def is_default_field(fieldname: str) -> bool:
	return fieldname in default_fields
