# Copyright (c) 2025, Dokos SAS and Contributors
# For license information, please see license.txt

# import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class UnitTestRecurrenceGroup(UnitTestCase):
	"""
	Unit tests for RecurrenceGroup.
	Use this class for testing individual functions and methods.
	"""

	pass


class IntegrationTestRecurrenceGroup(IntegrationTestCase):
	"""
	Integration tests for RecurrenceGroup.
	Use this class for testing interactions between multiple components.
	"""

	pass
