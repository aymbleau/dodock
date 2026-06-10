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
