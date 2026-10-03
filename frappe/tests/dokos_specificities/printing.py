# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Printing (NF525 fiscal print certification hook, cover pages).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import os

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


class TestDokosGetPrintSpecificities(FrappeTestCase):
	"""frappe.utils.print_utils.get_print must keep its two `# @dokos` blocks:

	- **print tracking** — a `track_print` doctype gets `_printed` stamped (once) on every
	  render, HTML or PDF (schema.py adds the column);
	- **cover pages** — the final `get_pdf` call passes
	  ``cover=dict(front=[cover_page], back=[cover_page_back])``.

	#43337 ("e2e findings on the new builder renderers", commit 73cdba628f) moved the PDF
	pipeline inside get_print's try/finally and rewrote the tail upstream-shaped: both
	blocks vanished, and the `now` import was left orphaned. Nothing crashes — prints just
	stop being tracked and PDFs silently lose their configured cover/back pages.

	Rendering is stubbed; the @sas certification wrapper is bypassed via __wrapped__ so
	the guard sees frappe's own body whether or not certification_caisse is installed.
	"""

	def _get_print(self, **kwargs):
		from types import SimpleNamespace
		from unittest.mock import patch

		from frappe.utils import print_utils

		get_print = getattr(print_utils.get_print, "__wrapped__", print_utils.get_print)
		response = SimpleNamespace(data=b"<p>@dokos get_print guard</p>")
		with patch("frappe.website.serve.get_response_without_exception_handling", return_value=response):
			return get_print(
				"User", "Administrator", print_format="Standard", pdf_generator="wkhtmltopdf", **kwargs
			)

	def test_pdf_passes_cover_pages(self):
		from unittest.mock import patch

		with patch("frappe.utils.pdf.get_pdf", return_value=b"%PDF") as get_pdf:
			self._get_print(as_pdf=True)

		cover = get_pdf.call_args.kwargs.get("cover")
		self.assertIsInstance(
			cover,
			dict,
			"@dokos: get_print must pass the Print Format's cover pages to get_pdf "
			"(`cover=dict(front=[...], back=[...])`) — without it PDFs lose their cover/back pages.",
		)
		self.assertEqual(set(cover), {"front", "back"})

	def test_print_is_tracked(self):
		from types import SimpleNamespace
		from unittest.mock import MagicMock, patch

		tracked = SimpleNamespace(meta=frappe._dict(track_print=1), _printed=None, db_set=MagicMock())
		with patch.object(frappe, "get_doc", return_value=tracked):
			self._get_print()

		tracked.db_set.assert_called_once()
		self.assertEqual(tracked.db_set.call_args.args[0], "_printed")

	def test_print_tracking_is_committed_with_the_request(self):
		from types import SimpleNamespace
		from unittest.mock import MagicMock, patch

		tracked = SimpleNamespace(meta=frappe._dict(track_print=1), _printed=None, db_set=MagicMock())
		previous = frappe.local.flags.commit
		self.addCleanup(setattr, frappe.local.flags, "commit", previous)
		frappe.local.flags.commit = False
		with (
			patch.object(frappe, "get_doc", return_value=tracked),
			patch.object(frappe.db, "commit", side_effect=AssertionError("committed mid-request")),
		):
			self._get_print()

		self.assertFalse(
			tracked.db_set.call_args.kwargs.get("commit"),
			"@dokos: the first print must not commit on the spot: it would commit whatever "
			"the request wrote before printing.",
		)
		self.assertTrue(frappe.local.flags.commit, "the stamp must be committed with the request")

	def test_print_tracking_keeps_first_print_date(self):
		from types import SimpleNamespace
		from unittest.mock import MagicMock, patch

		tracked = SimpleNamespace(
			meta=frappe._dict(track_print=1), _printed="2026-01-01 00:00:00", db_set=MagicMock()
		)
		with patch.object(frappe, "get_doc", return_value=tracked):
			self._get_print()

		tracked.db_set.assert_not_called()


class TestDokosSaferGetVisibleColumnsRehydration(FrappeTestCase):
	"""Print-format Jinja (sandboxed) calls ``get_visible_columns`` → ``safer_get_visible_columns``
	with the child rows as plain dicts. Dodock rehydrates every non-Document row into a real
	child document of ``df.options`` (commit e8aa2fca54c) before calling ``get_visible_columns``,
	because ``is_visible`` calls Document methods (``is_print_hide`` …) that a ``frappe._dict``
	resolves to ``None`` → ``'NoneType' object is not callable``. Upstream's version only
	re-fetches the Meta and passes the dict rows straight through.

	The only tests for this lived in ``frappe/tests/test_safe_exec.py``
	(``TestSaferGetVisibleColumns``), a file upstream does not carry them in — the #43374 port
	(ft-pr-43374) resolved its conflict by deleting the whole class. This guard lives here so
	the next port of that file cannot take it with it.
	"""

	def test_dict_rows_are_rehydrated_before_get_visible_columns(self):
		from unittest.mock import patch

		from frappe.model.base_document import BaseDocument
		from frappe.utils import safe_exec

		df = frappe._dict(options="Has Role", fieldname="roles")
		dehydrated_meta = frappe.get_meta("Has Role").as_dict()
		with patch.object(safe_exec, "get_visible_columns", return_value=[]) as gvc:
			safe_exec.safer_get_visible_columns([frappe._dict(role="System Manager")], dehydrated_meta, df)

		rows = gvc.call_args.args[0]
		self.assertTrue(
			rows and all(isinstance(row, BaseDocument) for row in rows),
			"@dokos: safer_get_visible_columns must rehydrate sandbox dict rows into child "
			"documents of df.options before calling get_visible_columns.",
		)
		self.assertEqual(rows[0].role, "System Manager")

	def test_dict_rows_render_columns(self):
		from frappe.utils.safe_exec import safer_get_visible_columns

		df = frappe._dict(options="Has Role", fieldname="roles")
		cols = safer_get_visible_columns(
			[frappe._dict(role="System Manager")], frappe.get_meta("Has Role").as_dict(), df
		)
		self.assertIsInstance(cols, list)
		self.assertTrue(all(isinstance(c, dict) for c in cols))


class TestDokosLetterToPdfAttachment(FrappeTestCase):
	"""@dokos letter_to_pdf (views/letter.js "Attach to document") must not trust its inputs.

	It used to join the caller's ``title`` into a filesystem path and write the PDF there
	before creating the File, so ``../`` in the title wrote outside private/files; and it
	attached to any ``doctype``/``docname`` without checking the caller could edit it.
	"""

	def setUp(self):
		self.todo = frappe.get_doc({"doctype": "ToDo", "description": "Letter attachment guard"}).insert()

	def test_endpoint_called_by_letter_js_stays_whitelisted(self):
		# views/letter.js POSTs to this dotted path. The #40344 port (ft-pr-40344) replaced
		# the whole @dokos block with upstream's render_report_jinja, so letter PDFs failed.
		from frappe.utils.print_format import get_formatted_letter, letter_to_pdf

		self.assertTrue(letter_to_pdf in frappe.whitelisted, "letter_to_pdf must stay @frappe.whitelist()")
		self.assertIn("<p>Hello</p>", get_formatted_letter("Guard", "<p>Hello</p>"))

	def tearDown(self):
		frappe.set_user("Administrator")

	def _letter_to_pdf(self, title):
		from io import BytesIO
		from unittest.mock import patch

		from pypdf import PdfWriter

		from frappe.utils.print_format import letter_to_pdf

		writer, pdf = PdfWriter(), BytesIO()
		writer.add_blank_page(width=72, height=72)
		writer.write(pdf)
		with patch("frappe.utils.print_format.get_pdf", return_value=pdf.getvalue()):
			letter_to_pdf("<p>Hello</p>", title, attach=True, doctype="ToDo", docname=self.todo.name)

	def _attachments(self):
		return frappe.get_all(
			"File",
			filters={"attached_to_doctype": "ToDo", "attached_to_name": self.todo.name},
			fields=["name", "file_url"],
		)

	def test_title_cannot_escape_private_files(self):
		self._letter_to_pdf("../../../dokos-letter-guard")

		files = self._attachments()
		self.assertEqual(len(files), 1)
		file_url = files[0].file_url
		self.assertTrue(file_url.startswith("/private/files/"), file_url)
		self.assertNotIn("/", file_url.removeprefix("/private/files/"), file_url)

		private_files = os.path.realpath(frappe.get_site_path("private", "files"))
		written = os.path.realpath(frappe.get_doc("File", files[0].name).get_full_path())
		self.assertEqual(os.path.dirname(written), private_files)

	def test_attaching_requires_write_permission_on_the_target(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			self._letter_to_pdf("Dokos letter guard")
		frappe.set_user("Administrator")
		self.assertEqual(self._attachments(), [])
