# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Sign up / Update password (authentication flows).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path

import frappe
from frappe.tests import UnitTestCase
from frappe.tests.utils import FrappeTestCase


class TestDokosOAuthHeaderAuth(UnitTestCase):
	"""@dokos: OAuth client credentials work on all API routes and retain IP checks."""

	def test_oauth_basic_auth_routes(self):
		from unittest.mock import patch

		from frappe.auth import _is_oauth_client_auth

		for path in (
			"/api/method/frappe.integrations.oauth2.get_token",
			"/api/v1/method/frappe.integrations.oauth2.get_token",
			"/api/v2/method/frappe.integrations.oauth2.introspect_token",
		):
			with (
				self.subTest(path=path),
				patch.object(frappe.local, "request", frappe._dict(path=path), create=True),
				patch.object(frappe.local, "form_dict", frappe._dict(), create=True),
			):
				self.assertTrue(_is_oauth_client_auth(["Basic", "credentials"]))

	def test_guest_request_without_authorization(self):
		from unittest.mock import patch

		from frappe.auth import validate_auth

		with (
			patch("frappe.auth.validate_auth_via_hooks"),
			patch.object(frappe, "get_request_header", return_value=""),
			patch.object(frappe.local, "session", frappe._dict(user="Guest")),
			patch.object(frappe.local, "request", frappe._dict(path="/api/method/example"), create=True),
		):
			validate_auth()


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


class TestDokosWebsiteSettingsCustomSignup(FrappeTestCase):
	"""@dokos: Website Settings keeps the "Custom signup form" (custom_signup) field.

	dokos lets a site swap the built-in signup flow for its own Web Form for DocType User
	via ``Website Settings.custom_signup`` (a Link to Web Form). ``WebsiteSettings.
	validate_custom_signup()`` (website_settings.py), ``www/login.py`` (reads it to build the
	login page's signup link) and ``templates/includes/login/login.js`` all still consume the
	field — only the DocType JSON declares it, and DocType JSON carries no ``@dokos`` marker.

	The signup-hardening port (frappe#38339, "harden public signup against enumeration and
	abuse") added ``max_signups_per_minute`` to Website Settings by replacing the fork's
	``custom_signup`` field_order entry and field definition outright (Mode A: no marker to
	grep, and every consumer stayed in place) — ``self.custom_signup`` in
	``validate_custom_signup()`` and ``frappe.db.get_single_value("Website Settings",
	"custom_signup")`` in ``www/login.py`` would both silently read a column that no longer
	exists on a migrated site, so the custom-signup-form redirect breaks silently instead of
	erroring. Restored alongside the new field; both must coexist.
	"""

	@staticmethod
	def _website_settings_meta():
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/website_settings/website_settings.json"
		return json.loads(path.read_text(encoding="utf-8"))

	def test_custom_signup_in_field_order(self):
		meta = self._website_settings_meta()
		self.assertIn(
			"custom_signup",
			meta["field_order"],
			"@dokos: 'custom_signup' must stay in Website Settings field_order — dropping it "
			"silently breaks the custom-signup-form redirect that www/login.py and "
			"validate_custom_signup() still read.",
		)

	def test_custom_signup_field_definition_present(self):
		meta = self._website_settings_meta()
		field = next((f for f in meta["fields"] if f.get("fieldname") == "custom_signup"), None)
		self.assertIsNotNone(
			field,
			"@dokos: Website Settings must declare the 'custom_signup' field (a Link to Web Form).",
		)
		self.assertEqual(
			field.get("fieldtype"),
			"Link",
			"@dokos: 'custom_signup' must stay a Link field.",
		)
		self.assertEqual(
			field.get("options"),
			"Web Form",
			"@dokos: 'custom_signup' must stay linked to the Web Form doctype.",
		)

	def test_validate_custom_signup_still_wired(self):
		from frappe.website.doctype.website_settings.website_settings import WebsiteSettings

		self.assertTrue(
			hasattr(WebsiteSettings, "validate_custom_signup"),
			"@dokos: WebsiteSettings.validate_custom_signup() must stay defined — it is the "
			"only place that checks the linked Web Form is for the User doctype.",
		)


class TestDokosRevokeApiKeys(FrappeTestCase):
	"""@dokos: ``revoke_keys`` removes a user's API key *and* secret (origin 9abec25d3d).

	Upstream can only regenerate keys; the fork adds a System Manager-only endpoint that
	disables token authentication. Its only test lived in ``core/doctype/user/test_user.py``,
	and the port of #42581 (bulk role actions) resolved its conflict there by replacing the
	``# @dokos`` ``test_revoke_keys`` with upstream's tests. This guard keeps the behaviour
	covered outside a file that upstream ports keep rewriting.
	"""

	user = "test@example.com"

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_revoke_keys_disables_token_auth(self):
		from frappe.auth import validate_api_key_secret
		from frappe.core.doctype.user.user import generate_keys, revoke_keys
		from frappe.utils.password import get_decrypted_password

		old_secret = generate_keys(self.user)["api_secret"]
		old_key = frappe.db.get_value("User", self.user, "api_key")

		revoke_keys(self.user)

		self.assertFalse(
			frappe.db.get_value("User", self.user, "api_key"),
			"@dokos: revoke_keys() must clear the user's api_key.",
		)
		self.assertIsNone(
			get_decrypted_password("User", self.user, "api_secret", raise_exception=False),
			"@dokos: revoke_keys() must delete the stored api_secret, not only the key.",
		)
		self.assertRaises(frappe.AuthenticationError, validate_api_key_secret, old_key, old_secret)

	def test_revoke_keys_rejects_unprivileged_user(self):
		# Without System Manager or write access on User. A non-System Manager that has write
		# access is stopped only by only_for(), and this test does not cover that case.
		from frappe.core.doctype.user.user import revoke_keys

		frappe.set_user("test2@example.com")
		self.assertRaises(frappe.PermissionError, revoke_keys, self.user)


class TestDokosPasswordChangedNotification(FrappeTestCase):
	"""A password set by someone else notifies the user (upstream #44525, already in develop).

	``User.set_new_password`` sends an Alert "Your password was changed by {0}" when the session
	user is not the user. The port of #44396 resolved its conflict with -Xtheirs, which deleted
	the whole block and left no test to fail. This guard keeps it covered outside
	``user.py``, the file the upstream ports keep rewriting.
	"""

	user = "test@example.com"

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_password_set_by_another_user_notifies_the_user(self):
		frappe.db.delete("Notification Log", {"for_user": self.user, "document_type": "User"})

		user = frappe.get_doc("User", self.user)
		user.new_password = "Eastern_43A1W"
		user.save(ignore_permissions=True)

		self.assertTrue(
			frappe.db.exists(
				"Notification Log",
				{
					"for_user": self.user,
					"document_type": "User",
					"document_name": self.user,
					"type": "Alert",
				},
			),
			"set_new_password() must notify the user when someone else changes the password.",
		)


class TestDokosOtpIssuerDefault(FrappeTestCase):
	"""@dokos: System Settings ``otp_issuer_name`` defaults to "Dokos" (origin 1e5807b16ee).

	It is the account label users see in their authenticator app. The JSON carries no
	marker, and the port of #44725 (OTP App setup on the login screen) resolved its System
	Settings conflict with -Xtheirs, which put back upstream's "Frappe Framework".
	"""

	def test_otp_issuer_name_defaults_to_dokos(self):
		path = Path(frappe.get_app_path("frappe")) / "core/doctype/system_settings/system_settings.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		field = next(f for f in meta["fields"] if f.get("fieldname") == "otp_issuer_name")
		self.assertEqual(field.get("default"), "Dokos")


class TestDokosOtpQrCodeCleanupHomeFolder(FrappeTestCase):
	"""@dokos: the OTP QR code cleanup patch finds the home folder by ``is_home_folder``.

	Old QR code images contain the OTP secret. dokos does not assume the home folder is
	named "Home" (origin 14845649d7a): it can carry a translated name. The port of #44725
	added ``patches/v17_0/delete_otp_qr_code_images`` with a hardcoded "Home/Barcodes", which
	leaves the images on those sites.
	"""

	def tearDown(self):
		frappe.db.rollback()

	def _insert(self, **fields):
		doc = frappe.get_doc({"doctype": "File", **fields})
		doc.db_insert()
		return doc

	def test_patch_deletes_qr_codes_under_a_renamed_home_folder(self):
		from frappe.patches.v17_0 import delete_otp_qr_code_images

		frappe.db.set_value("File", {"is_home_folder": 1}, "is_home_folder", 0)
		self._insert(name="Accueil", file_name="Accueil", is_folder=1, is_home_folder=1)
		self._insert(name="Accueil/Barcodes", file_name="Barcodes", is_folder=1, folder="Accueil")
		qr_code = self._insert(
			name=frappe.generate_hash(),
			file_name=frappe.generate_hash(length=20) + ".png",
			folder="Accueil/Barcodes",
			attached_to_doctype="User",
			attached_to_name="test@example.com",
		)

		delete_otp_qr_code_images.execute()

		self.assertFalse(frappe.db.exists("File", qr_code.name))


class TestDokosDodockSocialLoginProvider(UnitTestCase):
	"""@dokos: `login_via_frappe` signs in with the Social Login Key named "dodock".

	The fork renamed the Frappe provider to Dodock (origin 4a243ef59bc), so its Social Login Key
	is "dodock". The social-login-cancel port #48298 (MR !13582) resolved oauth2_logins.py to
	upstream's `login_via_oauth2("frappe", ...)`, which looks up a key that does not exist.
	"""

	def test_login_via_frappe_uses_the_dodock_key(self):
		from unittest.mock import patch

		from frappe.integrations import oauth2_logins

		with patch.object(oauth2_logins, "login_via_oauth2") as login:
			oauth2_logins.login_via_frappe("code", "state")
		self.assertEqual(login.call_args.args[0], "dodock")
