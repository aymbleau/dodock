# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Web Form submission validation hook.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import inspect

from frappe.tests.utils import FrappeTestCase


class TestWebFormModuleImports(FrappeTestCase):
	"""The #39194 port reworked web_form.py's imports and dropped names still used at
	runtime: ``cstr`` (used in get_full_route_string) and ``Literal`` (used in the
	``@dokos`` webform_accept_doc return annotation). A bare ``render_template`` call also
	survived from before the port. Guard that every name the module references resolves.
	"""

	def test_module_has_no_undefined_names(self):
		from frappe.website.doctype.web_form import web_form as module

		for name in ("cstr", "Literal"):
			self.assertTrue(
				hasattr(module, name),
				f"web_form.py must import `{name}` — it is used at runtime/in annotations and "
				f"the #39194 port dropped it from the imports while the call site stayed.",
			)
		# render_template must be referenced as frappe.render_template (the bare name is not
		# imported into this module); a bare call would NameError when intro/footer text is templated.
		source = inspect.getsource(module)
		self.assertNotIn(
			"\t\t\t\tcontext[key] = render_template(",
			source,
			"web_form.py must call frappe.render_template (bare render_template is undefined here).",
		)
