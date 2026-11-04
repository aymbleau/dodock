# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.apps import get_default_path
from frappe.tests import IntegrationTestCase
from frappe.website.utils import get_home_page

# Apps present on the apps screen. With the guard removed, get_default_path() resolves
# these to the desk (/desk) for any user, including portal users — which is the bug.
_DESK_APPS = [
	{"name": "erpnext", "route": "/desk"},
	{"name": "hrms", "route": "/desk/people"},
]


class TestGetDefaultPath(IntegrationTestCase):
	def setUp(self):
		self.website_user = (
			frappe.get_doc(
				doctype="User",
				email="test-portal-redirect@example.com",
				first_name="Portal",
				user_type="Website User",
			)
			.insert(ignore_if_duplicate=True)
			.name
		)
		# Neutralise any configured default app so the desk-route assertions are deterministic.
		frappe.db.set_single_value("System Settings", "default_app", "")
		frappe.db.set_value("User", "Administrator", "default_app", "")

	def tearDown(self):
		frappe.set_user("Administrator")

	@patch("frappe.apps.get_apps", return_value=_DESK_APPS)
	def test_portal_user_lands_on_website_home(self, _get_apps):
		"""Regression for #102: on login a website user lands on the website home page,
		not the desk, even when apps are present on the apps screen."""
		frappe.set_user(self.website_user)

		default_path = get_default_path()
		# login (auth.py / www/login.py) uses `get_default_path() or <home page>`, so the
		# portal user must never be handed a desk route here.
		self.assertNotIn(default_path, ("/apps", "/desk"))
		landing = default_path or f"/{get_home_page()}"
		self.assertEqual(landing, f"/{get_home_page()}")

	@patch("frappe.apps.get_apps", return_value=_DESK_APPS)
	def test_desk_user_routed_to_desk(self, _get_apps):
		"""A desk user is still routed to the desk; the guard does not fire for them."""
		frappe.set_user("Administrator")
		self.assertEqual(get_default_path(), "/desk")

	@patch("frappe.apps.get_route", return_value="/desk/target")
	@patch("frappe.apps.get_apps", return_value=_DESK_APPS)
	def test_desk_user_honors_default_app(self, _get_apps, _get_route):
		"""A desk user with a personal default app is routed to that app's route."""
		frappe.db.set_value("User", "Administrator", "default_app", "erpnext")
		frappe.set_user("Administrator")
		self.assertEqual(get_default_path(), "/desk/target")
