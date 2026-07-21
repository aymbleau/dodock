# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Sign up / Update password (authentication flows).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosSignUpNameContract(FrappeTestCase):
	"""@dokos: signup captures separate first/last name, and the API requires both.

	The fork's ``sign_up`` whitelisted API takes ``first_name`` and ``last_name`` (the User
	is created with both) — not a single ``full_name``. The login redesign ports #39997 and
	#40931 both reverted the signup template + ``login.js`` to upstream's single "full name" field,
	which posts ``full_name`` to an API that requires ``first_name``/``last_name`` —
	``sign_up`` then raises ``TypeError`` on every signup. This guard fails if the API
	contract or the frontend wiring regresses to the single-field form.
	"""

	def test_sign_up_api_requires_first_and_last_name(self):
		import inspect

		from frappe.core.doctype.user.user import sign_up

		params = inspect.signature(sign_up).parameters
		self.assertIn(
			"first_name",
			params,
			"@dokos: sign_up() must accept 'first_name' — the dokos signup posts separate "
			"first/last name. Reverting to a single 'full_name' breaks signup with TypeError.",
		)
		self.assertIn(
			"last_name",
			params,
			"@dokos: sign_up() must accept 'last_name' — the dokos signup posts separate "
			"first/last name. Reverting to a single 'full_name' breaks signup with TypeError.",
		)
		self.assertNotIn(
			"full_name",
			params,
			"@dokos: sign_up() must not take a single 'full_name' — the fork splits the name "
			"into first_name/last_name.",
		)

	def test_signup_template_uses_first_and_last_name_fields(self):
		html = (Path(frappe.get_app_path("frappe")) / "templates/signup.html").read_text(encoding="utf-8")
		self.assertIn(
			'id="signup_firstname"',
			html,
			"@dokos: signup.html must keep the separate first-name field (id=signup_firstname); "
			"a single full-name field posts the wrong args to sign_up().",
		)
		self.assertIn(
			'id="signup_lastname"',
			html,
			"@dokos: signup.html must keep the separate last-name field (id=signup_lastname); "
			"a single full-name field posts the wrong args to sign_up().",
		)
		self.assertNotIn(
			'id="signup_fullname"',
			html,
			"@dokos: signup.html must not regress to a single full-name field.",
		)

	def test_login_js_posts_first_and_last_name(self):
		js = (Path(frappe.get_app_path("frappe")) / "templates/includes/login/login.js").read_text(
			encoding="utf-8"
		)
		self.assertIn(
			"args.first_name",
			js,
			"@dokos: login.js must post 'first_name' to sign_up() (#signup_firstname).",
		)
		self.assertIn(
			"args.last_name",
			js,
			"@dokos: login.js must post 'last_name' to sign_up() (#signup_lastname).",
		)
		self.assertNotIn(
			"args.full_name",
			js,
			"@dokos: login.js must not post a single 'full_name' — sign_up() requires "
			"first_name/last_name and will raise TypeError.",
		)


class TestDokosUpdatePasswordExpiredLink(FrappeTestCase):
	"""@dokos: the expired reset-link 410 payload carries indicator + primary_action.

	``_get_user_for_update_password`` (origins 04f1ccd9fe, f4d96a9a76 — both dokos) returns
	an object with ``message``, ``indicator`` ("red") and ``primary_action`` ("Send me a
	new link") when the reset link has expired; ``update_password`` returns it verbatim with
	HTTP 410. The redesign ports #39997 and #40931 both rewrote ``www/update-password.html``'s
	410 handler to treat ``responseJSON.message`` as a plain string, dropping the ``// @dokos``
	lines — the message renders as ``[object Object]`` and the expired-link action is lost.
	This guard fails if the backend payload shape or the frontend handling regresses.
	"""

	def _make_expired_reset_user(self):
		from frappe.utils import add_to_date, now_datetime
		from frappe.utils.data import sha256_hash

		email = "dokos_expired_reset@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Expired",
					"last_name": "Reset",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)

		# Set a reset key (hashed the way the backend looks it up), then backdate it past
		# the expiry window so _get_user_for_update_password treats the link as expired.
		key = frappe.generate_hash()
		frappe.db.set_value(
			"User",
			email,
			{
				"reset_password_key": sha256_hash(key),
				"last_reset_password_key_generated_on": add_to_date(now_datetime(), seconds=-3600),
			},
		)
		return key

	def test_expired_link_payload_has_indicator_and_action(self):
		from unittest.mock import patch

		from frappe.core.doctype.user.user import _get_user_for_update_password

		key = self._make_expired_reset_user()
		# Force a 1-second expiry window regardless of System Settings caching in the runner
		# (the link was backdated an hour, so it is unambiguously expired), while delegating
		# every other setting — get_system_settings also backs now_datetime()'s timezone read.
		real_get_system_settings = frappe.get_system_settings

		def fake_get_system_settings(key):
			if key == "reset_password_link_expiry_duration":
				return 1
			return real_get_system_settings(key)

		with patch("frappe.get_system_settings", side_effect=fake_get_system_settings):
			result = _get_user_for_update_password(key, None)

		self.assertTrue(
			result.get("message"),
			"@dokos: an expired reset link must return a message (drives the 410 response).",
		)
		self.assertEqual(
			result.get("indicator"),
			"red",
			"@dokos: an expired reset link must carry indicator='red' in the 410 payload "
			"(www/update-password.html reads message.indicator).",
		)
		self.assertTrue(
			result.get("primary_action"),
			"@dokos: an expired reset link must carry a primary_action ('Send me a new link') "
			"in the 410 payload (www/update-password.html reads message.primary_action).",
		)

	def test_update_password_template_reads_object_payload(self):
		html = (Path(frappe.get_app_path("frappe")) / "www/update-password.html").read_text(encoding="utf-8")
		# The redesign (#40931) replaced msgprint with es-alert banners, so ``indicator`` is now
		# carried by the error banner's own data-theme="red" rather than read off the payload.
		# The object contract itself — .message for the text, .primary_action for the
		# "Send me a new link" affordance — must still be honoured.
		for needle in ("message.message", "message.primary_action"):
			self.assertIn(
				needle,
				html,
				f"@dokos: update-password.html's 410 handler must read '{needle}' — the dokos "
				"payload is an object {message, indicator, primary_action}, not a plain string.",
			)
		self.assertNotIn(
			"show_error_banner(responseJSON.message)",
			html,
			"@dokos: the 410 handler must not pass responseJSON.message straight to a text "
			"setter — it is an object and would render as '[object Object]', losing the "
			"'Send me a new link' action.",
		)
