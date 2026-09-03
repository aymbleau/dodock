# Copyright (c) 2019, Frappe Technologies and contributors
# License: MIT. See LICENSE
import time  # @dokos
from unittest.mock import MagicMock, patch
from urllib.parse import urljoin

import requests
from oauthlib.oauth2 import InvalidGrantError

import frappe
from frappe.integrations.doctype.social_login_key.test_social_login_key import (
	create_or_update_social_login_key,
)
from frappe.integrations.doctype.token_cache.token_cache import TokenCache
from frappe.tests import IntegrationTestCase


def get_user(usr, pwd):
	user = frappe.new_doc("User")
	user.email = usr
	user.enabled = 1
	user.first_name = "_Test"
	user.new_password = pwd
	user.roles = []
	user.append("roles", {"doctype": "Has Role", "parentfield": "roles", "role": "System Manager"})
	user.insert()

	return user


def get_connected_app():
	doctype = "Connected App"
	connected_app = frappe.new_doc(doctype)
	connected_app.provider_name = "Dodock"
	connected_app.scopes = []
	connected_app.append("scopes", {"scope": "all"})
	connected_app.insert()

	return connected_app


def get_oauth_client():
	oauth_client = frappe.new_doc("OAuth Client")
	oauth_client.app_name = "_Test Connected App"
	oauth_client.redirect_uris = "to be replaced"
	oauth_client.default_redirect_uri = "to be replaced"
	oauth_client.grant_type = "Authorization Code"
	oauth_client.response_type = "Code"
	oauth_client.skip_authorization = 1
	oauth_client.insert()

	return oauth_client


class TestConnectedApp(IntegrationTestCase):
	def setUp(self):
		"""Set up a Connected App that connects to our own oAuth provider.

		Frappe comes with it's own oAuth2 provider that we can test against. The
		client credentials can be obtained from an "OAuth Client". All depends
		on "Social Login Key" so we create one as well.

		The redirect URIs from "Connected App" and "OAuth Client" have to match.
		Frappe's "Authorization URL" and "Access Token URL" (actually they're
		just endpoints) are stored in "Social Login Key" so we get them from
		there.
		"""
		self.user_name = "test-connected-app@example.com"
		self.user_password = "Eastern_43A1W"

		self.user = get_user(self.user_name, self.user_password)
		self.connected_app = get_connected_app()
		self.oauth_client = get_oauth_client()
		social_login_key = create_or_update_social_login_key()
		self.base_url = social_login_key.get("base_url")

		frappe.db.commit()
		self.connected_app.reload()
		self.oauth_client.reload()

		redirect_uri = self.connected_app.get("redirect_uri")
		self.oauth_client.update({"redirect_uris": redirect_uri, "default_redirect_uri": redirect_uri})
		self.oauth_client.save()

		self.connected_app.update(
			{
				"authorization_uri": urljoin(self.base_url, social_login_key.get("authorize_url")),
				"client_id": self.oauth_client.get("client_id"),
				"client_secret": self.oauth_client.get("client_secret"),
				"token_uri": urljoin(self.base_url, social_login_key.get("access_token_url")),
			}
		)
		self.connected_app.save()

		frappe.db.commit()
		self.connected_app.reload()
		self.oauth_client.reload()

	def complete_web_application_flow(self):
		"""Simulate a logged in user who opens the authorization URL and store the token."""
		session = requests.Session()

		first_login = session.get(
			urljoin(self.base_url, "/api/method/login"),
			params={"usr": self.user_name, "pwd": self.user_password},
		)
		self.assertEqual(first_login.status_code, 200)

		authorization_url = self.connected_app.initiate_web_application_flow(user=self.user_name)

		auth_response = session.get(authorization_url)
		self.assertEqual(auth_response.status_code, 200)

		callback_response = session.get(auth_response.url)
		self.assertEqual(callback_response.status_code, 200)

		self.token_cache = self.connected_app.get_token_cache(self.user_name)
		return session

	def test_web_application_flow(self):
		"""Simulate a logged in user who opens the authorization URL."""
		self.complete_web_application_flow()

		token = self.token_cache.get_password("access_token")
		self.assertNotEqual(token, None)

		oauth2_session = self.connected_app.get_oauth2_session(self.user_name)
		resp = oauth2_session.get(urljoin(self.base_url, "/api/method/frappe.auth.get_logged_user"))
		self.assertEqual(resp.json().get("message"), self.user_name)

	def test_concurrent_refresh_skips_redundant_call(self):
		"""A refresh must be skipped if another worker already refreshed the token."""
		self.complete_web_application_flow()

		self.token_cache.db_set("expires_in", -1)

		# Stand in for a concurrent worker that refreshed first: the reload under the lock
		# returns a token that is no longer expired.
		original_reload = TokenCache.reload

		def reload_as_fresh(token_cache, *args, **kwargs):
			original_reload(token_cache, *args, **kwargs)
			token_cache.expires_in = 3600
			return token_cache

		with (
			patch.object(
				self.connected_app, "get_oauth2_session", wraps=self.connected_app.get_oauth2_session
			) as session_spy,
			patch.object(TokenCache, "reload", reload_as_fresh),
		):
			self.connected_app.get_active_token(self.user_name)

		session_spy.assert_not_called()

	def test_google_offline_access_defaults(self):  # @dokos
		"""A Connected App targeting Google must auto-add the offline-access params."""
		self.connected_app.query_parameters = []
		self.connected_app.authorization_uri = "https://accounts.google.com/o/oauth2/v2/auth"
		self.connected_app.save()

		params = {param.key: param.value for param in self.connected_app.query_parameters}
		self.assertEqual(params.get("access_type"), "offline")
		self.assertEqual(params.get("prompt"), "consent")

		# Re-saving must not duplicate them
		self.connected_app.save()
		access_type_params = [p for p in self.connected_app.query_parameters if p.key == "access_type"]
		self.assertEqual(len(access_type_params), 1)

	def test_get_active_token_without_refresh_token(self):  # @dokos
		"""An expired token with no stored refresh_token degrades gracefully (returns
		None and logs) instead of throwing, so the email scheduler's connection
		handler can auto-disable the account rather than repeating tracebacks."""
		token_cache = frappe.new_doc("Token Cache")
		token_cache.user = self.user_name
		token_cache.connected_app = self.connected_app.name
		token_cache.update_data(
			{"access_token": "expired-access-token", "token_type": "bearer", "expires_in": -100}
		)
		self.token_cache = token_cache

		self.assertTrue(token_cache.is_expired())

		error_log_before = frappe.db.count("Error Log")
		token = self.connected_app.get_active_token(self.user_name)
		self.assertIsNone(token)
		self.assertGreater(frappe.db.count("Error Log"), error_log_before)
		# @dokos: the log must carry the actionable "no refresh token stored" title (not a
		# generic oauthlib traceback) so the System Manager knows to re-authorize. Scope the
		# lookup to this app's per-test name so a stale log from a previous run can't pass it,
		# and so it discriminates the dokos early-return guard from a bare except that also
		# returns None but logs the generic "Token Refresh Error" title.
		self.assertTrue(
			frappe.db.exists(
				"Error Log",
				{
					"reference_name": self.connected_app.name,
					"method": "Token Refresh Error: no refresh token stored",
				},
			)
		)

	def test_get_active_token_invalid_grant_logs_reauthorization_required(self):  # @dokos
		"""A revoked/expired refresh token (invalid_grant) can never succeed on retry - it
		must be logged distinctly from a transient failure so it's easy to find and act on
		(re-authorize), matching the existing "no refresh token stored" pattern."""
		token_cache = frappe.new_doc("Token Cache")
		token_cache.user = self.user_name
		token_cache.connected_app = self.connected_app.name
		token_cache.update_data(
			{
				"access_token": "expired-access-token",
				"refresh_token": "revoked-refresh-token",
				"token_type": "bearer",
				"expires_in": -100,
			}
		)
		self.token_cache = token_cache

		error_log_before = frappe.db.count("Error Log")

		mock_session = MagicMock()
		mock_session.refresh_token.side_effect = InvalidGrantError("invalid_grant")
		with patch.object(self.connected_app, "get_oauth2_session", return_value=mock_session):
			token = self.connected_app.get_active_token(self.user_name)

		self.assertIsNone(token)
		self.assertGreater(frappe.db.count("Error Log"), error_log_before)
		self.assertTrue(
			frappe.db.exists(
				"Error Log",
				{
					"reference_name": self.connected_app.name,
					"method": "Token Refresh Error: re-authorization required",
				},
			)
		)

	def test_get_active_token_transient_error_logs_generic_title(self):  # @dokos
		"""A transient refresh failure (e.g. a network error) must keep using the existing
		generic title - proves the new invalid_grant branch doesn't mislabel unrelated
		failures."""
		token_cache = frappe.new_doc("Token Cache")
		token_cache.user = self.user_name
		token_cache.connected_app = self.connected_app.name
		token_cache.update_data(
			{
				"access_token": "expired-access-token",
				"refresh_token": "some-refresh-token",
				"token_type": "bearer",
				"expires_in": -100,
			}
		)
		self.token_cache = token_cache

		error_log_before = frappe.db.count("Error Log")

		mock_session = MagicMock()
		mock_session.refresh_token.side_effect = requests.exceptions.ConnectionError("network down")
		with patch.object(self.connected_app, "get_oauth2_session", return_value=mock_session):
			token = self.connected_app.get_active_token(self.user_name)

		self.assertIsNone(token)
		self.assertGreater(frappe.db.count("Error Log"), error_log_before)
		self.assertTrue(
			frappe.db.exists(
				"Error Log",
				{
					"reference_name": self.connected_app.name,
					"method": "Token Refresh Error",
				},
			)
		)

	def test_authorization_query_params_inject_google_offline_defaults(self):  # @dokos
		"""Offline-access params must be requested at authorization time even when
		query_parameters is empty / the doc was never re-saved."""
		self.connected_app.query_parameters = []
		self.connected_app.authorization_uri = "https://accounts.google.com/o/oauth2/v2/auth"

		params = self.connected_app.get_authorization_query_params()
		self.assertEqual(params.get("access_type"), "offline")
		self.assertEqual(params.get("prompt"), "consent")

	def tearDown(self):
		time.sleep(2)  # @dokos

		def delete_if_exists(attribute):
			doc = getattr(self, attribute, None)
			if doc:
				doc.delete(force=True)

		frappe.db.commit()  # Avoid snapshot violation issues

		delete_if_exists("token_cache")
		delete_if_exists("connected_app")

		if getattr(self, "oauth_client", None):
			tokens = frappe.get_all("OAuth Bearer Token", filters={"client": self.oauth_client.name})
			for token in tokens:
				doc = frappe.get_doc("OAuth Bearer Token", token.name)
				doc.delete()

			codes = frappe.get_all("OAuth Authorization Code", filters={"client": self.oauth_client.name})
			for code in codes:
				doc = frappe.get_doc("OAuth Authorization Code", code.name)
				doc.delete()

		frappe.db.commit()

		delete_if_exists("user")
		delete_if_exists("oauth_client")

		frappe.db.commit()
