# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: a count beside a link of the desk sidebar, such as the number of items that need action.

An app declares the method that counts, by link type and link name:

	sidebar_item_counts = {"Page": {"my-page": "my_app.my_module.get_count"}}

The method takes no argument and returns the count for the session user; it checks the permissions
of what it counts. Zero or None shows nothing. The desk asks for the counts after the sidebar is
drawn, so a slow method never delays the desk.

To refresh a count on the open desks, call `publish_change`. It sends no number: each desk asks for
its own."""

import frappe
from frappe.desk.utils import is_item_allowed

HOOK = "sidebar_item_counts"
EVENT = "sidebar_item_count_changed"


def get_counted_links() -> dict[str, list[str]]:
	"""The links that have a count, by link type. In the boot, so the desk asks for nothing else."""
	return {link_type: list(links) for link_type, links in _hooks().items()}


@frappe.whitelist(methods=["GET", "POST"])
def get_counts(links: list | str) -> list[dict]:
	"""The counts of `links` (pairs of link type and link name) for the session user.

	A link without a count method, one the user cannot open and one whose method fails are left out."""
	counts = []
	hooks = _hooks()
	perm_ctx = frappe.new_doc("Workspace")  # the per-user caches `is_item_allowed` reads
	for link_type, link_to in _parse(links):
		methods = hooks.get(link_type, {}).get(link_to)
		if not methods or not is_item_allowed(link_to, link_type, perm_ctx):
			continue
		try:
			# the last app wins, like an override
			count = frappe.get_attr(methods[-1])()
		except frappe.PermissionError:
			frappe.clear_last_message()
			continue
		except Exception:
			frappe.log_error(title=f"Sidebar count of {link_type} {link_to}")
			continue
		counts.append({"link_type": link_type, "link_to": link_to, "count": frappe.utils.cint(count)})
	return counts


def publish_change(link_type: str, link_to: str) -> None:
	"""Ask the open desks that show this link to refresh its count, once the transaction commits."""
	frappe.publish_realtime(EVENT, {"link_type": link_type, "link_to": link_to}, after_commit=True)


def _hooks() -> dict[str, dict[str, list[str]]]:
	return frappe.get_hooks(HOOK) or {}


def _parse(links: list | str) -> set[tuple[str, str]]:
	links = frappe.parse_json(links) or []
	return {
		(link[0], link[1])
		for link in links
		if isinstance(link, list) and len(link) == 2 and all(isinstance(part, str) for part in link)
	}
