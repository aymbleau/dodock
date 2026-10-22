# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.email.queue import MAILING_LIST_PREFERENCE_TOKEN_TTL
from frappe.tests import IntegrationTestCase
from frappe.utils.verified_command import get_signed_params


# @dokos
class TestMailingListPreferenceLinks(IntegrationTestCase):
	# @dokos
	def test_shared_preference_link_requires_read_permission_and_marketing_list(self):
		from frappe.email.queue import get_mailing_list_preference_url

		email_group = make_email_group(f"Preference Link {frappe.generate_hash(length=8)}")
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"preference.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Preference Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name), patch("frappe.email.queue.get_url", side_effect=lambda url: url):
			url = get_mailing_list_preference_url(email_group.name)
			self.assertIn("action=request", url)
			self.assertNotIn("email=", url)

			email_group.email_group_type = "Service"
			email_group.save()
			with self.assertRaises(frappe.ValidationError):
				get_mailing_list_preference_url(email_group.name)

		with self.set_user("Guest"), self.assertRaises(frappe.PermissionError):
			get_mailing_list_preference_url(email_group.name)

	# @dokos
	def test_opening_shared_preference_link_does_not_change_membership(self):
		from frappe.email.queue import unsubscribe

		email_group = make_email_group(f"Shared Preference Link {frappe.generate_hash(length=8)}")
		unsubscribe_count = frappe.db.count("Email Group Unsubscribe")
		params = {"doctype": "Email Group", "name": email_group.name, "action": "request"}
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		frappe.local.form_dict = frappe._dict(params)
		frappe.local.request = frappe._dict(method="GET", query_string=get_signed_params(params).encode())
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		with (
			self.set_user("Guest"),
			patch("frappe.email.queue.get_url", side_effect=lambda url: url),
			patch("frappe.respond_as_web_page") as respond,
		):
			frappe.local.form_dict = frappe._dict(params)
			unsubscribe("Email Group", email_group.name)

		self.assertTrue(respond.called)
		self.assertEqual(frappe.db.count("Email Group Unsubscribe"), unsubscribe_count)

	# @dokos
	def test_verified_preference_is_bound_to_address_and_consumed_once(self):
		from frappe.email.queue import unsubscribe

		email_group = make_email_group(f"Verified Preference {frappe.generate_hash(length=8)}")
		email = f"verified.preference.{frappe.generate_hash(length=8)}@example.com"
		token = frappe.generate_hash(length=32)
		cache_key = frappe.cache.make_key(f"mailing-list-preference-token:{token}")
		frappe.cache.set(
			name=cache_key,
			value=frappe.as_json({"email": email, "email_group": email_group.name}),
			ex=MAILING_LIST_PREFERENCE_TOKEN_TTL,
		)
		params = {
			"doctype": "Email Group",
			"name": email_group.name,
			"action": "verify",
			"token": token,
		}
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		frappe.local.form_dict = frappe._dict({**params, "choice": "list", "intent": "confirm"})
		frappe.local.request = frappe._dict(method="POST", query_string=get_signed_params(params).encode())
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		self.assertEqual(frappe.safe_decode(frappe.request.query_string), get_signed_params(params))
		from frappe.email.queue import get_mailing_list_verification

		self.assertEqual(
			get_mailing_list_verification(token), {"email": email, "email_group": email_group.name}
		)
		with (
			self.set_user("Guest"),
			patch.object(frappe.db, "commit"),
			patch("frappe.respond_as_web_page") as respond,
		):
			frappe.local.form_dict = frappe._dict({**params, "choice": "list", "intent": "confirm"})
			self.assertEqual(frappe.form_dict.get("action"), "verify")
			self.assertEqual(frappe.form_dict.get("token"), token)
			self.assertEqual(frappe.form_dict.get("choice"), "list")
			self.assertEqual(frappe.form_dict.get("intent"), "confirm")
			unsubscribe("Email Group", email_group.name)
			self.assertEqual(respond.call_args.args[0], "Preferences updated")
			self.assertTrue(
				frappe.db.exists(
					"Email Group Unsubscribe",
					{
						"canonical_email": email,
						"scope": "List",
						"email_group": email_group.name,
					},
				)
			)
			unsubscribe("Email Group", email_group.name)

		self.assertIsNone(frappe.cache.get(cache_key))
