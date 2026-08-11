# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — permissions (the ``mask`` right, permlevel > 0 collapse).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
from frappe.core.doctype.doctype.doctype import validate_permissions
from frappe.tests.utils import FrappeTestCase


def _perm_doc(name, permissions):
	"""A throwaway in-memory DocType carrying `permissions`; never inserted."""
	return frappe.get_doc(
		{
			"doctype": "DocType",
			"name": name,
			"module": "Core",
			"custom": 1,
			"fields": [{"fieldname": "secret", "fieldtype": "Data", "label": "Secret", "permlevel": 1}],
			"permissions": permissions,
		}
	)


class TestDokosMaskRightSurvivesPermlevelCollapse(FrappeTestCase):
	"""@dokos: collapsing `if_owner` rows above permlevel 0 must union the fork's `mask` right.

	`mask` is a Dodock-only DocPerm right (origin de9df47c95, "feat: show mask data in form,
	list and report view"): a DocField flagged `mask` is blanked out unless the user's role
	holds `mask` at that field's permlevel — see Meta.get_masked_fields(), which resolves it
	through get_permlevel_access(permission_type="mask"). It is deliberately absent from
	upstream's `std_rights` tuple, so nothing upstream knows it exists.

	The if_owner port (#40291) clears `if_owner` on every permlevel > 0 row (correct: both
	get_role_permissions() and get_permlevel_access() ignore it there) and then drops rows that
	became duplicates. But it deduped by *exact field equality*, while check_double() throws for
	any two rows sharing (role, permlevel, if_owner). Two level-1 rows for one role that differ
	in a single right — precisely what granting `mask` to owners looks like — are not exact
	duplicates, so both survive the dedup, then collide in check_double() and hard-throw
	"Only one rule allowed with the same Role, Level and If Owner". That makes the DocType
	unsaveable and `bench migrate` fail on any site using the mask feature.

	The collapse must instead *union* the rights of the group (as the data patch
	clear_if_owner_above_permlevel_zero already does), which is access-preserving: `mask=1`
	grants visibility, and get_permlevel_access() already ORs the flag across rows.
	"""

	def test_mask_row_and_plain_row_collapse_without_throwing(self):
		doc = _perm_doc(
			"ZZ Dokos Mask Collapse",
			[
				{"role": "All", "permlevel": 0, "read": 1, "write": 1},
				{"role": "All", "permlevel": 1, "read": 1, "if_owner": 0},
				# the fork's "owner may see unmasked values at level 1" rule
				{"role": "All", "permlevel": 1, "read": 1, "mask": 1, "if_owner": 1},
			],
		)

		validate_permissions(doc)

		level1 = [p for p in doc.permissions if p.permlevel == 1]
		self.assertEqual(len(level1), 1, "level-1 rows must collapse to a single rule")
		self.assertFalse(level1[0].if_owner, "if_owner is not honoured above permlevel 0")
		self.assertEqual(level1[0].read, 1)
		self.assertEqual(
			level1[0].get("mask"),
			1,
			"@dokos: the `mask` right was dropped while collapsing the if_owner rows — the role "
			"loses access to unmasked field values (Meta.get_masked_fields). Union the rights of "
			"the group instead of dropping non-identical rows.",
		)

	def test_differing_rights_are_unioned_not_dropped(self):
		"""A level-1 if_owner row granting extra rights must not silently lose them."""
		doc = _perm_doc(
			"ZZ Dokos Union Collapse",
			[
				{"role": "All", "permlevel": 0, "read": 1, "write": 1},
				{"role": "All", "permlevel": 1, "read": 1, "if_owner": 0},
				{"role": "All", "permlevel": 1, "read": 1, "write": 1, "if_owner": 1},
			],
		)

		validate_permissions(doc)

		level1 = [p for p in doc.permissions if p.permlevel == 1]
		self.assertEqual(len(level1), 1)
		self.assertFalse(level1[0].if_owner)
		self.assertEqual(level1[0].read, 1)
		self.assertEqual(level1[0].write, 1, "write granted by the if_owner row must survive")


class TestDokosDisabledAppQueryConditions(FrappeTestCase):
	"""@dokos: disabling an app/module must hide its records from every list view.

	`frappe.app_state` is a Dodock-only module (there is no `frappe/app_state.py` upstream). Its
	`get_module_permission_query_conditions()` filters out rows whose `module` belongs to a
	disabled module, and `get_app_permission_query_conditions()` does the same for DocTypes that
	name their owner app in an `app` field (Desktop Icon). They are wired in exclusively through
	`permission_query_conditions` in hooks.py — there is no other registration point, so a
	dropped entry is silent: nothing fails to import, the disabled app's DocTypes/Workspaces/
	Print Formats/Client Scripts simply reappear in the desk.

	The #41633 port ("add hooks for perm. chks for doc. follow") needed a **two-line** addition to
	hooks.py (one `permission_query_conditions` entry, one `has_permission` entry). Instead it
	replaced the tail of `permission_query_conditions` wholesale and deleted all eleven fork
	entries with it (Mode A, and a diff far larger than the upstream PR's). Restored, with a
	`# @dokos` block comment on the group so the next port does not re-collapse it.

	Guarded as a pair — the hook registrations and the callables they name — because an entry
	pointing at a function that no longer exists is just as dead as a missing entry.
	"""

	# DocTypes carrying a `module` field, filtered by get_module_permission_query_conditions.
	MODULE_SCOPED = (
		"DocType",
		"Page",
		"Workspace",
		"Workspace Sidebar",
		"Print Format",
		"Notification",
		"Web Form",
		"Client Script",
		"Server Script",
	)

	def test_module_scoped_doctypes_are_registered(self):
		hooks = frappe.get_hooks("permission_query_conditions")
		for doctype in self.MODULE_SCOPED:
			with self.subTest(doctype=doctype):
				self.assertIn(
					"frappe.app_state.get_module_permission_query_conditions",
					hooks.get(doctype, []),
					f"@dokos: {doctype} lost its app_state permission_query_conditions hook — "
					"records of a disabled module become visible again in the list view.",
				)

	def test_desktop_icon_is_scoped_by_app(self):
		hooks = frappe.get_hooks("permission_query_conditions")
		self.assertIn(
			"frappe.app_state.get_app_permission_query_conditions",
			hooks.get("Desktop Icon", []),
			"@dokos: Desktop Icon lost its app_state hook — icons of a disabled app stay listed.",
		)

	def test_scheduled_job_type_keeps_its_condition(self):
		hooks = frappe.get_hooks("permission_query_conditions")
		self.assertIn(
			"frappe.core.doctype.scheduled_job_type.scheduled_job_type.get_permission_query_conditions",
			hooks.get("Scheduled Job Type", []),
			"@dokos: Scheduled Job Type has no upstream permission_query_conditions entry; "
			"the fork's was dropped by a hooks.py rewrite.",
		)

	def test_the_hooked_callables_exist(self):
		"""A registration naming a missing function fails only when a list view is opened."""
		for dotted in (
			"frappe.app_state.get_module_permission_query_conditions",
			"frappe.app_state.get_app_permission_query_conditions",
		):
			with self.subTest(dotted=dotted):
				self.assertTrue(callable(frappe.get_attr(dotted)))
