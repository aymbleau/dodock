# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Regression guard for Dokos-specific (``@dokos`` / ``@lne``) customizations in frappe (Dodock).

This module asserts the *behaviour* of fork customizations directly, so a future
upstream port or refactor cannot drop them again without a red test.

Coverage catalog — every identified specificity and where it is guarded.
"HERE" = a test in this module; otherwise the existing test file that exercises it,
or "inline // @dokos in <path>" for JS/Vue/HTML behaviour that has no runtime Python test.

Desk UI
- Interaction composer "Add Attachment" rendered as a button (btn btn-default),     -> HERE (TestDokosInteractionComposer)
  not a plain text-muted link (origin d3260d1bf0; survived the Octicons rewrite
  #39836 but the marker was stripped and re-added).

Grid (table field) UI — JS, no runtime Python test
- Opening a grid row keeps the original row visible: `this.row.toggle(false)`            -> inline // @dokos in public/js/frappe/form/grid_row.js
  stays commented out (origin b001f6b096, "Don't hide row when opening it").
- Web-form grids set `frappe.web_form.cur_grid` on open (origin c7a2348002): the         -> inline // @dokos in public/js/frappe/form/grid_row.js
  dom.js freeze-backdrop click handler reads it to close the open grid row, so
  dropping the assignment breaks closing a grid row in a web form.
- The grid footer toolbar is hidden in read-only grids alongside row-actions             -> inline // @dokos in public/js/frappe/form/grid_row_form.js
  (toggle_add_delete_button_display).
  All three were silently dropped by the imperfect revert of the grid-sidebar feature
  in branch ft-pr-40178 (#40178); the markers were not restored. Re-tagged with
  why-comments + origin commits so the next grid refactor cannot re-drop them.

Formatters
- format_value() coerces Text/Small Text/Long Text values to str before formatting   -> HERE (TestDokosFormatValueResilience)
  (origin ccffcea380). The marker has been dropped by two successive upstream ports:
  #39892 replaced the block with escape_html(safe_decode(value)).replace, and the
  rich-text port #40140 replaced it again with a BLOCK_TAGS_PATTERN.search(value)
  branch (no escaping). Either way a non-str value flows through unchanged and crashes
  — now even earlier, on re.search with TypeError, then on .replace with AttributeError.

Desk UI / Setup Wizard
- SetupWizard.translate_buttons() translates the wizard nav buttons                  -> HERE (TestDokosSetupWizardTranslateButtons)
  (Complete Setup / Next / Previous); upstream has no such method (origin
  f6196bcfd3, "fix: translations in setup wizard"). The telemetry-opt-out port
  #40036 replaced the method body wholesale with sync_telemetry_preference() while
  leaving the call site in refresh_slides() -> TypeError: this.translate_buttons is
  not a function on every slide refresh, plus lost FR button i18n.

Server Scripts / safe_exec
- exec_safe_globals() exposes frappe.redirect_to_message to server scripts           -> HERE (TestDokosSafeExecNamespace)
  (the `# @dokos` line was dropped by the render/exec separation refactor #39891
  which rebuilt the exec namespace from a fresh literal; server scripts calling
  frappe.redirect_to_message break with AttributeError on the safe namespace).

Document lifecycle (data integrity / NF203 sealing)
- Document.add_submitted_record() records _submitted/_submitted_by on submit         -> HERE (TestDokosSubmitLifecycle)
  (origin a6fe991ba7); Document.register_seal() archives sealed submittables
  (origin 03200521f9). Both are called in _save() on submit; #39891 deleted the
  method bodies while leaving the call sites -> AttributeError on every submit.

Build / dependency manifest (package.json)
- package.json keeps the Dodock identity ("dodock") and the fork-specific frontend       -> HERE (TestDokosPackageJson)
  dependencies that upstream frappe does not ship: the full @editorjs/* plugin
  suite (block editor), @fullcalendar/resource*/adaptive (calendar resource views),
  tabulator-tables (query report grid), and the "**/sass" resolution / pinned
  versions. The datatable bump #39963 replaced the whole file with upstream's
  package.json, dropping every one of these (the deps are still imported by
  calendar.bundle.js, block_editor.bundle.js and report.bundle.js -> broken build).

Build / dependency manifest (pyproject.toml)
- pyproject.toml keeps the fork-specific Python dependencies that upstream frappe          -> HERE (TestDokosPyprojectToml)
  does not ship or pins differently: "googlemaps~=4.10.0" (# @dokos, imported by
  Address.get_coordinates()) and "Faker~=40.23.0" (# @dokos, upstream ships 18.10.1).
  Every gunicorn bump is written against upstream's pyproject.toml and re-clobbers
  both — gunicorn bump #39978 dropped googlemaps entirely (ImportError when the
  Google Settings geolocation path runs) and downgraded Faker, exactly as the two
  prior bumps did (restored by fixes 500337439d and e84c866e20).

Sign up (separate first/last name)
- sign_up(email, first_name, last_name, redirect_to) takes first_name and last_name,    -> HERE (TestDokosSignUpNameContract)
  not a single full_name (the User is created with both fields). The login redesign
  port #39997 reverted the signup form + login.js to upstream's single "full name"
  field, which posts `full_name` to an API that requires `first_name`/`last_name`
  -> sign_up raises TypeError on every signup. Frontend wiring guarded inline via
  // @dokos in templates/signup.html + templates/includes/login/login.js.

Update password (expired reset-link UX)
- _get_user_for_update_password() returns the 410 payload as an object carrying          -> HERE (TestDokosUpdatePasswordExpiredLink)
  `indicator` ("red") and `primary_action` ("Send me a new link") for an expired
  link (origins 04f1ccd9fe, f4d96a9a76 — both dokos). The redesign port #39997
  rewrote www/update-password.html's 410 handler to treat `responseJSON.message`
  as a plain string, dropping both `// @dokos` lines -> the message renders as
  [object Object] and the expired-link action is lost. Frontend wiring guarded
  inline via // @dokos in www/update-password.html.

Query builder (postgres support)
- The date-part query functions Month/Quarter/Year (frappe/query_builder/custom.py)        -> HERE (TestDokosPostgresDatePartFunctions)
  emit dialect-specific SQL: on MariaDB the native YEAR()/MONTH()/QUARTER(), on
  postgres CAST(date_part(...) AS INTEGER) via the _PostgresIntDatePart mixin so the
  result matches MariaDB's integer (otherwise a `2.0` leaks into report JSON/UI). This
  whole postgres branch is a dokos specificity — upstream frappe is MariaDB-only — and
  carries no @dokos marker. Year was added by the YEAR port (PR #40063) and correctly
  followed the pattern; this guard fails if a future port "simplifies" any of these back
  to bare MySQL functions, silently breaking dokos on postgres.

Notifications (generalized external collaboration webhook + Block Editor)
- Notification dispatches channel "External Collaboration Tool" to                          -> HERE (TestDokosNotificationExternalCollaboration)
  send_an_external_collaboration_tool_msg(), which posts through the generalized
  "Incoming Webhook URL" doctype (Slack / Teams / Discord, field incoming_webhook_url).
  send_an_email() and the webhook method both go through render() so Block Editor
  messages render to HTML; render() forces restrict_globals (PR #39999 intent). The
  restrict_globals port #39999 rewrote this into upstream's Slack-only send_a_slack_msg()
  referencing send_slack_message()/self.slack_webhook_url (neither exists in the fork)
  while the dispatch still called send_an_external_collaboration_tool_msg by name
  -> AttributeError on every "External Collaboration Tool" notification; it also
  replaced send_an_email's self.render(context) with a direct render_template of
  self.message, dropping Block Editor handling.

Calendar (PlanningView drag-to-reschedule / drag-to-reassign)
- frappe.desk.calendar.update_event() persists a dragged/resized event (w.save) and        -> HERE (TestDokosCalendarUpdateEvent)
  honours the dokos PlanningView `_assign`-as-resource branch (origin bf774a1b8f) that
  reassigns the underlying ToDo via assign_to.add/remove. The #39974 follow-up #40075
  (commit ad8af38b03), meant only to move ERPNext-only qb helpers out of frappe,
  over-deleted the *entire* body of this whitelisted endpoint while the JS calendar
  kept POSTing to it on every drag -> a silent no-op: reschedules/reassignments looked
  fine but were never written.

Printing (NF525 fiscal print certification)
- frappe.utils.print_utils wraps get_print with the @sas certification hook                 -> HERE (TestDokosPrintCertificationHook)
  (sas_hook_get_print, resolved from the optional `certification_caisse` app inside a
  try/except ImportError with a no-op fallback). The Chromium extraction #40089
  (commit b833181456) replaced that try/except wrapper with a comment but left the
  indented fallback `def` dangling -> `IndentationError: unexpected indent` made the
  whole module unimportable, taking get_print and all PDF/printing down with it.

Desk theme (Espresso migration / SCSS bundle)
- desk.bundle.scss imports dokos-desk.scss, which aggregates the 33 dodock/* desk          -> HERE (TestDokosDeskTheme)
  partials (fonts, controls, sidebar, navbar, workspace, forms, grid, report…). The
  Espresso migration #40139 replaced only the badge components (espresso_components.scss)
  but dropped `@import "./dokos-desk.scss"`, orphaning the whole dokos desk theme while
  the dodock partials stayed on disk (login.bundle.scss still uses dodock/css_variables,
  so the theme was NOT retired — the drop was collateral). Restored + re-tagged inline.
- $danger (#e03636) / $light-yellow (#fef4e2) Bootstrap-bridge values kept distinct        -> HERE (TestDokosDeskTheme)
  from upstream Espresso, consumed by desk/variables.scss ("danger") and desk/list.scss
  (button-variant). #40139 stripped their `// @dokos` markers while the values survived;
  re-tagged inline in espresso/_colors.scss.
Data protection (GDPR / data retention)
- Address personal-data fields keep is_personal_identification_data so                -> HERE (TestDokosAddressPIIFields)
  DataRetentionPolicy.get_pii_fields() anonymizes them (origin 731e76a5f4, data
  retention policies). The quick-entry/mandatory port #40149 re-imported address.json
  and silently dropped the flag from address_title (DocType JSON carries no @dokos
  marker) -> the address title would leak past its retention period.

Migrations (patches.txt fork patch block)
- patches.txt keeps the dokos [pre_model_sync] block (21 frappe.patches.dokos.* entries     -> HERE (TestDokosPatchesTxt)
  wrapped in `# @dokos` markers). The List Layout port #40105 added two rename_list_*
  patches right above the block; its merge commit d4e735367d resolved the conflict by
  deleting the entire dokos block -> a fresh install / migrate silently skips every dokos
  pre_model_sync migration. Restored verbatim from the PR head.

List view (saved layouts dropdown) — JS, guarded via source-read test
- The Saved Layouts inner-button shows the *active layout name* rather than the static    -> HERE (TestDokosListLayoutActiveLabel)
  group label: update_active_filter_label() rewrites the button text through the
  `.inner-group-button[data-label=...] button` selector (origin 4b61cd0357, "show active
  filter label on btn when applying saved filter"). The whole method is a dokos addition —
  upstream leaves the button showing the group label. The List Filter -> List Layout
  rewrite (#40105) split list_filter.js into list_filter/* service files; the behaviour
  survived "by luck" in the generalized list_filter_menu.js but its `// @dokos` marker was
  stripped. Re-tagged inline with a why-comment + origin so the next refactor can't re-drop it.

Desk theme / SCSS (recorded, not all guarded)
- #40139 re-enabled letter-spacing (espresso/_typography.scss) and the ::selection         -> accepted by maintainer
  override (desk/desktop.scss) that dokos had deliberately disabled, and switched the        (kept Espresso); no longer
  highlight.js code theme tomorrow-night-blue -> tomorrow. Maintainer accepted these as      a tracked dokos specificity
  intended Espresso behaviour — recorded here so the decision is auditable, not guarded.
"""

import json
import re
from pathlib import Path
from typing import ClassVar

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils.formatters import format_value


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


class TestDokosPackageJson(FrappeTestCase):
	"""@dokos: package.json keeps the Dodock identity and fork-specific frontend deps.

	The datatable bump #39963 replaced the entire ``package.json`` with upstream
	frappe's file, reverting the package name to ``frappe-framework`` and dropping
	dependencies that the fork's bundles still import:
	  - the ``@editorjs/*`` plugin suite -> ``block_editor.bundle.js``
	  - ``@fullcalendar/resource*`` / ``@fullcalendar/adaptive`` -> ``calendar.bundle.js``
	  - ``tabulator-tables`` -> ``report.bundle.js`` / query report grid
	  - the ``**/sass`` resolution (pinned sass across the dep tree)
	A wholesale upstream-manifest port compiles fine but breaks ``yarn build``. This
	guard fails if any of those fork specificities are dropped again.
	"""

	@classmethod
	def _load_package_json(cls):
		pkg = Path(frappe.get_app_path("frappe")).parent / "package.json"
		return json.loads(pkg.read_text(encoding="utf-8"))

	def test_package_keeps_dodock_identity(self):
		pkg = self._load_package_json()
		self.assertEqual(
			pkg.get("name"),
			"dodock",
			"@dokos: package.json 'name' must stay 'dodock' — a value of 'frappe-framework' "
			"means the whole manifest was clobbered with upstream's package.json.",
		)

	def test_fork_specific_dependencies_present(self):
		pkg = self._load_package_json()
		deps = pkg.get("dependencies", {})
		for dep, used_by in (
			("@fullcalendar/resource", "calendar.bundle.js"),
			("@fullcalendar/adaptive", "calendar.bundle.js"),
			("@editorjs/table", "block_editor.bundle.js"),
			("@editorjs/header", "block_editor.bundle.js"),
			("tabulator-tables", "report.bundle.js"),
		):
			self.assertIn(
				dep,
				deps,
				f"@dokos: dependency '{dep}' (imported by {used_by}) was dropped from "
				"package.json — the fork build will break.",
			)

	def test_sass_resolution_present(self):
		pkg = self._load_package_json()
		self.assertIn(
			"**/sass",
			pkg.get("resolutions", {}),
			"@dokos: the '**/sass' resolution must stay in package.json (pins sass across "
			"the dependency tree); dropped when the manifest was clobbered with upstream's.",
		)


class TestDokosPyprojectToml(FrappeTestCase):
	"""@dokos: pyproject.toml keeps the fork-specific Python dependencies.

	Upstream frappe does not ship ``googlemaps`` and pins ``Faker`` at ``18.10.1``. The
	fork adds ``googlemaps~=4.10.0`` (``# @dokos``, imported by ``Address.get_coordinates()``)
	and bumps ``Faker`` to ``40.23.0`` (``# @dokos``). Every gunicorn bump is written
	against upstream's manifest and re-clobbers both: #39978 removed googlemaps outright
	(``ImportError`` once the Google Settings geolocation path runs) and downgraded Faker —
	the same regression already fixed twice before (500337439d, e84c866e20). Deps bump
	#40072 kept the Faker version but stripped its ``# @dokos`` marker, so this guard now
	asserts the marker too. It fails if either specificity (dep, version, or marker) is
	dropped again.
	"""

	@classmethod
	def _read_pyproject(cls):
		toml = Path(frappe.get_app_path("frappe")).parent / "pyproject.toml"
		return toml.read_text(encoding="utf-8")

	def test_googlemaps_dependency_present(self):
		# googlemaps is imported by frappe/contacts/doctype/address/address.py
		# (Address.get_coordinates); removing the dep is an ImportError at runtime.
		self.assertRegex(
			self._read_pyproject(),
			r'"googlemaps~=[\d.]+",\s*#\s*@dokos',
			"@dokos: 'googlemaps' (imported by Address.get_coordinates) was dropped from "
			"pyproject.toml — geolocation raises ImportError. Gunicorn bumps keep clobbering "
			"it; keep the '# @dokos' marker.",
		)

	def test_faker_pinned_to_dokos_version(self):
		# The fork pins Faker newer than upstream's 18.10.1 (origin 2a6e47d377).
		# The '# @dokos' marker must survive too: deps bump #40072 kept the version
		# (40.x) but stripped the marker, so the next gunicorn bump (written against
		# upstream's manifest) would silently revert Faker to 18.10.1 with no warning.
		pyproject = self._read_pyproject()
		self.assertRegex(
			pyproject,
			r'"Faker~=[\d.]+",\s*#\s*@dokos',
			"@dokos: the '# @dokos' marker on the 'Faker' pin was dropped — gunicorn bumps "
			"keep clobbering it back to upstream's 18.10.1; keep the marker as the warning.",
		)
		match = re.search(r'"Faker~=(\d+)', pyproject)
		self.assertIsNotNone(match, "@dokos: 'Faker' dependency missing from pyproject.toml.")
		self.assertGreaterEqual(
			int(match.group(1)),
			40,
			"@dokos: 'Faker' was downgraded below the fork's pinned 40.x — a gunicorn bump "
			"clobbered it back to upstream's 18.10.1.",
		)


class TestDokosSignUpNameContract(FrappeTestCase):
	"""@dokos: signup captures separate first/last name, and the API requires both.

	The fork's ``sign_up`` whitelisted API takes ``first_name`` and ``last_name`` (the User
	is created with both) — not a single ``full_name``. The login redesign port #39997
	reverted the signup template + ``login.js`` to upstream's single "full name" field,
	which posts ``full_name`` to an API that requires ``first_name``/``last_name`` —
	``sign_up`` then raises ``TypeError`` on every signup. This guard fails if the API
	contract or the frontend wiring regresses to the single-field form.
	"""

	def test_sign_up_api_requires_first_and_last_name(self):
		import inspect

		from frappe.core.doctype.user.user import sign_up

		params = inspect.signature(sign_up).parameters
		self.assertIn(
			"first_name",
			params,
			"@dokos: sign_up() must accept 'first_name' — the dokos signup posts separate "
			"first/last name. Reverting to a single 'full_name' breaks signup with TypeError.",
		)
		self.assertIn(
			"last_name",
			params,
			"@dokos: sign_up() must accept 'last_name' — the dokos signup posts separate "
			"first/last name. Reverting to a single 'full_name' breaks signup with TypeError.",
		)
		self.assertNotIn(
			"full_name",
			params,
			"@dokos: sign_up() must not take a single 'full_name' — the fork splits the name "
			"into first_name/last_name.",
		)

	def test_signup_template_uses_first_and_last_name_fields(self):
		html = (Path(frappe.get_app_path("frappe")) / "templates/signup.html").read_text(encoding="utf-8")
		self.assertIn(
			'id="signup_firstname"',
			html,
			"@dokos: signup.html must keep the separate first-name field (id=signup_firstname); "
			"a single full-name field posts the wrong args to sign_up().",
		)
		self.assertIn(
			'id="signup_lastname"',
			html,
			"@dokos: signup.html must keep the separate last-name field (id=signup_lastname); "
			"a single full-name field posts the wrong args to sign_up().",
		)
		self.assertNotIn(
			'id="signup_fullname"',
			html,
			"@dokos: signup.html must not regress to a single full-name field.",
		)

	def test_login_js_posts_first_and_last_name(self):
		js = (Path(frappe.get_app_path("frappe")) / "templates/includes/login/login.js").read_text(
			encoding="utf-8"
		)
		self.assertIn(
			"args.first_name",
			js,
			"@dokos: login.js must post 'first_name' to sign_up() (#signup_firstname).",
		)
		self.assertIn(
			"args.last_name",
			js,
			"@dokos: login.js must post 'last_name' to sign_up() (#signup_lastname).",
		)
		self.assertNotIn(
			"args.full_name",
			js,
			"@dokos: login.js must not post a single 'full_name' — sign_up() requires "
			"first_name/last_name and will raise TypeError.",
		)


class TestDokosUpdatePasswordExpiredLink(FrappeTestCase):
	"""@dokos: the expired reset-link 410 payload carries indicator + primary_action.

	``_get_user_for_update_password`` (origins 04f1ccd9fe, f4d96a9a76 — both dokos) returns
	an object with ``message``, ``indicator`` ("red") and ``primary_action`` ("Send me a
	new link") when the reset link has expired; ``update_password`` returns it verbatim with
	HTTP 410. The redesign port #39997 rewrote ``www/update-password.html``'s 410 handler to
	treat ``responseJSON.message`` as a plain string, dropping both ``// @dokos`` lines — the
	message renders as ``[object Object]`` and the expired-link action is lost. This guard
	fails if the backend payload shape or the frontend handling regresses.
	"""

	def _make_expired_reset_user(self):
		from frappe.utils import add_to_date, now_datetime
		from frappe.utils.data import sha256_hash

		email = "dokos_expired_reset@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Expired",
					"last_name": "Reset",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)

		# Set a reset key (hashed the way the backend looks it up), then backdate it past
		# the expiry window so _get_user_for_update_password treats the link as expired.
		key = frappe.generate_hash()
		frappe.db.set_value(
			"User",
			email,
			{
				"reset_password_key": sha256_hash(key),
				"last_reset_password_key_generated_on": add_to_date(now_datetime(), seconds=-3600),
			},
		)
		return key

	def test_expired_link_payload_has_indicator_and_action(self):
		from unittest.mock import patch

		from frappe.core.doctype.user.user import _get_user_for_update_password

		key = self._make_expired_reset_user()
		# Force a 1-second expiry window regardless of System Settings caching in the runner
		# (the link was backdated an hour, so it is unambiguously expired), while delegating
		# every other setting — get_system_settings also backs now_datetime()'s timezone read.
		real_get_system_settings = frappe.get_system_settings

		def fake_get_system_settings(key):
			if key == "reset_password_link_expiry_duration":
				return 1
			return real_get_system_settings(key)

		with patch("frappe.get_system_settings", side_effect=fake_get_system_settings):
			result = _get_user_for_update_password(key, None)

		self.assertTrue(
			result.get("message"),
			"@dokos: an expired reset link must return a message (drives the 410 response).",
		)
		self.assertEqual(
			result.get("indicator"),
			"red",
			"@dokos: an expired reset link must carry indicator='red' in the 410 payload "
			"(www/update-password.html reads message.indicator).",
		)
		self.assertTrue(
			result.get("primary_action"),
			"@dokos: an expired reset link must carry a primary_action ('Send me a new link') "
			"in the 410 payload (www/update-password.html reads message.primary_action).",
		)

	def test_update_password_template_reads_object_payload(self):
		html = (Path(frappe.get_app_path("frappe")) / "www/update-password.html").read_text(encoding="utf-8")
		for needle in ("message.message", "message.indicator", "message.primary_action"):
			self.assertIn(
				needle,
				html,
				f"@dokos: update-password.html's 410 handler must read '{needle}' — the dokos "
				"payload is an object {message, indicator, primary_action}, not a plain string.",
			)


class TestDokosPostgresDatePartFunctions(FrappeTestCase):
	"""@dokos: Month/Quarter/Year query functions emit postgres-compatible SQL.

	Upstream frappe is MariaDB-only and uses the native ``YEAR()`` / ``MONTH()`` /
	``QUARTER()`` functions. The fork adds postgres support (frappe/query_builder/custom.py):
	on postgres these emit ``CAST(date_part(...) AS INTEGER)`` via the ``_PostgresIntDatePart``
	mixin, so the result is an integer matching MariaDB's (otherwise ``date_part`` returns
	``double precision`` and a ``2.0`` leaks into report JSON / UI where MariaDB shows ``2``).
	``Year`` was added by the YEAR port (PR #40063) following the same pattern. This whole
	postgres branch carries no ``@dokos`` marker, so a future upstream port could "simplify"
	it back to bare MySQL functions and silently break dokos on postgres. This guard pins both
	dialects for all three functions, independent of the runner's database.
	"""

	@staticmethod
	def _build_sql(cls, postgres):
		from unittest.mock import patch

		from pypika import Field

		import frappe.query_builder.custom as custom

		# _is_postgres() is read in __init__ (selects the date_part vs native branch) and the
		# stored self._postgres drives the CAST wrapper in get_sql — patch it to exercise both
		# dialects regardless of the database the test runner is actually using.
		with patch.object(custom, "_is_postgres", return_value=postgres):
			fn = cls(Field("creation"))
		return fn.get_sql(quote_char='"' if postgres else "`")

	def test_mariadb_emits_native_functions(self):
		from frappe.query_builder.custom import Month, Quarter, Year

		for cls, native in ((Year, "YEAR"), (Month, "MONTH"), (Quarter, "QUARTER")):
			sql = self._build_sql(cls, postgres=False)
			self.assertIn(
				f"{native}(",
				sql,
				f"@dokos: {cls.__name__} must emit the native MariaDB {native}() function.",
			)
			self.assertNotIn(
				"date_part",
				sql,
				f"@dokos: {cls.__name__} must not emit postgres date_part() on MariaDB.",
			)

	def test_postgres_casts_date_part_to_integer(self):
		from frappe.query_builder.custom import Month, Quarter, Year

		for cls, part in ((Year, "year"), (Month, "month"), (Quarter, "quarter")):
			sql = self._build_sql(cls, postgres=True)
			self.assertIn(
				f"date_part('{part}'",
				sql,
				f"@dokos: {cls.__name__} must use date_part('{part}', ...) on postgres "
				"(upstream's native MySQL function does not exist there).",
			)
			self.assertIn(
				"CAST(",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST(... AS INTEGER) (via "
				"_PostgresIntDatePart) so the result is an int like MariaDB, not a 2.0 double.",
			)
			self.assertIn(
				"AS INTEGER)",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST the date_part result AS INTEGER.",
			)


class TestDokosNotificationExternalCollaboration(FrappeTestCase):
	"""@dokos: Notification keeps the generalized "External Collaboration Tool" webhook.

	The fork generalizes Slack into the "Incoming Webhook URL" doctype (Slack / Teams /
	Discord / ...): the Notification channel option is "External Collaboration Tool", the
	target is stored in ``incoming_webhook_url``, and ``send_notification_by_channel``
	dispatches it (``# @dokos``) to ``send_an_external_collaboration_tool_msg``. That method
	and ``send_an_email`` both render via ``render()`` so Block Editor messages render to
	HTML, and ``render()`` forces ``restrict_globals`` (the PR #39999 security intent).

	The restrict_globals port #39999 rewrote the method into upstream's Slack-only
	``send_a_slack_msg`` referencing ``send_slack_message()`` / ``self.slack_webhook_url``
	— neither exists in the fork — while the dispatch still called
	``send_an_external_collaboration_tool_msg`` by name (``AttributeError`` on every such
	notification), and replaced ``send_an_email``'s ``self.render(context)`` with a direct
	``render_template(self.message, ...)`` (Block Editor messages sent as raw JSON). This
	guard fails if any of those regress.
	"""

	@staticmethod
	def _method_source(name):
		import inspect

		from frappe.email.doctype.notification.notification import Notification

		return inspect.getsource(getattr(Notification, name))

	def test_dispatch_targets_an_existing_method(self):
		from frappe.email.doctype.notification.notification import Notification

		self.assertTrue(
			hasattr(Notification, "send_an_external_collaboration_tool_msg"),
			"@dokos: send_an_external_collaboration_tool_msg() was dropped — "
			"send_notification_by_channel() still dispatches 'External Collaboration Tool' "
			"to it by name, so the notification crashes with AttributeError.",
		)
		dispatch = self._method_source("send_notification_by_channel")
		self.assertIn(
			"self.send_an_external_collaboration_tool_msg(",
			dispatch,
			"@dokos: the 'External Collaboration Tool' channel must dispatch to "
			"send_an_external_collaboration_tool_msg() — a Slack-only rewrite breaks the fork.",
		)

	def test_webhook_method_uses_generalized_incoming_webhook(self):
		source = self._method_source("send_an_external_collaboration_tool_msg")
		self.assertIn(
			'"Incoming Webhook URL"',
			source,
			"@dokos: the webhook must post through the generalized 'Incoming Webhook URL' "
			"doctype, not Slack's send_slack_message().",
		)
		self.assertIn(
			"self.incoming_webhook_url",
			source,
			"@dokos: the webhook target is the 'incoming_webhook_url' field, not "
			"'slack_webhook_url' (which does not exist on the fork's Notification).",
		)
		self.assertIn(
			"self.render(context)",
			source,
			"@dokos: the webhook message must go through render() so Block Editor messages render to HTML.",
		)

	def test_send_an_email_renders_through_render(self):
		source = self._method_source("send_an_email")
		self.assertIn(
			"self.render(context)",
			source,
			"@dokos: send_an_email() must build its message via render() to preserve Block "
			"Editor handling; a direct render_template(self.message, ...) sends raw JSON.",
		)

	def test_render_forces_restrict_globals(self):
		source = self._method_source("render")
		self.assertIn(
			"restrict_globals=True",
			source,
			"@dokos: render() must force restrict_globals=True (upstream PR #39999 intent) so "
			"the Email / External Collaboration Tool render path stays sandboxed.",
		)

	def test_notification_channel_options_are_dokos(self):
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		channel = next(f for f in meta["fields"] if f.get("fieldname") == "channel")
		self.assertIn(
			"External Collaboration Tool",
			channel["options"],
			"@dokos: the Notification 'channel' must offer 'External Collaboration Tool' — "
			"reverting to upstream's 'Slack' option clobbers the generalized webhook.",
		)
		self.assertTrue(
			any(f.get("fieldname") == "incoming_webhook_url" for f in meta["fields"]),
			"@dokos: the Notification doctype must keep the 'incoming_webhook_url' field "
			"(Link to 'Incoming Webhook URL'), not Slack's 'slack_webhook_url'.",
		)


class TestDokosCalendarUpdateEvent(FrappeTestCase):
	"""update_event() must persist the dragged event and honour the dokos PlanningView
	`_assign`-as-resource block.

	Follow-up PR #40075 (commit ad8af38b03), meant only to move the ERPNext-only
	get_match_conditions_qb / get_filter_conditions_qb helpers out of frappe, over-deleted:
	it stripped the *entire* body of the whitelisted `frappe.desk.calendar.update_event`
	endpoint — the `end` handling, the dokos PlanningView `_assign` ToDo reassignment
	(origin bf774a1b8f) and the final `w.save()`. The JS calendar still POSTs to this
	endpoint on every drag/resize, so the function became a silent no-op: reschedules and
	resource reassignments looked successful but were never written.
	"""

	def _source(self):
		import inspect

		from frappe.desk import calendar

		return inspect.getsource(calendar.update_event)

	def test_update_event_persists_the_change(self):
		source = self._source()
		self.assertIn(
			"w.save()",
			source,
			"@dokos: update_event() must persist the dragged event via w.save(); the body was "
			"over-deleted by the #39974 follow-up, turning the endpoint into a silent no-op.",
		)
		self.assertIn(
			"for_update=True",
			source,
			"@dokos: update_event() must reload the event doc (frappe.get_doc(..., "
			"for_update=True)) before setting start/end.",
		)

	def test_update_event_keeps_assign_resource_block(self):
		source = self._source()
		self.assertIn(
			'resourceId == "_assign"',
			source,
			"@dokos: update_event() must keep the PlanningView `_assign`-as-resource branch "
			"(origin bf774a1b8f) that reassigns the underlying ToDo when an event is dragged "
			"onto a user's resource row.",
		)
		self.assertIn(
			"from frappe.desk.form.assign_to import add, remove",
			source,
			"@dokos: the `_assign` resource branch reassigns ToDos via assign_to.add/remove; "
			"dropping it breaks PlanningView drag-to-reassign.",
		)


class TestDokosPrintCertificationHook(FrappeTestCase):
	"""frappe.utils.print_utils must stay importable and keep the @sas fiscal
	print-certification hook (NF525 / certification_caisse) wrapping get_print.

	get_print is wrapped with `@sas_hook_get_print`, resolved from an optional
	`certification_caisse` dependency with a no-op decorator fallback when the
	certification app isn't installed (try/except ImportError). The Chromium
	extraction #40089 (commit b833181456) replaced that try/except wrapper with a
	comment but left the indented fallback `def` dangling, so the whole module raised
	`IndentationError: unexpected indent` on import — taking down get_print and all
	PDF/printing with it.
	"""

	def test_print_utils_module_imports(self):
		import importlib

		# A bare import is enough to discriminate the bug: the dropped try/except left
		# an over-indented def that makes the module unparseable.
		module = importlib.import_module("frappe.utils.print_utils")
		self.assertTrue(callable(module.get_print))

	def test_sas_certification_hook_present(self):
		from frappe.utils import print_utils

		self.assertTrue(
			callable(getattr(print_utils, "sas_hook_get_print", None)),
			"@sas: print_utils must expose sas_hook_get_print (the NF525 / certification_caisse "
			"print-certification hook), with a no-op decorator fallback when the optional "
			"certification app isn't installed.",
		)

	def test_get_print_keeps_sas_marker_and_decorator(self):
		import inspect

		from frappe.utils import print_utils

		source = inspect.getsource(print_utils)
		self.assertIn(
			"@sas_hook_get_print",
			source,
			"@sas: get_print must stay decorated with @sas_hook_get_print so fiscal print "
			"certification (certification_caisse) can wrap every printed document.",
		)
		self.assertIn(
			"from certification_caisse import sas_hook_get_print",
			source,
			"@sas: the certification hook must be resolved from certification_caisse inside a "
			"try/except ImportError; #40089 dropped this wrapper and broke module import.",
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


class TestDokosAddressPIIFields(FrappeTestCase):
	"""@dokos: personal fields on the Address DocType keep is_personal_identification_data.

	The Data Retention Policies feature (origin 731e76a5f4) flags personal-data fields with
	``is_personal_identification_data`` so DataRetentionPolicy.get_pii_fields() can anonymize
	them when a retention period elapses (GDPR — FR market). ``address_title`` carried the
	flag like every other personal field (address_line1/2, city, county, state, pincode,
	email_id, phone, fax, map_location).

	The quick-entry/mandatory port (#40149, fix: show address title requirement) re-imported
	address.json and silently dropped the flag from ``address_title`` while adding
	``allow_in_quick_entry`` / ``mandatory_depends_on``. DocType JSON carries no ``@dokos``
	marker, so nothing flagged the loss: the address title would no longer be anonymized,
	leaking personal data past its retention period. This guard reads the JSON on disk and
	fails if any personal Address field loses the flag.
	"""

	# Personal-data fields that must stay flagged for the retention/anonymization policy.
	_PII_FIELDS: ClassVar[set[str]] = {
		"address_title",
		"address_line1",
		"address_line2",
		"city",
		"county",
		"state",
		"pincode",
		"email_id",
		"phone",
		"fax",
		"map_location",
	}

	def test_personal_address_fields_keep_pii_flag(self):
		path = Path(frappe.get_app_path("frappe")) / "contacts/doctype/address/address.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		flagged = {f["fieldname"] for f in schema["fields"] if f.get("is_personal_identification_data")}
		missing = self._PII_FIELDS - flagged
		self.assertFalse(
			missing,
			f"@dokos: these Address personal-data fields lost is_personal_identification_data: "
			f"{sorted(missing)}. DataRetentionPolicy.get_pii_fields() will no longer anonymize "
			"them (GDPR leak). Re-add the flag — a DocType JSON re-import dropped it (origin "
			"731e76a5f4, data retention policies).",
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


class TestDokosPatchesTxt(FrappeTestCase):
	"""@dokos: patches.txt keeps the fork-specific ``[pre_model_sync]`` patch block.

	The fork ships a block of ``frappe.patches.dokos.*`` patches wrapped in ``# @dokos``
	markers in the ``[pre_model_sync]`` section. The List Layout port (#40105) added two
	``rename_list_*`` patches immediately above that block; its merge commit (d4e735367d)
	resolved the patches.txt conflict by deleting the *entire* dokos block — 21 patch
	entries. The deletion compiles and existing sites (which already recorded these in the
	Patch Log) are unaffected, so it passes every upstream test — but a fresh install or a
	fresh ``bench migrate`` will silently skip every dokos pre_model_sync migration
	(auto_repeat non-submittable, rrule events, social provider rename, desk shortcuts,
	workspace masters, comment seen reset, navbar links, …). This guard fails if the block
	or its markers are dropped again.
	"""

	# A representative sample of the dokos [pre_model_sync] patches that must run on a
	# fresh migrate. Not exhaustive — enough to discriminate a wholesale block deletion.
	_REQUIRED_PRE_MODEL_SYNC_PATCHES: ClassVar[tuple[str, ...]] = (
		"frappe.patches.dokos.v1_0.make_auto_repeat_non_submittable",
		"frappe.patches.dokos.v1_2.add_rrule_to_events",
		"frappe.patches.dokos.v2_0.rename_frappe_social_provider",
		"frappe.patches.dokos.v2_0.add_masters_to_custom_workspaces",
		"frappe.patches.dokos.v3_0.correct_links_in_navbar",
		"frappe.core.doctype.role.patches.dokos_v3_26_fix_desk_properties",
		"frappe.patches.dokos.v4_0.migrate_from_message_editor_type_to_message_type",
	)

	@classmethod
	def _read_patches_txt(cls):
		return (Path(frappe.get_app_path("frappe")) / "patches.txt").read_text(encoding="utf-8")

	def test_dokos_pre_model_sync_block_present(self):
		txt = self._read_patches_txt()
		pre_model_sync = txt.split("[post_model_sync]", 1)[0]
		missing = [p for p in self._REQUIRED_PRE_MODEL_SYNC_PATCHES if p not in pre_model_sync]
		self.assertFalse(
			missing,
			"@dokos: these dokos [pre_model_sync] patches were dropped from patches.txt: "
			f"{missing}. They will not run on a fresh install / migrate. A merge resolution "
			"likely deleted the '# @dokos' block wedged next to upstream patches — restore it "
			"verbatim (origin: List Layout port #40105 merge d4e735367d clobbered it).",
		)

	def test_dokos_patch_markers_present(self):
		txt = self._read_patches_txt()
		self.assertGreaterEqual(
			txt.count("# @dokos"),
			4,
			"@dokos: patches.txt lost one or more '# @dokos' section markers (expected the "
			"pre_model_sync block's open/close pair plus the post_model_sync pair). A merge "
			"resolution likely deleted a tagged block — restore it verbatim.",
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
