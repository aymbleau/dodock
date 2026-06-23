# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Printing (NF525 fiscal print certification hook).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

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
