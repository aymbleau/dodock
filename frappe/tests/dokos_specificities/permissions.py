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


class TestDokosAdministrationSurfaceRoles(FrappeTestCase):
	"""The Core administration workspaces stay restricted to System Manager.

	The Desktop Icon labelled "Administration" opens `/desk/build`, and the Core admin
	workspaces behind it (Build, System) expose DocType, Custom Field, Customize Form,
	Server/Client Script, Package Import, System Console, Error Log, RQ Job, Data Import and
	Bulk Update. `Workspace.is_permitted()` *fails open* when a workspace's `roles` table is
	empty — it falls back to the user's blocked modules, which never contain `Core` — so an
	empty table means "visible to every desk user", not "unset".

	Those workspaces are the merged remains of Administration, Settings and Customization,
	which commit 268256b72a ("chore: realign workspaces with Frappe") deleted and replaced with
	`build.json`. All of them carried `roles: [{"role": "System Manager"}]`; the replacement
	carried none, so the gate was silently dropped and `/desk/build` became reachable by any
	desk user. Report/Dashboard/Translation/Server Script all lived inside the System-Manager
	gated Customization workspace, so restoring the gate is parity, not new tightening.

	The third one, Data, no longer exists: upstream PR #42412 ("fix: remove data workspace",
	part of the sidebar-panel redesign) deleted `data/workspace/data/data.json` and, in the
	same commit, dropped the sidebar's "Home" link that pointed to it. That fixture had always
	shipped with `"content": "[]"` and `"links": []` — an empty stub whose only job was being a
	`Workspace.is_permitted()`-gated entry point — so there is nothing left to lock a role onto.
	The tools it used to gate an entry point for (Data Import, Data Export, File, DuckDB Sync,
	Document Naming Rule/Settings, Data Import Log, Prepared Report) are still reachable only
	from the "Data" sidebar item, and that item is built from `module_sidebars`, which is
	permission-filtered server-side per link (see sidebar.js's own comment to that effect); each
	of those DocTypes independently declares a `System Manager`-only permission row. Removing
	"data" from `GATED_WORKSPACES` here is not a relaxation — the workspace-level belt is gone
	because the workspace is gone, but the DocType-level braces were never dokos's to add and
	stay intact.

	The Desktop Icon's own restriction is belt-and-braces: today it is also gated by
	`frappe.permissions.check_app_permission` via the `add_to_apps_screen` hook, but only
	incidentally, because the icon is `icon_type: "App"` with `app: "frappe"`. Change either
	field and that implicit gate disappears silently — the explicit `roles` row does not.
	"""

	GATED_WORKSPACES = ("build", "system")

	PLAIN_USER = "dokos-guard-plain-desk@example.com"
	SM_USER = "dokos-guard-system-manager@example.com"
	WSM_USER = "dokos-guard-workspace-manager@example.com"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Self-healing: user rows are created outside the per-test transaction, so a previous
		# run's leftovers must be reconciled rather than re-inserted (they would throw).
		cls._ensure_user(cls.PLAIN_USER, [])
		cls._ensure_user(cls.SM_USER, ["System Manager"])
		cls._ensure_user(cls.WSM_USER, ["Workspace Manager"])
		frappe.db.commit()

	@staticmethod
	def _ensure_user(email, roles):
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
		else:
			user = frappe.new_doc("User")
			user.email = email
			user.first_name = email.split("@")[0]
		user.user_type = "System User"
		user.enabled = 1
		user.set("roles", [])
		for role in roles:
			user.append("roles", {"role": role})
		user.save(ignore_permissions=True)

	@staticmethod
	def _fixture(relative_path):
		import json
		import os

		return json.load(open(os.path.join(frappe.get_app_path("frappe"), relative_path)))

	def _roles_of(self, fixture):
		return {row["role"] for row in fixture.get("roles", [])}

	def test_core_admin_workspace_fixtures_declare_system_manager(self):
		for name in self.GATED_WORKSPACES:
			with self.subTest(workspace=name):
				fixture = self._fixture(f"{name}/workspace/{name}/{name}.json")
				self.assertIn(
					"System Manager",
					self._roles_of(fixture),
					f"@dokos: the {fixture['label']} workspace must declare System Manager in its "
					"`roles` table. An empty table is NOT 'unset' — Workspace.is_permitted() falls "
					"back to blocked modules and Core is never blocked, so it opens this admin "
					"surface to every desk user. The gate was lost once already in 268256b72a.",
				)

	def test_administration_desktop_icon_declares_system_manager(self):
		fixture = self._fixture("desktop_icon/administration.json")
		self.assertIn(
			"System Manager",
			self._roles_of(fixture),
			"@dokos: the Administration Desktop Icon must declare System Manager explicitly. It is "
			"otherwise gated only incidentally, by check_app_permission resolving through its "
			"`icon_type: App` + `app: frappe` pair — change either and the restriction vanishes "
			"with no test to catch it.",
		)

	def _build_is_permitted_for(self, user):
		from frappe.desk.desktop import Workspace

		frappe.set_user(user)
		try:
			workspace = Workspace({"name": "Build", "title": "Build", "public": 1}, True)
			return bool(workspace.is_permitted())
		finally:
			frappe.set_user("Administrator")

	def test_build_workspace_is_hidden_from_a_plain_desk_user(self):
		self.assertFalse(
			self._build_is_permitted_for(self.PLAIN_USER),
			"@dokos: a user holding only the automatic `Desk User` role must not reach the Build "
			"workspace — it exposes DocType, Custom Field, Server Script and Package Import.",
		)

	def test_build_workspace_is_visible_to_a_system_manager(self):
		self.assertTrue(
			self._build_is_permitted_for(self.SM_USER),
			"@dokos: the gate must stay a gate, not a blanket deny — System Manager is exactly the "
			"role the Build workspace is restricted to.",
		)

	def test_workspace_manager_is_not_locked_out(self):
		"""Non-lockout: `Workspace Manager` bypasses is_permitted() in get_workspaces()."""
		from frappe.desk.desktop import get_workspaces

		frappe.set_user(self.WSM_USER)
		try:
			# request_cache keys on the function, not the user; drop it so the previous user's
			# result can't be handed back when this runs inside a request.
			if getattr(frappe.local, "request_cache", None):
				frappe.local.request_cache.clear()
			result = get_workspaces()
		finally:
			frappe.set_user("Administrator")
			if getattr(frappe.local, "request_cache", None):
				frappe.local.request_cache.clear()

		self.assertTrue(
			result["has_access"],
			"@dokos: Workspace Manager must keep the get_workspaces() has_access bypass.",
		)
		self.assertIn(
			"Build",
			{page["name"] for page in result["pages"]},
			"@dokos: restricting Build to System Manager must not lock out Workspace Manager — "
			"get_workspaces() short-circuits is_permitted() for that role by design.",
		)


class TestDokosSelectGrantPortPreservesFixtures(FrappeTestCase):
	"""Upstream PR #42014 ("grant select on link targets to roles that need them") was ported

	as a whole-file re-export of seven core DocType JSON fixtures instead of the small
	incremental diff upstream shipped (+7/-2 domain.json, +5/-1 email_account.json, +7/-2
	currency.json, +11/-2 help_category.json, +7/-2 dashboard_chart_source.json/web_template.json).
	Every one of those files carries dokos-only permission/meta rows with no `@dokos` marker
	(DocType JSON has no comment syntax), so the whole-file swap silently replaced dokos's fixture
	with upstream's current one instead of layering the two new `select` rows on top:

	- Currency and Email Account each had a broad `{"role": "All", ...}` row (any desk user can
	  read a currency, or select an email account sender) — dropped and replaced by narrower
	  named-role rows lifted verbatim from upstream's *current* file, which has never carried
	  dokos's broad grant.
	- Dashboard Chart Source and Web Template each had `"translated_doctype": 1` (`# @dokos` in
	  frappe/client.py, frappe/desk/search.py — governs whether Link/search results are shown
	  translated) — silently dropped, since upstream has no such flag.
	- Help Category lost `make_attachments_public`, its `links` entry to Help Article, and its
	  icon reverted from "list" to the old bootstrap-era "icon-list" class.

	Restored each dropped row/field while keeping the two genuine `select` grants the upstream PR
	intended, so a future "resync this DocType with upstream" cannot silently repeat the collapse.
	"""

	@staticmethod
	def _fixture(relative_path):
		import json
		import os

		return json.load(open(os.path.join(frappe.get_app_path("frappe"), relative_path)))

	def test_currency_keeps_broad_all_role_read(self):
		fixture = self._fixture("geo/doctype/currency/currency.json")
		roles = {row["role"]: row for row in fixture["permissions"]}
		self.assertIn(
			"All",
			roles,
			"@dokos: Currency lost its broad `All` read row — any desk user could read a "
			"currency before the #42014 port whole-file-swapped this fixture for upstream's "
			"narrower, named-role version.",
		)
		self.assertEqual(roles["All"].get("read"), 1)

	def test_email_account_keeps_broad_all_role_read_select(self):
		fixture = self._fixture("email/doctype/email_account/email_account.json")
		roles = {row["role"]: row for row in fixture["permissions"]}
		self.assertIn(
			"All",
			roles,
			"@dokos: Email Account lost its broad `All` read+select row — the #42014 port "
			"whole-file-swapped this fixture for upstream's Report-Manager-only version.",
		)
		self.assertEqual(roles["All"].get("read"), 1)
		self.assertEqual(roles["All"].get("select"), 1)

	def test_dashboard_chart_source_keeps_translated_doctype(self):
		fixture = self._fixture("desk/doctype/dashboard_chart_source/dashboard_chart_source.json")
		self.assertEqual(
			fixture.get("translated_doctype"),
			1,
			"@dokos: Dashboard Chart Source lost `translated_doctype` — Link/search results for "
			"this DocType stop rendering translated (frappe/client.py, frappe/desk/search.py).",
		)

	def test_web_template_keeps_translated_doctype(self):
		fixture = self._fixture("website/doctype/web_template/web_template.json")
		self.assertEqual(
			fixture.get("translated_doctype"),
			1,
			"@dokos: Web Template lost `translated_doctype` — Link/search results for this "
			"DocType stop rendering translated (frappe/client.py, frappe/desk/search.py).",
		)

	def test_help_category_keeps_cover_image_customization(self):
		fixture = self._fixture("website/doctype/help_category/help_category.json")
		self.assertEqual(
			fixture.get("make_attachments_public"),
			1,
			"@dokos: Help Category lost `make_attachments_public`.",
		)
		link_doctypes = {link.get("link_doctype") for link in fixture.get("links", [])}
		self.assertIn(
			"Help Article",
			link_doctypes,
			"@dokos: Help Category lost its `links` connection to Help Article.",
		)
		self.assertEqual(
			fixture.get("icon"),
			"list",
			"@dokos: Help Category's icon reverted from the fork's \"list\" to upstream's "
			'stale "icon-list" bootstrap class.',
		)


class TestDokosContactPermissions(FrappeTestCase):
	"""Contact grants `Desk User` broad, non-owner-scoped access (create/read/write/delete/...)

	while keeping the `All` role's `if_owner: 1` scoping intact — any desk user (not just
	System Manager) can see and manage every Contact, while a portal/website user who only
	has `All` remains limited to contacts they own. A future whole-file resync of
	contact.json from upstream (upstream has no `Desk User` row here) would silently drop
	the `Desk User` grant, matching the failure pattern in
	`TestDokosSelectGrantPortPreservesFixtures` above.
	"""

	@staticmethod
	def _fixture(relative_path):
		import json
		import os

		return json.load(open(os.path.join(frappe.get_app_path("frappe"), relative_path)))

	def test_contact_keeps_desk_user_full_access_and_all_owner_scope(self):
		fixture = self._fixture("contacts/doctype/contact/contact.json")
		roles = {row["role"]: row for row in fixture["permissions"]}

		self.assertIn(
			"Desk User",
			roles,
			"@dokos: Contact lost its broad `Desk User` row — desk users without System "
			"Manager would be limited to owning contacts by the `All` role's if_owner scoping.",
		)
		self.assertEqual(roles["Desk User"].get("read"), 1)
		self.assertEqual(roles["Desk User"].get("write"), 1)
		self.assertEqual(roles["Desk User"].get("create"), 1)
		self.assertEqual(roles["Desk User"].get("delete"), 1)
		self.assertFalse(roles["Desk User"].get("if_owner"))

		self.assertIn("All", roles)
		self.assertEqual(
			roles["All"].get("if_owner"),
			1,
			"@dokos: Contact's `All` role should stay owner-scoped — only the `Desk User` "
			"row should grant unrestricted access.",
		)

	def test_recipient_avatars_no_access_case_also_revokes_desk_user(self):
		"""`test_get_recipient_avatars` simulates "caller cannot read Contact". Revoking `All`
		alone leaves the fork's `Desk User` grant in place, so the caller still reads every
		contact and the test fails in CI. #43412 (MR !11650) rewrote the lines around the
		revoke and dropped the `Desk User` one. Sites with Custom DocPerms on Contact hide the
		failure, so pin the revoke here.
		"""
		import ast
		import os

		path = os.path.join(frappe.get_app_path("frappe"), "contacts/doctype/contact/test_contact.py")
		tests = {
			node.name: node
			for node in ast.walk(ast.parse(open(path).read()))
			if isinstance(node, ast.FunctionDef)
		}
		self.assertIn("test_get_recipient_avatars", tests)

		revoked_roles = set()
		for node in ast.walk(tests["test_get_recipient_avatars"]):
			if not (
				isinstance(node, ast.Call)
				and getattr(node.func, "id", None) == "update_permission_property"
				and len(node.args) >= 5
			):
				continue
			doctype, role, _permlevel, ptype, value = (getattr(arg, "value", None) for arg in node.args[:5])
			if doctype == "Contact" and ptype == "read" and value == 0:
				revoked_roles.add(role)

		self.assertIn("All", revoked_roles)
		self.assertIn(
			"Desk User",
			revoked_roles,
			"@dokos: test_get_recipient_avatars revokes Contact read from `All` only — on Dodock "
			"every desk user still reads all contacts through `Desk User`, so revoke it there too.",
		)


class TestDokosUserDoctypePermissionsReportColumns(FrappeTestCase):
	"""The *User Doctype Permissions* report must build its columns and rows from one list.

	``get_columns()`` iterates ``get_perm_types()`` (upstream 0630193939: ``PERM_TYPES`` plus
	every custom ``Permission Type``). The late port of 9855fd045a (a 2025 upstream commit
	applied as a whole-file snapshot) deleted ``get_perm_types()`` and reverted ``get_data()``
	to the bare ``PERM_TYPES`` constant, but left the ``get_columns()`` call in place ->
	``NameError`` on every run of the report (F821 in the ft-pr-43173 diagnostics).
	"""

	def test_report_runs_and_rows_match_columns(self):
		from frappe.core.report.user_doctype_permissions.user_doctype_permissions import execute

		columns, data = execute({"user": "Administrator"})

		self.assertTrue(data)
		self.assertTrue(
			all(len(row) == len(columns) for row in data),
			"User Doctype Permissions rows must carry one cell per column.",
		)

	def test_custom_permission_types_reach_columns_and_rows(self):
		from unittest.mock import patch

		from frappe.core.report.user_doctype_permissions import user_doctype_permissions as report

		get_all = frappe.get_all

		def fake_get_all(doctype, *args, **kwargs):
			if doctype == "Permission Type":
				return ["_dokos_custom_ptype"]
			return get_all(doctype, *args, **kwargs)

		with patch.object(frappe, "get_all", fake_get_all):
			columns, data = report.execute({"user": "Administrator"})

		self.assertIn("_dokos_custom_ptype", [c["fieldname"] for c in columns])
		self.assertTrue(all(len(row) == len(columns) for row in data))


class TestDokosBlockableModulesFromWorkspaces(FrappeTestCase):
	"""@dokos: the block-module editor lists `{name, label}` rows from the modules that have a workspace.

	The fork builds the User / Module Profile `all_modules` onload from the modules of the
	Workspaces (origin a47a2e732ba, "fix: Get modules from workspaces"),
	not from every app's Module Defs, and ships each one as a `{name, label}` row with a
	translated label — the shape `frappe.ModuleEditor` reads (origin c0848f40abf).

	Upstream PR #43881 ("list custom modules in the block-module editor") replaced both onloads
	with bare module-name strings from every app. The editor then reads `module.name` /
	`module.label` on a string: every checkbox renders without label or value, and saving the
	form clears every blocked module. The fork keeps upstream's custom modules and kept-blocked
	modules on top of the workspace list (`frappe.utils.modules.get_blockable_modules`).
	"""

	def test_rows_carry_name_and_translated_label(self):
		from frappe.utils.modules import get_blockable_modules

		rows = get_blockable_modules()
		self.assertTrue(rows)
		for row in rows:
			self.assertEqual(set(row), {"name", "label"})
			self.assertEqual(row["label"], frappe._(row["name"]))
		self.assertEqual([r["label"] for r in rows], sorted(r["label"] for r in rows))

	def test_lists_workspace_modules_not_every_app_module(self):
		from frappe.utils.modules import get_blockable_module_names

		names = get_blockable_module_names()
		self.assertIn("Website", names)
		# "Desk" is a frappe app module with no workspace: upstream lists it, the fork does not
		self.assertFalse(frappe.db.exists("Workspace", {"module": "Desk"}))
		self.assertNotIn("Desk", names)

	def test_user_onload_ships_rows(self):
		user = frappe.get_doc("User", "Administrator")
		user.run_method("onload")
		rows = user.get_onload().get("all_modules")
		self.assertIsInstance(rows[0], dict)
		self.assertIn("Website", [r["name"] for r in rows])


class TestDokosDashboardChartChildTablePermission(FrappeTestCase):
	"""@dokos: a document-type chart on a child table is readable when its parent is.

	Child DocTypes carry no permission rows, so `get_doctypes_with_read()` never lists them.
	The fork lets a chart point at a child table through `parent_document_type` (origin
	74875fe3725, "allow child tables to be used in dashboard charts"), and both the list
	query (get_permission_query_conditions) and has_permission() accept the parent's read
	right. Upstream only checks `document_type`. The per-request cache port (#45218) took
	the upstream side of has_permission() and dropped the parent check, so a non-System
	Manager could list the chart but got a permission error when opening or rendering it.
	"""

	user = "dokos-chart-child-perm@example.com"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("User", cls.user):
			frappe.get_doc(
				{"doctype": "User", "email": cls.user, "first_name": "Chart", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		user = frappe.get_doc("User", cls.user)
		user.add_roles("Desk User")

	def _chart(self, document_type, parent_document_type):
		return frappe._dict(
			chart_type="Count",
			roles=[],
			document_type=document_type,
			parent_document_type=parent_document_type,
		)

	def test_child_table_chart_is_readable_through_its_parent(self):
		from frappe.desk.doctype.dashboard_chart.dashboard_chart import has_permission

		self.assertNotIn("Contact Email", frappe.permissions.get_doctypes_with_read(self.user))
		self.assertIn("Contact", frappe.permissions.get_doctypes_with_read(self.user))
		self.assertTrue(
			has_permission(self._chart("Contact Email", "Contact"), "read", self.user),
			"@dokos: a chart on a child table must be readable through `parent_document_type`.",
		)

	def test_child_table_chart_stays_denied_without_parent_read(self):
		from frappe.desk.doctype.dashboard_chart.dashboard_chart import has_permission

		self.assertNotIn("Error Log", frappe.permissions.get_doctypes_with_read(self.user))
		self.assertFalse(has_permission(self._chart("Has Role", "Error Log"), "read", self.user))


class TestDokosDashboardSettingsConcurrentCreate(FrappeTestCase):
	"""@dokos: create_dashboard_settings() tolerates a row inserted after its exists check.

	Two desk pages loading at once both see no Dashboard Settings and both insert it. The
	fork passes `ignore_if_duplicate=True` (origin cf7369f71ac, "Avoid error when dashboard
	settings already exist"); upstream does not. The permission-hook port #45732 (!12387)
	took upstream's insert and dropped the flag, so the slower page got a DuplicateEntryError.
	"""

	def test_duplicate_insert_is_ignored(self):
		from unittest.mock import patch

		from frappe.desk.doctype.dashboard_settings.dashboard_settings import create_dashboard_settings

		user = "Administrator"
		if not frappe.db.exists("Dashboard Settings", user):
			frappe.get_doc({"doctype": "Dashboard Settings", "name": user}).insert(ignore_permissions=True)

		with patch.object(frappe.db, "exists", return_value=False), patch.object(frappe.db, "commit"):
			create_dashboard_settings(user)


class TestDokosUserTypePermissionMessageTranslated(FrappeTestCase):
	"""@dokos: the User Type "set the {2} field" message translates its role, field and DocType.

	``user_linked_with_permission_on_doctype`` wraps the role, the field label and the
	DocType in ``_()``, so a French user reads them in French (f6809d49ea2). The frappe#48330
	port (!13632, -Xtheirs) took upstream's untranslated arguments.
	"""

	def test_message_arguments_are_translated(self):
		import inspect

		from frappe.core.doctype.user_type.user_type import user_linked_with_permission_on_doctype

		source = inspect.getsource(user_linked_with_permission_on_doctype)
		for argument in (
			"frappe.bold(_(doc.role))",
			"frappe.bold(_(label))",
			"frappe.bold(_(doc.apply_user_permission_on))",
		):
			self.assertIn(argument, source, f"@dokos: the User Type message lost {argument}.")
