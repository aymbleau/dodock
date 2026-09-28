# Copyright (c) 2026, Dokos SAS and Contributors
# For license information, please see license.txt

# import frappe
from frappe.tests import IntegrationTestCase

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestEmailGroupType(IntegrationTestCase):
	"""
	Integration tests for EmailGroupType.
	Use this class for testing interactions between multiple components.
	"""

	pass


# @dokos
import frappe
from frappe.tests import IntegrationTestCase


# @dokos
class TestEmailGroupType(IntegrationTestCase):
	def test_title_is_unique(self):
		title = f"_Test Distribution Type {frappe.generate_hash(length=8)}"
		frappe.get_doc({"doctype": "Email Group Type", "title": title}).insert()
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": "Email Group Type", "title": title}).insert()
