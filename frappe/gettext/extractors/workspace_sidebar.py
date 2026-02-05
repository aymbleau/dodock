import json


def extract(fileobj, *args, **kwargs):
	"""
	Extract messages from DocType JSON files. To be used to babel extractor
	:param fileobj: the file-like object the messages should be extracted from
	:rtype: `iterator`
	"""
	data = json.load(fileobj)

	if isinstance(data, list):
		return

	if data.get("doctype") != "Workspace Sidebar":
		return

	workspace_name = data.get("title")  # @dokos

	yield None, "_", workspace_name, ["Name of a Workspace"]
	yield from (
		(None, "_", item.get("label"), [f"Label of an item in the {workspace_name} Workspace"])
		for item in data.get("items", [])
		if item.get("label")
	)
