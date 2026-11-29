# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Web Form (submission validation hook, portal link options).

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
	survived from before the port. The frappe#48590 port (!13767) resolved an import
	conflict with -Xtheirs and dropped ``docfield_properties``, used by the fork-only
	``use_meta_fields()`` (NameError on every standard Web Form render).
	Guard that every name the module references resolves.
	"""

	def test_module_has_no_undefined_names(self):
		from frappe.website.doctype.web_form import web_form as module

		for name in (
			"cstr",
			"Literal",
			"Document",
			"DoesNotExistError",
			"load_doctype_module",
			"docfield_properties",
		):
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


class TestDokosWebFormFieldOrderHasNoDuplicates(FrappeTestCase):
	"""The fork keeps ``hide_navbar`` / ``hide_footer`` at another place in Web Form's
	``field_order`` than upstream (origin 246d6421933). A port that moves them (#44168,
	ft-pr-44168 / !11733) therefore merges without a conflict and lists them twice, which
	breaks Customize Form on Web Form.
	"""

	def test_field_order_has_no_duplicates(self):
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/web_form/web_form.json"
		order = json.loads(path.read_text(encoding="utf-8"))["field_order"]

		duplicates = sorted({f for f in order if order.count(f) > 1})
		self.assertEqual(
			duplicates,
			[],
			f"@dokos: Web Form field_order lists fields twice: {duplicates}. Keep the upstream position.",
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

	def test_accept_preserves_hook_redirect(self):
		from unittest.mock import patch

		from frappe.website.doctype.web_form.web_form import WebForm, accept

		with patch.object(WebForm, "webform_accept_doc", return_value={"redirect": "/payment"}) as hook:
			result = accept(
				web_form=self.web_form.name,
				data={"subject": "Example", "description": "Example", "starts_on": "2014-09-09"},
			)

		hook.assert_called_once()
		self.assertEqual(result, {"redirect": "/payment"})


class TestDokosWebFormTableMultiSelectLinkFilters(FrappeTestCase):
	"""@dokos: get_table_multiselect_fields (fork-only, origin b6e4994226/23c318dbf3) builds
	the portal options of a Table MultiSelect's Link column. The #43533 port (!11303) made web
	form Link fields honour DocField link_filters but only wired process_link_field, so the
	fork-only path kept listing every record. Event.event_participants is such a field in dokos.
	"""

	def test_table_multiselect_options_respect_link_filters(self):
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter
		from frappe.website.doctype.web_form.web_form import get_table_multiselect_fields

		frappe.set_user("Administrator")
		contacts = []
		for first_name in ("_Test Dokos MS Filter A", "_Test Dokos MS Filter B"):
			contact = frappe.get_doc({"doctype": "Contact", "first_name": first_name}).insert(
				ignore_permissions=True
			)
			self.addCleanup(frappe.delete_doc, "Contact", contact.name, force=True, ignore_permissions=True)
			contacts.append(contact.name)

		property_setter = make_property_setter(
			"Event Participants",
			"contact",
			"link_filters",
			json.dumps(
				[
					["Contact", "name", "=", contacts[0]],
					["Contact", "company_name", "=", "eval:doc.company"],
				]
			),
			"JSON",
		)
		self.addCleanup(frappe.delete_doc, "Property Setter", property_setter.name, force=True)

		web_form = frappe.get_doc(
			{
				"doctype": "Web Form",
				"title": "_Test Dokos MultiSelect Link Filters",
				"route": "test-dokos-multiselect-link-filters",
				"doc_type": "Event",
				"module": "Website",
				"published": 1,
				"login_required": 0,
				"web_form_fields": [
					{"fieldname": "subject", "fieldtype": "Data", "label": "Title", "reqd": 1},
					{
						"fieldname": "event_participants",
						"fieldtype": "Table MultiSelect",
						"label": "Event Participants",
						"options": "Event Participants",
					},
				],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Web Form", web_form.name, force=True, ignore_permissions=True)

		(df,) = get_table_multiselect_fields("Event Participants", web_form.name)
		options = df.link_options
		if isinstance(options, str):
			try:
				options = [row["value"] for row in json.loads(options)]
			except ValueError:
				options = options.split("\n")
		else:
			options = [row["value"] for row in options]

		self.assertEqual(
			options,
			[contacts[0]],
			"@dokos: Table MultiSelect link options must honour the child Link field's "
			"link_filters (and drop eval: filters), like Link fields do since #43533.",
		)


class TestDokosWebFormFieldTypeHints(FrappeTestCase):
	"""@dokos: Web Form Field has a fork-only ``configuration`` JSON field. The #45558 port
	(ft-pr-45558 / !12560) resolved a conflict in the auto-generated type hints with -Xtheirs
	and replaced ``configuration: DF.JSON | None`` with the new ``apply_user_permissions``.
	Every data field of web_form_field.json must keep its annotation.
	"""

	def test_every_field_is_annotated(self):
		from frappe.model import no_value_fields

		base = Path(frappe.get_app_path("frappe")) / "website/doctype/web_form_field"
		schema = json.loads((base / "web_form_field.json").read_text(encoding="utf-8"))
		source = (base / "web_form_field.py").read_text(encoding="utf-8")

		missing = [
			df["fieldname"]
			for df in schema["fields"]
			if df["fieldtype"] not in no_value_fields and f"\t\t{df['fieldname']}: DF." not in source
		]
		self.assertEqual(missing, [], f"@dokos: WebFormField type hints miss fields: {missing}")


class TestDokosWebFormBase64AttachDetection(FrappeTestCase):
	"""@dokos: accept() treats an Attach value as a new upload only when it holds the
	data-URI marker ``;base64`` (origin 39753101e58). The frappe#48489 port (!13696) took
	upstream's bare ``"base64" in value``, so a file URL that merely contains "data:" and
	"base64" was parsed as a data URI and failed on ``split(",")`` (Mode B).
	"""

	def test_file_url_containing_base64_is_kept_as_value(self):
		from frappe.website.doctype.web_form.web_form import accept

		web_form = frappe.get_doc(
			{
				"doctype": "Web Form",
				"title": "_Test Dokos Base64 Web Form",
				"route": "test-dokos-base64-web-form",
				"doc_type": "Event",
				"module": "Website",
				"published": 1,
				"login_required": 1,
				"allow_multiple": 1,
				"web_form_fields": [
					{"fieldname": "subject", "fieldtype": "Data", "label": "Title", "reqd": 1},
					{"fieldname": "starts_on", "fieldtype": "Datetime", "label": "Starts On"},
					{"fieldname": "image", "fieldtype": "Attach Image", "label": "Image"},
				],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Web Form", web_form.name, force=True, ignore_permissions=True)

		file_url = "/files/metadata:base64.png"
		event = accept(
			web_form=web_form.name,
			data=json.dumps(
				{
					"doctype": "Event",
					"subject": "_Test Dokos Base64 Attach",
					"starts_on": "2026-01-01 10:00:00",
					"image": file_url,
				}
			),
		)
		self.addCleanup(frappe.delete_doc, "Event", event.name, force=True, ignore_permissions=True)

		self.assertEqual(
			frappe.db.get_value("Event", event.name, "image"),
			file_url,
			"@dokos: a file URL without ';base64' must be stored as-is, not decoded as an upload.",
		)
