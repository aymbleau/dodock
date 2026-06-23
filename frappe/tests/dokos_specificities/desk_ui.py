# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Desk UI (JS/SCSS source-read guards).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosInteractionComposer(FrappeTestCase):
	"""@dokos: the InteractionComposer "Add Attachment" control is styled as a button.

	Origin d3260d1bf0 ("fix: multiple UI style fixes") added ``btn btn-default`` to what
	was a bare ``text-muted small`` link. The upstream Octicons removal (#39836) rewrote
	the block and happened to keep the button styling, but stripped the ``// @dokos``
	marker. We re-tagged it; this guard fails if a future refactor drops the styling.
	"""

	def test_add_attachment_keeps_button_styling(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/interaction.js"
		source = js.read_text(encoding="utf-8")

		self.assertIn(
			"btn btn-sm btn-default add-more-attachments",
			source,
			"@dokos: 'Add Attachment' must keep its button styling (btn btn-default), "
			"not regress to a plain text-muted link (origin d3260d1bf0).",
		)
		self.assertIn(
			"@dokos",
			source,
			"@dokos marker for the 'Add Attachment' button styling was dropped — "
			"the next refactor will silently remove the customization.",
		)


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


class TestDokosGridRowSpecificities(FrappeTestCase):
	"""@dokos: grid (table field) row-open behaviour the fork customizes in JS.

	Three small `@dokos` lines in the grid JS were silently dropped by the imperfect
	revert of the grid-sidebar feature (branch ft-pr-40178 / #40178). They compile away
	with no error but break fork behaviour, so this guard reads the source on disk:

	1. grid_row.js keeps ``this.row.toggle(false)`` *commented out* (origin b001f6b096,
	   "Don't hide row when opening it") — opening a row must not hide the original row.
	2. grid_row.js sets ``frappe.web_form.cur_grid`` on open (origin c7a2348002) — the
	   dom.js freeze-backdrop click handler reads it to close an open grid row inside a
	   web form; without the assignment the row cannot be closed by clicking the backdrop.
	3. grid_row_form.js hides ``.grid-footer-toolbar`` in read-only grids alongside the
	   row-actions (toggle_add_delete_button_display).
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
			"c7a2348002). dom.js reads it to close an open grid row in a web form; the "
			"grid-sidebar revert (#40178) dropped the assignment.",
		)

	def test_footer_toolbar_toggled_with_editability(self):
		source = self._grid_row_form_js()
		self.assertRegex(
			source,
			r'\.grid-footer-toolbar"\)\.toggle\(this\.row\.grid\.is_editable\(\)\)',
			"@dokos: grid_row_form.js must hide `.grid-footer-toolbar` in read-only grids "
			"(toggle_add_delete_button_display); the grid-sidebar revert (#40178) dropped it.",
		)


class TestDokosListLayoutActiveLabel(FrappeTestCase):
	"""@dokos: the Saved Layouts dropdown button shows the active layout name.

	``update_active_filter_label()`` rewrites the inner-button text to the active layout
	label through the ``.inner-group-button[data-label=...] button`` selector (origin
	4b61cd0357, "show active filter label on btn when applying saved filter"). The whole
	method is a fork addition — upstream leaves the button showing the static group label.

	The List Filter -> List Layout rewrite (#40105) split ``list_filter.js`` into the
	``list_filter/*`` service files; the behaviour survived in ``list_filter_menu.js`` but
	its ``// @dokos`` marker was stripped (Mode A "survived by luck"). This guard reads the
	JS on disk and fails if the method, the label-writing selector, or the marker is dropped.
	"""

	def _menu_js(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/list/list_filter/list_filter_menu.js"
		return path.read_text(encoding="utf-8")

	def test_update_active_filter_label_defined(self):
		self.assertIn(
			"update_active_filter_label()",
			self._menu_js(),
			"@dokos: update_active_filter_label() (writes the active layout name into the "
			"Saved Layouts button) was dropped — origin 4b61cd0357.",
		)

	def test_label_written_via_inner_group_button_selector(self):
		self.assertIn(
			".inner-group-button[data-label=",
			self._menu_js(),
			"@dokos: the Saved Layouts button label must be rewritten via the "
			"`.inner-group-button[data-label=...] button` selector so it shows the active "
			"layout name, not the static group label.",
		)

	def test_active_label_selector_keeps_dokos_marker(self):
		self.assertRegex(
			self._menu_js(),
			r"inner-group-button\[data-label=[\s\S]{0,200}@dokos",
			"@dokos marker on the active-layout-label selector was dropped — the next "
			"refactor will silently remove the customization (origin 4b61cd0357).",
		)


class TestDokosDeskTheme(FrappeTestCase):
	"""@dokos: the desk bundle must keep loading the dokos (dodock) desk theme.

	The Espresso migration (#40139) replaced only the badge components via
	espresso_components.scss but dropped ``@import "./dokos-desk.scss"`` from the desk
	bundle, orphaning all 33 ``dodock/*`` partials (fonts, controls, sidebar, navbar,
	workspace, forms, grid, report…). The dodock theme is not retired (login.bundle.scss
	still uses ``dodock/css_variables``), so the import must stay. The same PR also stripped
	the ``// @dokos`` markers off the ``$danger`` / ``$light-yellow`` Bootstrap-bridge values
	in espresso/_colors.scss while keeping the values; both are consumed by desk SCSS. This
	guard fails if the desk theme is dropped or those bridge values change again.
	"""

	@property
	def _scss_dir(self) -> Path:
		return Path(frappe.get_app_path("frappe")) / "public/scss"

	def test_desk_bundle_imports_dokos_desk(self):
		bundle = (self._scss_dir / "desk.bundle.scss").read_text(encoding="utf-8")
		self.assertIn(
			"dokos-desk.scss",
			bundle,
			"@dokos: desk.bundle.scss must import dokos-desk.scss (the dokos/dodock desk theme). "
			"The Espresso migration #40139 dropped it, orphaning all 33 dodock/* partials.",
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

	def test_bridge_colors_keep_dokos_values(self):
		colors = (self._scss_dir / "espresso/_colors.scss").read_text(encoding="utf-8")
		self.assertIn(
			"$danger: #e03636",
			colors,
			"@dokos: the $danger bridge value (#e03636) must stay distinct from upstream Espresso "
			"— it is consumed by desk/variables.scss ('danger' theme color).",
		)
		self.assertIn(
			"$light-yellow: #fef4e2",
			colors,
			"@dokos: the $light-yellow bridge value (#fef4e2) must stay — it is consumed by "
			"desk/list.scss (button-variant).",
		)
