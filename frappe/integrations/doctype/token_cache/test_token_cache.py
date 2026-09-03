# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import frappe
from frappe.tests import IntegrationTestCase

EXTRA_TEST_RECORD_DEPENDENCIES = ["User", "Connected App", "Token Cache"]


class TestTokenCache(IntegrationTestCase):
	def setUp(self):
		self.token_cache = frappe.get_last_doc("Token Cache")
		self.token_cache.update({"connected_app": frappe.get_last_doc("Connected App").name})
		self.token_cache.save(ignore_permissions=True)

	def test_get_auth_header(self):
		self.token_cache.get_auth_header()

	def test_update_data(self):
		self.token_cache.update_data(
			{
				"access_token": "new-access-token",
				"refresh_token": "new-refresh-token",
				"token_type": "bearer",
				"expires_in": 2000,
				"scope": "new scope",
			}
		)

	def test_update_data_keeps_refresh_token_when_omitted(self):  # @dokos
		"""A refresh response without a refresh_token (e.g. Google) must not wipe the stored one."""
		self.token_cache.update_data(
			{
				"access_token": "initial-access-token",
				"refresh_token": "stored-refresh-token",
				"token_type": "bearer",
				"expires_in": 2000,
			}
		)

		# Refresh response omitting the refresh_token entirely
		self.token_cache.update_data(
			{"access_token": "refreshed-access-token", "token_type": "bearer", "expires_in": 2000}
		)
		self.assertEqual(self.token_cache.get_password("refresh_token"), "stored-refresh-token")

		# Refresh response carrying an empty refresh_token
		self.token_cache.update_data(
			{
				"access_token": "refreshed-access-token-2",
				"refresh_token": None,
				"token_type": "bearer",
				"expires_in": 2000,
			}
		)
		self.assertEqual(self.token_cache.get_password("refresh_token"), "stored-refresh-token")

	def test_get_expires_in(self):
		self.token_cache.get_expires_in()

	def test_is_expired(self):
		self.token_cache.is_expired()

	def test_is_expired_within_refresh_margin_is_treated_as_expired(self):  # @dokos
		"""A token still nominally valid but inside TOKEN_REFRESH_MARGIN_SECONDS must be
		refreshed proactively - otherwise it can be rejected by the provider moments
		later, before the caller's authenticated round-trip (e.g. IMAP login) completes."""
		self.token_cache.update_data(
			{"access_token": "soon-to-expire", "token_type": "bearer", "expires_in": 30}
		)
		self.assertLess(30, self.token_cache.TOKEN_REFRESH_MARGIN_SECONDS)
		self.assertTrue(self.token_cache.is_expired())

	def test_is_expired_false_comfortably_within_lifetime(self):  # @dokos
		self.token_cache.update_data(
			{"access_token": "fresh-token", "token_type": "bearer", "expires_in": 3600}
		)
		self.assertFalse(self.token_cache.is_expired())

	def get_json(self):
		self.token_cache.get_json()
