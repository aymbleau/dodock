# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — OAuth2 provider endpoints, consent screen, M2M grant.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import base64
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.oauth import OAuthWebRequestValidator
from frappe.tests.utils import FrappeTestCase
from frappe.utils import sha256_hash

OAUTH_CONFIRMATION_TEMPLATE = (
	Path(frappe.get_app_path("frappe")) / "templates" / "includes" / "oauth_confirmation.html"
)


class TestOAuth2ModuleImports(FrappeTestCase):
	"""``frappe/integrations/oauth2.py`` must import cleanly on the fork.

	The #40770 port (dynamic-client-registration hardening) cherry-picked upstream commits that
	import ``get_oauth_token_hash`` from the OAuth Bearer Token controller — but the commit that
	*defines* it (upstream ca7d104bca, "hash bearer tokens at rest") was never ported. Evaluated
	at module import time, the dangling import raised ImportError and took down *every* OAuth2
	endpoint on the fork: authorize, get_token, revoke_token, openid_profile, introspect_token,
	register_client and the .well-known metadata routes.

	Importing the module is the guard: any future port that reaches for an upstream-only symbol
	fails here instead of in production.
	"""

	def test_oauth2_module_imports(self):
		try:
			import frappe.integrations.oauth2
		except ImportError as e:
			self.fail(
				f"frappe.integrations.oauth2 must import cleanly on the fork, but raised: {e}. "
				f"A port has most likely pulled in a symbol that only exists upstream — this "
				f"breaks every OAuth2 endpoint, not just the code that uses it."
			)

	def test_every_oauth2_endpoint_is_resolvable(self):
		from frappe.integrations import oauth2

		for endpoint in (
			"authorize",
			"get_token",
			"revoke_token",
			"openid_profile",
			"introspect_token",
			"register_client",
		):
			self.assertTrue(
				callable(getattr(oauth2, endpoint, None)),
				f"oauth2.{endpoint} must exist and be callable — it is a whitelisted OAuth endpoint.",
			)


class TestDokosClientCredentialsGrant(FrappeTestCase):
	"""The ``@dokos`` machine-to-machine ``client_credentials`` grant (Dokops Bridge Proxy).

	Upstream supports only authorization_code / refresh_token / password, so any port that
	rewrites ``validate_grant_type`` will happily drop this branch. It must keep verifying the
	client secret itself and bind the issued token to the client's configured service user.

	History of the secret check: #42501 made ``authenticate_client`` verify the secret, #42662
	reverted it, and #41546 enforced it for good (per ``token_endpoint_auth_method``). The @dokos
	check is now defence in depth, but it must accept the secret wherever #41546 does: in the
	body (``Client Secret Post``, what dokops provisions) *or* in the HTTP Basic header
	(``Client Secret Basic``, the doctype default). Reading only ``request.client_secret`` would
	reject every Basic client that upstream had just authenticated.

	``import hmac`` in ``frappe/oauth.py`` is shared with upstream since #41546; the #42662 revert
	once deleted it and broke every M2M token request with ``NameError``.
	"""

	def test_grant_accepts_correct_secret_and_binds_service_user(self):
		validator = OAuthWebRequestValidator()
		client = frappe._dict(client_secret="s3cret", user="Administrator")
		request = frappe._dict(client_secret="s3cret")

		self.assertTrue(
			validator.validate_grant_type(None, "client_credentials", client, request),
			"The @dokos client_credentials grant must be accepted when the secret matches.",
		)
		self.assertEqual(
			request.user,
			"Administrator",
			"The issued token must be bound to the OAuth Client's configured service user.",
		)

	def test_grant_rejects_wrong_or_missing_secret(self):
		validator = OAuthWebRequestValidator()
		client = frappe._dict(client_secret="s3cret", user="Administrator")

		self.assertFalse(
			validator.validate_grant_type(
				None, "client_credentials", client, frappe._dict(client_secret="wrong")
			),
			"client_credentials must not be granted on a bad secret.",
		)
		self.assertFalse(
			validator.validate_grant_type(
				None, "client_credentials", client, frappe._dict(client_secret=None)
			),
			"client_credentials must not be granted without a secret.",
		)
		self.assertFalse(
			validator.validate_grant_type(
				None,
				"client_credentials",
				frappe._dict(client_secret="s3cret", user=None),
				frappe._dict(client_secret="s3cret"),
			),
			"client_credentials must not be granted when the client has no service user bound.",
		)

	def test_grant_uses_hmac_compare_digest(self):
		"""``frappe.oauth`` must keep ``import hmac`` — the @dokos branch owns that import.

		The #42662 revert ("Revert fix(oauth): misc. oauth fixes") deleted ``import hmac``
		from ``frappe/oauth.py``: upstream's reverted fix had added the very line this fork
		already carried for the ``client_credentials`` branch, so reverting it upstream took
		the fork's copy with it and every M2M token request raised ``NameError``.
		"""
		import frappe.oauth

		self.assertTrue(
			hasattr(frappe.oauth, "hmac"),
			"frappe/oauth.py must import hmac — the @dokos client_credentials branch compares "
			"the client secret with hmac.compare_digest.",
		)

	def test_grant_accepts_secret_from_basic_header(self):
		"""A ``Client Secret Basic`` client sends its secret in the header, not the body."""
		validator = OAuthWebRequestValidator()
		client = frappe._dict(client_secret="s3cret", user="Administrator")

		def basic_request(secret):
			credentials = base64.b64encode(f"dokops-bridge:{secret}".encode()).decode()
			return frappe._dict(client_secret=None, headers={"Authorization": f"Basic {credentials}"})

		request = basic_request("s3cret")
		self.assertTrue(
			validator.validate_grant_type(None, "client_credentials", client, request),
			"client_credentials must be granted to a client authenticating with HTTP Basic — "
			"upstream #41546 accepts it there, and it is the OAuth Client default method.",
		)
		self.assertEqual(request.user, "Administrator")
		self.assertFalse(
			validator.validate_grant_type(None, "client_credentials", client, basic_request("wrong")),
			"client_credentials must not be granted on a bad secret sent in the Basic header.",
		)

	def test_dokops_provisioned_client_authenticates_with_body_secret(self):
		"""The production path: dokops provisions ``Client Secret Post`` and callers post the secret.

		bank, dokos_ai and etransactions all send ``client_id``/``client_secret`` as form data. Since
		#41546, ``authenticate_client`` only accepts that for a ``Client Secret Post`` client, so
		this pins the method dokops sets in ``dokops_accounts.provisioning``.
		"""
		validator = OAuthWebRequestValidator()
		client = frappe._dict(
			client_id="dokops-bridge",
			token_endpoint_auth_method="Client Secret Post",
			client_secret="s3cret",
			as_dict=lambda: {"client_id": "dokops-bridge"},
		)

		def body_request(secret):
			return frappe._dict(client_id="dokops-bridge", client_secret=secret, headers={})

		with patch("frappe.get_cached_doc", return_value=client):
			self.assertTrue(validator.authenticate_client(body_request("s3cret")))
			self.assertFalse(
				validator.authenticate_client(body_request(None)),
				"A confidential client must not authenticate without its secret.",
			)

	def test_grant_allow_list_keeps_ropc_closed(self):
		"""The allow-list the @dokos branch falls through to must not re-open the password grant.

		Upstream #42692 removed Resource Owner Password Credentials: ``validate_grant_type``
		dropped ``"password"`` and ``validate_user`` now rejects unconditionally. That line
		lives at the bottom of the *same* method the fork rewrote for ``client_credentials``,
		and this file's history shows how easily it churns — #42501 moved the secret check into
		``authenticate_client`` and #42662 reverted it, taking ``import hmac`` with it. A revert
		of #42692, or any edit to the M2M branch that restores the old return statement, would
		silently hand ROPC back to every OAuth Client on the fork: a client could then collect a
		user's raw password directly, bypassing MFA, SSO and the fork's auth hooks.
		"""
		validator = OAuthWebRequestValidator()
		client = frappe._dict(client_secret="s3cret", user="Administrator")

		for grant_type in ("authorization_code", "refresh_token"):
			self.assertTrue(
				validator.validate_grant_type(None, grant_type, client, frappe._dict()),
				f"{grant_type} must stay in the allow-list — it is a supported grant.",
			)

		self.assertFalse(
			validator.validate_grant_type(None, "password", client, frappe._dict()),
			"The password grant (ROPC) must stay out of the allow-list — upstream #42692 "
			"removed it, and the @dokos client_credentials branch sits in the same method.",
		)

	def test_ropc_validate_user_rejects_unconditionally(self):
		"""``validate_user`` must exist and always reject — the M2M grant never reaches it.

		oauthlib's ``ResourceOwnerPasswordCredentialsGrant`` calls ``validate_user`` *before*
		``validate_grant_type`` (rfc6749/grant_types/resource_owner_password_credentials.py),
		so the allow-list alone does not close ROPC: the method must exist and return False
		rather than fall through to the base ``RequestValidator``'s ``NotImplementedError``.
		Restoring the pre-#42692 body (which authenticated via ``LoginManager``) re-enables the
		grant even with ``"password"`` absent from the allow-list.

		The fork's ``client_credentials`` grant is dispatched to ``ClientCredentialsGrant``,
		which never calls ``validate_user``, so rejecting here cannot break the Bridge Proxy.
		"""
		# Asserted first: the pre-#42692 body authenticated through LoginManager, which blows
		# up outside a request context. Checking the source keeps the revert a clean failure.
		self.assertNotIn(
			"LoginManager",
			Path(frappe.get_app_path("frappe"), "oauth.py").read_text(encoding="utf-8"),
			"frappe/oauth.py must not reference LoginManager — it existed only to authenticate "
			"the ROPC grant that #42692 removed.",
		)

		validator = OAuthWebRequestValidator()
		self.assertFalse(
			validator.validate_user("Administrator", "admin", frappe._dict(), frappe._dict()),
			"validate_user must reject unconditionally — ROPC is disabled since #42692.",
		)


class TestOAuthBearerTokenHashing(FrappeTestCase):
	"""Bearer tokens are stored hashed at rest (upstream ca7d104bca, ported alongside #40770).

	Guards the round-trip every OAuth integration depends on: the plaintext token goes to the
	client, only its sha256 digest is persisted, and each lookup hashes the incoming token
	first. A port that reverts any one lookup to a plaintext/``name`` filter silently stops
	finding the token, which surfaces as "invalid token" on a live integration.
	"""

	def test_token_is_persisted_only_as_a_digest(self):
		access_token = frappe.generate_hash()
		refresh_token = frappe.generate_hash()

		token = frappe.get_doc(
			{
				"doctype": "OAuth Bearer Token",
				"access_token": access_token,
				"refresh_token": refresh_token,
				"expires_in": 3600,
				"scopes": "all openid",
				"status": "Active",
				"user": "Administrator",
			}
		).insert(ignore_permissions=True)

		self.assertEqual(token.access_token, sha256_hash(access_token))
		self.assertEqual(token.refresh_token, sha256_hash(refresh_token))
		self.assertNotEqual(
			token.name,
			access_token,
			"OAuth Bearer Token must autoname by hash — naming the row after the plaintext "
			"access token puts the token itself in the primary key.",
		)

	def test_refresh_token_is_looked_up_by_hash(self):
		client = frappe.get_doc(
			{
				"doctype": "OAuth Client",
				"app_name": frappe.generate_hash(length=10),
				"scopes": "all openid",
				"default_redirect_uri": "http://localhost/callback",
			}
		).insert(ignore_permissions=True)

		refresh_token = frappe.generate_hash()
		frappe.get_doc(
			{
				"doctype": "OAuth Bearer Token",
				"access_token": frappe.generate_hash(),
				"refresh_token": refresh_token,
				"expires_in": 3600,
				"scopes": "all openid",
				"status": "Active",
				"user": "Administrator",
				"client": client.name,
			}
		).insert(ignore_permissions=True)

		validator = OAuthWebRequestValidator()
		# authenticate_client sets request.client; since upstream #41550 the refresh-token lookups
		# are scoped to it, so the request must carry the client the token was issued to.
		request = frappe._dict(client={"name": client.name})

		# Passing the *plaintext* refresh token must still resolve the stored (hashed) row.
		# The client is the one the token was issued to, so only the hash lookup can fail here.
		self.assertEqual(validator.get_original_scopes(refresh_token, request), "all openid")
		self.assertTrue(
			validator.validate_refresh_token(refresh_token, frappe._dict(client_id=client.name), request)
		)


class TestDokosOAuthConsentTranslation(FrappeTestCase):
	"""The OAuth consent screen must translate the app name and the requested scopes.

	``_(dtl.title())`` on each scope was added by dokos in 9a9d4b9b04 ("fix: Translate OAuth
	confirmation details") and the app name is likewise wrapped in ``_()``; upstream renders both
	raw. The specificity carried no ``@dokos`` marker, so when the #40770 port rewrote the whole
	template to be espresso-compliant it survived only by luck. Re-tagged inline with a
	``{# @dokos #}`` why-comment; this test is the runtime guard.
	"""

	def test_consent_screen_renders_translated_scopes(self):
		"""Render end-to-end with a stubbed translation: the scope label must come out translated.

		Stubbing is what makes this discriminating — with an empty translation table ``_()`` is
		the identity function, so dropping the ``_()`` wrappers would still render "Full Name"
		and the test would pass against the bug.
		"""
		translations = {"Full Name": "Nom complet", "Test App": "Appli de test"}

		with patch("frappe.translate.get_all_translations", return_value=translations):
			rendered = frappe.render_template(
				"templates/includes/oauth_confirmation.html",
				{
					"client_id": "Test App",
					"success_url": "/allow",
					"failure_url": "/deny",
					"details": ["full name"],
					"csrf_token": "token",
					"logo": "/assets/frappe/images/frappe-framework-logo.svg",
					"error": None,
				},
			)

		# .title() is applied before translation, so the scope reaches _() as "Full Name".
		self.assertIn(
			"Nom complet",
			rendered,
			"The requested scope must be rendered through _() (origin 9a9d4b9b04).",
		)
		self.assertIn(
			"Appli de test",
			rendered,
			"The client app name must be rendered through _() on the consent screen.",
		)


class TestDokosConnectedAppForkTests(FrappeTestCase):
	"""The Connected App fork behaviour keeps its regression tests in ``test_connected_app.py``.

	That file is rewritten by upstream ports, and twice now the conflict resolution kept the
	upstream side and deleted the ``# @dokos`` tests: #40399 (concurrency refactor) and #42935
	(write check on get_openid_configuration). The controller code survived both times, so
	nothing failed. The tests had just stopped existing. This guard sits outside that file.
	It checks the Google offline-access behaviour directly and fails if a fork test is removed.
	"""

	FORK_TESTS = (
		"test_google_offline_access_defaults",
		"test_get_active_token_without_refresh_token",
		"test_authorization_query_params_inject_google_offline_defaults",
	)

	def test_fork_tests_survive_in_test_connected_app(self):
		from frappe.integrations.doctype.connected_app.test_connected_app import TestConnectedApp

		missing = [name for name in self.FORK_TESTS if not hasattr(TestConnectedApp, name)]
		self.assertFalse(missing, f"@dokos tests dropped from test_connected_app.py: {missing}")

	def test_google_authorization_params_request_offline_access(self):
		app = frappe.new_doc("Connected App")
		app.authorization_uri = "https://accounts.google.com/o/oauth2/v2/auth"
		params = app.get_authorization_query_params()
		self.assertEqual(params.get("access_type"), "offline")
		self.assertEqual(params.get("prompt"), "consent")

		# Non-Google providers must not get Google-specific params.
		app.authorization_uri = "https://login.example.com/authorize"
		self.assertNotIn("access_type", app.get_authorization_query_params())
