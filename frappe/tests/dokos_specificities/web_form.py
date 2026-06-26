# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Web Form submission validation hook.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import inspect

from frappe.tests.utils import FrappeTestCase


class TestDokosWebFormValidateHook(FrappeTestCase):
	"""The ``@dokos`` ``webform_validate_doc`` hook must be invoked by ``accept()``.

	``WebForm.webform_validate_doc`` (``# @dokos``) runs ``validate_mandatory(doc)`` on the
	base form and is **overridden by the payments fork** (``payments/overrides/payment_webform.py``)
	to set ``payment_gateway`` on the doc and run ``validate_payment`` before the redirect.
	Its only call site is the module-level ``accept()`` function, right after every field
	value is set and before the save/insert branch.

	The one-time-link port #39194 rewrote ``accept()`` and silently dropped that call
	(``web_form.webform_validate_doc(doc=doc)``) while leaving the method defined — dead
	code. Effect: web-form mandatory validation no longer runs, and paid web forms insert
	without their payment gateway set while ``webform_accept_doc`` still redirects to
	payment. Restored + re-tagged with a why-comment so the next ``accept()`` refactor
	cannot re-drop it.
	"""

	def test_accept_calls_webform_validate_doc(self):
		from frappe.website.doctype.web_form import web_form as web_form_module

		source = inspect.getsource(web_form_module.accept)
		self.assertIn(
			"webform_validate_doc(doc=doc)",
			source,
			"@dokos: accept() must call web_form.webform_validate_doc(doc=doc) before "
			"save/insert. Dropping the call disables web-form mandatory validation and "
			"the payments fork's payment-gateway validation override (#39194 dropped it once).",
		)

	def test_webform_validate_doc_runs_validate_mandatory(self):
		from frappe.website.doctype.web_form.web_form import WebForm

		# The base hook's contract is to run validate_mandatory; the payments fork relies on
		# super().webform_validate_doc(doc) preserving this behaviour.
		source = inspect.getsource(WebForm.webform_validate_doc)
		self.assertIn(
			"validate_mandatory",
			source,
			"@dokos: WebForm.webform_validate_doc must run validate_mandatory(doc) — it is the "
			"base contract the payments fork's override calls via super().",
		)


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


class TestDokosLoadTranslationsSeedsContext(FrappeTestCase):
	"""The ``@dokos`` load_translations() merges web-form strings into
	``context.translated_messages``, a dict normally seeded by the website render pipeline
	(website_settings.get_website_context). When get_context() is called directly (tests /
	programmatic rendering) that dict is absent, so the merge must seed it first instead of
	crashing with ``AttributeError: 'NoneType' object has no attribute 'update'``. The full
	behavioural coverage lives in test_web_form.py (get_context called directly under a key).
	"""

	def test_load_translations_guards_missing_translated_messages(self):
		from frappe.website.doctype.web_form.web_form import WebForm

		source = inspect.getsource(WebForm.load_translations)
		self.assertIn(
			"context.translated_messages is None",
			source,
			"@dokos: load_translations must seed context.translated_messages when absent before "
			"updating it, so a direct get_context() call doesn't crash on a None merge target.",
		)
