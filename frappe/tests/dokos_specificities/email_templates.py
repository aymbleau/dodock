# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Transactional email templates.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosEmailMastheadBranding(FrappeTestCase):
	"""@dokos: the standard email masthead falls back to Dokos branding, not Frappe's.

	``templates/emails/standard.html`` renders the masthead link/logo for every
	transactional email built ``with_container``/``header``. When the site configures no
	custom brand logo or ``site_url``, the template's hard-coded defaults must be the Dokos
	ones — ``https://dokos.io`` and ``/assets/frappe/images/dokos-logo.png`` — so a stock
	Dodock install never links its emails to frappeframework.com or ships a Frappe logo.

	Neither default carries a structural marker (they are plain Jinja fallbacks), so the
	espresso email redesign (frappe#41026) reverted both to Frappe's
	(``https://frappeframework.com`` / ``frappe-framework-logo.svg``) — a Mode-B clobber
	that renders fine but ships Frappe branding on a dokos email. Restored + re-tagged with
	an inline ``{# @dokos #}`` marker. This guard reads the template on disk: the dokos
	defaults must be present and the upstream ones must not reappear.
	"""

	@classmethod
	def _source(cls):
		path = Path(frappe.get_app_path("frappe")) / "templates/emails/standard.html"
		return path.read_text(encoding="utf-8")

	def test_dokos_masthead_defaults_present(self):
		source = self._source()
		for needle, what in (
			("'https://dokos.io'", "dokos.io default masthead link"),
			("'/assets/frappe/images/dokos-logo.png'", "dokos-logo.png default brand logo"),
		):
			self.assertIn(
				needle,
				source,
				f"@dokos: the standard email masthead dropped its {what} ({needle}) — the "
				"espresso email redesign (frappe#41026) reverted it to Frappe branding.",
			)

	def test_upstream_masthead_defaults_absent(self):
		source = self._source()
		for needle, what in (
			("frappeframework.com", "frappeframework.com default link"),
			("frappe-framework-logo.svg", "Frappe framework default logo"),
		):
			self.assertNotIn(
				needle,
				source,
				f"@dokos: upstream's {what} ({needle}) reappeared in the standard email "
				"masthead — dokos branding must not be reverted to Frappe's.",
			)
