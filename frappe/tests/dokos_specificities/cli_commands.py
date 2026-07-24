# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — bench CLI commands and the test runner's coverage config.

The ``frappe.commands.*`` modules expose a ``commands`` list that bench aggregates into a
name-keyed registry (``frappe.utils.bench_helper.get_app_commands``: ``ret[command.name] = command``).
A duplicate ``command.name`` therefore silently overwrites the earlier entry and removes a
command from the CLI — no import error, no crash.
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import os
import tempfile
import textwrap
from collections import Counter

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
