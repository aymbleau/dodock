# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — background jobs / scheduler.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import ast
import inspect

from frappe.tests.utils import FrappeTestCase


class TestDokosSchedulerLazyImports(FrappeTestCase):
	"""@dokos: ``croniter``/``filelock`` stay function-local imports in scheduler.py.

	Both libraries pull in the asyncio stack, and ``frappe.utils.scheduler`` is imported at
	module scope by request-path code (``frappe.desk.form.save``, ``frappe.model.rename_doc``,
	``frappe.desk.doctype.bulk_update.bulk_update``, ...) — a module-level import here would
	load asyncio on every desk request, not just inside the long-running scheduler process.

	Upstream's current file has these at module level because it applied ``45b1e6b08f``
	("perf: lazy-import filelock and croniter") *before* ``f7ff829ea7`` ("perf: Merge worker
	and scheduler", which moved the import to module scope as a side effect). Dokos has both
	commits too - ``f7ff829ea7`` landed in 2024 as ``45150fadd6`` (see ``FrappeWorker`` in
	background_jobs.py) - but in the opposite order: ``45b1e6b08f`` landed much later
	(2026-08-12, via the ft-pr-41867 "reduce active memory footprint" sweep, PR #39807) and
	is the one whose effect currently stands. Not a missing port; a later, deliberate one
	whose ordering happens to differ from upstream's. That same lazy-import sweep already
	caused two other dokos regressions fixed separately (PDF cover pages, google calendar) -
	this is the same failure shape a third time. A port of a later scheduler.py PR
	(ft-pr-40866, upstream #40866) reproduced upstream's now-module-level imports verbatim,
	leaving a duplicate, dead `FileLock`/`CroniterBadCronError` import at both scopes
	(flagged by ruff as F811) and silently undoing the lazy-loading. No ``@dokos`` marker
	existed on this before.
	"""

	def test_croniter_and_filelock_are_not_imported_at_module_scope(self):
		import frappe.utils.scheduler as scheduler

		tree = ast.parse(inspect.getsource(scheduler))
		top_level_modules = set()
		for node in tree.body:
			if isinstance(node, ast.ImportFrom) and node.module:
				top_level_modules.add(node.module)
			elif isinstance(node, ast.Import):
				top_level_modules.update(alias.name for alias in node.names)

		for heavy_module in ("croniter", "filelock"):
			self.assertNotIn(
				heavy_module,
				top_level_modules,
				f"@dokos: {heavy_module} must stay a function-local import in "
				"frappe/utils/scheduler.py - a module-level import loads the asyncio stack on "
				"every request that transitively imports this module (form save, rename, "
				"bulk update, ...), not just inside the scheduler process.",
			)

	def test_start_scheduler_and_enqueue_events_still_import_them_locally(self):
		import frappe.utils.scheduler as scheduler

		for func, heavy_module in (
			(scheduler.start_scheduler, "filelock"),
			(scheduler.enqueue_events, "croniter"),
		):
			source = inspect.getsource(func)
			self.assertIn(
				heavy_module,
				source,
				f"@dokos: {func.__name__}() must import {heavy_module} locally so the module "
				"keeps working without a module-level import.",
			)


class TestDokosStopTaskHelper(FrappeTestCase):
	"""@dokos: ``background_task._stop_task(task)`` holds the stop logic, apart from ``stop_task``.

	``cancel_email_group_sync`` (email_group.py) imports ``_stop_task`` and calls it on its
	own Background Task after its own permission checks, so it must not go through the
	owner / ``allow_user_cancellation`` checks of the whitelisted ``stop_task`` (origin
	bfa0182e2aa). The port of upstream #43507 (ft-pr-43507, MR !12321) resolved its conflict
	to upstream's single ``stop_task`` and deleted the helper, which left the mailing-list
	cancel button raising ImportError.
	"""

	def test_stop_task_helper_rejects_a_finished_task(self):
		import frappe
		from frappe.core.doctype.background_task import background_task

		with self.assertRaises(frappe.InvalidStatusError):
			background_task._stop_task(frappe._dict(name="x", task_id="x", status="Completed"))

	def test_stop_task_delegates_and_helper_stops_internal_doctypes(self):
		from frappe.core.doctype.background_task import background_task

		def called_names(func):
			tree = ast.parse(inspect.getsource(func))
			return {
				node.func.id
				for node in ast.walk(tree)
				if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
			}

		self.assertIn(
			"_stop_task",
			called_names(background_task.stop_task),
			"@dokos: stop_task must delegate to _stop_task so both entry points stop a task the same way.",
		)
		self.assertIn(
			"handle_internal_doctypes",
			called_names(background_task._stop_task),
			"_stop_task must cancel the Prepared Report behind a task (upstream #43507).",
		)


class TestDokosDeduplicationJobIdMessage(FrappeTestCase):
	"""@dokos: the missing-``job_id`` error of ``enqueue(deduplicate=True)`` is translated.

	Dokos fixed upstream's "paramater" typo in the message and translated the corrected
	msgid in fr.po (f6ad672fc79). The port of upstream #45840 (ft-pr-45840, MR !12482)
	resolved its conflict to upstream's spelling, so French users got the English text.
	"""

	def test_missing_job_id_message_is_translated_in_french(self):
		import frappe

		frappe.local.lang = "fr"
		self.addCleanup(setattr, frappe.local, "lang", "en")
		frappe.local.message_log = []
		with self.assertRaises(frappe.ValidationError):
			frappe.enqueue("frappe.ping", deduplicate=True)
		self.assertIn("Le paramètre `job_id`", frappe.local.message_log[-1]["message"])
