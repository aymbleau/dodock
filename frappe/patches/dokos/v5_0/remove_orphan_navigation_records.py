import glob
import os

import click

import frappe

# Both shapes are accepted when resolving what a generated icon points at: `Workspace Sidebar` is
# being folded into `Workspace`, so an icon created before the merge may legitimately point at a
# name that now only exists as a workspace.
WORKSPACE_LINK_TYPES = ("Workspace", "Workspace Sidebar")


def execute():
	"""Delete navigation records for app content that no longer exists on disk.

	Long-lived sites still show desktop icons, sidebars and workspaces that were removed from the
	app code long ago (Tools, Settings, Customization, Retail, Stock Data, Purchasing Flow...).
	`frappe.model.sync.remove_orphan_entities` runs on every migrate and is meant to collect
	exactly these, but its `Workspace` filter requires a non-empty `app` column, and the
	workspaces produced by `migrate_workspace_sidebar_to_workspace` carry a `module` and no `app`
	-- so they were never even queried. Their sidebars and icons are generated rather than
	shipped as files, so no file-existence sweep collects those either.

	The rule applied here is "app-shipped, but no file left". A record is only touched when an
	*installed app that is present on the bench* owns it, so that a missing file actually proves
	the record is stale; anything user-authored, or belonging to an app whose files cannot be
	looked at, is left alone. Re-running is a no-op: everything is keyed off current state.

	Finally, `app` is back-filled on the surviving app-shipped workspaces. Nothing here changes
	the framework, so the built-in sweep keeps requiring `app is set` -- populating the column is
	what lets it see these rows on subsequent migrates instead of skipping them forever.
	"""
	if not frappe.db.exists("DocType", "Workspace"):
		return

	module_app = get_module_app_map()
	installed_apps = set(module_app.values())

	orphans = get_orphan_workspaces(module_app)
	deleted = [name for name in orphans if delete_workspace(name)]
	click.secho(f"Removed {len(deleted)} orphan workspace(s)", fg="green" if deleted else None)

	removed_icons = remove_stranded_desktop_icons(module_app, installed_apps)
	click.secho(f"Removed {removed_icons} stranded desktop icon(s)", fg="green" if removed_icons else None)

	backfilled = backfill_workspace_app(module_app)
	click.secho(f"Back-filled `app` on {backfilled} workspace(s)", fg="green" if backfilled else None)

	frappe.db.commit()  # nosemgrep


def get_module_app_map() -> dict[str, str]:
	"""Return ``{module: app}`` for modules whose files this bench can actually look at.

	A module missing from this map means no file *can* be found for a record carrying it -- the
	`Module Def` is site-local (`custom = 1`), its `app_name` is blank, or the app is installed
	but absent from the bench -- so a missing file proves nothing and the record must survive.
	`_ensure_on_bench` matters here: `frappe.get_app_path` raises for an app that is not on the
	bench, and this runs inside migrate, where that would abort the whole upgrade.
	"""
	installed = set(frappe.get_installed_apps(_ensure_on_bench=True))
	return {
		d.name: d.app_name
		for d in frappe.get_all("Module Def", filters={"custom": 0}, fields=["name", "app_name"])
		if d.app_name in installed
	}


def get_owning_app(row, module_app: dict[str, str]) -> str | None:
	"""Return the app that ships ``row``, or ``None`` when nothing on disk can account for it.

	`app` is authoritative when set. When it is empty the module is the fallback: `Workspace`
	derives `app` from `module` the same way (`get_module_app`), so a record carrying a module of
	an installed app *would* carry that app had it ever been saved through the controller. A
	record with neither is user-authored -- `new_page()` never assigns `module` -- and is never
	a candidate.
	"""
	if row.get("app"):
		return row["app"] if row["app"] in set(module_app.values()) else None
	if row.get("module"):
		return module_app.get(row["module"])
	return None


def get_workspace_file_names() -> set[str]:
	"""Return the names of every workspace shipped as `<app>/<module>/workspace/<name>/<name>.json`.

	Mirrors `frappe.model.sync.create_entity_file_map(["Workspace"])`, but iterating only the apps
	that are on the bench so a phantom entry in `installed_apps` cannot break the migrate.
	"""
	from frappe.modules.import_file import read_doc_from_file

	names = set()
	for app in frappe.get_installed_apps(_ensure_on_bench=True):
		app_path = frappe.get_app_path(app)
		for file in glob.glob(os.path.join(app_path, "**", "workspace", "**", "*.json"), recursive=True):
			workspace_json = read_doc_from_file(file)
			if isinstance(workspace_json, dict):
				names.add(workspace_json.get("name"))
			elif isinstance(workspace_json, list) and workspace_json:
				names.add(workspace_json[0].get("name"))

	return names


def get_orphan_workspaces(module_app: dict[str, str]) -> list[str]:
	"""Return the names of public, app-shipped workspaces with no backing file left."""
	file_names = get_workspace_file_names()

	return [
		row.name
		for row in frappe.get_all(
			"Workspace",
			filters={"public": 1, "module": ["is", "set"], "for_user": ["in", ["", None]]},
			fields=["name", "module", "app"],
		)
		if row.name not in file_names and get_owning_app(row, module_app)
	]


def delete_workspace(name: str) -> bool:
	"""Delete a workspace and the records generated alongside it. Return whether it went.

	The cascade is spelled out here because `Workspace.on_trash` gates `delete_sidebar()` and
	`delete_desktop_icon()` on `if not self.module:` -- and every workspace reaching this function
	has a module, so none of it would fire. The sidebar and the icon are generated rather than
	file-backed, which is precisely why they outlive the code that created them.
	"""
	title = frappe.db.get_value("Workspace", name, "title") or name
	try:
		# Flatten the subtree rather than reparenting it to the orphan's own `parent_page`: a
		# workspace being removed is normally a root, and silently grafting its children
		# somewhere else is harder to notice than finding them at top level.
		for child in frappe.get_all("Workspace", filters={"parent_page": name}, pluck="name"):
			frappe.db.set_value("Workspace", child, "parent_page", "", update_modified=False)

		for sidebar in {title, name}:
			frappe.delete_doc_if_exists("Workspace Sidebar", sidebar, force=1)

		for icon in get_linked_desktop_icons(name, title):
			frappe.delete_doc_if_exists("Desktop Icon", icon, force=1)

		if frappe.db.exists("DocType", "Workspace Customization"):
			frappe.delete_doc_if_exists("Workspace Customization", name)

		frappe.delete_doc("Workspace", name, force=True, ignore_missing=True)
		# Committed per workspace so a failure further down the list cannot roll back the
		# deletions that already succeeded.
		frappe.db.commit()  # nosemgrep
		click.secho(f"Deleted orphan Workspace '{name}'")
		return True
	except Exception as e:
		frappe.db.rollback()
		click.secho(f"Failed to delete orphan Workspace '{name}'", fg="red")
		click.secho(str(e))
		frappe.log_error(
			title="Orphan workspace removal failed", reference_doctype="Workspace", reference_name=name
		)
		return False


def get_linked_desktop_icons(name: str, title: str) -> set[str]:
	"""Return icons for a workspace, both those named after it and those linking to it."""
	icons = {name, title}
	icons.update(
		frappe.get_all(
			"Desktop Icon",
			filters={"link_to": ["in", sorted(icons)], "link_type": ["in", list(WORKSPACE_LINK_TYPES)]},
			pluck="name",
		)
	)
	return icons


def remove_stranded_desktop_icons(module_app: dict[str, str], installed_apps: set[str]) -> int:
	"""Delete icons whose app, file or target is gone. Return how many were removed.

	`Desktop Icon` has no `module` field, so ownership can only come from `app`. Standard icons
	are shipped as `<app>/desktop_icon/<name>.json` and are judged on file existence; generated
	ones never had a file, so they are judged on whether the thing they point at still exists.
	"""
	removed = 0
	for row in frappe.get_all(
		"Desktop Icon", fields=["name", "app", "icon_type", "link_type", "link_to", "standard"]
	):
		reason = get_stranded_icon_reason(row, module_app, installed_apps)
		if not reason:
			continue
		try:
			frappe.delete_doc("Desktop Icon", row.name, force=True, ignore_missing=True)
			frappe.db.commit()  # nosemgrep
			click.secho(f"Deleted Desktop Icon '{row.name}' ({reason})")
			removed += 1
		except Exception as e:
			frappe.db.rollback()
			click.secho(f"Failed to delete Desktop Icon '{row.name}'", fg="red")
			click.secho(str(e))
			frappe.log_error(
				title="Stranded desktop icon removal failed",
				reference_doctype="Desktop Icon",
				reference_name=row.name,
			)

	return removed


def get_stranded_icon_reason(row, module_app: dict[str, str], installed_apps: set[str]) -> str | None:
	"""Return why ``row`` is stranded, or ``None`` to keep it."""
	from frappe.model.sync import check_if_record_exists

	if row.get("standard"):
		app = get_owning_app(row, module_app)
		if not app:
			# The app is not installed or not on the bench, so no file can be found for this
			# icon either way and its absence proves nothing.
			return None
		if check_if_record_exists("app", frappe.get_app_path(app), "Desktop Icon", row.name):
			return None
		return f"no backing file under {app}/desktop_icon/"

	if row.get("icon_type") == "App":
		# Generated by `create_desktop_icons_from_installed_apps`; it belongs as long as its app does.
		return None if row.get("app") in installed_apps else f"app '{row.get('app') or ''}' is not installed"

	target = row.get("link_to")
	if row.get("link_type") not in WORKSPACE_LINK_TYPES or not target:
		# `External` icons point at a URL, and an icon with no link has nothing to dangle from.
		return None

	for doctype in WORKSPACE_LINK_TYPES:
		if frappe.db.exists("DocType", doctype) and frappe.db.exists(doctype, target):
			return None

	return f"'{target}' no longer exists as a Workspace or Workspace Sidebar"


def backfill_workspace_app(module_app: dict[str, str]) -> int:
	"""Populate the empty `app` column on app-shipped workspaces. Return how many were written.

	Runs last, so the workspaces just deleted are not written to first. Only rows whose module
	belongs to an installed app are touched, which is the same derivation `Workspace.validate`
	applies -- a user-authored workspace has no module and is never reached.
	"""
	rows = frappe.get_all(
		"Workspace",
		filters={"public": 1, "module": ["is", "set"], "app": ["in", ["", None]]},
		fields=["name", "module"],
	)

	backfilled = 0
	for row in rows:
		if app := module_app.get(row.module):
			# `set_value` rather than the controller: `validate` would re-export and re-normalise
			# the whole document, and the only thing that needs correcting is this column.
			frappe.db.set_value("Workspace", row.name, "app", app, update_modified=False)
			backfilled += 1

	return backfilled
