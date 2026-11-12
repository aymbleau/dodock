# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: The MIT License

from unittest.mock import Mock

import frappe
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe.email.smtp import SMTPServer
from frappe.tests import IntegrationTestCase


class TestSMTP(IntegrationTestCase):
	def test_discard_session_closes_and_clears_active_session(self):
		server = SMTPServer(server="smtp.example.com")
		fake_session = Mock()
		server._session = fake_session

		server.discard_session()

		fake_session.close.assert_called_once()
		self.assertIsNone(server._session)

	def test_discard_session_suppresses_close_errors(self):
		server = SMTPServer(server="smtp.example.com")
		fake_session = Mock()
		fake_session.close.side_effect = OSError("already disconnected")
		server._session = fake_session

		server.discard_session()  # must not raise

		self.assertIsNone(server._session)

	def test_discard_session_is_noop_without_active_session(self):
		server = SMTPServer(server="smtp.example.com")
		server._session = None

		server.discard_session()  # must not raise

		self.assertIsNone(server._session)

	def test_smtp_ssl_session(self):
		for port in [None, 0, 465, "465"]:
			make_server(port, 1, 0)

	def test_smtp_tls_session(self):
		for port in [None, 0, 587, "587"]:
			make_server(port, 0, 1)

	# @dokos
	def test_secure_session_skips_starttls_on_ssl(self):
		conn = Mock()
		SMTPServer(server="smtp.example.com", use_ssl=1, use_tls=1).secure_session(conn)
		conn.starttls.assert_not_called()

		SMTPServer(server="smtp.example.com", use_ssl=0, use_tls=1).secure_session(conn)
		conn.starttls.assert_called_once()

	# @dokos
	def test_account_details_from_site_config(self):
		conf = {
			"mail_server": "smtp.example.com",
			"mail_login": "user@example.com",
			"use_ssl": 1,
			"auth_method": "OAuth",
		}
		with self.patch_conf(conf):
			details = EmailAccount.get_account_details_from_site_config()
		self.assertFalse(details["use_tls"])
		self.assertEqual(details["use_ssl_for_outgoing"], 1)
		self.assertEqual(details["auth_method"], "OAuth")
		self.assertEqual(details["login_id"], "user@example.com")

		with self.patch_conf({**conf, "use_ssl": 0, "use_tls": 1, "auth_method": None}):
			details = EmailAccount.get_account_details_from_site_config()
		self.assertEqual(details["use_tls"], 1)
		self.assertEqual(details["auth_method"], "Basic")

	def patch_conf(self, values):  # @dokos
		from unittest.mock import patch

		conf = frappe._dict(frappe.conf)
		conf.update(values)
		return patch.object(frappe.local, "conf", conf)

	def test_get_email_account(self):
		existing_email_accounts = frappe.get_all(
			"Email Account",
			fields=["name", "enable_outgoing", "default_outgoing", "append_to", "use_imap"],
		)
		unset_details = {"enable_outgoing": 0, "default_outgoing": 0, "append_to": None, "use_imap": 0}
		for email_account in existing_email_accounts:
			frappe.db.set_value("Email Account", email_account["name"], unset_details)

		# remove mail_server config so that test@example.com is not created
		mail_server = frappe.conf.get("mail_server")
		if "mail_server" in frappe.conf:
			del frappe.conf["mail_server"]

		frappe.local.outgoing_email_account = {}

		frappe.local.outgoing_email_account = {}
		# lowest preference given to email account with default incoming enabled
		create_email_account(
			email_id="default_outgoing_enabled@gmail.com",
			password="******",  # @dokos
			enable_outgoing=1,
			default_outgoing=1,
		)
		self.assertEqual(EmailAccount.find_outgoing().email_id, "default_outgoing_enabled@gmail.com")

		frappe.local.outgoing_email_account = {}
		# highest preference given to email account with append_to matching
		create_email_account(
			email_id="append_to@gmail.com",
			password="*******",  # @dokos
			enable_outgoing=1,
			default_outgoing=1,
			append_to="ToDo",
		)
		self.assertEqual(EmailAccount.find_outgoing(match_by_doctype="ToDo").email_id, "append_to@gmail.com")

		# add back the mail_server
		frappe.conf["mail_server"] = mail_server
		for email_account in existing_email_accounts:
			set_details = {
				"enable_outgoing": email_account["enable_outgoing"],
				"default_outgoing": email_account["default_outgoing"],
				"append_to": email_account["append_to"],
			}
			frappe.db.set_value("Email Account", email_account["name"], set_details)

	def test_cached_default_does_not_shadow_specific_outgoing_account(self):
		create_email_account(
			email_id="notifications@example.com", password="password", enable_outgoing=1, default_outgoing=1
		)
		create_email_account(
			email_id="support@example.com", password="password", enable_outgoing=1, append_to="ToDo"
		)
		frappe.local.outgoing_email_account = {}

		self.assertEqual(EmailAccount.find_outgoing().email_id, "notifications@example.com")
		self.assertEqual(
			EmailAccount.find_outgoing(match_by_email="support@example.com").email_id, "support@example.com"
		)
		self.assertEqual(EmailAccount.find_outgoing(match_by_doctype="ToDo").email_id, "support@example.com")
		self.assertEqual(EmailAccount.find_outgoing("support@example.com").email_id, "support@example.com")


def create_email_account(email_id, password, enable_outgoing, default_outgoing=0, append_to=None):
	email_dict = {
		"email_id": email_id,
		"password": password,
		"enable_outgoing": enable_outgoing,
		"default_outgoing": default_outgoing,
		"enable_incoming": 1,
		"append_to": append_to,
		# "is_dummy_password": 1, @dokos
		"smtp_server": "127.0.0.1",
		"use_imap": 0,
	}

	email_account = frappe.new_doc("Email Account")
	email_account.update(email_dict)
	email_account.save()


def make_server(port, ssl, tls):
	server = SMTPServer(server="smtp.gmail.com", port=port, use_ssl=ssl, use_tls=tls)

	server.session
