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


class TestDokosSlidesEngine(FrappeTestCase):
	"""@dokos: Dodock's frappe.ui.Slides engine must survive setup-wizard redesign ports.

	Dodock's slides.js is a fork rewrite (slide_instances, should_skip, async validate,
	done state, text_*_btn labels) that upstream does not have. The setup-wizard redesign
	port frappe#43713 (!11407) deleted show_previous_slide() / show_next_slide() /
	find_next_nonskipped_slide() while their call sites stayed (plus a syntax error),
	re-bound complete-btn in SetupWizard.show_hide_prev_next() although the engine already
	routes it to action_on_complete() (setup_complete posted twice), and switched the nav
	buttons to es-buttons, which have no ``.btn`` class (enable_disable_action_buttons()
	stopped disabling them) and hold icons that ``.text()`` wipes.
	"""

	# hooks a subclass / the slide settings provide, always called behind a `&&` guard
	EXTERNAL_HOOKS: ClassVar[set[str]] = {"action_on_complete", "render_parent_dots", "slide_class"}

	def setUp(self):
		api = TestDokosSetupWizardSlideApi
		self.wizard = api._code(api._read("desk/page/setup_wizard/setup_wizard.js"))
		self.slides = api._code(api._read("public/js/frappe/ui/slides.js"))

	def test_slides_self_calls_are_defined(self):
		defined = TestDokosSetupWizardSlideApi._defined_methods(self.slides)
		missing = sorted(set(re.findall(r"\bthis\.(\w+)\(", self.slides)) - defined - self.EXTERNAL_HOOKS)
		self.assertFalse(
			missing,
			f"@dokos: slides.js calls this.{missing}() but no longer defines it — a port dropped "
			"part of the fork Slides engine (see frappe#43713). Navigation throws a TypeError.",
		)

	def test_complete_button_bound_once(self):
		self.assertIsNone(
			re.search(r"\$complete_btn[^;]*\.on\(\s*[\"']click", self.wizard),
			"@dokos: SetupWizard re-binds complete-btn, but Dodock's Slides already routes it to "
			"action_on_complete() — setup_complete would be posted twice.",
		)

	def test_action_buttons_selector_matches_es_buttons(self):
		self.assertFalse(
			'".btn.action"' in self.slides,
			"@dokos: nav buttons are es-buttons (no .btn class); enable_disable_action_buttons() "
			"must select on .action or required-field gating stops working.",
		)

	def test_nav_button_labels_keep_icons(self):
		for name, source in (("slides.js", self.slides), ("setup_wizard.js", self.wizard)):
			self.assertIsNone(
				re.search(r"_btn\.text\(", source),
				f"@dokos: {name} sets a nav button label with .text(), wiping the es-button "
				"icons and spinner — use set_button_label().",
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

	def test_set_timezone_finds_admin_by_email(self):
		# frappe#46538 (!13282): a user ID can differ from the email. The fork's email
		# path used the email as the User name and silently skipped such an admin.
		from frappe.core.doctype.user.test_user import test_user
		from frappe.desk.page.setup_wizard.setup_wizard import set_timezone

		with test_user(roles=[], generated_id=True, time_zone="Asia/Kolkata") as user:
			self.assertNotEqual(user.name, user.email)
			set_timezone(timezone="Europe/Paris", email=user.email.upper())
			self.assertEqual(frappe.db.get_value("User", user.name, "time_zone"), "Europe/Paris")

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

	def test_formless_add_row_uses_set_default_values(self):
		"""Rows added to a grid without a form (dialog / field group) take their defaults
		from ``frappe.model.set_default_values`` when the grid has a doctype (origin
		bc3733da10f), so dynamic defaults (Today, __user, link defaults) and the doctype
		key are set. Upstream builds the row from raw ``df.default`` values; the port of
		#48201 (ft-pr-48201 / !13515) re-applied that over the fork block.
		"""
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/grid.js"
		source = path.read_text(encoding="utf-8")
		add_row = source[source.index("\tadd_new_row(idx") : source.index("this.df.on_add_row")]
		self.assertIn(
			"frappe.model.set_default_values(defaults)",
			add_row,
			"@dokos: grid.js add_new_row() must fill form-less rows through "
			"frappe.model.set_default_values when the grid has a doctype (origin bc3733da10f).",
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


class TestDokosListViewPeriodFilter(FrappeTestCase):
	"""@dokos: Date/Datetime column headers carry a period picker, and its UI spec stays.

	The fork adds a header button on date columns that applies a predefined period
	(today, this week, last quarter, …) as a ``Timespan`` filter on that column. Upstream
	has no counterpart. Its only behavioural coverage is the ``(@dokos)`` spec at the end
	of ``playwright/tests/list_view.spec.js``. Upstream PR #43420 added a test at the end of
	that file and removed it again in a later commit. When the port resolved the conflict, it
	deleted our trailing block along with upstream's test. Nothing caught that because the
	spec sat in a file upstream rewrites. This guard checks that the list view still wires
	the picker and that its UI spec is still there. Upstream #43757 moved the UI tests from
	Cypress to Playwright and deleted the Cypress copy, so the spec now lives in Playwright.
	"""

	def _list_view_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/list_view.js"
		return path.read_text(encoding="utf-8")

	def _ui_spec(self):
		path = Path(frappe.get_app_path("frappe")).parent / "playwright/tests/list_view.spec.js"
		return path.read_text(encoding="utf-8")

	def test_period_picker_defined_and_wired(self):
		source = self._list_view_js()
		for method in (
			"has_period_filter",
			"get_period_filter_html",
			"setup_period_filter",
			"setup_period_dropdowns",
			"update_period_filter_buttons",
		):
			self.assertIn(
				f"{method}(",
				source,
				f"@dokos: ListView.{method}() was dropped — the date-column period picker is gone.",
			)
		self.assertIn(
			"this.setup_period_filter(); // @dokos",
			source,
			"@dokos: setup_period_filter() is no longer called (or lost its marker) — the "
			"period clear button and menu teardown are not bound.",
		)

	def test_period_picker_ui_spec_present(self):
		spec = self._ui_spec()
		# assertTrue, not assertRegex: a failure would otherwise dump the whole spec file
		self.assertTrue(
			re.search(r'test\(\s*"filters by period from a date column header \(@dokos\)"', spec),
			"@dokos: the UI spec for the date-column period picker was deleted from "
			"playwright/tests/list_view.spec.js. The upstream #43420 port did this when resolving "
			"its conflict. Restore it, because it is the only behavioural coverage of the picker.",
		)
		for selector in (".list-col-period-btn", ".list-col-period-clear", "period-active"):
			self.assertTrue(
				selector in spec,
				f"@dokos: the period-picker UI spec no longer exercises {selector}.",
			)


class TestDokosGetFormLinkEmptyGuard(FrappeTestCase):
	"""@dokos: ``frappe.utils.get_form_link()`` returns "" on a missing doctype or name.

	Upstream throws on ``doctype.toLowerCase()`` of undefined. Several fork callers
	(form/dashboard.js, ui/notifications/notifications.js, views/calendar/event_popup.js)
	do not guard their own call site and depend on the empty string. The only behavioural
	coverage is the ``@dokos`` spec in ``playwright/tests/utils.spec.js``. The upstream #43802
	port (number card NaN) added a test next to it and replaced the whole file with
	upstream's copy, which deleted our spec. Nothing caught that because the spec sat in a
	file upstream rewrites. This guard checks that the early return and its spec both stay.
	"""

	def _utils_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/utils/utils.js"
		return path.read_text(encoding="utf-8")

	def _ui_spec(self):
		path = Path(frappe.get_app_path("frappe")).parent / "playwright/tests/utils.spec.js"
		return path.read_text(encoding="utf-8")

	def test_empty_guard_kept_and_tagged(self):
		self.assertRegex(
			self._utils_js(),
			r"get_form_link: function \([^)]*\) \{\s*"
			r"if \(!doctype \|\| !name\) \{\s*return \"\"; // @dokos",
			'@dokos: get_form_link() no longer returns "" first on a missing doctype or name '
			"(or lost its marker) — unguarded callers throw (origin 7ddd8a586b6).",
		)

	def test_empty_guard_ui_spec_present(self):
		spec = self._ui_spec()
		# assertTrue, not assertRegex: a failure would otherwise dump the whole spec file
		self.assertTrue(
			re.search(r'test\(\s*"should return an empty string when doctype or name is missing"', spec),
			"@dokos: the UI spec for get_form_link()'s empty-string guard was deleted from "
			"playwright/tests/utils.spec.js. The upstream #43802 port did this by taking "
			"upstream's whole file. Restore it, because it is the only behavioural coverage.",
		)
		for call in (
			'run_util(page, "get_form_link", "", "TODO-0001", true)',
			'run_util(page, "get_form_link", "ToDo", "", true)',
		):
			self.assertTrue(
				call in spec,
				f"@dokos: the get_form_link() empty-guard UI spec no longer runs {call}.",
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


class TestDokosLinkClearSettingHidden(FrappeTestCase):
	"""@dokos: System Settings ``allow_clearing_link_fields`` defaults to 1 and is hidden.

	Link fields in dokos always show the clear button: ``ControlLink.is_clear_button_enabled()``
	returns true, so the setting has no effect and stays out of the form (origin a4b1eee1a79).
	The #44725 port re-exported the JSON without ``hidden``. The #45666 port resolved its
	conflict with -Xtheirs and set the default back to 0.
	"""

	def test_setting_defaults_to_on_and_is_hidden(self):
		path = Path(frappe.get_app_path("frappe")) / "core/doctype/system_settings/system_settings.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		field = next(f for f in meta["fields"] if f.get("fieldname") == "allow_clearing_link_fields")
		self.assertEqual(field.get("default"), "1")
		self.assertTrue(field.get("hidden"))


class TestDokosViewSwitcherShortLabels(FrappeTestCase):
	"""@dokos: the view switcher shows the SHORT view name ("List", not "List View").

	Origin "feat(ui): Use short label in view picker". It used to be a ``short_label_map``
	inside ``BaseList.setup_view_menu()``. The #42189 port (tree view UI) moved the labels
	into the shared ``frappe.views.get_view_label_map()`` and dropped the short names
	without trace, so the saved-layouts and kanban specs, which match ``^List$`` and
	``^Kanban$``, went red on develop and were taken for a broken baseline. The #43828 port
	(!11460) then took upstream's whole ``list_saved_layouts.spec.js``, which matches
	"List View" and drops the fork's ``view_row`` helper. This guard checks the short
	labels and the specs that exercise them.
	"""

	def _base_list_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/base_list.js"
		return path.read_text(encoding="utf-8")

	def _spec(self, name):
		path = Path(frappe.get_app_path("frappe")).parent / "playwright/tests" / name
		return path.read_text(encoding="utf-8")

	def test_label_map_uses_short_names(self):
		source = self._base_list_js()
		match = re.search(
			r"// @dokos[^\n]*\n(?://[^\n]*\n)*frappe\.views\.get_view_label_map = \(\) => \(\{(.*?)\}\);",
			source,
			re.S,
		)
		self.assertTrue(
			match,
			"@dokos: frappe.views.get_view_label_map() is gone or lost its @dokos marker.",
		)
		body = match.group(1)
		for view in ("List", "Report", "Kanban", "Calendar", "Planning"):
			self.assertIn(
				f'{view}: __("{view}")',
				body,
				f"@dokos: the view switcher no longer labels {view} with its short name "
				f'(upstream\'s __("{view} View") came back, as in the #42189 port).',
			)
		self.assertNotIn(' View")', body, "@dokos: a long '<X> View' label came back.")

	def test_specs_match_short_labels(self):
		layouts = self._spec("list_saved_layouts.spec.js")
		self.assertTrue(
			'view_row(page, "List").hover()' in layouts,
			"@dokos: list_saved_layouts.spec.js no longer opens the 'List' row through "
			"view_row(). The #43828 port did this by taking upstream's whole file.",
		)
		self.assertFalse(
			'menu_item(page, "List View")' in layouts,
			"@dokos: list_saved_layouts.spec.js matches upstream's 'List View' label again.",
		)
		self.assertTrue(
			"/^Kanban$/" in self._spec("kanban.spec.js"),
			"@dokos: kanban.spec.js no longer matches the short 'Kanban' row label.",
		)


class TestDokosListColumnWidthSpecFocusWait(FrappeTestCase):
	"""@dokos: the column-width spec waits for the settings modal to take focus.

	The List Settings dialog renders before Bootstrap fires ``shown.bs.modal`` and moves
	focus onto the modal. Keystrokes typed in that window are lost, which turned "180"
	into "150180". The fork waits for the focus and checks the input value before and
	after typing. The #43828 port (!11460) took upstream's whole
	``list_view_column_width.spec.js`` and dropped both, bringing the flake back.
	"""

	def test_focus_wait_present(self):
		path = Path(frappe.get_app_path("frappe")).parent / "playwright/tests/list_view_column_width.spec.js"
		spec = path.read_text(encoding="utf-8")
		self.assertTrue(
			'document.activeElement?.classList.contains("modal")' in spec,
			"@dokos: list_view_column_width.spec.js no longer waits for the modal to take "
			"focus before typing (lost keystrokes, '150180').",
		)
		self.assertTrue(
			'await expect(width_input).toHaveValue("180");' in spec,
			"@dokos: list_view_column_width.spec.js no longer checks the typed width.",
		)


class TestDokosGridPaginationSpecFixture(FrappeTestCase):
	"""@dokos: the grid pagination spec runs on the fork's fixture doctype, not on Contact.

	Dodock hides Contact's standard ``phone_nos`` grid (``hideStandardTable()`` in
	contact.js), so ``playwright/tests/grid_pagination.spec.js`` drives the
	``child_table_1`` grid of "Doctype With Child Table" instead. The #43513 port (!11760)
	added upstream's "deletes selected rows from every page" test verbatim: it read
	``cur_frm.doc.phone_nos``, which is undefined on that form, so the test could only
	throw. The same port resurrected ``cypress/integration/grid_pagination.js`` from an
	intermediate upstream commit, although the fork removed Cypress with #43757 (!11456).
	"""

	def test_spec_reads_the_fixture_grid(self):
		path = Path(frappe.get_app_path("frappe")).parent / "playwright/tests/grid_pagination.spec.js"
		code = "\n".join(
			line
			for line in path.read_text(encoding="utf-8").splitlines()
			if not line.strip().startswith("//")
		)
		self.assertIn('data-fieldname="child_table_1"', code)
		for upstream_only in ("phone_nos", "/desk/contact/"):
			self.assertNotIn(
				upstream_only,
				code,
				f"@dokos: grid_pagination.spec.js uses upstream's Contact form again ({upstream_only}); "
				"Dodock hides that grid, the spec runs on the child_table_1 fixture.",
			)

	def test_no_cypress_spec_resurrected(self):
		root = Path(frappe.get_app_path("frappe")).parent / "cypress"
		specs = sorted(str(p.relative_to(root.parent)) for p in root.rglob("*.js")) if root.exists() else []
		self.assertEqual(
			specs,
			[],
			"@dokos: Cypress was removed from the fork (#43757); a port brought Cypress specs "
			"back. Port the test to playwright/tests/ instead.",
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
	``multi_options_dialog``, ``document_timeline``, ``dynamic_links_cards``…) that exist in
	no upstream bundle — a port written against upstream's file drops them, and the feature
	silently never loads.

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

	# The upload-first workflow (upstream 0159d3ef, port !12517) added a second desk
	# uploader with the same hardcoded literal.
	UPLOADERS = (
		"public/js/frappe/form/sidebar/attachments.js",
		"public/js/frappe/form/upload_first.js",
	)

	@classmethod
	def _source(cls, relpath):
		return (Path(frappe.get_app_path("frappe")) / relpath).read_text(encoding="utf-8")

	def test_upload_uses_boot_attachments_folder(self):
		for relpath in self.UPLOADERS:
			with self.subTest(relpath):
				source = self._source(relpath)
				self.assertIn(
					"folder: frappe.boot.attachments_folder",
					source,
					f"@dokos: {relpath} must pass the configurable "
					"frappe.boot.attachments_folder to FileUploader (File.is_attachments_folder).",
				)
				self.assertNotIn(
					'folder: "Home/Attachments"',
					source,
					f'@dokos: upstream\'s hardcoded "Home/Attachments" folder reappeared in {relpath} '
					"— on a dokos site that folder does not exist (v4 renamed it).",
				)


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
		"""The section objects of the user dropdown, in visual order.

		Sliced out of the source rather than parsed: the rows carry closures, so nothing here
		can be evaluated. Upstream #44070 moved the sections out of `create_user_menu()`'s
		`frappe.ui.Dropdown` call into `user_menu_options()`, which the phone Profile page
		lists too, so the slice is anchored on that method's returned array and split on the
		section objects one indent in. A row's own nested `options: [` never registers as a
		section of its own.
		"""
		self.assertIn(
			"options: this.user_menu_options(),",
			self.sidebar_source,
			"create_user_menu() no longer builds its dropdown from user_menu_options().",
		)
		body = re.search(
			r"\n\tuser_menu_options\(\) \{\n.*?\n\t\treturn \[\n(.*?)\n\t\t\];\n\t\}\n",
			self.sidebar_source,
			re.DOTALL,
		)
		self.assertIsNotNone(body, "user_menu_options()'s returned array not found in sidebar.js.")
		return re.split(r"\n\t\t\t\{\n", f"\n{body.group(1)}")[1:]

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


class TestDokosLinkFiltersListMerge(FrappeTestCase):
	"""@dokos: ``link_filters`` are merged into the search filters as a list of triples.

	``ControlLink.parse_filters()`` returns a LIST of ``[fieldname, operator, value]``
	triples (origin 2f5c3d2ca7), where upstream returns a ``{fieldname: value}`` dict and
	merges it by object spread. Re-applying upstream's merge in ``set_custom_query()``
	spreads that list into ``{"0": [...]}``: search.py then filters on a column named
	"0" and every link field with ``link_filters`` answers a 403.

	Two ports did exactly that (ft-pr-40413, then ft-pr-42864), each time replacing the
	``merge_link_field_filters()`` call. playwright/tests/control_link_filters.spec.js
	covers the behaviour; this guard covers the call site, in the unit test job.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		source = (Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/controls/link.js").read_text(
			encoding="utf-8"
		)
		start = source.index("\tset_custom_query(args) {")
		cls.body = source[start : source.index("\tapply_link_field_filters() {", start)]

	def test_link_filters_go_through_the_list_aware_merge(self):
		self.assertIn(
			"args.filters = this.merge_link_field_filters(args.filters, link_filters);",
			self.body,
			"set_custom_query() must merge link_filters with merge_link_field_filters(): "
			"apply_link_field_filters() returns a list of triples, not a dict.",
		)

	def test_link_filters_are_never_object_spread(self):
		self.assertIsNone(
			re.search(r"\.\.\.\s*(link_filters|this\.apply_link_field_filters\(\))", self.body),
			"set_custom_query() spreads link_filters: a list spread into an object becomes "
			'{"0": [...]} and search.py filters on a column named "0".',
		)
		self.assertNotIn(
			"Object.keys(link_filters)",
			self.body,
			"set_custom_query() treats link_filters as a dict; it is a list of triples.",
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
	drag-and-drop reparent. Playwright covers the tree view, but ui_tests are ``allow_failure``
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

	def test_filter_option_constants_are_defined(self):
		# The onboarding/empty-state port #43789 put its own module constants where these
		# lived and dropped them, while the filter dropdowns kept reading them: a
		# ReferenceError as soon as a chart builds its time-interval / timespan filters.
		src = self._source()
		for constant in ("TIME_INTERVAL_OPTIONS", "TIMESPAN_OPTIONS"):
			self.assertGreater(src.count(constant), 1, f"{constant} is no longer used — update the guard")
			self.assertTrue(
				re.search(rf"^const {constant} = \[", src, re.M),
				f"@dokos: chart_widget.js reads {constant} but no longer defines it — a "
				"ReferenceError on every chart with a time filter (dropped by ft-pr-43789).",
			)

	def test_report_chart_colours_reach_the_chart(self):
		# get_report_chart_data() stores the report's own colours in this.colors; they are only
		# of use if get_chart_colors() returns them. #43789 rewrote that method upstream-shaped
		# and every report chart fell back to the Espresso palette.
		src = self._source()
		self.assertIn("this.colors = result.chart.colors; // @dokos", src)
		body = re.search(r"^\tget_chart_colors\(\) \{\n(.*?)^\t\}", src, re.M | re.S)
		self.assertTrue(body, "get_chart_colors() not found — update the guard")
		self.assertIn(
			"this.colors",
			body.group(1),
			"@dokos: get_chart_colors() must fall back to this.colors — the colours a report "
			"chart ships — before the default palette (dropped by ft-pr-43789).",
		)


class TestDokosOnboardingStepLanguage(FrappeTestCase):
	"""@dokos: Onboarding Step keeps its ``language`` field.

	Dodock onboardings are per-language: ``Workspace.get_onboarding_doc()`` swaps a Module
	Onboarding for the one whose ``reference_module_onboarding`` + ``language`` match the
	user, and each Onboarding Step carries the language it is written in (``reqd``, default
	``en``). Upstream has no such field. The onboarding port #43789 added upstream's
	``module_onboarding`` field at the tail of the JSON — exactly where ``language`` sat — and
	the conflict resolution kept upstream's side: the field was gone while ``field_order``
	still named it. No ``@dokos`` marker (JSON), and ``bench migrate`` drops nothing, so the
	column stays but the form, list view and every new step lose the language.
	"""

	def _doctype(self) -> dict:
		path = Path(frappe.get_app_path("frappe")) / "desk/doctype/onboarding_step/onboarding_step.json"
		return json.loads(path.read_text(encoding="utf-8"))

	def test_language_field_is_kept(self):
		fields = {field["fieldname"]: field for field in self._doctype()["fields"]}
		self.assertIn(
			"language",
			fields,
			"@dokos: Onboarding Step must keep its `language` Link field — Dodock onboardings "
			"are per-language (dropped by ft-pr-43789).",
		)
		language = fields["language"]
		self.assertEqual(
			(language["fieldtype"], language["options"], language.get("default"), language.get("reqd")),
			("Link", "Language", "en", 1),
		)

	def test_field_order_names_only_real_fields(self):
		doctype = self._doctype()
		missing = set(doctype["field_order"]) - {field["fieldname"] for field in doctype["fields"]}
		self.assertEqual(
			missing,
			set(),
			f"@dokos: Onboarding Step field_order names fields the DocType no longer defines: {missing}.",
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
		"Notification Webhook URL": "webhook",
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
	(frappe/frappe#43738). The fork fixed it first (5fdfc876f35, keyed on the popover's
	``previewed_name``); upstream then shipped its own fix (#43852, keyed on a
	``link-preview-key`` stored on the element), and the fork converged on that one. This
	guard pins the behaviour either way, plus the fork's own hover delays, which the port
	only kept through a conflict resolution.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/link_preview.js"
		cls.source = path.read_text(encoding="utf-8")

	def _method(self, name: str) -> str:
		body = re.search(rf"\n\t{name}\(.*?\) \{{\n(.*?)\n\t\}}\n", self.source, re.S)
		self.assertIsNotNone(body, f"{name}() is gone from link_preview.js")
		return body.group(1)

	def test_popover_is_keyed_on_the_previewed_document(self):
		self.assertIn(
			'if (!this.popover || this.element.data("link-preview-key") !== this.get_doc_key()) {',
			self._method("setup_popover_control"),
			"@dokos: LinkPreview no longer rebuilds a cached popover when its element now points "
			"at another document — the Connections badge shows the previous payment again.",
		)
		self.assertIn('element.data("link-preview-key", key);', self._method("create_popover"))

	def test_a_late_response_is_dropped(self):
		create_popover = self._method("create_popover")
		self.assertIn(
			"if (preview_data && is_current()) {",
			create_popover,
			"@dokos: a preview that arrives after another link is hovered is rendered (and "
			"cached) on the wrong element again.",
		)
		self.assertIn("element.is(this.element) && this.get_doc_key() === key", create_popover)

	def test_upstream_change_flag_not_resurrected(self):
		self.assertNotIn(
			"this.new_popover",
			self.source,
			"@dokos: upstream's change-event flag reappeared in link_preview.js; it misses "
			"programmatic value changes and adds a change listener on every hover.",
		)

	def test_fork_hover_delays_survive(self):
		delays = [
			re.findall(r"\}, (\d+)\);", self._method(name))
			for name in ("setup_popover_control", "create_popover")
		]
		self.assertEqual(
			delays,
			[["500", "500"], ["10"]],
			"@dokos: the link preview's hover delays went back to upstream's 100 / 1000 / 1000 ms "
			"(the fork uses 500 / 500 / 10 since 50996606ded).",
		)


class TestDokosAwesomeBarSearchMemory(FrappeTestCase):
	"""@dokos: the awesome bar remembers each pick and keeps it pinned above hook results.

	``frappe.search.memory`` (search_utils.js) learns which result a user picks for a query
	and pins it on the next search. Two calls feed it outside ``build_options``: ``record``
	when an option is picked, and a second ``pin`` once the ``awesomebar_search`` hook
	results arrive, since they come late and may score above the pin. The mobile-shell port
	(frappe#44070, !11869) moved both paths into ``open_option`` / ``merge_hook_results``
	and dropped the two calls. The phone search page reuses those methods, so it records
	and pins too.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		root = Path(frappe.get_app_path("frappe"))
		cls.awesome_bar = (root / "public/js/frappe/ui/toolbar/awesome_bar.js").read_text(encoding="utf-8")
		cls.search_page = (root / "desk/page/search/search.vue").read_text(encoding="utf-8")

	def _method(self, name: str) -> str:
		body = re.search(rf"\n\t{name}\(.*?\) \{{\n(.*?)\n\t\}}\n", self.awesome_bar, re.S)
		self.assertIsNotNone(body, f"{name}() is gone from awesome_bar.js")
		return body.group(1)

	def test_modal_pick_is_recorded(self):
		select = re.search(
			r'"awesomplete-select", function \(e\) \{\n(.*?)\n\t\t\}\);', self.awesome_bar, re.S
		)
		self.assertIsNotNone(select, "the awesomplete-select handler is gone from awesome_bar.js")
		self.assertIn(
			"frappe.search.memory.record($input.val(), o.text.value);",
			select.group(1),
			"@dokos: picking an awesome bar result no longer records it in frappe.search.memory, "
			"so the bar never learns which result a query leads to.",
		)
		self.assertLess(
			select.group(1).index("memory.record"),
			select.group(1).index('$input.val("")'),
			"@dokos: the pick must be recorded before the input holding the query is cleared.",
		)

	def test_hook_results_keep_the_pin(self):
		merge = self._method("merge_hook_results")
		self.assertIn(
			"frappe.search.memory.pin(merged, txt);",
			merge,
			"@dokos: merge_hook_results no longer re-pins the remembered pick, so a late "
			"awesomebar_search hook result can outrank it.",
		)
		self.assertLess(merge.index("memory.pin"), merge.index(".sort("))
		self.assertIn(
			"this.merge_hook_results(this.options, results, txt)", self._method("fetch_hook_results")
		)

	def test_phone_search_page_records_and_pins(self):
		self.assertIn("window.frappe.search.memory.record(text.value, item.option.value);", self.search_page)
		self.assertIn('@select="open"', self.search_page)
		self.assertIn("awesome_bar.merge_hook_results(results.value, from_hook, txt)", self.search_page)


class TestDokosPhoneNotificationsTabContext(FrappeTestCase):
	"""@dokos: the phone notifications page labels its tabs in the "Notifications tab" context.

	fr.po translates that context in the feminine plural, "Non lues" / "Lues", to agree
	with "notifications" (9bf92f7578d). The frappe#48367 port (!13630) moved the tabs into
	@framework/ui/mobile's Notifications, whose default labels carry no context; the desk
	page passes its own tabs to keep it.
	"""

	def test_tabs_keep_their_context(self):
		page = (Path(frappe.get_app_path("frappe")) / "desk/page/notifications/notifications.vue").read_text(
			encoding="utf-8"
		)
		for label in ('__("Unread", null, "Notifications tab")', '__("Read", null, "Notifications tab")'):
			self.assertIn(label, page, f"@dokos: the notifications page lost {label}.")
		self.assertIn(':tabs="tabs"', page, "@dokos: the notifications page no longer passes its tabs.")


class TestDokosAwesomeBarSearchForIcon(FrappeTestCase):
	"""@dokos: the awesome bar's "Search for {0}" option starts with the search icon.

	The icon is concatenated outside ``__()``, so the msgid stays the plain text that
	fr.po translates. The frappe#48394 port (!13636) took upstream's label, which has no
	icon, when it moved the enter hint onto the highlighted item.
	"""

	def test_search_for_option_has_the_icon(self):
		source = (
			Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/toolbar/awesome_bar.js"
		).read_text(encoding="utf-8")
		self.assertRegex(
			source,
			r'frappe\.search\.utils\.make_icon\("search"\) \+\s*__\("Search for \{0\}"',
			"@dokos: the awesome bar's Search for option lost its search icon.",
		)


class TestDokosPageMenuItemDescription(FrappeTestCase):
	"""@dokos: a page menu item's ``menu_description`` data shows as the menu's second line.

	The grouped list actions (5f0813df1fc, email_group_dialog/list_access.js) set
	``menu_description`` on their ``<li>``; ``build_dropdown_options`` in page.js passes it
	to frappe.ui.menu as ``description``. The frappe#45680 port (!12485) replaced that line
	with upstream's ``theme`` and the description vanished.
	"""

	def test_dropdown_options_carry_description(self):
		page_js = (Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/page.js").read_text(
			encoding="utf-8"
		)
		body = re.search(r"\n\tbuild_dropdown_options\(.*?\) \{\n(.*?)\n\t\}\n", page_js, re.S)
		self.assertIsNotNone(body, "build_dropdown_options() is gone from page.js")
		self.assertIn(
			'description: $li.data("menu_description") || undefined,',
			body.group(1),
			"@dokos: page menu items no longer pass menu_description to the menu, so the "
			"grouped list actions lose their 'From N selected documents' line.",
		)


class TestDokosFormBuilderOptionsMaxHeight(FrappeTestCase):
	"""@dokos: the Form Builder's ``options`` property clears ``max_height``.

	The panel turns the ``options`` docfield into a Small Text editor and resets its
	``max_height`` so the editor keeps its full height (2b137bd23ac). The line had no
	marker; the mobile-shell port (frappe#44070, !11869) rewrote the block and dropped it.
	"""

	def test_options_field_clears_max_height(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/form_builder/components/FieldProperties.vue"
		source = path.read_text(encoding="utf-8")
		block = source[source.index('if (df.fieldname === "options") {') :]
		block = block[: block.index("const FIELD_DESCRIPTIONS")]
		self.assertIn(
			'df.max_height = "";',
			block,
			"@dokos: FieldProperties.vue no longer clears max_height on the options editor.",
		)


class TestDokosFormBuilderContainerBackground(FrappeTestCase):
	"""@dokos: the Form Builder canvas keeps no grey background.

	Dokos commented out the ``.form-container`` background in 21e13503ffe. The port of
	frappe#45027 (!12166) resolved its conflict to the upstream side and turned it back on.
	"""

	def test_form_container_has_no_background(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/form_builder/FormBuilder.vue"
		source = path.read_text(encoding="utf-8")
		block = source[source.index("\t.form-container {") :]
		block = block[: block.index("}")]
		self.assertNotIn(
			"\n\t\tbackground-color:",
			block,
			"@dokos: FormBuilder.vue sets a background on .form-container again (21e13503ffe).",
		)


class TestDokosNumberCardColorVariable(FrappeTestCase):
	"""@dokos: a number card exposes its number color as ``--card-color`` on its root.

	``render_card()`` sets the variable from the card's ``color`` (57fdfe6d2fd). The port of
	frappe#45074 (!12222) resolved its conflict to the upstream side and dropped it. It must
	run before the island early return, so island cards keep the variable too.
	"""

	def test_render_card_sets_card_color_before_island(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/widgets/number_card_widget.js"
		source = path.read_text(encoding="utf-8")
		block = source[source.index("async render_card() {") :]
		block = block[: block.index("if (this.island) return this.make_island();")]
		self.assertIn(
			'style.setProperty("--card-color", this.card_doc.color)',
			block,
			"@dokos: number_card_widget.js no longer sets --card-color in render_card() (57fdfe6d2fd).",
		)


class TestDokosChartsPortSpecificities(FrappeTestCase):
	"""@dokos: what the frappe-ui charts port (frappe#44593) dropped from dokos.

	- ``system_settings.py`` lost the ``update_document_timestamp_on_send`` type annotation when the
	  generated block was rewritten for ``use_classic_charts``; the field is still in the JSON.
	- The French number-card captions are keyed by msgid; the port renamed them to
	  "since yesterday" / "since last ..." and left them untranslated.
	"""

	def test_system_settings_keeps_update_document_timestamp_annotation(self):
		source = (
			Path(frappe.get_app_path("frappe")) / "core/doctype/system_settings/system_settings.py"
		).read_text(encoding="utf-8")
		self.assertIn(
			"\t\tupdate_document_timestamp_on_send: DF.Check\n",
			source,
			"@dokos: system_settings.py dropped the update_document_timestamp_on_send annotation.",
		)

	def test_number_card_captions_are_translated_in_french(self):
		po = (Path(frappe.get_app_path("frappe")) / "locale/fr.po").read_text(encoding="utf-8")
		for msgid in ("since yesterday", "since last week", "since last month", "since last year"):
			match = re.search(rf'msgid "{msgid}"\nmsgstr "(.+)"', po)
			self.assertTrue(match, f"@dokos: fr.po has no translation for the number card caption {msgid!r}.")

	def test_report_view_chart_title_is_tagged(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/reports/report_view.js"
		source = path.read_text(encoding="utf-8")
		block = source[source.index("setup_charts_area() {") :]
		block = block[: block.index("charts-inner-wrapper")]
		self.assertIn("// @dokos", block)
		self.assertIn('__("{0} Chart", [__(this.doctype)])', block)


class TestDokosFilterPanelPortSpecificities(FrappeTestCase):
	"""@dokos: what the filter panel port (frappe#44063) dropped from dokos.

	- ``Filter.get_filter_button_text()`` went away with upstream's filter tags, but the fork's
	  filter banner (``FilterArea.get_applied_filter_labels``) still calls it: every list
	  refresh with a popover filter threw ``TypeError``.
	- The child-table loop of ``FieldSelect.build_options`` lost the ``is_virtual`` skip
	  (326277669a8): virtual child fields came back as filters that match nothing.
	- ``update_filter_button`` stopped setting ``has-active-filters``, so neither the list
	  Filter button nor the dashboard chart button was tinted while filters applied.
	- ``Filter.make_field`` lost the JSON / Code / Markdown Editor / HTML Editor -> Data
	  coercion (819f988cacb, untagged) in the frappe#47986 port (!13320): a filter on such a
	  field drew a code editor in the filter row.
	"""

	def _source(self, relpath):
		return (Path(frappe.get_app_path("frappe")) / relpath).read_text(encoding="utf-8")

	def _method(self, source, signature):
		start = source.index(signature)
		end = source.find("\n\t}\n", start)
		return source[start:end]

	def test_banner_label_method_defined_while_called(self):
		base_list = self._source("public/js/frappe/list/base_list.js")
		filter_js = self._source("public/js/frappe/ui/filters/filter.js")
		if "get_filter_button_text()" in base_list:
			self.assertTrue(
				"get_filter_button_text() {" in filter_js,
				"@dokos: Filter.get_filter_button_text() was dropped but the filter banner in "
				"base_list.js still calls it — list refresh throws TypeError.",
			)

	def test_virtual_child_table_fields_are_skipped(self):
		source = self._source("public/js/frappe/ui/filters/field_select.js")
		block = self._method(source, "build_options() {")
		child_loop = block[block.index('child_table_fields, "label"') :]
		self.assertIn(
			"if (df.is_virtual)",
			child_loop,
			"@dokos: FieldSelect offers virtual child-table fields as filters again (326277669a8).",
		)

	def test_editor_fields_are_filtered_as_plain_text(self):
		source = self._source("public/js/frappe/ui/filters/filter.js")
		block = self._method(source, "make_field(df, old_fieldtype) {")
		self.assertRegex(
			block,
			r'\["JSON", "Code", "Markdown Editor", "HTML Editor"\]\.includes\(df\.fieldtype\)\) \{'
			r'\s*df = \{ \.\.\.df, fieldtype: "Data" \};',
			"@dokos: Filter.make_field() must turn JSON, Code, Markdown Editor and HTML Editor "
			"fields into Data, or their filter row draws a code editor (819f988cacb).",
		)

	def test_filter_button_is_tinted_while_filters_apply(self):
		source = self._source("public/js/frappe/ui/filters/filter_list.js")
		block = self._method(source, "update_filter_button() {")
		self.assertIn(
			'toggleClass("has-active-filters"',
			block,
			"@dokos: update_filter_button() no longer sets has-active-filters — the Filter "
			"button and the dashboard chart button lose their active tint.",
		)
		self.assertTrue(
			".filter-button.has-active-filters" in self._source("public/scss/desk/list.scss"),
			"@dokos: desk/list.scss lost the tint of the active Filter button.",
		)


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


class TestDokosFlowLauncherDeskRoot(FrappeTestCase):
	"""@dokos: Flow's launcher joins Desk pages under /desk.

	``get_app_roots()`` reads "desk" from frappe's apps-screen tile, whose route is
	``app_home``. Dodock's ``app_home`` used to be "/app", which only redirects to /desk, so
	the fork kept an explicit "desk" root that ports kept dropping (1ce1362d073, !12344,
	!12561). It is "/desk" since !12596; a port that moves it off /desk loses the launcher.
	"""

	def test_desk_is_an_app_root(self):
		from unittest.mock import patch

		from frappe import hooks
		from frappe.flow.launcher import get_app_roots

		# only frappe's own entry: erpnext/hrms routes would hide a missing root
		with patch.object(frappe, "get_hooks", return_value=hooks.add_to_apps_screen):
			self.assertIn("desk", get_app_roots())


class TestDokosChartCustomOptionsPrependArrays(FrappeTestCase):
	"""@dokos: a chart's custom options put their arrays in front of the defaults.

	``frappe.utils.make_chart`` prepends an array option such as ``colors`` to the default
	one instead of merging it index by index (953beb236c, "fix: Chart colors"). The port of
	frappe#45942 (!12494) took upstream's loop and dropped it.
	"""

	def test_make_chart_prepends_array_options(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/utils/utils.js"
		source = path.read_text(encoding="utf-8")
		loop = source[source.index("for (let key in custom_options)") :]
		loop = loop[: loop.index("set_space_label_ratio")]
		self.assertIn(
			"chart_args[key] = [...custom_options[key], ...chart_args[key]];",
			loop,
			"@dokos: make_chart merges array custom options index by index again (953beb236c).",
		)


class TestDokosDatepickerControls(FrappeTestCase):
	"""The air-datepicker v3 controls keep the fork's web-form locale and Date clear branch.

	Port #46237 replaced the v2 fork of air-datepicker with v3 and took upstream's side of
	``date.js``, ``date_range.js`` and ``datetime.js``. Two fork behaviours went with it:

	- ``get_datepicker_locale()`` fell back from ``frappe.boot.user.language`` straight to
	  English. Web forms and portal pages have no ``frappe.boot.user``, so their pickers lost
	  the page language (``frappe.boot.lang``, origin a6e6fb91e2c).
	- ``ControlDate.set_formatted_input()`` returns early on an empty value (origin
	  99996b6fec). That branch still used the v2 ``datepicker.date = ...`` view reset, which
	  does nothing in v3, and upstream's v3 clear landed after it where it never runs.

	The frappe#47986 port (!13320) added upstream's ``parse()`` after the fork's one (origin
	99996b6fec). The second definition won, and it calls ``eval_expression()``, which
	``ControlDate`` does not have in the fork: every typed date threw ``TypeError``.
	"""

	def read(self, relpath: str) -> str:
		return (Path(frappe.get_app_path("frappe")) / relpath).read_text(encoding="utf-8")

	def test_locale_falls_back_to_the_page_language(self):
		source = self.read("public/js/frappe/form/controls/datepicker_i18n.js")
		self.assertRegex(
			source,
			r"frappe\.boot\?\.user\?\.language\s*\|\|\s*frappe\.boot\?\.lang\s*\|\|",
			"@dokos: get_datepicker_locale() must try frappe.boot.lang before English, or web "
			"form date pickers show English month and day names.",
		)

	def test_date_clear_branch_uses_the_v3_api(self):
		source = self.read("public/js/frappe/form/controls/date.js")
		early_branch = source.split("set_formatted_input(value) {", 1)[1].split("return;", 1)[0]
		self.assertIn(
			"this.clear_datepicker();",
			early_branch,
			"@dokos: the early `if (!value)` branch of ControlDate.set_formatted_input() must "
			"clear the picker silently, or clearing a Date field leaves the old date selected.",
		)
		self.assertIn(
			"this.datepicker.setViewDate(this.get_now_date());",
			early_branch,
			"@dokos: the early `if (!value)` branch must reset the view with setViewDate().",
		)
		self.assertNotRegex(
			source,
			r"\.datepicker\.date\s*=",
			"air-datepicker v3 has no `date` property; use setViewDate().",
		)

	def test_date_control_has_one_parse_that_calls_only_defined_methods(self):
		source = self.read("public/js/frappe/form/controls/date.js")
		self.assertEqual(
			len(re.findall(r"^\tparse\(value\) \{", source, flags=re.MULTILINE)),
			1,
			"@dokos: ControlDate must define parse() once; a second definition replaces the "
			"fork's one (99996b6fec).",
		)
		if "this.eval_expression(" in source:
			self.assertRegex(
				source,
				r"(?m)^\teval_expression\(",
				"@dokos: ControlDate.parse() calls eval_expression(), which date.js does not define.",
			)


class TestDokosNavbarStandardItems(FrappeTestCase):
	"""@dokos: Navbar Settings refuses to delete standard items, and migrate drops the
	standard items no hook declares any more.

	The frappe#46534 port (!12912) replaced validate() with upstream's row checks and
	dropped validate_standard_navbar_items() and the filter in sync_table().
	"""

	def test_deleting_a_standard_item_is_refused(self):
		settings = frappe.get_single("Navbar Settings")
		if not any(item.is_standard for item in settings.help_dropdown + settings.settings_dropdown):
			self.skipTest("no standard navbar item on this site")
		settings._doc_before_save = frappe.copy_doc(settings)
		settings.help_dropdown = [item for item in settings.help_dropdown if not item.is_standard]
		settings.settings_dropdown = [item for item in settings.settings_dropdown if not item.is_standard]

		with self.assertRaises(frappe.ValidationError):
			settings.validate()

	def test_sync_drops_standard_items_no_hook_declares(self):
		from frappe.core.doctype.navbar_settings.navbar_settings import sync_table

		self.addCleanup(frappe.db.delete, "Navbar Item", {"item_label": "Guard Obsolete Item"})
		settings = frappe.get_single("Navbar Settings")
		settings.append(
			"help_dropdown",
			{"item_label": "Guard Obsolete Item", "item_type": "Route", "route": "/x", "is_standard": 1},
		)
		settings.flags.ignore_validate = True
		settings.save()

		sync_table("help_dropdown", "standard_help_items")

		labels = [item.item_label for item in frappe.get_single("Navbar Settings").help_dropdown]
		self.assertNotIn("Guard Obsolete Item", labels)


class TestDokosTextEditorTemplateFieldSelector(FrappeTestCase):
	"""@dokos: the Text Editor keeps importing TemplateFieldSelector while it uses it.

	The template field picker (insert template blot, origin ed8344d49ae "feat: Email
	response templates") is a fork addition: ``text_editor.js`` instantiates
	``new TemplateFieldSelector(...)`` from ``./template_field_selector``. The quill image
	resize port #48141 conflicted on the import block and took upstream's side, which
	dropped the import while the call site stayed. The bundle still builds, but opening
	the field picker throws ``ReferenceError: TemplateFieldSelector is not defined``.
	"""

	def test_template_field_selector_imported_where_used(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/controls/text_editor.js"
		source = js.read_text(encoding="utf-8")
		if "new TemplateFieldSelector(" not in source:
			return
		self.assertRegex(
			source,
			r'import TemplateFieldSelector from "\./template_field_selector";',
			"@dokos: text_editor.js uses TemplateFieldSelector but no longer imports it "
			"(ReferenceError when the template field picker opens).",
		)


class TestDokosCalendarSystemDatetimeEnglish(FrappeTestCase):
	"""@dokos: the calendar formats the dates it sends to the server in English.

	moment's global locale is the user's language (desk.js setup_moment), and locales such
	as ar or fa write non-Latin digits. get_system_datetime() therefore formats with
	``locale("en")`` (ec397d6d417). The frappe#48345 port (!13609) took upstream's new
	``moment(date).format(...)``, which used the user locale again.
	"""

	def test_get_system_datetime_formats_in_english(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/calendar/calendar.js"
		source = path.read_text(encoding="utf-8")
		body = source[source.index("\tget_system_datetime(date) {") :]
		body = body[: body.index("\n\t}")]
		self.assertIn(
			'.locale("en")',
			body,
			"@dokos: calendar.js get_system_datetime() formats dates in the user locale (ec397d6d417).",
		)


class TestDokosServerScriptDisabledFormReadOnly(FrappeTestCase):
	"""@dokos: a Server Script form is read-only while server scripts are off on the site.

	check_safe_exec() calls ``frm.disable_form()`` after the "not available" comment
	(93e6440086f). The frappe#47763 port (!13633) took upstream's rewrapped xcall without it.
	"""

	def test_check_safe_exec_disables_the_form(self):
		path = Path(frappe.get_app_path("frappe")) / "core/doctype/server_script/server_script.js"
		source = path.read_text(encoding="utf-8")
		body = source[source.index("\tcheck_safe_exec(frm) {") :]
		body = body[: body.index("\n\t},")]
		self.assertIn(
			"frm.disable_form();",
			body,
			"@dokos: server_script.js check_safe_exec() no longer disables the form (93e6440086f).",
		)


class TestDokosTrimTableSingleHandler(FrappeTestCase):
	"""@dokos: Trim Table has one handler, on the shared DocType / Customize Form controller.

	The fork moved ``trim_table`` from customize_form.js into frappe.model.DocTypeController
	(public/js/frappe/doctype/index.js), so the DocType form gets it too (2ff4ae1b1db).
	The frappe#47763 port (!13633) brought upstream's form handler back in
	customize_form.js: one click then asked to confirm the column drop twice.
	"""

	def test_customize_form_has_no_own_trim_table_handler(self):
		root = Path(frappe.get_app_path("frappe"))
		customize_form = (root / "custom/doctype/customize_form/customize_form.js").read_text(
			encoding="utf-8"
		)
		controller = (root / "public/js/frappe/doctype/index.js").read_text(encoding="utf-8")
		self.assertIn('frm.trigger("trim_table");', customize_form)
		self.assertIn("\tasync trim_table() {", controller)
		self.assertNotRegex(
			customize_form,
			r"\n\t(async )?trim_table\(frm\)",
			"@dokos: customize_form.js defines its own trim_table again; the controller in "
			"public/js/frappe/doctype/index.js already handles it (2ff4ae1b1db).",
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

	The status dot (56f6b5b7a53) was fixed on v5 only, so develop showed the status in the
	legend alone. In week and day views FullCalendar grows the title container, which
	pushed the time to the bottom of long events.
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


class TestDokosDeskRestV2PortSpecificities(FrappeTestCase):
	"""@dokos: fork behaviour around the desk helpers that frappe#48636 moved to REST v2.

	The port (!13793) removed the local timeline update after a comment is deleted
	(06ec8a398b4), left ``skip_confirm`` deletions on another endpoint than confirmed ones,
	and changed what ``MultiSelectDialog.get_child_result()`` returns. The ocr and
	etransactions apps override that method and return the ``frappe.call`` response.
	"""

	@staticmethod
	def _body(relpath, start, end):
		js = (Path(frappe.get_app_path("frappe")) / "public/js/frappe" / relpath).read_text(encoding="utf-8")
		return js.split(start, 1)[1].split(end, 1)[0]

	def test_comment_deletion_updates_the_timeline(self):
		body = self._body("form/footer/form_timeline.js", "\tdelete_comment(comment_name) {", "\n\t}\n")
		update = body.split("this.frm.apply_docinfo_update({", 1)
		self.assertEqual(
			len(update), 2, "A deleted comment stays in the timeline without the realtime event."
		)
		self.assertIn('action: "delete"', update[1])

	def test_delete_doc_has_one_delete_request(self):
		body = self._body("model/model.js", "\tdelete_doc: function (", "\n\t},\n")
		self.assertEqual(body.count("frappe.call("), 1)
		self.assertRegex(body, r"if \(skip_confirm\) \{\s*perform_delete\(\);\s*return;")
		self.assertRegex(body, r"\n\t\t\tperform_delete,")

	def test_multi_select_dialog_reads_child_rows_from_overrides(self):
		js = self._body("form/multi_select_dialog.js", "MultiSelectDialog = ", "\n};\n")
		self.assertEqual(js.count("this.get_child_result()"), 1)
		rows = js.split("\tasync get_child_rows() {", 1)[1].split("\n\t}\n", 1)[0]
		self.assertIn("this.get_child_result()", rows)
		self.assertIn("result?.message", rows)
