# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — desk navigation (sidebar / desktop / workspace).

The "simplify navigation" port (frappe PR#39927) rewrote the sidebar, desktop and
workspace subsystem. These guards pin the fork behaviours that rewrite silently dropped
or distorted. See ``frappe/tests/test_dokos_specificities.py`` for the full catalog.
"""

import inspect

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosDesktopDocTypeOpenCount(FrappeTestCase):
	"""@dokos: desktop cards must show an open_count on DocType links.

	``DeskViews._prepare_item`` sets ``item["open_count"] = get_notification_for_doctype(name)``
	for ``link_type == "DocType"`` (``# @dokos``). The navigation port #39927 dropped the
	module-level ``from frappe.desk.notifications import get_notification_for_doctype`` import
	from frappe/desk/desktop.py while leaving the call site, so preparing any DocType card
	raised ``NameError``. This guard fails if the import is dropped again.
	"""

	def test_get_notification_for_doctype_imported_in_desktop(self):
		import frappe.desk.desktop

		self.assertTrue(
			hasattr(frappe.desk.desktop, "get_notification_for_doctype"),
			"@dokos: frappe.desk.desktop must import get_notification_for_doctype — "
			"_prepare_item() calls it for DocType links; dropping the import NameErrors.",
		)

	def test_open_count_call_site_present(self):
		from frappe.desk.desktop import Workspace as DesktopWorkspace

		source = inspect.getsource(DesktopWorkspace._prepare_item)
		self.assertIn(
			"get_notification_for_doctype",
			source,
			"@dokos: _prepare_item() must set open_count via get_notification_for_doctype for "
			"DocType links.",
		)


class TestDokosAppDataModulesResolver(FrappeTestCase):
	"""@dokos: the apps screen must honour a custom `modules` resolver hook.

	``load_desktop_data`` builds ``bootinfo.app_data`` so an app can supply its own modules
	resolver via the ``add_to_apps_screen`` hook's ``modules`` key
	(``frappe.get_attr(app_info["modules"])(app_info)``), falling back to the app's Module
	Defs otherwise (``# @dokos``). The navigation port #39927 reflowed the block and dropped
	the conditional, always using ``frappe.get_all("Module Def", ...)`` — silently ignoring
	any downstream app's custom resolver. This guard fails if the conditional is dropped again.
	"""

	def test_custom_modules_resolver_conditional_present(self):
		import frappe.boot

		source = inspect.getsource(frappe.boot.load_desktop_data)
		self.assertIn(
			'"modules" in app_info',
			source,
			"@dokos: load_desktop_data() must keep the custom modules-resolver branch "
			'(frappe.get_attr(app_info["modules"])(app_info) if "modules" in app_info else ...).',
		)


class TestDokosNewWorkspaceKeepsColor(FrappeTestCase):
	"""@dokos: creating a workspace via new_page must preserve its color.

	The Workspace doctype keeps a ``color`` field (rendered on desktop icons / badges).
	``new_page`` set ``doc.color = page.get("color")``; the navigation port #39927 replaced
	the color picker in the new-workspace dialog with roles and dropped the ``doc.color``
	assignment, so workspaces created through this path lost their color. This guard fails
	if the assignment is dropped again while the field still exists.
	"""

	def test_workspace_has_color_field(self):
		meta = frappe.get_meta("Workspace")
		self.assertTrue(
			meta.has_field("color"),
			"@dokos: Workspace must keep its `color` field (used to render icons / badges).",
		)

	def test_new_page_sets_color(self):
		from frappe.desk.doctype.workspace.workspace import new_page

		source = inspect.getsource(new_page)
		self.assertIn(
			"doc.color = page.get(",
			source,
			"@dokos: new_page() must set doc.color from the payload — the Workspace color "
			"field still exists and is rendered on icons/badges.",
		)
