# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE
import json
import os
from collections import namedtuple
from contextlib import contextmanager  # @dokos
from datetime import datetime  # @dokos
from functools import partial
from typing import Any

from croniter import CroniterBadCronError, croniter  # @dokos

import frappe
from frappe import _
from frappe.core.doctype.role.role import get_info_based_on_role, get_user_info
from frappe.core.doctype.sms_settings.sms_settings import _send_sms as send_via_sms_gateway
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.email.doctype.notification.ai import generate_ai_message, is_ai_generator_available  # @dokos
from frappe.email.doctype.notification.notification_data import collect_data, get_data_key  # @dokos
from frappe.integrations.doctype.notification_webhook_url.notification_webhook_url import (
	NotificationWebhookURL,
)
from frappe.model.document import Document
from frappe.modules.utils import export_module_json, get_doc_module
from frappe.utils import (
	add_months,  # @dokos
	add_to_date,
	cast,
	cint,
	date_diff,  # @dokos
	get_datetime,  # @dokos
	get_email_address,
	get_time,  # @dokos
	getdate,  # @dokos
	is_a_noreply_email_address,  # @dokos
	now_datetime,
	nowdate,
	validate_email_address,
)
from frappe.utils.data import evaluate_filters
from frappe.utils.jinja import validate_template
from frappe.utils.safe_block_eval import safe_block_eval
from frappe.utils.safe_exec import get_safe_globals
from frappe.www.printview import validate_print_for_docstatus

FORMATS = {"HTML": ".html", "Markdown": ".md", "Plain Text": ".txt"}
FORBIDDEN_DOCUMENT_TYPES = frozenset(("Email Queue",))
DATE_BASED_EVENTS = frozenset(("Days Before", "Days After"))
# @dokos: croniter numbers the days of the week from Sunday (0)
CRON_DAYS_OF_WEEK = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


class Notification(Document):
	_DOCTYPE_NAME = "Notification"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.email.doctype.notification_data_source.notification_data_source import (
			NotificationDataSource,
		)
		from frappe.email.doctype.notification_recipient.notification_recipient import NotificationRecipient
		from frappe.types import DF

		ai_fallback: DF.Literal["Skip", "Send Template Message"]
		ai_prompt: DF.Code | None
		attach_files: DF.Literal["", "From Field", "All"]
		attach_print: DF.Check
		channel: DF.Literal["Email", "Webhook", "System Notification", "SMS"]
		condition: DF.Code | None
		condition_type: DF.Literal["Python", "Filters"]
		cron_format: DF.Data | None
		data_sources: DF.Table[NotificationDataSource]
		date_changed: DF.Literal[None]
		datetime_changed: DF.Literal[None]
		datetime_last_run: DF.Datetime | None
		days_in_advance: DF.Int
		document_type: DF.Link | None
		email_template: DF.Link | None
		enabled: DF.Check
		event: DF.Literal[
			"",
			"New",
			"Save",
			"Submit",
			"Cancel",
			"Days After",
			"Days Before",
			"Minutes After",
			"Minutes Before",
			"Value Change",
			"Method",
			"Scheduled",
		]
		filters: DF.Code | None
		from_attach_field: DF.Literal[None]
		is_standard: DF.Check
		message: DF.Code | None
		message_source: DF.Literal["Template", "AI Generated"]
		max_occurrences: DF.Int
		message_type: DF.Literal["Markdown", "HTML", "Plain Text", "Rich Text", "Block Editor"]
		method: DF.Data | None
		minutes_offset: DF.Int
		module: DF.Link | None
		notification_type: DF.Link | None
		notification_webhook_url: DF.Link | None
		print_format: DF.Link | None
		property_value: DF.Data | None
		recipients: DF.Table[NotificationRecipient]
		repeat: DF.Check
		repeat_every: DF.Int
		repeat_unit: DF.Literal["Day", "Week", "Month"]
		run_as: DF.Link | None
		schedule_day_of_month: DF.Int
		schedule_day_of_week: DF.Literal[
			"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
		]
		schedule_frequency: DF.Literal["Daily", "Weekly", "Monthly", "Cron"]
		schedule_last_run: DF.Datetime | None
		schedule_time: DF.Time | None
		send_system_notification: DF.Check
		send_to_all_assignees: DF.Check
		sender: DF.Link | None
		sender_email: DF.Data | None
		set_property_after_alert: DF.Literal[None]
		subject: DF.Data | None
		value_changed: DF.Literal[None]
	# end: auto-generated types

	@classmethod
	def prepare_for_import(cls, docdict: dict) -> None:
		"""Normalize Slack notifications shipped by older app fixtures and JSON exports."""
		# @dokos: dokos exports use the channel "External Collaboration Tool" and the
		# field incoming_webhook_url (see patches/dokos/v5_0/migrate_external_collaboration_notifications).
		if docdict.get("channel") not in ("Slack", "External Collaboration Tool"):
			return
		docdict["channel"] = "Webhook"
		for legacy_field in ("slack_webhook_url", "incoming_webhook_url"):
			if not docdict.get("notification_webhook_url") and docdict.get(legacy_field):
				docdict["notification_webhook_url"] = docdict[legacy_field]
			docdict.pop(legacy_field, None)

	def onload(self):
		"""load message"""
		if self.is_standard:
			self.load_standard_properties({})  # @dokos

		self.set_onload("ai_generator_available", is_ai_generator_available())  # @dokos

	def autoname(self):
		if not self.name:
			self.name = self.subject

	# START: PreviewRenderer API

	@frappe.whitelist()
	def preview_meets_condition(self, preview_document: str | int):
		if not self.condition and not self.filters:
			return _("Yes")
		try:
			doc = frappe.get_cached_doc(self.document_type, preview_document)
			if self.condition_type == "Python":
				context = get_context(doc)
				return _("Yes") if frappe.safe_eval(self.condition, eval_locals=context) else _("No")
			elif self.condition_type == "Filters":
				return _("Yes") if evaluate_filters(doc, json.loads(self.filters)) else _("No")
		except Exception as e:
			frappe.local.message_log = []
			return _("Failed to evaluate conditions: {}").format(str(e))

	@frappe.whitelist()
	def preview_message(self, preview_document: str | int):
		try:
			doc = frappe.get_cached_doc(self.document_type, preview_document)
			# @dokos: preview what is actually sent — the Email Template body when one is set
			template_content = self.get_email_template_content(doc)
			if template_content:
				msg = template_content["message"]
			else:
				context = get_context(doc)
				context.update({"alert": self, "comments": get_comments_for_context(doc)})
				if self.is_standard:
					self.load_standard_properties(context)
				msg = frappe.render_template(self.message, context, restrict_globals=True)
			if self.channel == "SMS":
				return frappe.utils.strip_html_tags(msg)
			return msg
		except Exception as e:
			return _("Failed to render message: {}").format(str(e))

	@frappe.whitelist()
	def preview_subject(self, preview_document: str | int):
		try:
			doc = frappe.get_cached_doc(self.document_type, preview_document)
			template_content = self.get_email_template_content(doc)
			if template_content:
				return template_content["subject"] or _("No subject")
			context = get_context(doc)
			context.update({"alert": self, "comments": get_comments_for_context(doc)})
			if self.is_standard:
				self.load_standard_properties(context)
			if not self.subject:
				return _("No subject")
			if "{" in self.subject:
				return frappe.render_template(self.subject, context, restrict_globals=True)
			return self.subject
		except Exception as e:
			return _("Failed to render subject: {}").format(str(e))

	# END: PreviewRenderer API

	def before_save(self):
		self.remove_invalid_condition()

	def validate(self):
		# @dokos: keep validate_message_content() — it defaults message_type and skips
		# Jinja validation of Block Editor messages (upstream inlines a plain check).
		self.validate_message_content()
		if self.channel == "Webhook" and not self.notification_webhook_url:
			frappe.throw(
				_("Notification Webhook URL is required for the Webhook channel"),
				frappe.MandatoryError,
				title=_("Missing Webhook URL"),
			)

		if self.event in ("Days Before", "Days After") and not self.date_changed:
			frappe.throw(_("Please specify which date field must be checked"))

		self.validate_repeat()  # @dokos
		self.validate_schedule()  # @dokos
		self.validate_ai_message()  # @dokos

		if self.event in ("Minutes Before", "Minutes After"):
			if not self.datetime_changed:
				frappe.throw(_("Please specify which datetime field must be checked"))
			if not self.minutes_offset:
				frappe.throw(_("Please specify the minutes offset"))
			if self.minutes_offset < 10:
				frappe.throw(
					_("Please specify at least 10 minutes due to the trigger cadence of the scheduler")
				)

		if self.event == "Value Change" and not self.value_changed:
			frappe.throw(_("Please specify which value field must be checked"))

		if self.attach_files == "From Field" and not self.from_attach_field:
			frappe.throw(_("Please specify the field from which to attach files"))

		if self.email_template and self.channel != "Email":
			frappe.throw(_("Email Template can only be used with the Email channel"))

		if self.email_template:
			email_template = frappe.get_cached_doc("Email Template", self.email_template)
			if not email_template.response_:
				frappe.throw(_("Email Template {0} has no content to send").format(self.email_template))

		self.validate_forbidden_document_types()
		self.validate_condition()
		self.validate_filters()
		self.validate_standard()
		clear_notification_cache()

	def clear_cache(self):
		super().clear_cache()
		clear_notification_cache()

	def validate_message_content(self):
		if self.channel in ("Email", "Webhook", "System Notification"):
			validate_template(self.subject)

		if not self.message_type:
			self.message_type = "HTML"

		if self.message_type == "Block Editor":
			return  # no validation for block editor

		validate_template(self.message)

	def on_update(self):
		path = export_module_json(self, self.is_standard, self.module)
		if path and self.message:
			extension = FORMATS.get(self.message_type, ".md")
			file_path = path + extension
			with open(file_path, "w") as f:
				f.write(self.message)

			# py
			if not os.path.exists(path + ".py"):
				with open(path + ".py", "w") as f:
					f.write(
						"""import frappe

def get_context(context):
	# do your magic here
	pass
"""
					)

	def validate_standard(self):
		if self.is_standard and not frappe.conf.developer_mode:
			frappe.throw(
				_("Cannot edit Standard Notification. To edit, please disable this and duplicate it")
			)

	@frappe.whitelist()
	def set_enabled(self, value: bool):  # @dokos
		frappe.only_for("System Manager")
		self.db_set("enabled", value, notify=True, update_modified=False)
		frappe.cache.hdel("notifications", self.document_type)

	def remove_invalid_condition(self):
		if self.condition_type == "Filters":
			self.condition = None
		elif self.condition_type == "Python":
			self.filters = None

	def validate_condition(self):
		if not self.condition:
			return

		if not self.document_type:  # @dokos: scheduled notifications, data is read at sending time
			try:
				compile(self.condition, "<condition>", "exec")
			except SyntaxError:
				frappe.throw(_("The Condition '{0}' is invalid").format(self.condition))
			return

		temp_doc = frappe.new_doc(self.document_type)
		try:
			safe_block_eval(self.condition, None, get_context(temp_doc.as_dict()))
		except Exception:
			frappe.throw(_("The Condition '{0}' is invalid").format(self.condition))

	def validate_filters(self):
		if not self.filters or not self.document_type:  # @dokos: scheduled notifications
			return

		filters = json.loads(self.filters)
		dummy_doc = frappe.new_doc(self.document_type)
		evaluate_filters(dummy_doc, filters)

	# @dokos: recurring "Days After" notifications
	def validate_repeat(self):
		if self.event != "Days After":
			self.repeat = 0

		if not self.repeat:
			return

		if cint(self.repeat_every) < 1:
			frappe.throw(_("Repeat Every must be at least 1"))

		if not self.condition and not self.filters and not cint(self.max_occurrences):
			frappe.msgprint(
				_(
					"This notification has no condition and no maximum number of sendings."
					" It will be sent again for each document forever."
				),
				indicator="orange",
				alert=True,
			)

	# @dokos: scheduled notifications, not linked to a document
	def validate_schedule(self):
		if self.event != "Scheduled":
			return

		self.document_type = None
		self.condition_type = "Python"
		self.send_to_all_assignees = 0
		self.attach_print = 0
		self.attach_files = None
		self.set_property_after_alert = None
		for recipient in self.recipients:
			recipient.receiver_by_document_field = None

		if self.run_as in ("Administrator", "Guest"):
			frappe.throw(_("A scheduled notification cannot run as {0}").format(self.run_as))

		# Reading data as another user is reserved to System Managers, whatever the role
		# permissions of Notification are.
		if (
			self.run_as
			and self.run_as != frappe.session.user
			and (self.is_new() or self.has_value_changed("run_as"))
			and not (frappe.flags.in_install or frappe.flags.in_migrate)
			and "System Manager" not in frappe.get_roles()
		):
			frappe.throw(
				_("Only a System Manager can run a notification as another user"), frappe.PermissionError
			)

		if self.schedule_frequency == "Monthly" and not 1 <= cint(self.schedule_day_of_month) <= 28:
			frappe.throw(_("Day of Month must be between 1 and 28"))

		try:
			croniter(self.get_schedule_cron())
		except (CroniterBadCronError, ValueError, TypeError):
			frappe.throw(_("{0} is not a valid Cron expression").format(self.cron_format))

		keys = [get_data_key(source.label) for source in self.data_sources]
		if duplicates := {key for key in keys if keys.count(key) > 1}:
			frappe.throw(_("Data source labels must be unique: {0}").format(", ".join(sorted(duplicates))))

	# @dokos: AI-generated messages
	def validate_ai_message(self):
		if self.message_source != "AI Generated":
			return

		if self.email_template:
			frappe.throw(_("An Email Template cannot be used with an AI-generated message"))

		if self.message_type == "Block Editor":
			self.message_type = "Markdown"

		if not is_ai_generator_available():
			frappe.throw(_("No installed app can write AI-generated notification messages"))

		validate_template(self.ai_prompt)

		if self.ai_fallback == "Send Template Message" and not self.message:
			frappe.throw(_("Please write the template message sent when the AI fails"))

	def validate_forbidden_document_types(self):
		if not self.document_type:  # @dokos: scheduled notifications
			return

		if self.document_type in FORBIDDEN_DOCUMENT_TYPES or (
			frappe.get_meta(self.document_type).istable and self.event not in DATE_BASED_EVENTS
		):
			# only date based events are allowed for child tables
			frappe.throw(
				_("Cannot set Notification with event {0} on Document Type {1}").format(
					_(self.event), _(self.document_type)
				)
			)

	def get_documents_for_today(self):
		"""get list of documents that will be triggered today"""
		if self.repeat and self.event == "Days After":  # @dokos
			return self.get_documents_for_today_with_repeat()

		docs = []

		diff_days = self.days_in_advance
		if self.event == "Days After":
			diff_days = -diff_days

		reference_date = add_to_date(nowdate(), days=diff_days)
		reference_date_start = reference_date + " 00:00:00.000000"
		reference_date_end = reference_date + " 23:59:59.000000"

		doc_list = frappe.get_all(
			self.document_type,
			fields="name",
			filters=[
				{self.date_changed: (">=", reference_date_start)},
				{self.date_changed: ("<=", reference_date_end)},
			],
		)

		# @dokos: condition check shared with recurring notifications
		for d in doc_list:
			doc = frappe.get_lazy_doc(self.document_type, d.name)
			if self.matches_condition(doc):
				docs.append(doc)

		return docs

	# @dokos: recurring "Days After" notifications
	def get_documents_for_today_with_repeat(self) -> list[Document]:
		"""Return the documents with a sending due today.

		The first sending is `days_in_advance` days after the reference date. The next ones
		follow every `repeat_every` `repeat_unit`, until the condition is false or the maximum
		number of sendings is reached.
		"""
		today = getdate(nowdate())
		last_first_sending = add_to_date(today, days=-cint(self.days_in_advance))
		filters = [{self.date_changed: ("<=", f"{last_first_sending} 23:59:59.000000")}]
		if earliest := self.get_earliest_reference_date(today):
			filters.append({self.date_changed: (">=", f"{earliest} 00:00:00.000000")})

		docs = []
		for d in frappe.get_all(self.document_type, fields=["name", self.date_changed], filters=filters):
			first_sending = add_to_date(getdate(d.get(self.date_changed)), days=cint(self.days_in_advance))
			if not self.is_sending_due(first_sending, today):
				continue

			doc = frappe.get_lazy_doc(self.document_type, d.name)
			if self.matches_condition(doc):
				docs.append(doc)

		return docs

	def get_earliest_reference_date(self, today):
		"""Oldest reference date that can still have a sending due today, or None without limit."""
		if not cint(self.max_occurrences):
			return None

		span = (cint(self.max_occurrences) - 1) * cint(self.repeat_every)
		if self.repeat_unit == "Month":
			last_first_sending = getdate(add_months(today, -span))
		else:
			last_first_sending = add_to_date(today, days=-span * get_repeat_unit_days(self.repeat_unit))

		return add_to_date(last_first_sending, days=-cint(self.days_in_advance))

	def is_sending_due(self, first_sending, today) -> bool:
		index = get_occurrence_index(first_sending, today, cint(self.repeat_every), self.repeat_unit)
		if index is None:
			return False

		return not cint(self.max_occurrences) or index < cint(self.max_occurrences)

	def matches_condition(self, doc) -> bool:
		if self.condition_type == "Python" and self.condition:
			return bool(safe_block_eval(self.condition, None, get_context(doc)))

		if self.condition_type == "Filters" and self.filters:
			return evaluate_filters(doc, json.loads(self.filters))

		return True

	def get_documents_for_this_moment(self) -> list[Document]:
		"""
		Get list of documents that will be triggered at this moment.

		This method retrieves documents based on the specified datetime field and minutes offset.
		It considers documents that fall within the time range from the last run time plus the offset
		up to the current time plus the offset.

		Returns:
		        list: A list of document objects that meet the criteria for notification.
		"""
		docs = []

		offset_in_minutes = self.minutes_offset

		now = now_datetime()  # reference now
		last = (
			# one ficticious scheduler tick earlier if frist run
			add_to_date(now, minutes=-5) if not self.datetime_last_run else self.datetime_last_run
		)

		if self.event == "Minutes After":
			offset = partial(add_to_date, minutes=-offset_in_minutes)
		else:
			offset = partial(add_to_date, minutes=offset_in_minutes)

		(lower, upper) = map(offset, [last, now])  # nosemgrep

		doc_list = frappe.get_all(
			self.document_type,
			fields="name",
			filters=[
				{self.datetime_changed: (">", lower)},
				{self.datetime_changed: ("<=", upper)},
			],
		)

		self.db_set("datetime_last_run", now)  # set reference now for next run

		filters = json.loads(self.filters) if self.condition_type == "Filters" and self.filters else None

		for d in doc_list:
			doc = frappe.get_lazy_doc(self.document_type, d.name)

			if (
				self.condition_type == "Python"
				and self.condition
				and not frappe.safe_eval(self.condition, None, get_context(doc))
			):
				continue
			elif filters and not evaluate_filters(doc, filters):
				continue

			docs.append(doc)

		return docs

	# @dokos: scheduled notifications, not linked to a document
	def get_schedule_cron(self) -> str:
		if self.schedule_frequency == "Cron":
			return (self.cron_format or "").strip()

		time = get_time(self.schedule_time or "08:00:00")
		day_of_month, day_of_week = "*", "*"
		if self.schedule_frequency == "Weekly":
			day_of_week = str(CRON_DAYS_OF_WEEK.index(self.schedule_day_of_week or "Monday"))
		elif self.schedule_frequency == "Monthly":
			day_of_month = str(cint(self.schedule_day_of_month) or 1)
		return f"{time.minute} {time.hour} {day_of_month} * {day_of_week}"

	def get_next_scheduled_run(self):
		base = get_datetime(self.schedule_last_run or self.creation or now_datetime())
		return croniter(self.get_schedule_cron(), base).get_next(datetime)

	def is_schedule_due(self, now=None) -> bool:
		return self.get_next_scheduled_run() <= get_datetime(now or now_datetime())

	@frappe.whitelist()
	def send_scheduled_now(self):
		self.check_permission("write")
		if self.event != "Scheduled":
			frappe.throw(_("Only scheduled notifications can be sent now"))
		enqueue_scheduled_notification(self.name)

	def send_scheduled(self):
		"""Read the data sources as `run_as`, then send the notification."""
		if frappe.conf.get("mute_notifications"):
			return

		context = get_scheduled_context(self)
		with run_as(self.run_as):
			context["data"] = collect_data(self)
			if self.condition and not safe_block_eval(self.condition, None, context):
				return
			if not self.set_ai_message(context):
				return

		self.send_notification_by_channel(None, context)

	# @dokos: AI-generated messages
	def set_ai_message(self, context) -> bool:
		"""Add the AI message to the context. Return False when the notification must not be sent."""
		if self.message_source != "AI Generated":
			return True

		message = generate_ai_message(self, context)
		if message is not None:
			context["ai_message"] = message
			return True

		return self.ai_fallback == "Send Template Message" and bool(self.message)

	def queue_send(self, doc, enqueue_after_commit=True):
		"""
		Enqueue the process to build recipients and send notifications.

		This method is particularly useful for sending notifications, especially 'Custom'-type,
		without the additional overhead associated with `Document.queue_action`.

		Args:
		              doc (Document): The document object for which the notification is being sent.
		              enqueue_after_commit (bool, optional): If True, the task will be enqueued after
		                the current transaction is committed. Defaults to True.

		Note:
		              This method is the recommended way to send 'Custom'-type notifications.

		Example:
		              To queue a notification from a server script:

		              ```python
		              notification = frappe.get_doc(
		                  "Notification", "My Notification", ignore_permissions=True
		              )
		              notification.queue_send(customer)
		              ```

		              This example queues the "My Notification" to be sent for the specified customer document.
		"""
		from frappe.utils.background_jobs import enqueue

		return enqueue(
			"frappe.email.doctype.notification.notification.evaluate_alert",
			doc=doc,
			alert=self,
			now=frappe.in_test,
			enqueue_after_commit=enqueue_after_commit,
		)

	def send(self, doc):
		"""Build recipients and send Notification"""

		context = get_context(doc)
		context.update({"alert": self, "comments": get_comments_for_context(doc)})

		if self.is_standard:
			self.load_standard_properties(context)

		# @dokos: AI messages are written in a background job, not during the user's request
		if (
			self.message_source == "AI Generated"
			and not getattr(frappe.local, "job", None)
			and not frappe.in_test
		):
			frappe.enqueue(
				"frappe.email.doctype.notification.notification.send_ai_notification",
				queue="long",
				enqueue_after_commit=True,
				notification=self.name,
				doctype=doc.doctype,
				name=doc.name,
			)
			return

		if not self.set_ai_message(context):  # @dokos
			return

		self.send_notification_by_channel(doc, context)

		if self.set_property_after_alert:
			allow_update = True
			if (
				doc.docstatus.is_submitted()
				and not doc.meta.get_field(self.set_property_after_alert).allow_on_submit
			):
				allow_update = False

			try:
				if allow_update and not doc.flags.in_notification_update:
					fieldname = self.set_property_after_alert
					value = self.property_value
					if doc.meta.get_field(fieldname).fieldtype in frappe.model.numeric_fieldtypes:
						value = frappe.utils.cint(value)

					doc.reload()
					doc.set(fieldname, value)
					doc.flags.updater_reference = {
						"doctype": self.doctype,
						"docname": self.name,
						"label": _("via Notification"),
					}
					doc.flags.in_notification_update = True
					doc.save(ignore_permissions=True)
					doc.flags.in_notification_update = False
			except Exception:
				self.log_error(_("Document update failed"))

	def send_notification_by_channel(self, doc, context):
		"""Send notification based on the specified channel."""
		try:
			template_content = self.get_email_template_content(doc)

			if self.channel == "Email":
				self.send_an_email(doc, context, template_content)
			elif self.channel == "Webhook":
				self.send_webhook_message(doc, context)
			elif self.channel == "SMS":
				self.send_sms(doc, context)
			elif self.channel == "System Notification":
				self.create_system_notification(doc, context, template_content)

			# Additionally, if explicitly enabled, create a system notification
			# even when the primary channel is not "System Notification".
			if self.send_system_notification and self.channel != "System Notification":
				self.create_system_notification(doc, context, template_content)
		except Exception:
			self.log_error("Failed to send Notification")

	def get_email_template_content(self, doc):
		"""Return {"subject", "message"} from `email_template`, or None.

		Uses EmailTemplate's own renderer since its content expects bare `{{ field }}`, not `{{ doc.field }}`.
		"""
		if not self.email_template:
			return None

		email_template = frappe.get_cached_doc("Email Template", self.email_template)
		doc_dict = doc.as_dict() if doc else {}  # @dokos: scheduled notifications have no document
		if email_template.use_html:
			doc_dict = email_template.inject_email_account(doc_dict, self.sender_email)

		subject = frappe.render_template(email_template.subject, doc_dict, restrict_globals=True)
		message = frappe.render_template(email_template.response_, doc_dict, restrict_globals=True)

		if not message:
			frappe.throw(_("Email Template {0} has no content to send").format(self.email_template))

		return {"subject": subject, "message": message}

	def create_system_notification(self, doc, context, template_content=None):
		def _render(template):
			# Templates (subject / message) come from the System Notification rule, authored by
			# System Managers.
			# @dokos: force restrict_globals here, exactly like every other render_template call in
			# this controller (see set_enabled / send_an_email / the # @dokos restrict_globals block
			# below — upstream PR #39999 intent). Upstream renders these without restrict_globals;
			# dropping it here would re-open the SSTI surface the fork deliberately closes, so keep
			# the kwarg whenever this code is ported again (it survived #42472 — keep it that way).
			if not (template and "{" in template):
				return template
			return frappe.render_template(  # nosemgrep: frappe-semgrep-rules.rules.security.frappe-ssti
				template, context, restrict_globals=True
			)

		if template_content is None:
			template_content = self.get_email_template_content(doc)
		if template_content:
			subject = template_content["subject"]
			email_content = template_content["message"]
		else:
			subject = _render(self.subject)
			email_content = context.get("ai_message") or _render(self.message)  # @dokos

		attachments = self.get_attachment(doc)

		recipients, cc, bcc = self.get_list_of_recipients(doc, context)

		users = recipients + cc + bcc

		if not users:
			return

		notification_doc = {
			"type": self.notification_type or "Alert",
			"document_type": get_reference_doctype(doc),
			"document_name": get_reference_name(doc),
			# Scope the in-app notification to the rule's own app so it appears in that app's panel
			# even when the reference document belongs to a different app (or there is none).
			# Falls through to NotificationLog.before_insert's document_type derivation when unset.
			"app": frappe.db.get_value("Module Def", self.module, "app_name") if self.module else None,
			"title": subject,
			"subject": subject,
			"email_content": email_content,
			"from_user": (doc.modified_by or doc.owner) if doc else self.run_as,  # @dokos
			"attached_file": json.dumps(attachments) if attachments else None,
		}
		enqueue_create_notification(users, notification_doc)

	def send_an_email(self, doc, context, template_content=None):
		from email.utils import formataddr

		from frappe.core.doctype.communication.email import _make as make_communication

		if template_content is None:
			template_content = self.get_email_template_content(doc)
		if template_content:
			subject, message = template_content["subject"], template_content["message"]
		else:
			subject = self.subject
			if "{" in subject:
				subject = frappe.render_template(self.subject, context, restrict_globals=True)
			message = self.render(context)  # @dokos: render() preserves Block Editor message_type handling

		attachments = self.get_attachment(doc)
		recipients, cc, bcc = self.get_list_of_recipients(doc, context)
		if not (recipients or cc or bcc):
			return

		sender = None
		if self.sender and self.sender_email:
			sender = formataddr((self.sender, self.sender_email))

		# @dokos: add the email account signature, as the email composer does
		message = self.add_email_signature(message, sender, get_reference_doctype(doc))

		communication = None
		# Add mail notification to communication list
		# No need to add if it is already a communication.
		# @dokos: a scheduled notification has no document to link the communication to
		if doc and doc.doctype != "Communication":
			communication = make_communication(
				doctype=get_reference_doctype(doc),
				name=get_reference_name(doc),
				content=message,
				subject=subject,
				sender=sender,
				recipients=recipients,
				communication_medium="Email",
				send_email=False,
				attachments=attachments,
				cc=cc,
				bcc=bcc,
				communication_type="Automated Message",
			).get("name")
			# set the outgoing email account because we did in fact send it via sendmail above
			comm = frappe.get_lazy_doc("Communication", communication)
			comm.get_outgoing_email_account()

		# We expect at most one print format attachment, but we don't know where it is.
		print_letterhead = any(
			attachment.get("print_letterhead")
			for attachment in attachments
			if attachment.get("print_format_attachment") == 1
		)

		frappe.sendmail(
			recipients=recipients,
			subject=subject,
			sender=sender,
			cc=cc,
			bcc=bcc,
			message=message,
			reference_doctype=get_reference_doctype(doc),
			reference_name=get_reference_name(doc),
			attachments=attachments,
			expose_recipients="header",
			print_letterhead=print_letterhead,
			communication=communication,
		)

	# @dokos: notification emails get the outgoing account signature
	@staticmethod
	def add_email_signature(message, sender, reference_doctype):
		"""Append the signature of the outgoing email account, like the email composer does.

		The account is found the same way as when the email is sent, so the signature matches
		the account that sends it. An email template can already contain the signature
		(`{{ email_signature }}`): it is not added twice.
		"""
		from frappe.email.doctype.email_account.email_account import EmailAccount
		from frappe.email.email_body import get_signature

		email_account = EmailAccount.find_outgoing(match_by_email=sender, match_by_doctype=reference_doctype)
		signature = get_signature(email_account)
		if not signature or email_account.signature in (message or ""):
			return message

		return (message or "") + signature

	def send_webhook_message(self, doc, context):
		if not self.notification_webhook_url:
			return
		webhook: NotificationWebhookURL = frappe.get_doc(  # type: ignore[assignment]
			"Notification Webhook URL",
			self.notification_webhook_url,
		)
		webhook.send(
			# @dokos: render() handles Block Editor messages and keeps restrict_globals.
			# A direct render_template(self.message, ...) posts raw Block Editor JSON.
			message=self.render(context),
			reference_doctype=get_reference_doctype(doc),
			reference_name=get_reference_name(doc),
		)

	def send_sms(self, doc, context):
		send_via_sms_gateway(
			receiver_list=self.get_receiver_list(doc, context, "mobile_no", self.get_mobile_no),
			msg=frappe.utils.strip_html_tags(
				context.get("ai_message")  # @dokos
				or frappe.render_template(self.message, context, restrict_globals=True)
			),
		)

	@staticmethod
	def get_mobile_no(doc, field):
		option = doc.meta.get_field(field).options.strip()
		# users may sometimes register mobile numbers under Phone type fields
		if option == "Phone" or option == "Mobile":
			mobile_no = doc.get(field)
			if not mobile_no:
				doc.log_error(
					_("Notification: document {0} has no {1} number set (field: {2})").format(
						field, doc.name, option, field
					)
				)
		# but on user & customer it's expected to be set on the proper field
		elif option == "User":
			user = doc.get(field)
			mobile_no = frappe.get_value("User", user, "mobile_no")
			if not mobile_no:
				doc.log_error(_("Notification: user {0} has no Mobile number set").format(user))
		elif option == "Customer":
			customer = doc.get(field)
			mobile_no = frappe.get_value("Customer", customer, "mobile_no")
			if not mobile_no:
				doc.log_error(_("Notification: customer {0} has no Mobile number set").format(customer))
		else:
			frappe.throw(
				_(
					"Field {0} on document {1} is neither a Mobile number field nor a Customer or User link"
				).format(field, doc.name)
			)
		return mobile_no

	def get_list_of_recipients(self, doc, context):
		recipients = []
		cc = []
		bcc = []
		for recipient in self.recipients:
			if recipient.condition:
				if not safe_block_eval(recipient.condition, None, context):
					continue
			if doc and recipient.receiver_by_document_field:  # @dokos: no document when scheduled
				data_field, child_field = _parse_receiver_by_document_field(
					recipient.receiver_by_document_field
				)
				if child_field:
					for d in doc.get(child_field):
						email_id = d.get(data_field)
						if email_id == "Administrator":
							email_id = get_email_address("Administrator")
						if validate_email_address(email_id):
							recipients.append(email_id)
				# field from current doc
				else:
					email_ids_value = doc.get(data_field)
					if email_ids_value == "Administrator":
						email_ids_value = get_email_address("Administrator")
					if validate_email_address(email_ids_value):
						email_ids = email_ids_value.replace(",", "\n")
						recipients = recipients + email_ids.split("\n")

			cc.extend(get_emails_from_template(recipient.cc, context))
			bcc.extend(get_emails_from_template(recipient.bcc, context))

			# For sending emails to specified role
			if recipient.receiver_by_role:
				emails = get_info_based_on_role(recipient.receiver_by_role, "email", ignore_permissions=True)

				for email in emails:
					recipients = recipients + email.split("\n")

		if doc and self.send_to_all_assignees:  # @dokos: no document when scheduled
			recipients = recipients + get_assignees(doc)

		# @dokos: never send an automatic notification to a no-reply address
		return tuple(
			list({email_id for email_id in emails if not is_a_noreply_email_address(email_id)})
			for emails in (recipients, cc, bcc)
		)

	def get_receiver_list(self, doc, context, field_on_user="mobile_no", recipient_extractor_func=None):
		"""return receiver list based on the doc field and role specified"""
		if not recipient_extractor_func:
			recipient_extractor_func = self.get_mobile_no
		receiver_list = []
		for recipient in self.recipients:
			if recipient.condition:
				if not safe_block_eval(recipient.condition, None, context):
					continue

			if not doc:  # @dokos: no document when scheduled
				pass
			# For sending messages to the owner's mobile phone number
			elif recipient.receiver_by_document_field == "owner":
				receiver_list += get_user_info([dict(user_name=doc.get("owner"))], field_on_user)
			# For sending messages to the number specified in the receiver field
			elif recipient.receiver_by_document_field:
				data_field, child_field = _parse_receiver_by_document_field(
					recipient.receiver_by_document_field
				)
				if child_field:
					for d in doc.get(child_field):
						if recv := recipient_extractor_func(d, data_field):
							receiver_list.append(recv)
				# field from current doc
				else:
					if recv := recipient_extractor_func(doc, data_field):
						receiver_list.append(recv)

			# For sending messages to specified role
			if recipient.receiver_by_role:
				receiver_list += get_info_based_on_role(
					recipient.receiver_by_role, field_on_user, ignore_permissions=True
				)

		return list(set(receiver_list))

	def get_attachment(self, doc) -> list[dict]:
		"""Check Attachment Settings and return attachments accordingly"""
		attachments = []
		if not doc:  # @dokos: no document when scheduled
			return attachments

		if self.attach_print:
			attachments.append(self.get_print(doc))

		if self.attach_files == "From Field" and self.from_attach_field:
			attachments.append({"file_url": doc.get(self.from_attach_field)})
		elif self.attach_files == "All":
			attachments.extend(
				frappe.get_all(
					"File",
					fields=["file_url"],
					filters={"attached_to_doctype": self.document_type, "attached_to_name": doc.name},
				)
			)

		return attachments

	def get_print(self, doc):
		"""check print settings and return dict with print info"""

		print_settings = frappe.get_doc("Print Settings", "Print Settings")
		validate_print_for_docstatus(doc, print_settings.as_dict())
		return {
			"print_format_attachment": 1,
			"doctype": doc.doctype,
			"name": doc.name,
			"print_format": self.print_format,
			"print_letterhead": print_settings.with_letterhead,
			"lang": doc.get("language")
			or (
				frappe.db.get_value("Print Format", self.print_format, "default_print_language")
				if self.print_format
				else None
			),
		}

	def render(self, context):
		if context.get("ai_message"):  # @dokos: AI-generated message
			return context["ai_message"]

		if self.message_type == "Block Editor":
			from frappe.utils.block_editor import block_editor_json_to_html

			return block_editor_json_to_html(self.message_block_editor, context=context, wrap=True)

		# @dokos: force restrict_globals here (upstream PR #39999 intent) so the
		# render() path used by Email and Webhook stays sandboxed.
		return frappe.render_template(self.message, context, restrict_globals=True)

	def get_template(self, md_as_html=False):
		module = get_doc_module(self.module, self.doctype, self.name)

		path = os.path.join(os.path.dirname(module.__file__), frappe.scrub(self.name))
		extension = FORMATS.get(self.message_type, ".md")
		file_path = path + extension

		template = ""

		if os.path.exists(file_path):
			with open(file_path) as f:
				template = f.read()

		if not template:
			return

		if extension == ".md":
			return frappe.utils.md_to_html(template)

		return template

	def load_standard_properties(self, context):
		"""load templates and run get_context"""
		module = get_doc_module(self.module, self.doctype, self.name)
		if module:
			if hasattr(module, "get_context"):
				out = module.get_context(context)
				if out:
					context.update(out)

		self.message = self.get_template(md_as_html=True)

	def on_trash(self):
		if self.is_standard:
			# Prevent deletion of standard notifications outside developer mode to avoid restoration during migration
			if not frappe.conf.developer_mode and not frappe.flags.in_migrate and not frappe.flags.in_patch:
				frappe.throw(
					_("You are not allowed to delete a standard Notification. You can disable it instead.")
				)

			if frappe.conf.developer_mode and not frappe.flags.in_test:
				frappe.db.after_commit(self.delete_notification_folder)

		clear_notification_cache()

	def delete_notification_folder(self):
		from frappe.modules.export_file import delete_folder

		delete_folder(self.module, "Notification", self.name)


def clear_notification_cache():
	frappe.client_cache.delete_keys("notifications::")


@frappe.whitelist()
def get_documents_for_today(notification: str):
	notification = frappe.get_doc("Notification", notification)
	notification.check_permission("read")
	return [d.name for d in notification.get_documents_for_today()]


def trigger_offset_alerts():
	trigger_notifications(None, "offset")


def trigger_daily_alerts():
	trigger_notifications(None, "daily")


# @dokos: scheduled notifications, not linked to a document
def trigger_scheduled_notifications():
	if frappe.flags.in_import or frappe.flags.in_patch:
		return

	now = now_datetime()
	for d in get_scheduled_notifications(("Scheduled",)):
		notification = frappe.get_doc("Notification", d.name)
		try:
			if not notification.is_schedule_due(now):
				continue
		except Exception:
			notification.log_error(_("Invalid notification schedule"))
			continue

		notification.db_set("schedule_last_run", now, update_modified=False)
		frappe.db.commit()  # nosemgrep: the sending runs in another job
		enqueue_scheduled_notification(notification.name)


def enqueue_scheduled_notification(notification: str):
	frappe.enqueue(
		"frappe.email.doctype.notification.notification.send_scheduled_notification",
		queue="long",
		job_id=f"scheduled_notification::{notification}",
		deduplicate=True,
		enqueue_after_commit=True,
		notification=notification,
	)


def send_scheduled_notification(notification: str):
	notification = frappe.get_doc("Notification", notification)
	try:
		notification.send_scheduled()
	except Exception:
		notification.log_error(_("Failed to send scheduled Notification"))


# @dokos: AI-generated messages for documents
def send_ai_notification(notification: str, doctype: str, name: str):
	notification = frappe.get_doc("Notification", notification)
	if not frappe.db.exists(doctype, name):
		return
	notification.send(frappe.get_doc(doctype, name))


def get_scheduled_context(notification) -> dict:
	context = get_context(None)
	context.update({"alert": notification, "data": frappe._dict()})
	return context


@contextmanager
def run_as(user: str):
	previous_user = frappe.session.user
	frappe.set_user(user)
	try:
		yield
	finally:
		frappe.set_user(previous_user)


def get_scheduled_notifications(events: tuple[str, ...]) -> list[dict]:
	"""Return the enabled notifications for these events, minus those of a disabled app."""
	from frappe.app_state import get_disabled_modules

	filters = {"event": ("in", events), "enabled": 1}
	if disabled_modules := get_disabled_modules():
		filters["module"] = ("not in", list(disabled_modules))

	return frappe.get_all("Notification", filters=filters)


def trigger_notifications(doc, method=None):
	if frappe.flags.in_import or frappe.flags.in_patch:
		# don't send notifications while syncing or patching
		return

	if method == "daily":
		doc_list = get_scheduled_notifications(("Days Before", "Days After"))
		for d in doc_list:
			alert = frappe.get_doc("Notification", d.name)

			for doc in alert.get_documents_for_today():
				evaluate_alert(doc, alert, alert.event)
				#  this is the end of the transaction in the alert trigger stack
				frappe.db.commit()  # nosemgrep

	elif method == "offset":
		doc_list = get_scheduled_notifications(("Minutes Before", "Minutes After"))
		for d in doc_list:
			alert = frappe.get_doc("Notification", d.name)

			for doc in alert.get_documents_for_this_moment():
				evaluate_alert(doc, alert, alert.event)
				#  this is the end of the transaction in the alert trigger stack
				frappe.db.commit()  # nosemgrep


def evaluate_alert(doc: Document, alert, event=None):
	from jinja2 import TemplateError

	try:
		if frappe.conf.get("mute_notifications"):
			return

		if isinstance(alert, str):
			try:
				alert = frappe.get_doc("Notification", alert)
			except frappe.exceptions.DoesNotExistError:
				# This error can happen when a notification is deleted but doctype cache is not cleared
				return

		context = get_context(doc)

		if alert.condition_type == "Python" and alert.condition:
			if not safe_block_eval(alert.condition, None, context):
				return
		elif alert.condition_type == "Filters" and alert.filters:
			if not evaluate_filters(doc, json.loads(alert.filters)):
				return

		if event == "Value Change" and not doc.is_new():
			if not frappe.db.has_column(doc.doctype, alert.value_changed):
				alert.db_set("enabled", 0)
				alert.log_error(
					_("Notification {0} has been disabled due to missing field").format(alert.name)
				)
				return

			doc_before_save = doc.get_doc_before_save()
			field_value_before_save = doc_before_save.get(alert.value_changed) if doc_before_save else None

			fieldtype = doc.meta.get_field(alert.value_changed).fieldtype
			if cast(fieldtype, doc.get(alert.value_changed)) == cast(fieldtype, field_value_before_save):
				# value not changed
				return

		if event != "Value Change" and not doc.is_new():
			# reload the doc for the latest values & comments,
			# except for validate type event.
			doc.reload()

		alert.send(doc)
		if doc.flags.notifications_executed:
			doc.flags.notifications_executed.append(alert.name)
	except TemplateError:
		message = _("Error while evaluating Notification {0}. Please fix your template.").format(
			frappe.utils.get_link_to_form("Notification", alert.name)
		)
		frappe.throw(message, title=_("Error in Notification"))
	except Exception as e:
		title = str(e) or type(e).__name__
		message = frappe.get_traceback(with_context=True)
		frappe.log_error(title=title, message=message)
		frappe.throw(title, title=_("Error in Notification"))


def get_comments_for_context(doc):
	"""`{{ comments }}` for notification templates, in the shape the `_comments` cache had."""
	if not doc.get("name"):
		return None

	reference = {"reference_doctype": doc.doctype, "reference_name": doc.name}
	comments = frappe.get_all(
		"Comment",
		fields=["name", "content", "comment_email as by", "owner", "creation"],
		filters=reference | {"comment_type": "Comment"},
		order_by="creation desc",
		limit=100,
	) + frappe.get_all(
		"Communication",
		fields=["name", "content", "sender as by", "owner", "creation"],
		filters=reference,
		order_by="creation desc",
		limit=100,
	)
	comments.sort(key=lambda c: c.creation)
	return [
		{"comment": truncate(c.content), "by": c.by or c.owner, "name": c.name} for c in comments[-100:]
	] or None


def truncate(content):
	"""Preview length the `_comments` cache used to hand templates."""
	content = content or ""
	return (content[:97] + "...") if len(content) > 100 else content


# @dokos: recurring "Days After" notifications
def get_repeat_unit_days(unit: str) -> int:
	return 7 if unit == "Week" else 1


def get_occurrence_index(first_sending, today, every: int, unit: str) -> int | None:
	"""Return k when `today` is the k-th repetition (0 = first sending) after `first_sending`, else None."""
	first_sending, today = getdate(first_sending), getdate(today)
	every = max(cint(every), 1)

	if unit == "Month":
		months = (today.year - first_sending.year) * 12 + today.month - first_sending.month
		if months < 0 or months % every or getdate(add_months(first_sending, months)) != today:
			return None
		return months // every

	days = date_diff(today, first_sending)
	step = every * get_repeat_unit_days(unit)
	if days < 0 or days % step:
		return None
	return days // step


def get_context(doc):
	Frappe = namedtuple("Frappe", ["frappe"])
	frappe = Frappe(frappe=get_safe_globals().get("frappe"))
	return {
		"doc": doc,
		"nowdate": nowdate,
		"frappe": frappe.frappe,
	}


@frappe.whitelist()
def send_test_notification(notification: str, document: str):
	alert: Notification = frappe.get_doc("Notification", notification)  # type: ignore # @dokos
	doc = frappe.get_doc(alert.document_type, document)
	alert.send(doc)


def get_assignees(doc):
	assignees = []
	assignees = frappe.get_all(
		"ToDo",
		filters={"status": "Open", "reference_name": doc.name, "reference_type": doc.doctype},
		fields=["allocated_to"],
	)

	return [d.allocated_to for d in assignees]


def get_emails_from_template(template, context):
	if not template:
		return ()

	emails = frappe.render_template(template, context, restrict_globals=True) if "{" in template else template
	return filter(None, emails.replace(",", "\n").split("\n"))


def get_reference_doctype(doc):
	if not doc:  # @dokos: scheduled notifications
		return None
	return doc.parenttype if doc.meta.istable else doc.doctype


def get_reference_name(doc):
	if not doc:  # @dokos: scheduled notifications
		return None
	return doc.parent if doc.meta.istable else doc.name


def _parse_receiver_by_document_field(s):
	fragments = s.split(",")
	# fields from child table or linked doctype
	if len(fragments) > 1:
		data_field, child_field = fragments
	else:
		data_field, child_field = fragments[0], None
	return data_field, child_field


def create_notifications(notifications: list[dict], update: bool = False):
	"""
	Unlike standard notifications, these are NOT marked as is_standard=1,
	so they won't be overwritten during migrations. Users can freely customize them.

	Args:
		notifications: List of notification dicts.
		update: If True, update existing notification. If False (default), skip if exists.
	"""
	for notif_dict in notifications:
		name = notif_dict.get("name")
		existing = frappe.db.exists("Notification", name)

		if existing and not update:
			continue

		if existing and update:
			doc = frappe.get_doc("Notification", name)
			doc.update(notif_dict)
			doc.flags.ignore_validate = True
			doc.save(ignore_permissions=True)
			continue

		notif_dict["doctype"] = "Notification"
		notif_dict["is_standard"] = 0
		notif_dict["owner"] = "Administrator"

		doc = frappe.get_doc(notif_dict)
		doc.flags.ignore_validate = True
		doc.insert(ignore_permissions=True)


def get_notification_templates(templates_dir: str) -> list[dict]:
	"""
	Load notification templates from the templates directory.

	Templates are stored in subdirectories:
		<templates_dir>/<name>/<name>.json
		<templates_dir>/<name>/<name>.html|.md|.txt (optional message content based on message_type)
	"""
	templates = []

	if not os.path.exists(templates_dir):
		return templates

	for folder_name in os.listdir(templates_dir):
		folder_path = os.path.join(templates_dir, folder_name)
		if not os.path.isdir(folder_path):
			continue

		json_file = os.path.join(folder_path, f"{folder_name}.json")
		template = frappe.get_file_json(json_file) if os.path.exists(json_file) else None
		if not template:
			continue

		message_type = template.get("message_type", "HTML")
		ext = FORMATS.get(message_type, ".html")
		message_file = os.path.join(folder_path, f"{folder_name}{ext}")
		if message := frappe.read_file(message_file):
			template["message"] = message

		templates.append(template)

	return templates


def install_notification_templates():
	templates_dir = frappe.get_module_path("Email", "doctype", "notification", "templates")
	templates = get_notification_templates(templates_dir)
	create_notifications(templates, update=False)
