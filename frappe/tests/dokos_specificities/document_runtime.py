# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — core document & server-side runtime.

Formatters, server-script safe_exec namespace, and the submit lifecycle (NF203 sealing).
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import re
from pathlib import Path

import frappe
from frappe.desk.form.document_follow import follow_document
from frappe.tests.utils import FrappeTestCase
from frappe.utils.formatters import format_value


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
	"""@dokos: submit must record submission metadata and seal sealed submittables.

	``Document.add_submitted_record`` (origin a6fe991ba7) writes ``_submitted`` /
	``_submitted_by`` on submit; ``Document.register_seal`` (origin 03200521f9) enqueues
	archiving for sealed submittables. Both are invoked from ``_save`` on submit. The
	render/exec separation branch (#39891) deleted both method bodies but left the call
	sites, so every submit of a submittable doctype raised ``AttributeError``. This guard
	fails if either method is dropped again.
	"""

	def test_submit_lifecycle_methods_exist(self):
		from frappe.model.document import Document

		self.assertTrue(
			hasattr(Document, "add_submitted_record"),
			"@dokos: Document.add_submitted_record() was dropped — submit will crash "
			"(call site in _save remains).",
		)
		self.assertTrue(
			hasattr(Document, "register_seal"),
			"@dokos: Document.register_seal() was dropped — submit will crash (call site in _save remains).",
		)

	def test_add_submitted_record_is_noop_for_non_submittable(self):
		# A non-submittable doc must pass through without raising — proving the method
		# exists and guards on is_submittable rather than crashing the call site.
		doc = frappe.new_doc("ToDo")
		doc.description = "guard"
		doc.add_submitted_record()
		doc.register_seal()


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


class TestDokosBootDodockFeatures(FrappeTestCase):
	"""@dokos: get_bootinfo() must keep the Dodock-only bootinfo keys the desk frontend needs.

	These are fork additions unrelated to Frappe Cloud that a port against an upstream
	frappe/boot.py silently drops. The marketplace/what's-new removal (#40472) deleted the
	``get_default_doctype_views`` definition (while leaving its ``# @dokos`` call site) and
	the ``bootinfo.is_google_maps_enabled`` assignment, taking the Google Maps integration
	(address.js / geolocation.js / map_view.js all read ``frappe.boot.is_google_maps_enabled``)
	and per-DocType default views down with it. This guard fails if either is dropped again.
	"""

	def test_default_doctype_views_defined_and_called(self):
		import inspect

		import frappe.boot

		# The call site is tagged `# @dokos`; deleting the definition (as #40472 did) leaves it
		# dangling -> NameError on every desk boot.
		self.assertTrue(
			callable(getattr(frappe.boot, "get_default_doctype_views", None)),
			"@dokos: frappe.boot.get_default_doctype_views must stay defined — get_bootinfo() "
			"calls it (bootinfo.default_doctype_views); deleting it NameErrors on every desk boot.",
		)
		source = inspect.getsource(frappe.boot.get_bootinfo)
		self.assertIn(
			"get_default_doctype_views()",
			source,
			"@dokos: get_bootinfo() must set bootinfo.default_doctype_views via "
			"get_default_doctype_views() — the desk relies on per-DocType default views.",
		)

	def test_google_maps_enabled_in_bootinfo(self):
		import inspect

		import frappe.boot

		# address.js, geolocation.js and map_view.js gate rendering on
		# `frappe.boot.is_google_maps_enabled`; dropping the assignment silently disables Maps.
		source = inspect.getsource(frappe.boot.get_bootinfo)
		self.assertIn(
			"bootinfo.is_google_maps_enabled",
			source,
			"@dokos: get_bootinfo() must set bootinfo.is_google_maps_enabled — the desk "
			"Google Maps integration (address / geolocation / map view) reads it.",
		)


def app_screen_permission_with_app_info(app_info):
	"""Guard fixture: an ``add_to_apps_screen`` callback that takes the optional app_info arg."""
	return app_info.get("name") == "guard-app"


def app_screen_permission_no_args():
	"""Guard fixture: the upstream zero-argument callback shape."""
	return True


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

	def test_helper_defined_and_wired_into_load_desktop_data(self):
		import inspect

		import frappe.boot

		self.assertTrue(
			callable(getattr(frappe.boot, "_has_app_screen_permission", None)),
			"@dokos: frappe.boot._has_app_screen_permission must stay defined — the app-row loop "
			"evaluates every add_to_apps_screen has_permission callback through it.",
		)
		# upstream keeps moving this block (it now lives in get_app_data()); resolve it by
		# capability so an extraction doesn't quietly turn this guard into a no-op
		source = inspect.getsource(
			getattr(frappe.boot, "get_app_data", None) or frappe.boot.load_desktop_data
		)
		self.assertIn(
			"_has_app_screen_permission(has_permission, app_info)",
			source,
			"@dokos: the app-row loop must gate apps via _has_app_screen_permission(), not the "
			"upstream frappe.get_attr(has_permission)() one-liner — the latter TypeErrors on a "
			"callback that accepts app_info and lets a broken app abort the whole desk boot.",
		)
		self.assertNotIn(
			"frappe.get_attr(has_permission)()",
			source,
			"@dokos: the upstream unguarded callback call must not come back into the app-row loop.",
		)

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
	``sequence_id``, a translated ``app_title`` and ``display`` — none of which upstream has.
	Upstream keeps editing the tail of that literal (``app_logo_url`` / ``modules`` /
	``workspaces``), so every port lands a conflict right where the fork's extra keys sit.

	ft-pr-41266 (upstream #41266, "show modules as fallback for dock") resolved that conflict
	by keeping the fork's ``dict(...)`` **and** appending upstream's tail after it, outside the
	call: ``app_data.append(dict(...) or ... or "", app_logo_url=..., modules=..., workspaces=...)``.
	That parses, so nothing flagged it — and raises ``TypeError: list.append() takes no keyword
	arguments`` on the first app of every desk boot (and of ``mount_workspace``), while the
	change it was porting never reached the row at all.

	This guard calls the function, which is the whole point: a row assembled anywhere but inside
	the ``dict()`` cannot survive it.
	"""

	def test_get_app_data_returns_rows_carrying_the_fork_keys(self):
		from frappe.boot import get_app_data

		app_data = get_app_data([])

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
				"modules",
				"workspaces",
				"display",  # @dokos
			):
				self.assertIn(
					key,
					row,
					f"@dokos: app row for {row.get('app_name')!r} lost the {key!r} key — the "
					"fork's desktop/dock read it, and an upstream port editing the tail of the "
					"dict() literal is what drops it.",
				)

	def test_modules_are_permission_filtered_through_get_app_modules(self):
		import inspect

		import frappe.boot

		source = inspect.getsource(frappe.boot.get_app_data)
		self.assertIn(
			"modules=get_app_modules(app_name, blocked_modules)",
			source,
			"The app row's `modules` must go through get_app_modules(), which drops the user's "
			"blocked modules and orders by modules.txt — an app that ships no workspaces is "
			"navigated by module, so an unfiltered list hands the user a dock entry into a "
			"module they may not open.",
		)


def _sidebar_item(**kwargs):
	"""A sparse ``Workspace Sidebar Item`` row — add_sidebar_entry only reads attributes."""
	return frappe._dict(kwargs)


class TestDokosSidebarEntryVisibility(FrappeTestCase):
	"""@dokos: a workspace sidebar is emitted only when a real *link* survives the filter.

	``add_sidebar_entry()`` gates on ``has_allowed_link`` — decoration alone doesn't earn a
	sidebar (origin b3c431c113, "don't fail the session boot on link-less sidebar items").
	``Spacer`` and ``Sidebar Item Group`` rows carry no ``link_type`` by design and are never
	permission-checked, so they must not keep a sidebar alive on their own.

	The desktop-icons branch (ft-pr-41218) relaxed the gate to
	``any(i["type"] != "Section Break" for i in filtered_items)`` as collateral in a commit
	titled "fix: pagination issues", leaving ``has_allowed_link`` computed and unused (Mode B —
	it compiles, and for the common Section-Break-only sidebar it even agrees). Under that
	reading a workspace whose links are all denied still ships its sidebar, and its Desktop
	Icon with it, as soon as one decorative row is present.
	"""

	@staticmethod
	def _add(items, title="Guard Sidebar"):
		from frappe.boot import add_sidebar_entry

		sidebar_items = {}
		add_sidebar_entry(
			sidebar_items,
			title=title,
			items=items,
			module=None,
			app="frappe",
			header_icon=None,
			module_onboarding=None,
			perm_ctx=frappe.new_doc("Workspace"),
		)
		return sidebar_items

	def test_decoration_only_sidebar_is_not_emitted(self):
		# A Spacer normalizes to "Spacer" (a known sidebar item type), so it is *not* a
		# Section Break — this is exactly the row the relaxed gate let through.
		sidebar_items = self._add(
			[
				_sidebar_item(label="Break", type="Section Break"),
				_sidebar_item(label="Gap", type="Spacer"),
				_sidebar_item(label="Group", type="Sidebar Item Group"),
			]
		)
		self.assertEqual(
			sidebar_items,
			{},
			"@dokos: a sidebar carrying only decorative rows (Spacer / Sidebar Item Group / "
			"Section Break) must not be emitted — decoration alone doesn't earn a sidebar, and "
			"the Desktop Icon grid reads this payload as its permission source.",
		)

	def test_sidebar_with_an_allowed_link_is_emitted(self):
		# The gate must stay a gate, not a blanket deny: one permitted link is enough.
		sidebar_items = self._add(
			[
				_sidebar_item(label="Gap", type="Spacer"),
				_sidebar_item(label="ToDo", type="Link", link_type="DocType", link_to="ToDo"),
			]
		)
		self.assertIn("guard sidebar", sidebar_items)
		self.assertEqual(len(sidebar_items["guard sidebar"]["items"]), 2)


class TestDokosSidebarItemTypeNormalization(FrappeTestCase):
	"""``add_sidebar_entry()`` must keep normalizing item types — definition *and* import.

	``normalize_sidebar_item_type()`` (frappe/desk/utils.py, origin b3c431c113) degrades a
	legacy or malformed ``type`` — e.g. a ``Card Break`` copy-pasted from a workspace's
	``links`` table — to ``Section Break``, because the client builds its renderer class name
	from this field and throws on one it doesn't have.

	The desktop-icons branch (ft-pr-41218) rewrote boot.py's import block against an upstream
	that has no such helper and dropped the name from
	``from frappe.desk.utils import is_item_allowed, normalize_sidebar_item_type`` while
	leaving the call site (Mode A). ``add_sidebar_entry`` runs for every workspace with
	sidebar items on every boot, so that is a ``NameError`` and an unusable desk for everyone.
	Guarded as a pair: the call must resolve, and it must still normalize.

	Recurred on ft-pr-41282 (setup-wizard URL hook): adding
	``from frappe.desk.page.setup_wizard.setup_wizard import get_setup_wizard_url`` two lines
	above re-wrote the neighbouring ``frappe.desk.utils`` import back to its upstream shape.
	The import line now carries an inline ``# @dokos`` so the next edit of this block sees it.
	"""

	def test_legacy_item_type_is_degraded_to_section_break(self):
		from frappe.boot import add_sidebar_entry

		sidebar_items = {}
		add_sidebar_entry(
			sidebar_items,
			title="Guard Normalization",
			items=[
				# Reaching this row at all proves the helper is in boot.py's namespace.
				_sidebar_item(label="Legacy", type="Card Break"),
				_sidebar_item(label="ToDo", type="Link", link_type="DocType", link_to="ToDo"),
			],
			module=None,
			app="frappe",
			header_icon=None,
			module_onboarding=None,
			perm_ctx=frappe.new_doc("Workspace"),
		)

		types = [item["type"] for item in sidebar_items["guard normalization"]["items"]]
		self.assertEqual(
			types,
			["Section Break", "Link"],
			"@dokos: add_sidebar_entry() must route item.type through "
			"normalize_sidebar_item_type() — an unknown type reaches the client as a renderer "
			"class name it doesn't have, and dropping the import NameErrors every desk boot.",
		)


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
	"""@dokos: the sidebar Follow button tells the user *why* following was refused.

	``_follow_document()`` carries four ``if throw:`` branches (all ``# @dokos``) that raise a
	toast instead of returning a bare ``False``: untrackable doctype, ``track_changes`` off,
	Administrator, and "document_follow_notify" disabled on the user. They are dead code unless
	something actually passes ``throw=True`` — and the only caller that ever does is the desk
	sidebar, through the whitelisted ``follow_document`` endpoint.

	The #41368 port ("scope follow and unfollow endpoints to the session user") rewrote that
	endpoint's signature to drop its ``user`` parameter and dropped the ``throw`` parameter with
	it (Mode A), along with the ``throw: true, // @dokos`` argument in
	``form/sidebar/document_follow.js``. Nothing broke at import time: the tagged branches stayed
	in ``_follow_document`` but became unreachable, so clicking Follow on a doctype that cannot
	be followed silently did nothing.

	Guarded as a pair — the endpoint parameter and the JS argument that supplies it — because
	either one alone is vacuous.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.js_source = (
			Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/sidebar/document_follow.js"
		).read_text(encoding="utf-8")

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

	def test_sidebar_passes_throw_to_the_endpoint(self):
		match = re.search(
			r'method: "frappe\.desk\.form\.document_follow\.follow_document",\s*args: \{(.*?)\}',
			self.js_source,
			re.DOTALL,
		)
		self.assertIsNotNone(
			match,
			"@dokos: the sidebar Follow button must still call the follow_document endpoint "
			"with an args block.",
		)
		self.assertIn(
			"throw: true",
			match.group(1),
			"@dokos: the sidebar Follow button must pass `throw: true` — it is the only caller "
			"that activates the user-feedback toasts, and without it a refused follow is silent.",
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
