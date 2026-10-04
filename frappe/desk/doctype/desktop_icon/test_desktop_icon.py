# Copyright (c) 2025, Frappe Technologies and Contributors
# See license.txt

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.desk.doctype.desktop_icon.desktop_icon import (
	create_desktop_icons_from_installed_apps,
	create_desktop_icons_from_workspace,
	get_app_desktop_icon,
	ships_app_icon,
)
from frappe.tests import IntegrationTestCase

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]

DESKTOP_ICON_MODULE = "frappe.desk.doctype.desktop_icon.desktop_icon"
SHIPPED = "Test Shipped App Icon"


@contextmanager
def empty_desktop():
	"""No icons for the length of the test, and the site's own put back afterwards."""
	frappe.db.savepoint("empty_desktop")
	try:
		frappe.db.delete("Desktop Icon")
		yield
	finally:
		frappe.db.rollback(save_point="empty_desktop")


class IntegrationTestDesktopIcon(IntegrationTestCase):
	"""An app's own icon is found by its `app`, not by a label that has to equal `app_title`.

	Apps ship App icons under labels of their own (frappe ships "Framework" with the title
	"Frappe Framework"), and an icon of another type can hold the title as its name (India
	Compliance ships a Folder called "India Compliance").
	"""

	def make_icon(self, label: str, **kwargs):
		return frappe.get_doc(
			{"doctype": "Desktop Icon", "label": label, "link_type": "External", **kwargs}
		).insert()

	def make_public_workspace(self, title: str):
		return frappe.get_doc(
			{
				"doctype": "Workspace",
				"title": title,
				"label": title,
				"module": "Core",
				"public": 1,
				"content": "[]",
			}
		).insert(ignore_permissions=True)

	def app_icons(self, app: str = "frappe") -> list[str]:
		return frappe.get_all("Desktop Icon", filters={"icon_type": "App", "app": app}, pluck="name")

	def test_an_app_shipping_its_own_icon_is_not_given_a_second(self):
		with empty_desktop():
			self.make_icon(SHIPPED, icon_type="App", app="frappe")

			create_desktop_icons_from_installed_apps()

			self.assertEqual(self.app_icons(), [SHIPPED])

	def test_an_app_shipping_its_own_icon_file_is_not_given_a_second(self):
		"""@dokos: frappe ships `Administration`, labelled apart from its `app_title` (`Dodock`). Even
		with the shipped row missing from the database, the generator must not add `Dodock`."""
		self.assertTrue(ships_app_icon("frappe"))
		with empty_desktop():
			create_desktop_icons_from_installed_apps()

			self.assertEqual(self.app_icons(), [])

	def test_an_app_title_held_by_another_icon_does_not_abort_the_seeding(self):
		app_title = frappe.get_hooks("app_title", app_name="frappe")[0]
		# @dokos: frappe ships an App icon, which would skip it before the title guard is reached
		with empty_desktop(), patch(f"{DESKTOP_ICON_MODULE}.ships_app_icon", return_value=False):
			self.make_icon(app_title, icon_type="Folder", app="frappe")

			create_desktop_icons_from_installed_apps()

			self.assertEqual(frappe.db.get_value("Desktop Icon", app_title, "icon_type"), "Folder")
			self.assertEqual(self.app_icons(), [])

	def test_a_workspace_icon_is_parented_to_the_icon_its_app_ships(self):
		with empty_desktop():
			self.make_icon(SHIPPED, icon_type="App", app="frappe", link="/app/test-shipped")
			workspace = self.make_public_workspace("Test Parented Workspace")

			create_desktop_icons_from_workspace()

			self.assertEqual(frappe.db.get_value("Desktop Icon", workspace.name, "parent_icon"), SHIPPED)

	def test_an_app_shipping_several_icons_is_represented_by_its_titled_one(self):
		"""@dokos: afpa ships "AFPA Admin" next to "AFPA". Its workspaces belong under "AFPA"."""
		app_title = frappe.get_hooks("app_title", app_name="frappe")[0]
		with empty_desktop():
			self.make_icon(app_title, icon_type="App", app="frappe", link="/app/test-titled")
			# created last and sorted first, so neither creation nor name order picks the titled one
			self.make_icon("AAA Test Admin Icon", icon_type="App", app="frappe", link="/app/test-admin")
			workspace = self.make_public_workspace("Test Titled Workspace")

			self.assertEqual(get_app_desktop_icon("frappe"), app_title)

			create_desktop_icons_from_workspace()

			self.assertEqual(frappe.db.get_value("Desktop Icon", workspace.name, "parent_icon"), app_title)

	def test_a_desk_app_linking_under_desk_keeps_its_workspace_icon(self):
		"""`/app` is the old name for `/desk`. frappe ships "Framework" linking to `/desk/build`."""
		with empty_desktop():
			self.make_icon(SHIPPED, icon_type="App", app="frappe", link="/desk/test-shipped")
			workspace = self.make_public_workspace("Test Desk Workspace")

			create_desktop_icons_from_workspace()

			self.assertEqual(frappe.db.get_value("Desktop Icon", workspace.name, "hidden"), 0)
			self.assertEqual(frappe.db.get_value("Desktop Icon", workspace.name, "parent_icon"), SHIPPED)

	def test_a_portal_apps_workspace_icon_stays_off_the_desktop(self):
		"""Otherwise lms's "Learning" workspace shows up next to its "Frappe Learning" App icon."""
		with empty_desktop():
			self.make_icon(SHIPPED, icon_type="App", app="frappe", link="/test-portal")
			workspace = self.make_public_workspace("Test Portal Workspace")

			create_desktop_icons_from_workspace()

			self.assertEqual(frappe.db.get_value("Desktop Icon", workspace.name, "hidden"), 1)


class IntegrationTestFrameworkIcons(IntegrationTestCase):
	"""A v16 site holds frappe's own icons; without their files a migrate deletes them as orphans."""

	USER = "test-framework-icons@example.com"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.get_doc(
			{"doctype": "User", "email": cls.USER, "first_name": "Framework Icons", "send_welcome_email": 0}
		).insert(ignore_if_duplicate=True).add_roles("System Manager")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_system_manager_sees_the_framework_folder(self):
		from frappe.boot import get_bootinfo

		frappe.set_user(self.USER)
		frappe.cache.hdel("desktop_icons", self.USER)
		icons = {icon.label: icon for icon in get_bootinfo().desktop_icons}

		self.assertEqual(icons["Framework"].icon_type, "App")
		self.assertEqual(icons["System"].parent_icon, "Framework")
