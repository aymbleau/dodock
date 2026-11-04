from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.telemetry import capture_doc


class TestCaptureDoc(IntegrationTestCase):
	def setUp(self):
		for target, value in (("site_age", 1), ("posthog.capture", None)):
			patcher = patch(f"frappe.utils.telemetry.{target}", return_value=value)
			self.addCleanup(patcher.stop)
			setattr(self, target.rpartition(".")[2], patcher.start())

	def assertCapturedApp(self, doctype, app):
		capture_doc(frappe.new_doc(doctype), "Insert")
		self.assertEqual(self.capture.call_args.args, ("document_created", app))

	def test_frappe_doctype(self):
		self.assertCapturedApp("User", "frappe")

	def test_app_doctype(self):
		with patch.dict(frappe.local.module_app, {"core": "wiki"}):
			self.assertCapturedApp("User", "wiki")

	def test_unmapped_module(self):
		with patch.dict(frappe.local.module_app):
			del frappe.local.module_app["core"]
			self.assertCapturedApp("User", "frappe")


class TestSetupWizardTelemetryOptOut(IntegrationTestCase):
	"""@dokos: an opt-out sends no telemetry event at all, setup events included.

	Founder decision (2026-11): the setup wizard stores the choice before its first event
	(upstream stores it after the completion event, so setup events are always captured).
	"""

	def test_choice_is_stored_before_the_first_event(self):
		from frappe.desk.page.setup_wizard import setup_wizard

		calls = []
		with (
			patch.object(setup_wizard, "get_setup_wizard_completed_apps", return_value=[]),
			patch.object(setup_wizard, "run_setup_success"),
			patch.object(
				setup_wizard, "apply_telemetry_preference", side_effect=lambda v: calls.append(("apply", v))
			),
			patch("frappe.utils.telemetry.capture", side_effect=lambda event, *a, **k: calls.append(event)),
		):
			setup_wizard.process_setup_stages([], frappe._dict(enable_telemetry=0))

		self.assertEqual(calls[0], ("apply", False))
