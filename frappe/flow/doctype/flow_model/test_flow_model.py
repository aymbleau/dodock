# Copyright (c) 2026, Frappe Technologies and Contributors
# See license.txt

from typing import Any
from unittest.mock import Mock, patch

import litellm
import requests

import frappe
from frappe.flow.doctype.flow_model.flow_model import _detect_context_window, get_provider_models
from frappe.tests import IntegrationTestCase


def _model(**overrides: Any) -> dict:
	doc = {
		"doctype": "Flow Model",
		"title": "Test Model",
		"model_id": "openai/gpt-4o-mini",
		"enabled": 1,
	}
	doc.update(overrides)
	return doc


class TestFlowModelValidation(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_a_valid_model_is_saved_trimmed(self):
		# @dokos: the test host does not resolve, so the bench allows it like a private model server
		self.enterContext(
			patch.dict(frappe.local.conf, {"flow_allow_private_model_hosts": ["api.example.com"]})
		)
		doc = frappe.get_doc(
			_model(
				title="  Padded  ", model_id="  openai/gpt-4o-mini  ", base_url="  https://api.example.com  "
			)
		).insert()
		self.assertEqual(
			(doc.title, doc.model_id, doc.base_url),
			("Padded", "openai/gpt-4o-mini", "https://api.example.com"),
		)
		for i, (model_id, base_url) in enumerate(
			(
				("openrouter/~anthropic/claude-sonnet-latest", None),
				("openai/gpt-4o-mini", "http://localhost:11434"),
			)
		):
			with patch.dict(frappe.local.conf, {"flow_allow_private_model_hosts": ["localhost"]}):  # @dokos
				doc = frappe.get_doc(
					_model(title=f"Valid {i}", model_id=model_id, base_url=base_url)
				).insert()
			with self.subTest(model_id=model_id, base_url=base_url):
				self.assertEqual((doc.model_id, doc.base_url), (model_id, base_url))

	def test_invalid_settings_are_refused(self):
		# Format validation runs first and rejects these before reaching the provider check.
		cases = [
			({"model_id": bad}, "Model ID")
			for bad in ("missing-slash", "Uppercase/model", "openai/", "/no-provider", "openai/~")
		]
		cases += [
			({"base_url": bad}, "Base URL")
			for bad in ("ftp://example.com", "not-a-url", "example.com", "//example.com")
		]
		cases += [({"extra_params": bad}, "Extra Params") for bad in ("{not json", "[1, 2]")]
		cases.append(({"model_id": "not_a_real_provider/some-model"}, ""))  # LiteLLM's own message
		for overrides, error in cases:
			with self.subTest(**overrides), self.assertRaisesRegex(frappe.ValidationError, error):
				frappe.get_doc(_model(**overrides)).insert()

	def test_extra_params_go_with_every_call_and_clear_to_empty(self):
		doc = frappe.get_doc(_model(extra_params='{"provider": {"zdr": true}}')).insert()
		self.assertEqual(doc.model_params(), {"provider": {"zdr": True}})
		with patch("litellm.completion") as completion:
			doc.test_connection()
		self.assertEqual(completion.call_args.kwargs["provider"], {"zdr": True})

		doc.extra_params = ""  # what Desk sends for an emptied editor
		doc.save()
		self.assertIsNone(frappe.db.get_value("Flow Model", doc.name, "extra_params"))

	# @dokos
	def test_extra_params_take_only_sampling_options(self):
		doc = frappe.get_doc(_model(extra_params='{"temperature": 0.2, "thinking": {"type": "enabled"}}'))
		doc.insert()
		self.assertEqual(doc.model_params(), {"temperature": 0.2, "thinking": {"type": "enabled"}})
		for bad in (
			'{"vertex_credentials": {"type": "external_account"}}',
			'{"api_base": "http://127.0.0.1"}',
			'{"aws_web_identity_token": "x"}',
			'{"temperature": 0.2, "headers": {}}',
			'{"thinking": {"budget": "os.environ/OPENAI_API_KEY"}}',
			'{"stop": ["os.environ/SECRET"]}',
		):
			with self.subTest(bad), self.assertRaisesRegex(frappe.ValidationError, "Extra Params"):
				frappe.get_doc(_model(title="Refused", extra_params=bad)).insert()

	def test_a_row_saved_before_the_check_reaches_no_caller(self):
		from frappe.flow.knowledge.embedder import _model_config
		from frappe.flow.lib.model import model_config

		doc = frappe.get_doc(_model()).insert()
		doc.db_set("extra_params", '{"vertex_credentials": "{}"}')
		doc.reload()
		with patch("litellm.completion") as completion, self.assertRaises(frappe.ValidationError):
			doc.test_connection()
		completion.assert_not_called()
		for build in (model_config, _model_config):
			with self.subTest(build.__module__), self.assertRaises(frappe.ValidationError):
				build(doc.name)


# @dokos
class TestModelHostGuard(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_a_base_url_on_this_server_or_its_network_is_refused(self):
		for i, base_url in enumerate(
			(
				"http://127.0.0.1:11434",
				"http://localhost:8000",
				"http://169.254.169.254/latest",
				"http://10.0.0.5/v1",
				"http://100.64.0.1/v1",
				"http://[::1]/v1",
			)
		):
			with self.subTest(base_url), self.assertRaisesRegex(frappe.ValidationError, "public address"):
				frappe.get_doc(_model(title=f"Private {i}", base_url=base_url)).insert()

	def test_the_bench_may_allow_its_own_model_servers(self):
		key = "flow_allow_private_model_hosts"
		with patch.dict(frappe.local.conf, {key: ["LocalHost"]}):
			frappe.get_doc(_model(title="Allowed host", base_url="http://localhost:11434")).insert()
			with self.assertRaisesRegex(frappe.ValidationError, "public address"):
				frappe.get_doc(_model(title="Other host", base_url="http://127.0.0.1:11434")).insert()
		with patch.dict(frappe.local.conf, {key: True}):
			frappe.get_doc(_model(title="All hosts", base_url="http://10.0.0.5/v1")).insert()

	def test_no_call_goes_to_a_private_url_saved_before_the_check(self):
		from frappe.flow.knowledge.embedder import _model_config
		from frappe.flow.lib.model import model_config

		doc = frappe.get_doc(_model()).insert()
		doc.db_set("base_url", "http://127.0.0.1:6379")
		doc.reload()
		with patch("litellm.completion") as completion, self.assertRaises(frappe.ValidationError):
			doc.test_connection()
		completion.assert_not_called()
		for build in (model_config, _model_config):
			with self.subTest(build.__module__), self.assertRaises(frappe.ValidationError):
				build(doc.name)

	def test_a_failed_test_connection_does_not_echo_the_answer(self):
		doc = frappe.get_doc(_model()).insert()
		with (
			patch("litellm.completion", side_effect=RuntimeError("root:x:0:0 from the remote")),
			patch("frappe.log_error") as log_error,
			self.assertRaises(frappe.ValidationError) as raised,
		):
			doc.test_connection()
		self.assertNotIn("root:x", str(raised.exception))
		self.assertIn("RuntimeError", str(raised.exception))
		log_error.assert_called_once()

	def test_provider_models_are_not_asked_from_a_private_url(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "litellm_proxy"}).insert()
		frappe.db.set_value("Flow Provider", "litellm_proxy", "base_url", "http://127.0.0.1:4000")
		with (
			patch("requests.get") as get,
			patch.dict(litellm.models_by_provider, {"litellm_proxy": set()}),
		):
			self.assertEqual(get_provider_models("litellm_proxy"), [])
		get.assert_not_called()


class TestFlowModelProvider(IntegrationTestCase):
	def setUp(self):
		if not frappe.db.exists("Flow Provider", "anthropic"):
			frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic"}).insert()

	def tearDown(self):
		frappe.db.rollback()

	def test_a_linked_provider_prefixes_the_model_id_once(self):
		for i, model_id in enumerate(("claude-sonnet-4-6", "anthropic/claude-sonnet-4-6")):
			with self.subTest(model_id=model_id):
				doc = frappe.get_doc(
					_model(title=f"Linked {i}", provider="anthropic", model_id=model_id)
				).insert()
				self.assertEqual(doc.model_id, "anthropic/claude-sonnet-4-6")
				doc.save()
				self.assertEqual(doc.model_id, "anthropic/claude-sonnet-4-6")


class TestContextWindow(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_detect_reads_litellms_max_input_tokens(self):
		catalog = {
			"anthropic/claude-x": {"max_input_tokens": 200000},
			"vendor/x": {},
			"custom_openai/openai/gpt-x": {},  # LiteLLM's window-less stub for a gateway id
			"openai/gpt-x": {"max_input_tokens": 400000},
		}
		for model_id, window in (
			("anthropic/claude-x", 200000),
			("vendor/unknown", 0),
			("vendor/x", 0),
			("custom_openai/openai/gpt-x", 400000),
		):
			with (
				self.subTest(model_id=model_id),
				patch("litellm.get_model_info", side_effect=catalog.__getitem__),
			):
				self.assertEqual(_detect_context_window(model_id), window)

	def test_the_window_follows_the_model_id_and_keeps_the_last_one_found(self):
		with patch("litellm.get_model_info", return_value={"max_input_tokens": 128000}):
			doc = frappe.get_doc(_model()).insert()
		self.assertEqual(doc.context_window, 128000)

		# a valid provider litellm cannot map keeps the prior value
		with patch("litellm.get_model_info", side_effect=Exception("not mapped")):
			doc.model_id = "anthropic/made-up-model-xyz"
			doc.save()
		self.assertEqual(doc.context_window, 128000)

		with patch("litellm.get_model_info", return_value={"max_input_tokens": 1000000}):
			doc.model_id = "anthropic/claude-x"
			doc.save()
		self.assertEqual(doc.context_window, 1000000)


class TestProviderModels(IntegrationTestCase):
	def setUp(self):
		# @dokos: the test host does not resolve, so the bench allows it like a private model server
		self.enterContext(
			patch.dict(frappe.local.conf, {"flow_allow_private_model_hosts": ["gw.example.com"]})
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_a_providers_models_are_asked_live_and_saved_with_its_prefix(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "groq", "api_key": "test-key"}).insert()
		frappe.get_doc(
			{
				"doctype": "Flow Provider",
				"provider": "litellm_proxy",
				"base_url": "https://gw.example.com/v1/",
			}
		).insert()
		for provider in ("anthropic", "gemini"):
			if not frappe.db.exists("Flow Provider", provider):
				frappe.get_doc({"doctype": "Flow Provider", "provider": provider}).insert()

		body = {"data": [{"id": "llama-3.3-70b"}, {"id": "groq/compound"}, {"object": "list"}]}
		with self.subTest("groq"), patch("requests.get", return_value=_response(body)) as get:
			# Groq's own groq/compound still gets the prefix: litellm strips one
			self.assertEqual(get_provider_models("groq"), ["groq/groq/compound", "groq/llama-3.3-70b"])
			self.assertEqual(get.call_args.args[0], "https://api.groq.com/openai/v1/models")
			self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer test-key"})

		body = {"data": [{"id": "openai/gpt-6-sol"}]}
		with self.subTest("a base URL"), patch("requests.get", return_value=_response(body)) as get:
			self.assertEqual(get_provider_models("litellm_proxy"), ["litellm_proxy/openai/gpt-6-sol"])
			self.assertEqual(get.call_args.args[0], "https://gw.example.com/v1/models")

		for provider, body, models, params in (
			("anthropic", {"data": [{"id": "claude-x"}]}, ["anthropic/claude-x"], {"limit": 1000}),
			("gemini", {"models": [{"name": "models/gemini-x"}]}, ["gemini/gemini-x"], {"pageSize": 1000}),
		):
			with self.subTest(provider), patch("requests.get", return_value=_response(body)) as get:
				self.assertEqual(get_provider_models(provider), models)  # every model on one page
				self.assertEqual(get.call_args.kwargs["params"], params)

		with (
			self.subTest("LiteLLM's catalog when the provider does not answer"),
			patch("requests.get", side_effect=requests.ConnectionError("down")),
			patch.dict(litellm.models_by_provider, {"groq": {"llama-3.3-70b", "groq/llama-guard"}}),
		):
			# the catalog's own prefix is not doubled
			self.assertEqual(get_provider_models("groq"), ["groq/llama-3.3-70b", "groq/llama-guard"])

		frappe.set_user("Guest")
		with self.subTest("nothing for users who cannot edit models"), patch("requests.get") as get:
			self.assertEqual(get_provider_models("groq"), [])
			get.assert_not_called()


def _response(body: dict) -> Mock:
	response = Mock()
	response.json.return_value = body
	return response
