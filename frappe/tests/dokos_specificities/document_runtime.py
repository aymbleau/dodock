# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — core document & server-side runtime.

Formatters, server-script safe_exec namespace, and the submit lifecycle (NF203 sealing).
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.desk.doctype.todo.todo import ToDo
from frappe.desk.form.document_follow import follow_document
from frappe.model.document import _get_extended_class, get_controller
from frappe.tests import IntegrationTestCase
from frappe.tests.utils import FrappeTestCase
from frappe.utils.formatters import format_value


class TestDokosCachedLinkFields(FrappeTestCase):
	"""@dokos: link-field metadata survives conflicting upstream ports."""

	def test_link_fields_are_returned_as_independent_lists(self):
		meta = frappe.get_meta("ToDo")
		fields = meta.get_link_fields()
		self.assertTrue(fields)
		fields.clear()
		self.assertTrue(meta.get_link_fields())


class TestDokosFormatValueResilience(FrappeTestCase):
	"""@dokos: format_value() must coerce Text/Small Text/Long Text values to str.

	Origin ccffcea380 ("resilient fix to make sure the value is always converted to
	string") added ``value = cstr(value)`` to the Text/Small Text branch. Two successive
	upstream ports rewrote this branch and dropped the coercion: #39892
	(``escape_html(safe_decode(value)).replace``) and the rich-text port #40140
	(``if not BLOCK_TAGS_PATTERN.search(value): return safe_decode(value).replace(...)``,
	now also covering Long Text). A non-str value (e.g. an int) is even more fragile under
	#40140: ``re.search`` raises ``TypeError`` immediately, and if it slipped past,
	``safe_decode`` returns the non-bytes value unchanged and ``.replace`` raises
	``AttributeError``. This guard fails if the coercion is dropped again.
	"""

	def test_non_string_text_value_does_not_crash(self):
		for fieldtype in ("Text", "Small Text", "Long Text"):
			# Without the @dokos cstr() coercion this raises TypeError (re.search) /
			# AttributeError (.replace) on a non-str value.
			result = format_value(12345, {"fieldtype": fieldtype})
			self.assertEqual(result, "12345")

	def test_line_breaks_still_rendered(self):
		# Plain text (no block tags) keeps the \n -> <br> conversion, alongside the coercion.
		self.assertEqual(format_value("a\nb", {"fieldtype": "Text"}), "a<br>b")

	def test_block_tag_html_rendered_as_rich_text(self):
		# Rich-text port #40140 intent: a value already carrying block HTML is returned
		# as-is rather than escaped, so it renders as rich text.
		self.assertEqual(format_value("<p>hello</p>", {"fieldtype": "Long Text"}), "<p>hello</p>")


class TestDokosSafeExecNamespace(FrappeTestCase):
	"""@dokos: server scripts must keep access to frappe.redirect_to_message in safe_exec.

	The exec namespace exposes ``frappe.redirect_to_message`` (``# @dokos``) so that
	server scripts can redirect with a message. The render/exec separation refactor
	(#39891) rebuilt ``exec_safe_globals`` from a fresh ``NamespaceDict`` literal and
	dropped the line. Server scripts calling ``frappe.redirect_to_message(...)`` then
	raise ``AttributeError`` on the restricted namespace. This guard fails if the
	exposure is dropped again.
	"""

	def test_redirect_to_message_exposed_in_exec_namespace(self):
		from frappe.utils.safe_exec import exec_safe_globals

		safe_globals = exec_safe_globals()
		self.assertIn(
			"redirect_to_message",
			safe_globals.frappe,
			"@dokos: frappe.redirect_to_message must stay exposed to server scripts (exec_safe_globals).",
		)
		self.assertIs(safe_globals.frappe.redirect_to_message, frappe.redirect_to_message)


class TestDokosSafeExecRecursionFlag(FrappeTestCase):
	"""@dokos: in_safe_exec is a boolean guard whose lifetime spans nested server scripts.

	``safe_exec_flags()`` (``# @dokos``, feat 630dafc4ff "Prevent recursive calls") tracks
	nesting depth with a separate ``safe_exec_stack`` list and keeps
	``frappe.flags.in_safe_exec`` *truthy* for the entire duration of any recursive
	safe_exec, only clearing it once the whole chain unwinds. Consumers (``handler.py``,
	``query_builder/utils.py``) read the flag as a plain boolean. The "More assertions"
	port (PR #40554) rewrote the exit path to decrement ``in_safe_exec`` like a counter
	(``-= 1``) while entry still set it to ``True``: the inner exit turned the flag falsy
	while still inside the outer exec (leaking untrusted-code context to consumers), and the
	outer exit drove it negative (``AssertionError``). This guard fails if the counter model
	is reintroduced.
	"""

	def setUp(self):
		self._saved = (frappe.flags.get("in_safe_exec"), frappe.flags.get("safe_exec_stack"))
		frappe.flags.in_safe_exec = False
		frappe.flags.safe_exec_stack = None

	def tearDown(self):
		frappe.flags.in_safe_exec, frappe.flags.safe_exec_stack = self._saved

	def test_flag_stays_truthy_across_nested_exec_and_clears_after(self):
		from frappe.utils.safe_exec import safe_exec_flags

		with safe_exec_flags("outer"):
			self.assertTrue(frappe.flags.in_safe_exec)
			with safe_exec_flags("inner"):
				self.assertTrue(frappe.flags.in_safe_exec)

			# Back inside the outer exec after the inner one unwound: the flag MUST still be
			# truthy. This is exactly what the counter rewrite broke — the inner exit made it
			# 0 (falsy) and the outer exit would then go negative.
			self.assertTrue(
				frappe.flags.in_safe_exec,
				"@dokos: in_safe_exec must stay truthy until the outermost safe_exec unwinds.",
			)

		# Whole nested chain unwound -> the boolean guard clears.
		self.assertFalse(
			frappe.flags.in_safe_exec,
			"@dokos: in_safe_exec must be cleared once the safe_exec_stack is empty.",
		)


class TestDokosSubmitLifecycle(FrappeTestCase):
	"""@dokos: submit must record submission metadata.

	``Document.add_submitted_record`` (origin a6fe991ba7) writes ``_submitted`` /
	``_submitted_by`` on submit. It is invoked from ``_save`` on submit. The render/exec
	separation branch (#39891) deleted the method body but left the call site, so every
	submit of a submittable doctype raised ``AttributeError``. This guard fails if the
	method is dropped again.
	"""

	def test_submit_lifecycle_methods_exist(self):
		from frappe.model.document import Document

		self.assertTrue(
			hasattr(Document, "add_submitted_record"),
			"@dokos: Document.add_submitted_record() was dropped — submit will crash "
			"(call site in _save remains).",
		)

	def test_add_submitted_record_is_noop_for_non_submittable(self):
		# A non-submittable doc must pass through without raising — proving the method
		# exists and guards on is_submittable rather than crashing the call site.
		doc = frappe.new_doc("ToDo")
		doc.description = "guard"
		doc.add_submitted_record()


class TestDokosBootFCFeaturesDisabled(FrappeTestCase):
	"""@dokos: get_bootinfo() must keep the Frappe Cloud / marketplace lines disabled.

	``subscription_conf`` / ``marketplace_apps`` / ``is_fc_site`` are Frappe Cloud and
	marketplace features absent from Dodock, so the fork comments out their three
	``bootinfo.*`` assignments (``# @dokos``) *and* the ``is_fc_site`` import at the top of
	frappe/boot.py. The custom-permission-types port (#40251) only meant to add
	``bootinfo.doctype_ptype_map = get_doctype_ptype_map()`` but re-enabled all three FC
	lines while their import stayed commented out — ``bootinfo.is_fc_site = is_fc_site()``
	then raises ``NameError`` on *every* desk boot. This guard fails if any of the three is
	re-enabled.
	"""

	def test_fc_lines_stay_commented_in_get_bootinfo(self):
		import inspect

		import frappe.boot

		source = inspect.getsource(frappe.boot.get_bootinfo)
		for name in ("subscription_conf", "marketplace_apps", "is_fc_site"):
			active = [
				line.strip() for line in source.splitlines() if line.strip().startswith(f"bootinfo.{name}")
			]
			self.assertEqual(
				active,
				[],
				f"@dokos: bootinfo.{name} must stay disabled in get_bootinfo() — it is a "
				f"Frappe Cloud / marketplace feature absent from Dodock (re-enabling is_fc_site "
				f"NameErrors on every desk boot).",
			)

	def test_is_fc_site_not_in_boot_namespace(self):
		# The `is_fc_site` import stays commented out (# @dokos), so the name is absent from
		# the boot module — proof that re-enabling `bootinfo.is_fc_site = is_fc_site()` would
		# crash get_bootinfo() with NameError.
		import frappe.boot

		for name in ("is_fc_site", "current_site_info"):
			self.assertFalse(
				hasattr(frappe.boot, name),
				f"@dokos: {name} must not be imported into frappe.boot — the frappecloud_billing "
				"import is intentionally commented out; a re-enabled call site would NameError "
				"on desk boot.",
			)

	def test_no_fc_name_is_referenced_from_live_code(self):
		"""Neither FC name may appear on a *live* line of get_bootinfo(), in any shape.

		The assignment-prefix check above only sees ``bootinfo.<name> = ...``. The desktop-icons
		branch (ft-pr-41218) re-enabled the pair four lines below the ``# @dokos`` comment that
		warns against exactly that, but as ``if bootinfo.is_fc_site:`` /
		``bootinfo.site_info = current_site_info()`` — neither of which starts with a guarded
		prefix, so the guard stayed green while ``current_site_info`` sat undefined in the
		module. Match the names themselves instead of the statement shape.
		"""
		import inspect

		import frappe.boot

		source = inspect.getsource(frappe.boot.get_bootinfo)
		for name in ("is_fc_site", "current_site_info", "subscription_conf", "marketplace_apps"):
			live = [
				line.strip()
				for line in source.splitlines()
				if name in line and not line.strip().startswith("#")
			]
			self.assertEqual(
				live,
				[],
				f"@dokos: {name} is a Frappe Cloud feature absent from Dodock — its import is "
				f"commented out at the top of frappe/boot.py, so any live reference to it in "
				f"get_bootinfo() is a NameError waiting on the first truthy branch. Keep the "
				f"FC lines commented when porting upstream boot.py changes.",
			)


class TestDokosBootGoogleMapsEnabled(FrappeTestCase):
	"""@dokos: get_bootinfo() must send ``is_google_maps_enabled``.

	address.js, geolocation.js and map_view.js read ``frappe.boot.is_google_maps_enabled`` to
	turn on the Google Maps integration. Upstream has no such key, and the line sits in the
	hunk where upstream keeps adding boot keys, so ports drop it: #40472, #41293 and #44677
	(which added ``is_v2_site`` in its place). Nothing fails when it goes; the maps just stop.
	It must be a bool: ``Google Settings.api_key`` is a Data field, so ``enable and api_key``
	would send the raw key to the browser.
	"""

	def test_bootinfo_carries_google_maps_flag(self):
		from frappe.boot import get_bootinfo

		frappe.db.set_single_value("Google Settings", {"enable": 1, "api_key": "guard-key"})
		self.addCleanup(frappe.db.rollback)

		# a bool, not the key: the boot payload goes to every desk user
		self.assertIs(get_bootinfo().get("is_google_maps_enabled"), True)


def app_screen_permission_with_app_info(app_info):
	"""Guard fixture: an ``add_to_apps_screen`` callback that takes the optional app_info arg."""
	return app_info.get("name") == "guard-app"


def app_screen_permission_no_args():
	"""Guard fixture: the upstream zero-argument callback shape."""
	return True


def app_screen_permission_with_optional_user(user=None):
	"""Guard fixture: a callback whose optional first argument is not app_info (Insights shape)."""
	return user is None


def app_screen_permission_raises():
	"""Guard fixture: a third-party callback that blows up."""
	raise ValueError("third-party app screen callback blew up")


class TestDokosAppScreenPermissionCallback(FrappeTestCase):
	"""@dokos: ``add_to_apps_screen`` ``has_permission`` callbacks go through _has_app_screen_permission().

	Upstream calls ``frappe.get_attr(has_permission)()`` directly, which breaks the fork twice
	over: a callback that expects ``app_info`` (dokos passes it for granular per-entry checks)
	raises TypeError, and *any* exception inside a third-party callback aborts the whole desk
	boot instead of just hiding that one app. ``_has_app_screen_permission()`` passes app_info
	only when the signature accepts it and treats a failure as "no permission" for that app.

	The nav rework first orphaned the helper (call site reverted to the upstream one-liner) and
	the workspace-rail port (#40829) then deleted it outright. This guard fails on either.
	"""

	def test_callback_receives_app_info_when_its_signature_accepts_one(self):
		import frappe.boot

		path = f"{__name__}.app_screen_permission_with_app_info"
		self.assertTrue(frappe.boot._has_app_screen_permission(path, {"name": "guard-app"}))
		self.assertFalse(frappe.boot._has_app_screen_permission(path, {"name": "other-app"}))

	def test_zero_argument_callback_still_supported(self):
		import frappe.boot

		# The upstream callback shape must keep working — app_info is passed only when accepted.
		path = f"{__name__}.app_screen_permission_no_args"
		self.assertTrue(frappe.boot._has_app_screen_permission(path, {"name": "guard-app"}))

	def test_optional_argument_with_another_name_keeps_its_default(self):
		import frappe.boot

		# check_app_permission(user=None) in Insights got app_info as `user` and the app was hidden.
		path = f"{__name__}.app_screen_permission_with_optional_user"
		self.assertTrue(frappe.boot._has_app_screen_permission(path, {"name": "guard-app"}))

	def test_broken_callback_denies_the_app_instead_of_aborting_boot(self):
		import frappe.boot

		path = f"{__name__}.app_screen_permission_raises"
		self.assertFalse(
			frappe.boot._has_app_screen_permission(path, {"name": "guard-app"}),
			"@dokos: a raising has_permission callback must be logged and treated as 'no permission' "
			"for that app only — never propagate and take the desk boot down with it.",
		)


class TestDokosAppDataRowIntegrity(FrappeTestCase):
	"""get_app_data() builds each app row as a single ``dict(...)`` carrying the fork's keys.

	The fork's row is wider than upstream's: ``on_apps_screen`` (dock-hook aware),
	``sequence_id``, a translated ``app_title`` and, historically, ``display`` — none of which
	upstream had. Upstream kept editing the tail of that literal (``app_logo_url`` / ``modules``
	/ ``workspaces``), so every port landed a conflict right where the fork's extra keys sit.

	ft-pr-41266 (upstream #41266, "show modules as fallback for dock") resolved that conflict
	by keeping the fork's ``dict(...)`` **and** appending upstream's tail after it, outside the
	call: ``app_data.append(dict(...) or ... or "", app_logo_url=..., modules=..., workspaces=...)``.
	That parses, so nothing flagged it — and raises ``TypeError: list.append() takes no keyword
	arguments`` on the first app of every desk boot (and of ``mount_workspace``), while the
	change it was porting never reached the row at all.

	ft-pr-41636 (the module-sidebar rework) retired ``modules``/``workspaces``/``display``
	outright, replacing all three with one ``dock`` list — a deliberate architecture change, not
	a drop, so this guard now checks for ``dock`` instead. What it still must not regress on:
	each row assembled as one literal ``dict()`` (the same ``TypeError`` risk applies to any
	future upstream edit of this literal's tail), and every ``add_to_apps_screen`` entry an app
	registers getting its own row rather than being collapsed to the last one iterated.
	"""

	def test_get_app_data_returns_rows_carrying_the_fork_keys(self):
		from frappe.boot import get_app_data

		app_data = get_app_data()

		self.assertIsInstance(app_data, list)
		self.assertTrue(app_data, "get_app_data() must emit a row for every installed app.")

		for row in app_data:
			self.assertIsInstance(
				row,
				dict,
				"@dokos: each app row must be the dict() literal itself — a botched port that "
				"leaves part of it as arguments to list.append() raises TypeError on boot.",
			)
			for key in (
				"on_apps_screen",  # @dokos
				"sequence_id",  # @dokos
				"app_name",
				"app_title",
				"app_route",
				"app_logo_url",
				"dock",
			):
				self.assertIn(
					key,
					row,
					f"@dokos: app row for {row.get('app_name')!r} lost the {key!r} key — the "
					"fork's desktop/dock read it, and an upstream port editing the tail of the "
					"dict() literal is what drops it.",
				)

	def test_multiple_add_to_apps_screen_entries_each_get_their_own_row(self):
		"""@dokos: an app registering several ``add_to_apps_screen`` entries gets one row each.

		Upstream only ever reads ``apps[0]``. The fork iterates every entry so a permission-gated
		companion entry (denied -> its own placeholder row) doesn't also swallow a sibling entry
		that *is* permitted. ft-pr-41636 dedented the "allowed" branch one level, out of the
		``for app_info in apps or [{}]:`` loop, so it ran once after the loop instead of once per
		entry — collapsing N registered entries down to a single row built from whichever
		``app_info`` the loop happened to end on.
		"""
		from unittest.mock import patch

		from frappe.boot import get_app_data

		entries = [
			{"name": "guard-app-one", "title": "Guard App One"},
			{"name": "guard-app-two", "title": "Guard App Two"},
		]
		real_get_hooks = frappe.get_hooks

		def fake_get_hooks(hook, **kwargs):
			if hook == "add_to_apps_screen" and kwargs.get("app_name") == "frappe":
				return entries
			return real_get_hooks(hook, **kwargs)

		with patch.object(frappe, "get_hooks", side_effect=fake_get_hooks):
			app_data = get_app_data()

		names = {row["app_name"] for row in app_data if row["app_name"] in {"guard-app-one", "guard-app-two"}}
		self.assertEqual(
			names,
			{"guard-app-one", "guard-app-two"},
			"@dokos: an app may register several add_to_apps_screen entries — each must reach "
			"app_data as its own row, not collapse onto the last one iterated.",
		)


def _sidebar_item(**kwargs):
	"""A sparse ``Sidebar Item``-shaped row — the sidebar module only reads attributes."""
	return frappe._dict(kwargs)


def _resolve(shell, rows, user=None):
	"""Resolve a fabricated shell through the real `resolve_sidebar`, without touching the DB.

	Mirrors what `SidebarContext.for_modules` assembles, but with `bases` supplied directly so
	the guard doesn't need a real `Sidebar` document on disk.
	"""
	from frappe.desk.doctype.sidebar.sidebar import SidebarContext, resolve_sidebar

	user = user or frappe.session.user
	context = SidebarContext(
		user=user,
		bases={
			shell: frappe._dict(name=shell, module=shell, title=shell, app=None, header_icon=None, rows=rows)
		},
		perm_ctx=frappe.new_doc("Workspace"),
	)
	return resolve_sidebar(shell, user, context=context)


class TestDokosSidebarEntryVisibility(FrappeTestCase):
	"""@dokos: a sidebar is emitted only when a real *link* survives the permission filter.

	``resolve_sidebar()`` (the ft-pr-41636 successor to ``boot.add_sidebar_entry()``) gates on
	``not any(row.get("type") != "Section Break" for row in filtered)`` — decoration alone
	doesn't earn a sidebar (origin b3c431c113, "don't fail the session boot on link-less sidebar
	items"). A ``Section Break`` carries no link and is never permission-checked, so it must not
	keep a sidebar alive on its own.
	"""

	def test_decoration_only_sidebar_is_not_emitted(self):
		resolved = _resolve(
			"Guard Sidebar",
			[
				_sidebar_item(label="Break", type="Section Break"),
				_sidebar_item(label="Other Break", type="Section Break"),
			],
		)
		self.assertIsNone(
			resolved,
			"@dokos: a sidebar carrying only Section Break rows must not be emitted — decoration "
			"alone doesn't earn a sidebar, and the Desktop Icon grid reads this as its permission "
			"source.",
		)

	def test_sidebar_with_an_allowed_link_is_emitted(self):
		resolved = _resolve(
			"Guard Sidebar",
			[
				_sidebar_item(label="Break", type="Section Break"),
				_sidebar_item(label="ToDo", type="Link", link_type="DocType", link_to="ToDo"),
			],
		)
		self.assertIsNotNone(resolved)
		self.assertEqual(len(resolved.items), 2)


class TestDokosSidebarItemTypeNormalization(FrappeTestCase):
	"""The v16->v16 sidebar conversion must keep degrading the item types it cannot store.

	``normalize_sidebar_item_type()`` (frappe/desk/utils.py, origin b3c431c113) degrades a
	``type`` the ``Sidebar Item`` doctype does not offer as a Select option — ``Sidebar Item
	Group`` survived on the legacy ``Workspace Sidebar Item`` doctype, and a stray ``Card Break``
	could always show up copy-pasted from a workspace's ``links`` table — to ``Section Break``,
	because both the client's renderer and the doctype's own Select validation raise on a type
	they don't have.

	ft-pr-41636 moved every reader of a legacy row onto ``merge_items()`` (`sidebar.py`) without
	porting the normalization call across, so ``bench migrate``'s one-time ``convert_sidebars``
	patch (and the equivalent app-fixture conversion) fails outright the first time it meets a
	site with such a row on disk — not a display glitch, a broken migration.

	ft-pr-43813 made ``Spacer`` a real option with a renderer of its own. It used to degrade as
	well, which turned every converted spacer into a visible "Spacer 1 <hash>" header; it now
	passes through, and the allowed set is pinned to the Select so the two cannot drift again.
	"""

	def test_legacy_item_type_is_degraded_to_section_break(self):
		from frappe.desk.doctype.sidebar.sidebar import merge_items

		primary = frappe._dict(
			rows=[
				_sidebar_item(label="Spacer 1", type="Spacer"),
				# Reaching this row at all proves the normalization call is still wired in.
				_sidebar_item(label="Legacy Group", type="Sidebar Item Group"),
				_sidebar_item(label="Stray Card", type="Card Break"),
				_sidebar_item(label="ToDo", type="Link", link_type="DocType", link_to="ToDo"),
			]
		)

		merged = merge_items(primary, [])

		types = [row["type"] for row in merged]
		self.assertEqual(
			types,
			["Spacer", "Section Break", "Section Break", "Link"],
			"@dokos: merge_items() must route a source row's type through "
			"normalize_sidebar_item_type() — a type the Sidebar Item doctype doesn't offer as a "
			"Select option fails validation on the very first convert_sidebars write, breaking "
			"bench migrate for any site still carrying one — while a Spacer, which it does "
			"offer, must survive as a Spacer.",
		)

	def test_allowed_types_mirror_the_sidebar_item_select(self):
		from frappe.desk.utils import SIDEBAR_ITEM_TYPES

		options = frappe.get_meta("Sidebar Item").get_field("type").options.split("\n")
		self.assertEqual(
			SIDEBAR_ITEM_TYPES,
			frozenset(options),
			"@dokos: SIDEBAR_ITEM_TYPES must mirror Sidebar Item.type's options. A port that adds "
			"an option without adding it here gets it silently degraded to Section Break by "
			"merge_items(); one that removes an option lets it through to a failing write.",
		)


class TestDokosLinklessSidebarItemIsDenied(FrappeTestCase):
	"""@dokos: ``is_item_allowed()`` must deny, not raise, on an item with no link type.

	Origin b3c431c113 added ``if not item_type: return False`` so a link-less sidebar row
	(a spacer, a section break, a half-filled customization) could never fail the session
	boot. ft-pr-43185 (the Private shell) hoisted ``item_type = item_type.lower()`` to the top
	of the function, ahead of the Administrator early return, and dropped the untagged check
	with it (Mode B): ``None.lower()`` -> ``AttributeError`` for *every* user, Administrator
	included, where it used to be unreachable for Administrator altogether.
	"""

	def test_item_without_link_type_is_denied(self):
		from frappe.desk.utils import is_item_allowed

		ctx = frappe._dict(allowed_workspaces=["Home"])
		for user in ("Administrator", "Guest"):
			for item_type in (None, ""):
				with self.subTest(user=user, item_type=item_type):
					frappe.set_user(user)
					try:
						self.assertFalse(is_item_allowed("Home", item_type, ctx))
					finally:
						frappe.set_user("Administrator")


class TestDokosSidebarItemDocView(FrappeTestCase):
	"""@dokos: `doc_view` must round-trip from a `Sidebar Item` row to the boot payload.

	`doc_view` drives which DocType view (Calendar, Planning, Kanban...) opens when the sidebar
	link is clicked. ft-pr-41636 introduced the `Sidebar Item` doctype (replacing `Workspace
	Sidebar Item`) without the field, and `filter_sidebar_items()` without reading or forwarding
	it, while `sidebar_item.js` kept reading `item.doc_view` client-side — silently losing the
	view choice for every DocType link, and with it the fork's Planning-view sidebar shortcuts
	(see the ListViewSelect fork surface hotspot).
	"""

	def test_filter_sidebar_items_propagates_doc_view(self):
		from frappe.desk.doctype.sidebar.sidebar import filter_sidebar_items

		items = [
			_sidebar_item(
				type="Link", label="Calendar", link_type="DocType", link_to="ToDo", doc_view="Calendar"
			),
		]

		filtered = filter_sidebar_items(items, frappe.new_doc("Workspace"), check_permission=False)

		self.assertEqual(len(filtered), 1)
		self.assertEqual(
			filtered[0].get("doc_view"),
			"Calendar",
			"@dokos: filter_sidebar_items() must forward doc_view onto the boot entry — dropping "
			"it silently loses the DocType view (Calendar/Planning/Kanban...) the sidebar link "
			"was authored to open.",
		)

	def test_doc_view_in_field_order(self):
		# ft-pr-43050 added `route` after `link_to` and resolved the field_order conflict by
		# replacing `doc_view` instead of keeping both. The field definition survived, so the
		# round-trip test above still passed while the View select moved to the end of the form.
		path = Path(frappe.get_app_path("frappe")) / "desk/doctype/sidebar_item/sidebar_item.json"
		field_order = json.loads(path.read_text(encoding="utf-8"))["field_order"]
		self.assertIn(
			"doc_view",
			field_order,
			"@dokos: 'doc_view' must stay in Sidebar Item field_order, beside `link_to` — a port "
			"that adds a field there tends to replace it rather than keep both.",
		)
		self.assertEqual(
			field_order[field_order.index("link_to") + 1],
			"doc_view",
			"@dokos: 'doc_view' belongs right after `link_to`, where the sidebar editor shows it.",
		)

	def test_an_added_link_keeps_its_view_through_a_save(self):
		# ft-pr-48631 moved ADDED_ITEM_FIELDS to arrangement.py without `doc_view`. `item_key`
		# includes it, so the added item no longer matched its own row and the save failed.
		from frappe.desk.doctype.custom_sidebar.arrangement import reduce_arrangement, resolve_rows

		views = [
			{
				"type": "Link",
				"label": view,
				"link_type": "DocType",
				"link_to": "ToDo",
				"doc_view": view,
				"added": 1,
			}
			for view in ("Planning", "Calendar")
		]

		stored = [frappe._dict(row) for row in reduce_arrangement([], {}, views)]
		resolved, _hidden = resolve_rows([], [stored])

		self.assertEqual([row.doc_view for row in stored], ["Planning", "Calendar"])
		self.assertEqual([item["doc_view"] for item in resolved], ["Planning", "Calendar"])

	def test_item_key_ends_with_the_view_whatever_shape_the_row_has(self):
		# ft-pr-48639 rewrote `item_key` against upstream's LINKED_IDENTITY_FIELDS, which ends with
		# `route`. With `doc_view` last, the unpacking put `route` in the columns and changed the
		# identity of every linked item, so no stored customization matched its item any more.
		from frappe.desk.doctype.sidebar.sidebar import item_key

		old_shape = {"type": "Link", "link_type": "DocType", "link_to": "ToDo"}
		new_shape = {"item_type": "DocType", "link_doctype": "DocType", "link_to": "ToDo"}
		for row in (old_shape, new_shape):
			with self.subTest(row=row):
				self.assertEqual(item_key(row), "Link|DocType|ToDo||")
				self.assertEqual(item_key({**row, "route": "a"}), "Link|DocType|ToDo|||a")
				self.assertEqual(item_key({**row, "doc_view": "Planning"}), "Link|DocType|ToDo|||Planning")

	def test_two_views_of_one_doctype_are_not_a_duplicate(self):
		# ft-pr-48701 refuses a layer save with two rows for one item. Two views of one DocType are
		# two items, whatever shape the editor sends them in.
		from frappe.desk.doctype.custom_sidebar.arrangement import as_sent
		from frappe.desk.doctype.custom_sidebar.custom_sidebar import refuse_duplicate_items

		old_shape = {"type": "Link", "link_type": "DocType", "link_to": "ToDo", "added": 1}
		new_shape = {"item_type": "DocType", "link_doctype": "DocType", "link_to": "ToDo", "added": 1}
		for row in (old_shape, new_shape):
			with self.subTest(row=row):
				planning, calendar = (
					as_sent({**row, "label": view, "doc_view": view}) for view in ("Planning", "Calendar")
				)
				refuse_duplicate_items([planning, calendar], [])
				with self.assertRaises(frappe.ValidationError):
					refuse_duplicate_items([planning, planning], [])

	def test_a_blank_view_reads_as_no_view(self):
		# A layer row stored with a null view is saved with "", and must give the same boot entry.
		from frappe.desk.doctype.custom_sidebar.arrangement import shape_added_item

		row = {"type": "Link", "label": "My ToDos", "link_type": "DocType", "link_to": "ToDo", "added": 1}
		for view in ({}, {"doc_view": None}, {"doc_view": ""}):
			with self.subTest(view=view):
				self.assertIsNone(shape_added_item(frappe._dict(row, **view))["doc_view"])

	def test_doc_view_is_shown_by_item_type(self):
		# ft-pr-48639 hid `type` and `link_type`, and fills them only on save. A condition on them
		# shows View for every new row, whatever its item type.
		path = Path(frappe.get_app_path("frappe")) / "desk/doctype/sidebar_item/sidebar_item.json"
		fields = {
			field["fieldname"]: field for field in json.loads(path.read_text(encoding="utf-8"))["fields"]
		}
		self.assertEqual(fields["doc_view"]["depends_on"], 'eval: doc.item_type == "DocType"')

	def test_item_type_conversion_reads_the_whole_identity(self):
		# The patch re-points layer rows from the old identity to the new one. Both must be computed
		# with `doc_view`, or a layer's reference to a Planning link is not found.
		from frappe.desk.doctype.sidebar.sidebar import LINKED_IDENTITY_FIELDS
		from frappe.patches.v16_0.convert_sidebar_item_types import ROW_FIELDS

		self.assertLessEqual(set(LINKED_IDENTITY_FIELDS), set(ROW_FIELDS))


class TestDokosDesktopNotificationImport(FrappeTestCase):
	"""@dokos: desktop.py's item counts need `get_notification_for_doctype` in scope.

	ft-pr-41636 dropped ``from frappe.desk.notifications import get_notification_for_doctype``
	while leaving the call site (``item["open_count"] = get_notification_for_doctype(name)``,
	`get_desktop_icon_urls`/similar) — Mode A, ``NameError`` the first time a desktop icon's
	notification count is computed.
	"""

	def test_get_notification_for_doctype_is_importable_in_desktop_module(self):
		import frappe.desk.desktop
		from frappe.desk.notifications import get_notification_for_doctype

		self.assertIs(
			getattr(frappe.desk.desktop, "get_notification_for_doctype", None),
			get_notification_for_doctype,
			"@dokos: frappe.desk.desktop must import get_notification_for_doctype — its item-count "
			'call site (`item["open_count"] = get_notification_for_doctype(name)`) raises '
			"NameError without it.",
		)


class TestDokosDesktopIconSeeding(FrappeTestCase):
	"""@dokos: seeding the icon grid gives each app one App icon, with its workspaces under it.

	The seeding fixes went to v5 only and develop never had them, so a site switching to the grid
	got two App icons for frappe ("Dodock" and the shipped "Administration") and every frappe
	workspace icon hidden. Four pieces have to hold together: shipped icons are imported before
	the generated ones, an app that ships an App icon gets no generated one (`ships_app_icon`), a
	workspace icon finds its App icon by `app` (`get_app_desktop_icon`), and a `/desk` link is a
	desk link (`is_desk_link`).
	"""

	def test_seeding_parents_frappes_workspaces_to_its_shipped_app_icon(self):
		from frappe.desk.doctype.desktop_settings.desktop_settings import seed_desktop_icons

		frappe.db.savepoint("dokos_desktop_icon_seeding")
		try:
			with patch.object(frappe.local.db, "commit"):
				frappe.db.delete("Desktop Icon")
				frappe.db.set_single_value("Desktop Settings", "desktop_page", "Desktop Icons")
				frappe.clear_cache()

				seed_desktop_icons()

				self.assertEqual(
					frappe.get_all(
						"Desktop Icon", filters={"icon_type": "App", "app": "frappe"}, pluck="name"
					),
					["Administration"],
					"@dokos: frappe must have only the App icon it ships (ships_app_icon).",
				)
				workspace_icons = frappe.get_all(
					"Desktop Icon",
					filters={"icon_type": "Link", "app": "frappe"},
					fields=["name", "parent_icon", "hidden"],
				)
				self.assertTrue(workspace_icons, "sanity: frappe's public workspaces were seeded")
				self.assertEqual(
					{(icon.parent_icon, icon.hidden) for icon in workspace_icons},
					{("Administration", 0)},
					"@dokos: frappe's workspace icons must sit, visible, under its shipped App icon "
					"(seed order, get_app_desktop_icon, is_desk_link).",
				)
		finally:
			frappe.db.rollback(save_point="dokos_desktop_icon_seeding")
			frappe.clear_cache()


class TestDokosDesktopPageDefaultsToApps(FrappeTestCase):
	"""@dokos: /app/desktop stays on the Apps screen unless a system manager switches it.

	Upstream frappe v16 shipped the Desktop Icon grid, so the apps screen is the newcomer
	there and a port naturally carries a migration that moves existing sites onto
	`Desktop Icons` to preserve what they had. Dodock never had that grid — the Desktop Icon
	controller was a types-only stub, there was no `desktop_icons.bundle.js`, and the boot
	never populated `bootinfo.desktop_icons` — so every dokos site has always been on the
	Apps screen (`add_to_apps_screen` / `sequence_id` / `app_landing_route` / the workspace
	dock).

	ft-pr-41218 carried exactly such a patch (`keep_existing_sites_on_desktop_icons`), whose
	docstring reasons from upstream's starting point: "Existing sites had the desktop icon
	grid". On a dokos site it does the opposite of what it says — `bench migrate` moved the
	navigation out from under every customer. The patch was dropped; this guard fails if one
	comes back.
	"""

	def test_unset_desktop_page_resolves_to_apps(self):
		from frappe.desk.doctype.desktop_settings.desktop_settings import APPS, get_desktop_page

		frappe.db.set_single_value("Desktop Settings", "desktop_page", "")
		frappe.clear_document_cache("Desktop Settings")
		self.assertEqual(
			get_desktop_page(),
			APPS,
			"@dokos: a site that never chose a desktop page must land on the Apps screen.",
		)

	def test_unmigrated_site_falls_back_to_apps(self):
		"""The pre-migrate short-circuit must fall back to Apps, not to the icon grid.

		ft-pr-41409 hardened the boot path: `get_desktop_page()` returns early when the
		doctype doesn't know the `desktop_page` field yet (code pulled, `bench migrate` not
		run), instead of letting `get_single_value` take session boot down. That early
		return is a *second* place the dokos default lives, and the test above can't see it
		— on a migrated test site the field exists, so the short-circuit never fires.
		"""
		from unittest.mock import patch

		from frappe.desk.doctype.desktop_settings.desktop_settings import (
			APPS,
			DESKTOP_ICONS,
			get_desktop_page,
		)

		# The value the short-circuit must *not* reach — proves the fallback is the dokos
		# default rather than whatever happens to sit in the Singles table.
		frappe.db.set_single_value("Desktop Settings", "desktop_page", DESKTOP_ICONS)
		frappe.clear_document_cache("Desktop Settings")

		class UnmigratedMeta:
			"""The real meta, minus any knowledge of `desktop_page`."""

			def __init__(self, meta):
				self._meta = meta

			def __getattr__(self, name):
				return getattr(self._meta, name)

			def has_field(self, fieldname):
				return fieldname != "desktop_page" and self._meta.has_field(fieldname)

			def get_field(self, fieldname):
				return None if fieldname == "desktop_page" else self._meta.get_field(fieldname)

		# Only "Desktop Settings" pretends to be un-migrated; every other meta lookup stays real.
		# Without the short-circuit this reproduces the actual boot failure: `get_single_value`
		# reaches a field the doctype doesn't know and throws instead of returning a page.
		real_get_meta = frappe.get_meta

		def get_meta(doctype, *args, **kwargs):
			meta = real_get_meta(doctype, *args, **kwargs)
			return UnmigratedMeta(meta) if doctype == "Desktop Settings" else meta

		with patch.object(frappe, "get_meta", side_effect=get_meta):
			self.assertEqual(
				get_desktop_page(),
				APPS,
				"@dokos: a site that has pulled the code but not migrated must land on the "
				"Apps screen — the same default a migrated dokos site gets.",
			)

	def test_no_patch_forces_the_desktop_icons_grid(self):
		from pathlib import Path

		from frappe.desk.doctype.desktop_settings.desktop_settings import DESKTOP_ICONS

		patches_dir = Path(frappe.get_app_path("frappe")) / "patches"
		offenders = [
			str(path.relative_to(patches_dir))
			for path in patches_dir.rglob("*.py")
			if "desktop_page" in path.read_text(encoding="utf-8")
		]
		self.assertEqual(
			offenders,
			[],
			f"@dokos: no migration may write Desktop Settings.desktop_page — moving an existing "
			f"site to {DESKTOP_ICONS!r} changes its navigation on migrate rather than preserving "
			f"it (dokos sites have always been on the Apps screen). Switching is an explicit "
			f"choice made from Desktop Settings. Offending patch(es): {offenders}.",
		)


class TestDokosOutOfRangeIntSerialization(FrappeTestCase):
	"""@dokos: orjson_dumps() must serialize integers outside orjson's 64-bit range.

	orjson refuses ints outside ``[-2^63, 2^64-1]`` and — unlike every other unsupported
	type — does *not* route them through ``default``, so upstream simply lets the
	``TypeError`` escape and reports it to the user. Dodock's ``orjson_dumps`` (fix
	5ddb0451b0) catches that one ``TypeError`` and falls back to the stdlib ``json``
	module, which emits arbitrary-precision ints as JSON numbers.

	This has been clobbered once already: the QUERY-method port (ft-pr-41135) reverted
	``frappe.tests.test_api.test_unserializable_response`` to upstream's ``2**70``
	fixture, which under Dodock serializes fine and therefore never reaches the
	``report_error`` path the test asserts on (Mode B — the fixture compiles, the
	assertion on "is not JSON serializable" just stops holding). The fixture was restored
	to a genuinely unserializable ``object()``; this guard pins the *reason* it has to be.
	"""

	def test_out_of_range_int_serializes_via_stdlib_fallback(self):
		import json

		from frappe.utils.data import orjson_dumps

		# Above orjson's uint64 ceiling: raises TypeError without the @dokos fallback.
		self.assertEqual(json.loads(orjson_dumps({"value": 2**70}))["value"], 2**70)
		# Below orjson's int64 floor.
		self.assertEqual(json.loads(orjson_dumps({"value": -(2**70)}))["value"], -(2**70))

	def test_genuinely_unserializable_value_still_raises(self):
		from frappe.utils.data import orjson_dumps

		# The fallback must stay scoped to the 64-bit-range TypeError: anything else
		# (e.g. a bare object) must keep raising, which is what test_api's
		# test_unserializable_response fixture relies on.
		with self.assertRaises(TypeError):
			orjson_dumps({"value": object()})


class TestDokosSystemSettingsDuringBootstrap(FrappeTestCase):
	"""@dokos: get_system_settings() must not touch the database while it is bootstrapped.

	``bootstrap_database()`` calls ``frappe.connect()`` on a database that has just been
	created and is still empty (frappe/database/mariadb/setup_db.py). ``Database.connect()``
	unconditionally aligns the session clock with ``get_system_timezone()``, which reads
	System Settings and therefore loads the doctype controller — a ``SELECT ... FROM
	tabDocType`` against a schema that does not exist yet.

	Upstream only guards ``DoesNotExistError`` ("possible during new install"); a missing
	*table* is a ``ProgrammingError``, which ``Database.sql()`` reports with a full
	``traceback.print_stack()`` under ``developer_mode`` before re-raising. ``connect()``
	swallows it, so a perfectly healthy ``bench new-site`` prints a stack trace and leaves
	the bootstrap connection on the server's default timezone.

	The dodock guard skips the lookup for the ``frappe.flags.in_install_db`` window
	(installer.py raises it around ``bootstrap_database()`` and clears it after), letting
	callers fall back to their own defaults. Drop it and site creation gets noisy again.
	"""

	def test_lookup_is_skipped_while_bootstrapping(self):
		from frappe.utils.data import get_system_timezone

		frappe.flags.in_install_db = True
		try:
			# Without the @dokos guard this queries tabDocType, which the bootstrapping
			# database does not have yet.
			self.assertIsNone(frappe.get_system_settings("time_zone"))
			# get_system_timezone()'s own @dokos default takes over.
			self.assertEqual(get_system_timezone(), "UTC")
		finally:
			frappe.flags.in_install_db = False

	def test_lookup_still_works_outside_the_install_window(self):
		# The guard must stay scoped to bootstrap: a normal site reads the real value.
		self.assertIsNotNone(frappe.get_system_settings("time_zone"))


class TestDokosDocumentFollowThrowFeedback(FrappeTestCase):
	"""@dokos: the desk Follow menu item tells the user *why* following was refused.

	``_follow_document()`` carries four ``if throw:`` branches (all ``# @dokos``) that raise a
	toast instead of returning a bare ``False``: untrackable doctype, ``track_changes`` off,
	Administrator, and "document_follow_notify" disabled on the user. They are dead code unless
	something actually passes ``throw=True`` — and the only caller that ever does is the desk
	form menu, through the whitelisted ``update_follow`` endpoint.

	The #41368 port ("scope follow and unfollow endpoints to the session user") rewrote
	``follow_document``'s signature to drop its ``user`` parameter and dropped the ``throw``
	parameter with it (Mode A). Nothing broke at import time: the tagged branches stayed in
	``_follow_document`` but became unreachable, so clicking Follow on a doctype that cannot be
	followed silently did nothing.

	Upstream #41618 then deleted ``form/sidebar/document_follow.js``, which is where the restored
	``throw: true, // @dokos`` argument lived. That deletion is correct — the sidebar's
	``frappe.ui.form.DocumentFollow`` class was never instantiated, so its argument never fired
	and the tagged branches were unreachable anyway. The live Follow control is the form menu
	item added by ``toolbar.js`` ``add_follow()``, which goes through ``update_follow``; the flag
	is forwarded there instead, and this guard follows it.

	Guarded as a pair — the endpoint that forwards ``throw`` and the desk control that reaches
	it — because either one alone is vacuous.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.js_source = (Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/toolbar.js").read_text(
			encoding="utf-8"
		)

	def test_whitelisted_endpoint_accepts_throw(self):
		import inspect

		from frappe.desk.form.document_follow import follow_document

		params = inspect.signature(follow_document).parameters
		self.assertIn(
			"throw",
			params,
			"@dokos: the whitelisted follow_document() must keep its `throw` parameter — it is "
			"what activates the tagged user-feedback toasts in _follow_document().",
		)
		# Upstream #41368 intent: the endpoint must NOT let a caller pick the followed user.
		self.assertNotIn("user", params)

	def test_throw_surfaces_the_reason_for_an_untrackable_doctype(self):
		frappe.clear_messages()
		# "Comment" is in the never-followable list.
		self.assertFalse(follow_document("Comment", "does-not-matter", throw=True))
		self.assertTrue(
			frappe.local.message_log,
			"@dokos: following an untrackable doctype with throw=True must emit a toast "
			"explaining why, not fail silently.",
		)

	def test_without_throw_the_refusal_stays_silent(self):
		# The flag must stay opt-in: server-side callers (share, assign, like, on_insert)
		# must not spam a toast every time a doc happens to be unfollowable.
		frappe.clear_messages()
		self.assertFalse(follow_document("Comment", "does-not-matter"))
		self.assertFalse(frappe.local.message_log)

	def test_update_follow_forwards_throw_when_following(self):
		from frappe.desk.form.document_follow import update_follow

		frappe.clear_messages()
		self.assertFalse(update_follow("Comment", "does-not-matter", True))
		self.assertTrue(
			frappe.local.message_log,
			"@dokos: update_follow() — the endpoint behind the desk Follow menu item — must pass "
			"throw=True, otherwise the tagged feedback branches are unreachable and a refused "
			"follow just silently flips the menu label back.",
		)

	def test_form_menu_reaches_the_update_follow_endpoint(self):
		self.assertIsNotNone(
			re.search(r"add_follow\(\)\s*\{", self.js_source),
			"@dokos: toolbar.js must keep add_follow() — the form menu item is the only live "
			"Follow control since the dead sidebar widget was removed (#41618).",
		)
		self.assertIn(
			'"frappe.desk.form.document_follow.update_follow"',
			self.js_source,
			"@dokos: the form menu Follow action must go through update_follow, the endpoint that "
			"forwards throw=True to the tagged user-feedback branches.",
		)


class TestDokosDraftNameClientRename(FrappeTestCase):
	"""@dokos: `_draft_name` must drive the client-side rename of `name_after_submit` docs.

	Dodock's ``name_after_submit`` renames a document server-side inside ``db_insert``/
	``db_update`` (document.py, ``# @dokos``), so the save response carries the *new* name
	and no ``localname`` — the desk would otherwise keep the document filed under its stale
	draft key in ``locals`` and never fire the ``rename`` event. Origin 369f7d0034 wired the
	two halves together: ``BaseDocument.as_dict()`` ships ``_draft_name`` in the response and
	``frappe.model.sync()`` copies it onto ``d.localname`` so ``rename_after_save()`` runs.

	The print-format namespacing port (#39414) dropped the client half: upstream added an
	``if (d.doctype === "Print Format")`` branch at exactly the position the ``// @dokos``
	``_draft_name`` block occupied, and the port took the upstream hunk wholesale instead of
	adding alongside (Mode A — no marker survived, nothing references the field client-side
	any more, and the breakage only shows on submitting a ``name_after_submit`` doctype).
	Guarded as a pair so the producer and its only consumer cannot drift apart again.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.sync_js = (Path(frappe.get_app_path("frappe")) / "public/js/frappe/model/sync.js").read_text(
			encoding="utf-8"
		)

	def test_sync_promotes_draft_name_to_localname(self):
		self.assertRegex(
			self.sync_js,
			r"if \(d\._draft_name\) \{\s*\n\s*d\.localname = d\._draft_name;",
			"@dokos: frappe.model.sync() must copy `_draft_name` onto `localname` — it is the "
			"only signal that a `name_after_submit` doctype was renamed server-side on submit.",
		)

	def test_draft_name_promotion_runs_before_rename_after_save(self):
		draft = self.sync_js.index("d.localname = d._draft_name;")
		rename = self.sync_js.index("frappe.model.rename_after_save(d, i);")
		self.assertLess(
			draft,
			rename,
			"@dokos: the `_draft_name` block must stay *above* the `if (d.localname)` check — "
			"after it, `localname` is set too late and rename_after_save() never runs.",
		)

	def test_draft_name_is_shipped_to_the_client(self):
		doc = frappe.new_doc("ToDo", description="draft name guard")
		doc.name = "SUB-0001"
		doc._draft_name = "DRAFT-0001"
		self.assertEqual(
			doc.as_dict().get("_draft_name"),
			"DRAFT-0001",
			"@dokos: as_dict() must keep `_draft_name` among the private properties sent to "
			"the client, otherwise sync.js has nothing to rename from.",
		)


class TestDokosDashboardClearsSidebarBase(FrappeTestCase):
	"""Dashboard.clear_cache() must drop the computed sidebar base of its module.

	Since 17837121aab ("feat: compute a sidebar base for a module that has no document") a
	module without a ``Sidebar`` document gets its sidebar computed from what it contains —
	Dashboards included — and every content doctype overrides ``clear_cache`` to call
	``clear_computed_base_for(self)`` so a save or delete invalidates that cache. The island
	port ft-pr-41714 (upstream #41714) never touched ``dashboard.py`` upstream, yet its
	cherry-pick resolved the file to an older snapshot and silently deleted the override:
	a new or moved Dashboard then never shows up in its module's sidebar until the next
	``frappe.clear_cache()``. Same shape as the port-order resurrection pattern — no
	``@dokos`` marker, so only a behavioural guard sees it.
	"""

	def test_clear_cache_clears_the_computed_sidebar_base(self):
		from unittest.mock import patch

		doc = frappe.new_doc("Dashboard")
		doc.dashboard_name = doc.name = "Guard Sidebar Dashboard"
		doc.module = "Desk"

		with patch("frappe.desk.doctype.sidebar.sidebar.clear_computed_base_for") as clear:
			doc.clear_cache()

		clear.assert_called_once_with(doc)


class TestDokosDocumentGetTags(FrappeTestCase):
	"""@dokos: ``Document.get_tags()`` must not drop the first tag.

	``_user_tags`` stopped carrying a leading comma in b1aeb299e9 ("fix: count correction
	when a tag is deleted"), but upstream never updated ``Document.get_tags()``, which is
	still ``DocTags(self.doctype).get_tags(self.name).split(",")[1:]`` on
	``frappe/develop`` — an off-by-one that silently swallows the first tag of every
	document. The fork returns ``[tag for tag in tags.split(",") if tag]`` instead, which
	is also format-agnostic: documents written before b1aeb299e9 still carry the legacy
	``",tag1,tag2"`` value and read back correctly without a data patch.

	No ``@dokos`` marker protects this on its own — a re-sync of ``document.py`` from
	upstream would restore the slice and pass every upstream test (Mode B), so the guard
	is behavioural and lives here rather than in the upstream-owned
	``frappe/desk/doctype/tag/test_tag.py``.
	"""

	def _todo_with_tags(self, user_tags: str):
		doc = frappe.get_doc({"doctype": "ToDo", "description": "dokos get_tags guard"}).insert()
		self.addCleanup(frappe.delete_doc, "ToDo", doc.name, force=True, ignore_permissions=True)
		frappe.db.set_value("ToDo", doc.name, "_user_tags", user_tags, update_modified=False)
		doc.reload()
		return doc

	def test_first_tag_is_not_dropped(self):
		# Current storage format (no leading comma). `[1:]` returns ["tag2", "tag3"].
		doc = self._todo_with_tags("tag1,tag2,tag3")
		self.assertEqual(
			doc.get_tags(),
			["tag1", "tag2", "tag3"],
			"@dokos: Document.get_tags() must return every tag — upstream's .split(',')[1:] "
			"drops the first one now that _user_tags has no leading comma.",
		)

	def test_legacy_leading_comma_format_still_reads(self):
		# Pre-b1aeb299e9 rows, untouched since the upgrade, still look like ",tag1,tag2".
		doc = self._todo_with_tags(",tag1,tag2")
		self.assertEqual(doc.get_tags(), ["tag1", "tag2"])

	def test_untagged_document_returns_empty_list(self):
		doc = self._todo_with_tags("")
		self.assertEqual(doc.get_tags(), [])


class TestDokosOnboardingEmitsNoTelemetry(FrappeTestCase):
	"""@dokos: ticking off, skipping or finishing an onboarding must not emit telemetry.

	Dodock removed telemetry system-wide (c40199a13f, a38e7af111) and
	``desktop.update_onboarding_step`` carried its ``capture()`` call commented out and tagged
	``# @dokos`` (5de3acc0e37). The onboarding port #43789 moved the reporting into
	``module_onboarding.py`` (``capture_step_update`` / ``capture_onboarding_completed``) with
	a live ``from frappe.utils.telemetry import capture`` — the tagged line was deleted and the
	call it silenced came back under another name. The fork keeps upstream's call sites and
	replaces that one import with a no-op ``capture``, so the next port only has to leave a
	single name alone.

	The provider is forced on here: with ``pulse_api_key`` unset (every test site) upstream's
	``capture`` is silent too, and the guard would pass both ways.
	"""

	def setUp(self):
		from unittest.mock import patch

		for target, value in (("is_pulse_enabled", True), ("pulse_capture", None)):
			patcher = patch(f"frappe.utils.telemetry.{target}", return_value=value)
			self.addCleanup(patcher.stop)
			setattr(self, target, patcher.start())

	def _assert_silent(self, what):
		self.assertFalse(
			self.pulse_capture.called,
			f"@dokos: {what} must not emit telemetry — Dodock removed it; keep the no-op "
			"`capture` in module_onboarding.py when porting.",
		)

	def test_step_update_emits_no_telemetry(self):
		from frappe.desk.doctype.module_onboarding.module_onboarding import capture_step_update

		capture_step_update("Dokos Telemetry Guard Step", "is_complete", 1)
		self._assert_silent("updating an onboarding step")

	def test_onboarding_completion_emits_no_telemetry(self):
		from frappe.desk.doctype.module_onboarding.module_onboarding import capture_onboarding_completed

		capture_onboarding_completed(frappe._dict(name="Dokos Telemetry Guard", module="Desk"))
		self._assert_silent("completing an onboarding")


class TestDokosTelemetryOptOut(FrappeTestCase):
	"""@dokos: telemetry stays possible, but an opt-out sends nothing at all.

	Founder decision (2026-11): Dokos has no telemetry backend yet, but Dodock must be
	ready to plug one in, and "if the user opts out, NO telemetry event is sent". The
	setup wizard stores the choice before its first event (upstream stores it after the
	completion event, so setup events are always captured).
	"""

	def test_setup_wizard_stores_the_choice_before_the_first_event(self):
		from unittest.mock import patch

		from frappe.desk.page.setup_wizard import setup_wizard

		calls = []
		with (
			patch.object(setup_wizard, "get_setup_wizard_completed_apps", return_value=[]),
			patch.object(setup_wizard, "run_setup_success"),
			patch.object(setup_wizard, "clear_cache_after_maintenance"),
			patch.object(
				setup_wizard, "apply_telemetry_preference", side_effect=lambda v: calls.append(("apply", v))
			),
			patch("frappe.utils.telemetry.capture", side_effect=lambda event, *a, **k: calls.append(event)),
		):
			setup_wizard.process_setup_stages([], frappe._dict(enable_telemetry=0))

		self.assertEqual(calls[0], ("apply", False))


class TestDokosDeskSaveEmitsNoTelemetry(FrappeTestCase):
	"""@dokos: saving or discarding a document from the desk must not emit telemetry.

	Dodock removed telemetry system-wide (c40199a13f, a38e7af111). Upstream's
	``frappe/desk/form/save.py`` calls ``capture_doc(doc, action)`` from ``savedocs``,
	``cancel`` and ``discard``; the fork drops those calls and the import. Nothing marks the
	absence with ``@dokos`` — there is no line left to tag — so a re-sync of ``save.py``
	restores the call and every upstream test stays green (Mode B). It already happened
	once: the JSON-body port re-added ``capture_doc(doc, action)`` without its import, and
	every desk save raised ``NameError`` until 0cc4e20cdf dropped it again.

	The legacy ``frappe/utils/telemetry.py`` no-op stub is *not* a safety net: the
	``frappe/utils/telemetry/`` package shadows it, so ``frappe.utils.telemetry.capture_doc``
	is the live upstream implementation (which frappe#43226 now attributes to the doctype's
	app). The only thing keeping desk saves silent is that ``save.py`` never calls it.
	"""

	def setUp(self):
		from unittest.mock import patch

		# Make capture_doc's young-site gate pass so a re-wired call reaches capture().
		for target, value in (("site_age", 1), ("capture", None)):
			patcher = patch(f"frappe.utils.telemetry.{target}", return_value=value)
			self.addCleanup(patcher.stop)
			setattr(self, target, patcher.start())
		frappe.response.setdefault("docs", [])

	def _assert_no_capture(self, action):
		self.assertFalse(
			self.capture.called,
			f"@dokos: frappe.desk.form.save must not emit telemetry on {action} — Dodock "
			f"removed telemetry; drop the upstream capture_doc() call when porting save.py.",
		)

	def test_savedocs_emits_no_telemetry(self):
		from frappe.desk.form.save import savedocs

		savedocs({"doctype": "ToDo", "description": "dokos telemetry guard"}, "Save")
		name = frappe.response.docs[-1]["name"]
		self.addCleanup(frappe.delete_doc, "ToDo", name, force=True, ignore_permissions=True)
		self._assert_no_capture("insert")

		doc = frappe.get_doc("ToDo", name).as_dict()
		doc["description"] = "dokos telemetry guard (edited)"
		savedocs(doc, "Save")
		self._assert_no_capture("update")

	def test_discard_emits_no_telemetry(self):
		from frappe.desk.form.save import discard

		doc = frappe.get_doc({"doctype": "ToDo", "description": "dokos telemetry guard"}).insert()
		self.addCleanup(frappe.delete_doc, "ToDo", doc.name, force=True, ignore_permissions=True)
		discard("ToDo", doc.name)
		self._assert_no_capture("discard")


class TestDokosRegionalJsHookCountry(FrappeTestCase):
	"""@dokos: get_code_files_via_hooks() keeps its `country` argument.

	FormMeta.add_code_via_hook("doctype_regional_js", "__js", system_country) passes the
	site's country so a regional app can ship per-country form scripts, shaped
	``{doctype: {country: [paths]}}``. The conditional-workflow port #42689 rewrote the
	signature back to upstream's ``(hook, name)`` while the body still reads `country`
	(Mode A): every form load of a site with a country set raised TypeError, and every
	other call raised NameError.
	"""

	def _code_files(self, hook_value, *args):
		from unittest.mock import patch

		from frappe.desk.form.meta import get_code_files_via_hooks

		with (
			patch("frappe.get_active_apps", return_value=["frappe"]),
			patch("frappe.get_hooks", return_value=hook_value),
		):
			return get_code_files_via_hooks(*args)

	def test_country_selects_the_regional_entry(self):
		files = self._code_files(
			{"Sales Invoice": {"France": ["public/js/fr.js"], "Germany": ["public/js/de.js"]}},
			"doctype_regional_js",
			"Sales Invoice",
			"France",
		)
		self.assertEqual(files, [frappe.get_app_path("frappe", "public", "js", "fr.js")])

	def test_without_country_reads_the_doctype_entry(self):
		files = self._code_files({"Note": "public/js/note.js"}, "doctype_js", "Note")
		self.assertEqual(files, [frappe.get_app_path("frappe", "public", "js", "note.js")])


class TestDokosUploadFileTags(FrappeTestCase):
	"""@dokos: upload_file() applies the ``tags`` a desk user sends with the upload.

	Origin 12740efac4 ("feat(upload): Add tags to file on upload for desk users"): the
	FileUploader posts ``tags`` (JSON list) and ``frappe.handler.upload_file`` adds each
	one to the new File. The upstream port a684116a94 ("add upload file hook") rewrote
	the tail of upload_file() and dropped the ``doc.add_tag`` loop, leaving ``tags``
	parsed but unused (ruff F841) — uploads silently lost their tags.
	"""

	def setUp(self):
		from werkzeug.test import EnvironBuilder
		from werkzeug.wrappers import Request

		builder = EnvironBuilder(path="/", base_url="http://localhost")
		frappe.local.request = Request(builder.get_environ())
		frappe.set_user("Administrator")

	def tearDown(self):
		for key in ("file_url", "file_name", "tags"):
			frappe.form_dict.pop(key, None)

	def test_upload_applies_tags(self):
		from frappe.handler import upload_file

		frappe.form_dict.file_url = "https://dokos.io/assets/img/logo.png"
		frappe.form_dict.file_name = "dokos_tagged_upload.png"
		frappe.form_dict.tags = json.dumps(["dokos-upload-tag"])

		file_doc = upload_file()
		self.addCleanup(file_doc.delete)

		self.assertIn(
			"dokos-upload-tag",
			(frappe.db.get_value("File", file_doc.name, "_user_tags") or "").split(","),
			"@dokos: upload_file() must add the desk user's upload tags to the File "
			"(the `doc.add_tag` loop after save was dropped).",
		)


class TestDokosHomePageLeavesSetupWizard(FrappeTestCase):
	"""@dokos: the desk home page leaves "setup-wizard" once setup is complete.

	Setup done outside the desk wizard never clears the ``desktop:home_page`` default, and
	booting the desk to the wizard on a set-up site loops /desk requests forever.
	``add_home_page`` swaps it for "desktop" (``# @dokos`` in boot.py). Its tests lived only in
	``tests/test_boot.py``, and the port of #41709 deleted them while it rewrote that file.
	"""

	def home_page(self, setup_complete):
		from unittest.mock import patch

		from frappe.boot import add_home_page

		frappe.set_user("Administrator")
		previous = frappe.db.get_default("desktop:home_page")
		self.addCleanup(frappe.db.set_default, "desktop:home_page", previous)
		frappe.db.set_default("desktop:home_page", "setup-wizard")

		bootinfo = frappe._dict()
		with patch.object(frappe, "is_setup_complete", return_value=setup_complete):
			add_home_page(bootinfo, [])
		return bootinfo["home_page"]

	def test_set_up_site_boots_to_the_desktop(self):
		self.assertEqual(
			self.home_page(setup_complete=True),
			"desktop",
			"@dokos: add_home_page() must not boot a set-up site to the setup wizard.",
		)

	def test_site_not_set_up_still_boots_to_the_wizard(self):
		self.assertEqual(self.home_page(setup_complete=False), "setup-wizard")


class DokosComputedTableExtension:
	"""Extension class computing a virtual child table, the way an app does it.

	`active_sessions` is the only virtual table field shipped by frappe itself.
	"""

	@property
	def active_sessions(self):
		return [{"id": "session-1"}, {"id": "session-2"}]


class TestDokosDocumentMergeSpecificities(IntegrationTestCase):
	"""@dokos: fork behaviour of ``frappe.model.document`` once BaseDocument merged into it.

	The upstream merge of ``BaseDocument`` into ``Document`` (frappe#44686, !11971) was ported
	by taking upstream's rewritten ``document.py`` wholesale: every fork hunk of the former
	``base_document.py`` *and* ``document.py`` was dropped at once (Mode A for the tagged ones,
	Mode B for the untagged ones). The ones not already guarded elsewhere are pinned here.
	"""

	def test_computed_child_table_is_converted_after_unpickling(self):
		"""Rows of a computed child table must stay child documents through a pickle roundtrip
		(origin 5979744085e): the doctype is part of the reduced state so the rebuilt extended
		class gets its computed table properties rewrapped."""
		import pickle

		from frappe.core.doctype.user.user import User
		from frappe.model.document import Document, _create_extended_class, _get_extended_class

		extensions = [f"{__name__}.DokosComputedTableExtension"]
		with self.patch_hooks({"extend_doctype_class": {"User": extensions}}):
			extended_class = _get_extended_class(User, "User")
			pickled_data = pickle.dumps(extended_class({"doctype": "User", "name": "Administrator"}))

		# Rebuild the class from scratch, as a worker that never loaded a User would
		_create_extended_class.cache_clear()
		self.addCleanup(_create_extended_class.cache_clear)
		unpickled_instance = pickle.loads(pickled_data)

		rows = unpickled_instance.active_sessions
		self.assertEqual(len(rows), 2)
		for row in rows:
			self.assertIsInstance(
				row, Document, "@dokos: computed child table rows came back as plain dicts after unpickling"
			)
			self.assertEqual(row.doctype, "User Session Display")

		self.assertEqual(len(unpickled_instance.as_dict()["active_sessions"]), 2)

	def test_computed_ct_props_are_updated_for_extended_class(self):
		"""An already processed base controller must not stop its extension from being
		processed: the marker is read off the class ``__dict__``, not inherited."""
		from frappe.core.doctype.user.user import User
		from frappe.model.document import (
			Document,
			_create_extended_class,
			_get_extended_class,
			_update_computed_ct_props,
			get_controller,
		)

		# Marks the base controller as processed, as loading any User does
		get_controller("User")

		extensions = [f"{__name__}.DokosComputedTableExtension"]
		with self.patch_hooks({"extend_doctype_class": {"User": extensions}}):
			extended_class = _get_extended_class(User, "User")

		self.addCleanup(_create_extended_class.cache_clear)
		_update_computed_ct_props(extended_class, "User")

		instance = extended_class({"doctype": "User", "name": "Administrator"})
		self.assertIsInstance(instance.active_sessions[0], Document)

	def test_doc_event_handler_with_unresolvable_annotation_is_inspectable(self):
		"""On Python 3.14+ ``inspect.signature`` evaluates annotations; a doc_event handler
		annotated with a TYPE_CHECKING-only type must not raise NameError."""
		from frappe.model.document import _accepts_method_argument

		namespace = {}
		exec("def handler(doc: OnlyImportedUnderTypeChecking, method=None):\n\tpass", namespace)
		self.assertTrue(_accepts_method_argument(namespace["handler"]))

	def test_notification_is_re_evaluated_until_it_actually_sends(self):
		"""Document.run_notifications must not mark a notification as executed itself: the
		fork appends to ``notifications_executed`` in notification.py only once an email was
		sent (dc615e3f4b5), so a notification whose condition failed fires on the next save."""
		from unittest.mock import patch

		doc = frappe.new_doc("ToDo")
		doc.name = "dokos-notification-guard"
		alert = frappe._dict(name="Dokos Guard Notification", event="Save", method=None)

		with (
			patch.object(frappe.client_cache, "get_value", return_value=[alert]),
			patch("frappe.email.doctype.notification.notification.evaluate_alert") as evaluate_alert,
		):
			doc.run_notifications("on_update")
			doc.run_notifications("on_update")

		self.assertEqual(evaluate_alert.call_count, 2)
		self.assertNotIn(alert.name, doc.flags.notifications_executed)

	def test_notify_update_can_target_all_users(self):
		"""``notify_update(all_users=True)`` publishes the list_update without a user."""
		from unittest.mock import patch

		doc = frappe.new_doc("ToDo")
		doc.name = "dokos-notify-guard"

		with patch("frappe.publish_realtime") as publish_realtime:
			doc.notify_update(all_users=True)
			doc.notify_update()

		list_updates = [c.args[1] for c in publish_realtime.call_args_list if c.args[0] == "list_update"]
		self.assertEqual([data["user"] for data in list_updates], [None, frappe.session.user])

	def test_python_block_code_fields_are_validated(self):
		"""Code fields with ``PythonBlock`` options (safe_block_eval, origin 1b6620ddb13) are
		validated on save, like Python/PythonExpression ones."""
		from unittest.mock import patch

		doc = frappe.new_doc("Notification")
		doc.condition = "result = doc.name"

		with patch("frappe.utils.safe_block_eval.validate") as validate:
			doc._validate_code_fields()

		validate.assert_called_once()
		self.assertEqual(validate.call_args.args[0], "result = doc.name")

	def test_draft_name_lifecycle_hooks_survive(self):
		"""``name_after_submit``: Document starts with ``_draft_name`` and ``set_new_name``
		takes the ``draft_name`` switch its insert/submit call sites pass."""
		import inspect

		from frappe.model.document import Document

		self.assertIsNone(frappe.new_doc("ToDo")._draft_name)
		self.assertIn("draft_name", inspect.signature(Document.set_new_name).parameters)

	def test_timestamp_mismatch_message_translates_the_doctype(self):
		"""The conflict message is a translatable template with the doctype translated, not
		upstream's f-string inside ``_()``, which no translation can ever match."""
		first = frappe.get_doc({"doctype": "ToDo", "description": "dokos timestamp guard"}).insert()
		self.addCleanup(frappe.delete_doc, "ToDo", first.name, force=True)
		second = frappe.get_doc("ToDo", first.name)

		first.save()
		frappe.clear_messages()
		self.assertRaises(frappe.TimestampMismatchError, second.save)

		expected = frappe._("Error: {1} {0} has been modified after you have opened it").format(
			first.name, frappe._("ToDo")
		)
		messages = [m.get("message") for m in frappe.message_log]
		self.assertTrue(
			any(expected in m for m in messages), f"@dokos: conflict message lost its template: {messages}"
		)


class TestDokosDraftNameSetNewName(IntegrationTestCase):
	"""@dokos: ``set_new_name`` keeps ``name_after_submit`` draft names apart from final names.

	A draft name sets ``flags.draft_name_set``, a final name sets ``flags.name_set``, and each
	early return reads its own flag. A prompted name is final: it sets ``name_set`` and is never
	recorded as ``_draft_name``, so submit does not rename it. The Server Script environment
	variables port (frappe#45005, !12264) took upstream's ``if self.flags.name_set`` guard and
	prompt fall-through with -Xtheirs, which renamed already-named drafts again and turned
	prompted names into draft names.
	"""

	def _new_doc(self, autoname="hash", name_after_submit=0):
		doc = frappe.new_doc("ToDo")
		doc.__dict__["meta"] = frappe._dict(autoname=autoname, name_after_submit=name_after_submit)
		doc.__dict__["_non_computed_table_fieldnames"] = {}
		return doc

	def test_assigned_draft_name_is_kept(self):
		doc = self._new_doc()
		doc.name = "DOKOS-DRAFT-NAME"
		doc.flags.draft_name_set = True

		doc.set_new_name(draft_name=True)

		self.assertEqual(doc.name, "DOKOS-DRAFT-NAME")

	def test_prompted_name_is_final(self):
		from unittest.mock import patch

		doc = self._new_doc(autoname="Prompt", name_after_submit=1)
		doc.set("__newname", "DOKOS-PROMPTED-NAME")

		with patch.object(frappe.db, "set_value") as set_value:
			doc.set_new_name(draft_name=True)

		self.assertEqual(doc.name, "DOKOS-PROMPTED-NAME")
		self.assertTrue(doc.flags.name_set)
		self.assertFalse(doc.flags.draft_name_set)
		set_value.assert_not_called()


class DokosAssignmentMixin:
	"""An app's `extend_doctype_class` mixin for ToDo."""

	def dokos_mixin_marker(self):
		return "mixin"


class DokosOtherAppToDo(ToDo):
	"""Another app's `override_doctype_class` for ToDo."""


class DokosFallbackToDo(DokosAssignmentMixin, ToDo):
	"""The same app's fallback override for Frappe < 16: the mixin baked into the controller."""


class DokosStandaloneToDo(ToDo):
	"""An override that does not carry the app's mixin, kept alongside the extension."""


class TestDokosOverrideFallbackForExtension(IntegrationTestCase):
	"""@dokos: an override that already inherits an extension class of the DocType is skipped.

	Apps such as CRM declare an `extend_doctype_class` mixin and, when
	`frappe.__version__ < 16`, an `override_doctype_class` fallback that is the mixin plus the
	controller. Dodock reports its own major version (5, 6), so both hooks apply. The fallback then
	replaces the overrides of other apps (Helpdesk's Assignment Rule), and the extended class
	`(Mixin, Fallback)` has no consistent MRO: inbound emails failed to create HD Tickets.
	"""

	EXTENSION = "frappe.tests.dokos_specificities.document_runtime.DokosAssignmentMixin"
	OTHER = "frappe.tests.dokos_specificities.document_runtime.DokosOtherAppToDo"
	FALLBACK = "frappe.tests.dokos_specificities.document_runtime.DokosFallbackToDo"
	STANDALONE = "frappe.tests.dokos_specificities.document_runtime.DokosStandaloneToDo"

	def get_todo_controller(self, overrides):
		hooks = {
			"override_doctype_class": {"ToDo": overrides},
			"extend_doctype_class": {"ToDo": [self.EXTENSION]},
		}
		with self.patch_hooks(hooks), patch.dict(frappe.controllers, {frappe.local.site: {}}):
			return get_controller("ToDo")

	def test_fallback_override_keeps_other_app_override(self):
		controller = self.get_todo_controller([self.OTHER, self.FALLBACK])
		self.assertTrue(issubclass(controller, DokosOtherAppToDo))
		self.assertTrue(issubclass(controller, DokosAssignmentMixin))
		self.assertFalse(issubclass(controller, DokosFallbackToDo))

	def test_fallback_override_alone_does_not_break_the_mro(self):
		controller = self.get_todo_controller([self.FALLBACK])
		self.assertTrue(issubclass(controller, DokosAssignmentMixin))
		self.assertEqual(controller({"doctype": "ToDo"}).dokos_mixin_marker(), "mixin")

	def test_override_without_the_mixin_is_kept(self):
		controller = self.get_todo_controller([self.STANDALONE])
		self.assertTrue(issubclass(controller, DokosStandaloneToDo))
		self.assertTrue(issubclass(controller, DokosAssignmentMixin))

	def test_extension_already_inherited_by_the_base_is_skipped(self):
		with self.patch_hooks({"extend_doctype_class": {"ToDo": [self.EXTENSION]}}):
			self.assertIs(_get_extended_class(DokosFallbackToDo, "ToDo"), DokosFallbackToDo)


class TestDokosPackageReleaseCreatesFolders(IntegrationTestCase):
	"""@dokos: PackageRelease.export_files() creates sites/<site>/packages/<package> first.

	export_package_files() writes README.md / LICENSE.md / <package>.json into that folder.
	Upstream relies on export_modules() having created it, so a package whose modules
	export nothing fails with FileNotFoundError. The fork calls create_folders() first
	(origin 34fa69d45f1). The frappe#48218 port (!13550) dropped the call (Mode A).
	"""

	def test_export_files_creates_the_package_folder(self):
		import shutil

		package_name = "dokos-guard-package"
		package_path = Path(frappe.get_site_path("packages", package_name))
		shutil.rmtree(package_path, ignore_errors=True)
		self.addCleanup(shutil.rmtree, package_path, ignore_errors=True)

		package = frappe.new_doc("Package", package_name=package_name, readme="readme", license="license")
		release = frappe.new_doc("Package Release")
		with (
			patch.object(type(release), "export_modules", return_value=[]),
			patch.object(type(release), "make_tarfile"),
		):
			release.export_files(package)

		self.assertTrue((package_path / "README.md").exists())
