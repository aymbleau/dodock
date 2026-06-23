# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — bench CLI commands.

The ``frappe.commands.*`` modules expose a ``commands`` list that bench aggregates into a
name-keyed registry (``frappe.utils.bench_helper.get_app_commands``: ``ret[command.name] = command``).
A duplicate ``command.name`` therefore silently overwrites the earlier entry and removes a
command from the CLI — no import error, no crash.
See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from collections import Counter

from frappe.commands.translate import commands as translate_commands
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
