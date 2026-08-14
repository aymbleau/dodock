# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE


def resolve_class(*classes):
	if classes and len(classes) == 1:
		classes = classes[0]

	if classes is None:
		return ""
	if classes is False:
		return ""

	if isinstance(classes, list | tuple):
		return " ".join(resolve_class(c) for c in classes).strip()

	if isinstance(classes, dict):
		return " ".join(classname for classname in classes if classes[classname]).strip()

	return classes


def inspect(var, render=True):
	from frappe.utils.jinja import get_jenv

	context = {"var": var}
	if render:
		html = "<pre>{{ var | pprint | e }}</pre>"
	else:
		return ""
	return get_jenv().from_string(html).render(context)


def web_block(template, values=None, **kwargs):
	options = {"template": template, "values": values}
	options.update(kwargs)
	return web_blocks([options])


def web_blocks(blocks):
	import frappe
	from frappe import _, _dict, throw
	from frappe.website.doctype.web_page.web_page import get_web_blocks_html

	web_blocks = []
	for block in blocks:
		if not block.get("template"):
			throw(_("Web Template is not specified"))

		doc = _dict(
			{
				"doctype": "Web Page Block",
				"web_template": block["template"],
				"web_template_values": block.get("values", {}),
				"add_top_padding": 1,
				"add_bottom_padding": 1,
				"add_container": 1,
				"hide_block": 0,
				"css_class": "",
			}
		)
		doc.update(block)
		web_blocks.append(doc)

	out = get_web_blocks_html(web_blocks)

	html = out.html

	if not frappe.flags.web_block_scripts:
		frappe.flags.web_block_scripts = {}
		frappe.flags.web_block_styles = {}

	for template, scripts in out.scripts.items():
		# deduplication of scripts when web_blocks methods are used in web pages
		# see render_dynamic method web_page.py
		if template not in frappe.flags.web_block_scripts:
			for script in scripts:
				html += f"<script data-web-template='{template}'>{script}</script>"
			frappe.flags.web_block_scripts[template] = True

	for template, styles in out.styles.items():
		# deduplication of styles when web_blocks methods are used in web pages
		# see render_dynamic method web_page.py
		if template not in frappe.flags.web_block_styles:
			for style in styles:
				html += f"<style data-web-template='{template}'>{style}</style>"
			frappe.flags.web_block_styles[template] = True

	return html


def get_dom_id(seed=None):
	from frappe import generate_hash

	return "id-" + generate_hash(length=12)


def include_script(path: str, preload=True):
	"""Get path of bundled script files.
	If preload is specified the path will be added to preload headers so browsers can prefetch
	assets."""
	import frappe

	path = bundled_asset(path)

	if preload:
		frappe.local.preload_assets["script"].append(path)

	return f'<script type="text/javascript" src="{path}"></script>'


def include_icons(path: str, preload=True):
	"""Get path of bundled svg icons files.

	If preload is specified the path will be added to preload headers so browsers can prefetch
	assets."""
	path = bundled_asset(path)  # type: ignore

	if preload:
		import frappe

		frappe.local.preload_assets["icons"].append(path)

	return (
		'<script type="text/javascript">fetch(`'
		+ path
		+ '?v=${window._version_number}`, {credentials: "same-origin"}).then((r) => r.text()).then((svg) => {let c = document.getElementById("all-symbols"); c.insertAdjacentHTML("beforeend", svg);});</script>'
	)


def include_style(path, rtl=None, preload=True):
	"""Get path of bundled style files.
	If preload is specified the path will be added to preload headers so browsers can prefetch
	assets."""
	path = bundled_asset(path)

	if preload:
		import frappe

		frappe.local.preload_assets["style"].append(path)

	return f'<link type="text/css" rel="stylesheet" href="{path}">'


def bundled_asset(path, rtl=None):
	from frappe.utils import get_assets_json
	from frappe.website.utils import abs_url

	if ".bundle." in path and not path.startswith("/assets"):
		bundled_assets = get_assets_json()
		if path.endswith(".css") and is_rtl(rtl):
			path = f"rtl_{path}"
		path = bundled_assets.get(path) or path

	return abs_url(path)


def is_rtl(rtl=None):
	if rtl is not None:
		return rtl

	from frappe import local
	from frappe.translate import get_parent_language

	# RTL languages Frappe ships in frappe/geo/languages.csv.
	# Keep this set in sync with rtl_languages in the JavaScript twin at
	# frappe/public/js/frappe/utils/utils.js:is_rtl.
	rtl_languages = {"ar", "fa", "he", "ku", "ps", "ur"}

	lang = local.lang or ""
	parent_lang = get_parent_language(lang) or ""
	return lang in rtl_languages or parent_lang in rtl_languages


# @dokos: dodock bootstraps web translations by inlining them in the page (see
# `frappe/templates/base.html` and `web_form/templates/web_list.html`) instead of fetching
# them from `frappe.translate.get_boot_translations` like upstream frappe does. This jinja
# global has no upstream counterpart — do not drop it when porting upstream changes to this
# module. Introduced by "feat!: Refactor web translations" (v3.28.0).
def js_extend_translations(*args):
	"""Use Object.assign to extend the frappe._messages object with the given arguments.
	Because arguments are a mix of dicts and strings, we cannot use smarter methods like
	directly assigning a single dict using the equal sign.

	Args:
	        *args: A list of dicts or strings.
	        If a dict is passed, it will be JSON encoded.
	        If a string is passed, it will be used as is, assuming it is already JSON encoded.

	Raises:
	        TypeError: If any of the arguments is not a dict or a string.

	Returns:
	        str: A string containing the JavaScript code to extend the frappe._messages object.
	"""

	import json
	import re

	items: list[str] = []

	for arg in args:
		if isinstance(arg, dict):
			items.append(json.dumps(arg, separators=(",", ":"), ensure_ascii=False))
		elif isinstance(arg, str):
			items.append(arg)
		elif arg:
			raise TypeError("js_extend_translations() only accepts dict or str")

	out_js = "frappe._messages = Object.assign(frappe._messages || {}, " + ", ".join(items) + ");"

	# Remove closing script tags from the output, to prevent the enclosing script tag from
	# being closed prematurely when the output is rendered inside a script tag.
	# https://www.w3.org/TR/2011/WD-html5-20110525/syntax.html#end-tags
	out_js = re.sub("</script", "<\\/script", out_js, flags=re.IGNORECASE)

	return out_js
