# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Notifications (generalized external collaboration webhook).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosNotificationExternalCollaboration(FrappeTestCase):
	"""@dokos: Notification keeps the generalized "External Collaboration Tool" webhook.

	The fork generalizes Slack into the "Incoming Webhook URL" doctype (Slack / Teams /
	Discord / ...): the Notification channel option is "External Collaboration Tool", the
	target is stored in ``incoming_webhook_url``, and ``send_notification_by_channel``
	dispatches it (``# @dokos``) to ``send_an_external_collaboration_tool_msg``. That method
	and ``send_an_email`` both render via ``render()`` so Block Editor messages render to
	HTML, and ``render()`` forces ``restrict_globals`` (the PR #39999 security intent).

	The restrict_globals port #39999 rewrote the method into upstream's Slack-only
	``send_a_slack_msg`` referencing ``send_slack_message()`` / ``self.slack_webhook_url``
	— neither exists in the fork — while the dispatch still called
	``send_an_external_collaboration_tool_msg`` by name (``AttributeError`` on every such
	notification), and replaced ``send_an_email``'s ``self.render(context)`` with a direct
	``render_template(self.message, ...)`` (Block Editor messages sent as raw JSON). This
	guard fails if any of those regress.
	"""

	@staticmethod
	def _method_source(name):
		import inspect

		from frappe.email.doctype.notification.notification import Notification

		return inspect.getsource(getattr(Notification, name))

	def test_dispatch_targets_an_existing_method(self):
		from frappe.email.doctype.notification.notification import Notification

		self.assertTrue(
			hasattr(Notification, "send_an_external_collaboration_tool_msg"),
			"@dokos: send_an_external_collaboration_tool_msg() was dropped — "
			"send_notification_by_channel() still dispatches 'External Collaboration Tool' "
			"to it by name, so the notification crashes with AttributeError.",
		)
		dispatch = self._method_source("send_notification_by_channel")
		self.assertIn(
			"self.send_an_external_collaboration_tool_msg(",
			dispatch,
			"@dokos: the 'External Collaboration Tool' channel must dispatch to "
			"send_an_external_collaboration_tool_msg() — a Slack-only rewrite breaks the fork.",
		)

	def test_webhook_method_uses_generalized_incoming_webhook(self):
		source = self._method_source("send_an_external_collaboration_tool_msg")
		self.assertIn(
			'"Incoming Webhook URL"',
			source,
			"@dokos: the webhook must post through the generalized 'Incoming Webhook URL' "
			"doctype, not Slack's send_slack_message().",
		)
		self.assertIn(
			"self.incoming_webhook_url",
			source,
			"@dokos: the webhook target is the 'incoming_webhook_url' field, not "
			"'slack_webhook_url' (which does not exist on the fork's Notification).",
		)
		self.assertIn(
			"self.render(context)",
			source,
			"@dokos: the webhook message must go through render() so Block Editor messages render to HTML.",
		)

	def test_send_an_email_renders_through_render(self):
		source = self._method_source("send_an_email")
		self.assertIn(
			"self.render(context)",
			source,
			"@dokos: send_an_email() must build its message via render() to preserve Block "
			"Editor handling; a direct render_template(self.message, ...) sends raw JSON.",
		)

	def test_render_forces_restrict_globals(self):
		source = self._method_source("render")
		self.assertIn(
			"restrict_globals=True",
			source,
			"@dokos: render() must force restrict_globals=True (upstream PR #39999 intent) so "
			"the Email / External Collaboration Tool render path stays sandboxed.",
		)

	def test_notification_channel_options_are_dokos(self):
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		channel = next(f for f in meta["fields"] if f.get("fieldname") == "channel")
		self.assertIn(
			"External Collaboration Tool",
			channel["options"],
			"@dokos: the Notification 'channel' must offer 'External Collaboration Tool' — "
			"reverting to upstream's 'Slack' option clobbers the generalized webhook.",
		)
		self.assertTrue(
			any(f.get("fieldname") == "incoming_webhook_url" for f in meta["fields"]),
			"@dokos: the Notification doctype must keep the 'incoming_webhook_url' field "
			"(Link to 'Incoming Webhook URL'), not Slack's 'slack_webhook_url'.",
		)
