# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE

from typing import cast
from unittest.mock import Mock, patch

import frappe
from frappe.integrations.doctype.incoming_webhook_url.incoming_webhook_url import (
	SERVICE_CLASSES,
	IncomingWebhookURL,
	get_service_class,
)
from frappe.tests import UnitTestCase
from frappe.tests.classes.context_managers import set_user

TEST_SITE = "https://frappe.example.com"
MOCK_APP_NAME = "Test App"
MOCK_APP_LOGO = "/assets/frappe/images/test-logo.png"

TRUNCATION_LIMIT = 2000
SERVICE_TIMEOUT = 10

REFERENCE_DOCTYPE = "User"
REFERENCE_NAME = "Administrator"

SERVICE_URLS = {
	"Google Chat": "https://chat.googleapis.com/v1/spaces/...",
	"Mattermost": "https://mattermost.com/hooks/...",
	"Rocket.Chat": "https://rocket.chat/hooks/...",
	"Slack": "https://hooks.slack.com/services/T00000000/B00000000/XXXXXXXX",
	"Discord": "https://discord.com/api/webhooks/...",
	"Ntfy": "https://example.ntfy.sh/...",
	"Raven": "https://raven.example.com/api/webhooks/...",
}


def _mock_get_url(uri=""):
	if not uri:
		return TEST_SITE
	if uri.startswith("/"):
		return f"{TEST_SITE}{uri}"
	return f"{TEST_SITE}/{uri}"


def _mock_website_settings(key):
	if key == "app_name":
		return MOCK_APP_NAME
	if key == "app_logo":
		return MOCK_APP_LOGO
	return None


def _make_webhook_doc(service, add_document_link=1):
	params: IncomingWebhookURL = frappe.new_doc("Incoming Webhook URL")  # type: ignore
	params.webhook_url = SERVICE_URLS[service]
	params.add_document_link = add_document_link
	params.service = service
	return params


EXPECTED_PAYLOADS = {
	"Slack": {
		"text": "Test",
		"attachments": [
			{
				"fallback": f"See the document at {TEST_SITE}/desk/user/{REFERENCE_NAME}",
				"actions": [
					{
						"type": "button",
						"text": "Go to the document",
						"url": f"{TEST_SITE}/desk/user/{REFERENCE_NAME}",
						"style": "primary",
					}
				],
			}
		],
	},
	"Rocket.Chat": {
		"text": "Test",
		"attachments": [{"title": "Document link", "title_link": f"{TEST_SITE}/desk/user/{REFERENCE_NAME}"}],
	},
	"Google Chat": {"text": f"Test\n<{TEST_SITE}/desk/user/{REFERENCE_NAME}|Document link>"},
	"Mattermost": {"text": f"Test\n<{TEST_SITE}/desk/user/{REFERENCE_NAME}|Document link>"},
	"Discord": {
		"content": "Test",
		"username": MOCK_APP_NAME,
		"avatar_url": _mock_get_url(MOCK_APP_LOGO),
		"embeds": [{"title": "Document link", "url": f"{TEST_SITE}/desk/user/{REFERENCE_NAME}"}],
	},
	"Ntfy": {"message": "Test", "headers": {"Click": f"{TEST_SITE}/desk/user/{REFERENCE_NAME}"}},
	"Raven": {
		"content": "Test",
		"username": MOCK_APP_NAME,
		"avatar_url": _mock_get_url(MOCK_APP_LOGO),
		"embeds": [{"title": "Document link", "url": f"{TEST_SITE}/desk/user/{REFERENCE_NAME}"}],
	},
}


class UnitTestIncomingWebhookUrl(UnitTestCase):
	def setUp(self):
		super().setUp()
		self.enterContext(patch.object(frappe.local, "lang", "en", create=True))
		self.enterContext(patch("frappe.utils.data.get_url", _mock_get_url))
		self.enterContext(
			patch(
				"frappe.integrations.doctype.incoming_webhook_url.incoming_webhook_url.get_url",
				_mock_get_url,
			)
		)
		self.enterContext(patch("frappe.get_website_settings", _mock_website_settings))

	def test_get_service_class(self):
		service_field = frappe.get_meta("Incoming Webhook URL").get_field("service")
		assert service_field is not None
		services = service_field.options.split("\n")
		self.assertEqual(set(SERVICE_CLASSES), set(services))
		self.assertEqual(set(SERVICE_URLS), set(services))
		for service in services:
			with self.subTest(service=service):
				self.assertEqual(get_service_class(service), SERVICE_CLASSES[service])

	def test_get_service_class_unknown(self):
		with self.assertRaises(KeyError):
			get_service_class("Some New Service")

	def test_send(self):
		for service, expected in EXPECTED_PAYLOADS.items():
			with self.subTest(service=service):
				params = _make_webhook_doc(service)

				with patch("requests.post") as mock_post:
					mock_response = Mock()
					mock_response.ok = True
					mock_response.status_code = 200
					mock_post.return_value = mock_response
					self.assertEqual(params.send("Test", REFERENCE_DOCTYPE, REFERENCE_NAME), "success")

				if service == "Ntfy":
					mock_post.assert_called_once_with(
						SERVICE_URLS[service],
						data=expected["message"],
						headers=expected["headers"],
						timeout=SERVICE_TIMEOUT,
					)
				else:
					mock_post.assert_called_once_with(
						SERVICE_URLS[service],
						json=expected,
						timeout=SERVICE_TIMEOUT,
					)

	def test_send_without_document_link(self):
		for service in SERVICE_URLS:
			with self.subTest(service=service), patch("requests.post") as mock_post:
				mock_post.return_value.ok = True
				params = _make_webhook_doc(service, add_document_link=0)
				params.send("Test", REFERENCE_DOCTYPE, REFERENCE_NAME)

				expected = (
					{"content": "Test", "username": MOCK_APP_NAME, "avatar_url": _mock_get_url(MOCK_APP_LOGO)}
					if service in ("Discord", "Raven")
					else {"text": "Test"}
				)
				if service == "Ntfy":
					mock_post.assert_called_once_with(
						SERVICE_URLS[service],
						data="Test",
						headers={},
						timeout=SERVICE_TIMEOUT,
					)
				else:
					mock_post.assert_called_once_with(
						SERVICE_URLS[service], json=expected, timeout=SERVICE_TIMEOUT
					)

	def test_send_error(self):
		params = _make_webhook_doc("Slack")

		with patch("requests.post") as mock_post, patch.object(frappe, "log_error") as mock_log_error:
			mock_response = Mock()
			mock_response.ok = False
			mock_response.status_code = 404
			mock_response.text = "Not Found"
			mock_post.return_value = mock_response

			with self.assertRaises(frappe.exceptions.ValidationError) as ctx:
				params.send("Test", REFERENCE_DOCTYPE, REFERENCE_NAME)

			self.assertEqual(str(ctx.exception), "404: Channel not found")
			mock_log_error.assert_not_called()

	def test_send_unlisted_error(self):
		params = _make_webhook_doc("Google Chat")
		with (
			patch("requests.post", return_value=Mock(ok=False, status_code=502, text="Bad Gateway")),
			patch.object(frappe, "log_error") as mock_log_error,
			self.assertRaises(frappe.ValidationError) as ctx,
		):
			params.send("Test", REFERENCE_DOCTYPE, REFERENCE_NAME)
		self.assertEqual(str(ctx.exception), "502: Bad Gateway")
		mock_log_error.assert_not_called()

	def test_ntfy_send_error(self):
		params = _make_webhook_doc("Ntfy")
		with (
			patch("requests.post", return_value=Mock(ok=False, status_code=401, text="Unauthorized")),
			self.assertRaises(frappe.ValidationError) as ctx,
		):
			params.send("Test", REFERENCE_DOCTYPE, REFERENCE_NAME)
		self.assertEqual(str(ctx.exception), "401: Unauthorized")

	def test_send_test_message_reports_failure(self):
		params = _make_webhook_doc("Slack")
		with (
			patch("requests.post", return_value=Mock(ok=False, status_code=404, text="Not Found")),
			patch.object(frappe, "log_error"),
			self.assertRaises(frappe.ValidationError) as ctx,
		):
			params.send_test_message("Test", REFERENCE_DOCTYPE, REFERENCE_NAME)
		self.assertEqual(str(ctx.exception), "404: Channel not found")

	def test_send_as_regular_user(self):
		frappe.db.savepoint("test_webhook_regular_user")
		previous_user = frappe.session.user
		assert previous_user
		try:
			params = _make_webhook_doc("Slack")
			params.webhook_name = f"Webhook {frappe.generate_hash(length=8)}"
			params.insert()
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": f"webhook-{frappe.generate_hash(length=8)}@example.com",
					"first_name": "Webhook Test",
					"send_welcome_email": 0,
				}
			).insert()
			assert user.name and params.name
			frappe.set_user(user.name)
			self.assertFalse(frappe.has_permission("Incoming Webhook URL", "read"))
			with self.assertRaises(frappe.PermissionError):
				params.send_test_message("Test", REFERENCE_DOCTYPE, REFERENCE_NAME)
			with (
				patch("requests.post", return_value=Mock(ok=False, status_code=502, text="Bad Gateway")),
				patch.object(frappe, "log_error") as mock_log_error,
				self.assertRaises(frappe.ValidationError),
			):
				cast(IncomingWebhookURL, frappe.get_doc("Incoming Webhook URL", params.name)).send(
					"Test", REFERENCE_DOCTYPE, REFERENCE_NAME
				)
			mock_log_error.assert_not_called()

			self.assert_notification_logs_failed_webhook(user, params)
		finally:
			frappe.set_user(previous_user)
			frappe.db.rollback(save_point="test_webhook_regular_user")

	def assert_notification_logs_failed_webhook(self, user, params):
		from frappe.email.doctype.notification.notification import Notification

		notification = cast(Notification, frappe.new_doc("Notification"))
		notification.channel = "External Collaboration Tool"
		notification.incoming_webhook_url = params.name
		notification.send_system_notification = 1
		with (
			set_user("Guest"),
			patch.object(notification, "get_email_template_content", return_value=None),
			patch.object(notification, "render", return_value="Test"),
			patch.object(notification, "log_error") as mock_notification_log,
			patch.object(notification, "create_system_notification") as mock_system_notification,
			patch.object(frappe, "log_error") as mock_log_error,
			patch(
				"requests.post", return_value=Mock(ok=False, status_code=502, text="Bad Gateway")
			) as mock_post,
		):
			self.assertEqual(frappe.session.user, "Guest")
			notification.send_notification_by_channel(user, {})
		mock_post.assert_called_once()
		mock_log_error.assert_not_called()
		mock_notification_log.assert_called_once_with("Failed to send Notification")
		mock_system_notification.assert_called_once_with(user, {}, None)

	def test_discord_truncation(self):
		params = _make_webhook_doc("Discord")
		long_message = "x" * (TRUNCATION_LIMIT + 1)

		with patch("requests.post") as mock_post, patch.object(frappe, "log_error") as mock_log_error:
			mock_response = Mock()
			mock_response.ok = True
			mock_response.status_code = 200
			mock_post.return_value = mock_response

			params.send(long_message, REFERENCE_DOCTYPE, REFERENCE_NAME)

		body = mock_post.call_args.kwargs["json"]
		self.assertEqual(len(body["content"]), TRUNCATION_LIMIT)
		self.assertEqual(body["content"], long_message[: TRUNCATION_LIMIT - 3] + "...")
		self.assertEqual(mock_log_error.call_count, 1)
		_, title = mock_log_error.call_args.args
		self.assertIn("truncated", title)

	def test_validate_valid_url(self):
		params = _make_webhook_doc("Slack")
		params.webhook_url = "https://hooks.slack.com/services/T00000000/B00000000/XXXXXXXX"
		params.validate()

	def test_validate_invalid_url(self):
		params = _make_webhook_doc("Slack")
		for url in ("not a url", "ftp://example.com/hook", "https://"):
			with self.subTest(url=url):
				params.webhook_url = url
				with self.assertRaises(frappe.ValidationError):
					params.validate()
