# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — bench CLI commands, coverage config, and test-service annotations.

The ``frappe.commands.*`` modules expose a ``commands`` list that bench aggregates into a
name-keyed registry (``frappe.utils.bench_helper.get_app_commands``: ``ret[command.name] = command``).
A duplicate ``command.name`` therefore silently overwrites the earlier entry and removes a
command from the CLI — no import error, no crash.
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import ast
import builtins
import inspect
import os
import tempfile
import textwrap
from collections import Counter
from unittest.mock import patch

import frappe
from frappe.commands.translate import commands as translate_commands
from frappe.coverage import STANDARD_EXCLUSIONS, get_app_coverage_config
from frappe.tests.utils import FrappeTestCase


class TestDokosTranslateCommands(FrappeTestCase):
	"""@dokos: ``cleanup-translations`` stays a distinct command from ``import-translations``.

	The fork ships both a ``cleanup-translations`` command (``--app``/``--lang`` options,
	mapping fork app names via ``APP_MAPPING``) and a deprecated ``import-translations``
	stub. Upstream PR #40202 (the ``click.Path`` argument port) clobbered the
	``cleanup_translations`` decorator into a second ``@click.command("import-translations")``.
	Because bench keys commands by name, that duplicate overwrote the stub and dropped
	``cleanup-translations`` from the CLI entirely. This guard fails the moment two
	registered commands share a name, or either name disappears.
	"""

	def _command_names(self):
		return [c.name for c in translate_commands]

	def test_no_duplicate_command_names(self):
		names = self._command_names()
		dupes = [name for name, count in Counter(names).items() if count > 1]
		self.assertEqual(
			dupes,
			[],
			"@dokos: frappe.commands.translate registers duplicate command name(s) "
			f"{dupes}; bench keys commands by name so a duplicate silently drops a "
			"command from the CLI (see bench_helper.get_app_commands).",
		)

	def test_cleanup_and_import_translations_both_registered(self):
		names = self._command_names()
		for expected in ("cleanup-translations", "import-translations"):
			self.assertIn(
				expected,
				names,
				f"@dokos: the '{expected}' bench command is missing from "
				"frappe.commands.translate — a port likely renamed/clobbered its decorator.",
			)


class TestDokosAppCoverageConfig(FrappeTestCase):
	"""@dokos: ``--with-coverage`` honours the tested app's own ``[tool.coverage]`` config.

	``CodeCoverage`` only extends its omit list with ``FRAPPE_EXCLUSIONS`` (the list that
	drops ``*/tests/*``) when the app under test *is* frappe, and the explicit ``omit=``
	it passes to ``Coverage()`` overrides the config file rather than merging with it — so
	an app could not opt out either. Every other app therefore reported its own test code,
	patches and declarative config as production coverage. ``get_app_coverage_config``
	closes that gap; an upstream port of ``frappe/coverage.py`` would silently drop it and
	quietly inflate every app's reported percentage again, hence this guard.

	Two details are load-bearing and asserted below:
	  - app patterns are *anchored to the app directory*, because coverage.py absolutizes
	    any pattern not starting with a wildcard against the cwd (the bench), not the app;
	  - a pyproject with no ``[tool.coverage]`` table must yield no config file, because
	    ``Coverage(config_file=...)`` raises ``ConfigError`` on an explicitly named file
	    that carries no coverage settings — nearly every app is in that situation.
	"""

	def _app_dir(self, pyproject: str | None) -> str:
		"""Return a throwaway app directory, optionally holding the given pyproject.toml."""
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		if pyproject is not None:
			with open(os.path.join(tmp.name, "pyproject.toml"), "w") as f:
				f.write(textwrap.dedent(pyproject))
		return tmp.name

	def test_relative_omit_patterns_are_anchored_to_the_app(self):
		app_dir = self._app_dir(
			"""
			[tool.coverage.run]
			omit = ["my_app/tests/*", "*_dashboard.py"]
			"""
		)
		config_file, omit = get_app_coverage_config(app_dir)

		self.assertEqual(config_file, os.path.join(app_dir, "pyproject.toml"))
		self.assertEqual(
			omit,
			# The relative pattern is anchored, the wildcard one is passed through untouched.
			[os.path.join(app_dir, "my_app/tests/*"), "*_dashboard.py"],
			"@dokos: app omit patterns must be anchored to the app directory — coverage.py "
			"resolves non-wildcard patterns against the cwd (the bench), so a relative "
			"pattern would silently match nothing.",
		)

	def test_no_coverage_table_yields_no_config_file(self):
		# A pyproject without [tool.coverage] must not be handed to Coverage(config_file=...):
		# read_coverage_config raises ConfigError for a specified file that sets nothing.
		app_dir = self._app_dir(
			"""
			[project]
			name = "my_app"
			"""
		)
		self.assertEqual(get_app_coverage_config(app_dir), (None, []))

	def test_missing_or_broken_pyproject_is_ignored(self):
		self.assertEqual(get_app_coverage_config(self._app_dir(None)), (None, []))
		self.assertEqual(get_app_coverage_config(self._app_dir("this is not = valid [toml")), (None, []))

	def test_coverage_accepts_both_shapes(self):
		"""Constructing Coverage() the way CodeCoverage does must not raise either way."""
		from coverage import Coverage

		with_table = self._app_dir(
			"""
			[tool.coverage.run]
			omit = ["my_app/tests/*"]
			"""
		)
		without_table = self._app_dir(
			"""
			[project]
			name = "my_app"
			"""
		)

		for app_dir in (with_table, without_table):
			config_file, app_omit = get_app_coverage_config(app_dir)
			Coverage(
				config_file=config_file or True,
				source=[app_dir],
				omit=[*STANDARD_EXCLUSIONS, *app_omit],
				include=["*.py"],
				data_suffix=True,
			)

	def test_app_patterns_extend_standard_exclusions(self):
		"""The app's list must add to STANDARD_EXCLUSIONS, never replace them."""
		app_dir = self._app_dir(
			"""
			[tool.coverage.run]
			omit = ["my_app/tests/*"]
			"""
		)
		_, app_omit = get_app_coverage_config(app_dir)
		merged = [*STANDARD_EXCLUSIONS, *app_omit]

		self.assertIn("*/patches/*", merged)
		self.assertIn(os.path.join(app_dir, "my_app/tests/*"), merged)


class TestDokosAutoRepeatTestModuleImports(FrappeTestCase):
	"""@dokos: test_auto_repeat.py's leap-day ``skipIf`` keeps importing ``nowdate``.

	``TestAutoRepeat.test_next_schedule_date`` carries a fork-only
	``@unittest.skipIf(getdate(nowdate()).day == 30 and ...)`` guard with no upstream
	equivalent. ``skipIf``'s condition is evaluated at class-definition time (i.e. at module
	import), so dropping ``nowdate`` from the ``frappe.utils`` import line raises a
	``NameError`` importing the whole module and takes every test in the file down with it,
	not just this one. PR #42506's service-annotation port replaced the import line with
	upstream's (which never had ``nowdate`` to begin with) while leaving the skipIf call
	site in place.
	"""

	def test_nowdate_is_imported_from_frappe_utils(self):
		import frappe.automation.doctype.auto_repeat.test_auto_repeat as module

		tree = ast.parse(inspect.getsource(module))
		imported_names = set()
		for node in ast.walk(tree):
			if isinstance(node, ast.ImportFrom) and node.module == "frappe.utils":
				imported_names.update(alias.name for alias in node.names)

		self.assertIn(
			"nowdate",
			imported_names,
			"@dokos: test_auto_repeat.py must import `nowdate` from frappe.utils — "
			"test_next_schedule_date's skipIf(...) decorator calls nowdate() at module "
			"import time, so dropping the import raises NameError and breaks every test "
			"in the file.",
		)


class TestDokosRQJobWorkerPoolStaysSkipped(FrappeTestCase):
	"""@dokos: rq_job's worker-pool burst-consumption test stays skipped in CI.

	``TestRQJob.test_multi_queue_burst_consumption_worker_pool`` carries
	``@unittest.skip("@dokos: Not working in CI")`` because worker-pool mode is not
	supported in dokos CI runners. PR #42506's service-annotation port replaced that skip
	decorator outright with ``@requires_test_service(TestService.BACKGROUND_WORKER)``
	instead of stacking both, resurrecting a test dokos deliberately disabled.
	"""

	def test_worker_pool_burst_test_is_skipped(self):
		from frappe.core.doctype.rq_job.test_rq_job import TestRQJob

		method = TestRQJob.test_multi_queue_burst_consumption_worker_pool
		self.assertTrue(
			getattr(method, "__unittest_skip__", False),
			"@dokos: test_multi_queue_burst_consumption_worker_pool must stay skipped — "
			"worker-pool burst mode is not supported in dokos CI runners. A test-service "
			"annotation must be stacked alongside the skip, not replace it.",
		)
		self.assertIn(
			"@dokos",
			getattr(method, "__unittest_skip_why__", ""),
			"@dokos: the skip reason must keep identifying this as a dokos-only skip.",
		)


class TestDokosCommandsDatabaseTestsStaySkipped(FrappeTestCase):
	"""@dokos: TestCommands' site/database-creation tests stay skipped in CI.

	These tests create, restore or drop sites and database users, which dokos CI runners
	cannot do, so each carries ``@unittest.skip("@dokos: Database access not working in CI")``.
	PR #43885's set-config port inserted two tests just above ``test_different_db_username``
	and the conflict resolution dropped that test's skip line, resurrecting it. The list is
	a manifest: a port that drops the skip from any of them fails here. PR #44764 folded
	``test_bench_drop_site_should_archive_site`` into ``test_different_db_username`` and its
	-Xtheirs resolution dropped the skip from ``test_force_install_app`` and
	``test_existing_db_username``.
	"""

	SKIPPED_TESTS = (
		"test_restore",
		"test_force_install_app",
		"test_different_db_username",
		"test_existing_db_username",
	)

	def _dokos_skipped_tests(self):
		path = frappe.get_app_path("frappe", "commands", "test_commands.py")
		with open(path) as f:
			tree = ast.parse(f.read())

		test_class = next(
			node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "TestCommands"
		)
		skipped = set()
		for node in test_class.body:
			if not isinstance(node, ast.FunctionDef):
				continue
			for decorator in node.decorator_list:
				# the skip reason is read from source: a stacked skipIf that applies on the
				# running site would overwrite __unittest_skip_why__ at runtime
				if (
					isinstance(decorator, ast.Call)
					and ast.unparse(decorator.func) == "unittest.skip"
					and "@dokos" in ast.unparse(decorator)
				):
					skipped.add(node.name)
		return skipped

	def test_database_tests_are_skipped(self):
		skipped = self._dokos_skipped_tests()
		for name in self.SKIPPED_TESTS:
			with self.subTest(test=name):
				self.assertIn(
					name,
					skipped,
					f"@dokos: TestCommands.{name} must keep its "
					'@unittest.skip("@dokos: ...") decorator — dokos CI runners have no '
					"database access to create sites or database users.",
				)


class TestDokosFrappeClientTestModuleImports(FrappeTestCase):
	"""@dokos: test_frappe_client.py keeps binding every name its decorators use.

	``TestFrappeClient.test_update_child_doc`` carries a fork-only
	``@unittest.skip("Skipped in CI")  # @dokos`` (Event Participants has another shape in
	dokos). Decorators run at class-definition time, so an import block taken wholesale from
	upstream — which never imports ``unittest`` — raises ``NameError`` importing the module
	and takes every FrappeClient test down with it. PR #42644's FrappeException port did
	exactly that. The source is parsed rather than imported so a broken module fails this
	assertion instead of erroring the whole guard suite.
	"""

	def test_decorator_names_are_bound(self):
		path = frappe.get_app_path("frappe", "tests", "test_frappe_client.py")
		with open(path) as f:
			tree = ast.parse(f.read())

		bound = set(dir(builtins))
		for node in tree.body:
			if isinstance(node, ast.Import | ast.ImportFrom):
				bound.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
			elif isinstance(node, ast.FunctionDef | ast.ClassDef):
				bound.add(node.name)
			elif isinstance(node, ast.Assign):
				bound.update(t.id for t in node.targets if isinstance(t, ast.Name))

		used = set()
		for node in ast.walk(tree):
			if isinstance(node, ast.FunctionDef | ast.ClassDef):
				for decorator in node.decorator_list:
					used.update(n.id for n in ast.walk(decorator) if isinstance(n, ast.Name))

		self.assertIn("unittest", used, "@dokos: test_update_child_doc must stay @unittest.skip-ped.")
		self.assertFalse(
			used - bound,
			"@dokos: test_frappe_client.py decorators use unbound names "
			f"{sorted(used - bound)} — NameError at import breaks every test in the file. "
			"Keep `import unittest` for the dokos-only skip on test_update_child_doc.",
		)


class TestDokosNoFrappeCloudMigrateCommand(FrappeTestCase):
	"""@dokos: the upstream ``bench migrate-to`` command (migrate a site to Frappe Cloud) is
	not shipped. The fork deleted ``frappe.integrations.frappe_providers.frappecloud``, so the
	command's ``frappecloud_migrator`` import can only raise ``ModuleNotFoundError``.

	The Whoosh website-search removal port (#43318) moved ``build-search-index`` next to
	``migrate`` in ``frappe/commands/site.py``; upstream's hunk carried ``migrate-to`` as
	context, and the port resurrected the whole definition. Mode A, latent: it is not in the
	``commands`` list today, so nothing breaks until the next port re-registers it.
	"""

	def test_site_commands_do_not_define_migrate_to(self):
		import click

		import frappe.commands.site as site_commands

		defined = [obj.name for obj in vars(site_commands).values() if isinstance(obj, click.Command)] + [
			c.name for c in site_commands.commands
		]
		self.assertNotIn(
			"migrate-to",
			defined,
			"@dokos: frappe.commands.site defines a 'migrate-to' command; it imports the "
			"Frappe Cloud migrator the fork deleted — an upstream port resurrected it.",
		)


class TestDokosParallelShardsByRecordedDuration(FrappeTestCase):
	"""run-parallel-tests splits shards by ``<app>/tests/test_durations.json`` when the app ships it.

	``get_test_durations`` (15475076bd6) feeds ParallelTestRunner.get_test_file_list. The
	frappe#46522 port (!12657) replaced it with upstream's ``report_flaky`` in a conflict and
	left the call in place: every parallel CI run then failed with a NameError (Mode A).
	"""

	def test_slow_file_gets_its_own_shard(self):
		from frappe import parallel_test_runner

		with tempfile.TemporaryDirectory() as root:
			app_path = os.path.join(root, "app")
			os.makedirs(os.path.join(app_path, "tests"))
			with open(os.path.join(app_path, "tests", "test_durations.json"), "w") as f:
				f.write('{"app/test_a.py": 100, "app/test_b.py": 1, "app/test_c.py": 1, "app/test_d.py": 1}')
			tests = [[app_path, name] for name in ("test_a.py", "test_b.py", "test_c.py", "test_d.py")]

			runner = object.__new__(parallel_test_runner.ParallelTestRunner)
			runner.app, runner.total_builds, runner.selected_tests = "app", 2, None
			with (
				patch.object(frappe, "get_app_path", lambda app, *parts: os.path.join(app_path, *parts)),
				patch.object(parallel_test_runner, "get_all_tests", lambda app: tests),
			):
				runner.build_number = 1
				first = runner.get_test_file_list()
				runner.build_number = 2
				second = runner.get_test_file_list()

		self.assertEqual(first, [[app_path, "test_a.py"]])
		self.assertEqual([name for _, name in second], ["test_b.py", "test_c.py", "test_d.py"])
