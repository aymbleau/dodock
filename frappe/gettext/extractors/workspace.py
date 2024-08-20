import json

import frappe
from frappe.utils import strip_html_tags

def extract(fileobj, *args, **kwargs):
	"""
	Extract messages from DocType JSON files. To be used to babel extractor
	:param fileobj: the file-like object the messages should be extracted from
	:rtype: `iterator`
	"""
	data = json.load(fileobj)

	if isinstance(data, list):
		return

	if data.get("doctype") != "Workspace":
		return

	workspace_name = data.get("title")  # @dokos

	yield None, "_", workspace_name, ["Name of a Workspace"]
	yield from (
		(None, "_", chart.get("label"), [f"Label of a chart in the {workspace_name} Workspace"])
		for chart in data.get("charts", [])
	)
	yield from (
		(None, "_", number_card.get("label"), [f"Label of a number card in the {workspace_name} Workspace"])
		for number_card in data.get("number_cards", [])
	)
	yield from (
		(
			None,
			"_",
			link.get("label"),
			[f"Label of a {link.get('type')} in the {workspace_name} Workspace"],
		)
		for link in data.get("links", [])
	)
	yield from (
		(
			None,
			"_",
			link.get("description"),
			[f"Description of a {link.get('type')} in the {workspace_name} Workspace"],
		)
		for link in data.get("links", [])
	)
	yield from (
		(
			None,
			"_",
			shortcut.get("label"),
			[f"Label of a shortcut in the {workspace_name} Workspace"],
		)
		for shortcut in data.get("shortcuts", [])
	)
	yield from (
		(
			None,
			"_",
			shortcut.get("format"),
			[f"Count format of shortcut in the {workspace_name} Workspace"],
		)
		for shortcut in data.get("shortcuts", [])
	)
	yield from (
		(
			None,
			"_",
<<<<<<< HEAD
			shortcut.get("label"),
			[f"Label of a quick list in the {workspace_name} Workspace"],
		)
		for shortcut in data.get("quick_lists", [])
	)
=======
			quick_list.get("label"),
			[f"Label of a quick list in the {workspace_name} Workspace"],
		)
		for quick_list in data.get("quick_lists", [])
	)

	workspace_content = frappe.parse_json(data.get("content"))
	yield from (
		(
			None,
			"_",
			strip_html_tags(content.get("data", {}).get("text")),
			[f"Workspace header for {workspace_name} Workspace"],
		)
		for content in workspace_content if content.get("type") == "header" and content.get("data", {}).get("text")
	)
>>>>>>> dc104dca2a (feat: extractors for web forms, web templates and workspace content)
