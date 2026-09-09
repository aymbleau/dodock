# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — OAuth2 provider endpoints, consent screen, M2M grant.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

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
	client secret itself (``authenticate_client`` only *loads* the client, it does not prove
	secret possession) and bind the issued token to the client's configured service user.

	#42501 briefly made ``authenticate_client`` verify the secret for confidential clients;
	upstream reverted it in #42662, so the check here is load-bearing for *every* client again.
	``test_authenticate_client_does_not_prove_secret_possession`` fails the moment that stops
	being true, so the branch gets revisited deliberately instead of dropped as redundant.

	The branch also owns ``import hmac`` in ``frappe/oauth.py``: the #42662 revert deleted it,
	because upstream's reverted fix had added the same line that this fork already carried.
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

	def test_authenticate_client_does_not_prove_secret_possession(self):
		"""The rationale for the @dokos secret check: authenticate_client never verifies it.

		``authenticate_client`` only *loads* the OAuth Client, so a confidential client reaches
		``validate_grant_type`` without ever proving secret possession. If this starts failing,
		upstream has taken the check back over (as #42501 briefly did before #42662 reverted
		it) — revisit the @dokos block in ``frappe/oauth.py`` rather than assuming it is
		redundant.
		"""
		validator = OAuthWebRequestValidator()
		confidential_client = frappe._dict(
			token_endpoint_auth_method="Basic",
			is_public_client=lambda: False,
			client_secret="s3cret",
			as_dict=lambda: {},
		)
		request = frappe._dict(client_id="dokops-bridge", client_secret=None, client=None)

		with patch("frappe.get_cached_doc", return_value=confidential_client):
			self.assertTrue(
				validator.authenticate_client(request),
				"authenticate_client must still let a client through without a secret — which "
				"is exactly why the @dokos client_credentials branch verifies it itself.",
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
		request = frappe._dict()

		# Passing the *plaintext* refresh token must still resolve the stored (hashed) row.
		# The client is the one the token was issued to, so only the hash lookup can fail here
		# (upstream #42552 additionally binds the refresh token to its client).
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
