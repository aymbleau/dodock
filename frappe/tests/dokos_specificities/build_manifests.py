# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — build & migration manifests.

package.json, pyproject.toml, the patches.txt fork patch block, and the rtlcss
control directives the asset build depends on.
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import ast
import json
import os
import re
from pathlib import Path
from typing import ClassVar

import yaml

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosPackageJson(FrappeTestCase):
	"""@dokos: package.json keeps the Dodock identity and fork-specific frontend deps.

	The datatable bump #39963 replaced the entire ``package.json`` with upstream
	frappe's file, reverting the package name to ``frappe-framework`` and dropping
	dependencies that the fork's bundles still import:
	  - the ``@editorjs/*`` plugin suite -> ``block_editor.bundle.js``
	  - ``@fullcalendar/resource*`` / ``@fullcalendar/adaptive`` -> ``calendar.bundle.js``
	  - the ``**/sass`` resolution (pinned sass across the dep tree)
	A wholesale upstream-manifest port compiles fine but breaks ``yarn build``. This
	guard fails if any of those fork specificities are dropped again.

	Recurrence — the quill-image-resize revert #40651 (revert of upstream commit
	b62694f9e3) was generated against *upstream* frappe's package.json, so applying it
	to the fork re-clobbered the whole manifest back to ``frappe-framework`` identity and
	dropped the same fork deps + ``**/sass`` resolution again. Only the
	``frappe-quill-image-resize`` downgrade (4.0.2 -> ^3.0.9) was the legitimate change;
	everything else was collateral. This guard caught it.

	Third recurrence — the sass-embedded port #41163, same cause again: generated against
	upstream's manifest, so it re-clobbered the identity, the fork deps and the ``**/sass``
	resolution, loosened every fork pin (``highlight.js`` 11 -> 10, ``@popperjs/core``,
	``pinia``, ``plyr``, ``qz-tray``, ``vue``, ``vue-router``) and added upstream-only
	``@sentry/browser``. Only three dependency edits were the PR's own: dropping
	``@frappe/esbuild-plugin-postcss2``, adding ``sass-embedded`` and adding ``less``.

	Fourth recurrence — the autoprefixer drop #41164, identical cause. Only removing the
	``autoprefixer`` dependency was the PR's own change; the identity, the fork deps, the
	``**/sass`` resolution and every fork pin were collateral again. The pins are the part
	no test covered: the three guards above all passed on the loosened manifest, because
	loosening ``sass`` "1.69.5" -> "^1.63.0" or ``highlight.js`` ^11 -> ^10 keeps the key
	present. ``test_fork_pins_not_loosened`` closes that gap.

	Fifth recurrence — the cssnano / unused-deps drop #41167, same cause once more. Only
	four dependency removals were the PR's own (``cssnano``, ``@vue/component-compiler``,
	``touch``, ``vue-router`` — none referenced by any fork bundle). It also exposed the
	remaining hole: ``yarn.lock`` was taken from upstream frappe wholesale too. Every
	guard above reads *package.json* only, so a correct manifest paired with upstream's
	lockfile passes them all while ``yarn install`` resolves the fork's deps to upstream's
	versions — or fails to resolve the fork-only ones at all. ``test_yarn_lock_*`` below
	close that gap: the lockfile must actually cover the fork deps and honour the pins.

	Sixth recurrence — the datatable 1.20.7 bump #41179, same cause yet again. Only the
	``frappe-datatable`` 1.20.5 -> 1.20.7 bump (package.json + yarn.lock entry) was the
	PR's own change; the identity, fork deps, ``**/sass`` resolution and every fork pin
	were collateral. The guards above (7 failures) caught it before it reached develop.

	Seventh recurrence — the esbuild 0.28.1 bump #39934, same cause once more (7 failures).
	Only the ``esbuild`` ^0.28.0 -> ^0.28.1 bump was the PR's own change. It also showed the
	*inverse* of the dropped-deps hole: the clobber re-introduced the upstream-only
	dependencies the fork had deliberately removed (``autoprefixer`` #41164, and
	``cssnano`` / ``@vue/component-compiler`` / ``touch`` / ``vue-router`` #41167), which no
	guard covered — every test above only asserts that things are *present*, never that a
	removal stuck. ``test_dropped_upstream_dependencies_not_reintroduced`` closes that gap.

	Eighth recurrence — the launch-editor 2.14.1 bump #40035, same cause again (8 failures,
	no new gap: every element of the clobber was already covered). Only the ``launch-editor``
	^2.2.1 -> ^2.14.1 bump plus its ``yarn.lock`` entry was the PR's own change; the identity,
	fork deps, ``**/sass`` resolution, every fork pin and the ``@sentry/browser`` re-add were
	collateral. Dependabot bumps are generated against upstream's manifest by construction, so
	*every* ``build(deps)`` port arrives pre-clobbered — audit the manifest diff, never the
	changelog.

	Ninth recurrence — the datatable 1.21.1 bump #43030, same cause once more (8 failures).
	Only the ``frappe-datatable`` 1.20.7 -> 1.21.1 bump plus its ``yarn.lock`` entry was the
	PR's own change; ``yarn.lock`` was otherwise untouched, so package.json alone was clobbered.
	It exposed one last hole: deps the fork keeps on a *caret range* whose floor it raised above
	upstream's. ``test_fork_pins_not_loosened`` only looks at exactly-pinned deps and
	``test_highlight_js_not_downgraded`` covers one dep by hand, so ``@popperjs/core``
	^2.11.8 -> ^2.11.2 and ``qz-tray`` ^2.2.3 -> ^2.0.8 sailed through every guard.
	``test_fork_range_floors_not_lowered`` generalises the highlight.js check to the whole set.

	Tenth recurrence — the datatable 1.21.2 bump #43225, same cause (10 failures, no new gap).
	Only the ``frappe-datatable`` 1.21.1 -> 1.21.2 bump plus its ``yarn.lock`` entry was the
	PR's own change; package.json alone was clobbered, and the range-floor guard added for the
	ninth recurrence caught the ``@popperjs/core`` / ``qz-tray`` / ``highlight.js`` floors.

	Eleventh recurrence — the kanban v2 feature port #41412: not a build-tooling PR at all, so
	any port that adds a frontend dependency arrives pre-clobbered too. Only adding
	``@atlaskit/pragmatic-drag-and-drop`` (+ its three transitive ``yarn.lock`` entries) was
	the PR's own change; package.json *and* yarn.lock (``@babel/parser`` 7.29.7 -> 7.23.4,
	``@babel/types`` dropped) were otherwise clobbered.

	Twelfth recurrence — the CI ui-spec impact-map port #44944 (10 failures, no new gap): a
	``ci:`` PR, so CI changes can carry the clobber too. Only adding the ``source-map-js``
	devDependency (imported by ``playwright/support/coverage.js``) was the PR's own change.

	Thirteenth recurrence — the quill image resize port #48141 (!13573): only removing
	``frappe-quill-image-resize`` (+ its quill v1 lockfile entries) was the PR's own change;
	package.json and yarn.lock (``qz-tray`` 2.2.6 -> 2.2.3) were otherwise clobbered.
	"""

	# Dependencies the fork pins *exactly* (no range operator) where upstream ships a
	# caret range. A wholesale upstream-manifest port re-adds the caret to all of them at
	# once, so `yarn install` silently drifts off the version the fork's bundles are built
	# and tested against. ``sass`` additionally has to agree with the "**/sass" resolution.
	_EXACT_PINS: ClassVar[tuple[str, ...]] = (
		"sass",
		"vue",
		"vue-router",
		"pinia",
		"plyr",
	)

	# Fork dependencies upstream frappe does not ship at all, with the bundle that imports
	# them. A manifest clobber drops the whole set in one go.
	_FORK_DEPENDENCIES: ClassVar[tuple[tuple[str, str], ...]] = (
		("@fullcalendar/resource", "calendar.bundle.js"),
		("@fullcalendar/adaptive", "calendar.bundle.js"),
		("@editorjs/table", "block_editor.bundle.js"),
		("@editorjs/header", "block_editor.bundle.js"),
	)

	# Upstream-only dependencies the fork deliberately removed, with the PR that dropped
	# them. Nothing in the fork imports them; a manifest clobber silently re-adds the whole
	# set, so `yarn install` re-installs dead weight the fork spent PRs getting rid of.
	_DROPPED_DEPENDENCIES: ClassVar[tuple[tuple[str, str], ...]] = (
		("autoprefixer", "#41164"),
		("cssnano", "#41167"),
		("@vue/component-compiler", "#41167"),
		("touch", "#41167"),
		("vue-router", "#41167 — ui/ declares its own"),
		("@sentry/browser", "never shipped by the fork"),
		("vuex", "the fork's kanban store replaced it"),
	)

	# Dependencies the fork keeps on a caret range but whose *floor* it raised above
	# upstream's. ``test_fork_pins_not_loosened`` cannot see these (the range operator is
	# legitimate here), so a clobber lowers the floor back to upstream's without tripping a
	# single guard — ``yarn install`` on a cold lockfile then resolves an older major/minor.
	_RANGE_FLOORS: ClassVar[tuple[tuple[str, str, str], ...]] = (
		("@popperjs/core", "2.11.8", "upstream ships ^2.11.2"),
		("qz-tray", "2.2.3", "upstream ships ^2.0.8"),
		("highlight.js", "11.11.1", "upstream ships ^10.4.1 — different language-registration API"),
	)

	@staticmethod
	def _floor(spec: str) -> tuple[int, ...]:
		"""The lowest version a range accepts, as a comparable tuple ("^2.11.8" -> (2, 11, 8))."""
		match = re.search(r"(\d+(?:\.\d+)*)", spec or "")
		return tuple(int(part) for part in match.group(1).split(".")) if match else ()

	@classmethod
	def _load_package_json(cls):
		pkg = Path(frappe.get_app_path("frappe")).parent / "package.json"
		return json.loads(pkg.read_text(encoding="utf-8"))

	@classmethod
	def _load_yarn_lock(cls):
		"""Map every package name in yarn.lock (v1) to the versions it resolves to.

		Block headers list one or more comma-separated ``name@range`` specs and are
		followed by an indented ``version "x.y.z"``; that is all this guard needs.
		"""
		lock = Path(frappe.get_app_path("frappe")).parent / "yarn.lock"
		resolved: dict[str, set[str]] = {}
		names: list[str] = []
		for line in lock.read_text(encoding="utf-8").splitlines():
			if line.startswith("#") or not line.strip():
				continue
			if not line.startswith(" "):
				names = []
				for spec in line.rstrip(":").split(", "):
					spec = spec.strip().strip('"')
					# strip the range: the last "@" that isn't the scope prefix
					name = spec[:1] + spec[1:].rsplit("@", 1)[0]
					names.append(name)
			elif names and (match := re.fullmatch(r'\s+version "(.+)"', line)):
				for name in names:
					resolved.setdefault(name, set()).add(match.group(1))
		return resolved

	def test_package_keeps_dodock_identity(self):
		pkg = self._load_package_json()
		self.assertEqual(
			pkg.get("name"),
			"dodock",
			"@dokos: package.json 'name' must stay 'dodock' — a value of 'frappe-framework' "
			"means the whole manifest was clobbered with upstream's package.json.",
		)

	def test_package_keeps_dodock_project_metadata(self):
		"""Identity is more than ``name`` — a clobber reverts every metadata field."""
		# The icon/documentation-link port #43092 reverted author, homepage, repository
		# and bugs back to Frappe's while the name-only guard above still had to be the
		# thing that caught it. Assert the whole identity block, so a manifest that is
		# half-reverted cannot pass.
		pkg = self._load_package_json()
		self.assertEqual(pkg.get("author"), "Dokos SAS", "@dokos: package.json 'author'.")
		self.assertEqual(pkg.get("homepage"), "https://dokos.io", "@dokos: package.json 'homepage'.")
		for key in ("repository", "bugs"):
			self.assertIn(
				"gitlab.com/dokos",
				pkg.get(key, {}).get("url", ""),
				f"@dokos: package.json '{key}.url' must point at the dokos GitLab project, "
				"not github.com/frappe — a Frappe URL means the manifest was replaced "
				"wholesale with upstream's.",
			)

	def test_fork_specific_dependencies_present(self):
		pkg = self._load_package_json()
		deps = pkg.get("dependencies", {})
		for dep, used_by in self._FORK_DEPENDENCIES:
			self.assertIn(
				dep,
				deps,
				f"@dokos: dependency '{dep}' (imported by {used_by}) was dropped from "
				"package.json — the fork build will break.",
			)

	def test_dropped_upstream_dependencies_not_reintroduced(self):
		"""Dependencies the fork removed must not come back with an upstream manifest."""
		deps = self._load_package_json().get("dependencies", {})
		reintroduced = sorted(f"{dep} ({why})" for dep, why in self._DROPPED_DEPENDENCIES if dep in deps)
		self.assertFalse(
			reintroduced,
			f"@dokos: these upstream-only dependencies were re-added: {reintroduced}. The fork "
			"removed them on purpose and nothing imports them; a port generated against "
			"upstream's package.json brings the whole set back in one go.",
		)

	def test_sass_resolution_present(self):
		pkg = self._load_package_json()
		self.assertIn(
			"**/sass",
			pkg.get("resolutions", {}),
			"@dokos: the '**/sass' resolution must stay in package.json (pins sass across "
			"the dependency tree); dropped when the manifest was clobbered with upstream's.",
		)

	def test_fork_pins_not_loosened(self):
		"""The fork's exact version pins must not be re-loosened to upstream's caret ranges."""
		deps = self._load_package_json().get("dependencies", {})
		loosened = sorted(
			f"{dep}: {deps[dep]}"
			for dep in self._EXACT_PINS
			if dep in deps and not re.fullmatch(r"\d[\w.\-+]*", deps[dep])
		)
		self.assertFalse(
			loosened,
			f"@dokos: these fork version pins were loosened back to a range: {loosened}. The "
			"fork pins them exactly; a port generated against upstream's package.json re-adds "
			"the caret, so 'yarn install' drifts off the version the bundles are built against.",
		)

	def test_fork_range_floors_not_lowered(self):
		"""Caret-ranged deps whose floor the fork raised must not fall back to upstream's."""
		deps = self._load_package_json().get("dependencies", {})
		lowered = sorted(
			f"{dep}: {deps[dep]} < {floor} ({why})"
			for dep, floor, why in self._RANGE_FLOORS
			if dep in deps and self._floor(deps[dep]) < self._floor(floor)
		)
		self.assertFalse(
			lowered,
			f"@dokos: these fork version floors were lowered: {lowered}. The fork raised the "
			"caret floor on purpose; a port generated against upstream's package.json puts "
			"upstream's floor back, and the range operator hides it from the exact-pin guard.",
		)

	def test_sass_pin_matches_sass_resolution(self):
		"""``sass`` and the ``**/sass`` resolution must pin the same version."""
		pkg = self._load_package_json()
		self.assertEqual(
			pkg.get("dependencies", {}).get("sass"),
			pkg.get("resolutions", {}).get("**/sass"),
			"@dokos: the 'sass' dependency and the '**/sass' resolution disagree. The fork pins "
			"both to the same exact version so every app in the dependency tree compiles with "
			"one sass; a clobbered manifest loosens the dependency and leaves the resolution.",
		)

	def test_yarn_lock_covers_fork_dependencies(self):
		"""yarn.lock must resolve the fork-only deps — not just package.json declare them."""
		resolved = self._load_yarn_lock()
		missing = sorted(dep for dep, _ in self._FORK_DEPENDENCIES if dep not in resolved)
		self.assertFalse(
			missing,
			f"@dokos: these fork dependencies have no yarn.lock entry: {missing}. package.json "
			"declares them but the lockfile was taken from upstream frappe, which never shipped "
			"them — 'yarn install --frozen-lockfile' fails and the fork bundles do not build.",
		)

	def test_yarn_lock_honours_fork_pins(self):
		"""yarn.lock must resolve each exactly-pinned fork dep to that exact version."""
		deps = self._load_package_json().get("dependencies", {})
		resolved = self._load_yarn_lock()
		drifted = sorted(
			f"{dep}: pinned {deps[dep]}, lockfile has {sorted(resolved[dep])}"
			for dep in self._EXACT_PINS
			if dep in deps and dep in resolved and resolved[dep] != {deps[dep]}
		)
		self.assertFalse(
			drifted,
			f"@dokos: yarn.lock drifted off the fork's exact pins: {drifted}. The manifest guards "
			"above only read package.json, so a correct manifest paired with upstream's lockfile "
			"passes them all while 'yarn install' installs upstream's versions.",
		)

	def test_highlight_js_not_downgraded(self):
		"""highlight.js must stay on the fork's 11.x — upstream still ships 10.x."""
		version = self._load_package_json().get("dependencies", {}).get("highlight.js", "")
		match = re.search(r"(\d+)", version)
		self.assertIsNotNone(match, "@dokos: 'highlight.js' missing from package.json.")
		self.assertGreaterEqual(
			int(match.group(1)),
			11,
			f"@dokos: 'highlight.js' was downgraded to {version} — the fork is on 11.x and "
			"upstream on ^10.4.1, so a clobbered manifest silently reverts it (10.x has a "
			"different language-registration API).",
		)


class TestDokosHooksIdentity(FrappeTestCase):
	"""@dokos: the head of hooks.py is the fork's identity, not upstream's.

	``app_title`` / ``app_publisher`` / ``source_link`` / ``app_logo_url`` /
	``develop_version`` / ``app_home`` / ``app_email`` sit in one block at the top of
	hooks.py. An upstream port that changes a single one of them is written against
	upstream's block, and the conflict resolution takes all of it: #44311 (MR !11727) only
	moved upstream's ``app_home`` from "/app/build" to "/desk/build", and arrived with
	Frappe's logo (``frappe-framework-logo.svg``), Frappe's ``develop_version``
	("17.x.x-develop") and a landing route into the Build workspace. The lines carried no
	marker, and nothing fails: the Frappe logo ships in the tree too.

	``app_home`` is "/desk", not upstream's "/desk/build", because Dodock has no dedicated
	landing workspace: the framework tile falls back to the desk itself when the user's dock
	opens nothing.
	"""

	def test_identity_block_is_dodock(self):
		from frappe import hooks

		for name, expected in (
			("app_title", "Dodock"),
			("app_publisher", "Dokos SAS"),
			("source_link", "https://gitlab.com/dokos/dodock"),
			("app_logo_url", "/assets/frappe/images/dodock-logo.svg"),
			("app_home", "/desk"),
			("app_email", "hello@dokos.io"),
		):
			self.assertEqual(
				getattr(hooks, name),
				expected,
				f"@dokos: hooks.py `{name}` is no longer the fork's value. A port took "
				"upstream's identity block (see #44311).",
			)

	def test_develop_version_follows_the_fork_major(self):
		from frappe import hooks

		major = frappe.__version__.split(".")[0]
		self.assertEqual(
			hooks.develop_version,
			f"{major}.x.x-develop",
			"@dokos: hooks.py `develop_version` must name the Dodock major, not Frappe's.",
		)

	def test_the_logo_ships_and_reaches_the_apps_screen(self):
		from frappe import hooks

		logo = Path(frappe.get_app_path("frappe")) / "public/images/dodock-logo.svg"
		self.assertTrue(logo.is_file(), "@dokos: dodock-logo.svg is gone from public/images.")

		[tile] = hooks.add_to_apps_screen
		self.assertEqual(tile["logo"], "/assets/frappe/images/dodock-logo.svg")
		self.assertEqual(tile["route"], "/desk")


class TestDokosReadmeIdentity(FrappeTestCase):
	"""@dokos: README.md is the Dokos README, not upstream frappe's.

	The two files share no section, so any upstream README edit conflicts, and
	forktool resolves the conflict to the upstream side (``-Xtheirs``). The MCP server port
	#44431 (MR !11868) only added one bullet to upstream's feature list. It replaced the
	Dokos "Installation and use" heading with that bullet and the next upstream bullet
	("Customizable Forms and Views"). The file carries no marker, and nothing fails.
	"""

	def _read_readme(self):
		return (Path(frappe.get_app_path("frappe")).parent / "README.md").read_text(encoding="utf-8")

	def test_dokos_sections_kept(self):
		readme = self._read_readme()
		for line in (
			"#### Installation and use :construction:",
			"#### How to contribute :rocket:",
			"https://community.dokos.io/",
		):
			self.assertIn(
				line,
				readme,
				f"@dokos: README.md lost {line!r}. A port took upstream's side of a README "
				"conflict (see #44431).",
			)

	def test_no_upstream_feature_list(self):
		self.assertNotIn(
			"- **Customizable Forms and Views**",
			self._read_readme(),
			"@dokos: README.md carries upstream frappe's feature list. The Dokos README has "
			"none; drop the upstream lines a port brought in (see #44431).",
		)


class TestDokosPyprojectToml(FrappeTestCase):
	"""@dokos: pyproject.toml keeps the fork-specific Python dependencies.

	Upstream frappe does not ship ``googlemaps``. The fork adds ``googlemaps~=4.10.0``
	(``# @dokos``, imported by ``Address.get_coordinates()``). Gunicorn bumps are written
	against upstream's manifest and re-clobber it: #39978 removed googlemaps outright
	(``ImportError`` once the Google Settings geolocation path runs), the same regression
	already fixed twice before (500337439d, e84c866e20). #39978 also downgraded ``Faker``
	to an old 18.10.1 pin while the fork was on 40.x. Upstream moved to Faker 40.x in
	#41257, so the Faker pin is no longer fork code and has no marker (dropped in the
	#44741 deps bump); the guard only keeps the 40.x floor against that old downgrade.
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

	def test_faker_not_downgraded(self):
		match = re.search(r'"Faker~=(\d+)', self._read_pyproject())
		self.assertIsNotNone(match, "@dokos: 'Faker' dependency missing from pyproject.toml.")
		self.assertGreaterEqual(
			int(match.group(1)),
			40,
			"@dokos: 'Faker' was downgraded below 40.x — a port written against an old "
			"upstream manifest clobbered it back to 18.10.1.",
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
			6,
			"@dokos: patches.txt lost one or more '# @dokos' section markers (expected three "
			"open/close pairs: two in [pre_model_sync] plus the remove_orphan_navigation_records "
			"pair at the tail of [post_model_sync]). A merge resolution or a port appending its "
			"own section to the tail of the file likely deleted a tagged block — restore it "
			"verbatim (origin: the post_fixture_sync port #42106, commit ec543ecfe6, replaced "
			"the tagged remove_orphan_navigation_records block with its new "
			"'[post_fixture_sync]' section header instead of appending after it).",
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
		"frappe.desk.doctype.workspace.patches.set_standard_flag",
		"frappe.patches.v16_0.backfill_workspace_module",
		"frappe.patches.v16_0.convert_sidebars",
		"frappe.patches.v16_0.notify_apps_to_convert_sidebar_fixtures",
		# @dokos-tagged tail entry: the post_fixture_sync port (#42106, ec543ecfe6) replaced
		# this whole block (call site + both markers) with its new section header instead of
		# appending after it — a fresh migrate would then never clean up orphan navigation
		# records left behind by the workspace sidebar migration.
		"frappe.patches.dokos.v5_0.remove_orphan_navigation_records",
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

	def test_every_patch_module_on_disk_stays_listed(self):
		"""Structural counterpart to the hardcoded lists above: nothing on disk is orphaned.

		The two lists above only discriminate the clobbers already seen. A port that appends
		its own entry to the tail of a section keeps finding *new* neighbours to overwrite:
		the automation-engine port (MR !10993, commit 717364bb25) replaced
		``backfill_social_login_key_trust_flags`` and ``seed_naming_rule_series`` with its own
		line, then a later commit dropped that line too — leaving two patch modules on disk
		that patches.txt no longer names. Nothing fails: the modules import, ``bench migrate``
		is green, the migration simply never runs. Deriving the expectation from the tree
		instead of a literal list catches the *next* one for free.
		"""
		patches_dir = Path(frappe.get_app_path("frappe")) / "patches"
		listed = self._listed_patch_modules()
		orphaned = sorted(
			self._module_name(path)
			for path in patches_dir.rglob("*.py")
			if path.name != "__init__.py"
			and self._defines_execute(path)
			and self._module_name(path) not in listed
		)
		self.assertFalse(
			orphaned,
			"@dokos: these patch modules exist under frappe/patches/ but are not listed in "
			f"patches.txt: {orphaned}. They will never run on a fresh install / migrate. A port "
			"appending its own entry most likely overwrote the neighbouring lines instead of "
			"appending after them — restore them (origin: automation-engine port MR !10993, "
			"commit 717364bb25, clobbered backfill_social_login_key_trust_flags and "
			"seed_naming_rule_series this way).",
		)

	@classmethod
	def _listed_patch_modules(cls) -> set[str]:
		"""Dotted module paths named by patches.txt, minus sections, comments and execute: lines."""
		modules = set()
		for line in cls._read_patches_txt().splitlines():
			entry = line.split("#", 1)[0].strip()
			if not entry or entry.startswith(("[", "execute:")):
				continue
			# An entry may carry trailing arguments (e.g. a re-run marker); the module is the head.
			modules.add(entry.split()[0])
		return modules

	@staticmethod
	def _module_name(path: Path) -> str:
		relative = path.relative_to(Path(frappe.get_app_path("frappe")).parent)
		return ".".join(relative.with_suffix("").parts)

	@staticmethod
	def _defines_execute(path: Path) -> bool:
		"""Only a module with an ``execute()`` is a patch; the rest are helpers sitting alongside."""
		tree = ast.parse(path.read_text(encoding="utf-8"))
		return any(
			isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == "execute"
			for node in tree.body
		)

	def test_patches_txt_ends_with_newline(self):
		"""A stripped trailing newline makes every future patch append a conflicting diff hunk."""
		self.assertTrue(
			self._read_patches_txt().endswith("\n"),
			"@dokos: patches.txt lost its trailing newline — the next patch appended to the tail "
			"will collide with the last entry in every merge. Restore it.",
		)


class TestDokosTaggedSchedulerEvents(FrappeTestCase):
	"""@dokos: every ``# @dokos``-tagged entry in hooks.py's ``scheduler_events`` stays scheduled.

	The fork adds background jobs upstream does not have, tagged inline in the dict. A port
	that needs a slot in one of those buckets is written against upstream's hooks.py, where
	the tagged line does not exist — so the diff *replaces* it instead of appending after it.
	Nothing breaks at import time: the function is still on disk, still whitelisted, still
	importable; it simply stops running, for ever, on every site.

	The automation-engine port (MR !10993) did exactly that to the daily_maintenance bucket,
	swapping the fork's ``integration_request.retry_failed_webhooks`` for its own
	``drainer.purge_queue`` — failed integration requests would silently never be retried
	again (the only retry path the fork has; upstream's Webhook-based one is a different
	doctype and covers different rows).

	The guard is derived from the file rather than from a literal list, so a new tagged job
	is protected the moment it is written: it reads the tagged entries straight out of the
	``scheduler_events`` block and asserts each one is actually registered *and* resolvable.
	The floor count is what makes a deletion fail — a removed line removes its own
	expectation too.
	"""

	_MINIMUM_TAGGED_ENTRIES = 3

	@classmethod
	def _tagged_scheduler_entries(cls) -> list[str]:
		source = (Path(frappe.get_app_path("frappe")) / "hooks.py").read_text(encoding="utf-8")
		block = source[source.index("scheduler_events = {") :]
		# The dict is followed by a top-level assignment; stop there so a tagged entry in an
		# unrelated hook below is not mistaken for a scheduled job.
		block = block[: block.index("\notp_methods")]
		return re.findall(r'^\s*"([\w.]+)",\s*#\s*@(?:dokos|lne)\b', block, flags=re.MULTILINE)

	def test_tagged_entries_are_still_declared(self):
		entries = self._tagged_scheduler_entries()
		self.assertGreaterEqual(
			len(entries),
			self._MINIMUM_TAGGED_ENTRIES,
			f"@dokos: hooks.py's scheduler_events lost a '# @dokos'-tagged job (found {entries}, "
			f"expected at least {self._MINIMUM_TAGGED_ENTRIES}). A port needing a slot in one of "
			"these buckets was written against upstream's hooks.py and overwrote the tagged line "
			"instead of appending after it — the job stops running with nothing to notice it "
			"(origin: automation-engine port MR !10993 replaced "
			"integration_request.retry_failed_webhooks with drainer.purge_queue).",
		)

	def test_tagged_entries_are_registered_and_resolvable(self):
		scheduled = set()
		for bucket in frappe.get_hooks("scheduler_events").values():
			# The "cron" bucket is a dict of cron expression -> job list, not a flat list.
			groups = bucket.values() if isinstance(bucket, dict) else [bucket]
			for group in groups:
				scheduled.update(group)
		for entry in self._tagged_scheduler_entries():
			with self.subTest(entry=entry):
				self.assertIn(
					entry,
					scheduled,
					f"@dokos: '{entry}' is tagged in hooks.py but is not in any scheduler bucket — "
					"it was moved out of scheduler_events, or commented out, and now never runs.",
				)
				self.assertTrue(
					callable(frappe.get_attr(entry)),
					f"@dokos: the scheduled fork job '{entry}' no longer resolves to a callable.",
				)


class TestRtlControlDirectives(FrappeTestCase):
	"""rtlcss control directives must survive esbuild as *legal* comments.

	Since #41157 RTL stylesheets are no longer compiled from source a second time with
	rtlcss as a postcss plugin; they are derived by running rtlcss over the **already
	compiled** LTR CSS (``esbuild/derive-rtl.js``). esbuild strips ordinary comments from
	its CSS output, so a plain ``/*rtl:...*/`` directive is gone by the time rtlcss looks
	at the file — the directive silently stops applying and the RTL build mis-flips those
	rules. Only *legal* comments (``/*!...*/``, kept via ``legalComments: "inline"``)
	survive.

	The port converted the four directives upstream ships in ``scss/`` but missed
	``js/lib/leaflet/leaflet.css`` — a real CSS entry point via ``leaflet.bundle.scss``,
	feeding the geolocation control and Map view — whose ``ignore`` block protects
	leaflet's absolute pane positioning (``left: 0``) from being flipped to ``right: 0``.

	Directives must also be textually unique: esbuild's minifier dedupes identical legal
	comments, which would break ``begin``/``end`` pairing across bundles. Hence the
	``:leaflet`` / ``:quill`` / ``:datepicker`` params.

	This guard fails if any stylesheet regains a non-legal ``rtl:`` directive, or if two
	directives collide textually.
	"""

	# the opening token of an rtlcss control comment: /* [optional !] rtl:<directive>
	_DIRECTIVE = re.compile(r"/\*\s*(!?)\s*rtl:\S*")

	@classmethod
	def _iter_directives(cls):
		"""Yield a _dict per rtlcss directive found in the fork's stylesheet sources.

		``self_contained`` marks a directive whose comment closes on the same line — the
		single-line ``begin``/``end`` markers. Multi-line ``rtl:raw:`` blocks are not: their
		bodies differ, so they can never be deduped by the minifier.
		"""
		public = Path(frappe.get_app_path("frappe")) / "public"
		for path in sorted(public.rglob("*")):
			if path.suffix not in (".css", ".scss"):
				continue
			# dist/ holds build output, not sources
			if "dist" in path.relative_to(public).parts:
				continue
			for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
				for match in cls._DIRECTIVE.finditer(line):
					# skip directives quoted inside a `//` line comment
					if "//" in line[: match.start()]:
						continue
					closes_at = line.find("*/", match.start())
					yield frappe._dict(
						where=f"{path.name}:{line_no}",
						is_legal=match.group(1) == "!",
						token=match.group(0),
						self_contained=closes_at != -1,
						comment=line[match.start() : closes_at + 2] if closes_at != -1 else None,
					)

	def test_directives_are_legal_comments(self):
		plain = [f"{d.where}: {d.token}" for d in self._iter_directives() if not d.is_legal]
		self.assertFalse(
			plain,
			"@dokos: these rtlcss control directives are plain comments, so esbuild strips "
			f"them before derive-rtl.js runs and they silently stop applying: {plain}. Use the "
			"legal-comment form '/*!rtl:...*/' (see esbuild/derive-rtl.js).",
		)

	def test_directives_are_textually_unique(self):
		seen = {}
		collisions = []
		for d in self._iter_directives():
			if not d.self_contained:
				continue
			if d.comment in seen:
				collisions.append(f"{d.comment!r} in {seen[d.comment]} and {d.where}")
			else:
				seen[d.comment] = d.where
		self.assertFalse(
			collisions,
			"@dokos: these rtlcss directives are textually identical, so esbuild's minifier "
			f"dedupes them and breaks begin/end pairing: {collisions}. Give each one a unique "
			"param, e.g. '/*!rtl:begin:ignore:leaflet*/'.",
		)


class TestDokosThemeGeneratorSilentLogger(FrappeTestCase):
	"""@dokos: generate_bootstrap_theme.js must silence *every* sass warning.

	``WebsiteTheme.generate_bootstrap_theme`` shells out to ``generate_bootstrap_theme.js``
	and treats **any** stderr output as a compile failure (``if stderr: frappe.throw(...)``,
	see ``website_theme.py``). The compiled string is the theme's *user-supplied* SCSS, so
	it is the entry stylesheet: ``quietDeps`` does not cover it and a targeted
	``silenceDeprecations`` list only covers the deprecation ids named in it. A single
	``@warn`` — or any deprecation not on that list — therefore breaks Website Theme
	generation outright. 7fe3633203 fixed this with a blanket silent logger.

	The sass-embedded port #41163 rewrote the script onto the modern
	``compileStringAsync`` API and dropped the logger, keeping only the comment that
	explains why it was needed; the four ``silenceDeprecations`` ids in
	``esbuild/sass_compiler.js`` do not replace it. This guard fails if the silent logger
	is dropped again.
	"""

	@classmethod
	def _read_generator(cls):
		script = Path(frappe.get_app_path("frappe")).parent / "generate_bootstrap_theme.js"
		return script.read_text(encoding="utf-8")

	def test_generator_passes_a_silent_logger(self):
		self.assertRegex(
			self._read_generator(),
			r"logger:\s*sass\.Logger\.silent",
			"@dokos: generate_bootstrap_theme.js must pass 'logger: sass.Logger.silent' to the "
			"sass compiler. Without it a @warn or an un-silenced deprecation in a Website "
			"Theme's SCSS reaches stderr, which website_theme.py turns into a frappe.throw.",
		)

	def test_silent_logger_is_not_overridden_by_the_options_spread(self):
		"""The logger must come *after* ``...sass_options``, or the spread would drop it."""
		source = self._read_generator()
		spread = source.find("...sass_options")
		logger = source.find("sass.Logger.silent")
		self.assertNotEqual(spread, -1, "generate_bootstrap_theme.js no longer spreads sass_options")
		self.assertGreater(
			logger,
			spread,
			"@dokos: 'logger: sass.Logger.silent' must be listed after '...sass_options' in the "
			"compile options, otherwise a logger key in sass_options would silently override it.",
		)


class TestDokosUiPackageJson(FrappeTestCase):
	"""@dokos: ui/package.json stays valid JSON and keeps the fork's own peer/dev deps.

	The ``ui/`` workspace manifest is clobbered the same way the root one is, with one extra
	failure mode: a develop merge into a port branch repeatedly leaves a *duplicate tail*
	after the closing brace (develop indents with one space, upstream with two, so the
	three-way merge keeps both), which is not JSON at all. Pre-commit, ESLint and every
	Vite preset that reads the manifest then fail on ``Unexpected non-whitespace character
	after JSON`` — recurrences 141eb189c11, 7474bfb5eb8 and the island port ft-pr-41714.

	The same clobber drops the fork-declared peer dependencies (``@tiptap/core`` for the
	Composer types, ``reka-ui`` for FormLayout/AttachField) and the ``vitest`` dev dependency
	the ``ui/src/**/tests/*.test.ts`` suites run on, none of which upstream declares.

	Recurrence — the Popover-slots port #42672 (ft-pr-42672), one MR after ft-pr-42661, whose
	real change to this manifest is a *single* line: the ``frappe-ui`` peer floor. It landed
	upstream's whole manifest again — invalid JSON, both fork peers gone, two-space indent,
	249 lines of churn. It also showed the remaining hole. Every guard above reads the
	manifest's *shape*; none reads the one value the fork sets differently, the ``frappe-ui``
	peer floor. This clobber happened to raise it (upstream had just moved to beta.55), but a
	port generated against an older upstream base drops it back to upstream's — and the floor
	is a fork specificity: d2d1a23127 raised it to beta.20 because ``ui/src/experimental/List``
	imports ``frappe-ui/list``, a subpath that first exists there. A consuming app resolving
	beta.16..19 then gets the unresolvable bare subpath ``check_ui_imports.py`` exists to
	catch, nine minutes into a press docker build.
	``test_frappe_ui_peer_floor_covers_the_known_subpaths`` closes that gap.

	Recurrence — the frappe-ui 1.0.0-rc.1 port #43181 (ft-pr-43181): same clobber (invalid
	JSON, both fork peers gone) for a delta of one dep, thirteen optional ``@codemirror/*``
	peers and the floor. The floor moved to the ``rc`` prerelease scheme, which the floor
	guard now parses, and CodeEditorField started importing ``frappe-ui/code-editor``
	(first shipped in beta.74), which raised the fork's minimum with it.

	The frappe-ui 1.0.2 port #44884 (ft-pr-44884): same clobber again for a one-line floor
	bump, and the floor left the prerelease scheme for a stable release, which the floor
	guard now parses too.
	"""

	FORK_PEER_DEPENDENCIES: ClassVar[tuple[str, ...]] = ("@tiptap/core", "reka-ui")
	FORK_DEV_DEPENDENCIES: ClassVar[tuple[str, ...]] = ("vitest",)

	# The earliest frappe-ui in which every subpath ``ui/src`` imports exists together, as
	# (major, minor, patch, prerelease rank, number) — see ``_frappe_ui_prerelease``. "list" first appears in
	# 1.0.0-beta.20 (origin d2d1a23127); "code-editor", the late one, in 1.0.0-beta.74 —
	# CodeEditorField moved onto it with the frappe-ui 1.0.0-rc.1 port #43181 (ft-pr-43181).
	MINIMUM_FRAPPE_UI: ClassVar[tuple[int, ...]] = (1, 0, 0, 0, 74)
	_PRERELEASE_RANK: ClassVar[dict[str, int]] = {"beta": 0, "rc": 1}
	_STABLE_RANK: ClassVar[int] = 2

	@classmethod
	def _manifest_path(cls) -> Path:
		return Path(frappe.get_app_path("frappe")).parent / "ui" / "package.json"

	def test_manifest_is_valid_json(self):
		try:
			json.loads(self._manifest_path().read_text(encoding="utf-8"))
		except json.JSONDecodeError as e:
			self.fail(
				f"@dokos: ui/package.json is not valid JSON ({e}) — the recurring duplicate-tail "
				"merge corruption; rebuild it from upstream's manifest plus the fork deps."
			)

	def test_fork_peer_dependencies_present(self):
		pkg = json.loads(self._manifest_path().read_text(encoding="utf-8"))
		peers = pkg.get("peerDependencies", {})
		for dep in self.FORK_PEER_DEPENDENCIES:
			self.assertIn(
				dep,
				peers,
				f"@dokos: ui/package.json must declare {dep} as a peer dependency — the fork's "
				"ui/src components import it and upstream's manifest never lists it.",
			)

	def test_manifest_keeps_the_one_space_indent(self):
		"""@dokos: the fork's manifest is indented with one space, upstream's with two.

		This is what *causes* the recurring duplicate-tail corruption: a port branch that
		lands upstream's two-space manifest makes every line differ, so the next three-way
		merge with develop keeps both tails and the file stops being JSON. Catching the
		reformat here catches the corruption one recurrence early, while it is still only
		a diff. ``pretty-format-json --indent=1`` enforces it on local commits, but MR
		merge commits into develop bypass pre-commit entirely.
		"""
		source = self._manifest_path().read_text(encoding="utf-8")
		canonical = json.dumps(json.loads(source), indent=1, ensure_ascii=False) + "\n"
		self.assertEqual(
			source,
			canonical,
			"@dokos: ui/package.json must stay in the form pre-commit's "
			"'pretty-format-json --no-sort-keys --no-ensure-ascii --indent=1' produces. "
			"Upstream indents with two spaces, and re-indenting the whole file is what makes "
			"the next develop merge duplicate its tail and stop being JSON.",
		)

	def test_frappe_ui_peer_floor_covers_the_known_subpaths(self):
		"""@dokos: the frappe-ui peer floor must not drop below the fork's own subpath use.

		The fork raises this floor above upstream's whenever ``ui/src`` reaches for a
		frappe-ui subpath that upstream's floor does not guarantee. The value is a single
		line, so a wholesale upstream manifest reverts it in silence: the shape guards above
		all still pass, and the failure only surfaces in a consuming app's build, as the bare
		unresolvable subpath ``check_ui_imports.py`` was written to catch earlier than that.
		"""
		pkg = json.loads(self._manifest_path().read_text(encoding="utf-8"))
		floor = pkg.get("peerDependencies", {}).get("frappe-ui", "")
		version = self._frappe_ui_prerelease(floor)
		self.assertIsNotNone(
			version,
			f"@dokos: the 'frappe-ui' peer floor reads {floor!r}, which this guard cannot "
			"compare. The fork declares it as '>=X.Y.Z' or '>=X.Y.Z-<beta|rc>.<n>'; if the scheme really "
			"moved on, update MINIMUM_FRAPPE_UI and _frappe_ui_prerelease together.",
		)
		self.assertGreaterEqual(
			version,
			self.MINIMUM_FRAPPE_UI,
			f"@dokos: the 'frappe-ui' peer floor was lowered to {floor} — below the earliest "
			f"version holding every subpath ui/src imports {self.MINIMUM_FRAPPE_UI}. "
			"ui/src/experimental/List imports 'frappe-ui/list' and CodeEditorField "
			"'frappe-ui/code-editor', so a consuming app resolving under that floor fails to "
			"resolve them. A port that lands upstream's whole manifest reverts this line silently.",
		)

	@classmethod
	def _frappe_ui_prerelease(cls, floor: str) -> tuple[int, ...] | None:
		"""'>=1.0.0-beta.74' -> (1, 0, 0, 0, 74), '>=1.0.2' -> (1, 0, 2, 2, 0); None when unparseable."""
		match = re.fullmatch(r">=(\d+)\.(\d+)\.(\d+)(?:-(beta|rc)\.(\d+))?", floor)
		if not match:
			return None
		major, minor, patch, tag, number = match.groups()
		if tag is None:
			return int(major), int(minor), int(patch), cls._STABLE_RANK, 0
		return int(major), int(minor), int(patch), cls._PRERELEASE_RANK[tag], int(number)

	def test_export_subpaths_stay_inside_exports(self):
		pkg = json.loads(self._manifest_path().read_text(encoding="utf-8"))
		stray = sorted(k for k in pkg if k.startswith("."))
		self.assertEqual(
			stray,
			[],
			f"@dokos: ui/package.json declares export subpaths {stray} at the top level "
			"instead of inside 'exports' — the manifest was merged with a duplicated "
			"exports block.",
		)

	def test_exports_only_holds_subpaths(self):
		pkg = json.loads(self._manifest_path().read_text(encoding="utf-8"))
		stray = sorted(k for k in pkg.get("exports", {}) if not k.startswith("."))
		self.assertEqual(
			stray,
			[],
			f"@dokos: ui/package.json 'exports' contains non-subpath keys {stray} — a "
			"top-level manifest section was merged into the exports map.",
		)

	def test_every_export_subpath_resolves(self):
		"""@dokos: each export subpath points at a file that exists.

		The group-by port #44420 (ft-pr-44420) added a 4-line ``./GroupBy`` export and landed
		upstream's whole manifest instead — the 14th recurrence of the duplicate tail.
		"""
		pkg = json.loads(self._manifest_path().read_text(encoding="utf-8"))
		exports = pkg.get("exports", {})
		self.assertIn(
			"./GroupBy",
			exports,
			"@dokos: the './GroupBy' export was dropped from ui/package.json — "
			"`import ... from '@framework/ui/GroupBy'` stops resolving.",
		)
		self.assertIn("./EmailAccounts", exports)
		ui_dir = self._manifest_path().parent
		for subpath, entry in exports.items():
			if "*" in subpath or not isinstance(entry, dict):
				continue
			for kind, target in entry.items():
				self.assertTrue(
					(ui_dir / target).exists(),
					f"@dokos: ui/package.json export '{subpath}' ({kind}) points at "
					f"'{target}', which does not exist — the subpath cannot resolve.",
				)

	def test_fork_dev_dependencies_present(self):
		pkg = json.loads(self._manifest_path().read_text(encoding="utf-8"))
		dev = pkg.get("devDependencies", {})
		for dep in self.FORK_DEV_DEPENDENCIES:
			self.assertIn(
				dep,
				dev,
				f"@dokos: ui/package.json must keep {dep} in devDependencies — the ui/src "
				"*.test.ts suites run on it and upstream's manifest has no devDependencies.",
			)


class TestDokosStudioUpstreamFormat(FrappeTestCase):
	"""@dokos: studio/ keeps upstream's formatting, so its ports apply without conflicts.

	Dodock runs ``pretty-format-json --indent=1`` over its own JSON (DocTypes, fixtures).
	Without an exclusion it also rewrote studio/'s JSON (two-space indent upstream, tabs in
	package.json). Every upstream studio port then conflicted on whole files, and the
	frappe-ui 1.1.0 port #46391 (ft-pr-46391), resolved with -Xtheirs, left seven
	``json_types/frappeui/*.json`` files half fork, half upstream: not JSON at all, so the
	editor's prop schemas for the charts, NumberCard and Duration stopped loading.
	"""

	_SKIP_DIRS: ClassVar[frozenset[str]] = frozenset({"node_modules", "dist", ".vite"})

	@classmethod
	def _repo_root(cls) -> Path:
		return Path(frappe.get_app_path("frappe")).parent

	def _studio_json_files(self):
		for root, dirs, files in os.walk(self._repo_root() / "studio"):
			dirs[:] = [d for d in dirs if d not in self._SKIP_DIRS]
			for name in files:
				if name.endswith(".json"):
					yield Path(root) / name

	def test_studio_json_files_are_valid(self):
		broken = []
		for path in self._studio_json_files():
			try:
				json.loads(path.read_text(encoding="utf-8"))
			except json.JSONDecodeError as e:
				broken.append(f"{path.relative_to(self._repo_root())}: {e}")
		self.assertFalse(
			broken,
			"@dokos: studio/ JSON files are not valid JSON — a port merged the fork's and "
			"upstream's formatting. Take the file from the upstream commit:\n" + "\n".join(broken),
		)

	def test_pre_commit_formatters_skip_studio(self):
		config = yaml.safe_load((self._repo_root() / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
		hooks = {hook["id"]: hook for repo in config["repos"] for hook in repo.get("hooks", [])}
		for hook_id in ("pretty-format-json", "prettier"):
			exclude = hooks[hook_id].get("exclude") or "(?!)"
			self.assertRegex(
				"studio/frontend/package.json",
				exclude,
				f"@dokos: the {hook_id} pre-commit hook must exclude studio/ — it reformats "
				"upstream's files and every studio port then conflicts on whole files.",
			)


class TestDokosSbomVendoredLibraries(FrappeTestCase):
	"""@dokos: the SBOM's vendored-library list matches Dodock's public/js/lib tree.

	The SBOM port (frappe#46771) brought upstream's ``vendored_libraries.json``, written
	against upstream's tree: it listed a vendored ``fullcalendar`` that Dodock deleted in
	2019 (c99b18df8fa, it ships ``@fullcalendar/*`` 6.x from npm) and missed ``rrule``,
	which Dodock vendors for calendar recurrence (0682cfad79c).
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.libraries = json.loads(
			Path(frappe.get_app_path("frappe", "utils", "sbom", "vendored_libraries.json")).read_text()
		)
		cls.app_root = Path(frappe.get_app_path("frappe")).parent

	def test_every_vendored_path_exists(self):
		missing = [lib["name"] for lib in self.libraries if not (self.app_root / lib["path"]).exists()]
		self.assertEqual(
			missing,
			[],
			"@dokos: vendored_libraries.json lists libraries that Dodock does not vendor; "
			"the SBOM would declare files that are not shipped.",
		)

	def test_rrule_listed(self):
		self.assertIn(
			"frappe/public/js/lib/rrule",
			[lib["path"] for lib in self.libraries],
			"@dokos: the vendored rrule library (calendar recurrence) is missing from the SBOM.",
		)
