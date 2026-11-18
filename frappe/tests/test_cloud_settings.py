from types import SimpleNamespace
from typing import ClassVar
from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.integrations.frappe_providers.cloud_settings import (
	CloudMigrationConflictError,
	PilotClient,  # @dokos
	add_domain,
	get_boot_context,
	get_dokos_cloud_token,  # @dokos
	get_domain_dns_records,
	get_domains,
	is_cloud_settings_enabled,
	is_v2_site,  # @dokos
	pilot_request,
	remove_domain,
	set_primary_domain,
)

PILOT_CONF = {
	"pilot_endpoint": "https://pilot.example.com",
	"pilot_auth_token": "secret-token",
}


class _CloudTestCase(TestCase):
	"""Save/restore frappe.local so these tests do not poison later CI shard files."""

	def setUp(self):
		self._local = {
			"conf": frappe.local.conf,
			"session": getattr(frappe.local, "session", None),
			"site": getattr(frappe.local, "site", None),
			"flags": getattr(frappe.local, "flags", None),
			"message_log": getattr(frappe.local, "message_log", None),
		}
		self.configure_local()

	def tearDown(self):
		for key, value in self._local.items():
			setattr(frappe.local, key, value)

	def configure_local(self):
		pass


class TestPilotRequest(_CloudTestCase):
	def configure_local(self):
		frappe.local.conf = frappe._dict(PILOT_CONF)
		frappe.local.session = frappe._dict(user="Administrator")
		frappe.local.site = "test.local"
		frappe.local.flags = frappe._dict(mute_messages=True, print_messages=False)
		frappe.local.message_log = []
		self.roles = self.enterContext(patch("frappe.get_roles", return_value=["System Manager"]))
		self.enterContext(patch("frappe.request", SimpleNamespace(method="POST")))
		self.forward = self.enterContext(
			patch(
				"frappe.integrations.frappe_providers.cloud_settings.PilotClient._request",
				return_value={"task_id": "test-task"},
			)
		)

	def test_forwards_only_current_site(self):
		pilot_request("GET", "monitoring?window=24h")
		self.forward.assert_called_once_with("GET", "sites/test.local/monitoring?window=24h", None)

	def test_preserves_method_and_path_normalization(self):
		pilot_request("get", "/storage/")
		self.forward.assert_called_once_with("GET", "sites/test.local/storage", None)

	def test_rejects_payloads_outside_configuration(self):
		with self.assertRaises(frappe.ValidationError):
			pilot_request("GET", "storage", '{"site": "other.local"}')
		self.forward.assert_not_called()

	def test_rejects_non_manager(self):
		self.roles.return_value = ["Desk User"]
		with self.assertRaises(frappe.PermissionError):
			pilot_request("GET", "storage")
		self.forward.assert_not_called()

	def test_rejects_cross_site_and_unknown_operations(self):
		for path in [
			"../other-site/storage",
			"https://example.com/storage",
			"configuration?secret=1",
			"actions/drop",
			"storage#fragment",
			"backups/%2e%2e/download-links",
		]:
			with self.subTest(path=path), self.assertRaises(frappe.ValidationError):
				pilot_request("GET", path)
		self.forward.assert_not_called()

	def test_rejects_mutation_over_get(self):
		with (
			patch("frappe.request", SimpleNamespace(method="GET")),
			self.assertRaises(frappe.PermissionError),
		):
			pilot_request("POST", "actions/clear-cache")
		self.forward.assert_not_called()

	def test_validates_configuration_payload(self):
		pilot_request("PATCH", "configuration", '{"maintenance_mode": 1}')
		self.forward.assert_called_once_with(
			"PATCH", "sites/test.local/configuration", {"maintenance_mode": 1}
		)
		with self.assertRaises(frappe.ValidationError):
			pilot_request("PATCH", "configuration", '["invalid"]')

	def test_rejects_invalid_time_window(self):
		for query in [
			"window=forever",
			"window=24h&window=1h",
			"window=24h&site=other.local",
			"window=24h&unknown",
		]:
			with self.subTest(query=query), self.assertRaises(frappe.ValidationError):
				pilot_request("GET", f"monitoring?{query}")
		self.forward.assert_not_called()


class TestCloudSettings(_CloudTestCase):
	def configure_local(self):
		frappe.local.conf = frappe._dict()
		frappe.local.session = frappe._dict(user="Administrator")
		# The site name IS the scope of the pilot token and the bench routes.
		frappe.local.site = "ravibakes.frappe.cloud"
		# frappe.throw() reads these; keep them bound for bare unittest runs.
		frappe.local.flags = frappe._dict(mute_messages=True, print_messages=False)
		frappe.local.message_log = []

	def test_disabled_for_self_hosted_site(self):
		"""A self-hosted site has no pilot credentials, so the modal stays hidden."""
		with patch("frappe.get_roles", return_value=["System Manager"]):
			self.assertFalse(is_cloud_settings_enabled())
			self.assertEqual(get_boot_context(), {"enabled": False})

	def test_enabled_for_cloud_site_system_manager(self):
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
		):
			context = get_boot_context()

		self.assertTrue(context["enabled"])
		self.assertEqual(context["provider"], "frappe_cloud")
		self.assertEqual(context["site_name"], "ravibakes.frappe.cloud")
		self.assertEqual(context["server_url"], "https://pilot.example.com")
		self.assertNotIn("pilot_auth_token", context)

	def test_bundle_defaults_to_pilot_endpoint(self):
		"""With no explicit embed URL, the bundle loads from the admin backend the
		site already talks to (pilot_endpoint)."""
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
		):
			bundle = get_boot_context()["bundle"]

		self.assertEqual(bundle["js"], "https://pilot.example.com/embed/cloud-settings/cloud-settings.js")
		self.assertEqual(
			bundle["module"], "https://pilot.example.com/embed/cloud-settings/esm/cloud-settings.js"
		)

	def test_bundle_embed_url_overrides_with_version(self):
		conf = {
			**PILOT_CONF,
			"cloud_settings_embed_url": "https://cdn.example.com/",
			"cloud_settings_embed_version": "16.0.1",
		}
		with (
			patch.dict(frappe.conf, conf),
			patch("frappe.get_roles", return_value=["System Manager"]),
		):
			bundle = get_boot_context()["bundle"]

		self.assertEqual(
			bundle["js"],
			"https://cdn.example.com/embed/cloud-settings/cloud-settings.js?v=16.0.1",
		)
		self.assertEqual(
			bundle["module"],
			"https://cdn.example.com/embed/cloud-settings/esm/cloud-settings.js?v=16.0.1",
		)
		# The embed renders in a shadow root and adopts its own styles, so the
		# bundle has no stylesheet for desk to link.
		self.assertNotIn("css", bundle)

	def test_disabled_without_system_manager_role(self):
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["Desk User"]),
		):
			self.assertFalse(is_cloud_settings_enabled())

	def test_disabled_for_guest(self):
		frappe.local.session = frappe._dict(user="Guest")
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
		):
			self.assertFalse(is_cloud_settings_enabled())

	def test_error_message_always_a_string(self):
		"""Pilot may nest the error as an object; _error_message must return a str so
		frappe.throw()/strip_html_tags() never crashes with 'got dict'."""
		from frappe.integrations.frappe_providers.cloud_settings import PilotClient

		self.assertEqual(PilotClient._error_message({"error": "flat"}), "flat")
		self.assertEqual(PilotClient._error_message({"error": {"message": "boom"}}), "boom")
		self.assertEqual(PilotClient._error_message({"message": {"detail": "d"}}), "d")
		self.assertEqual(PilotClient._error_message(["a", "b"]), "")
		self.assertEqual(PilotClient._error_message({}), "")

	def test_billing_uses_allowlisted_central_proxy(self):
		from frappe.integrations.frappe_providers import cloud_billing

		client = FakeClient(
			{
				"sites/test.localhost/central/central.billing.api.billing_api.get_billing_summary": {
					"currency": "INR",
					"plan": {"name": "Basic"},
				}
			}
		)

		result = cloud_billing.summary(client)

		self.assertEqual(result["plan"]["name"], "Basic")

	def test_billing_actions_use_matching_central_methods(self):
		from frappe.integrations.frappe_providers import cloud_billing

		client = FakeClient({})
		cloud_billing.save_profile(client, {"legal_name": "Acme"})
		cloud_billing.remove_payment_method(client, "pm-1")
		cloud_billing.create_topup_checkout(client, 500, "https://site.example/desk")

		self.assertEqual(
			client.posts,
			[
				(
					"sites/test.localhost/central/central.billing.api.billing_api.save_billing_profile",
					{"legal_name": "Acme"},
				),
				(
					"sites/test.localhost/central/central.billing.api.billing_api.remove_payment_method",
					{"payment_method": "pm-1"},
				),
				(
					"sites/test.localhost/central/central.billing.api.billing_api.create_topup_checkout",
					{"amount": 500, "redirect_url": "https://site.example/desk"},
				),
			],
		)

	def test_account_url_comes_from_pilots_central_configuration(self):
		from frappe.integrations.frappe_providers.cloud_settings import get_account_url

		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				return_value=Response({"url": "http://central.localhost:8001"}),
			) as request,
		):
			result = get_account_url()

		self.assertEqual(result, {"url": "http://central.localhost:8001"})
		self.assertEqual(
			request.call_args.args[1],
			"https://pilot.example.com/api/v1/sites/ravibakes.frappe.cloud/account-url",
		)

	def test_plan_actions_use_centrals_eligible_catalog(self):
		from frappe.integrations.frappe_providers import cloud_billing

		client = FakeClient(
			{"sites/test.localhost/central/central.billing.api.billing_api.get_plan_options": {"plans": []}}
		)

		self.assertEqual(cloud_billing.get_plan_options(client), {"plans": []})
		cloud_billing.change_plan(client, "business")
		self.assertEqual(
			client.posts,
			[
				(
					"sites/test.localhost/central/central.billing.api.billing_api.change_plan",
					{"plan": "business"},
				)
			],
		)

	def test_get_domains_calls_scoped_pilot_endpoint(self):
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				return_value=Response({"domains": ["shop.example.com"], "primary": "shop.example.com"}),
			) as request,
		):
			result = get_domains()

		request.assert_called_once()
		_, url = request.call_args.args[:2]
		self.assertEqual(url, "https://pilot.example.com/api/v1/sites/ravibakes.frappe.cloud/domains")
		self.assertEqual(
			request.call_args.kwargs["headers"],
			{"Authorization": "Bearer secret-token"},
		)
		self.assertEqual(result["primary"], "shop.example.com")
		self.assertEqual(result["domains"][0]["domain"], "ravibakes.frappe.cloud")
		self.assertTrue(result["domains"][0]["is_default"])
		self.assertTrue(result["domains"][1]["is_primary"])

	def test_get_domains_flattens_pilot_routes_without_duplicating_site(self):
		routes = [
			{"domain": "ravibakes.frappe.cloud", "is_site": True, "tls": False, "public_scheme": "http"},
			{"domain": "shop.example.com", "tls": True, "public_scheme": "https"},
		]
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request", return_value=Response({"domains": routes, "primary": "shop.example.com"})
			),
		):
			result = get_domains()
		self.assertEqual(len(result["domains"]), 2)
		self.assertTrue(result["domains"][0]["is_default"])
		self.assertEqual(result["domains"][1]["domain"], "shop.example.com")
		self.assertTrue(result["domains"][1]["is_primary"])
		self.assertTrue(result["domains"][1]["tls"])
		self.assertEqual(result["domains"][1]["public_scheme"], "https")

	def test_add_domain_posts_to_pilot(self):
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				return_value=Response({"ok": True, "task_id": "task-1"}),
			) as request,
		):
			result = add_domain(" Shop.Example.Com ")

		self.assertEqual(result["task_id"], "task-1")
		self.assertEqual(request.call_args.args[0], "POST")
		self.assertEqual(request.call_args.kwargs["json"], {"domain": "shop.example.com"})

	def test_migration_conflict_gets_its_own_exception_type(self):
		"""The class name reaches the browser as `exc_type`, which is how the UI knows
		to offer the migrations page instead of a pointless retry."""
		payload = {"error": {"code": "migration_conflict", "message": "Still needs_attention."}}
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				return_value=Response(payload, ok=False),
			),
			self.assertRaises(CloudMigrationConflictError),
		):
			add_domain("shop.example.com")

	def test_other_pilot_errors_stay_generic(self):
		payload = {"error": {"code": "invalid_domain", "message": "Bad."}}
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				return_value=Response(payload, ok=False),
			),
			self.assertRaises(frappe.ValidationError) as caught,
		):
			add_domain("shop.example.com")
		self.assertNotIsInstance(caught.exception, CloudMigrationConflictError)

	# Pilot addresses a single domain as a path segment. These three used to send
	# the domain in the body against a collection URL, which pilot answered with
	# "Method not allowed" — the DNS preview, remove and make-primary flows were
	# all dead. Assert the verb and URL shape so they cannot silently drift again.
	def _pilot_call(self, action, payload):
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				return_value=Response(payload),
			) as request,
		):
			result = action()
		return result, request.call_args

	def test_dns_records_are_read_from_the_domain_resource(self):
		result, call = self._pilot_call(
			lambda: get_domain_dns_records(" Shop.Example.Com "),
			{"cname": [{"type": "CNAME"}, {"type": "TXT"}], "a": [{"type": "A"}]},
		)

		method, url = call.args[:2]
		self.assertEqual(method, "GET")
		self.assertEqual(
			url,
			"https://pilot.example.com/api/v1/sites/ravibakes.frappe.cloud"
			"/domains/shop.example.com/dns-records",
		)
		self.assertEqual([record["type"] for record in result["records"]], ["CNAME", "TXT", "A"])

	def test_dns_records_keep_pilot_record_sets(self):
		result, _ = self._pilot_call(
			lambda: get_domain_dns_records("shop.example.com"),
			{"cname": [{"type": "CNAME"}], "a": [{"type": "TXT"}, {"type": "A"}]},
		)

		self.assertEqual(result["cname"], [{"type": "CNAME"}])
		self.assertEqual(result["a"], [{"type": "TXT"}, {"type": "A"}])

	def test_dns_records_without_record_sets_are_empty(self):
		result, _ = self._pilot_call(lambda: get_domain_dns_records("shop.example.com"), {})

		self.assertEqual(result, {"records": [], "cname": [], "a": []})

	def test_remove_domain_deletes_the_domain_resource(self):
		_, call = self._pilot_call(lambda: remove_domain("shop.example.com"), {"ok": True})

		method, url = call.args[:2]
		self.assertEqual(method, "DELETE")
		self.assertEqual(
			url,
			"https://pilot.example.com/api/v1/sites/ravibakes.frappe.cloud/domains/shop.example.com",
		)

	def test_set_primary_domain_patches_the_domain_resource(self):
		_, call = self._pilot_call(lambda: set_primary_domain("shop.example.com"), {"ok": True})

		method, url = call.args[:2]
		self.assertEqual(method, "PATCH")
		self.assertEqual(
			url,
			"https://pilot.example.com/api/v1/sites/ravibakes.frappe.cloud/domains/shop.example.com",
		)
		self.assertEqual(call.kwargs["json"], {"primary": True})


class TestCloudMarketplace(_CloudTestCase):
	CATALOG: ClassVar[list[dict]] = [
		{
			"name": "erpnext",
			"title": "ERPNext",
			"category": "Applications",
			"version": "15.2.0",
			"is_installable": True,
			"stars": 50,
		},
		{
			"name": "crm",
			"title": "Frappe CRM",
			"category": "Applications",
			"version": "1.5.0",
			"is_installable": True,
			"stars": 80,
		},
		{
			"name": "builder",
			"title": "Frappe Builder",
			"category": "Developer Tools",
			"version": "1.0.0",
			"is_installable": False,
			"required_version": "16",
		},
	]

	def configure_local(self):
		frappe.local.site = "test.localhost"

	def _list(self):
		from frappe.integrations.frappe_providers import cloud_marketplace

		client = FakeClient(
			{
				"sites/test.localhost/marketplace": self.CATALOG,
				"sites/test.localhost/apps": {"apps": [{"name": "erpnext", "version": "15.0.0"}]},
			}
		)
		return cloud_marketplace.list_apps(client)

	def test_list_apps_merges_catalog_with_installed(self):
		result = self._list()
		apps = {app["name"]: app for app in result["apps"]}

		self.assertTrue(apps["erpnext"]["installed"])
		self.assertTrue(apps["erpnext"]["has_update"])
		self.assertEqual(apps["erpnext"]["installed_version"], "15.0.0")
		self.assertEqual(apps["erpnext"]["latest_version"], "15.2.0")
		self.assertFalse(apps["crm"]["installed"])
		self.assertFalse(apps["builder"]["installable"])
		self.assertEqual(apps["builder"]["required_version"], "16")
		self.assertEqual(result["update_count"], 1)
		self.assertEqual(set(result["categories"]), {"Applications", "Developer Tools"})

	def test_an_installed_app_names_the_installed_apps_that_require_it(self):
		from frappe.integrations.frappe_providers import cloud_marketplace

		def get_hooks(hook=None, default=None, app_name=None):
			return ["frappe/erpnext"] if (hook, app_name) == ("required_apps", "hrms") else []

		client = FakeClient(
			{
				"sites/test.localhost/marketplace": self.CATALOG,
				"sites/test.localhost/apps": {"apps": [{"name": "erpnext"}, {"name": "hrms"}]},
			}
		)
		with patch("frappe.get_hooks", side_effect=get_hooks):
			apps = {app["name"]: app for app in cloud_marketplace.list_apps(client)["apps"]}

		self.assertEqual(apps["erpnext"]["required_by"], ["hrms"])
		self.assertEqual(apps["crm"]["required_by"], [])

	def test_installed_apps_sort_first(self):
		self.assertEqual(self._list()["apps"][0]["name"], "erpnext")

	def test_install_posts_to_site_scoped_route(self):
		from frappe.integrations.frappe_providers import cloud_marketplace

		client = FakeClient({})
		cloud_marketplace.install(client, " hrms ")
		self.assertEqual(client.posts[0], ("sites/test.localhost/apps", {"app": "hrms"}))

	def test_uninstall_deletes_site_scoped_app(self):
		from frappe.integrations.frappe_providers import cloud_marketplace

		client = FakeClient({})
		cloud_marketplace.uninstall(client, "hrms")
		self.assertEqual(client.deletes[0], ("sites/test.localhost/apps/hrms", None))

	def test_update_all_posts_to_site_scoped_action(self):
		from frappe.integrations.frappe_providers import cloud_marketplace

		client = FakeClient({})
		cloud_marketplace.update(client, None)
		self.assertEqual(client.posts[0], ("sites/test.localhost/actions/update-apps", {}))

	def test_update_selected_apps_posts_site_scoped_filter(self):
		from frappe.integrations.frappe_providers import cloud_marketplace

		client = FakeClient({})
		cloud_marketplace.update(client, '["hrms", "erpnext"]')
		self.assertEqual(
			client.posts[0],
			("sites/test.localhost/actions/update-apps", {"apps": ["hrms", "erpnext"]}),
		)


class TestCloudTask(_CloudTestCase):
	def configure_local(self):
		frappe.local.session = frappe._dict(user="Administrator")
		frappe.local.site = "ravibakes.frappe.cloud"

	def test_get_task_proxies_to_bench(self):
		from frappe.integrations.frappe_providers.cloud_settings import get_task

		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch(
				"requests.request",
				# The bench nests task metadata under "task" alongside the log output.
				return_value=Response(
					{"output": ["…"], "task": {"task_id": "task-1", "status": "success", "exit_code": 0}}
				),
			) as request,
		):
			result = get_task("task-1")

		_, url = request.call_args.args[:2]
		self.assertEqual(url, "https://pilot.example.com/api/v1/sites/ravibakes.frappe.cloud/tasks/task-1")
		self.assertEqual(result["status"], "success")
		self.assertEqual(result["task_id"], "task-1")

	def test_get_task_reports_a_failed_task(self):
		from frappe.integrations.frappe_providers.cloud_settings import get_task

		failed = {"task_id": "task-1", "status": "failed", "exit_code": 1, "error": "Install failed."}
		with (
			patch.dict(frappe.conf, PILOT_CONF),
			patch("frappe.get_roles", return_value=["System Manager"]),
			patch("requests.request", return_value=Response(failed)),
		):
			result = get_task("task-1")

		self.assertEqual(result["status"], "failed")
		self.assertEqual(result["error"], "Install failed.")


# @dokos: Dokos Cloud signs pilot calls with a short-lived OAuth token.
DOKOS_CLOUD_CONF = {
	"cloud_provider": "dokos_cloud",
	"pilot_endpoint": "https://cloud-api.example.com",
	"dokos_connector_token_uri": "https://cloud-api.example.com/api/method/frappe.integrations.oauth2.get_token",
	"dokos_connector_client_id": "connector-client",
	"dokos_connector_client_secret": "connector-secret",
}


class FakeCache:
	"""In-memory stand-in for frappe.cache(), so the tests need no Redis and can
	expire an entry on demand."""

	def __init__(self):
		self.values = {}
		self.expiries = {}

	def get_value(self, key):
		return self.values.get(key)

	def set_value(self, key, value, expires_in_sec=None):
		self.values[key] = value
		self.expiries[key] = expires_in_sec

	def delete_value(self, key):
		self.values.pop(key, None)

	def expire_all(self):
		self.values.clear()


class HttpResponse:
	def __init__(self, payload, status_code=200, text=""):
		self.payload = payload
		self.status_code = status_code
		self.ok = status_code < 400
		self.text = text

	def json(self):
		return self.payload


class TestDokosCloudToken(_CloudTestCase):
	"""@dokos: PilotClient on Dokos Cloud gets, caches and refreshes its bearer token."""

	def configure_local(self):
		frappe.local.conf = frappe._dict(DOKOS_CLOUD_CONF)
		frappe.local.session = frappe._dict(user="Administrator")
		frappe.local.site = "test.dokos.example"
		frappe.local.flags = frappe._dict(mute_messages=True, print_messages=False)
		frappe.local.message_log = []
		self.cache = FakeCache()
		self.enterContext(patch("frappe.cache", return_value=self.cache))
		# Translations read the cache too; keep them out of the fake one.
		self.enterContext(patch("frappe.translate.get_all_translations", return_value={}))
		self.issued = []
		self.token_post = self.enterContext(patch("requests.post", side_effect=self._issue_token))
		self.pilot = self.enterContext(patch("requests.request", return_value=HttpResponse([])))

	def _issue_token(self, url, data=None, timeout=None):
		token = f"access-token-{len(self.issued) + 1}"
		self.issued.append(token)
		return HttpResponse({"access_token": token, "expires_in": 3600, "token_type": "Bearer"})

	def _call(self):
		client = PilotClient()
		return client.get(client.site_path("storage"))

	def _bearer(self, call):
		return call.kwargs["headers"]["Authorization"]

	def test_token_is_fetched_with_client_credentials_and_cached(self):
		self._call()

		self.token_post.assert_called_once()
		args, kwargs = self.token_post.call_args
		self.assertEqual(args[0], DOKOS_CLOUD_CONF["dokos_connector_token_uri"])
		self.assertEqual(
			kwargs["data"],
			{
				"grant_type": "client_credentials",
				"client_id": "connector-client",
				"client_secret": "connector-secret",
			},
		)
		self.assertEqual(self._bearer(self.pilot.call_args), "Bearer access-token-1")
		self.assertEqual(
			self.pilot.call_args.args[1],
			"https://cloud-api.example.com/api/v1/sites/test.dokos.example/storage",
		)
		# Cached until a minute before the token expires.
		self.assertEqual(list(self.cache.expiries.values()), [3540])

	def test_cached_token_is_reused(self):
		self._call()
		self._call()

		self.token_post.assert_called_once()
		self.assertEqual(
			[self._bearer(call) for call in self.pilot.call_args_list],
			["Bearer access-token-1", "Bearer access-token-1"],
		)

	def test_new_token_after_cache_expiry(self):
		self._call()
		self.cache.expire_all()
		self._call()

		self.assertEqual(self.token_post.call_count, 2)
		self.assertEqual(self._bearer(self.pilot.call_args), "Bearer access-token-2")

	def test_short_token_lifetime_is_not_cached_past_expiry(self):
		self.token_post.side_effect = None
		self.token_post.return_value = HttpResponse({"access_token": "short", "expires_in": 30})

		get_dokos_cloud_token()

		self.assertEqual(list(self.cache.expiries.values()), [15])

	def test_unauthorized_refreshes_token_and_retries_once(self):
		self.pilot.side_effect = [HttpResponse({}, 401), HttpResponse([])]

		self._call()

		self.assertEqual(self.token_post.call_count, 2)
		self.assertEqual(
			[self._bearer(call) for call in self.pilot.call_args_list],
			["Bearer access-token-1", "Bearer access-token-2"],
		)
		self.assertEqual(self.cache.values, {"cloud_settings_dokos_connector_token": "access-token-2"})

	def test_unauthorized_twice_fails_without_leaking_the_token(self):
		self.pilot.return_value = HttpResponse(
			{"error": {"code": "unauthorized", "message": "The token is not valid."}}, 401
		)

		with self.assertRaises(frappe.ValidationError) as raised:
			self._call()

		self.assertEqual(self.pilot.call_count, 2)
		self.assertEqual(str(raised.exception), "The token is not valid.")
		self._assert_no_secret(raised.exception)

	def test_refused_credentials_do_not_leak_secrets(self):
		self.token_post.side_effect = None
		self.token_post.return_value = HttpResponse(
			{"error": "invalid_client", "client_secret": "connector-secret"},
			401,
			text='{"error": "invalid_client", "client_secret": "connector-secret"}',
		)

		with self.assertRaises(frappe.ValidationError) as raised:
			self._call()

		self.pilot.assert_not_called()
		self.assertIn("HTTP 401", str(raised.exception))
		self._assert_no_secret(raised.exception)

	def _assert_no_secret(self, exception):
		logged = " ".join(str(message) for message in frappe.local.message_log)
		for secret in ("connector-secret", "access-token-1", "access-token-2"):
			self.assertNotIn(secret, str(exception))
			self.assertNotIn(secret, logged)

	def test_panel_is_enabled_without_pilot_auth_token(self):
		with patch("frappe.get_roles", return_value=["System Manager"]):
			self.assertTrue(is_cloud_settings_enabled())
			self.assertEqual(get_boot_context()["provider"], "dokos_cloud")
		# One-click mailbox sign-in stays off: Dokos Cloud does not serve it.
		self.assertFalse(is_v2_site())

	def test_frappe_cloud_keeps_the_fixed_token(self):
		frappe.local.conf = frappe._dict(PILOT_CONF)

		self._call()
		self.pilot.return_value = HttpResponse({}, 401, text="unauthorized")
		with self.assertRaises(frappe.ValidationError):
			self._call()

		self.token_post.assert_not_called()
		self.assertEqual(self.pilot.call_count, 2)
		self.assertEqual(
			[self._bearer(call) for call in self.pilot.call_args_list],
			["Bearer secret-token", "Bearer secret-token"],
		)

	def test_dokos_cloud_without_connector_keeps_the_fixed_token(self):
		frappe.local.conf = frappe._dict(PILOT_CONF, cloud_provider="dokos_cloud")

		self._call()

		self.token_post.assert_not_called()
		self.assertEqual(self._bearer(self.pilot.call_args), "Bearer secret-token")


class Response:
	text = ""

	def __init__(self, payload, ok=True):
		self.payload = payload
		self.ok = ok

	def json(self):
		return self.payload


class FakeClient:
	"""Stand-in for PilotClient: mirrors its list-wrapping and records posts."""

	def __init__(self, responses):
		self.responses = responses
		self.posts = []
		self.deletes = []

	def site_path(self, path):
		return f"sites/test.localhost/{path.lstrip('/')}"

	def get(self, path):
		# Mirrors PilotClient: returns the raw decoded JSON (list or dict).
		return self.responses[path]

	def post(self, path, data=None):
		self.posts.append((path, data))
		return {"ok": True, "task_id": "task-1"}

	def delete(self, path, data=None):
		self.deletes.append((path, data))
		return {"ok": True, "task_id": "task-1"}
