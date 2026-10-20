# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE

from unittest.mock import MagicMock, patch

import frappe
from frappe.integrations.doctype.incoming_webhook_url.incoming_webhook_url import (
	DiscordParameters,
	GoogleChatParameters,
	IncomingWebhookURL,
	MattermostParameters,
	RocketChatParameters,
	SlackParameters,
)
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils.data import get_url


class UnitTestIncomingWebhookUrl(UnitTestCase):
	def test_get_data(self):
		params: IncomingWebhookURL = frappe.new_doc("Incoming Webhook URL")  # type: ignore
		args = {
			"params": params,
			"message": "Test",
			"reference_doctype": "User",
			"reference_name": "Administrator",
		}

		TEST_SITE = get_url("")

		self.assertDictEqual(
			SlackParameters(**args).get_data(),
			{
				"attachments": [
					{
						"actions": [
							{
								"style": "primary",
								"text": "Go to the document",
								"type": "button",
								"url": f"{TEST_SITE}/desk/user/Administrator",
							}
						],
						"fallback": f"See the document at {TEST_SITE}/desk/user/Administrator",
					}
				],
				"text": "Test",
			},
		)

		self.assertDictEqual(
			RocketChatParameters(**args).get_data(),
			{
				"attachments": [
					{
						"title": "Document link",
						"title_link": f"{TEST_SITE}/desk/user/Administrator",
					}
				],
				"text": "Test",
			},
		)

		self.assertDictEqual(
			GoogleChatParameters(**args).get_data(),
			{"text": f"Test\n<{TEST_SITE}/desk/user/Administrator|Document link>"},
		)

		self.assertDictEqual(
			MattermostParameters(**args).get_data(),
			{"text": f"Test\n<{TEST_SITE}/desk/user/Administrator|Document link>"},
		)

		self.assertDictEqual(
			DiscordParameters(**args).get_data(),
			{
				"avatar_url": f"{TEST_SITE}/assets/frappe/images/dokos-logo-round.png",
				"content": "Test",
				"embeds": [{"title": "Document link", "url": f"{TEST_SITE}/desk/user/Administrator"}],
				"username": "Dodock",
			},
		)


class TestIncomingWebhookURL(IntegrationTestCase):
	def test_send_logs_unmapped_http_error(self):
		webhook = frappe.new_doc("Incoming Webhook URL")
		webhook.update({"service": "Slack", "webhook_url": "https://example.com/hook"})
		response = MagicMock(ok=False, status_code=502, text="Bad Gateway")

		with (
			patch("requests.post", return_value=response),
			patch("frappe.log_error") as log_error,
		):
			result = webhook.send("Test", "User", "Administrator")

		self.assertEqual(result, "error")
		log_error.assert_called_once_with(title="Slack Webhook Error", message="502: Bad Gateway")
