# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.model.document import Document
from frappe.utils import cint


class Domain(Document):
	_DOCTYPE_NAME = "Domain"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		domain: DF.Data
		title: DF.Data | None
	# end: auto-generated types

	def validate(self):
		if not self.title:
			self.title = self.domain

	"""Domain documents are created automatically when DocTypes
	with "Restricted" domains are imported during
	installation or migration"""

	def setup_domain(self):
		"""Setup domain icons, permissions, custom fields etc."""
		self.setup_data()
		self.setup_roles()
		self.remove_disabled_properties()
		self.setup_properties()
		self.set_values()
		self.show_standard_fields()
		self.remove_disabled_perm()

		if not cint(frappe.defaults.get_defaults().setup_complete):
			# if setup not complete, setup desktop etc.
			self.setup_sidebar_items()
			self.set_default_portal_role()

		if self.data.custom_fields:
			create_custom_fields(self.data.custom_fields)

		if self.data.on_setup:
			# custom on_setup method
			frappe.get_attr(self.data.on_setup)()

	def remove_domain(self):
		"""Unset domain settings"""
		self.setup_data()

		if self.data.restricted_roles:
			for role_name in self.data.restricted_roles:
				if frappe.db.exists("Role", role_name):
					role = frappe.get_doc("Role", role_name)
					role.disabled = 1
					role.save()
		self.remove_custom_field()
		self.setup_disabled_properties()
		self.remove_properties()
		self.hide_standard_fields()
		self.setup_disabled_perm()

	def setup_disabled_perm(self):
		"""Add document permissions for specified roles when domain is disabled"""
		if not self.data.get("disabled_perm"):
			return

		for perm_setting in self.data.get("disabled_perm"):
			docperm = {
				"doctype": "DocPerm",
				"parenttype": "DocType",
				"parentfield": "permissions",
			}

			for field in perm_setting:
				docperm[field] = perm_setting.get(field)

			try:
				frappe.get_doc(docperm).insert()
			except Exception as e:
				frappe.log_error(f"Failed to add permission for domain {self.name}: {e!r}")

	def remove_disabled_perm(self):
		"""Remove document permissions that were added when domain was disabled"""
		if not self.data.get("disabled_perm"):
			return

		for perm_setting in self.data.get("disabled_perm"):
			filters = {"parent": perm_setting.get("parent"), "role": perm_setting.get("role")}

			# Add other specified fields to filters
			for field in perm_setting:
				if field not in ["doctype", "role"]:
					filters[field] = perm_setting.get(field)

			# Find matching permissions
			docperms = frappe.get_all("DocPerm", filters=filters, fields=["name"])

			# Delete matching permissions
			for docperm in docperms:
				frappe.delete_doc("DocPerm", docperm.name)

	def remove_custom_field(self):
		"""Remove custom_fields when disabling domain"""
		if self.data.custom_fields:
			for doctype in self.data.custom_fields:
				custom_fields = self.data.custom_fields[doctype]

				# custom_fields can be a list or dict
				if isinstance(custom_fields, dict):
					custom_fields = [custom_fields]

				for custom_field_detail in custom_fields:
					custom_field_name = frappe.db.get_value(
						"Custom Field", dict(dt=doctype, fieldname=custom_field_detail.get("fieldname"))
					)
					if custom_field_name:
						frappe.delete_doc("Custom Field", custom_field_name)

	def setup_roles(self):
		"""Enable roles that are restricted to this domain"""
		if self.data.restricted_roles:
			user = frappe.get_doc("User", frappe.session.user)
			for role_name in self.data.restricted_roles:
				user.append("roles", {"role": role_name})
				if not frappe.db.get_value("Role", role_name):
					frappe.get_doc(doctype="Role", role_name=role_name).insert()
					continue

				role = frappe.get_doc("Role", role_name)
				role.disabled = 0
				role.save()
			user.save()

	def setup_data(self):
		"""Load domain info via hooks"""
		self.data = frappe.get_domain_data(self.name)

	def get_domain_data(self):
		return frappe.get_attr(frappe.get_hooks("domains")[self.name][0])(self.name)

	def set_default_portal_role(self):
		"""Set default portal role based on domain"""
		if self.data.get("default_portal_role"):
			frappe.db.set_single_value(
				"Portal Settings", "default_role", self.data.get("default_portal_role")
			)

	def setup_properties(self):
		if self.data.properties:
			for args in self.data.properties:
				frappe.make_property_setter(args)

	def remove_properties(self):
		if self.data.properties:
			for args in self.data.properties:
				if frappe.db.exists("Property Setter", args):
					frappe.delete_doc("Property Setter", args)

	def setup_disabled_properties(self):
		if self.data.disabled_properties:
			for args in self.data.disabled_properties:
				frappe.make_property_setter(args, ignore_validate=True)

	def remove_disabled_properties(self):
		if self.data.disabled_properties:
			for args in self.data.disabled_properties:
				args["doc_type"] = args.pop("doctype")
				args["field_name"] = args.pop("fieldname")
				if ps := frappe.db.exists("Property Setter", args):
					frappe.delete_doc("Property Setter", ps)

	def set_values(self):
		"""set values based on `data.set_value`"""
		if self.data.set_value:
			for args in self.data.set_value:
				frappe.reload_doctype(args[0])
				doc = frappe.get_doc(args[0], args[1] or args[0])
				doc.set(args[2], args[3])
				doc.save()

	def setup_sidebar_items(self):
		"""Enable / disable sidebar items"""
		if self.data.allow_sidebar_items:
			# disable all
			frappe.db.sql("update `tabPortal Menu Item` set enabled=0")

			# enable
			frappe.db.sql(
				"""update `tabPortal Menu Item` set enabled=1
				where route in ({})""".format(", ".join(f'"{d}"' for d in self.data.allow_sidebar_items))
			)

		if self.data.remove_sidebar_items:
			# disable all
			frappe.db.sql("update `tabPortal Menu Item` set enabled=1")

			# enable
			frappe.db.sql(
				"""update `tabPortal Menu Item` set enabled=0
				where route in ({})""".format(", ".join(f'"{d}"' for d in self.data.remove_sidebar_items))
			)

	def hide_standard_fields(self):
		if self.data.restricted_fields:
			for doctype in self.data.restricted_fields:
				for field in self.data.restricted_fields[doctype]:
					frappe.make_property_setter(
						dict(
							doctype=doctype,
							doctype_or_field="DocField",
							fieldname=field,
							property="hidden",
							value=1,
							property_type="Check",
						),
						validate_fields_for_doctype=False,
						is_system_generated=True,
					)

	def show_standard_fields(self):
		if self.data.restricted_fields:
			for doctype in self.data.restricted_fields:
				for field in self.data.restricted_fields[doctype]:
					if property_setter := frappe.db.get_value(
						"Property Setter",
						dict(
							doc_type=doctype,
							field_name=field,
							property="hidden",
							value=1,
							is_system_generated=1,
						),
					):
						frappe.delete_doc("Property Setter", property_setter)
