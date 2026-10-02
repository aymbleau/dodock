# Copyright (c) 2018, Frappe Technologies and contributors
# For license information, please see license.txt


import requests

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_url_to_form, validate_url
from frappe.utils.data import get_url


class IncomingWebhookParametersBase:
	def __init__(
		self,
		params: "IncomingWebhookURL",
		message: str,
		reference_doctype: str,
		reference_name: str,
	) -> None:
		self.params = params
		self.message = message
		self.reference_doctype = reference_doctype
		self.reference_name = reference_name

	@property
	def doc_url(self):
		return get_url_to_form(self.reference_doctype, self.reference_name)

	def build_data(self) -> dict:
		data = {"text": self.message}
		if self.params.add_document_link:
			data["text"] = f"{self.message}\n<{self.doc_url}|{_('Document link')}>"
		return data

	def send(self) -> requests.Response:
		data = self.build_data()

		r = requests.post(self.params.webhook_url, json=data, timeout=10)

		if not r.ok:
			err_message = self.get_error_messages().get(r.status_code)
			if not err_message:
				err_message = f"{r.status_code}: {r.text}"

			frappe.throw(err_message)

		return r

	def get_error_messages(self) -> dict[int, str]:
		return {}


class SlackParameters(IncomingWebhookParametersBase):
	def build_data(self) -> dict:
		data: dict = {"text": self.message}
		if self.params.add_document_link:
			data.update(
				{
					"attachments": [
						{
							"fallback": _("See the document at {0}").format(self.doc_url),
							"actions": [
								{
									"type": "button",
									"text": _("Go to the document"),
									"url": self.doc_url,
									"style": "primary",
								}
							],
						}
					]
				}
			)
		return data

	def get_error_messages(self) -> dict[int, str]:
		return {
			400: _("400: Invalid Payload or User not found"),
			403: _("403: Action Prohibited"),
			404: _("404: Channel not found"),
			410: _("410: The Channel is Archived"),
			500: _("500: Rollup Error, the chat service seems to be down"),
		}


class RocketChatParameters(IncomingWebhookParametersBase):
	def build_data(self) -> dict:
		data: dict = {"text": self.message}

		if self.params.add_document_link:
			data["attachments"] = [{"title": _("Document link"), "title_link": self.doc_url}]

		return data


class GoogleChatParameters(IncomingWebhookParametersBase):
	pass


class MattermostParameters(IncomingWebhookParametersBase):
	pass


class DiscordParameters(IncomingWebhookParametersBase):
	def build_data(self) -> dict:
		app_logo: str = (
			frappe.get_website_settings("app_logo")  # type: ignore
			or "/assets/frappe/images/dokos-logo-round.png"
		)
		content = self.message
		if len(content) > 2000:
			frappe.log_error(
				_("Incoming Webhook URL (Discord)"),
				f"Discord message truncated from {len(content)} to 2000 characters",
			)
			content = content[:1997] + "..."
		data: dict = {
			"content": content,
			"username": frappe.get_website_settings("app_name"),
			"avatar_url": get_url(app_logo),
		}

		if self.params.add_document_link:
			data["embeds"] = [{"title": _("Document link"), "url": self.doc_url}]

		return data


class NtfyParameters(IncomingWebhookParametersBase):
	def send(self) -> requests.Response:
		headers = {"Click": self.doc_url} if self.params.add_document_link else {}
		response = requests.post(
			self.params.webhook_url,
			data=self.message,
			headers=headers,
			timeout=10,
		)
		if not response.ok:
			frappe.throw(f"{response.status_code}: {response.text}")
		return response


SERVICE_CLASSES: dict[str, type["IncomingWebhookParametersBase"]] = {
	"Google Chat": GoogleChatParameters,
	"Mattermost": MattermostParameters,
	"Rocket.Chat": RocketChatParameters,
	"Slack": SlackParameters,
	"Discord": DiscordParameters,
	"Ntfy": NtfyParameters,
	"Raven": DiscordParameters,
}


def get_service_class(kind: str) -> type[IncomingWebhookParametersBase]:
	return SERVICE_CLASSES[kind]


class IncomingWebhookURL(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		add_document_link: DF.Check
		service: DF.Literal["Google Chat", "Mattermost", "Rocket.Chat", "Slack", "Discord", "Ntfy", "Raven"]
		webhook_name: DF.Data
		webhook_url: DF.SmallText
	# end: auto-generated types

	def validate(self):
		if self.webhook_url:
			validate_url(self.webhook_url, throw=True, valid_schemes=("http", "https"))

	def send(self, message: str, reference_doctype: str, reference_name: str):
		service_class = get_service_class(self.service)
		service = service_class(self, message, reference_doctype, reference_name)
		service.send()
		return "success"

	@frappe.whitelist()
	def send_test_message(self, message: str, reference_doctype: str, reference_name: str):
		frappe.only_for("System Manager")
		self.send(message, reference_doctype, reference_name)
