import json

from .javascript import extract_javascript


def extract(fileobj, *args, **kwargs):
	"""Extract messages from Custom HTML Block JSON files.

	Extracts translation strings from the `script` (JavaScript) and `html` fields.
	"""
	data = json.load(fileobj)

	if not isinstance(data, dict) or data.get("doctype") != "Custom HTML Block":
		return

	block_name = data.get("name", "")

	for field in ("script", "html"):
		code = data.get(field)
		if not code:
			continue

		for lineno, funcname, messages in extract_javascript(code):
			if not messages or not messages[0]:
				continue

			funcname = "gettext"

			if isinstance(messages, tuple):
				if len(messages) == 3 and messages[2]:
					funcname = "pgettext"
					messages = (messages[2], messages[0])
				else:
					messages = messages[0]

			yield lineno, funcname, messages, [f"In Custom HTML Block '{block_name}' ({field})"]
