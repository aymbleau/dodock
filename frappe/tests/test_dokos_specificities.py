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
- format_value() coerces Text/Small Text values to str before HTML escaping          -> HERE (TestDokosFormatValueResilience)
  (origin ccffcea380; the marker was dropped by upstream port #39892 which
  replaced the block with escape_html(safe_decode(value)).replace — a non-str
  value flows through both unchanged and crashes on .replace).
"""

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


class TestDokosFormatValueResilience(FrappeTestCase):
	"""@dokos: format_value() must coerce Text/Small Text values to str before escaping.

	Origin ccffcea380 ("resilient fix to make sure the value is always converted to
	string") added ``value = cstr(value)`` to the Text/Small Text branch. Upstream port
	#39892 ("render line breaks in Text fields when printing") rewrote the branch as
	``escape_html(safe_decode(value)).replace("\\n", "<br>")`` and dropped the coercion.
	A non-str value (e.g. an int) passes through both ``safe_decode`` and ``escape_html``
	unchanged — both short-circuit on non-str — and then crashes on ``.replace`` with
	``AttributeError``. This guard fails if the coercion is dropped again.
	"""

	def test_non_string_text_value_does_not_crash(self):
		for fieldtype in ("Text", "Small Text"):
			# Without the @dokos cstr() coercion this raises AttributeError.
			result = format_value(12345, {"fieldtype": fieldtype})
			self.assertEqual(result, "12345")

	def test_line_breaks_still_rendered(self):
		# Upstream #39892 behaviour must be preserved alongside the @dokos coercion.
		self.assertEqual(format_value("a\nb", {"fieldtype": "Text"}), "a<br>b")

	def test_html_is_escaped(self):
		# Upstream #39892 escaping (XSS hardening) must be preserved.
		self.assertEqual(format_value("<b>x</b>", {"fieldtype": "Text"}), "&lt;b&gt;x&lt;/b&gt;")
