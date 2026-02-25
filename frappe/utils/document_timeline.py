import frappe
from frappe.desk.form.linked_with import get_child_tables_of_doctypes
from frappe.utils import get_datetime, getdate, now_datetime, nowdate


@frappe.whitelist()
def get_document_timeline(document: str, configuration: str) -> list:
	timeline = []

	doc = frappe.parse_json(document)
	doc_meta = frappe.get_meta(doc.get("doctype"))
	doctype_child_tables = get_child_tables_of_doctypes([doc.get("doctype")])

	doctype_child_tables_names = (
		[ct.get("child_table") for ct in doctype_child_tables.get(doc.get("doctype"))]
		if doctype_child_tables
		else []
	)

	for config in frappe.parse_json(configuration):
		meta = frappe.get_meta(config.get("doctype"))
		fields = [
			f
			for f in [*config.get("fields"), config.get("timeline_date"), config.get("timeline_amount")]
			if meta.has_field(f)
		]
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
						"currency": doc.get("currency"),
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
									"currency": doc.get("currency"),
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
							"currency": doc.get("currency"),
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
					"currency": doc.get("currency"),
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
						"currency": doc.get("currency"),
						"creation": linked_doc.get("creation"),
					}
				)

	timeline_docs = []
	added_docs = set()
	for doc in timeline:
		if (doc["doctype"], doc["docname"]) in added_docs:
			continue

		timeline_docs.append(doc)
		added_docs.add((doc["doctype"], doc["docname"]))

	sorted_timeline = sorted(
		timeline_docs,
		key=lambda x: (getdate(x["date"] or nowdate()), get_datetime(x["creation"] or now_datetime())),
		reverse=True,
	)
	return sorted_timeline
