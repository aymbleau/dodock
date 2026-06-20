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

Formatters
- format_value() coerces Text/Small Text/Long Text values to str before formatting   -> HERE (TestDokosFormatValueResilience)
  (origin ccffcea380). The marker has been dropped by two successive upstream ports:
  #39892 replaced the block with escape_html(safe_decode(value)).replace, and the
  rich-text port #40140 replaced it again with a BLOCK_TAGS_PATTERN.search(value)
  branch (no escaping). Either way a non-str value flows through unchanged and crashes
  — now even earlier, on re.search with TypeError, then on .replace with AttributeError.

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

Avatars / identicon helper
- frappe.utils.get_identicon is the canonical avatar helper in the fork (upstream         -> HERE (TestDokosIdenticonHelper)
  renamed it to get_gravatar). It is wired into safe_exec (server-script sandbox,
  `get_identicon=frappe.utils.get_identicon`) and the deprecated get_gravatar shim in
  deprecation_dumpster (`from frappe.utils import get_identicon`). The Gravatar-removal
  port (#39931) renamed get_identicon -> get_gravatar and redefined the deprecated stubs
  locally, so frappe.utils.get_identicon vanished -> AttributeError when building the
  server-script namespace + ImportError in the get_gravatar shim.

User lifecycle (Contact creation)
- User.on_update honours the fork-only `flags.create_contact_immediately` to create the    -> HERE (TestDokosUserContactImmediately)
  linked Contact synchronously (with ignore_links=True), instead of always enqueuing.
  Used by the User rename flow so the Contact exists before rename (test_user_rename).
  Upstream has neither the flag nor ignore_links; the #39931 port collapsed the branch
  to the upstream enqueue-only form, silently dropping both.

Build / dependency manifest (package.json)
- package.json keeps the Dodock identity ("dodock") and the fork-specific frontend       -> HERE (TestDokosPackageJson)
  dependencies that upstream frappe does not ship: the full @editorjs/* plugin
  suite (block editor), @fullcalendar/resource*/adaptive (calendar resource views),
  tabulator-tables (query report grid), and the "**/sass" resolution / pinned
  versions. The datatable bump #39963 replaced the whole file with upstream's
  package.json, dropping every one of these (the deps are still imported by
  calendar.bundle.js, block_editor.bundle.js and report.bundle.js -> broken build).
"""

import json
from pathlib import Path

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
			"btn btn-default",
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


class TestDokosIdenticonHelper(FrappeTestCase):
	"""@dokos: frappe.utils.get_identicon is the canonical avatar helper and must stay wired.

	Upstream frappe renamed this helper to ``get_gravatar``; dokos keeps ``get_identicon`` and
	references it from ``frappe.utils.safe_exec`` (server-script sandbox) and the deprecated
	``get_gravatar`` shim in ``deprecation_dumpster``. The Gravatar-removal port (#39931)
	renamed ``get_identicon`` -> ``get_gravatar`` and redefined the deprecated stubs locally,
	so ``frappe.utils.get_identicon`` disappeared. That breaks ``exec_safe_globals`` (which
	does ``get_identicon=frappe.utils.get_identicon`` -> ``AttributeError``) and the
	``get_gravatar`` shim (``from frappe.utils import get_identicon`` -> ``ImportError``).
	This guard fails if ``get_identicon`` is renamed/dropped again.
	"""

	def test_get_identicon_exists_and_returns_base64(self):
		from frappe.utils import get_identicon

		url = get_identicon("developers@frappe.io")
		self.assertIsInstance(url, str)
		self.assertTrue(
			url.startswith("data:image/png;base64,"),
			"@dokos: frappe.utils.get_identicon must return a base64 identicon.",
		)

	def test_get_identicon_wired_into_safe_exec(self):
		from frappe.utils.safe_exec import render_safe_globals

		# Without frappe.utils.get_identicon this raises AttributeError while building the namespace.
		safe_globals = render_safe_globals()
		self.assertIn(
			"get_identicon",
			safe_globals.frappe,
			"@dokos: frappe.get_identicon must stay exposed to server scripts (render_safe_globals).",
		)
		self.assertIs(safe_globals.frappe.get_identicon, frappe.utils.get_identicon)

	def test_get_gravatar_shim_resolves(self):
		# The deprecated dumpster shim must still resolve get_identicon.
		from frappe.utils import get_gravatar

		url = get_gravatar("developers@frappe.io")
		self.assertTrue(url.startswith("data:image/png;base64,"))


class TestDokosUserContactImmediately(FrappeTestCase):
	"""@dokos: User.on_update honours flags.create_contact_immediately + ignore_links.

	Dokos creates the linked Contact synchronously (with ``ignore_links=True``) when
	``flags.create_contact_immediately`` is set, instead of always enqueuing — used by the
	User rename flow so the Contact exists before the rename runs (see
	``test_user.test_user_rename``). Upstream frappe has neither the flag nor ``ignore_links``
	in that call. The Gravatar-removal port (#39931) collapsed the branch to the upstream
	enqueue-only form, dropping both. This guard fails if the fork branch is removed again.
	"""

	def test_on_update_keeps_create_contact_immediately_branch(self):
		import inspect

		from frappe.core.doctype.user.user import User

		source = inspect.getsource(User.on_update)
		self.assertIn(
			"create_contact_immediately",
			source,
			"@dokos: User.on_update must honour flags.create_contact_immediately "
			"(synchronous Contact creation for the rename flow).",
		)
		self.assertIn(
			"ignore_links=True",
			source,
			"@dokos: User.on_update must pass ignore_links=True when creating the Contact.",
		)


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
