import frappe
from frappe.desk.form.linked_with import get_child_tables_of_doctypes
from frappe.utils import get_datetime, getdate, now_datetime, nowdate


@frappe.whitelist()
def get_document_timeline(document: str | dict, configuration: str | list) -> list:
	timeline = []

	doc = frappe.parse_json(document)
	parsed_configuration: list = frappe.parse_json(configuration)
	doc_meta = frappe.get_meta(doc.get("doctype"))
	doctype_child_tables = get_child_tables_of_doctypes([doc.get("doctype")])

	doctype_child_tables_names = (
		[ct.get("child_table") for ct in doctype_child_tables.get(doc.get("doctype"))]
		if doctype_child_tables
		else []
	)

	for config in parsed_configuration:
		if not frappe.has_permission(config.get("doctype"), "read"):
			continue

		meta = frappe.get_meta(config.get("doctype"))
		fields = [
			f
			for f in [
				*config.get("fields"),
				config.get("timeline_date"),
				config.get("timeline_amount"),
				config.get("timeline_amount_with_tax"),  # @dokos
			]
			if meta.has_field(f)
		]

		# Include fields needed for timeline_image and timeline_title
		for extra_key in ("timeline_image", "timeline_title"):
			extra = config.get(extra_key)
			if not extra:
				continue
			field_name = extra.split(".", 1)[0] if "." in extra else extra
			if meta.has_field(field_name) and field_name not in fields:
				fields.append(field_name)

		fields_to_fetch = [*fields, "name", "creation", "docstatus"]

		if meta.has_field("currency"):
			fields_to_fetch.append("currency")

		if config.get("doctype") == doc.get("doctype"):
			timeline.append(
				{
					"doctype": doc.get("doctype"),
					"docname": doc.get("name"),
					"data": {field: doc.get(field) for field in fields_to_fetch},
					"date": doc.get(config.get("timeline_date")),
					"amount": doc.get(config.get("timeline_amount")) if config.get("timeline_amount") else "",
					"currency": doc.get("currency"),
					"creation": doc.get("creation"),
				}
			)

		elif (link_field_doctype := config.get("link_field_doctype")) and (
			link_source_doctype := config.get("link_source_doctype")
		):
			parent_dt = frappe.qb.DocType(config.get("doctype"))
			child_dt = frappe.qb.DocType(link_field_doctype)
			source_child_dt = frappe.qb.DocType(link_source_doctype)

			if config.get("link_direction") == "reverse":
				query = (
					frappe.qb.from_(parent_dt)
					.inner_join(child_dt)
					.on(parent_dt.name == child_dt[config.get("link_source_field")])
					.inner_join(source_child_dt)
					.on(child_dt.parent == source_child_dt[config.get("link_field")])
					.where(source_child_dt.parent == doc.get("name"))
				)
			else:
				query = (
					frappe.qb.from_(parent_dt)
					.inner_join(child_dt)
					.on(parent_dt.name == child_dt.parent)
					.inner_join(source_child_dt)
					.on(source_child_dt.parent == child_dt[config.get("link_field")])
					.where(source_child_dt[config.get("link_source_field")] == doc.get("name"))
				)

			query = (
				query.select(parent_dt.name, parent_dt.creation)
				.select(parent_dt[config.get("timeline_date")])
				.select(parent_dt.name.as_("docname"))
			)

			if config.get("doctype") == "Sales Invoice":
				query = query.select(child_dt.parenttype, child_dt.parent)
			else:
				# General case for getting parent
				query = query.select(parent_dt.name.as_("parent"))

			for field in fields_to_fetch:
				query = query.select(parent_dt[field])

			linked_docs = query.run(as_dict=True)

			for linked_doc in linked_docs:
				timeline.append(
					{
						"doctype": linked_doc.get("parenttype") or config.get("doctype"),
						"docname": linked_doc.get("docname"),
						"data": linked_doc,
						"date": linked_doc.get(config.get("timeline_date")),
						"amount": linked_doc.get(config.get("timeline_amount"))
						if config.get("timeline_amount")
						else "",
						"currency": linked_doc.get("currency") or doc.get("currency"),
						"creation": linked_doc.get("creation"),
					}
				)

		elif link_field_doctype := config.get("link_field_doctype"):
			if link_field_doctype in doctype_child_tables_names:
				child_table_field_obj = next(
					ct
					for ct in doctype_child_tables.get(doc.get("doctype"))
					if ct.get("child_table") == link_field_doctype
				)
				if ct_field := child_table_field_obj.get("fieldname"):
					for row in doc.get(ct_field):
						if row.get(config.get("link_field")) and (
							linked_doc := frappe.db.get_value(
								config.get("doctype"),
								row.get(config.get("link_field")),
								fields_to_fetch,
								as_dict=True,
							)
						):
							timeline.append(
								{
									"doctype": config.get("doctype"),
									"docname": linked_doc.get("name"),
									"data": linked_doc,
									"date": linked_doc.get(config.get("timeline_date")),
									"amount": linked_doc.get(config.get("timeline_amount"))
									if config.get("timeline_amount")
									else "",
									"currency": linked_doc.get("currency") or doc.get("currency"),
									"creation": linked_doc.get("creation"),
								}
							)

			else:
				parent_dt = frappe.qb.DocType(config.get("doctype"))
				child_dt = frappe.qb.DocType(link_field_doctype)

				query = (
					frappe.qb.from_(parent_dt)
					.left_join(child_dt)
					.on(parent_dt.name == child_dt.parent)
					.select(parent_dt.name, parent_dt.creation)
					.select(parent_dt[config.get("timeline_date")])
					.select(child_dt.parenttype, child_dt.parent)
					.where(child_dt.parenttype == config.get("doctype"))
					.where(child_dt[config.get("link_field")] == doc.get("name"))
				)
				for field in fields_to_fetch:
					query = query.select(parent_dt[field])

				linked_docs = query.run(as_dict=True)

				for linked_doc in linked_docs:
					timeline.append(
						{
							"doctype": linked_doc.get("parenttype"),
							"docname": linked_doc.get("parent"),
							"data": linked_doc,
							"date": linked_doc.get(config.get("timeline_date")),
							"amount": linked_doc.get(config.get("timeline_amount"))
							if config.get("timeline_amount")
							else "",
							"currency": linked_doc.get("currency") or doc.get("currency"),
							"creation": linked_doc.get("creation"),
						}
					)

		elif config.get("link_field") and doc_meta.has_field(config["link_field"]):
			if not doc.get(config["link_field"]):
				continue

			linked_doc = frappe.db.get_value(
				config.get("doctype"), doc.get(config["link_field"]), fields_to_fetch, as_dict=True
			)
			timeline.append(
				{
					"doctype": config.get("doctype"),
					"docname": linked_doc.get("name"),
					"data": linked_doc,
					"date": linked_doc.get(config.get("timeline_date")),
					"amount": linked_doc.get(config.get("timeline_amount"))
					if config.get("timeline_amount")
					else "",
					"currency": linked_doc.get("currency") or doc.get("currency"),
					"creation": linked_doc.get("creation"),
				}
			)

		elif config.get("link_field") and config["link_field"] not in doc:
			for linked_doc in frappe.get_all(
				config.get("doctype"), filters={config["link_field"]: doc["name"]}, fields=fields_to_fetch
			):
				timeline.append(
					{
						"doctype": config.get("doctype"),
						"docname": linked_doc.get("name"),
						"data": linked_doc,
						"date": linked_doc.get(config.get("timeline_date")),
						"amount": linked_doc.get(config.get("timeline_amount"))
						if config.get("timeline_amount")
						else "",
						"currency": linked_doc.get("currency") or doc.get("currency"),
						"creation": linked_doc.get("creation"),
					}
				)

	source_doc = (doc.get("doctype"), doc.get("name"))
	timeline_docs = []
	added_docs = set()
	for entry in timeline:
		entry_key = (entry["doctype"], entry["docname"])
		if entry_key in added_docs:
			continue

		# The timeline client loads every entry, so one unreadable document would break the whole timeline
		if entry_key != source_doc and not frappe.has_permission(
			entry["doctype"], "read", doc=entry["docname"]
		):
			continue

		timeline_docs.append(entry)
		added_docs.add(entry_key)

	sorted_timeline = sorted(
		timeline_docs,
		key=lambda x: (getdate(x["date"] or nowdate()), get_datetime(x["creation"] or now_datetime())),
		reverse=True,
	)

	title_fields = {
		c["doctype"]: c["timeline_title"] for c in parsed_configuration if c.get("timeline_title")
	}
	for entry in sorted_timeline:
		title_field = title_fields.get(entry["doctype"])
		entry["title"] = (title_field and entry["data"].get(title_field)) or entry["docname"]

	_resolve_timeline_amounts_with_tax(sorted_timeline, parsed_configuration)  # @dokos
	_resolve_timeline_images(sorted_timeline, parsed_configuration)

	return sorted_timeline


# @dokos: a card can show the amount including taxes next to the main (net) amount
def _resolve_timeline_amounts_with_tax(timeline: list, configuration: list) -> None:
	"""Set `amount_with_tax` on the entries whose config declares a `timeline_amount_with_tax` field."""
	with_tax_fields = {
		c["doctype"]: c["timeline_amount_with_tax"]
		for c in configuration
		if c.get("timeline_amount_with_tax")
	}
	for entry in timeline:
		if field := with_tax_fields.get(entry["doctype"]):
			entry["amount_with_tax"] = entry["data"].get(field)


def _resolve_timeline_images(timeline: list, configuration: list) -> None:
	"""Resolve timeline_image configs into image URLs, batching lookups per doctype."""
	for config in configuration:
		image_spec = config.get("timeline_image")
		if not image_spec:
			continue

		entries = [e for e in timeline if e["doctype"] == config.get("doctype")]
		if not entries:
			continue

		if "." not in image_spec:
			for entry in entries:
				if image_value := entry["data"].get(image_spec):
					entry["image"] = image_value
			continue

		link_field, target_field = image_spec.split(".", 1)
		link_field_meta = frappe.get_meta(config["doctype"]).get_field(link_field)
		if not link_field_meta or link_field_meta.fieldtype != "Link":
			continue

		link_values = {e["data"].get(link_field) for e in entries if e["data"].get(link_field)}
		if not link_values:
			continue

		images = {
			row.name: row.get(target_field)
			for row in frappe.get_all(
				link_field_meta.options,
				filters={"name": ["in", list(link_values)]},
				fields=["name", target_field],
			)
		}

		for entry in entries:
			if image_value := images.get(entry["data"].get(link_field)):
				entry["image"] = image_value
