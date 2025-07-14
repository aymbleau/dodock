import json
import re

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
		if chart.get("label")
	)
	yield from (
		(None, "_", number_card.get("label"), [f"Label of a number card in the {workspace_name} Workspace"])
		for number_card in data.get("number_cards", [])
		if number_card.get("label")
	)
	yield from (
		(
			None,
			"_",
			link.get("label"),
			[f"Label of a {link.get('type')} in the {workspace_name} Workspace"],
		)
		for link in data.get("links", [])
		if link.get("label")
	)
	yield from (
		(
			None,
			"_",
			link.get("description"),
			[f"Description of a {link.get('type')} in the {workspace_name} Workspace"],
		)
		for link in data.get("links", [])
		if link.get("description")
	)
	yield from (
		(
			None,
			"_",
			shortcut.get("label"),
			[f"Label of a shortcut in the {workspace_name} Workspace"],
		)
		for shortcut in data.get("shortcuts", [])
		if shortcut.get("label")
	)
	yield from (
		(
			None,
			"_",
			shortcut.get("format"),
			[f"Count format of shortcut in the {workspace_name} Workspace"],
		)
		for shortcut in data.get("shortcuts", [])
		if shortcut.get("format")
	)
	yield from (
		(
			None,
			"_",
			quick_list.get("label"),
			[f"Label of a quick_list in the {workspace_name} Workspace"],
		)
		for quick_list in data.get("quick_lists", [])
		if quick_list.get("label")
	)

	content = json.loads(data.get("content", "[]"))
	for item in content:
		item_type = item.get("type")
		if item_type in ("header", "paragraph") and strip_html_tags(item.get("data", {}).get("text")):
			yield (
				None,
				"_",
				strip_html_tags(item.get("data", {}).get("text")),
				[f"{item_type.title()} text in the {workspace_name} Workspace"],
			)

		if item_type in ("header", "paragraph") and strip_html_tags(
			item.get("data", {}).get("text")
		):  # @dokos
			if match := re.search(r"([\u0000-\u007F]+)", strip_html_tags(item.get("data", {}).get("text"))):
				txt = match[0].strip()
			else:
				txt = strip_html_tags(item.get("data", {}).get("text"))
				yield (
					None,
					"_",
					txt,
					[f"{item_type.title()} text in the {workspace_name} Workspace"],
				)
