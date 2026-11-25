# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guard — the ``@dokos`` additions inside ``frappe/gettext/extractors/``.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import inspect
import json
from io import BytesIO
from pathlib import Path

from frappe.gettext.extractors import utils as extractor_utils
from frappe.gettext.extractors.dashboard_chart import extract as extract_dashboard_chart
from frappe.gettext.extractors.doctype import extract as extract_doctype
from frappe.gettext.extractors.workspace import extract as extract_workspace
from frappe.gettext.translate import update_po
from frappe.tests.utils import FrappeTestCase


def _messages(extractor, data: dict) -> list[str]:
	return [
		message for _lineno, _funcname, message, _comments in extractor(BytesIO(json.dumps(data).encode()))
	]


class TestDokosGettextExtractors(FrappeTestCase):
	"""@dokos: the fork extracts more (and different) strings than upstream babel extractors do.

	``frappe/gettext/extractors/`` carries four fork additions that upstream frappe has no
	counterpart for. They are plain module-level code with no call site outside the package,
	so a port that rewrites one of these files from the upstream blob drops them **silently**:
	nothing raises, the catalog just quietly loses the strings and the UI falls back to
	English on the next ``bench update-translations``.
	"""

	def test_doctype_extractor_yields_action_labels(self):
		"""@dokos: DocType ``actions[].label`` is translatable (upstream extracts links only)."""
		self.assertTrue(
			hasattr(extractor_utils, "extract_messages_from_actions"),
			"utils.extract_messages_from_actions (# @dokos) is gone — DocType actions are no longer extracted.",
		)

		messages = _messages(
			extract_doctype,
			{
				"name": "Sales Order",
				"fields": [],
				"links": [{"group": "Billing"}],
				"actions": [{"label": "Create Invoice"}, {"label": "Send Reminder"}, {}],
			},
		)

		self.assertIn("Create Invoice", messages)
		self.assertIn("Send Reminder", messages)
		# the upstream link extraction must keep working next to it
		self.assertIn("Billing", messages)

	def test_docfield_default_values_are_translatable(self):
		"""@dokos: a DocField ``default`` is extracted, unless it is a non-translatable sentinel."""
		sentinels = getattr(extractor_utils, "NOT_TRANSLATED_DEFAULT_VALUES", None)
		self.assertIsNotNone(
			sentinels,
			"utils.NOT_TRANSLATED_DEFAULT_VALUES (# @dokos) is gone — DocField defaults are no longer extracted.",
		)
		extract_messages_from_docfield = extractor_utils.extract_messages_from_docfield

		def extract(field: dict) -> dict[str, int | None]:
			text = json.dumps({"fields": [field]}, indent=1)
			return {
				message: lineno
				for lineno, message, _comment in extract_messages_from_docfield("Sales Order", field, text)
			}

		extracted = extract({"fieldname": "status", "fieldtype": "Select", "default": "Draft"})
		self.assertIn("Draft", extracted)
		self.assertIsNotNone(extracted["Draft"])

		for sentinel in sentinels:
			with self.subTest(default=sentinel):
				extracted = extract({"fieldname": "docstatus", "fieldtype": "Int", "default": sentinel})
				self.assertNotIn(sentinel, extracted)

		# the DocType extractor unpacks every docfield message as (lineno, message, comment)
		messages = _messages(
			extract_doctype,
			{
				"name": "Sales Order",
				"fields": [{"fieldname": "status", "fieldtype": "Data", "default": "Draft"}],
			},
		)
		self.assertIn("Draft", messages)

	def test_workspace_extractor_reads_title_not_label(self):
		"""@dokos: dodock Workspaces are named by ``title``; upstream reads ``label``."""
		messages = _messages(
			extract_workspace,
			{"doctype": "Workspace", "title": "Ventes", "label": "sales-internal", "content": "[]"},
		)

		self.assertIn("Ventes", messages)
		self.assertNotIn("sales-internal", messages)

	def test_workspace_header_text_is_stripped_of_html(self):
		"""@dokos: header/paragraph content is extracted as plain text, not as raw HTML."""
		content = json.dumps(
			[
				{"type": "header", "data": {"text": "<b>Commandes</b>"}},
				{"type": "header", "data": {"text": ""}},
			]
		)
		messages = _messages(
			extract_workspace, {"doctype": "Workspace", "title": "Ventes", "content": content}
		)

		self.assertIn("Commandes", messages)
		self.assertNotIn("<b>Commandes</b>", messages)
		# an empty header must not produce an empty msgid
		self.assertNotIn("", messages)

	def test_workspace_content_text_has_a_line_number(self):
		"""@dokos: header/paragraph texts carry the line of the ``content`` key, like every other string."""
		data = {
			"doctype": "Workspace",
			"title": "Ventes",
			"content": json.dumps([{"type": "header", "data": {"text": "<b>Commandes</b>"}}]),
		}
		extracted = {
			message: lineno
			for lineno, _funcname, message, _comments in extract_workspace(
				BytesIO(json.dumps(data, indent=1).encode())
			)
		}

		self.assertIsNotNone(extracted["Commandes"])


class TestDokosGettextPortSurvivors(FrappeTestCase):
	"""@dokos: gettext fork behaviour that upstream ports of translate.py / extractors rewrite."""

	def test_update_po_keeps_the_keep_obsolete_argument(self):
		"""@dokos: ``update_po(keep_obsolete=)`` is read in the body and passed by ``update-po-files``."""
		self.assertIn("keep_obsolete", inspect.signature(update_po).parameters)

	def test_dashboard_chart_extractor_yields_document_name(self):
		"""@dokos: the Dashboard Chart ``name`` is extracted next to upstream's ``chart_name``."""
		data = {"doctype": "Dashboard Chart", "name": "Ventes mensuelles", "chart_name": "Ventes"}
		messages = _messages(extract_dashboard_chart, data)

		self.assertIn("Ventes mensuelles", messages)
		self.assertIn("Ventes", messages)

	def test_vue_and_ts_sources_are_extracted(self):
		"""@dokos: ``ui/src`` Vue/TS files go through the ui_package extractor."""
		manifest = (Path(__file__).resolve().parents[3] / "babel_extractors.csv").read_text().splitlines()

		self.assertIn("ui/src/**.vue,frappe.gettext.extractors.ui_package.extract", manifest)
		self.assertIn("ui/src/**.ts,frappe.gettext.extractors.ui_package.extract", manifest)
