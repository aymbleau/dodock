# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Web Form submission validation hook.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import inspect
import json
from pathlib import Path

import frappe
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


class TestDokosWebFormFooterText(FrappeTestCase):
	"""@dokos: Web Form has a ``footer_text`` field (origin c1fa2ead43), rendered under the
	form by web_form.html. The #42757 port (ft-pr-42757 / !11278) moved ``web_form_fields``
	out of the Details tab and dropped ``footer_text`` from ``field_order`` along with it.
	The field definition stayed, so nothing failed; the field just moved to the last tab.
	"""

	def test_footer_text_stays_on_details_tab(self):
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/web_form/web_form.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		fieldtypes = {df["fieldname"]: df["fieldtype"] for df in schema["fields"]}
		order = schema["field_order"]

		missing = [f for f in fieldtypes if f not in order]
		self.assertEqual(missing, [], f"@dokos: Web Form fields missing from field_order: {missing}")

		tab = None
		for fieldname in order[: order.index("footer_text")]:
			if fieldtypes[fieldname] == "Tab Break":
				tab = fieldname
		self.assertEqual(
			tab,
			"form_tab",
			"@dokos: footer_text must stay on the Details tab (form_tab), below the description.",
		)


class TestDokosWebFormValidateHookDispatch(FrappeTestCase):
	"""@dokos: accept() must dispatch through webform_validate_doc -- the hook the
	payments fork overrides (payment_webform.PaymentWebForm) to set payment_gateway
	and run validate_payment. Upstream #39194 and #42051 both rewrote accept() to call
	validate_mandatory()/validate_submission() directly instead, which silently skips
	the payments override. This also guards the uploaded_fields hand-off through
	self.flags: webform_validate_doc's signature could not grow an uploaded_fields
	kwarg without breaking the payments override's own `def webform_validate_doc(self,
	doc):` signature, so a future refactor could plausibly "simplify" the hand-off away.
	"""

	def setUp(self):
		frappe.set_user("Administrator")
		self.web_form = frappe.get_doc(
			{
				"doctype": "Web Form",
				"title": "_Test Dokos Validate Hook Web Form",
				"route": "test-dokos-validate-hook-web-form",
				"doc_type": "Event",
				"module": "Website",
				"published": 1,
				"login_required": 0,
				"allow_multiple": 1,
				"web_form_fields": [
					{"fieldname": "subject", "fieldtype": "Data", "label": "Title", "reqd": 1},
					{"fieldname": "description", "fieldtype": "Text", "label": "Description", "reqd": 1},
				],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(
			frappe.delete_doc, "Web Form", self.web_form.name, force=True, ignore_permissions=True
		)

	def test_accept_dispatches_through_webform_validate_doc(self):
		from frappe.website.doctype.web_form.web_form import WebForm, accept

		calls = []
		original = WebForm.webform_validate_doc

		def spy(self, doc):
			calls.append(doc)
			return original(self, doc)

		WebForm.webform_validate_doc = spy
		self.addCleanup(setattr, WebForm, "webform_validate_doc", original)

		doc = {
			"doctype": "Event",
			"subject": "_Test Dokos Hook Event",
			"description": "some description",
			"starts_on": "2014-09-09",
		}
		accept(web_form=self.web_form.name, data=json.dumps(doc))

		self.assertTrue(
			calls,
			"accept() must call webform_validate_doc() -- the dispatch point the payments "
			"fork overrides. Calling validate_submission()/validate_mandatory() directly "
			"bypasses it.",
		)

	def test_uploaded_fields_hand_off_via_flags(self):
		doc = frappe.new_doc("Event")
		doc.subject = "_Test Dokos Hand Off Event"

		self.web_form.flags.uploaded_fields = None
		self.assertRaises(frappe.ValidationError, self.web_form.webform_validate_doc, doc)

		self.web_form.flags.uploaded_fields = {"description"}
		self.web_form.webform_validate_doc(doc)
