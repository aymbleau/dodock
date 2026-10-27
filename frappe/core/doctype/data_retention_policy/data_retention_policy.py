# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import hashlib
import random

import frappe
from frappe.model import attachment_fieldtypes, datetime_fields, numeric_fieldtypes
from frappe.model.document import Document
from frappe.utils import add_days, add_to_date, getdate, now_datetime, nowdate
from frappe.utils.logging import connection_for


class DataRetentionPolicy(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		action_type: DF.Literal["Delete", "Anonymize"]
		amended_from: DF.Link | None
		custom_reference_date: DF.Literal[None]
		data_retention_period: DF.Int
		disabled: DF.Check
		doc_type: DF.Link
		exclusions: DF.Code | None
		is_standard: DF.Check
		module: DF.Link | None
		naming_series: DF.Literal["RET-RULE-.YYYY.-"]
		reference_date: DF.Literal[
			"", "Document Creation", "Document Last Modification", "Other Document Date Field"
		]
	# end: auto-generated types

	def _is_managed_by_app(self) -> bool:
		return (
			self.is_standard
			and not frappe.local.conf.get("developer_mode")
			and not frappe.flags.in_import
			and not frappe.flags.in_migrate
			and not frappe.flags.in_install
			and not frappe.flags.in_test
		)

	def validate(self):
		if not self._is_managed_by_app():
			return

		original = frappe.db.get_value(
			"Data Retention Policy",
			self.name,
			["action_type", "data_retention_period", "doc_type", "reference_date", "disabled"],
			as_dict=True,
		)
		if not original:
			return  # new record during first import

		if original.disabled != (self.disabled or 0):
			# Allow toggling disabled on standard policies
			self.db_set("disabled", self.disabled or 0)
			self.reload()
		else:
			frappe.throw(
				frappe._(
					"Standard Data Retention Policies are managed by the application and cannot be modified."
				),
				frappe.PermissionError,
			)

	def on_trash(self):
		if self.is_standard and not frappe.flags.in_import and not frappe.flags.in_test:
			frappe.throw(
				frappe._("Standard Data Retention Policies cannot be deleted."),
				frappe.PermissionError,
			)

	def on_update(self):
		self.export_doc()

	def export_doc(self):
		from frappe.modules.utils import export_module_json

		export_module_json(self, self.is_standard, self.module or "Core")

	def execute_policy(self):
		"""Exécute une politique spécifique"""
		expired_records = self.get_expired_records()

		self.anonymizer = DataAnonymizer(self.name)

		count = 0
		for record in expired_records:
			try:
				if self.action_type == "Anonymize":
					self.anonymizer.anonymize_document(self.doc_type, record.name)
				elif self.action_type == "Delete":
					self.delete_record(self.doc_type, record.name)

				count += 1
			except Exception as e:
				frappe.log_error(
					f"Failed processing {record.name}: {e!s}",
					"Retention Policy Execution",
				)

		return count

	def get_expired_records(self):
		"""Identifie les enregistrements expirés"""
		cutoff_date = self.calculate_cutoff_date()
		date_field = self.get_reference_date_field()
		records = frappe.get_all(self.doc_type, filters={date_field: ["<", cutoff_date]}, fields=["name"])
		if date_field != "creation":
			records += frappe.get_all(
				self.doc_type,
				filters={date_field: ["is", "not set"], "creation": ["<", cutoff_date]},
				fields=["name"],
			)

		if self.exclusions:
			records = self.apply_exclusions(records)

		return records

	def get_reference_date_field(self):
		if self.reference_date == "Document Last Modification":
			return "modified"
		if self.reference_date == "Other Document Date Field":
			return self.custom_reference_date
		return "creation"

	def calculate_cutoff_date(self):
		return add_days(nowdate(), self.data_retention_period * -1)

	def apply_exclusions(self, records):
		"""Applique les conditions d'exclusion"""
		# Les exclusions sont stockées sous forme de liste de filtres au format Frappe
		exclusions = frappe.parse_json(self.exclusions or "[]")

		if not exclusions:
			return records

		excluded_names = frappe.get_all(self.doc_type, filters=exclusions, pluck="name")

		return [r for r in records if r.name not in excluded_names]

	def delete_record(self, doctype, name):
		"""Supprime un enregistrement avec audit trail"""
		frappe.delete_doc(doctype, name, ignore_permissions=True, delete_permanently=True)

		self._log_deletion(doctype, name)

	def _log_deletion(self, doctype, name):
		"""Enregistre la suppression dans l'audit trail"""
		frappe.get_doc(
			{
				"doctype": "Data Retention Log",
				"action_type": "Delete",
				"data_retention_policy": self.name,
				"doc_type": doctype,
				"document_name": name,
				"user": frappe.session.user,
			}
		).insert(ignore_permissions=True, ignore_links=True)


def execute_all_policies():
	"""Exécute toutes les politiques actives"""
	policies = frappe.get_all(
		"Data Retention Policy",
		filters={"disabled": 0},
		fields=["name", "data_retention_period", "doc_type", "action_type", "reference_date"],
	)

	results = {
		"total_policies": len(policies),
		"executed": 0,
		"failed": 0,
		"records_processed": 0,
	}

	for policy in policies:
		try:
			policy_doc: DataRetentionPolicy = frappe.get_doc("Data Retention Policy", policy.name)  # type: ignore
			count = policy_doc.execute_policy()
			results["executed"] += 1
			results["records_processed"] += count
		except Exception as e:
			frappe.log_error(f"Policy execution failed: {e!s}", f"Retention Rule: {policy.name}")
			results["failed"] += 1

	return results


class DataAnonymizer:
	def __init__(self, data_retention_policy):
		self.data_retention_policy = data_retention_policy

	def anonymize_document(self, doctype, name):
		"""Anonymise un document complet"""
		doc = frappe.get_doc(doctype, name)
		pii_fields = self.get_pii_fields(doctype)

		for field_config in pii_fields:
			field_name = field_config.fieldname
			fieldtype = field_config.fieldtype

			if hasattr(doc, field_name):
				original_value = doc.get(field_name)
				if not original_value:
					continue

				anonymized_value = self.get_anonymized_value(original_value, fieldtype)
				# @dokos: log DocTypes (Activity Log, Access Log...) keep their rows in the SQLite log
				# database since #43000; frappe.db.set_value would anonymize nothing there.
				connection_for(doctype).set_value(doctype, name, field_name, anonymized_value)

		self.delete_history(doc)
		self._log_anonymization(doctype, name)

	def delete_history(self, doc):
		"""Delete the versions and the global search entry, which keep the original values."""
		from frappe.utils.global_search import delete_for_document

		version = frappe.qb.DocType("Version")
		frappe.qb.from_(version).delete().where(version.ref_doctype == doc.doctype).where(
			version.docname == doc.name
		).run()
		delete_for_document(doc)

	def get_anonymized_value(self, value, fieldtype):
		"""Détermine la valeur anonymisée appropriée selon le type de champ"""

		if fieldtype in numeric_fieldtypes or fieldtype in ["Rating", "Duration"]:
			if fieldtype == "Check":
				return random.choice([0, 1])
			return random.randint(1, 100)

		if fieldtype in datetime_fields:
			if fieldtype == "Date":
				return add_days(nowdate(), random.randint(-3650, 0))
			if fieldtype == "Datetime":
				return add_to_date(
					now_datetime(), days=random.randint(-3650, 0), minutes=random.randint(0, 1440)
				)
			if fieldtype == "Time":
				return f"{random.randint(0, 23):02d}:{random.randint(0, 59):02d}:{random.randint(0, 59):02d}"
			return None

		if fieldtype == "Phone":
			val_str = str(value)
			return f"***{val_str[-4:]}" if len(val_str) > 4 else "****"

		if fieldtype in ["Data", "Small Text", "Long Text", "Text", "Code", "Autocomplete"]:
			return hashlib.sha256(str(value).encode()).hexdigest()[:16]

		if fieldtype == "JSON":
			return "{}"

		if fieldtype in [
			"Password",
			"Link",
			"Dynamic Link",
			"Attach",
			"Attach Image",
			"Signature",
			"Geolocation",
			"Select",
			"Color",
			"Barcode",
			"Icon",
		]:
			return None

		return None

	def get_pii_fields(self, doctype):
		"""Récupère les champs PII configurés pour un DocType"""
		meta = frappe.get_meta(doctype)
		return [field for field in meta.fields if field.is_personal_identification_data]

	def _log_anonymization(self, doctype, name):
		"""Enregistre l'anonymisation dans l'audit trail"""
		frappe.get_doc(
			{
				"doctype": "Data Retention Log",
				"action_type": "Anonymize",
				"data_retention_policy": self.data_retention_policy,
				"doc_type": doctype,
				"document_name": name,
				"user": frappe.session.user,
			}
		).insert(ignore_permissions=True)
