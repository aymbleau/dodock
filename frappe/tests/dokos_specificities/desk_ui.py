# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Desk UI (JS/SCSS source-read guards).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path
from typing import ClassVar

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosSetupWizardTranslateButtons(FrappeTestCase):
	"""@dokos: SetupWizard.translate_buttons() must stay defined while it is called.

	``translate_buttons()`` translates the wizard navigation buttons (Complete Setup /
	Next / Previous) and is a fork addition — upstream frappe has no such method (origin
	f6196bcfd3, "fix: translations in setup wizard", for the FR market). The telemetry
	opt-out port #40036 replaced the method body wholesale with
	``sync_telemetry_preference()`` while leaving its call site in ``refresh_slides()``.
	That is a runtime ``TypeError: this.translate_buttons is not a function`` on every
	slide refresh / language change, and silently drops the button i18n. This guard fails
	if the method is dropped while the call site remains (or vice versa).
	"""

	@classmethod
	def _source(cls):
		js = Path(frappe.get_app_path("frappe")) / "desk/page/setup_wizard/setup_wizard.js"
		return js.read_text(encoding="utf-8")

	def test_translate_buttons_defined_and_called(self):
		source = self._source()
		self.assertIn(
			"translate_buttons() {",
			source,
			"@dokos: SetupWizard.translate_buttons() definition was dropped — refresh_slides() "
			"still calls it (origin f6196bcfd3). Setup wizard crashes with TypeError.",
		)
		self.assertIn(
			"this.translate_buttons();",
			source,
			"The translate_buttons() call site disappeared — button i18n no longer runs.",
		)

	def test_translate_buttons_keeps_button_i18n(self):
		# The method must keep translating the three nav buttons (FR market).
		source = self._source()
		for label in ('__("Complete Setup")', '__("Next")', '__("Previous")'):
			self.assertIn(
				label,
				source,
				f"@dokos: setup wizard nav button translation {label} was dropped.",
			)

	def test_translate_buttons_marker_present(self):
		self.assertIn(
			"@dokos",
			self._source(),
			"@dokos marker for translate_buttons() was dropped — the next refactor will "
			"silently remove the customization again.",
		)


class TestDokosSetupWizardSlideApi(FrappeTestCase):
	"""@dokos: setup_wizard.js must only call Slide methods that Dodock's slides.js defines.

	The telemetry opt-out port #41378 (65accdbc8f) brought upstream's Slide API into
	setup_wizard.js: ``this.current_slide.set_values()`` in ``action_on_complete()`` and
	``this.reset_action_button_state()`` in ``SetupWizardSlide.make()``. Neither exists in
	Dodock's ``frappe/public/js/frappe/ui/slides.js``, so building a slide threw a TypeError
	and the wizard froze (fixed in !11202). The same port read ``frappe.telemetry.enabled``
	although ``telemetry.bundle.js`` is not loaded in Dodock (hooks.py, "@dokos: no
	telemetry"), which threw on "Complete Setup".
	"""

	METHOD_DEF = re.compile(r"^\s*(?:async\s+)?(\w+)\s*\([^)]*\)\s*\{", re.MULTILINE)

	@classmethod
	def _read(cls, relpath):
		return (Path(frappe.get_app_path("frappe")) / relpath).read_text(encoding="utf-8")

	@classmethod
	def _code(cls, source):
		# Drop line comments so commented-out upstream code is not checked.
		return "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("//"))

	@classmethod
	def _defined_methods(cls, *sources):
		return {name for source in sources for name in cls.METHOD_DEF.findall(source)}

	def setUp(self):
		self.wizard = self._code(self._read("desk/page/setup_wizard/setup_wizard.js"))
		self.slides = self._code(self._read("public/js/frappe/ui/slides.js"))

	def test_current_slide_calls_exist_on_slide(self):
		slide_methods = self._defined_methods(self.slides)
		called = set(re.findall(r"\bcurrent_slide\.(\w+)\(", self.wizard))
		self.assertTrue(called, "No current_slide.<method>() calls found — guard regex is stale.")
		missing = sorted(called - slide_methods)
		self.assertFalse(
			missing,
			f"@dokos: setup_wizard.js calls current_slide.{missing}() but Dodock's slides.js "
			"does not define it (upstream Slide API leaked in, see 65accdbc8f). The wizard freezes.",
		)

	def test_setup_wizard_slide_self_calls_exist(self):
		start = self.wizard.index("frappe.setup.SetupWizardSlide = class")
		end = self.wizard.index("\n};", start)
		slide_class = self.wizard[start:end]
		known = self._defined_methods(self.slides, slide_class)
		missing = sorted(set(re.findall(r"\bthis\.(\w+)\(", slide_class)) - known)
		self.assertFalse(
			missing,
			f"@dokos: SetupWizardSlide calls this.{missing}() but neither it nor Dodock's "
			"frappe.ui.Slide defines it (see 65accdbc8f). Every slide build throws.",
		)

	def test_telemetry_access_is_null_safe(self):
		# A direct access is fine only right under a null-safe guard, e.g.
		# ``if (frappe.telemetry?.enabled ...) { frappe.telemetry.disable(); }``.
		lines = [line for line in self.wizard.splitlines() if line.strip()]
		unsafe = [
			line.strip()
			for i, line in enumerate(lines)
			if "frappe.telemetry." in line and not (i and "frappe.telemetry?." in lines[i - 1])
		]
		self.assertFalse(
			unsafe,
			f"@dokos: setup_wizard.js reads {unsafe} without optional chaining, but "
			"telemetry.bundle.js may not be loaded (it was not until 2026-11) — use frappe.telemetry?.<attr>.",
		)


class TestDokosSetupWizardTimezone(FrappeTestCase):
	"""@dokos: set_timezone() must also apply the chosen tz to the initial System Manager.

	The fork carries a ``# @dokos`` block inside ``set_timezone`` that, on top of the
	STANDARD_USERS, sets the time zone of the initial admin identified by ``email`` (so the
	person who runs the setup wizard lands in the right tz). The upstream port (frappe#40488)
	reshaped ``set_timezone(args)`` into ``set_timezone(timezone=None)`` and enqueued it, but
	left the ``@dokos`` block referencing the now-removed ``args`` *and* mis-indented — an
	``IndentationError`` that made the whole setup_wizard module unimportable. The fix threads
	``email`` through the signature and the ``frappe.enqueue`` call. This guard fails if the
	``email`` path is dropped, the enqueue stops forwarding the email, or the marker is stripped.
	"""

	def test_set_timezone_applies_to_admin_email(self):
		# The module must import (the broken port raised IndentationError here) and the
		# function must accept and honour `email`.
		import inspect

		from frappe.desk.page.setup_wizard.setup_wizard import set_timezone

		self.assertIn(
			"email",
			inspect.signature(set_timezone).parameters,
			"@dokos: set_timezone() lost its `email` parameter — the initial admin no longer "
			"gets the chosen time zone (port frappe#40488).",
		)

		email = "test_setup_wizard_tz@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc({"doctype": "User", "email": email, "first_name": "Setup TZ"}).insert(
				ignore_permissions=True
			)
		frappe.db.set_value("User", email, "time_zone", "")

		set_timezone(timezone="Europe/Paris", email=email)

		self.assertEqual(
			frappe.db.get_value("User", email, "time_zone"),
			"Europe/Paris",
			"@dokos: set_timezone() no longer applies the tz to the initial System Manager "
			"identified by email (port frappe#40488).",
		)

	def test_set_timezone_no_email_is_noop_on_admin(self):
		# Called without email (the STANDARD_USERS-only path) it must not raise.
		from frappe.desk.page.setup_wizard.setup_wizard import set_timezone

		set_timezone(timezone="Europe/Paris")
		self.assertEqual(frappe.db.get_value("User", "Administrator", "time_zone"), "Europe/Paris")

	def test_update_global_settings_forwards_email_and_language(self):
		# The sqlite-hardening port frappe#42986 rewrote update_global_settings() from the
		# upstream snapshot: it dropped `email=` from the set_timezone enqueue and read
		# `args.lang` (which the wizard never posts) instead of `args.language`.
		from unittest.mock import patch

		from frappe.desk.page.setup_wizard import setup_wizard

		args = frappe._dict(
			language="Français", timezone="Europe/Paris", email="test_setup_wizard_tz@example.com"
		)
		with (
			patch.object(setup_wizard, "get_language_code", return_value="fr") as get_language_code,
			patch.object(setup_wizard, "set_default_language"),
			patch.object(setup_wizard, "update_system_settings"),
			patch.object(setup_wizard, "create_or_update_user"),
			patch.object(setup_wizard.frappe, "enqueue") as enqueue,
		):
			setup_wizard.update_global_settings(args)

		get_language_code.assert_called_once_with("Français")
		enqueue.assert_called_once()
		self.assertEqual(
			enqueue.call_args.kwargs.get("email"),
			args.email,
			"@dokos: update_global_settings() no longer forwards `email` to set_timezone() — "
			"the initial admin does not get the chosen time zone (port frappe#42986).",
		)
		self.assertTrue(enqueue.call_args.kwargs.get("enqueue_after_commit"))


class TestDokosGridRowSpecificities(FrappeTestCase):
	"""@dokos: grid (table field) row-open behaviour the fork customizes in JS.

	Three small `@dokos` lines in the grid JS were silently dropped by the imperfect
	revert of the grid-sidebar feature (branch ft-pr-40178 / #40178). They compile away
	with no error but break fork behaviour, so this guard reads the source on disk:

	1. grid_row.js keeps ``this.row.toggle(false)`` *commented out* (origin b001f6b096,
	   "Don't hide row when opening it") — opening a row must not hide the original row.
	2. grid_row.js sets ``frappe.web_form.cur_grid`` on open (origin c7a2348002), the
	   web-form counterpart of ``cur_frm.cur_grid``. The dom.js freeze backdrop used to read
	   it; upstream #42757 (ft-pr-42757 / !11278) replaced that ``@dokos`` block with a
	   portal-safe version (``document.body`` fallback, open row resolved through
	   ``get_open_grid_form()``). The port must keep that behaviour: a revert to upstream's
	   old ``appendTo("#body")`` / ``cur_frm``-only handler brings back the web-form bug.
	3. grid_row_form.js hides ``.grid-footer-toolbar`` in read-only grids alongside the
	   row-actions (toggle_add_delete_button_display).

	(3) has now been dropped twice. The port of upstream #42681 ("remove the duplicate
	insert below button from the row form footer", ft-pr-42681 / !10904) landed
	grid_row_form.js as a *whole-file snapshot* of upstream's version — the post-image
	blob was byte-identical to upstream's — so the fork's only divergence in that file
	went with it while this guard was the sole thing that noticed.
	"""

	def _grid_row_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/grid_row.js"
		return path.read_text(encoding="utf-8")

	def _grid_row_form_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/grid_row_form.js"
		return path.read_text(encoding="utf-8")

	def test_open_row_does_not_hide_original_row(self):
		source = self._grid_row_js()
		self.assertRegex(
			source,
			r"//\s*this\.row\.toggle\(false\);.*@dokos",
			"@dokos: `this.row.toggle(false)` must stay commented out in grid_row.js so "
			"opening a grid row does not hide the original row (origin b001f6b096). The "
			"grid-sidebar revert (#40178) re-enabled it.",
		)

	def test_web_form_cur_grid_assignment_present(self):
		source = self._grid_row_js()
		self.assertIn(
			"frappe.web_form.cur_grid = this",
			source,
			"@dokos: grid_row.js must set `frappe.web_form.cur_grid` on open (origin "
			"c7a2348002), the web-form counterpart of cur_frm.cur_grid; the grid-sidebar "
			"revert (#40178) dropped the assignment.",
		)

	def test_freeze_backdrop_closes_web_form_grid_row(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/dom.js"
		source = path.read_text(encoding="utf-8")
		freeze = source[source.index("freeze: function") : source.index("unfreeze: function")]
		self.assertNotIn(
			'.appendTo("#body")',
			freeze,
			"@dokos: portal pages (web forms) have no #body, so the freeze backdrop must fall "
			"back to another container (origin c7a2348002, upstreamed by #42757).",
		)
		self.assertIn(
			"get_open_grid_form",
			freeze,
			"@dokos: the freeze-backdrop click must find the open grid row without cur_frm, "
			"which is null in a web form (origin c7a2348002, upstreamed by #42757).",
		)

	def test_footer_toolbar_toggled_with_editability(self):
		source = self._grid_row_form_js()
		self.assertRegex(
			source,
			r'\.grid-footer-toolbar"\)\.toggle\(this\.row\.grid\.is_editable\(\)\)',
			"@dokos: grid_row_form.js must hide `.grid-footer-toolbar` in read-only grids "
			"(toggle_add_delete_button_display); the grid-sidebar revert (#40178) dropped it.",
		)


def _view_select_js():
	path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/list_view_select.js"
	return path.read_text(encoding="utf-8")


class TestDokosListLayoutActiveLabel(FrappeTestCase):
	"""@dokos: the view-switcher trigger shows the active saved-layout name.

	Origin 4b61cd0357 ("show active filter label on btn when applying saved filter"): the
	fork surfaces the *active layout* in the header control instead of a static label.
	Upstream shows only the view/group name.

	The control has moved three times and the behaviour must move with it. It started on
	the ``Saved Filters`` selector in ``list_filter.js``; the List Filter -> List Layout
	rewrite (#40105) moved it to ``list_filter_menu.update_active_filter_label()``; the
	espresso-button migration (#40957) moved the write into the ``.es-button__label`` span;
	and the single-dropdown consolidation (#41261) deleted the Saved Layouts inner-group
	button altogether, folding it into ``ListViewSelect`` — that port dropped the method
	*and* its ``// @dokos`` block. The behaviour survives only if the switcher trigger
	itself renders the active layout label, so this guard now reads
	``list_view_select.js``: ``get_trigger_label()`` must prefer
	``list_filter.active_layout_label`` over the plain view label, ``refresh_trigger()``
	must exist and be called by ``list_filter_menu.js`` when the layout changes, and both
	sides must stay ``@dokos``-marked.
	"""

	def _menu_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/list_filter/list_filter_menu.js"
		return path.read_text(encoding="utf-8")

	def test_trigger_label_prefers_active_layout_label(self):
		self.assertRegex(
			_view_select_js(),
			r"active_layout_label[\s\S]{0,200}default_layout_label",
			"@dokos: the view-switcher trigger must show the ACTIVE SAVED LAYOUT name "
			"(list_filter.active_layout_label, when it differs from the default) instead of "
			"the static view label — origin 4b61cd0357.",
		)

	def test_trigger_refresh_hook_defined_and_called(self):
		self.assertIn(
			"refresh_trigger()",
			_view_select_js(),
			"@dokos: ListViewSelect.refresh_trigger() was dropped — the switcher trigger can "
			"no longer follow the active layout at runtime (origin 4b61cd0357).",
		)
		self.assertIn(
			"refresh_trigger?.()",
			self._menu_js(),
			"@dokos: list_filter_menu.js must call views_list.refresh_trigger() when a layout "
			"is selected or restored, else the switcher keeps showing a stale label "
			"(origin 4b61cd0357).",
		)

	def test_active_label_keeps_dokos_marker(self):
		self.assertRegex(
			_view_select_js(),
			r"@dokos[\s\S]{0,700}active_layout_label",
			"@dokos marker on the active-layout-label behaviour was dropped — the next "
			"refactor will silently simplify it back to the plain view label "
			"(origin 4b61cd0357).",
		)
		self.assertRegex(
			self._menu_js(),
			r"@dokos[\s\S]{0,200}refresh_trigger\?\.\(\)",
			"@dokos marker on the refresh_trigger() call sites was dropped (origin 4b61cd0357).",
		)


class TestDokosViewSwitcherPlanningView(FrappeTestCase):
	"""@dokos: the Planning view row is gated on ``meta.get_views_of_doctype``.

	``Planning`` is a fork-only list view (origin 5de3acc0e3, "Refresh desk UI and system
	web pages"): it is appended to ``frappe.views.view_modes`` and offered only for
	doctypes that actually declare it, resolved through the fork method
	``frappe.model.get_views_of_doctype`` (origin 65cba236e0). That made the old
	``setup_views()`` ``async`` — it awaited ``available_views`` once at construction.

	The single-dropdown consolidation (#41261) rewrote the view table into a *synchronous*
	``get_views()`` and moved it behind a per-open call, but left the fork's
	``condition: available_views.includes("Planning")`` line in place with nothing defining
	``available_views``. The bundle is an ES module (strict mode), so that is a
	``ReferenceError`` on the very first call — thrown out of ``get_view_options()``, i.e.
	the view switcher fails to open on EVERY list view of EVERY doctype, not just the
	planning-enabled ones. Restored by making ``get_views()`` async again over a cached
	``get_available_views()`` (``frappe.ui.Dropdown`` resolves promise-valued options).

	This guard fails if ``available_views`` is read without being resolved.
	"""

	def test_planning_condition_present(self):
		self.assertIn(
			'available_views.includes("Planning")',
			_view_select_js(),
			"@dokos: the Planning view row must stay gated on the doctype's declared views "
			"(origin 5de3acc0e3 / 65cba236e0).",
		)

	def test_available_views_is_resolved_not_dangling(self):
		source = _view_select_js()
		self.assertIn(
			"get_views_of_doctype",
			source,
			"@dokos: `available_views` is read by the Planning condition but nothing resolves "
			"it via frappe.model.get_views_of_doctype — that is a ReferenceError on every "
			"view-switcher open, for every doctype (origin 65cba236e0).",
		)
		self.assertRegex(
			source,
			r"const available_views = await ",
			"@dokos: `available_views` must be awaited inside get_views() before the Planning "
			"condition reads it; a synchronous get_views() leaves it dangling.",
		)
		self.assertRegex(
			source,
			r"async get_view_options\(\)[\s\S]{0,120}await this\.get_views\(\)",
			"@dokos: get_view_options() must await get_views() — get_views() is async because "
			"the Planning condition needs get_views_of_doctype (origin 65cba236e0). Without "
			"the await, `views[view]` reads properties off a Promise and no row renders.",
		)


class TestDokosViewSwitcherCustomViews(FrappeTestCase):
	"""@dokos: apps can register extra list views, and they show in the switcher.

	``frappe.views.registerCustomListView(label, route, icon, viewClass)`` (origin
	990b612c42) is a fork-only registry — upstream frappe has no equivalent. It records the
	view in ``frappe.views.custom_views``, registers the route, and keys
	``BaseList.icon_map`` **by the registered label** (not by the title-cased route key).
	``setup_views()`` merged that registry into the view table and appended each key to the
	view modes before rendering.

	The single-dropdown consolidation (#41261) rewrote the render loop to iterate
	``frappe.views.view_modes`` against a fixed table, dropping the merge — while keeping
	both the ``registerCustomListView`` definition and the ``custom_views`` lookup in
	``set_current_view()``. Nothing crashes: a registered view stays reachable by URL and
	renders correctly, it just vanishes from the switcher, so no user can get to it. That
	is Mode B — silent, and invisible to upstream tests. Restored, including the
	label-keyed icon/label lookup.
	"""

	def test_custom_views_merged_into_switcher(self):
		self.assertRegex(
			_view_select_js(),
			r"Object\.entries\(frappe\.views\.custom_views \|\| \{\}\)",
			"@dokos: views registered via frappe.views.registerCustomListView must be merged "
			"into the view switcher's rows, else they disappear from the UI while staying "
			"reachable by URL (origin 990b612c42).",
		)

	def test_custom_view_rows_resolved_by_label(self):
		self.assertRegex(
			_view_select_js(),
			r"const key = config\.label \|\| view;[\s\S]{0,400}this\.icon_map\[key\]",
			"@dokos: registerCustomListView keys BaseList.icon_map by the registered LABEL, "
			"not by the title-cased route key — the switcher row must resolve its label and "
			"icon through `config.label` or custom views lose their icon (origin 990b612c42).",
		)


class TestDokosViewSelectGroupPlaceholder(FrappeTestCase):
	"""@dokos: the legacy navbar dropdown group label is the bare view name.

	``setup_dropdown_in_navbar()`` labels its inner-button group with ``__(view)``, where
	upstream uses ``__("Select {0}", [__(view)])`` — the fork's page header has no room for
	the verb. The one-line ``// @dokos`` marker was on that assignment.

	The single-dropdown consolidation (#41261) moved the method into a "legacy API kept for
	compatibility" block at the bottom of the file and, in doing so, re-pasted upstream's
	``"Select {0}"`` form and dropped the marker — a straight upstream-revert of a fork
	line while it was being relocated.
	"""

	def test_placeholder_is_bare_view_name(self):
		source = _view_select_js()
		self.assertRegex(
			source,
			r"let placeholder = __\(view\); // @dokos",
			"@dokos: setup_dropdown_in_navbar() must label the group with `__(view)`, not "
			'upstream\'s `__("Select {0}", [__(view)])`.',
		)
		self.assertNotIn(
			'__("Select {0}", [__(view)])',
			source,
			"upstream's `Select {0}` group label was restored over the dokos bare view name.",
		)


class TestDokosKanbanWatcherTeardown(FrappeTestCase):
	"""@dokos: the Kanban board tears down its store watchers when it is replaced.

	The Kanban ``store`` is a module-level singleton shared by every board instance (vuex
	until the pinia port #41170, whose ``watch_store()`` adapter keeps the same semantics),
	so a store watcher registered by a board outlives the board itself. Two fork commits fixed
	the resulting leak: 9c8e3aac3e ("unsubscribe store watchers to stop memory leak on
	re-render") introduced ``self.unwatchers`` / per-column ``self.unwatch``, and 8a5d1abc87
	("tear down watchers of replaced board instances") added the module-level ``active_board``
	handle so an *abandoned* board (re-render, or switching boards) is torn down too.
	Upstream has no equivalent — none of it carries an ``@dokos`` marker on the call sites.

	The Kanban pagination port (#40343) rewrote this region against upstream's copy: it
	resurrected upstream's pre-fix ``columns_unwatcher`` variable and dropped the
	``let active_board`` declaration, the ``self.teardown()`` definition, the column
	teardown in ``make_columns()`` and the column's ``self.unwatch`` handle — while *keeping*
	the ``active_board && active_board.teardown()`` call site (Mode A). Since the bundle is an
	ES module (strict mode), reading the undeclared ``active_board`` raises
	``ReferenceError: active_board is not defined`` on the very first ``init()`` — the board
	does not render at all. Restored + re-tagged; this guard reads the JS on disk.
	"""

	def _board_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/kanban/kanban_board.bundle.js"
		return path.read_text(encoding="utf-8")

	def test_active_board_is_declared_not_just_used(self):
		js = self._board_js()
		self.assertRegex(
			js,
			r"let\s+active_board\s*=\s*null",
			"@dokos: the `let active_board` declaration was dropped while "
			"`active_board.teardown()` is still called — the bundle is an ES module (strict "
			"mode), so this is a ReferenceError on the first board render, not just a leak "
			"(origin 8a5d1abc87).",
		)

	def test_board_teardown_is_defined(self):
		self.assertRegex(
			self._board_js(),
			r"self\.teardown\s*=\s*function",
			"@dokos: KanbanBoard.teardown() was dropped but init() still calls "
			"`active_board.teardown()` -> TypeError when a board is re-rendered or switched "
			"(origin 8a5d1abc87).",
		)

	def test_teardown_releases_board_and_column_watchers(self):
		js = self._board_js()
		teardown = re.search(r"self\.teardown\s*=\s*function[\s\S]{0,400}?\n\t\t\};", js)
		self.assertIsNotNone(teardown, "@dokos: KanbanBoard.teardown() was dropped.")
		body = teardown.group(0)
		self.assertIn(
			"self.unwatchers.forEach",
			body,
			"@dokos: teardown() must release the board-level store watchers (origin 9c8e3aac3e).",
		)
		self.assertIn(
			"column.unwatch",
			body,
			"@dokos: teardown() must release the per-column store watchers (origin 9c8e3aac3e).",
		)

	def test_column_exposes_unwatch_handle(self):
		self.assertRegex(
			self._board_js(),
			r"self\.unwatch\s*=\s*(?:store\.watch|watch_store)\(",
			"@dokos: KanbanBoardColumn must keep the `self.unwatch = watch_store(...)` handle — "
			"teardown()/make_columns() call it to unsubscribe a replaced column from the shared "
			"singleton store (origin 9c8e3aac3e; store.watch became the watch_store adapter in "
			"the vuex->pinia port #41170). A bare `watch_store(...)` can never be "
			"released, so every rebuild leaves a watcher rendering into detached DOM.",
		)

	def test_make_columns_unwatches_before_rebuild(self):
		self.assertRegex(
			self._board_js(),
			r"self\.columns\.forEach\(\(column\)\s*=>\s*column\.unwatch",
			"@dokos: make_columns() must unwatch the columns it is about to destroy (origin 9c8e3aac3e).",
		)

	def test_upstream_pre_fix_columns_unwatcher_not_resurrected(self):
		"""The pre-fix upstream variable is the tell that this region was re-based on upstream."""
		self.assertNotIn(
			"columns_unwatcher",
			self._board_js(),
			"upstream's pre-fix `columns_unwatcher` was reintroduced — it was deleted by "
			"9c8e3aac3e and replaced by self.unwatchers/active_board. Its presence means the "
			"watcher-teardown region was overwritten with upstream's copy.",
		)


class TestDokosKanbanIndicatorDefault(FrappeTestCase):
	"""@dokos: an unset Kanban column indicator defaults to *beige*, not upstream's gray.

	``Beige`` is a fork-only indicator (origin d3260d1bf0): it is the ``default`` of
	``Kanban Board Column.indicator``, an extra entry in that field's ``options``, and
	``--bg-beige`` is defined in the dodock stylesheet. Upstream knows only gray.

	The pagination port (#40343) added three *new* default sites, all written against
	upstream and all falling back to ``"gray"``: ``map_kanban_board_columns()`` (new),
	the ``make_columns()`` fast path (new) and ``apply_column_indicator()`` (new). The
	pre-existing ``|| "beige"`` line kept its ``// @dokos`` marker and so passed a marker
	grep — but ``map_kanban_board_columns()`` runs *upstream* of it and coerces the value
	to ``"gray"`` first, leaving the marked line inert (Mode B: the marker survives, the
	behaviour does not). Columns render gray instead of beige.

	The dot-indicator port (#41807) re-dropped the ``apply_column_indicator()`` fallback to
	``"gray"`` *and* changed how the indicator is rendered: the column is no longer tinted
	with ``--bg-<indicator>``; a ``.kanban-col-dot indicator <indicator>`` dot is drawn
	instead. That mechanism only renders colours listed in ``$indicator-colors``, and
	``beige`` was not one of them (upstream has no beige) — so the fork's *default* column
	indicator became an invisible transparent dot. ``beige`` therefore has to be a
	first-class indicator colour pair (``--bg-beige`` + ``--text-on-beige``), not just a
	background token.
	"""

	KANBAN_JS = (
		"public/js/frappe/views/kanban/kanban_board.bundle.js",
		"public/js/frappe/views/kanban/kanban_view.js",
	)

	def _kanban_js(self):
		root = Path(frappe.get_app_path("frappe"))
		return {rel: (root / rel).read_text(encoding="utf-8") for rel in self.KANBAN_JS}

	def _scss(self, rel):
		return (Path(frappe.get_app_path("frappe")) / "public" / "scss" / rel).read_text(encoding="utf-8")

	def test_doctype_default_indicator_is_beige(self):
		meta = frappe.get_meta("Kanban Board Column")
		field = meta.get_field("indicator")
		self.assertEqual(
			field.default,
			"Beige",
			"@dokos: Kanban Board Column.indicator must default to Beige (origin d3260d1bf0) — "
			"the JS fallbacks mirror this default.",
		)
		self.assertIn(
			"Beige",
			(field.options or "").split("\n"),
			"@dokos: the fork-only `Beige` indicator option was dropped from the DocType.",
		)

	def test_no_upstream_gray_indicator_fallback(self):
		for rel, js in self._kanban_js().items():
			with self.subTest(file=rel):
				self.assertNotRegex(
					js,
					r"\|\|\s*\"gray\"",
					f"@dokos: {rel} falls back to upstream's `gray` for an unset column "
					"indicator. The fork default is beige (Kanban Board Column.indicator "
					'default="Beige", --bg-beige in scss/dodock) — origin d3260d1bf0.',
				)

	def test_beige_fallback_present_in_both_files(self):
		for rel, js in self._kanban_js().items():
			with self.subTest(file=rel):
				self.assertRegex(
					js,
					r"\|\|\s*\"beige\"",
					f'@dokos: {rel} lost its `|| "beige"` column-indicator fallback (origin d3260d1bf0).',
				)

	def test_column_mapping_keeps_dokos_marker(self):
		"""map_kanban_board_columns() is the site that silently defeats the other fallback."""
		self.assertRegex(
			self._kanban_js()["public/js/frappe/views/kanban/kanban_view.js"],
			r"@dokos[\s\S]{0,300}?indicator:\s*col\.indicator\s*\|\|\s*\"beige\"",
			"@dokos marker on map_kanban_board_columns()'s indicator fallback was dropped. It "
			"must stay tagged: this mapping runs before kanban_board.bundle.js's own "
			'`|| "beige"` fallback, so an untagged `|| "gray"` here silently defeats it.',
		)

	def test_beige_is_a_registered_indicator_colour(self):
		"""The dot renderer (#41807) only paints colours present in `$indicator-colors`."""
		for rel in ("common/indicator.scss", "desk/dark.scss"):
			with self.subTest(file=rel):
				colors = re.search(r"\$indicator-colors:([^;]+);", self._scss(rel))
				self.assertIsNotNone(colors, f"$indicator-colors not found in {rel}")
				self.assertIn(
					"beige",
					[c.strip() for c in colors.group(1).replace("\n", " ").split(",")],
					f"@dokos: `beige` was dropped from $indicator-colors in {rel}. The kanban "
					"column indicator is rendered as `.indicator.beige` (#41807); without an "
					"entry in this list the rule does not exist and the fork's *default* column "
					"indicator renders as a transparent dot (origin d3260d1bf0).",
				)

	def test_beige_indicator_colour_pair_is_defined(self):
		"""`.indicator.<c>` needs the --bg-<c> / --text-on-<c> pair, not just --bg-."""
		css_vars = self._scss("dodock/css_variables.scss")
		for token in ("--bg-beige", "--text-on-beige"):
			with self.subTest(token=token):
				self.assertEqual(
					len(re.findall(rf"{token}\s*:", css_vars)),
					2,
					f"@dokos: {token} must be defined for both the light and the dark dodock "
					"theme. `beige` is a fork-only indicator colour pair; --text-on-beige is "
					"the colour of the kanban column dot (#41807), --bg-beige its fill.",
				)


class TestDokosDeskTheme(FrappeTestCase):
	"""@dokos: the desk bundle must keep loading the dokos (dodock) desk theme.

	The Espresso migration (#40139) replaced only the badge components via
	espresso_components.scss but dropped ``@import "./dokos-desk.scss"`` from the desk
	bundle, orphaning all 33 ``dodock/*`` partials (fonts, controls, sidebar, navbar,
	workspace, forms, grid, report…). The dodock theme is not retired (login.bundle.scss
	still uses ``dodock/css_variables``), so the import must stay. The same PR also stripped
	the ``// @dokos`` markers off the ``$danger`` / ``$light-yellow`` Bootstrap-bridge values
	in espresso/_colors.scss while keeping the values; both are consumed by desk SCSS.

	#40755 ("generic utilities") rewrote the bundle tail again and re-dropped BOTH the
	dokos-desk import and the tomorrow-night-blue highlight theme (reverting to the
	non-existent tomorrow.css → build breakage, originally fixed in 542adb754d). This guard
	fails if the desk theme is dropped, the highlight theme regresses to tomorrow.css, or
	those bridge values change again.
	"""

	@property
	def _scss_dir(self) -> Path:
		return Path(frappe.get_app_path("frappe")) / "public/scss"

	def test_desk_bundle_uses_shipping_highlight_theme(self):
		# highlight.js v11 does NOT ship tomorrow.css; importing it breaks the build.
		# The dokos code-highlight theme is tomorrow-night-blue.css (fixed in 542adb754d,
		# re-broken by #40755 which reverted to the non-existent tomorrow.css).
		bundle = (self._scss_dir / "desk.bundle.scss").read_text(encoding="utf-8")
		self.assertIn(
			"highlight.js/styles/tomorrow-night-blue.css",
			bundle,
			"@dokos: desk.bundle.scss must import the tomorrow-night-blue.css highlight theme.",
		)
		self.assertNotIn(
			"highlight.js/styles/tomorrow.css",
			bundle,
			"@dokos: tomorrow.css does not ship in highlight.js v11 — importing it breaks the "
			"production build (regressed by #40755, originally fixed in 542adb754d).",
		)
		# The imported highlight theme file must actually exist on disk.
		theme = self._scss_dir.parent / "node_modules/highlight.js/styles/tomorrow-night-blue.css"
		self.assertTrue(
			theme.exists(),
			"@dokos: the tomorrow-night-blue.css highlight theme is missing from highlight.js.",
		)

	def test_dokos_desk_aggregates_functional_dodock_partials(self):
		dokos_desk = self._scss_dir / "dokos-desk.scss"
		self.assertTrue(dokos_desk.exists(), "@dokos: dokos-desk.scss is missing.")
		content = dokos_desk.read_text(encoding="utf-8")
		# A spread of *functional* partials (not pure branding) Espresso does not replace.
		for partial in ("dodock/sidebar", "dodock/navbar", "dodock/workspace", "dodock/forms", "dodock/grid"):
			self.assertIn(
				partial,
				content,
				f"@dokos: dokos-desk.scss must aggregate {partial} (dokos desk styling Espresso "
				"does not replace).",
			)


class TestDokosWebsiteBundleScss(FrappeTestCase):
	"""@dokos: website/index.scss must keep its fork-only `// @dokos` imports — tag included.

	The website twin of :class:`TestDokosDeskTheme`. website/index.scss is a flat aggregator
	the fork extends with imports upstream's website bundle does not have: the Inter webfont,
	the design tokens (``common/css_variables`` — ``$input-height``, ``--padding-*``; upstream
	only loads these in the *desk* bundle), ``calendar-base`` and ``web_sidebar``.

	This guard asserts the **marker**, not just the import, because that is what the real
	regression looked like: the toast port (bec5191ab06446) rewrote

	    @import "../common/css_variables"; // @dokos   ->   @import "../common/css_variables.scss";

	while removing the neighbouring ``@import "../desk/toast"``. The import survived, so
	nothing broke — the styles still loaded and every test still passed. Only the ``// @dokos``
	tag was gone, which is precisely how a fork specificity dies: the next refactor sees an
	untagged, upstream-looking line and "simplifies" it away for real. A test asserting only
	that the import is *present* would have passed before and after the bug, so it must assert
	the tag.
	"""

	# `@import "<path>";` optionally with a `.scss` suffix, capturing the rest of the line.
	@staticmethod
	def _import_line(source: str, path: str) -> str | None:
		pattern = re.compile(r'^\s*@import\s+"' + re.escape(path) + r'(?:\.scss)?"\s*;(.*)$', re.M)
		match = pattern.search(source)
		return match.group(1) if match else None

	# Imports the fork adds to the website bundle; each must stay AND stay tagged.
	FORK_ONLY_IMPORTS = (
		"/assets/frappe/css/fonts/inter/inter.css",
		"../common/css_variables",
		"../calendar-base",
		"web_sidebar",
	)

	def _website_index(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/scss/website/index.scss"
		return path.read_text(encoding="utf-8")

	def test_website_bundle_keeps_fork_only_imports(self):
		source = self._website_index()
		for path in self.FORK_ONLY_IMPORTS:
			self.assertIsNotNone(
				self._import_line(source, path),
				f'@dokos: website/index.scss must @import "{path}" — it is a fork-only import '
				"that exists in no upstream website bundle, so a port written against upstream's "
				"file silently drops it.",
			)

	def test_website_bundle_fork_imports_keep_dokos_marker(self):
		source = self._website_index()
		for path in self.FORK_ONLY_IMPORTS:
			trailer = self._import_line(source, path)
			self.assertIsNotNone(trailer, f'@dokos: website/index.scss must @import "{path}".')
			self.assertIn(
				"@dokos",
				trailer,
				f'@dokos: the `@import "{path}"` line in website/index.scss must keep its '
				"`// @dokos` marker. Dropping the tag leaves the import looking like plain "
				"upstream code, and the next refactor removes it for real.",
			)

	def test_website_read_mode_keeps_fork_surface_declarations(self):
		# @dokos: the #42926 port dropped upstream's heading-margin block from
		# `.ql-editor.read-mode` and took the two neighbouring fork-only declarations with it.
		match = re.search(r"^\.ql-editor\.read-mode\s*\{(.*?)^\}", self._website_index(), re.M | re.S)
		self.assertIsNotNone(match, "@dokos: website/index.scss must keep its `.ql-editor.read-mode` rule.")
		body = match.group(1)
		for declaration in ("background-color: transparent;", "overflow: hidden;"):
			line = next((ln for ln in body.splitlines() if declaration in ln), None)
			self.assertIsNotNone(
				line,
				f"@dokos: website/index.scss `.ql-editor.read-mode` must keep `{declaration}` — "
				"upstream has no such declaration, so ports drop it.",
			)
			self.assertIn(
				"@dokos", line, f"@dokos: `{declaration}` in `.ql-editor.read-mode` must stay tagged."
			)


class TestDokosDeskBundleJs(FrappeTestCase):
	"""@dokos: desk.bundle.js must keep its fork-only imports, and every import must resolve.

	The JS twin of :class:`TestDokosDeskTheme`. desk.bundle.js is a flat aggregator that
	upstream rewrites often, and it carries fork-only entries (``list_dashboard``,
	``multi_options_dialog``, ``document_timeline``, ``dynamic_links_cards``,
	``desktop/launchpad``…) that exist in no upstream bundle — a port written against
	upstream's file drops them, and the feature silently never loads.

	The resolvability guard covers the other half: a cherry-picked upstream commit drags in
	an ``import`` of a module added by a *sibling* commit that was never ported, so the path
	points at nothing. esbuild cannot resolve it and the **whole desk bundle fails to
	build** — not a runtime edge case, a hard build break. The skeleton/divider port
	(87a11d632be827) shipped exactly this: it imported ``components/badge.js`` and (via the
	new components) ``components/utils.js``, both introduced by 42611aa595, which was not in
	the branch's base.
	"""

	# A static, relative ES import: `import "./x.js"` or `import y from "./x.js"`.
	RELATIVE_IMPORT = re.compile(r'^\s*import\s+(?:[^"\';]*?\s+from\s+)?"(\./[^"]+)"', re.M)

	@property
	def _js_dir(self) -> Path:
		return Path(frappe.get_app_path("frappe")) / "public/js"

	def _bundle(self) -> str:
		return (self._js_dir / "desk.bundle.js").read_text(encoding="utf-8")

	def test_desk_bundle_js_keeps_dokos_imports(self):
		bundle = self._bundle()
		# Fork-only modules: present in no upstream desk bundle, tagged `// @dokos` inline.
		for module in (
			"./frappe/ui/list_dashboard.js",
			"./frappe/form/multi_options_dialog.js",
			"./frappe/ui/document_timeline.js",
			"./frappe/ui/dynamic_links_cards.js",
			"./frappe/ui/desktop/launchpad.js",
		):
			self.assertIn(
				module,
				bundle,
				f"@dokos: desk.bundle.js must import {module} — it is a dokos-only desk feature "
				"that exists in no upstream bundle, so an upstream port silently drops it.",
			)

	def test_desk_bundle_js_imports_resolve(self):
		# Walk the whole module graph, not just the bundle's own imports: the dangling
		# import is as often one level down (skeleton.js -> ./utils.js) as in the bundle
		# itself (desk.bundle.js -> ./components/badge.js). The 87a11d632be827 port had both.
		def resolve(source: Path, specifier: str) -> Path | None:
			# esbuild's resolution order for a relative specifier. desk.bundle.js and its
			# graph import nothing but relative paths, so the bare-package case can't arise.
			target = (source.parent / specifier).resolve()
			for candidate in (target, target.with_suffix(target.suffix + ".js"), target / "index.js"):
				if candidate.exists():
					return candidate
			return None

		seen: set[Path] = set()
		unresolved: list[str] = []
		queue = [self._js_dir / "desk.bundle.js"]
		while queue:
			module = queue.pop()
			if module in seen or module.suffix != ".js":
				continue
			seen.add(module)
			source = module.read_text(encoding="utf-8", errors="ignore")
			for specifier in self.RELATIVE_IMPORT.findall(source):
				resolved = resolve(module, specifier)
				if resolved is None:
					unresolved.append(f"{module.relative_to(self._js_dir)} -> {specifier}")
				else:
					queue.append(resolved)

		self.assertEqual(
			unresolved,
			[],
			"@dokos: the desk bundle imports modules that do not exist on disk: "
			f"{unresolved}. esbuild cannot resolve them and the ENTIRE desk bundle fails to "
			"build. This is the signature of a cherry-pick that dragged an import in from an "
			"unported sibling commit — port the missing commit rather than deleting the import.",
		)


class TestDokosDesktopOpenCount(FrappeTestCase):
	"""@dokos: Workspace._prepare_item() attaches an ``open_count`` to DocType items.

	The ``# @dokos`` block in ``desk/desktop.py`` (``if item.link_type == "DocType":
	item["open_count"] = get_notification_for_doctype(name)``) relies on a module-level
	``from frappe.desk.notifications import get_notification_for_doctype  # @dokos`` import.
	The workspace/sidebar redesign (branch ft-pr-39927) rewrote the import block and dropped
	that import while leaving the call site in place -> ``NameError`` the moment a desktop /
	onboarding item of ``link_type == "DocType"`` is prepared. Restored + re-tagged; this
	guard exercises the exact path so the next import-block cleanup cannot re-drop it.
	"""

	def test_prepare_item_computes_open_count_for_doctype(self):
		from types import SimpleNamespace

		from frappe.desk.desktop import Workspace

		# dependencies=None and onboard=0 mean _prepare_item never touches `self`, so a bare
		# object is enough — this isolates the get_notification_for_doctype() call (line ~182).
		item = frappe._dict(
			{
				"dependencies": None,
				"link_type": "DocType",
				"link_to": "User",
				"onboard": 0,
				"label": "User",
				"name": "User",
			}
		)

		# Would raise NameError if the `# @dokos` import were dropped again.
		Workspace._prepare_item(SimpleNamespace(), item)

		self.assertIn(
			"open_count",
			item,
			"@dokos: DocType desktop items must get an open_count via "
			"get_notification_for_doctype() — the import was dropped by the ft-pr-39927 redesign.",
		)


class TestDokosTimelineEmailStatusBadge(FrappeTestCase):
	"""@dokos: the timeline email-delivery-status badge hides its text on mobile.

	The badge is a fork feature (origin ce732b02a0, "feat: Show email status in message
	box"): ``_doc_status`` / ``_doc_status_indicator`` are set by form_timeline.js and
	rendered in timeline_message_box.html. It carries no ``@dokos`` marker, so it is the
	classic silent-drift target — the es-badge -> ``frappe.ui.badge`` migration moved the
	markup to the shared helper and dropped the ``<span class="hidden-xs small">`` wrapper
	around the label.

	The wrapper is deliberate: the timeline actions row is cramped on phones, so only the
	coloured pill (plus its tooltip) shows there and the status text is hidden. Without it
	the full text ("Scheduled", "Sent", ...) renders on mobile and crowds the row.

	Two things have to hold, so both are guarded — asserting only the call site would let a
	refactor drop ``label_class`` support from badge.js and silently ignore the option.
	"""

	def test_timeline_badge_hides_status_text_on_mobile(self):
		template = (
			Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/templates/timeline_message_box.html"
		)
		source = template.read_text(encoding="utf-8")
		self.assertRegex(
			source,
			r"label_class:\s*[\"']hidden-xs small[\"']",
			"@dokos: the email-status badge must pass label_class='hidden-xs small' so the "
			"status text stays hidden on mobile while the coloured pill remains visible "
			"(origin ce732b02a0).",
		)

	def test_badge_helper_applies_label_class(self):
		# The ft-pr-43679 port (#43679, "truncate badge labels") rewrote badge_html's label
		# span and dropped label_class while the call site above stayed in place.
		badge_js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/components/badge.js"
		source = badge_js.read_text(encoding="utf-8")
		body = source.split("function badge_html", 1)[1].split("\n}\n", 1)[0]
		self.assertTrue(
			"opts.label_class" in body,
			"@dokos: badge_html() must apply opts.label_class to the label span, otherwise the "
			"timeline email-status badge's 'hidden-xs small' is silently ignored.",
		)


class TestDokosBreadcrumbDeskLauncher(FrappeTestCase):
	"""@dokos: the home breadcrumb is a desk-launcher toggle, not a link to /desk.

	Every page trail opens on a house crumb (``li.desk-icon``) whose click toggles
	``frappe.desktop_launcher`` (launchpad.js) — the launcher's only entry point. Upstream has
	no such crumb.

	Twice dropped by ports:

	* the workspace-rail port (#40829) deleted ``clear()``'s house crumb and
	  ``setup_desk_icon_handler()`` but kept the call in ``update()`` — a TypeError on every
	  route change (Mode A);
	* the page-scoped breadcrumbs port (#43248, !11321) moved all rendering from
	  ``views/breadcrumbs.js`` into ``frappe.ui.Page.render_breadcrumbs()`` and replaced
	  breadcrumbs.js with upstream's verbatim, so the house crumb silently vanished — no error,
	  the launcher simply became unreachable.

	The crumb now lives in ``page.js``: ``render_breadcrumbs()`` prepends
	``get_desk_icon_breadcrumb()`` at paint time. Guarded as a pair (call site + definition),
	plus the handler's target.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe"
		cls.page = (js / "ui/page.js").read_text(encoding="utf-8")
		cls.launchpad = (js / "ui/desktop/launchpad.js").read_text(encoding="utf-8")
		cls.legacy = (js / "views/breadcrumbs.js").read_text(encoding="utf-8")

	def _method(self, source: str, name: str) -> str:
		"""Body of the class method ``name`` in ``source`` (up to the next tab-level method)."""
		match = re.search(rf"^\t{name}\([^)]*\) \{{\n(.*?)^\t\}}", source, re.M | re.S)
		self.assertIsNotNone(match, f"@dokos: {name}() must stay defined in frappe.ui.Page.")
		return match.group(1)

	def test_every_trail_opens_on_the_desk_icon(self):
		render = self._method(self.page, "render_breadcrumbs")
		self.assertIn(
			"this.get_desk_icon_breadcrumb()",
			render,
			"@dokos: render_breadcrumbs() must prepend the house crumb — it is the only entry "
			"point to the desktop launcher overlay.",
		)
		self.assertIn(
			'addClass("desk-icon")',
			render,
			"@dokos: the house crumb's <li> must carry .desk-icon (styles and Cypress rely on it).",
		)

	def test_desk_icon_toggles_the_desktop_launcher(self):
		crumb = self._method(self.page, "get_desk_icon_breadcrumb")
		self.assertIn('prefix: "house"', crumb)
		self.assertIn(
			"frappe.desktop_launcher.toggle()",
			crumb,
			"@dokos: clicking the house crumb must toggle frappe.desktop_launcher (launchpad.js) "
			"instead of navigating to /desk.",
		)
		self.assertRegex(
			self.launchpad,
			r"frappe\.desktop_launcher = \{[\s\S]*?\n\ttoggle\(\) \{",
			"@dokos: launchpad.js must keep frappe.desktop_launcher.toggle().",
		)

	def test_legacy_append_returns_the_crumb(self):
		body = self._method(self.legacy, "append_breadcrumb_element")
		self.assertRegex(
			body,
			r"return frappe\.get_current_page\(\)\?\.\$breadcrumbs\?\.children\(\)\.last\(\)\[0\]",
			"@dokos: frappe.breadcrumbs.append_breadcrumb_element() returns the appended <li>.",
		)


class TestDokosLaunchpadDesktopIconTemplate(FrappeTestCase):
	"""@dokos: the launchpad renders the shared ``desktop_icon`` template and indexes into it.

	``frappe/public/js/frappe/ui/desktop/desktop.js`` (the desktop launchpad overlay, reached
	from the house breadcrumb — see :class:`TestDokosBreadcrumbDeskLauncher`) is fork-only:
	it exists in no upstream frappe. It renders ``frappe.render_template("desktop_icon", ...)``
	— a template upstream *does* own — and then reads its caption area **positionally**, as
	``this.icon.get(0).children[1]``.

	That makes the tile template a shared contract with exactly one upstream consumer
	(``frappe/desk/page/desktop/desktop.js``, the apps page) and one invisible fork consumer.
	Every upstream change to the template is written, and compensated, against the apps page
	alone. ft-pr-43147 ("clever tooltips", !11155) is the shape: it stripped the tile's
	self-contained ``data-toggle="tooltip" data-original-title=...`` from ``.icon-title`` and
	moved the affordance into a ``frappe.ui.Tooltip.delegate(this.page.body, ".icon-title")``
	call placed in the apps page's constructor. Nothing throws and no marker is dropped
	(Mode B) — the second consumer simply never gets the behaviour back.

	Guarded as a pair, because either half alone is vacuous:

	* the launchpad must keep rendering ``desktop_icon`` (if it forks its own template, the
	  structural guard below is guarding a template nobody reads);
	* ``.desktop-icon`` must keep exactly ``.icon-link`` then ``.icon-caption`` as its two
	  element children, because ``children[1]`` is a position, not a selector — inserting or
	  reordering a child of the tile hands the launchpad the wrong node with no error at all.
	"""

	# `{% if %}` / `{{ ... }}` / `{%= ... %}` — the template's JS tags, stripped so the rest
	# parses as HTML. Both branches of an `if` survive, which is what we want: a child added
	# inside a conditional still counts as a child.
	TEMPLATE_TAG = re.compile(r"\{[%{].*?[%}]\}", re.S)
	VOID_TAGS = frozenset(
		{"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source"}
	)

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		root = Path(frappe.get_app_path("frappe")) / "public/js"
		cls.launchpad = (root / "frappe/ui/desktop/desktop.js").read_text(encoding="utf-8")
		cls.template = (root / "frappe/ui/desktop_icon.html").read_text(encoding="utf-8")

	def _tile_children(self) -> list[tuple[str, str]]:
		"""The (tag, class) of every element child of the template's root ``.desktop-icon``."""
		from html.parser import HTMLParser

		void_tags = self.VOID_TAGS

		class TileParser(HTMLParser):
			def __init__(self):
				super().__init__(convert_charrefs=True)
				self.depth = 0
				self.children: list[tuple[str, str]] = []

			def _record(self, tag, attrs):
				if self.depth == 1:
					self.children.append((tag, dict(attrs).get("class", "")))

			def handle_starttag(self, tag, attrs):
				self._record(tag, attrs)
				if tag not in void_tags:
					self.depth += 1

			def handle_startendtag(self, tag, attrs):
				self._record(tag, attrs)

			def handle_endtag(self, tag):
				if tag not in void_tags:
					self.depth -= 1

		parser = TileParser()
		parser.feed(self.TEMPLATE_TAG.sub("", self.template))
		return parser.children

	def test_launchpad_renders_the_shared_desktop_icon_template(self):
		self.assertIn(
			'frappe.render_template("desktop_icon"',
			self.launchpad,
			"@dokos: the launchpad (ui/desktop/desktop.js) must keep rendering the shared "
			"`desktop_icon` template — it is the fork-only second consumer of the tile that "
			"frappe/desk/page/desktop/desktop.js also renders.",
		)

	def test_launchpad_reads_the_caption_positionally(self):
		self.assertIn(
			"this.icon.get(0).children[1]",
			self.launchpad,
			"@dokos: the launchpad reads `.icon-caption` as the second element child of the "
			"tile. If that read moves or changes shape, update this guard with it — do not "
			"drop the guard, the positional contract is what makes the tile fragile.",
		)

	def test_desktop_icon_tile_keeps_its_two_children_in_order(self):
		self.assertEqual(
			[(tag, css) for tag, css in self._tile_children()],
			[("a", "icon-link"), ("div", "icon-caption")],
			"@dokos: `.desktop-icon` must keep exactly `.icon-link` then `.icon-caption` as its "
			"element children. The fork-only launchpad takes its caption area as "
			"`children[1]` (ui/desktop/desktop.js), so adding or reordering a child of the tile "
			"silently hands it the wrong node — no error, no dropped marker (Mode B).",
		)

	def test_launchpad_consumer_is_tagged(self):
		self.assertIn(
			"@dokos",
			self.launchpad,
			"@dokos marker for the launchpad's use of the shared `desktop_icon` template was "
			"stripped — the next port of the tile will again compensate only on the apps page.",
		)


class TestDokosLaunchpadMirrorsTheAppsScreen(FrappeTestCase):
	"""@dokos: the launchpad shows what /desk shows, from data boot still sends.

	The version-16-polished port changed boot under the launchpad: ``desktop_icons`` is sent
	only when Desktop Settings -> Desktop Page is "Desktop Icons", and
	``workspace_sidebar_item`` was replaced by ``module_sidebars``. The launchpad kept reading
	both, so in the default "Apps" mode it opened as an empty dialog and its icons had no route.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/desktop/desktop.js"
		cls.launchpad = path.read_text(encoding="utf-8")

	def test_launchpad_follows_the_desktop_page_setting(self):
		self.assertIn('frappe.boot.desktop_page === "Desktop Icons"', self.launchpad)
		self.assertIn(
			"frappe.boot.app_data",
			self.launchpad,
			"@dokos: in Apps mode the launchpad must draw the Apps screen tiles from "
			"frappe.boot.app_data; boot sends no desktop_icons in that mode.",
		)

	def test_launchpad_reads_no_removed_boot_key(self):
		self.assertNotIn(
			"frappe.boot.workspace_sidebar_item",
			self.launchpad,
			"@dokos: boot no longer sends workspace_sidebar_item; resolve icon routes through "
			"frappe.utils.sidebar_for_module and module_landing_route, as desktop_icons.bundle.js does.",
		)


class TestDokosAttachmentsFolderUpload(FrappeTestCase):
	"""@dokos: form-sidebar uploads go to the configurable attachments folder.

	Dodock stores form attachments in the folder flagged ``File.is_attachments_folder``
	(exposed as ``frappe.boot.attachments_folder`` in boot.py, renamed to "Attachments" by
	the v4 patch rename_home_and_attachments_folders); upstream hardcodes
	"Home/Attachments", which does not exist on a dokos site. The Attachment Gallery port
	#40781 rewrote Attachments.new_attachment() against upstream and replaced
	``folder: frappe.boot.attachments_folder // @dokos`` with the hardcoded literal —
	every sidebar (and gallery-control) upload would then land in a non-existent folder
	path. This guard reads the source: the boot value must be used and the upstream
	literal must not reappear.
	"""

	@classmethod
	def _source(cls):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/sidebar/attachments.js"
		return path.read_text(encoding="utf-8")

	def test_upload_uses_boot_attachments_folder(self):
		source = self._source()
		self.assertIn(
			"folder: frappe.boot.attachments_folder",
			source,
			"@dokos: Attachments.new_attachment() must pass the configurable "
			"frappe.boot.attachments_folder to FileUploader (File.is_attachments_folder).",
		)
		self.assertNotIn(
			'folder: "Home/Attachments"',
			source,
			'@dokos: upstream\'s hardcoded "Home/Attachments" folder reappeared in '
			"attachments.js — on a dokos site that folder does not exist (v4 renamed it).",
		)


class TestDokosAttachFieldFileFolder(FrappeTestCase):
	"""@dokos: a File created for an Attach field lands in the attachments folder, private kept.

	``attach_files_to_document`` (on_update of every document) creates the File in the folder
	flagged ``File.is_attachments_folder`` and sets ``is_private`` from the URL. Upstream
	hardcodes ``folder="Home/Attachments"``, which does not exist on a dokos site (v4 renamed
	it), and omits ``is_private``. The LDAP private-photo port #45793 rewrote this function.
	"""

	def test_new_attach_file_goes_to_attachments_folder(self):
		from unittest.mock import patch

		from frappe.core.doctype.file.utils import attach_files_to_document

		# a renamed folder, as on a dokos site: "Home/Attachments" must not be hardcoded
		renamed_folder = "Accueil/Pièces jointes"
		captured = {}
		real_get_doc, real_get_value = frappe.get_doc, frappe.db.get_value

		def fake_get_doc(*args, **kwargs):
			if kwargs.get("doctype") == "File":
				captured.update(kwargs)
				return frappe._dict(insert=lambda **kw: None)
			return real_get_doc(*args, **kwargs)

		def fake_get_value(doctype, filters=None, *args, **kwargs):
			if doctype == "File" and filters == {"is_attachments_folder": 1}:
				return renamed_folder
			return real_get_value(doctype, filters, *args, **kwargs)

		doc = frappe._dict(
			doctype="User",
			name="dokos-attach-guard@example.com",
			user_image="/private/files/dokos-attach-guard-missing.png",
			meta=frappe.get_meta("User"),
			has_value_changed=lambda fieldname: True,
		)

		with patch("frappe.get_doc", fake_get_doc), patch.object(frappe.db, "get_value", fake_get_value):
			attach_files_to_document(doc, "on_update")

		self.assertEqual(
			captured.get("folder"),
			renamed_folder,
			"@dokos: Attach-field files must go to the is_attachments_folder folder, "
			'not upstream\'s hardcoded "Home/Attachments".',
		)
		self.assertEqual(captured.get("is_private"), 1, "@dokos: a /private URL must create a private File.")


class TestDokosAboutDialogBranding(FrappeTestCase):
	"""@dokos: the About dialog carries Dokos/Dodock branding, not Frappe's.

	``frappe.ui.misc.about`` (toolbar/about.js) is a fork-branded dialog: the Dodock
	wordmark (``dodock-logo.svg``), the dokos tagline, the dokos community links
	(dokos.io / gitlab.com/dokos / community.dokos.io), the "Dodock Framework Version"
	row label and the "Dokos SAS, Frappe Technologies…" copyright footer. None of this
	carries a structural marker upstream — it is plain branding text.

	The espresso/utility rebuild #40980 was written against upstream's copy of the dialog
	and reverted every one of these to Frappe (frappe-comp-logo.svg, "applications for the
	web.", frappe.io / github.com/frappe / discuss.frappe.io, "Frappe Framework Version",
	and a footer dropping "Dokos SAS") — a Mode-B behavioural clobber that compiles and
	renders fine but ships Frappe branding on a dokos desk. Restored + re-tagged with
	inline ``@dokos`` markers. This guard reads the JS on disk: the dokos strings must be
	present and the upstream branding must not reappear.
	"""

	@classmethod
	def _source(cls):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/toolbar/about.js"
		return path.read_text(encoding="utf-8")

	def test_dokos_branding_present(self):
		source = self._source()
		for needle, what in (
			("dodock-logo.svg", "Dodock wordmark"),
			("https://dokos.io/", "dokos.io website link"),
			("https://gitlab.com/dokos", "gitlab.com/dokos source link"),
			("https://community.dokos.io", "community.dokos.io forum link"),
			("Dodock Framework Version", "Dodock framework version label"),
			("Dokos SAS, Frappe Technologies", "Dokos SAS copyright attribution"),
		):
			self.assertIn(
				needle,
				source,
				f"@dokos: the About dialog dropped its {what} ({needle}) — the espresso "
				"rebuild (#40980) reverted it to Frappe branding.",
			)

	def test_upstream_branding_absent(self):
		source = self._source()
		for needle, what in (
			("frappe-comp-logo.svg", "Frappe logo"),
			("https://frappe.io/", "frappe.io website link"),
			("https://github.com/frappe", "github.com/frappe source link"),
			("https://discuss.frappe.io", "discuss.frappe.io forum link"),
			("Frappe Framework Version", "Frappe framework version label"),
		):
			self.assertNotIn(
				needle,
				source,
				f"@dokos: upstream's {what} ({needle}) reappeared in the About dialog — "
				"dokos branding must not be reverted to Frappe's.",
			)


class TestDokosReportDomainFilter(FrappeTestCase):
	"""@dokos: boot reports stay filtered by the user's active domains.

	``DeskViews._build_user_pages_or_reports("Report", ...)`` fetches the permitted
	reports through ``frappe.get_list("Report", filters=[...])``. The fork adds a
	``restrict_to_domain in get_active_domains()`` clause so reports belonging to an
	*inactive* domain never leak into the boot payload.

	PR #40900 ("Dont show report that user dont have permission") rewrote that filter
	as a plain dict (``filters={"name": ("in", ...)}``) to add per-report ref_doctype
	permission checks, and silently dropped the domain clause (Mode A). Restored +
	re-tagged in ``desk/desk_views.py``. This guard creates a report on an inactive
	domain and asserts it is excluded, while an unrestricted report is kept.
	"""

	def test_report_of_inactive_domain_is_excluded_from_boot(self):
		from frappe.desk.desk_views import DeskViews

		frappe.set_user("Administrator")

		suffix = frappe.generate_hash(length=8)
		inactive_domain = f"Dokos Guard Domain {suffix}"
		# A freshly created Domain is not registered in Domain Settings, so it is never
		# in get_active_domains() — exactly the "inactive domain" case we need.
		frappe.get_doc({"doctype": "Domain", "domain": inactive_domain}).insert(
			ignore_permissions=True, ignore_if_duplicate=True
		)
		self.assertNotIn(
			inactive_domain,
			frappe.get_active_domains(),
			"test setup invalid: the guard domain must be inactive",
		)

		def _make_report(name, restrict_to_domain):
			# No roles -> the report reaches has_role via the rows-with-no-roles branch;
			# ref_doctype ToDo is report-permitted for Administrator, so the domain clause
			# is the *only* thing that can exclude it.
			return frappe.get_doc(
				{
					"doctype": "Report",
					"report_name": name,
					"report_type": "Query Report",
					"ref_doctype": "ToDo",
					"query": "SELECT name FROM `tabToDo`",
					"restrict_to_domain": restrict_to_domain,
				}
			).insert(ignore_permissions=True)

		restricted = _make_report(f"Dokos Guard Restricted {suffix}", inactive_domain)
		control = _make_report(f"Dokos Guard Control {suffix}", None)

		allowed = DeskViews._build_user_pages_or_reports("Report", "Administrator")

		self.assertIn(
			control.name,
			allowed,
			"a report with no domain restriction must appear in the boot report set — "
			"if this fails the test fixture, not the fork behaviour, is broken.",
		)
		self.assertNotIn(
			restricted.name,
			allowed,
			"@dokos: a report restricted to an inactive domain leaked into the boot "
			"report set — the active-domains filter in desk_views.py was dropped "
			"(regression of PR #40900).",
		)


class TestDokosFormTourCustomButton(FrappeTestCase):
	"""@dokos: on a *new* document the form tour is offered as a toolbar action icon.

	``add_form_tour_menu_btn()`` bails out early when ``this.frm.doc.__islocal`` is set, and
	``refresh()`` hides the whole menu for a local doc — so on a new document the only way to
	reach the tour is the standalone ``show-tour`` action icon added by
	``add_form_tour_custom_btn()``, called from the ``__islocal`` branch of ``refresh()``.

	The print-in-menu refactor (ft-pr-41042) rewrote that branch to drop the dead
	``this.print_icon`` references and took the adjacent ``add_form_tour_custom_btn(); // @dokos``
	call with it — Mode A. The method stayed defined but became unreachable, silently removing
	the form tour from every new document. Guarded as a pair so the method can never outlive
	its only call site.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.source = (Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/toolbar.js").read_text(
			encoding="utf-8"
		)

	def test_custom_tour_button_is_called_for_a_new_doc(self):
		self.assertIn(
			"this.add_form_tour_custom_btn();",
			self.source,
			"@dokos: refresh() must call add_form_tour_custom_btn() — the menu is hidden on a "
			"new doc and add_form_tour_menu_btn() returns early there, so dropping this call "
			"makes the form tour unreachable on every new document.",
		)

	def test_custom_tour_button_is_called_from_the_islocal_branch(self):
		match = re.search(
			r"if \(this\.frm\.doc\.__islocal\) \{(.*?)\} else \{",
			self.source,
			re.DOTALL,
		)
		self.assertIsNotNone(
			match,
			"@dokos: refresh() must keep its `if (this.frm.doc.__islocal)` branch — it is where "
			"the form-tour action icon is wired.",
		)
		self.assertIn(
			"this.add_form_tour_custom_btn();",
			match.group(1),
			"@dokos: add_form_tour_custom_btn() must be called from the __islocal branch of "
			"refresh(); anywhere else it would either never fire or duplicate the menu item.",
		)

	def test_custom_tour_button_stays_defined(self):
		self.assertIn(
			"add_form_tour_custom_btn() {",
			self.source,
			"@dokos: add_form_tour_custom_btn() must stay defined — refresh() calls it on every "
			"new document.",
		)


class TestDokosActionIconAriaLabel(FrappeTestCase):
	"""@dokos: an action icon whose tooltip is restated at runtime must restate aria-label too.

	``Page.add_action_icon()`` is a dokos divergence: alongside upstream's ``title`` it sets
	an ``aria-label`` (``// @dokos`` in ``public/js/frappe/ui/page.js``), because the button's
	only content is an inline SVG — without a label a screen reader announces bare "button".

	Any caller that later *changes* the button's meaning has to restate both. ``aria-label``
	wins over ``title`` in the accessible-name computation, so refreshing only the tooltip
	leaves assistive tech announcing the stale label forever. The print-format-builder
	preview toggle (ft-pr-41129) did exactly that: it swapped the "Show Preview" page button
	for an ``add_action_icon`` and updated ``title`` / ``data-original-title`` on toggle, but
	not ``aria-label`` — sighted users saw "Hide Preview", screen-reader users kept hearing
	"Show Preview" with the preview open. Mode B: no marker to grep, nothing throws.
	"""

	@classmethod
	def _source(cls):
		js = (
			Path(frappe.get_app_path("frappe"))
			/ "public/js/print_format_builder/print_format_builder.bundle.js"
		)
		return js.read_text(encoding="utf-8")

	def test_preview_toggle_is_an_action_icon(self):
		self.assertIn(
			'add_action_icon(\n\t\t\t"eye"',
			self._source(),
			"@dokos: the builder's preview toggle is expected to be an add_action_icon('eye', …); "
			"if it went back to a text button this guard needs revisiting.",
		)

	def test_preview_toggle_restates_every_label_attribute(self):
		"""The watcher that retitles the toggle must refresh aria-label alongside title."""
		source = self._source()
		match = re.search(
			r"=> this\.\$component\.show_preview,.*?\n\t\t\);",
			source,
			re.DOTALL,
		)
		self.assertIsNotNone(
			match,
			"@dokos: could not find the show_preview watcher that flips the toggle's label.",
		)
		block = match.group(0)
		for attr in ("title", "data-original-title", "aria-label"):
			self.assertIn(
				f'"{attr}"',
				block,
				f"@dokos: the preview toggle updates its label but not its `{attr}` attribute. "
				"dokos' add_action_icon sets aria-label as well as title (// @dokos in "
				"public/js/frappe/ui/page.js), and aria-label wins over title in the accessible-"
				"name computation — a stale one makes a screen reader announce 'Show Preview' "
				"while the preview is open.",
			)

	def test_add_action_icon_still_sets_aria_label(self):
		"""The guard above is only meaningful while add_action_icon sets aria-label at all."""
		page_js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/page.js"
		match = re.search(
			r"add_action_icon\(icon, click.*?\n\t\}", page_js.read_text(encoding="utf-8"), re.DOTALL
		)
		self.assertIsNotNone(match, "@dokos: Page.add_action_icon() not found in page.js.")
		self.assertIn(
			'.attr("aria-label"',
			match.group(0),
			"@dokos: Page.add_action_icon() must keep labelling its icon-only button for screen "
			"readers (// @dokos) — upstream only sets `title`.",
		)


class TestDokosSidebarUserMenuSettingsDropdownSpread(FrappeTestCase):
	"""Fork integrity: `navbar_settings.settings_dropdown` is consumed exactly once, however
	the sidebar renders it.

	Not an upstream divergence — a Dodock-only regression from *port ordering*. Upstream
	applied "sidebar header is now workspace and app selector" (86cae24062) **before**
	"user settings dialog" #40186 (5003055215), so #40186 cleaned up the extra
	`navbar_settings.settings_dropdown` spread, the extra `{ is_divider: true }`, the
	`session-defaults` entry (moved into the Settings dialog's Session Defaults tab) and
	the `desktop` entry that the former had introduced.

	Dodock cherry-picked them in the **reverse** order (a2e1756816 then e8e5c1cd52), so the
	sidebar-header commit re-introduced all of it on top of the already-cleaned menu. The
	result shipped a user dropdown that spread `settings_dropdown` **twice** — every custom
	Navbar Settings item rendered twice, separated by a stray divider. It went unnoticed
	because both copies render fine; only sites with custom navbar items see it.

	ft-pr-41277 (upstream PR #41277, a pure +8 insertion adding the "Reload" entry) was
	ported as a region snapshot rather than the delta, which incidentally repaired this.

	Upstream #42240 ("add help and menu items back", ft-pr-42240) then moved the whole
	block out of `Sidebar.create_user_menu()` (sidebar.js) into `SidebarHeader.navbar_items()`
	(sidebar_header.js), reading `navbar_settings?.settings_dropdown` there instead — no
	spread operator at all, since it now builds a plain array via `.filter().map()` that the
	header's own menu spreads in. The guard now counts the read across *both* files and *both*
	shapes (with or without the spread operator, with or without optional chaining), so it
	still catches a duplicate landing in either file, wherever the logic lives next.

	Upstream #42610 ("replace menu with dropdown component", ft-pr-42610) then retired the
	menu primitive the user dropdown was built on: `frappe.ui.Dropdown` takes *sections* and
	draws the rule between neighbouring ones itself, so the hand-written `{ is_divider: true }`
	row is gone. The fingerprint of the duplicated block is therefore no longer a second
	divider row but a third section, which is what the divider guard counts now.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		sidebar_dir = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/sidebar"
		cls.sidebar_source = (sidebar_dir / "sidebar.js").read_text(encoding="utf-8")
		cls.header_source = (sidebar_dir / "sidebar_header.js").read_text(encoding="utf-8")
		cls.source = cls.sidebar_source + cls.header_source

	def test_settings_dropdown_is_consumed_exactly_once(self):
		reads = re.findall(r"navbar_settings\??\.settings_dropdown\b", self.source)
		self.assertEqual(
			len(reads),
			1,
			"Fork integrity: navbar_settings.settings_dropdown must be read exactly once "
			f"across sidebar.js and sidebar_header.js, found {len(reads)}. More than one "
			"renders every custom Navbar Settings item twice (the Dodock out-of-order port "
			"of #40186 vs the sidebar-header commit). Merge the reads instead of stacking a "
			"second one.",
		)

	def _user_menu_sections(self) -> list[str]:
		"""The section objects of `create_user_menu()`'s dropdown, in visual order.

		Sliced out of the source rather than parsed: the rows carry closures, so nothing here
		can be evaluated. The slice is anchored on the `frappe.ui.Dropdown` call and its
		top-level `options: [`, then split on the section objects one indent in, so a row's own
		nested `options: [` never registers as a section of its own.
		"""
		call = re.search(
			r"\n\t\tnew frappe\.ui\.Dropdown\(\{\n(.*?)\n\t\t\}\);\n",
			self.sidebar_source,
			re.DOTALL,
		)
		self.assertIsNotNone(call, "create_user_menu()'s frappe.ui.Dropdown call not found in sidebar.js.")
		options = re.search(r"\n\t\t\toptions: \[\n(.*?)\n\t\t\t\],\n", f"\n{call.group(1)}\n", re.DOTALL)
		self.assertIsNotNone(options, "create_user_menu()'s dropdown options array not found in sidebar.js.")
		return re.split(r"\n\t\t\t\t\{\n", f"\n{options.group(1)}")[1:]

	def test_user_menu_has_a_single_rule_before_logout(self):
		sections = self._user_menu_sections()
		self.assertEqual(
			len(sections),
			2,
			f"Fork integrity: the user dropdown carries {len(sections)} sections; it should "
			"carry exactly two, the rule the panel draws between them separating the custom "
			"Navbar Settings items from Logout. A third is the fingerprint of a duplicated "
			"settings_dropdown block.",
		)
		self.assertNotIn(
			"is_divider",
			"".join(sections),
			"The dropdown component rules between its own sections; a hand-written divider row "
			"is a leftover of the menu primitive #42610 replaced, and would draw a second rule.",
		)

	def test_logout_sits_alone_in_the_last_section(self):
		"""The rule is *before Logout*, not merely somewhere in the menu.

		Two sections with the split in the wrong place would satisfy the count above while
		grouping Logout with the Navbar Settings items, which is the layout the divider row
		existed to prevent.
		"""
		rows = [re.findall(r'\bname: "([^"]+)"', section) for section in self._user_menu_sections()]
		self.assertEqual(
			rows[-1],
			["logout"],
			"Fork integrity: Logout is a section of its own, which is how the dropdown draws "
			f"the rule above it; the last section holds {rows[-1]}.",
		)


class TestDokosDesktopIconArgumentShape(FrappeTestCase):
	"""``frappe.utils.desktop_icon(label, color, size, style)`` — the size never sits in `color`.

	The letter-icon helper takes the colour *before* the size, and the colour is looked up in
	``frappe.utils.desktop_pallete``, whose entries are fork-branded (``blue: "#024a70" // @dokos``).
	A call that skips the colour argument still "works": the size string lands in ``color``,
	``desktop_pallete["sm"]`` is undefined, and the icon renders with an ``undefined1A``
	background at the wrong size — visibly broken, but nothing throws.

	ft-pr-41266 (upstream #41266) did exactly that to the workspace dock
	(``desktop_icon(label, "sm")``), while the same PR's own comment says the dock's letter icon
	is "the same one the sidebar header shows for a module sidebar" — i.e. the 4-arg form.
	Restored + tagged inline; this guard fails on any call site that passes a size where the
	colour belongs.
	"""

	SIZES = ("xs", "sm", "md", "lg", "xl")

	def test_no_call_site_passes_a_size_as_the_colour(self):
		root = Path(frappe.get_app_path("frappe")) / "public/js"
		offenders = []

		for path in list(root.rglob("*.js")) + list(root.rglob("*.html")):
			if "node_modules" in path.parts:
				continue
			source = path.read_text(encoding="utf-8", errors="ignore")
			for call in re.finditer(r"desktop_icon\(\s*([^)]*)\)", source):
				args = [a.strip().strip("\"'") for a in call.group(1).split(",")]
				if len(args) > 1 and args[1] in self.SIZES:
					offenders.append(f"{path.relative_to(root)}: desktop_icon({call.group(1)})")

		self.assertFalse(
			offenders,
			"desktop_icon() is (label, color, size, style): these call sites pass a size in the "
			"colour slot, so desktop_pallete lookup yields undefined and the size falls back to "
			"md — " + "; ".join(offenders),
		)


class TestDokosListPagingAreaLayout(FrappeTestCase):
	"""@dokos: the list paging area puts "Load More" left and the page-size group right.

	Origin d3260d1bf0 ("fix: multiple UI style fixes") swapped the two halves relative to
	upstream, which renders the page-size buttons on the left and "Load More" on the right.
	The left rail is shared: ``gantt_view.js`` appends its view-mode group to
	``.level-left`` too, so the swap is what keeps "Load More" and the gantt pills together.

	ft-pr-41278 (#41278, "clean up tab buttons and calendar UI") rebuilt ``setup_paging_area``
	around ``frappe.ui.TabButtons`` and took upstream's placement verbatim — Mode B, silent:
	nothing broke, the footer just flipped back to the upstream layout.
	"""

	def _base_list_js(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/base_list.js"
		return path.read_text(encoding="utf-8")

	def test_page_size_group_is_appended_to_the_right(self):
		source = self._base_list_js()
		self.assertIn(
			'.find(".level-right").append(this.paging_button_group.$el)',
			source,
			"@dokos: the page-size group belongs in .level-right; upstream puts it left and "
			"any port that takes its placement verbatim reverts d3260d1bf0.",
		)

	def test_load_more_is_appended_to_the_left(self):
		"""The append that carries `btn-more` must target .level-left, not .level-right.

		Matched by walking from each ``.find(".level-<side>").append(`` to the *next* such
		call, so the two appends can never bleed into one another's window — a lazy
		``.*?`` happily spans the whole method and passes on the upstream layout too.
		"""
		source = self._base_list_js()
		appends = list(re.finditer(r'\.find\("\.level-(left|right)"\)\.append\(', source))
		self.assertTrue(
			appends,
			"@dokos: setup_paging_area() must append its controls to .level-left/.level-right.",
		)
		sides = {}
		for index, match in enumerate(appends):
			end = appends[index + 1].start() if index + 1 < len(appends) else len(source)
			sides[match.group(1)] = source[match.end() : end]

		self.assertIn(
			'css_class: "btn-more"',
			sides.get("left", ""),
			"@dokos: .level-left must hold the Load More button (.btn-more) — it shares that "
			"rail with the gantt view-mode pills.",
		)
		self.assertNotIn(
			'css_class: "btn-more"',
			sides.get("right", ""),
			"@dokos: Load More belongs on the left; finding it in .level-right means the "
			"upstream layout was ported back over d3260d1bf0.",
		)


class TestDokosGridPaginationButtons(FrappeTestCase):
	"""@dokos: grid pagination disables its buttons at the range boundaries.

	Origin facabdad3e (#40571 port) gave the fork its own pagination markup —
	``get_pagination_elements()``, returning a jQuery array with First/Last controls —
	plus ``update_pagination_buttons()``, which greys out First/Prev at page 1 and
	Next/Last on the last page. Upstream has neither: it builds the whole strip in a
	single ``get_pagination_html()`` template and leaves every button clickable.

	The Espresso button migration (#41451, ported as f90659623e) replaced the fork's
	function wholesale with upstream's ``get_pagination_html()`` — deleting
	``get_pagination_elements()`` *and* ``update_pagination_buttons()`` while leaving all
	three fork call sites in place (Mode A). ``render_pagination()`` then threw
	``TypeError: this.get_pagination_elements is not a function`` on every grid holding
	more rows than its page length, so the child table rendered no pagination strip at
	all. The tell was the port's own diff being larger than the upstream PR's (-40 vs
	-15 lines) — a botched conflict resolution, not a clean cherry-pick.

	Two guards: the disabled-state behaviour itself, and a general dangling-call scan of
	the module, which is what actually discriminates the rename.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.source = (
			Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/grid_pagination.js"
		).read_text(encoding="utf-8")

	def test_no_dangling_method_calls(self):
		"""Every ``this.<method>()`` in the module resolves to a definition in the class.

		This is the guard that catches the #41451 breakage: a port may freely rename
		``get_pagination_elements`` to upstream's ``get_pagination_html``, but it may not
		leave a call site pointing at a name that no longer exists.
		"""
		defined = set(re.findall(r"^\t([A-Za-z_][A-Za-z0-9_]*)\(", self.source, re.MULTILINE))
		called = set(re.findall(r"\bthis\.([A-Za-z_][A-Za-z0-9_]*)\(", self.source))
		dangling = sorted(called - defined)
		self.assertEqual(
			dangling,
			[],
			f"grid_pagination.js calls undefined method(s) {dangling} on `this` — a TypeError "
			"on every paginated grid. A port that renames or replaces a pagination method must "
			"update its call sites (see #41451, which dropped get_pagination_elements() and "
			"update_pagination_buttons() but kept all three @dokos call sites).",
		)

	def test_update_pagination_buttons_is_defined_and_wired(self):
		self.assertIn(
			"update_pagination_buttons() {",
			self.source,
			"@dokos: update_pagination_buttons() greys out First/Prev at page 1 and Next/Last "
			"on the last page. Upstream has no equivalent, so a button migration that adopts "
			"upstream's get_pagination_html() must keep it.",
		)
		self.assertEqual(
			len(re.findall(r"this\.update_pagination_buttons\(\)", self.source)),
			2,
			"@dokos: update_pagination_buttons() must be called from both render_pagination() "
			"(initial state) and go_to_page() (after every page change). Dropping either leaves "
			"the buttons stuck in a stale enabled/disabled state.",
		)

	def test_boundary_buttons_toggle_disabled(self):
		"""All four navigation buttons take their disabled state from the page bounds."""
		body = self.source.split("update_pagination_buttons() {", 1)[1].split("\n\t}", 1)[0]
		for cls_name in ("first_page_button", "prev_page_button", "next_page_button", "last_page_button"):
			self.assertIn(
				f'this.{cls_name}.prop("disabled"',
				body,
				f"@dokos: {cls_name} must be disabled at the range boundary — otherwise it is a "
				"clickable no-op, which is the upstream behaviour the fork deliberately changed.",
			)

	def test_first_and_last_page_controls_exist(self):
		"""The fork ships First/Last jumps; the Espresso migration must keep both."""
		for css_class in ("first-page", "last-page"):
			self.assertIn(
				f'css_class: "{css_class}"',
				self.source,
				f"@dokos: the .{css_class} control is bound in bind_pagination_events() — "
				"dropping it from the markup leaves an unbound handler on an empty selector.",
			)


class TestDokosTreeViewForkMethods(FrappeTestCase):
	"""@dokos: TreeView.move_node() and TreeView.before_render() must stay defined.

	Both are fork-only additions to ``frappe.views.TreeView`` with unconditional call
	sites inside ``make_tree()``:

	* ``move_node(node, target)`` (origin f5af7a975b, "Add drag and drop support for tree
	  view") reparents a dragged node by writing ``parent_<doctype>``; it is wired through
	  the ``on_drop`` option, which upstream's Tree does not have at all.
	* ``before_render()`` records ``last_view = "Tree"`` in the doctype's user settings so
	  the view switcher comes back to the tree — it is called at the very top of
	  ``make_tree()``, on every render.

	The Expand/Collapse-All port #41435 rewrote the tail of ``make_tree()`` and deleted
	both method bodies while leaving both call sites (Mode A): ``this.before_render is not
	a function`` on *every* tree view of *every* doctype, and a ``TypeError`` on every
	drag-and-drop reparent. Cypress covers the tree view, but ui_tests are ``allow_failure``
	in dodock CI, so nothing gated it. The same file had already been repaired once for the
	same reason (a9e616a878, "fix: keep Dokos customizations").

	This guard fails if either method is dropped while its call site remains.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/treeview.js"
		cls.source = js.read_text(encoding="utf-8")
		tree_js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/tree.js"
		cls.tree_source = tree_js.read_text(encoding="utf-8")

	def test_move_node_defined_and_wired(self):
		self.assertIn(
			"move_node(node, target) {",
			self.source,
			"@dokos: TreeView.move_node() was dropped — the on_drop handler still calls it "
			"(origin f5af7a975b). Dragging a node throws TypeError.",
		)
		self.assertIn(
			"on_drop: this.can_write ? (node, target) => this.move_node(node, target) : null,",
			self.source,
			"@dokos: the on_drop wiring was dropped — drag-and-drop reparenting is a fork-only "
			"feature and upstream's Tree never passes on_drop (origin f5af7a975b).",
		)
		body = self.source.split("move_node(node, target) {", 1)[1].split("\n\t}", 1)[0]
		self.assertIn(
			'"parent_" + this.doctype',
			body,
			"@dokos: move_node() must derive the nested-set parent field from the doctype "
			"(parent_<snake_case doctype>) — that is what the drop actually writes.",
		)
		self.assertIn(
			"make_tree()",
			body,
			"@dokos: move_node() must re-render the tree after the reparent, otherwise the "
			"dragged node stays painted under its old parent.",
		)

	def test_before_render_defined_and_called(self):
		self.assertIn(
			"before_render() {",
			self.source,
			"@dokos: TreeView.before_render() was dropped — make_tree() calls it "
			"unconditionally, so every tree view dies with `this.before_render is not a "
			"function`.",
		)
		self.assertIn(
			"this.before_render();",
			self.source,
			"@dokos: the before_render() call site disappeared — the tree stops recording "
			"itself as the doctype's last view, so the view switcher no longer returns to it.",
		)
		body = self.source.split("before_render() {", 1)[1].split("\n\t}", 1)[0]
		self.assertRegex(
			body,
			r'frappe\.model\.user_settings\.save\(\s*this\.doctype,\s*"last_view",\s*"Tree"\s*\)',
			"@dokos: before_render() must persist last_view = 'Tree' for the doctype.",
		)

	def test_fork_markers_present(self):
		self.assertGreaterEqual(
			self.source.count("@dokos"),
			8,
			"@dokos markers were stripped from treeview.js — the next refactor will silently "
			"remove the customizations again.",
		)

	def test_setup_drag_defined_and_wired_in_tree_js(self):
		"""@dokos: frappe.ui.Tree.setup_drag()/_clear_drag_over() (origin f5af7a975b) are
		the other half of drag-and-drop reparenting — TreeView.move_node()'s on_drop
		wiring is inert unless Tree itself still calls setup_drag() for every node with
		on_drop set. The row-actions/hover-card rewrite (#42189) deleted both methods and
		their call site while leaving the `on_drop` constructor option accepted but unused.
		"""
		self.assertIn(
			"setup_drag(node) {",
			self.tree_source,
			"@dokos: Tree.setup_drag() was dropped from tree.js — dragging a node no longer "
			"does anything (origin f5af7a975b).",
		)
		self.assertIn(
			"_clear_drag_over() {",
			self.tree_source,
			"@dokos: Tree._clear_drag_over() was dropped from tree.js.",
		)
		self.assertRegex(
			self.tree_source,
			r"if \(this\.on_drop\) \{\s*this\.setup_drag\(node\); // @dokos",
			"@dokos: make_node_element() must call setup_drag(node) whenever on_drop is set "
			"— otherwise the option TreeView passes is silently never wired up.",
		)

	def test_register_custom_list_view_keeps_icon_in_sync(self):
		"""@dokos: registerCustomListView (origin 990b612c42) is a public API other apps
		(e.g. erpnext's ProjectManagementView) use to add a custom list view with its own
		icon. The view-switcher redesign (#42189) made the switcher read
		frappe.views.view_icon_map instead of frappe.views.BaseList.icon_map; a
		registerCustomListView that still only writes BaseList.icon_map silently loses
		every registered icon (falls back to the generic "list" icon).
		"""
		list_view_select_js = (
			Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/list_view_select.js"
		)
		source = list_view_select_js.read_text(encoding="utf-8")
		body = source.split("function registerCustomListView(", 1)[1].split("\n}", 1)[0]
		self.assertIn(
			"frappe.views.view_icon_map[label] = icon;",
			body,
			"@dokos: registerCustomListView() must also write frappe.views.view_icon_map — "
			"that is the map the view switcher actually reads (#42189).",
		)


class TestDokosChartWidgetForkMethods(FrappeTestCase):
	"""@dokos: every ``// @dokos``-tagged method call in chart_widget.js has a definition.

	``chart_widget.js`` is a fork hotspot: it carries ~11 ``@dokos`` markers (report chart
	colours, dialog handle, bound ``get_query``/``on_change`` filter callbacks, and the
	``clear_unsupported_filter_values()`` guard against the ``"[object Object]"`` value the
	filter dropdowns used to persist, which fails the chart server-side). The island port
	#41714 (ft-pr-41714) inserted its ``make_island()`` block exactly where the fork method
	lived and dropped the *definition* while keeping the tagged call in ``make_chart()`` —
	Mode A: ``TypeError: this.clear_unsupported_filter_values is not a function`` on every
	non-island chart, i.e. every dashboard chart in a dokos site.

	A substring predicate cannot express "the call has a definition", so this stays here: it
	pairs each ``this.<name>(…); // @dokos`` call with a ``<name>(`` method on the class.
	"""

	TAGGED_CALL = re.compile(r"^\s*this\.([a-z_]+)\([^;]*\);\s*//\s*@dokos", re.M)

	def _source(self) -> str:
		return (Path(frappe.get_app_path("frappe")) / "public/js/frappe/widgets/chart_widget.js").read_text(
			encoding="utf-8"
		)

	def test_clear_unsupported_filter_values_is_defined(self):
		src = self._source()
		self.assertIn(
			"this.clear_unsupported_filter_values(); // @dokos",
			src,
			"@dokos: make_chart() must still sanitise persisted filter values before drawing.",
		)
		self.assertTrue(
			re.search(r"^\tclear_unsupported_filter_values\(\) \{", src, re.M),
			"@dokos: chart_widget.js calls this.clear_unsupported_filter_values() but no longer "
			"defines it — a TypeError on every dashboard chart (dropped by ft-pr-41714).",
		)

	def test_every_tagged_call_has_a_method(self):
		src = self._source()
		called = set(self.TAGGED_CALL.findall(src))
		self.assertTrue(called, "the regex no longer matches any tagged call — update the guard")
		defined = set(re.findall(r"^\t([a-z_]+)\([^)]*\) \{", src, re.M))
		self.assertEqual(
			called - defined,
			set(),
			"@dokos: chart_widget.js calls these fork methods but defines none of them — each is "
			"a runtime TypeError waiting for the first chart to render.",
		)


class TestDokosEmailSidebarMailingList(FrappeTestCase):
	"""@dokos: the Email sidebar keeps the Mailing List link to Email Group.

	This entry exposes Dokos' distribution-list feature in the desk. JSON cannot carry an
	inline ``@dokos`` marker, so this test guards the customization directly.
	"""

	def test_mailing_list_links_to_email_group(self):
		path = Path(frappe.get_app_path("frappe")) / "email/sidebar/email/email.json"
		sidebar = json.loads(path.read_text(encoding="utf-8"))
		mailing_list = next(
			(item for item in sidebar["items"] if item.get("label") == "Mailing List"),
			None,
		)
		self.assertIsNotNone(
			mailing_list,
			"@dokos: Email sidebar must keep the Mailing List entry for distribution lists.",
		)
		self.assertEqual(
			(mailing_list.get("link_to"), mailing_list.get("link_type"), mailing_list.get("type")),
			("Email Group", "DocType", "Link"),
			"@dokos: Mailing List must link to the Email Group DocType.",
		)

	def test_contact_mailing_list_sidebar_has_doctype_tooltip(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/email/email_group_dialog/access.js"
		source = path.read_text(encoding="utf-8")
		self.assertRegex(
			source,
			r'(__\(\s*"You can add the Contact linked to \{0\} to a Mailing List",)(\s*\[)(\s*frm\.doctype\s*,?)(\s*\]\s*\))',
			"@dokos: the Mailing Lists form-sidebar entry must explain that the linked Contact "
			"can be added to a mailing list, with the current DocType named in the tooltip.",
		)


class TestDokosDocTypeIconsResolve(FrappeTestCase):
	"""@dokos: every icon a DocType names must exist in the lucide sprite.

	``public/icons/lucide/icons.svg`` is generated from a pinned ``lucide-static`` release
	(``yarn update-icons``). Bumping that release retires and renames symbols: #43092 moved the
	fork from lucide 0.552 to 1.47, which renamed ``history`` -> ``rotate-ccw-clock`` and
	``trash-2`` -> ``trash`` and dropped ~30 brand/emoji glyphs outright.

	A DocType whose ``icon`` no longer resolves renders an empty box — no error, no failing
	test, nothing in a diff review, because the JSON and the sprite are never read together.
	This guard reads both. It accepts a name that resolves through ``aliases.json`` (the
	rename shim) or through ``extra/`` (the hand-maintained glyphs), and ignores legacy
	icon-font values like ``fa fa-calendar``, which the desk renders by a different path.
	"""

	def test_every_doctype_icon_resolves(self):
		app_path = Path(frappe.get_app_path("frappe"))
		icons_root = app_path / "public/icons/lucide"

		symbols = set(re.findall(r'id="icon-([a-z0-9-]+)"', (icons_root / "icons.svg").read_text()))
		aliases = json.loads((icons_root / "aliases.json").read_text(encoding="utf-8"))
		extra = {path.stem for path in (icons_root / "extra").glob("*.svg")}
		available = symbols | set(aliases) | extra

		self.assertTrue(symbols, "the lucide sprite parsed to zero symbols — check its format.")

		unresolved = {}
		for path in app_path.glob("*/doctype/*/*.json"):
			# the DocType fixture is the file named after its own folder
			if path.stem != path.parent.name:
				continue
			try:
				fixture = json.loads(path.read_text(encoding="utf-8"))
			except ValueError:
				continue
			icon = fixture.get("icon")
			if icon and " " not in icon and icon not in available:
				unresolved[fixture.get("name", path.stem)] = icon

		self.assertFalse(
			unresolved,
			f"@dokos: these DocTypes name an icon missing from the lucide sprite: {unresolved}. "
			"Regenerating icons.svg from a newer lucide release retires and renames symbols; "
			"each rename needs an aliases.json entry or an updated DocType fixture.",
		)


class TestDokosLinkTargetDocTypeIcons(FrappeTestCase):
	"""@dokos: Link-target DocTypes keep the lucide icons the fork chose for them.

	724d39d772 ("give link-target doctypes lucide icons") set a validated bare lucide icon on
	every DocType used as a Link target: the Link control renders it before the value. Upstream
	later ran its own "fix icon names" series over the same fixtures with different choices.
	Its ports (#43634 and siblings) arrive as whole-file snapshots that swap the fork's icons
	(Email Domain ``at-sign`` -> ``inbox``, Web Form ``clipboard-list`` -> ``pencil``) and
	take unrelated fork keys with them. Both icons still resolve, so
	TestDokosDocTypeIconsResolve stays green. This manifest is what notices.

	To change an icon on purpose, update the fixture and this manifest together.
	"""

	ICONS: ClassVar[dict[str, str]] = {
		"Address": "map-pin-house",
		"Archived Document": "archive",
		"Assignment Rule": "user-check",
		"Auto Repeat": "repeat",
		"Auto Repeat Log": "repeat",
		"Color": "palette",
		"Communication": "messages-square",
		"Connected App": "plug",
		"Contact": "contact",
		"Country": "globe",
		"Country Zone": "map",
		"Cover Page": "book-open",
		"Currency": "currency",
		"Custom HTML Block": "code",
		"Dashboard": "layout-dashboard",
		"Dashboard Chart": "chart-area",
		"Dashboard Chart Source": "database",
		"Data Import": "import",
		"Data Retention Policy": "shield",
		"Desktop Icon": "grid-2x2",
		"Discussion Topic": "messages-square",
		"DocType": "database",
		"DocType Layout": "layout-template",
		"Domain": "globe",
		"DuckDB Sync": "database",
		"Email Account": "inbox",
		"Email Domain": "at-sign",
		"Email Group": "mailbox",
		"Email Template": "mail",
		"File": "file",
		"Form Tour": "map",
		"Gender": "venus-and-mars",
		"Google Calendar": "calendar",
		"Google Contacts": "contact",
		"Help Category": "list",
		"Incoming Webhook URL": "webhook",
		"Kanban Board": "square-kanban",
		"Language": "languages",
		"Letter Head": "type",
		"Milestone Tracker": "flag",
		"Module Def": "box",
		"Module Onboarding": "graduation-cap",
		"Module Profile": "box",
		"Notification Type": "bell",
		"Number Card": "square-sigma",
		"OAuth Client": "key-round",
		"Onboarding Step": "footprints",
		"Package": "boxes",
		"Page": "file",
		"Personal Data Download Request": "download",
		"Print Format": "printer",
		"Print Style": "paintbrush",
		"RQ Job": "list-todo",
		"Recurrence Group": "repeat",
		"Report": "sheet",
		"Role": "shield-user",
		"Role Profile": "shield-user",
		"Salutation": "user",
		"Scheduled Job Type": "clock",
		"Scheduler Event": "calendar-clock",
		"Server Script": "terminal",
		"Tag": "tag",
		"User": "user-round",
		"User Type": "users",
		"Web Form": "clipboard-list",
		"Web Template": "layout-template",
		"Webhook": "webhook",
		"Website Sidebar": "panel-left",
		"Website Slideshow": "images",
		"Website Theme": "palette",
		"Workflow Action Master": "flag",
		"Workflow State": "circle-dot",
		"Workflow Transition Tasks": "list-checks",
		"Workspace": "layout-grid",
		"Workspace Sidebar": "panel-left",
	}

	def test_link_target_icons_unchanged(self):
		app_path = Path(frappe.get_app_path("frappe"))
		current = {}
		for path in app_path.glob("*/doctype/*/*.json"):
			if path.stem != path.parent.name:
				continue
			try:
				fixture = json.loads(path.read_text(encoding="utf-8"))
			except ValueError:
				continue
			if fixture.get("name") in self.ICONS:
				current[fixture["name"]] = fixture.get("icon")

		drifted = {
			name: (icon, current.get(name)) for name, icon in self.ICONS.items() if current.get(name) != icon
		}
		self.assertFalse(
			drifted,
			f"@dokos: these Link-target DocTypes lost the fork's icon (expected, found): {drifted}. "
			"An upstream icon-rename port probably re-exported the fixture wholesale; restore the "
			"fork value and check the file for other clobbered keys.",
		)


class TestDokosDocumentationLinksPointAtDokos(FrappeTestCase):
	"""@dokos: a DocType's or Report's "Need Help?" link must point at doc.dokos.io.

	``list_view.js`` renders ``meta.documentation`` as the "Need Help?" link on an empty list
	view, so this value is user-facing. Upstream #43092 populated it across ~100 fixtures with
	docs.frappe.io URLs, half of them into the *ERPNext* manual — a product Dokos users do not
	run — which would have sent them to a competitor's docs from inside the product. The fork
	documents itself at doc.dokos.io (see ``frappe/__init__.py`` and ``commands/__init__.py``),
	so the port's links were remapped to verified doc.dokos.io pages and the ones with no dokos
	equivalent were dropped rather than left pointing outside.

	Only the *top-level* keys are checked: a few field descriptions and field-level
	``documentation_url`` values still reference upstream API docs, which is deliberate — those
	document the Frappe REST API itself, not a Dokos feature.
	"""

	def test_no_fixture_links_to_frappe_docs(self):
		app_path = Path(frappe.get_app_path("frappe"))
		fixtures = list(app_path.glob("*/doctype/*/*.json")) + list(app_path.glob("*/report/*/*.json"))

		offenders = {}
		for path in fixtures:
			if path.stem != path.parent.name:
				continue
			try:
				fixture = json.loads(path.read_text(encoding="utf-8"))
			except ValueError:
				continue
			for key in ("documentation", "documentation_url"):
				value = fixture.get(key)
				if isinstance(value, str) and ("docs.frappe.io" in value or "frappeframework.com" in value):
					offenders[f"{fixture.get('name', path.stem)}.{key}"] = value

		self.assertFalse(
			offenders,
			f"@dokos: these fixtures point their documentation link at Frappe's docs: "
			f"{offenders}. The link surfaces in the desk as 'Need Help?', so it must resolve "
			"to doc.dokos.io — or be absent when no dokos page covers the DocType. Ports "
			"generated against upstream re-add the frappe.io URLs in bulk.",
		)

	def test_help_links_stay_empty(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/utils/help_links.js"
		source = path.read_text(encoding="utf-8")
		self.assertNotIn(
			"frappe.help.help_links[",
			source,
			"@dokos: help_links.js registers help links again. Upstream's entries point at "
			"docs.erpnext.com / docs.frappe.io and the fork removed them all (63a04073bf3); "
			"a port resolved with -Xtheirs on this file re-adds the whole upstream list.",
		)


class TestDokosSidebarAlwaysResolvesAShell(FrappeTestCase):
	"""@dokos: a route never finishes with no sidebar at all (origin 95d92d79ac).

	The fork fixed a navigation bug where the resolver could return nothing and the desk
	rendered with an empty sidebar. The fix lived in ``set_workspace_sidebar``'s ladder as a
	``frappe.app.sidebar.setup(sidebars[0]); // @dokos`` last arm; ft-pr-39927 moved it into
	``resolve_initial_sidebar``'s step 4 and stripped the marker, and ft-pr-42903 ("prefix the
	shell name in the url", upstream #42903) deleted the ladder outright. The behaviour
	survived each time, but the catalog row pointed at an inline marker in ``sidebar.js`` that
	was no longer there — so nothing would have failed had it not.

	Upstream has since converged on the invariant and now holds it in two places, which is why
	both are asserted here:

	* the server (``build_canonical_shells``) places *every* entity the user can read, falling
	  back to a shell of the entity's own app and then to ``home_shell``, so nothing is left
	  homeless;
	* the client (``shell_for_current_route``) falls back to the shell on screen and then to
	  ``default_shell()`` for a route the map does not know.

	Both arms are upstream code carrying no ``@dokos`` of their own, so a port written against
	standard frappe can drop either without noticing what it belongs to.
	"""

	SIDEBAR_JS = "public/js/frappe/ui/sidebar/sidebar.js"

	class _PermCtx:
		"""The four reads ``routable_entities`` makes of a ``DeskViews``."""

		def __init__(self, reports):
			self.can_read = ()
			self.allowed_reports = reports
			self.allowed_pages = {}

		def get_allowed_dashboards(self, cache=True):
			return []

	def test_an_entity_no_shell_can_claim_still_lands_on_home(self):
		from frappe.desk.doctype.sidebar.sidebar import build_canonical_shells

		# One shell, listing nothing, and an entity whose module neither owns a shell nor
		# belongs to an app that has one: every step of the ladder answers nothing, so only
		# the fork invariant can place it.
		module_sidebars = {
			"Home Shell": {
				"items": [],
				"module": "Home Module",
				"app": "frappe",
				"workspaces": ["Home Workspace"],
			}
		}
		perm_ctx = self._PermCtx({"Nowhere Report": {"module": "Nowhere Module"}})

		canonical, home = build_canonical_shells(module_sidebars, {}, perm_ctx)

		self.assertEqual(
			home,
			"Home Shell",
			"@dokos: home_shell() answered nothing, so a route naming nothing has no sidebar.",
		)
		self.assertEqual(
			canonical["Report"].get("Nowhere Report"),
			"Home Shell",
			"@dokos: an entity the ladder cannot place was left out of canonical_shell — the "
			"desk then opens it with no sidebar at all, the bug 95d92d79ac fixed. The fallback "
			"pass over `homeless` in build_canonical_shells is what keeps the map total.",
		)

	def test_the_client_fallback_chain_is_in_shell_for_current_route(self):
		# Structural, not a substring: the two `||` arms have to be the return of
		# `shell_for_current_route` itself. Found anywhere else in the file they guard nothing.
		source = (Path(frappe.get_app_path("frappe")) / self.SIDEBAR_JS).read_text(encoding="utf-8")
		body = re.search(r"^\tshell_for_current_route\(route\) \{\n(.*?)^\t\}$", source, re.M | re.S)
		self.assertIsNotNone(
			body,
			"@dokos: shell_for_current_route() is gone from sidebar.js — whatever replaced it "
			"must still end on a sidebar rather than on nothing (origin 95d92d79ac).",
		)
		self.assertIn(
			"this.shell_for_route(route) || this.current_module || this.default_shell()",
			body.group(1),
			"@dokos: shell_for_current_route() lost a fallback arm. A route the server's map "
			"does not know (a mistyped slug) then resolves to nothing and the desk renders with "
			"no sidebar — the navigation bug 95d92d79ac fixed.",
		)

	def test_the_marker_survives_in_sidebar_js(self):
		source = (Path(frappe.get_app_path("frappe")) / self.SIDEBAR_JS).read_text(encoding="utf-8")
		self.assertIn(
			"@dokos: the two fallbacks are the fork's own invariant",
			source,
			"@dokos: the marker on shell_for_current_route()'s fallbacks was stripped again "
			"(it has been stripped by ft-pr-39927 and ft-pr-42903 already). Without it the next "
			"refactor has nothing telling it the arms are load-bearing.",
		)


class TestDokosLinkPreviewFollowsTheElement(FrappeTestCase):
	"""@dokos: the hover preview must be rebuilt when its element points at another document.

	A form reuses its Link inputs and its Connections badges across documents and updates
	them without a ``change`` event. Upstream only rebuilt the cached popover on ``change``,
	so after navigating, the badge or field kept previewing the previous document
	(frappe/frappe#43738). This guard reads the JS on disk until upstream ships a fix.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/link_preview.js"
		cls.source = path.read_text(encoding="utf-8")

	def test_popover_is_keyed_on_the_previewed_name(self):
		self.assertIn(
			"this.popover?.previewed_name !== this.name",
			self.source,
			"@dokos: LinkPreview no longer rebuilds a cached popover when its element now points "
			"at another document — the Connections badge shows the previous payment again.",
		)
		self.assertIn("this.popover.previewed_name = previewed_name", self.source)

	def test_upstream_change_flag_not_resurrected(self):
		self.assertNotIn(
			"this.new_popover",
			self.source,
			"@dokos: upstream's change-event flag reappeared in link_preview.js; it misses "
			"programmatic value changes and adds a change listener on every hover.",
		)


class TestDokosGetFormLinkEmptyGuard(FrappeTestCase):
	"""@dokos: get_form_link() returns "" for a missing doctype/name, and stays tested.

	``frappe.utils.get_form_link()`` is a dokos divergence: it bails out with ``""`` when
	the doctype or the name is falsy (``// @dokos`` in ``public/js/frappe/utils/utils.js``),
	where upstream builds a link to ``/desk/<doctype>/undefined``. The behaviour is JS-only,
	so its runtime check is the "should return an empty string when doctype or name is
	missing" case in ``playwright/tests/utils.spec.js`` — an upstream spec file (it was
	``cypress/integration/utils.js`` until the Playwright port #44053).

	That spec is rewritten by every port that adds a neighbouring test. The shorten_number
	backport (ft-pr-43805, upstream #43805) resolved its ``+6/-0`` test hunk by *replacing*
	the dokos case with upstream's new one (``+3/-8``): the guard clause survived, but nothing
	exercised it any more, so the next rewrite of get_form_link could drop it silently. This
	guard lives outside the spec so a port cannot delete the behaviour and its test together.
	"""

	@classmethod
	def _read(cls, *parts):
		return Path(frappe.get_app_path("frappe"), *parts).read_text(encoding="utf-8")

	def test_get_form_link_keeps_the_empty_guard(self):
		match = re.search(
			r"\tget_form_link: function \(.*?\n\t\},",
			self._read("public/js/frappe/utils/utils.js"),
			re.DOTALL,
		)
		self.assertIsNotNone(match, "@dokos: frappe.utils.get_form_link() not found in utils.js.")
		self.assertRegex(
			match.group(0),
			r"if \(!doctype \|\| !name\) \{\s*return \"\";",
			"@dokos: get_form_link() must return '' when doctype or name is missing (// @dokos) "
			"— upstream builds a link to '/desk/<doctype>/undefined' instead.",
		)

	def test_ui_spec_still_exercises_the_empty_guard(self):
		spec = self._read("..", "playwright", "tests", "utils.spec.js")
		# assertTrue, not assertIn: a failure would otherwise dump the whole spec file
		self.assertTrue(
			'test("should return an empty string when doctype or name is missing"' in spec,
			"@dokos: the get_form_link() empty-doctype/name case was dropped from "
			"playwright/tests/utils.spec.js. It is a fork test living in an upstream spec file; "
			"a port that adds a test next to it must keep it.",
		)
		for args in ('"get_form_link", "ToDo", "", true', '"get_form_link", "", "TODO-0001", true'):
			self.assertIn(
				args,
				spec,
				f"@dokos: playwright/tests/utils.spec.js no longer calls run_util(page, {args}).",
			)


class TestDokosLinkClearButtonFocusable(FrappeTestCase):
	"""@dokos: the Link field clear button stays a focusable ``<button tabIndex='-1'>``.

	The dodock CSS hides the clear button (``pointer-events: none``) unless the input or
	the button itself has focus. A mouse press on the button blurs the input, so only a
	focusable button keeps the click (origin 6d478402899). The upstream #40571 port
	("make icons consistent") put back upstream's ``<a class="btn-clear">``. After that,
	clicking the x did nothing.
	"""

	def _source(self, relative_path):
		return (Path(frappe.get_app_path("frappe")) / relative_path).read_text(encoding="utf-8")

	def test_clear_button_is_a_focusable_button(self):
		# assertTrue, not assertIn: a failure would otherwise dump the whole file
		self.assertTrue(
			'<button type="button" tabIndex=\'-1\' class="btn-clear'
			in self._source("public/js/frappe/form/controls/link.js"),
			"@dokos: the Link clear button is no longer a <button tabIndex='-1'>. The click is "
			"lost on mouse release (the #40571 port reverted it to an <a>).",
		)

	def test_css_keeps_focused_clear_button_clickable(self):
		self.assertTrue(
			".btn-clear:not(:focus)" in self._source("public/scss/dodock/controls.scss"),
			"@dokos: the dodock CSS that keeps a focused clear button clickable is gone.",
		)


class TestDokosPlaywrightSpecs(FrappeTestCase):
	"""@dokos: the fork's UI tests survive the move from Cypress to Playwright.

	The Playwright port (upstream #44053) deleted ``cypress/integration/`` and replaced each
	spec with upstream's Playwright copy. Upstream's copies carry none of the fork's tests,
	so every ``@dokos`` UI test went with them. The two dokos-only specs were moved as raw
	Cypress code to ``playwright/tests/*.js``, which Playwright does not collect (it only
	runs ``*.spec.js``). Nothing failed, because nothing ran them. This guard pins the
	dokos UI tests by title, from outside the spec files a port rewrites.
	"""

	SPECS: ClassVar[dict[str, tuple[str, ...]]] = {
		"control_check.spec.js": (
			"marks a static checked checkbox as checked",
			"does not treat the string '0' as checked",
		),
		"control_link_filters.spec.js": (
			"sends link_filters as list-form triples, not an index-keyed object",
			"overrides same-doctype list filters but keeps other-doctype ones (ft-pr-43035)",
		),
		"control_currency.spec.js": ("falls back from currency precision to float precision",),
		"awesome_bar.spec.js": (
			"lets frecency win a near-tie and marks the result it moved up",
			"pins the result picked for a query, and unlearns it when contradicted",
			"lists a doctype once however many sidebars reach it",
		),
		"list_view.spec.js": ("names the applied filters in a banner, trimming past three",),
		"breadcrumbs.spec.js": ("opens the trail on the desktop launcher",),
		"routing.spec.js": ("records a desk Page, which is a one-segment route",),
		"utils.spec.js": ("should return an empty string when doctype or name is missing",),
	}

	@classmethod
	def _tests_dir(cls):
		return Path(frappe.get_app_path("frappe")).parent / "playwright" / "tests"

	def test_dokos_ui_tests_are_kept(self):
		for spec_name, titles in self.SPECS.items():
			spec = self._tests_dir() / spec_name
			self.assertTrue(spec.exists(), f"@dokos: playwright/tests/{spec_name} is missing.")
			source = spec.read_text(encoding="utf-8")
			for title in titles:
				with self.subTest(spec=spec_name, title=title):
					# assertTrue, not assertRegex: a failure would otherwise dump the whole spec
					self.assertTrue(
						re.search(r"test\(\s*" + re.escape(json.dumps(title)), source),
						f"@dokos: playwright/tests/{spec_name} lost its test {title!r}. "
						"A port took upstream's copy of the spec; restore the fork's test.",
					)

	def test_every_test_file_is_collected(self):
		# Playwright's default testMatch only collects *.spec.js / *.test.js
		stray = sorted(
			path.name
			for path in self._tests_dir().glob("*.js")
			if not path.name.endswith((".spec.js", ".test.js"))
		)
		self.assertEqual(
			stray,
			[],
			"@dokos: these files in playwright/tests never run. Port them to Playwright "
			"and name them *.spec.js.",
		)

	def test_no_cypress_spec_comes_back(self):
		# a backport that touches a deleted Cypress spec resolves modify/delete to "theirs",
		# which restores the whole file. Nothing runs it, and its test is never ported.
		integration_dir = self._tests_dir().parent.parent / "cypress" / "integration"
		resurrected = sorted(path.name for path in integration_dir.glob("*"))
		self.assertEqual(
			resurrected,
			[],
			"@dokos: these Cypress specs never run. Port their new tests to "
			"playwright/tests/*.spec.js and delete them.",
		)


class TestDokosColorPickerSwatchSections(FrappeTestCase):
	"""@dokos: the Color control's swatches keep the fork's palette and titled sections.

	Dodock's ``ControlColor.get_swatches()`` returns its 28-colour palette, then
	"Recent Colors" (colours used in documents of the same doctype/field), the colours
	picked in this session and "Custom Colors" (``frappe.boot.custom_colors``), split
	by ``"divider:<title>"`` entries. ``Picker.set_swatches()`` rebuilds them when the
	recent colours arrive, and ``Picker.setup_swatches()`` renders one titled
	``.swatches`` collection per divider inside ``.swatch-section``. Upstream has a
	single flat list of 12-13 hard-coded swatches.

	The Espresso restyle port #44140 took upstream's picker: it dropped
	``set_swatches()``, the divider handling and the swatch background, hard-coded
	upstream's palette in the control, and left ``swatches_wrapper`` pointing at a
	``.swatch-section`` the template no longer had. Opening a Color field threw a
	TypeError, and ``refresh_swatches()`` threw on every form refresh.
	"""

	METHOD_DEF = re.compile(r"^\t(?:async\s+)?(\w+)\s*\([^)]*\)\s*\{", re.MULTILINE)

	@classmethod
	def _read(cls, relpath):
		return (Path(frappe.get_app_path("frappe")) / relpath).read_text(encoding="utf-8")

	def setUp(self):
		self.picker = self._read("public/js/frappe/color_picker/color_picker.js")
		self.control = self._read("public/js/frappe/form/controls/color.js")

	def test_control_uses_the_fork_swatches(self):
		self.assertRegex(
			self.control,
			r"swatches:\s*this\.get_swatches\(\)",
			"@dokos: ControlColor passes a hard-coded palette to the Picker — the Dodock "
			"palette, recent colors and custom colors are lost.",
		)
		for label in ('__("Recent Colors")', '__("Custom Colors")', '"divider:"'):
			self.assertIn(label, self.control, f"@dokos: ControlColor.get_swatches() lost {label}.")

	def test_picker_methods_called_by_the_control_exist(self):
		defined = set(self.METHOD_DEF.findall(self.picker))
		called = set(re.findall(r"\bthis\.picker\??\.(\w+)\(", self.control))
		self.assertIn("set_swatches", called, "Guard regex is stale: no picker.set_swatches() call.")
		missing = sorted(called - defined)
		self.assertFalse(
			missing,
			f"@dokos: color.js calls picker.{missing}() but color_picker.js does not define it.",
		)

	def test_picker_self_calls_exist(self):
		defined = set(self.METHOD_DEF.findall(self.picker))
		missing = sorted(set(re.findall(r"\bthis\.(\w+)\(", self.picker)) - defined - {"on_change"})
		self.assertFalse(missing, f"@dokos: color_picker.js calls undefined this.{missing}().")

	def test_picker_renders_titled_collections(self):
		wrapper = re.search(
			r"this\.swatches_wrapper\s*=\s*this\.color_picker_wrapper\.getElementsByClassName\(\s*\"([\w-]+)\"",
			self.picker,
		)
		self.assertIsNotNone(wrapper, "Guard regex is stale: swatches_wrapper lookup not found.")
		self.assertIn(
			f'<div class="{wrapper.group(1)}">',
			self.picker,
			f"color_picker.js looks up .{wrapper.group(1)} but its template has no such element.",
		)
		self.assertEqual(wrapper.group(1), "swatch-section", "@dokos: swatches lost their section.")
		for snippet in ('startsWith("divider")', "make_collection(", "swatch.style.backgroundColor"):
			self.assertIn(
				snippet,
				self.picker,
				f"@dokos: Picker.setup_swatches() lost `{snippet}` — titled swatch sections "
				"(or the swatch colour itself) no longer render.",
			)


class TestDokosQueryReportTabulatorAndCsv(FrappeTestCase):
	"""@dokos: query_report.js keeps the Tabulator grid and the CSV prepared report download.

	The fork renders reports with ``TabulatorDataTable``, copies the prepared report
	attachments onto ``data.doc`` and lets "Download Report" pick CSV or JSON from them.
	The #43534 port dropped all three (restored in 350717b0cd); the #44765 port
	(dokos/dodock!12093) dropped them again through a merge of upstream version-16-hotfix.
	Each time ``TabulatorDataTable`` / ``label`` / ``format`` stayed in use while their
	definitions were gone: a ReferenceError on every report render.
	"""

	def _source(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/reports/query_report.js"
		return path.read_text(encoding="utf-8")

	def test_fork_definitions_present(self):
		source = self._source()
		for snippet in (
			'import TabulatorDataTable from "frappe/public/js/frappe/views/reports/tabulator";',
			"data.doc.attachments = data.attachments;",
			'let label = is_csv ? __("Download Report as CSV") : __("Download Report");',
			'let format = is_csv ? "csv" : "json";',
		):
			# assertTrue, not assertIn: a failure would otherwise dump the whole file
			self.assertTrue(snippet in source, f"@dokos: query_report.js lost `{snippet}`")


class TestDokosGanttViewSpecificities(FrappeTestCase):
	"""@dokos: the gantt view keeps a translated, styled Today button and one result sizer.

	Origin e39a5d7b90 ("fix: multiple UI fixes for calendar and gantt view") relabels
	frappe-gantt's Today button with ``__("Today")`` and gives it the ``btn btn-default``
	classes, and overrides ``set_result_height()`` to pin the paging bar at the bottom.

	#44781 (fit view to screen, scroll both ways) added its own ``set_result_height()``
	below the fork's one. A class keeps the last duplicate member, so the fork's method was
	dead code and ESLint failed on ``no-dupe-class-members``. Upstream's version sizes the
	result container from ``.main-section`` and does the same job, so the fork's copy goes.

	The same port calls ``gantt.render()`` again (``on_view_change``, ``scroll_to_today``).
	frappe-gantt rebuilds an English, unstyled Today button on every render, so the fork's
	one-shot styling after the constructor was lost — Mode B, silent. The styling now runs
	in ``style_today_button()`` after each re-render.
	"""

	def _source(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/gantt/gantt_view.js"
		return path.read_text(encoding="utf-8")

	def _method(self, source: str, name: str) -> str:
		start = source.index(f"\n\t{name}(")
		end = source.find("\n\t}\n", start)
		return source[start:end]

	def test_no_duplicate_class_members(self):
		names = re.findall(r"^\t(\w+)\([^)]*\) \{$", self._source(), flags=re.MULTILINE)
		duplicates = sorted({n for n in names if names.count(n) > 1})
		self.assertEqual(
			duplicates,
			[],
			"@dokos: GanttView defines these methods twice; only the last one runs. "
			"A port added its own copy next to the fork's one.",
		)

	def test_today_button_is_translated_and_styled(self):
		source = self._source()
		self.assertIn(
			"\n\tstyle_today_button(gantt) {",
			source,
			"@dokos: GanttView.style_today_button() was dropped — the Today button shows "
			"frappe-gantt's English label without the btn classes.",
		)
		body = self._method(source, "style_today_button")
		self.assertIn("// @dokos", body)
		self.assertIn('textContent = __("Today")', body)
		self.assertIn('classList.add("btn", "btn-default")', body)

	def test_today_button_is_restyled_after_each_render(self):
		source = self._source()
		on_view_change = source[source.index("on_view_change:") :]
		on_view_change = on_view_change[: on_view_change.index("popup:")]
		self.assertIn(
			"me.style_today_button(this);",
			on_view_change,
			"@dokos: every view change re-renders the gantt and rebuilds an English, "
			"unstyled Today button; on_view_change must restyle it.",
		)
		self.assertIn(
			"this.style_today_button(gantt);",
			self._method(source, "scroll_to_today"),
			"@dokos: scroll_to_today() re-renders the gantt; it must restyle the Today button.",
		)


class TestDokosChartCustomOptionArrays(FrappeTestCase):
	"""@dokos: a chart's custom array options go in front of the defaults.

	Origin 953beb236c ("fix: Chart colors"): ``frappe.utils.make_chart_options`` merges a
	custom array such as ``"colors"`` with ``[...custom, ...defaults]``. Upstream merges
	every object with ``Object.assign``, which on arrays overwrites the defaults index by
	index. The line carried no ``@dokos`` marker, so the ``__proto__`` port (#45945,
	dokos/dodock!12477) resolved its conflict to upstream's loop and dropped it — Mode B.
	"""

	def test_custom_arrays_are_prepended(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/utils/utils.js"
		source = path.read_text(encoding="utf-8")
		self.assertIn(
			"chart_args[key] = [...custom_options[key], ...chart_args[key]];",
			source,
			"@dokos: frappe.utils chart options no longer put custom arrays (colors) in front of "
			"the defaults — a port replaced the fork's array merge with upstream's Object.assign.",
		)
		self.assertIn(
			'if (key === "__proto__") continue;',
			source,
			"The upstream __proto__ guard must stay in front of the merge.",
		)


class TestDokosCalendarReadableMonthView(FrappeTestCase):
	"""@dokos: the calendar keeps the v4 reading order and a readable palette.

	The Espresso port (#41278, 3770f933d46) stacked the title above the time on every
	event card (``column-reverse``), so each month-view entry took two lines. The
	attendance sorting port (#41804, cf935ee5f48) ordered events strictly by the list
	sort order (last modified), so multi-day events landed in the middle of a day. The
	soft surface-1 / ink-7 pair also failed WCAG AA for several families (amber 3.0:1).
	Customers who moved from v4 lost a calendar they read at a glance (support ticket,
	2026-11-26).
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		root = Path(frappe.get_app_path("frappe")) / "public"
		cls.js = (root / "js/frappe/views/calendar/calendar.js").read_text(encoding="utf-8")
		cls.scss = (root / "scss/desk/calendar.scss").read_text(encoding="utf-8")

	def test_events_are_ordered_by_start_then_duration(self):
		self.assertIn(
			'eventOrder: ["start", "-duration", "-allDay", "_calendar_order"]',
			self.js,
			"Events must sort by start, longest first, before the list order: "
			"multi-day events stay on top of each day.",
		)

	def test_time_comes_before_the_title(self):
		self.assertNotIn(
			"column-reverse",
			self.scss,
			"calendar.scss must not put the title above the time (column-reverse).",
		)
		self.assertRegex(
			self.scss,
			r"\.fc \.fc-daygrid-event \.fc-event-main-frame \{\s*flex-direction: row;",
			"Month-view events must stay on one line.",
		)

	def test_palette_uses_the_high_contrast_pair(self):
		self.assertIn("var(--surface-${name}-3)", self.js)
		self.assertIn("var(--ink-${name}-9)", self.js)
		self.assertNotIn("var(--surface-${name}-1)", self.js)

	def test_accent_bar_keeps_the_event_color(self):
		"""The text color is mostly ink: as the bar color, every hex event looked black."""
		self.assertIn("var(--fc-event-accent, currentColor)", self.scss)
		self.assertIn('style.setProperty("--fc-event-accent", accent)', self.js)
		self.assertIn("d._accent_color = `var(--ink-${name}-6)`", self.js)
		self.assertIn("d._accent_color = `color-mix(in oklab, ${hex} 85%, var(--ink-gray-9))`", self.js)

	def test_month_view_caps_events_per_day(self):
		"""Twenty events a day made one month-view week taller than the screen."""
		self.assertIn("dayGridMonth: { dayMaxEvents: true }", self.js)
		self.assertIn('moreLinkContent: (arg) => __("+{0} more", [arg.num])', self.js)

	def test_multi_day_timed_events_go_to_the_all_day_row(self):
		"""A 24 h+ timed event filled whole time-grid columns and hid the events next to it."""
		self.assertIn("me.show_multi_day_as_all_day(d);", self.js)
		self.assertIn("d._timed_span = { start: d.start, end: d.end };", self.js)
		self.assertIn("return this.get_timed_span_update_args(event, span, args);", self.js)

	def test_toolbar_wraps_on_phones(self):
		"""The one-line toolbar (#41278) is wider than a phone; #41333 hides the overflow."""
		self.assertRegex(self.js, r"this\.\$toolbar = \$\('<div class=\"[^\"]*\bflex-wrap\b")

	def test_list_result_is_a_table_above_phones_only(self):
		"""An unconditional `display: table` beats the phone rule: lists and calendars outgrow the screen."""
		path = Path(frappe.get_app_path("frappe")) / "public/scss/desk/list.scss"
		rule = path.read_text(encoding="utf-8").split(".result {", 1)[1]
		self.assertNotIn("display: table", rule.split("@media", 1)[0])
		self.assertRegex(rule, r"@media \(min-width: [^{]*\{\s*display: table;")


class TestDokosCalendarEventCardStatusAndTitle(FrappeTestCase):
	"""@dokos: event cards show the Calendar View secondary status and read like Google Calendar.

	The status dot sat on the main frame, so it took a line of its own when the frame was a
	column. In week and day views FullCalendar grows the title container, which pushed the
	time to the bottom of long events.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		root = Path(frappe.get_app_path("frappe")) / "public"
		cls.js = (root / "js/frappe/views/calendar/calendar.js").read_text(encoding="utf-8")
		cls.scss = (root / "scss/desk/calendar.scss").read_text(encoding="utf-8")

	def test_events_carry_the_status_classes(self):
		self.assertIn('d.classNames.push(status_color, "fc-status", `fc-status-${status_color}`)', self.js)
		self.assertIn(".fc-daygrid-event.fc-status .fc-event-main-frame::before", self.scss)
		self.assertIn(".fc-timegrid-event.fc-status .fc-event-title-container::before", self.scss)

	def test_hover_card_spells_the_status_out(self):
		self.assertIn("...this.get_status_rows(info, rows)", self.js)

	def test_week_view_puts_the_time_under_the_title(self):
		self.assertRegex(
			self.scss,
			r"\.fc \.fc-timegrid-event \.fc-event-title-container \{\s*order: -1;\s*flex-grow: 0;",
			"Week and day views must show the title first and the time right under it.",
		)


class TestDokosDarkgreyIndicatorContrast(FrappeTestCase):
	"""@dokos: the darkgrey indicator pill keeps Espresso's light gray surface.

	The palette in espresso/_colors.scss set --surface-gray-5 to #525252 (light) and
	#afafaf (dark), after colors.css. legacy.css draws the darkgrey pill on that token,
	so its text was dark on dark gray (e.g. the calendar status legend).
	"""

	def test_palette_does_not_override_surface_gray_5(self):
		scss = (Path(frappe.get_app_path("frappe")) / "public/scss/espresso/_colors.scss").read_text(
			encoding="utf-8"
		)
		self.assertNotRegex(scss, r"--surface-gray-5\s*:")
