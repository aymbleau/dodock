# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

from typing import Literal

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import (
	enqueue_create_notification,
	get_title,
	get_title_html,
)
from frappe.desk.doctype.notification_settings.notification_settings import (
	get_subscribed_documents,
)
from frappe.utils import get_fullname, unique

COUNT_SAVEPOINT = "linked_document_count"
LINK_COUNT_LIMIT = 100


@frappe.whitelist()
@frappe.read_only()
def get_notifications():
	out = {
		"open_count_doctype": {},
		"targets": {},
	}
	if frappe.flags.in_install or not frappe.is_setup_complete():
		return out

	config = get_notification_config()

	if not config:
		return out

	groups = list(config.get("for_doctype")) + list(config.get("for_module"))

	notification_count = {}
	notification_percent = {}

	for name in groups:
		count = frappe.cache.hget("notification_count:" + name, frappe.session.user)
		if count is not None:
			notification_count[name] = count

	out["open_count_doctype"] = get_notifications_for_doctypes(config, notification_count)
	out["targets"] = get_notifications_for_targets(config, notification_percent)

	return out


@frappe.whitelist()
def get_notifications_for_doctypes(config: frappe._dict, notification_count: dict) -> dict:
	"""Notifications for DocTypes"""
	can_read = frappe.get_user().get_can_read()
	open_count_doctype = {}

	for d in config.for_doctype:
		if d in can_read:
			condition = config.for_doctype[d]

			if d in notification_count:
				open_count_doctype[d] = notification_count[d]
			else:
				try:
					if isinstance(condition, dict):
						result = frappe.get_list(
							d, fields=[{"COUNT": "*", "as": "count"}], filters=condition, ignore_ifnull=True
						)[0].count
					else:
						result = frappe.get_attr(condition)()

				except frappe.PermissionError:
					frappe.clear_messages()
					pass
				# frappe.msgprint("Permission Error in notifications for {0}".format(d))

				except Exception as e:
					# OperationalError: (1412, 'Table definition has changed, please retry transaction')
					# InternalError: (1684, 'Table definition is being modified by concurrent DDL statement')
					if e.args and e.args[0] not in (1412, 1684):
						raise

				else:
					open_count_doctype[d] = result
					frappe.cache.hset("notification_count:" + d, frappe.session.user, result)

	return open_count_doctype


@frappe.whitelist()
@frappe.read_only()
def get_notification_for_doctype(doctype: str) -> str:
	if doctype in get_notification_config().for_doctype:
		return get_notifications_for_doctypes(
			frappe._dict(for_doctype={doctype: get_notification_config().for_doctype.get(doctype, {})}),  # type: ignore
			{},
		).get(doctype)


def get_notifications_for_targets(config, notification_percent):
	"""Notifications for doc targets"""
	can_read = frappe.get_user().get_can_read()
	doc_target_percents = {}

	# doc_target_percents = {
	# 	"Company": {
	# 		"Acme": 87,
	# 		"RobotsRUs": 50,
	# 	}, {}...
	# }

	for doctype in config.targets:
		if doctype in can_read:
			if doctype in notification_percent:
				doc_target_percents[doctype] = notification_percent[doctype]
			else:
				doc_target_percents[doctype] = {}
				d = config.targets[doctype]
				condition = d["filters"]
				target_field = d["target_field"]
				value_field = d["value_field"]
				try:
					if isinstance(condition, dict):
						doc_list = frappe.get_list(
							doctype,
							fields=["name", target_field, value_field],
							filters=condition,
							limit_page_length=100,
							ignore_ifnull=True,
						)

				except frappe.PermissionError:
					frappe.clear_messages()
					pass
				except Exception as e:
					if e.args[0] not in (1412, 1684):
						raise

				else:
					for doc in doc_list:
						value = doc[value_field]
						target = doc[target_field]
						doc_target_percents[doctype][doc.name] = (
							(value / target * 100) if value < target else 100
						)

	return doc_target_percents


def clear_notifications(user=None):
	if frappe.flags.in_install:
		return

	config = get_notification_config()

	if not config:
		return

	for_doctype = list(config.get("for_doctype")) if config.get("for_doctype") else []
	for_module = list(config.get("for_module")) if config.get("for_module") else []
	groups = for_doctype + for_module

	if user:
		frappe.cache.hdel_names([f"notification_count:{name}" for name in groups], user)
	else:
		frappe.cache.delete_value([f"notification_count:{name}" for name in groups])


def clear_notification_config(user):
	frappe.cache.hdel("notification_config", user)


def delete_notification_count_for(doctype):
	frappe.cache.delete_key("notification_count:" + doctype)


def clear_doctype_notifications(doc, method=None, *args, **kwargs):
	config = get_notification_config()
	if not config:
		return
	if isinstance(doc, str):
		doctype = doc  # assuming doctype name was passed directly
	else:
		doctype = doc.doctype

	if doctype in config.for_doctype:
		delete_notification_count_for(doctype)
		return


@frappe.whitelist()
def get_notification_info():
	config = get_notification_config()
	out = get_notifications()
	can_read = frappe.get_user().get_can_read()
	conditions = {}
	module_doctypes = {}
	doctype_info = dict(frappe.db.sql("""select name, module from tabDocType"""))

	for d in list(set(can_read + list(config.for_doctype))):
		if d in config.for_doctype:
			conditions[d] = config.for_doctype[d]

		if d in doctype_info:
			module_doctypes.setdefault(doctype_info[d], []).append(d)

	out.update(
		{
			"conditions": conditions,
			"module_doctypes": module_doctypes,
		}
	)

	return out


def get_notification_config() -> frappe._dict:
	user = frappe.session.user or "Guest"

	def _get():
		subscribed_documents = get_subscribed_documents()
		config = frappe._dict()
		hooks = frappe.get_hooks()
		if hooks:
			for notification_config in hooks.notification_config:
				nc = frappe.get_attr(notification_config)()
				for key in ("for_doctype", "for_module", "for_other", "targets"):
					config.setdefault(key, {})
					if key == "for_doctype":
						if len(subscribed_documents) > 0:
							key_config = nc.get(key, {})
							subscribed_docs_config = frappe._dict()
							for document in subscribed_documents:
								if key_config.get(document):
									subscribed_docs_config[document] = key_config.get(document)
							config[key].update(subscribed_docs_config)
						else:
							config[key].update(nc.get(key, {}))
					else:
						config[key].update(nc.get(key, {}))
		return config

	return frappe.cache.hget("notification_config", user, _get)


def get_filters_for(doctype):
	"""get open filters for doctype"""
	config = get_notification_config()
	doctype_config = config.get("for_doctype").get(doctype, {})
	return None if isinstance(doctype_config, str) else doctype_config


@frappe.whitelist()
@frappe.read_only()
def get_open_count(doctype: str, name: str | int, items: str | list[str] | None = None):
	"""Get count for internal and external links for given transactions

	:param doctype: Reference DocType
	:param name: Reference Name
	:param items: Optional list of transactions (json/dict)"""

	if frappe.flags.in_migrate or frappe.flags.in_install or not frappe.db.exists(doctype, name):
		return {"count": []}

	# None of the count queries should take more than 1s individually
	try:
		with frappe.db.execution_timeout(1):
			return _get_linked_document_counts(doctype, name, items)
	except Exception as e:
		if frappe.db.is_statement_timeout(e):
			# @dokos: flag the timeout so the form doesn't cache empty counts as a successful load
			return {"count": {"external_links_found": [], "internal_links_found": []}, "error": "timeout"}
		raise


def _get_linked_document_counts(doctype: str, name: str, items=None):
	doc = frappe.get_lazy_doc(doctype, name, check_permission=True)
	meta = doc.meta
	links = meta.get_dashboard_data()

	# @dokos: build a mapping of doctype -> summary_fields from the transactions config
	summary_fields_map = {}
	for group in links.get("transactions", []):
		if isinstance(group, dict) and group.get("summary_fields"):
			for dt_name, sf_config in group["summary_fields"].items():
				summary_fields_map[dt_name] = sf_config

	# compile all items in a list
	if items is None:
		items = []
		for group in links.transactions:
			items.extend(group.get("items"))

	if not isinstance(items, list):
		items = frappe.parse_json(items)

	out = {
		"external_links_found": [],
		"internal_links_found": [],
	}

	for d in unique(items):
		summary_fields = summary_fields_map.get(d)  # @dokos
		internal_link_for_doctype = links.get("internal_links", {}).get(d) or links.get(
			"internal_and_external_links", {}
		).get(d)
		if internal_link_for_doctype:
			internal_links_data_for_d = get_internal_links(doc, internal_link_for_doctype, d)
			if internal_links_data_for_d["count"]:
				out["internal_links_found"].append(internal_links_data_for_d)
			elif has_external_link_field(d, links):
				# pairs can be linked from either side, e.g. a Sales Invoice made
				# from a Delivery Note (internal) vs one a Delivery Note was made
				# from (external), so probe the other direction too
				for fieldname in get_external_link_fieldnames(d, links):
					out["external_links_found"].append(
						get_external_links(d, name, links, summary_fields, fieldname)  # @dokos
					)
			else:
				out["external_links_found"].append({"doctype": d, "open_count": 0, "count": 0})
		else:
			for fieldname in get_external_link_fieldnames(d, links):
				out["external_links_found"].append(
					get_external_links(d, name, links, summary_fields, fieldname)  # @dokos
				)

	out = {
		"count": out,
	}

	if not meta.custom:
		module = frappe.get_meta_module(doctype)
		if hasattr(module, "get_timeline_data"):
			# @dokos: a slow heatmap query must not throw away the counts computed above
			try:
				out["timeline_data"] = module.get_timeline_data(doctype, name)
			except Exception as e:
				if not frappe.db.is_statement_timeout(e):
					raise

	return out


def get_internal_links(doc, link, link_doctype):
	names = []
	data = {"doctype": link_doctype}

	if isinstance(link, str):
		# get internal links in parent document
		value = doc.get(link)
		if value and value not in names:
			names.append(value)
	elif isinstance(link, list):
		# get internal links in child documents
		table_fieldname, link_fieldname = link
		for row in doc.get(table_fieldname) or []:
			value = row.get(link_fieldname)
			if value and value not in names:
				names.append(value)

	data["open_count"] = 0
	data["count"] = len(names)
	data["names"] = names

	return data


def get_external_link_fieldname(doctype, links):
	return links.get("non_standard_fieldnames", {}).get(doctype, links.get("fieldname"))


def get_external_link_fieldnames(doctype, links):
	default_fieldname = get_external_link_fieldname(doctype, links)
	return unique(
		[
			group.get("fieldnames", {}).get(doctype) or group.get("fieldname") or default_fieldname
			for group in links.transactions
			if doctype in group["items"]
		]
	) or [default_fieldname]


def has_external_link_field(doctype, links, fieldname=None):
	"""Whether `doctype` (or one of its child tables) has the field that links it back."""
	fieldname = fieldname or get_external_link_fieldname(doctype, links)
	if not fieldname:
		return False
	return frappe.get_meta(doctype).has_field(fieldname) or bool(
		get_child_doctypes_with_field(doctype, fieldname)
	)


def get_child_doctypes_with_field(doctype, fieldname):
	"""Child tables of `doctype` carrying `fieldname`, empty when the parent itself has it."""
	meta = frappe.get_meta(doctype)
	if meta.has_field(fieldname):
		return []

	child_doctypes = []
	for df in meta.get_table_fields():
		try:
			child_meta = frappe.get_meta(df.options)
		except frappe.DoesNotExistError:
			# @dokos: a stale table field pointing at a deleted child doctype must not
			# blow up the whole Connections tab
			continue
		if child_meta.has_field(fieldname):
			child_doctypes.append(df.options)

	return child_doctypes


def get_external_links(doctype, name, links, summary_fields=None, fieldname=None):  # @dokos
	fieldname = fieldname or get_external_link_fieldname(doctype, links)

	# @dokos: the dashboard-wide default fieldname (Meta.add_doctype_links) gets applied to every
	# item that never declared one of its own -- items appended by `override_doctype_dashboards`
	# hooks, items pushed from the client via dashboard.js `add_transactions()`, or a mistyped
	# DocType Link row. Probing for a column the target doctype doesn't have raises
	# "Unknown column ... in 'WHERE'" and 500s the entire Connections tab, not just this item.
	if not has_external_link_field(doctype, links, fieldname):
		return {"doctype": doctype, "count": 0, "open_count": 0}

	# updating filters based on dynamic_links
	base_filters = get_dynamic_link_filters(doctype, links, fieldname) or {}  # @dokos: avoid mutation

	if len(child_doctypes := get_child_doctypes_with_field(doctype, fieldname)) > 1:
		return get_external_links_in_child_tables(
			doctype,
			name,
			fieldname,
			child_doctypes,
			base_filters,
			summary_fields,  # @dokos: carry summary_fields
		)

	base_filters[fieldname] = name

	total_count, first_doc_name = get_doc_count(doctype, base_filters, with_first_name=True)  # @dokos

	# @dokos: capture open_filters separately to avoid mutating base_filters
	open_filters = None
	open_count = 0
	if open_count_filters := get_filters_for(doctype):
		open_filters = {**base_filters, **open_count_filters}
		open_count = get_doc_count(doctype, open_filters)

	result = {
		"doctype": doctype,
		"fieldname": fieldname,
		"count": total_count,
		"open_count": open_count,
		"docname": first_doc_name,  # @dokos: Directly go to link if only link
	}

	# @dokos: compute field sums when summary_fields is configured
	add_summary_fields(result, doctype, base_filters, open_filters, summary_fields)

	return result


def add_summary_fields(result, doctype, base_filters, open_filters, summary_fields):  # @dokos
	"""@dokos: enrich an external-link count with the configured field sums.

	`_get_linked_document_counts()` builds a `doctype -> summary_fields` map from the
	transactions config and threads it into every `get_external_links()` call; the
	connection card then renders `total_sum` / `open_sum` (dashboard.js
	`update_connection_summary`). Shared by both external-link paths so the
	duplicate-child-link path (upstream PR #42377) keeps the feature.
	"""
	if not summary_fields:
		return result

	if field := summary_fields.get("field"):
		result["total_sum"] = get_field_sum(doctype, base_filters, field)
		result["total_sum_label"] = summary_fields.get("label") or field
		result["total_sum_fieldtype"] = summary_fields.get("fieldtype", "Float")

	if open_field := summary_fields.get("open_field"):
		# custom open_filters always override standard notification filters
		if custom_open_filters := summary_fields.get("open_filters"):
			open_sum_filters = {**base_filters, **custom_open_filters}
		else:
			open_sum_filters = open_filters or base_filters
		result["open_sum"] = get_field_sum(doctype, open_sum_filters, open_field)
		result["open_sum_label"] = summary_fields.get("open_label") or open_field
		result["open_sum_fieldtype"] = summary_fields.get("fieldtype", "Float")

	return result


def get_external_links_in_child_tables(
	doctype,
	name,
	fieldname,
	child_doctypes,
	filters,
	summary_fields=None,  # @dokos: summary_fields
):
	"""A filter on a fieldname that several child tables share resolves to whichever of them
	is scanned first, so match the link in any of them and let the client route by name.
	Past the cap the names are left out and the client filters on the field instead."""
	names = []
	for child_doctype in child_doctypes:
		child_names = get_list_unless_timed_out(
			frappe.get_list,
			doctype,
			filters=filters,
			or_filters=[[child_doctype, fieldname, "=", name]],
			limit=LINK_COUNT_LIMIT,
			distinct=True,
			ignore_ifnull=True,
			order_by=None,
			pluck="name",
		)
		if child_names is None:
			return {"doctype": doctype, "fieldname": fieldname, "count": "?", "open_count": 0}
		names = unique(names + child_names)[:LINK_COUNT_LIMIT]
		if len(names) == LINK_COUNT_LIMIT:
			break

	base_filters = {"name": ("in", names)}  # @dokos: reused for the field sums below

	open_filters = None
	open_count = 0
	if names and (open_count_filters := get_filters_for(doctype)):
		open_filters = {**base_filters, **open_count_filters}
		open_count = get_doc_count(doctype, open_filters)

	result = {
		"doctype": doctype,
		"fieldname": fieldname,
		"count": len(names),
		"open_count": open_count,
		# @dokos: Directly go to link if only link
		"docname": names[0] if len(names) == 1 else "",
	}
	if len(names) < LINK_COUNT_LIMIT:
		result["names"] = names

	if names:
		# @dokos: compute field sums when summary_fields is configured
		add_summary_fields(result, doctype, base_filters, open_filters, summary_fields)

	return result


def get_doc_count(
	doctype, filters, with_first_name=False
) -> int | Literal["?"] | tuple[int | Literal["?"], str]:
	docs = get_list_unless_timed_out(
		frappe.get_all, doctype, filters=filters, limit=100, distinct=True, ignore_ifnull=True, order_by=None
	)
	if with_first_name:
		# @dokos: Returns the name of the first document if it's the only match
		# @dokos: to make it easy to directly go to first match
		if docs is None:
			return "?", ""
		return len(docs), (docs[0].name if len(docs) == 1 else "")
	return "?" if docs is None else len(docs)


def get_list_unless_timed_out(get_list, doctype, **kwargs) -> list | None:
	"""Return `get_list(doctype, **kwargs)`, or None if it hits the statement timeout."""
	# a timed out statement aborts the transaction on Postgres, so undo it to keep counting
	frappe.db.savepoint(COUNT_SAVEPOINT)
	try:
		result = get_list(doctype, **kwargs)
	except Exception as e:
		# @dokos: an unknown column/table for one link must not 500 the whole Connections tab
		if not (frappe.db.is_statement_timeout(e) or frappe.db.is_missing_table_or_column(e)):
			raise
		frappe.db.rollback(save_point=COUNT_SAVEPOINT)
		frappe.db.release_savepoint(COUNT_SAVEPOINT)
		return None
	frappe.db.release_savepoint(COUNT_SAVEPOINT)
	return result


def get_field_sum(doctype: str, filters: dict, fieldname: str) -> float:  # @dokos
	"""Get the sum of a numeric field for documents matching the given filters."""
	from frappe.utils import flt

	try:
		result = frappe.get_all(
			doctype,
			filters=filters,
			fields=[{"SUM": fieldname, "as": "total"}],
			limit=1,
			ignore_ifnull=True,
		)
		return flt(result[0].total) if result and result[0].total is not None else 0.0
	except Exception:
		return 0.0


def get_dynamic_link_filters(doctype, links, fieldname):
	"""
	- Updating filters based on dynamic_links specified in the dashboard data.
	- Eg: "dynamic_links": {"fieldname": ["dynamic_fieldvalue", "dynamic_fieldname"]},
	"""
	dynamic_link = links.get("dynamic_links", {}).get(fieldname)

	if not dynamic_link:
		return

	doctype_value, doctype_fieldname = dynamic_link

	meta = frappe.get_meta(doctype)
	if not meta.has_field(doctype_fieldname):
		return

	return {doctype_fieldname: doctype_value}


def notify_mentions(
	ref_doctype, ref_name, content, source_doctype=None, source_name=None, previous_content=None
):
	"""Notify users mentioned in `content`.
	`source_doctype` / `source_name` identify the record the mention was
	written in (e.g. a Comment) when that is not the reference document
	itself.
	"""
	if ref_doctype and ref_name and content:
		mentions = extract_mentions(content)
		if previous_content:
			previous_mentions = extract_mentions(previous_content)
			mentions = [m for m in mentions if m not in previous_mentions]

		if not mentions:
			return

		sender_fullname = get_fullname(frappe.session.user)
		title = get_title(ref_doctype, ref_name)

		recipients = frappe.get_all(
			"User",
			filters={
				"enabled": 1,
				"name": ("in", mentions),
				"user_type": "System User",
				"allowed_in_mentions": 1,
			},
			pluck="name",
		)

		notification_message = _("""{0} mentioned you in a comment in {1} {2}""").format(
			frappe.bold(sender_fullname), frappe.bold(ref_doctype), get_title_html(title)
		)

		notification_doc = {
			"type": "Mention",
			"document_type": ref_doctype,
			"document_name": ref_name,
			"source_doctype": source_doctype,
			"source_name": source_name,
			"subject": notification_message,
			"from_user": frappe.session.user,
			"email_content": content,
		}

		enqueue_create_notification(recipients, notification_doc)


def extract_mentions(txt):
	"""Find all instances of @mentions in the html."""
	from bs4 import BeautifulSoup

	soup = BeautifulSoup(txt, "html.parser")
	emails = []
	for mention in soup.find_all(class_="mention"):
		if mention.get("data-is-group") == "true":
			try:
				user_group = frappe.get_cached_doc("User Group", mention["data-id"])
				emails += [d.user for d in user_group.user_group_members]
			except frappe.DoesNotExistError:
				pass
			continue
		email = mention["data-id"]
		emails.append(email)

	return emails
