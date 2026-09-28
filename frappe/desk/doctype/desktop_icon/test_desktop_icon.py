# Copyright (c) 2025, Frappe Technologies and Contributors
# See license.txt

import frappe
from frappe.desk.doctype.desktop_icon.desktop_icon import (
	create_desktop_icons_from_installed_apps,
	ships_app_icon,
)
from frappe.tests import IntegrationTestCase

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestDesktopIcon(IntegrationTestCase):
	"""
	Integration tests for DesktopIcon.
	Use this class for testing interactions between multiple components.
	"""

	def test_an_app_shipping_its_own_app_icon_gets_no_second_one(self):
		"""frappe ships `Administration` as its App icon, labelled apart from its `app_title`
		(`Dodock`). The generator used to add a `Dodock` App icon next to it."""
		self.assertTrue(ships_app_icon("frappe"))
		frappe.delete_doc_if_exists("Desktop Icon", "Dodock")

		create_desktop_icons_from_installed_apps()

		self.assertFalse(frappe.db.exists("Desktop Icon", {"label": "Dodock", "icon_type": "App"}))
