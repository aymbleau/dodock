# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Printing (NF525 fiscal print certification hook, cover pages).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
from frappe.tests.utils import FrappeTestCase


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


class TestDokosCoverPages(FrappeTestCase):
	"""Dokos "Cover Pages" feature: a Print Format carries `cover_page` /
	`cover_page_back` links, and `frappe.utils.print_utils.get_pdf` prepends/appends
	them via `get_pdf(..., cover=dict(front=[...], back=[...]))` (the `# @dokos: Cover
	pages` block).

	The classic-print-format-builder removal (#40805, commit d43f96619e) regenerated
	the Print Format type stub from an upstream-shaped JSON and silently dropped both
	`cover_page` fields from the stub. The data-model fields themselves must stay on the
	doctype, and the cover-page read in print_utils must stay wired, or fork users lose
	their configured cover/back pages on every PDF.
	"""

	def test_print_format_keeps_cover_page_fields(self):
		meta = frappe.get_meta("Print Format")
		for fieldname in ("cover_page", "cover_page_back"):
			self.assertTrue(
				meta.has_field(fieldname),
				f"@dokos: Print Format must keep the `{fieldname}` field — print_utils reads it "
				"to prepend/append cover pages to generated PDFs.",
			)

	def test_get_pdf_accepts_cover_argument(self):
		"""ft-pr-41867's lazy-import pass dropped `cover` from get_pdf's signature while the
		body still built ``CoverPages(cover)`` unconditionally — every caller (print_utils'
		`# @dokos: Cover pages` block passes ``cover=...``) raised
		``TypeError: get_pdf() got an unexpected keyword argument 'cover'``.
		"""
		from frappe.utils.pdf import get_pdf

		pdf = get_pdf("<p>@dokos cover pages guard</p>", cover=None)
		self.assertTrue(pdf)

	def test_cover_pages_read_renders_attached_pdf(self):
		"""Same port also left `CoverPages.read()` calling `PdfReader` with no import in
		scope (the module-level `from pypdf import ... PdfWriter, errors` was dropped and
		no local import was added here) — NameError the first time a Cover Page is actually
		configured with an attachment.
		"""
		import io

		from pypdf import PdfReader, PdfWriter

		from frappe.utils.pdf import CoverPages

		buffer = io.BytesIO()
		writer = PdfWriter()
		writer.add_blank_page(width=72, height=72)
		writer.write(buffer)

		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "dokos_cover_page_guard.pdf",
				"content": buffer.getvalue(),
			}
		).insert()
		self.addCleanup(file_doc.delete)

		cover_page = frappe.get_doc(
			{"doctype": "Cover Page", "cover_page_name": "@dokos guard", "cover_page": file_doc.file_url}
		).insert()
		self.addCleanup(cover_page.delete)

		reader = CoverPages(None).read(cover_page.name)
		self.assertIsInstance(reader, PdfReader)
