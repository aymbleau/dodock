"""Cloud Settings: in-app billing, marketplace and domain controls for sites
created on Frappe Cloud / Atlas. The site talks to its bench's pilot admin over
HTTP using a site-scoped token both written into site_config on site creation.

@dokos: on Dokos Cloud (`cloud_provider: dokos_cloud`) the token is not written into
site_config. The site gets a short-lived OAuth token for its `dokos_connector_*`
client instead (see `get_dokos_cloud_token`)."""

import re
from urllib.parse import parse_qs, quote, urlsplit

import frappe
from frappe import _
from frappe.utils import cint

CLOUD_SETTINGS_ROLE = "System Manager"

# @dokos: Dokos Cloud signs pilot calls with an OAuth token of the site's
# `dokos_connector_*` client (the identity Bridge, Esalink and Dokos AI use).
DOKOS_CLOUD_PROVIDER = "dokos_cloud"
DOKOS_CLOUD_TOKEN_CACHE_KEY = "cloud_settings_dokos_connector_token"
DOKOS_CONNECTOR_KEYS = (
	"dokos_connector_token_uri",
	"dokos_connector_client_id",
	"dokos_connector_client_secret",
)

# Site-scoped pilot routes the embed may reach through `pilot_request`.
PILOT_PASSTHROUGH_ROUTES = {
	"GET": (
		r"backups",
		r"backups/\d{8}_\d{6}/download-links",
		r"monitoring",
		r"uptime",
		r"storage",
		r"configuration",
	),
	"POST": (
		r"backups",
		r"actions/refresh-storage",
		r"actions/clear-cache",
		r"actions/migrate",
	),
	"PATCH": (r"configuration",),
	"DELETE": (r"backups/\d{8}_\d{6}",),
}


class CloudMigrationConflictError(frappe.ValidationError):
	"""Another migration is unresolved, so this one cannot start. Distinct so the UI
	can offer the migrations page instead of a pointless retry."""


class PilotClient:
	"""Thin HTTP client for this site's bench pilot admin."""

	def __init__(self):
		self.endpoint = (frappe.conf.get("pilot_endpoint") or "").rstrip("/")
		self.dokos_cloud = is_dokos_cloud_site()  # @dokos
		# @dokos: on Dokos Cloud the token comes from `get_dokos_cloud_token` per request.
		self.token = None if self.dokos_cloud else frappe.conf.get("pilot_auth_token")
		# The site-scoped token and the bench's routes are both keyed by the real
		# site name, so this must be frappe.local.site (not a config override).
		self.site = frappe.local.site

	def get(self, path: str) -> dict | list:
		return self._request("GET", path)

	def post(self, path: str, data: dict | None = None) -> dict:
		return self._request("POST", path, data)

	def patch(self, path: str, data: dict | None = None) -> dict:
		return self._request("PATCH", path, data)

	def delete(self, path: str, data: dict | None = None) -> dict:
		return self._request("DELETE", path, data)

	def site_path(self, path: str) -> str:
		return f"sites/{quote(self.site, safe='')}/{path.lstrip('/')}"

	def domain_path(self, domain: str, suffix: str = "") -> str:
		"""Pilot addresses a single domain as a path segment, not a body field."""
		path = f"domains/{quote(domain, safe='')}"
		return self.site_path(f"{path}/{suffix.lstrip('/')}" if suffix else path)

	def _request(self, method: str, path: str, data: dict | None = None):
		response = self._send(method, path, data, self._bearer_token())
		# @dokos: a Dokos Cloud token can be revoked or expire before its cache entry.
		# Get a new one and retry once.
		if self.dokos_cloud and response.status_code == 401:
			response = self._send(method, path, data, self._bearer_token(refresh=True))

		payload = self._parse(response)
		if response.ok:
			return payload
		frappe.throw(
			self._error_message(payload) or response.text or _("Request to your server failed."),
			# The exception class reaches the browser as `exc_type`, which is how the
			# UI knows a conflict needs the "open migrations" action rather than a retry.
			CloudMigrationConflictError
			if self._error_code(payload) == "migration_conflict"
			else frappe.ValidationError,
		)

	# @dokos: split out of `_request` so a Dokos Cloud call can retry with a new token.
	def _send(self, method: str, path: str, data: dict | None, token: str | None):
		import requests

		try:
			return requests.request(
				method,
				# Pilot's admin API is versioned under /api/v1.
				f"{self.endpoint}/api/v1/{path.lstrip('/')}",
				json=data,
				headers={"Authorization": f"Bearer {token}"},
				timeout=cint(frappe.conf.get("cloud_settings_timeout")) or 30,
			)
		except requests.RequestException as exc:
			frappe.throw(_("Could not reach your server: {0}").format(exc), frappe.ValidationError)

	# @dokos
	def _bearer_token(self, refresh: bool = False) -> str | None:
		if self.dokos_cloud:
			return get_dokos_cloud_token(refresh=refresh)
		return self.token

	@staticmethod
	def _error_code(payload) -> str:
		error = payload.get("error") if isinstance(payload, dict) else None
		return str(error.get("code") or "") if isinstance(error, dict) else ""

	@staticmethod
	def _parse(response):
		try:
			return response.json()
		except ValueError:
			return {}

	@staticmethod
	def _error_message(payload) -> str:
		"""Pilot reports an error as either a string or a nested object; always
		return a plain string. frappe.throw() feeds this to strip_html_tags(), which
		raises on a dict."""
		if not isinstance(payload, dict):
			return ""
		error = payload.get("error") or payload.get("message")
		if isinstance(error, dict):
			error = error.get("message") or error.get("detail") or error.get("error")
		return str(error) if error else ""


# @dokos: Dokos Cloud authentication ----------------------------------------


def is_dokos_cloud_site() -> bool:
	"""The site is hosted on Dokos Cloud and has the OAuth client it signs pilot calls with."""
	return bool(
		frappe.conf.get("cloud_provider") == DOKOS_CLOUD_PROVIDER
		and frappe.conf.get("pilot_endpoint")
		and all(frappe.conf.get(key) for key in DOKOS_CONNECTOR_KEYS)
	)


def get_dokos_cloud_token(refresh: bool = False) -> str:
	"""A short-lived access token for the site's `dokos_connector_*` OAuth client.

	Same `client_credentials` grant as `dokos_ai.dokos_connector.get_access_token`.
	The token is cached until a minute before it expires. `refresh` ignores the cache.
	Error messages never include the token or the token response."""
	import requests

	cache = frappe.cache()
	if refresh:
		cache.delete_value(DOKOS_CLOUD_TOKEN_CACHE_KEY)
	elif token := cache.get_value(DOKOS_CLOUD_TOKEN_CACHE_KEY):
		return token

	try:
		response = requests.post(
			frappe.conf.get("dokos_connector_token_uri"),
			data={
				"grant_type": "client_credentials",
				"client_id": frappe.conf.get("dokos_connector_client_id"),
				"client_secret": frappe.conf.get("dokos_connector_client_secret"),
			},
			timeout=cint(frappe.conf.get("cloud_settings_timeout")) or 30,
		)
	except requests.RequestException:
		frappe.throw(_("Could not reach Dokos Cloud to sign in."), frappe.ValidationError)

	payload = PilotClient._parse(response)
	token = payload.get("access_token") if isinstance(payload, dict) else None
	if not response.ok or not token:
		frappe.throw(
			_("Dokos Cloud did not accept this site's credentials (HTTP {0}).").format(response.status_code),
			frappe.ValidationError,
		)

	expires_in = cint(payload.get("expires_in")) or 3600
	# Expire the cache entry a minute early, or halfway for very short tokens.
	cache.set_value(
		DOKOS_CLOUD_TOKEN_CACHE_KEY,
		token,
		expires_in_sec=max(1, expires_in - min(60, expires_in // 2)),
	)
	return token


# --- access control -------------------------------------------------------


def is_v2_site() -> bool:
	"""A site is cloud-managed (Frappe Cloud V2) when its bench wrote pilot credentials into
	the site config. Self-hosted and V1 sites never have these."""
	return bool(frappe.conf.get("pilot_endpoint") and frappe.conf.get("pilot_auth_token"))


def is_cloud_settings_enabled() -> bool:
	"""Self-hosted sites aren't V2 sites, so the modal stays hidden."""
	# @dokos: Dokos Cloud sites have no `pilot_auth_token`. Leave `is_v2_site` alone:
	# it also turns on one-click mailbox sign-in, which Dokos Cloud does not serve.
	if not (is_v2_site() or is_dokos_cloud_site()):
		return False
	if frappe.session.user == "Guest":
		return False
	return CLOUD_SETTINGS_ROLE in frappe.get_roles()


def get_boot_context() -> dict:
	"""Safe Cloud Settings metadata for boot (no secrets)."""
	if not is_cloud_settings_enabled():
		return {"enabled": False}
	return _safe_context()


def _assert_access() -> None:
	if not is_cloud_settings_enabled():
		frappe.throw(
			_("You do not have access to Cloud Settings for this site."),
			frappe.PermissionError,
		)


def _safe_context() -> dict:
	return {
		"enabled": True,
		"provider": frappe.conf.get("cloud_provider") or "frappe_cloud",
		"site_name": frappe.local.site,
		"server_url": frappe.conf.get("cloud_server_url") or frappe.conf.get("pilot_endpoint"),
		"account_url": frappe.conf.get("cloud_account_url"),
		# URLs the desk browser loads the pilot-hosted Vue bundle from on demand.
		# Empty when unconfigured, in which case desk keeps the icon hidden.
		"bundle": _embed_bundle(),
	}


def _embed_bundle() -> dict:
	"""Browser-reachable URLs for pilot's Cloud Settings UI.

	Pilot builds and serves the UI from its admin backend; the framework only
	points at it. By default we load it from `pilot_endpoint` — the admin's public
	URL the site already talks to, which also serves `/embed/cloud-settings/`. Set
	`cloud_settings_embed_url` only to override that (e.g. a CDN). `embed_version`
	busts the browser cache when pilot ships an update.

	`module` is the ES runtime, which loads each panel on first use. `js` is the
	classic script that desk falls back to when pilot does not serve the module.
	Neither has a stylesheet: the dialog renders inside a shadow root and adopts
	its own styles, so there is nothing for desk to link."""
	base = (frappe.conf.get("cloud_settings_embed_url") or frappe.conf.get("pilot_endpoint") or "").rstrip(
		"/"
	)
	if not base:
		return {}
	version = frappe.conf.get("cloud_settings_embed_version")
	query = f"?v={quote(str(version), safe='')}" if version else ""
	return {
		"js": f"{base}/embed/cloud-settings/cloud-settings.js{query}",
		"module": f"{base}/embed/cloud-settings/esm/cloud-settings.js{query}",
	}


# --- whitelisted endpoints ------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_context() -> dict:
	_assert_access()
	return _safe_context()


@frappe.whitelist(methods=["GET"])
def get_account_url() -> dict:
	"""Central's configured browser URL, looked up only when the user opens it."""
	_assert_access()
	client = PilotClient()
	response = client.get(client.site_path("account-url"))
	return response if isinstance(response, dict) else {}


@frappe.whitelist(methods=["GET"])
def get_domains() -> dict:
	_assert_access()
	client = PilotClient()
	response = client.get(client.site_path("domains"))
	primary = response.get("primary") or client.site
	rows = {client.site: _domain_row(client.site, primary, is_default=True)}
	for route in response.get("domains") or []:
		domain = route.get("domain") if isinstance(route, dict) else route
		if not isinstance(domain, str) or not domain:
			frappe.throw(_("Pilot returned an invalid domain."), frappe.ValidationError)
		row = _domain_row(domain, primary, is_default=domain == client.site)
		if isinstance(route, dict):
			row.update(public_scheme=route.get("public_scheme"), tls=bool(route.get("tls")))
		rows[domain] = row
	return {"primary": primary, "domains": list(rows.values())}


@frappe.whitelist(methods=["POST"])
def get_domain_dns_records(domain: str) -> dict:
	_assert_access()
	client = PilotClient()
	records = client.get(client.domain_path(_clean_domain(domain), "dns-records")) or {}
	return {
		# Same records as cname and a, in one list, for Pilot panels older than frappe/pilot#771.
		"records": [*records.get("cname", []), *records.get("a", [])],
		"cname": records.get("cname", []),
		"a": records.get("a", []),
	}


@frappe.whitelist(methods=["POST"])
def add_domain(domain: str) -> dict:
	_assert_access()
	client = PilotClient()
	return client.post(client.site_path("domains"), {"domain": _clean_domain(domain)})


@frappe.whitelist(methods=["POST"])
def remove_domain(domain: str) -> dict:
	_assert_access()
	client = PilotClient()
	return client.delete(client.domain_path(_clean_domain(domain)))


@frappe.whitelist(methods=["POST"])
def set_primary_domain(domain: str) -> dict:
	_assert_access()
	client = PilotClient()
	# Pilot models "make primary" as a PATCH on the domain resource, so the domain
	# is part of the path and therefore required.
	return client.patch(client.domain_path(_clean_domain(domain)), {"primary": True})


@frappe.whitelist(methods=["GET"])
def get_marketplace_apps() -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_marketplace

	return cloud_marketplace.list_apps(PilotClient())


@frappe.whitelist(methods=["POST"])
def install_app(app: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_marketplace

	return cloud_marketplace.install(PilotClient(), app)


@frappe.whitelist(methods=["POST"])
def uninstall_app(app: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_marketplace

	return cloud_marketplace.uninstall(PilotClient(), app)


@frappe.whitelist(methods=["POST"])
def update_apps(apps: str | None = None) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_marketplace

	return cloud_marketplace.update(PilotClient(), apps)


@frappe.whitelist(methods=["GET", "POST"])
def pilot_request(method: str = "", path: str = "", data: str | dict | None = None) -> dict | list:
	"""Forward an allowlisted site-scoped request to pilot, so a new Cloud Settings
	feature needs a pilot route and an entry in PILOT_PASSTHROUGH_ROUTES, not a
	new method here."""
	_assert_access()
	if not isinstance(method, str) or not isinstance(path, str):
		frappe.throw(_("Invalid Cloud Settings operation."), frappe.ValidationError)
	method = method.upper()
	path = path.strip("/")
	# A GET skips frappe's CSRF check, so it may only forward a GET.
	if method != "GET" and (not frappe.request or frappe.request.method != "POST"):
		frappe.throw(_("Use POST for a Cloud Settings action."), frappe.PermissionError)
	_validate_pilot_path(method, path)
	payload = frappe.parse_json(data) if data else None
	if payload is not None and (method != "PATCH" or not isinstance(payload, dict)):
		frappe.throw(_("Invalid Cloud Settings data."), frappe.ValidationError)
	client = PilotClient()
	return client._request(method, client.site_path(path), payload)


def _validate_pilot_path(method: str, path: str) -> None:
	parsed = urlsplit(path)
	if (
		parsed.scheme
		or parsed.netloc
		or parsed.fragment
		or not any(re.fullmatch(route, parsed.path) for route in PILOT_PASSTHROUGH_ROUTES.get(method, ()))
	):
		frappe.throw(_("Invalid Cloud Settings operation."), frappe.ValidationError)
	if not parsed.query:
		return
	try:
		query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
	except ValueError:
		frappe.throw(_("Invalid Cloud Settings query."), frappe.ValidationError)
	if method != "GET" or parsed.path not in {"monitoring", "uptime"} or set(query) != {"window"}:
		frappe.throw(_("Invalid Cloud Settings query."), frappe.ValidationError)
	if len(query["window"]) != 1 or query["window"][0] not in {"30m", "1h", "6h", "12h", "24h", "1w"}:
		frappe.throw(_("Invalid Cloud Settings time window."), frappe.ValidationError)


@frappe.whitelist(methods=["GET"])
def get_task(task_id: str) -> dict:
	"""Status of a background task the bench started (install/uninstall/update),
	so the UI can track it to completion. Returns {} if the task is unknown."""
	_assert_access()
	task_id = (task_id or "").strip()
	if not task_id:
		frappe.throw(_("Task id is required."), frappe.ValidationError)
	try:
		client = PilotClient()
		# Site-scoped task route: a site token can read its own install/uninstall
		# tasks but not bench-wide ones.
		response = client.get(client.site_path(f"tasks/{quote(task_id, safe='')}"))
	except frappe.ValidationError:
		# Unknown / expired / not-ours task — don't surface it as a toast; the UI
		# treats an unknowable task as "still running in the background".
		frappe.clear_last_message()
		return {}
	# The bench nests the task metadata under "task" (alongside its output log).
	if isinstance(response, dict) and isinstance(response.get("task"), dict):
		return response["task"]
	return response if isinstance(response, dict) else {}


@frappe.whitelist(methods=["GET"])
def get_billing() -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.summary(PilotClient())


@frappe.whitelist(methods=["GET"])
def get_plan_options() -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.get_plan_options(PilotClient())


@frappe.whitelist(methods=["POST"])
def change_plan(plan: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.change_plan(PilotClient(), plan)


@frappe.whitelist(methods=["GET"])
def get_billing_profile() -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.get_profile(PilotClient())


@frappe.whitelist(methods=["POST"])
def save_billing_profile(**fields) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.save_profile(PilotClient(), fields)


@frappe.whitelist(methods=["GET"])
def get_payment_gateways() -> list:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.get_gateways(PilotClient())


@frappe.whitelist(methods=["POST"])
def add_payment_method(
	method_type: str = "Card", contact: str | None = None, gateway: str | None = None
) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.add_payment_method(PilotClient(), method_type, contact, gateway)


@frappe.whitelist(methods=["POST"])
def confirm_payment_method(**payload) -> dict:
	"""Finalize a payment method the gateway SDK tokenised (e.g. the Razorpay
	Checkout callback: payment_method + razorpay_payment_id/order_id/signature)."""
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.confirm_payment_method(PilotClient(), payload)


@frappe.whitelist(methods=["POST"])
def create_payment_method_checkout(redirect_url: str, gateway: str | None = None) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.create_payment_method_checkout(PilotClient(), redirect_url, gateway)


@frappe.whitelist(methods=["POST"])
def confirm_payment_method_checkout(reference: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.confirm_payment_method_checkout(PilotClient(), reference)


@frappe.whitelist(methods=["POST"])
def remove_payment_method(payment_method: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.remove_payment_method(PilotClient(), payment_method)


@frappe.whitelist(methods=["POST"])
def reconcile_payment_setup() -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.reconcile_payment_setup(PilotClient())


@frappe.whitelist(methods=["POST"])
def create_topup_checkout(amount: float, redirect_url: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.create_topup_checkout(PilotClient(), amount, redirect_url)


@frappe.whitelist(methods=["GET"])
def get_invoices() -> list:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.invoices(PilotClient())


@frappe.whitelist(methods=["POST"])
def get_invoice_pdf(invoice: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.invoice_pdf(PilotClient(), invoice)


@frappe.whitelist(methods=["POST"])
def create_invoice_checkout(invoice: str, redirect_url: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.create_invoice_checkout(PilotClient(), invoice, redirect_url)


@frappe.whitelist(methods=["POST"])
def get_checkout_status(reference: str) -> dict:
	_assert_access()
	from frappe.integrations.frappe_providers import cloud_billing

	return cloud_billing.checkout_status(PilotClient(), reference)


# --- helpers --------------------------------------------------------------


def _clean_domain(domain: str) -> str:
	domain = (domain or "").strip().lower()
	if not domain:
		frappe.throw(_("Domain is required."), frappe.ValidationError)
	return domain


def _domain_row(domain: str, primary: str, is_default: bool = False) -> dict:
	return {
		"domain": domain,
		"is_default": is_default,
		"is_primary": domain == primary,
	}
