# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — build & migration manifests.

package.json, pyproject.toml, and the patches.txt fork patch block.
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path
from typing import ClassVar

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosPackageJson(FrappeTestCase):
	"""@dokos: package.json keeps the Dodock identity and fork-specific frontend deps.

	The datatable bump #39963 replaced the entire ``package.json`` with upstream
	frappe's file, reverting the package name to ``frappe-framework`` and dropping
	dependencies that the fork's bundles still import:
	  - the ``@editorjs/*`` plugin suite -> ``block_editor.bundle.js``
	  - ``@fullcalendar/resource*`` / ``@fullcalendar/adaptive`` -> ``calendar.bundle.js``
	  - ``tabulator-tables`` -> ``report.bundle.js`` / query report grid
	  - the ``**/sass`` resolution (pinned sass across the dep tree)
	A wholesale upstream-manifest port compiles fine but breaks ``yarn build``. This
	guard fails if any of those fork specificities are dropped again.

	Recurrence — the quill-image-resize revert #40651 (revert of upstream commit
	b62694f9e3) was generated against *upstream* frappe's package.json, so applying it
	to the fork re-clobbered the whole manifest back to ``frappe-framework`` identity and
	dropped the same fork deps + ``**/sass`` resolution again. Only the
	``frappe-quill-image-resize`` downgrade (4.0.2 -> ^3.0.9) was the legitimate change;
	everything else was collateral. This guard caught it.
	"""

	@classmethod
	def _load_package_json(cls):
		pkg = Path(frappe.get_app_path("frappe")).parent / "package.json"
		return json.loads(pkg.read_text(encoding="utf-8"))

	def test_package_keeps_dodock_identity(self):
		pkg = self._load_package_json()
		self.assertEqual(
			pkg.get("name"),
			"dodock",
			"@dokos: package.json 'name' must stay 'dodock' — a value of 'frappe-framework' "
			"means the whole manifest was clobbered with upstream's package.json.",
		)

	def test_fork_specific_dependencies_present(self):
		pkg = self._load_package_json()
		deps = pkg.get("dependencies", {})
		for dep, used_by in (
			("@fullcalendar/resource", "calendar.bundle.js"),
			("@fullcalendar/adaptive", "calendar.bundle.js"),
			("@editorjs/table", "block_editor.bundle.js"),
			("@editorjs/header", "block_editor.bundle.js"),
			("tabulator-tables", "report.bundle.js"),
		):
			self.assertIn(
				dep,
				deps,
				f"@dokos: dependency '{dep}' (imported by {used_by}) was dropped from "
				"package.json — the fork build will break.",
			)

	def test_sass_resolution_present(self):
		pkg = self._load_package_json()
		self.assertIn(
			"**/sass",
			pkg.get("resolutions", {}),
			"@dokos: the '**/sass' resolution must stay in package.json (pins sass across "
			"the dependency tree); dropped when the manifest was clobbered with upstream's.",
		)


class TestDokosPyprojectToml(FrappeTestCase):
	"""@dokos: pyproject.toml keeps the fork-specific Python dependencies.

	Upstream frappe does not ship ``googlemaps`` and pins ``Faker`` at ``18.10.1``. The
	fork adds ``googlemaps~=4.10.0`` (``# @dokos``, imported by ``Address.get_coordinates()``)
	and bumps ``Faker`` to ``40.23.0`` (``# @dokos``). Every gunicorn bump is written
	against upstream's manifest and re-clobbers both: #39978 removed googlemaps outright
	(``ImportError`` once the Google Settings geolocation path runs) and downgraded Faker —
	the same regression already fixed twice before (500337439d, e84c866e20). Deps bump
	#40072 kept the Faker version but stripped its ``# @dokos`` marker, so this guard now
	asserts the marker too. It fails if either specificity (dep, version, or marker) is
	dropped again.
	"""

	@classmethod
	def _read_pyproject(cls):
		toml = Path(frappe.get_app_path("frappe")).parent / "pyproject.toml"
		return toml.read_text(encoding="utf-8")

	def test_googlemaps_dependency_present(self):
		# googlemaps is imported by frappe/contacts/doctype/address/address.py
		# (Address.get_coordinates); removing the dep is an ImportError at runtime.
		self.assertRegex(
			self._read_pyproject(),
			r'"googlemaps~=[\d.]+",\s*#\s*@dokos',
			"@dokos: 'googlemaps' (imported by Address.get_coordinates) was dropped from "
			"pyproject.toml — geolocation raises ImportError. Gunicorn bumps keep clobbering "
			"it; keep the '# @dokos' marker.",
		)

	def test_faker_pinned_to_dokos_version(self):
		# The fork pins Faker newer than upstream's 18.10.1 (origin 2a6e47d377).
		# The '# @dokos' marker must survive too: deps bump #40072 kept the version
		# (40.x) but stripped the marker, so the next gunicorn bump (written against
		# upstream's manifest) would silently revert Faker to 18.10.1 with no warning.
		pyproject = self._read_pyproject()
		self.assertRegex(
			pyproject,
			r'"Faker~=[\d.]+",\s*#\s*@dokos',
			"@dokos: the '# @dokos' marker on the 'Faker' pin was dropped — gunicorn bumps "
			"keep clobbering it back to upstream's 18.10.1; keep the marker as the warning.",
		)
		match = re.search(r'"Faker~=(\d+)', pyproject)
		self.assertIsNotNone(match, "@dokos: 'Faker' dependency missing from pyproject.toml.")
		self.assertGreaterEqual(
			int(match.group(1)),
			40,
			"@dokos: 'Faker' was downgraded below the fork's pinned 40.x — a gunicorn bump "
			"clobbered it back to upstream's 18.10.1.",
		)


class TestDokosPatchesTxt(FrappeTestCase):
	"""@dokos: patches.txt keeps the fork-specific ``[pre_model_sync]`` patch block.

	The fork ships a block of ``frappe.patches.dokos.*`` patches wrapped in ``# @dokos``
	markers in the ``[pre_model_sync]`` section. The List Layout port (#40105) added two
	``rename_list_*`` patches immediately above that block; its merge commit (d4e735367d)
	resolved the patches.txt conflict by deleting the *entire* dokos block — 21 patch
	entries. The deletion compiles and existing sites (which already recorded these in the
	Patch Log) are unaffected, so it passes every upstream test — but a fresh install or a
	fresh ``bench migrate`` will silently skip every dokos pre_model_sync migration
	(auto_repeat non-submittable, rrule events, social provider rename, desk shortcuts,
	workspace masters, comment seen reset, navbar links, …). This guard fails if the block
	or its markers are dropped again.
	"""

	# A representative sample of the dokos [pre_model_sync] patches that must run on a
	# fresh migrate. Not exhaustive — enough to discriminate a wholesale block deletion.
	_REQUIRED_PRE_MODEL_SYNC_PATCHES: ClassVar[tuple[str, ...]] = (
		"frappe.patches.dokos.v1_0.make_auto_repeat_non_submittable",
		"frappe.patches.dokos.v1_2.add_rrule_to_events",
		"frappe.patches.dokos.v2_0.rename_frappe_social_provider",
		"frappe.patches.dokos.v2_0.add_masters_to_custom_workspaces",
		"frappe.patches.dokos.v3_0.correct_links_in_navbar",
		"frappe.core.doctype.role.patches.dokos_v3_26_fix_desk_properties",
		"frappe.patches.dokos.v4_0.migrate_from_message_editor_type_to_message_type",
	)

	@classmethod
	def _read_patches_txt(cls):
		return (Path(frappe.get_app_path("frappe")) / "patches.txt").read_text(encoding="utf-8")

	def test_dokos_pre_model_sync_block_present(self):
		txt = self._read_patches_txt()
		pre_model_sync = txt.split("[post_model_sync]", 1)[0]
		missing = [p for p in self._REQUIRED_PRE_MODEL_SYNC_PATCHES if p not in pre_model_sync]
		self.assertFalse(
			missing,
			"@dokos: these dokos [pre_model_sync] patches were dropped from patches.txt: "
			f"{missing}. They will not run on a fresh install / migrate. A merge resolution "
			"likely deleted the '# @dokos' block wedged next to upstream patches — restore it "
			"verbatim (origin: List Layout port #40105 merge d4e735367d clobbered it).",
		)

	def test_dokos_patch_markers_present(self):
		txt = self._read_patches_txt()
		self.assertGreaterEqual(
			txt.count("# @dokos"),
			4,
			"@dokos: patches.txt lost one or more '# @dokos' section markers (expected the "
			"pre_model_sync block's open/close pair plus the post_model_sync pair). A merge "
			"resolution likely deleted a tagged block — restore it verbatim.",
		)

	# Fork-specific [post_model_sync] patches. These carry no '# @dokos' marker (they sit in the
	# plain upstream-looking v16_0 run of the file), which is exactly why the if_owner port
	# (#40291, commit b0a3f28f28) deleted seven of them as collateral while appending its own
	# single line — a fresh migrate would then never build the workspace sidebar, never create
	# the SQLite sequence table, and never backfill the notification log.
	_REQUIRED_POST_MODEL_SYNC_PATCHES: ClassVar[tuple[str, ...]] = (
		"frappe.patches.v16_0.backfill_notification_log_title_description",
		"frappe.patches.v16_0.backfill_notification_email_type_preferences",
		"frappe.patches.v16_0.backfill_notification_log_app",
		"execute:frappe.db.create_sequence_table()",
		"frappe.patches.v16_0.migrate_workspace_sidebar_to_workspace",
		"frappe.patches.v16_0.populate_workspace_sidebar_from_shortcuts",
		"frappe.desk.doctype.workspace.patches.set_standard_flag",
	)

	def test_dokos_post_model_sync_patches_present(self):
		txt = self._read_patches_txt()
		post_model_sync = txt.split("[post_model_sync]", 1)[1]
		missing = [p for p in self._REQUIRED_POST_MODEL_SYNC_PATCHES if p not in post_model_sync]
		self.assertFalse(
			missing,
			"@dokos: these dokos [post_model_sync] patches were dropped from patches.txt: "
			f"{missing}. They will not run on a fresh install / migrate (no workspace sidebar, "
			"no SQLite sequence table, no notification-log backfill). A port appending its own "
			"patch to the tail of the file likely clobbered them — restore them verbatim "
			"(origin: if_owner port #40291 commit b0a3f28f28 deleted all seven).",
		)

	def test_patches_txt_ends_with_newline(self):
		"""A stripped trailing newline makes every future patch append a conflicting diff hunk."""
		self.assertTrue(
			self._read_patches_txt().endswith("\n"),
			"@dokos: patches.txt lost its trailing newline — the next patch appended to the tail "
			"will collide with the last entry in every merge. Restore it.",
		)
