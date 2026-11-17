# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Printing (NF525 fiscal print certification hook, cover pages).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import os

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosPrintDesignerCleanup(FrappeTestCase):
	def test_cleanup_removes_retained_design_fields(self):
		from unittest.mock import patch

		from frappe.printing.doctype.print_format.print_designer_converter import delete_print_designer_design

		doc = frappe._dict(name="Example", print_designer=0, print_format_builder_beta=1, standard="No")
		meta = frappe._dict(has_field=lambda field: field in {"print_designer_body", "print_designer_header"})
		with (
			patch.object(frappe, "only_for"),
			patch.object(frappe, "get_doc", return_value=doc),
			patch.object(frappe, "get_meta", return_value=meta),
			patch.object(frappe.db, "set_value") as set_value,
		):
			delete_print_designer_design("Example")

		set_value.assert_called_once_with(
			"Print Format", "Example", {"print_designer_body": None, "print_designer_header": None}
		)


class TestPrintEditorPortIntegrity(FrappeTestCase):
	def test_section_condition_reads_document_values(self):
		from frappe.utils.print_format_generator import PrintFormatGenerator

		generator = PrintFormatGenerator.__new__(PrintFormatGenerator)
		generator.doc = frappe.get_doc({"doctype": "User", "first_name": "Example"})
		generator.print_settings = frappe.get_doc({"doctype": "Print Settings"})
		generator._logged_conditions = set()
		section = {"visible_if": "doc.nonexistent == 'Example'", "columns": []}
		generator.set_field_renderers({"sections": [section]})
		self.assertTrue(section["_hidden"])

	def test_html_editor_field_renders_balanced_markup(self):
		from frappe.utils.print_format_generator import PrintFormatGenerator

		generator = PrintFormatGenerator.__new__(PrintFormatGenerator)
		generator.jinja_context = {}
		field = {"fieldtype": "HTML Editor", "renderer": "HTML", "html": "<div>Example"}
		generator.prepare_html(field)
		self.assertEqual(field["_html"], "<div>Example</div>")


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

	def test_sas_certification_hook_wraps_get_print(self):
		"""#44232 (print style picker) inserted `_run_print_pdf_hooks` right above get_print and
		the conflict resolution dropped the `@sas_hook_get_print` line with it. The hook stayed
		defined, so nothing failed: get_print just stopped being certified.

		Read from the source: without certification_caisse the fallback decorator returns the
		function untouched, which leaves no trace to assert on at runtime.
		"""
		import ast
		import inspect

		from frappe.utils import print_utils

		tree = ast.parse(inspect.getsource(print_utils))
		get_print = next(
			node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "get_print"
		)
		self.assertIn(
			"sas_hook_get_print",
			[getattr(decorator, "id", None) for decorator in get_print.decorator_list],
			"@sas: get_print must stay decorated with @sas_hook_get_print (NF525 print certification).",
		)

	def test_sas_certification_hook_wraps_attach_print(self):
		import ast
		import inspect

		from frappe.utils import print_utils

		tree = ast.parse(inspect.getsource(print_utils))
		attach_print = next(
			node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "attach_print"
		)
		self.assertIn(
			"sas_hook_get_print",
			[getattr(decorator, "id", None) for decorator in attach_print.decorator_list],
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

	def test_print_format_type_hints_keep_cover_page_fields(self):
		import ast
		import inspect

		from frappe.printing.doctype.print_format.print_format import PrintFormat

		tree = ast.parse(inspect.getsource(PrintFormat))
		annotations = {
			node.target.id
			for node in ast.walk(tree)
			if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
		}
		self.assertTrue({"cover_page", "cover_page_back"}.issubset(annotations))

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

	def test_cover_pages_wrap_the_chromium_document(self):
		"""#44253 removed wkhtmltopdf, whose get_pdf wrapped its pages in
		`cover_pages.apply_to(...)`. The Chromium get_pdf that replaced it is upstream-shaped:
		it returns the transformer's bytes as they are, so `CoverPages.wrap` is what puts the
		front and back covers around them.
		"""
		import io
		from unittest.mock import patch

		from pypdf import PdfReader, PdfWriter

		from frappe.utils.pdf import CoverPages

		def pdf_of(width):
			buffer = io.BytesIO()
			writer = PdfWriter()
			writer.add_blank_page(width=width, height=72)
			writer.write(buffer)
			return buffer.getvalue()

		covers = {"front": PdfReader(io.BytesIO(pdf_of(10))), "back": PdfReader(io.BytesIO(pdf_of(30)))}
		with patch.object(CoverPages, "read", side_effect=covers.get):
			wrapped = CoverPages(dict(front=["front"], back=["back"])).wrap(pdf_of(20))

		widths = [int(page.mediabox.width) for page in PdfReader(io.BytesIO(wrapped)).pages]
		self.assertEqual(widths, [10, 20, 30], "@dokos: front cover, document, back cover — in that order")

		document = pdf_of(20)
		self.assertIs(CoverPages(dict(front=[None], back=[None])).wrap(document), document)

	def test_chromium_get_pdf_applies_cover_pages(self):
		"""get_pdf must put the covers around the Chromium document on both of its return
		paths: the bytes it returns, and the `output` writer a bulk print appends to."""
		import io
		from unittest.mock import MagicMock, patch

		from pypdf import PdfReader, PdfWriter

		from frappe.utils import pdf as pdfgen

		def pdf_of(width):
			buffer = io.BytesIO()
			writer = PdfWriter()
			writer.add_blank_page(width=width, height=72)
			writer.write(buffer)
			return buffer.getvalue()

		class Transformer:
			def __init__(self, browser):
				pass

			def transform_pdf(self, output=None):
				if not output:
					return pdf_of(20)
				output.append_pages_from_reader(PdfReader(io.BytesIO(pdf_of(20))))
				return output

		covers = {"front": PdfReader(io.BytesIO(pdf_of(10))), "back": PdfReader(io.BytesIO(pdf_of(30)))}
		cover = dict(front=["front"], back=["back"])

		manager = MagicMock()
		manager.acquire.return_value = (MagicMock(), 1)
		with (
			patch("frappe.utils.chromium.ChromiumManager", manager),
			patch("frappe.utils.pdf_generator.browser.Browser"),
			patch("frappe.utils.pdf_generator.pdf_merge.PDFTransformer", Transformer),
			patch.object(pdfgen.CoverPages, "read", side_effect=covers.get),
		):
			content = pdfgen.get_pdf("<p>@dokos</p>", cover=cover)
			writer = pdfgen.get_pdf("<p>@dokos</p>", output=PdfWriter(), cover=cover)

		self.assertEqual(
			[int(page.mediabox.width) for page in PdfReader(io.BytesIO(content)).pages], [10, 20, 30]
		)
		self.assertEqual([int(page.mediabox.width) for page in writer.pages], [10, 20, 30])

	def test_plutoprint_get_pdf_applies_cover_pages(self):
		"""#44644 (PlutoPrint) rewrote get_pdf upstream-shaped and dropped `cover` and
		`CoverPages(cover)`, so every PDF raised NameError. The PlutoPrint branch must put
		the covers around the document on both return paths, like the Chromium one."""
		import io
		from unittest.mock import patch

		from pypdf import PdfReader, PdfWriter

		from frappe.utils import pdf as pdfgen

		def pdf_of(width):
			buffer = io.BytesIO()
			writer = PdfWriter()
			writer.add_blank_page(width=width, height=72)
			writer.write(buffer)
			return buffer.getvalue()

		class Transformer:
			def __init__(self, browser):
				pass

			def transform_pdf(self, output=None):
				if not output:
					return pdf_of(20)
				output.append_pages_from_reader(PdfReader(io.BytesIO(pdf_of(20))))
				return output

		covers = {"front": PdfReader(io.BytesIO(pdf_of(10))), "back": PdfReader(io.BytesIO(pdf_of(30)))}
		cover = dict(front=["front"], back=["back"])

		with (
			patch("frappe.utils.pdf_generator.pluto.PlutoBrowser"),
			patch("frappe.utils.pdf_generator.pluto.plutoprint_can_render", return_value=True),
			patch("frappe.utils.pdf_generator.pdf_merge.PDFTransformer", Transformer),
			patch.object(pdfgen.CoverPages, "read", side_effect=covers.get),
		):
			content = pdfgen.get_pdf("<p>@dokos</p>", pdf_generator="PlutoPrint", cover=cover)
			writer = pdfgen.get_pdf(
				"<p>@dokos</p>", output=PdfWriter(), pdf_generator="PlutoPrint", cover=cover
			)

		self.assertEqual(
			[int(page.mediabox.width) for page in PdfReader(io.BytesIO(content)).pages], [10, 20, 30]
		)
		self.assertEqual([int(page.mediabox.width) for page in writer.pages], [10, 20, 30])

	def test_plutoprint_hook_forwards_cover_pages(self):
		"""get_print hands `cover` to every `pdf_generator` hook through frappe.call, which
		drops kwargs the hook does not declare. #44644 added `get_plutoprint_pdf` without
		`cover`, so PlutoPrint PDFs (the new default) silently lost their cover pages."""
		from unittest.mock import patch

		cover = dict(front=["front"], back=["back"])
		with patch("frappe.utils.pdf.get_pdf", return_value=b"%PDF") as get_pdf:
			frappe.call(
				"frappe.utils.pdf.get_plutoprint_pdf",
				print_format=None,
				html="<p>@dokos</p>",
				options={},
				output=None,
				pdf_generator="PlutoPrint",
				cover=cover,
			)

		self.assertEqual(
			get_pdf.call_args.kwargs.get("cover"),
			cover,
			"@dokos: get_plutoprint_pdf must accept and forward `cover` to get_pdf.",
		)


class TestDokosGetPrintSpecificities(FrappeTestCase):
	"""frappe.utils.print_utils.get_print must keep its two `# @dokos` blocks:

	- **print tracking** — a `track_print` doctype gets `_printed` stamped (once) on every
	  render, HTML or PDF (schema.py adds the column);
	- **cover pages** — the `pdf_generator` hooks and the final `get_pdf` call are handed
	  ``cover=dict(front=[cover_page], back=[cover_page_back])``.

	#43337 ("e2e findings on the new builder renderers", commit 73cdba628f) moved the PDF
	pipeline inside get_print's try/finally and rewrote the tail upstream-shaped: both
	blocks vanished, and the `now` import was left orphaned. Nothing crashes — prints just
	stop being tracked and PDFs silently lose their configured cover/back pages.

	#44253 (wkhtmltopdf removal) dropped the cover block again. Every PDF now leaves get_print
	through a `pdf_generator` hook (`get_chrome_pdf`), so the hook has to carry `cover` too.

	#44232 (print style picker) sends Standard PDFs through the builder renderer and returns
	before the HTML render, so the stamp has to happen on that early return too. #47109 gave
	the print view's builder `download_pdf` the access log and print hooks: it stamps too. Cover pages
	are read from the formats that still leave through the `pdf_generator` hooks (custom
	Jinja formats), which is the case the cover guard renders.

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
				"User", "Administrator", print_format="Standard", pdf_generator="chrome", **kwargs
			)

	def test_pdf_passes_cover_pages(self):
		from unittest.mock import patch

		custom_format = frappe._dict(name="Standard", custom_format=1)
		with (
			patch("frappe.utils.print_utils._print_format_doc_or_none", return_value=custom_format),
			patch("frappe.utils.pdf.get_pdf", return_value=b"%PDF") as get_pdf,
		):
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

	def test_standard_pdf_is_tracked(self):
		from types import SimpleNamespace
		from unittest.mock import MagicMock, patch

		tracked = SimpleNamespace(
			doctype="User",
			name="Administrator",
			meta=frappe._dict(track_print=1),
			_printed=None,
			db_set=MagicMock(),
		)
		with (
			patch.object(frappe, "get_doc", return_value=tracked),
			patch("frappe.www.printview.validate_print"),
			patch("frappe.core.doctype.access_log.access_log.make_access_log"),
			patch(
				"frappe.printing.doctype.print_format.classic_converter.get_default_print_format",
				return_value=frappe._dict(name="Standard"),
			),
			patch("frappe.utils.print_utils._render_builder_pdf", return_value=b"%PDF") as render,
		):
			self._get_print(as_pdf=True)

		render.assert_called_once()
		tracked.db_set.assert_called_once()
		self.assertEqual(
			tracked.db_set.call_args.args[0],
			"_printed",
			"@dokos: a Standard PDF returns from the builder renderer before the HTML render, "
			"and must stamp `_printed` there.",
		)

	def test_builder_pdf_download_is_tracked(self):
		"""#47109 gave the print view's builder `download_pdf` get_print's access log and
		print hooks, but not the fork's `_printed` stamp."""
		from types import SimpleNamespace
		from unittest.mock import MagicMock, patch

		from frappe.utils import print_format_generator

		tracked = SimpleNamespace(
			doctype="User",
			name="Administrator",
			meta=frappe._dict(track_print=1),
			_printed=None,
			db_set=MagicMock(),
		)
		generator = MagicMock()
		generator.return_value.render_pdf.return_value = b"%PDF"
		with (
			patch.object(frappe, "get_doc", return_value=tracked),
			patch("frappe.www.printview.validate_print"),
			patch(
				"frappe.www.printview.resolve_print_format",
				return_value=(frappe._dict(name="Standard"), True),
			),
			patch("frappe.core.doctype.access_log.access_log.make_access_log"),
			patch.object(print_format_generator, "PrintFormatGenerator", generator),
		):
			print_format_generator.download_pdf("User", "Administrator")

		generator.return_value.render_pdf.assert_called_once()
		tracked.db_set.assert_called_once()
		self.assertEqual(
			tracked.db_set.call_args.args[0],
			"_printed",
			"@dokos: the print view's builder PDF download must stamp `_printed` too.",
		)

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


class TestDokosLetterToPdfStaysRemoved(FrappeTestCase):
	"""@dokos: the Letters feature (letter_to_pdf) stays removed.

	Its only UI, views/letter.js, had not been bundled since commit 67719c0ee76, so the
	whitelisted endpoint, get_formatted_letter and the letter template were dead code and
	were removed. A port or rebase that brings any of it back fails here.
	"""

	def test_letter_endpoint_is_gone(self):
		from frappe.utils import print_format

		for name in ("letter_to_pdf", "get_formatted_letter"):
			with self.subTest(name=name):
				self.assertFalse(hasattr(print_format, name), f"print_format.{name} was re-added")

		exposed = {f"{fn.__module__}.{fn.__qualname__}" for fn in frappe.whitelisted}
		self.assertNotIn("frappe.utils.print_format.letter_to_pdf", exposed)

	def test_letter_ui_and_template_are_gone(self):
		for path in (
			("public", "js", "frappe", "views", "letter.js"),
			("templates", "letters", "standard.html"),
		):
			with self.subTest(path="/".join(path)):
				self.assertFalse(os.path.exists(frappe.get_app_path("frappe", *path)))


class TestDokosPrintPreviewPageMargin(FrappeTestCase):
	"""printview.get_page_margin must resolve every name it uses.

	The #44255 port (chrome pdfs use the print format's @page margin) was cut from an
	upstream tree that already carried #44253 (wkhtmltopdf removal), which is not in the
	fork. It rewrote the generator check to `resolve_pdf_generator(print_format)` without
	the import that #44253 adds to printview.py -> NameError on the print preview of every
	print format that has custom CSS.
	"""

	def test_chrome_format_with_css_previews_its_page_margin(self):
		from frappe.www.printview import get_page_margin

		print_format = frappe._dict(
			css="@page { margin: 40mm 10mm 20mm 30mm; }",
			pdf_generator="chrome",
			print_format_type="Jinja",
		)
		self.assertEqual(get_page_margin(print_format), "40mm 10mm 20mm 30mm")


class TestDokosPrintFormatListDropsStandard(FrappeTestCase):
	"""@dokos: the print format picker drops "Standard" when the doctype has a default.

	``frappe.meta.get_print_formats`` (model/meta.js) shifts "Standard" off the list
	before it moves the default format to the front (5de3acc0e37). The port of
	frappe#45242 (!12509, print format roles) rewrote that branch and dropped the line.
	The shift must stay inside the default-format branch: a default limited to other
	roles skips the branch and keeps Standard as the fallback.
	"""

	def test_standard_is_shifted_inside_the_default_format_branch(self):
		path = os.path.join(frappe.get_app_path("frappe"), "public/js/frappe/model/meta.js")
		with open(path, encoding="utf-8") as f:
			source = f.read()
		body = source[source.index("get_print_formats: function") :]
		body = body[: body.index("return print_format_list")]
		branch = body[body.index('default_print_format != "Standard"') :]
		branch = branch[: branch.index("print_format_list.unshift(default_print_format)")]
		live = [line for line in branch.splitlines() if not line.strip().startswith("//")]
		self.assertIn(
			"print_format_list.shift();",
			"\n".join(live),
			"@dokos: get_print_formats keeps Standard next to the default format again (5de3acc0e37).",
		)
