# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Notifications (generalized external collaboration webhook).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosNotificationExternalCollaboration(FrappeTestCase):
	"""@dokos: Notification keeps the generalized webhook channel and its Block Editor rendering.

	The fork generalized Slack into a multi-service webhook doctype (Slack / Teams / Discord /
	Ntfy / Raven ...). Upstream PR #44113 adopted the same design under its own names, so the
	fork converged on them: channel "Webhook" (was "External Collaboration Tool"), field
	``notification_webhook_url`` (was ``incoming_webhook_url``), doctype "Notification Webhook
	URL" (was "Incoming Webhook URL"). The dokos data is moved by
	``patches/dokos/v5_0/rename_incoming_webhook_url`` and
	``patches/dokos/v5_0/migrate_external_collaboration_notifications``.

	What stays dokos-specific: ``send_webhook_message`` and ``send_an_email`` render via
	``render()`` so Block Editor messages render to HTML, and ``render()`` forces
	``restrict_globals`` (the PR #39999 security intent). The #44113 port rendered the webhook
	message with a direct ``render_template(self.message, ...)`` (raw Block Editor JSON posted)
	and inlined upstream's validation in place of ``validate_message_content()``.
	"""

	@staticmethod
	def _method_source(name):
		import inspect

		from frappe.email.doctype.notification.notification import Notification

		return inspect.getsource(getattr(Notification, name))

	@staticmethod
	def _meta_json():
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		return json.loads(path.read_text(encoding="utf-8"))

	def test_dispatch_targets_an_existing_method(self):
		from frappe.email.doctype.notification.notification import Notification

		self.assertTrue(
			hasattr(Notification, "send_webhook_message"),
			"@dokos: send_webhook_message() was dropped — send_notification_by_channel() "
			"dispatches the 'Webhook' channel to it by name.",
		)
		dispatch = self._method_source("send_notification_by_channel")
		self.assertIn('self.channel == "Webhook"', dispatch)
		self.assertIn("self.send_webhook_message(", dispatch)

	def test_webhook_message_is_rendered_through_render(self):
		notification = frappe.new_doc("Notification")
		notification.update(
			{
				"channel": "Webhook",
				"notification_webhook_url": "_Test Dokos Webhook",
				"message_type": "Block Editor",
				"message": "",
				"message_block_editor": "{}",
			}
		)
		webhook = frappe._dict(send=lambda **kwargs: sent.update(kwargs))
		sent = {}
		with (
			patch.object(frappe, "get_doc", return_value=webhook),
			patch.object(type(notification), "render", return_value="<p>rendered</p>") as render,
		):
			notification.send_webhook_message(
				frappe._dict(doctype="ToDo", name="x", meta=frappe._dict(istable=0)), {"doc": {}}
			)
		render.assert_called_once()
		self.assertEqual(
			sent.get("message"),
			"<p>rendered</p>",
			"@dokos: the webhook message must go through render() so Block Editor messages "
			"render to HTML — a direct render_template(self.message, ...) posts raw JSON.",
		)

	def test_validate_keeps_validate_message_content(self):
		self.assertIn(
			"self.validate_message_content()",
			self._method_source("validate"),
			"@dokos: validate() must call validate_message_content(): it defaults message_type "
			"and skips Jinja validation of Block Editor messages.",
		)
		self.assertIn('"Webhook"', self._method_source("validate_message_content"))

	def test_send_an_email_renders_through_render(self):
		source = self._method_source("send_an_email")
		self.assertIn(
			"self.render(context)",
			source,
			"@dokos: send_an_email() must build its message via render() to preserve Block "
			"Editor handling; a direct render_template(self.message, ...) sends raw JSON.",
		)

	def test_render_forces_restrict_globals(self):
		source = self._method_source("render")
		self.assertIn(
			"restrict_globals=True",
			source,
			"@dokos: render() must force restrict_globals=True (upstream PR #39999 intent) so "
			"the Email / Webhook render path stays sandboxed.",
		)

	def test_create_system_notification_renders_with_restrict_globals(self):
		"""@dokos: every render_template in create_system_notification keeps restrict_globals.

		The unified-notification port (#39930) introduced an inner ``_render`` helper for the
		System Notification subject/title/description templates and rendered them *without*
		``restrict_globals=True`` — re-opening the SSTI surface that every other render_template
		call in this controller closes. The fix forces the kwarg; this guard fails the moment a
		future port drops it from any render path in the method.
		"""
		source = self._method_source("create_system_notification")
		render_calls = source.count("render_template(")
		self.assertGreater(
			render_calls,
			0,
			"create_system_notification() no longer renders any template — the guard's "
			"assumption changed; revisit this test.",
		)
		self.assertEqual(
			render_calls,
			source.count("restrict_globals=True"),
			"@dokos: every frappe.render_template() in create_system_notification() must pass "
			"restrict_globals=True (matching the rest of this controller — PR #39999 intent). "
			"A render path without it lets a System Notification template reach Jinja globals.",
		)

	def test_notification_channel_options_are_converged(self):
		meta = self._meta_json()
		channel = next(f for f in meta["fields"] if f.get("fieldname") == "channel")
		options = channel["options"].split("\n")
		self.assertIn("Webhook", options)
		self.assertNotIn("External Collaboration Tool", options)
		self.assertNotIn("Slack", options)
		fieldnames = [f.get("fieldname") for f in meta["fields"]]
		self.assertIn("notification_webhook_url", fieldnames)
		self.assertNotIn(
			"incoming_webhook_url",
			fieldnames,
			"@dokos: the pre-#44113 link field must not survive next to notification_webhook_url.",
		)

	def test_subject_is_visible_and_mandatory_for_webhook(self):
		"""@dokos: Subject is shown and required for the webhook channel.

		``validate_message_content()`` validates ``self.subject`` for "Webhook" and
		``autoname()`` names the rule after it. The #44113 port also added a second ``subject``
		field definition next to the fork's own one, so check there is exactly one.
		"""
		subjects = [f for f in self._meta_json()["fields"] if f.get("fieldname") == "subject"]
		self.assertEqual(len(subjects), 1, "@dokos: Notification defines 'subject' more than once.")
		for key in ("depends_on", "mandatory_depends_on"):
			self.assertIn("'Webhook'", subjects[0].get(key) or "")

	def test_import_normalizes_dokos_exports(self):
		from frappe.email.doctype.notification.notification import Notification

		docdict = {"channel": "External Collaboration Tool", "incoming_webhook_url": "Team chat"}
		Notification.prepare_for_import(docdict)
		self.assertEqual(
			docdict,
			{"channel": "Webhook", "notification_webhook_url": "Team chat"},
			"@dokos: JSON exports and fixtures made before #44113 use the dokos channel and field.",
		)

	def test_dokos_webhook_patches_are_registered(self):
		from frappe.modules.patch_handler import PatchType, get_patches_from_app

		self.assertIn(
			"frappe.patches.dokos.v5_0.rename_incoming_webhook_url",
			get_patches_from_app("frappe", PatchType.pre_model_sync),
			"@dokos: 'Incoming Webhook URL' must be renamed before the model sync, or the "
			"'Notification Webhook URL' fixture is imported as an empty second doctype.",
		)
		self.assertIn(
			"frappe.patches.dokos.v5_0.migrate_external_collaboration_notifications",
			get_patches_from_app("frappe", PatchType.post_model_sync),
		)

	def test_migration_moves_dokos_channel(self):
		from frappe.patches.dokos.v5_0 import migrate_external_collaboration_notifications as patch_module

		frappe.db.savepoint("dokos_webhook_migration")
		self.addCleanup(frappe.db.rollback, save_point="dokos_webhook_migration")
		webhook = frappe.get_doc(
			doctype="Notification Webhook URL",
			webhook_name=f"_Test Dokos Webhook {frappe.generate_hash(length=6)}",
			service="Slack",
			webhook_url="https://hooks.example.com/dokos",
		).insert()
		notification = frappe.get_doc(
			doctype="Notification",
			name=f"_Test Dokos Webhook Migration {frappe.generate_hash(length=6)}",
			document_type="ToDo",
			event="New",
			channel="Webhook",
			notification_webhook_url=webhook.name,
			subject="Dokos webhook migration",
			enabled=0,
		).insert()
		frappe.db.set_value("Notification", notification.name, "channel", "External Collaboration Tool")

		patch_module.execute()

		self.assertEqual(frappe.db.get_value("Notification", notification.name, "channel"), "Webhook")

	def test_notification_field_order_is_intact(self):
		"""@dokos: the Notification form layout must survive an upstream field_order splice.

		The unified-notification port replaced the fork's ``col_break_1`` entry with upstream's
		``sender / send_system_notification / notification_type / notification_title /
		notification_message / sender_email / section_break_9`` block. dokos already listed
		``sender``, ``sender_email`` and ``send_system_notification`` in its own (reordered)
		"Sending channel" section, so the splice left three duplicate entries, an orphan
		``section_break_9`` with no field definition, and dropped ``col_break_1``.

		Meta.sort_fields() -> _update_fields_based_on_order() emits one DocField per
		``field_order`` entry, so a duplicated entry renders that field **twice** on the form
		(and drops the Trigger section's column break). PR #42472 edits the same block; this
		guard fails on any duplicate or dangling entry.
		"""
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		field_order = meta["field_order"]
		duplicates = sorted({name for name in field_order if field_order.count(name) > 1})
		self.assertEqual(
			duplicates,
			[],
			"@dokos: Notification.field_order lists these fieldnames more than once: "
			f"{duplicates}. Meta.sort_fields() emits one DocField per entry, so each duplicate "
			"renders the field twice on the form — an upstream field_order block was spliced in "
			"on top of the fork's own ordering instead of being merged with it.",
		)
		defined = {f["fieldname"] for f in meta["fields"]}
		dangling = [name for name in field_order if name not in defined]
		self.assertEqual(
			dangling,
			[],
			f"@dokos: Notification.field_order references undefined fieldnames: {dangling}. "
			"They are silently dropped by Meta.sort_fields(), hiding the fact that the fork's "
			"layout was overwritten by an upstream block.",
		)
		fieldnames = [f["fieldname"] for f in meta["fields"]]
		self.assertEqual(
			sorted({name for name in fieldnames if fieldnames.count(name) > 1}),
			[],
			"@dokos: Notification defines a field twice (the #44113 port added a second 'subject').",
		)
		for name in (
			"sender",
			"sender_email",
			"send_system_notification",
			"notification_type",
			"trigger_section",
		):
			self.assertIn(
				name,
				field_order,
				f"@dokos: '{name}' (fork's Sending channel / Trigger layout) must stay in field_order "
				"— the #44113 port replaced that block with upstream's and hid these fields.",
			)
		self.assertIn(
			"col_break_1",
			field_order,
			"@dokos: 'col_break_1' (the Trigger section's column break) must stay in "
			"field_order — the unified-notification port overwrote it with upstream's "
			"sender/sender_email block, collapsing the Trigger section into a single column.",
		)


class TestDokosSystemNotificationRuleBackfill(FrappeTestCase):
	"""@dokos: the notification_title -> subject backfill must cover fork-only rules.

	Upstream PR #42472 dropped ``notification_title`` / ``notification_message`` from the
	Notification rule and shipped
	``frappe.patches.v16_0.backfill_system_notification_rule_fields`` to move the headline
	into ``subject``. Its ``WHERE`` only matches ``channel = 'System Notification'``, which
	is complete upstream — Slack rules always showed Subject.

	It is *not* complete in dokos: the same commit that introduced ``notification_title``
	also narrowed ``subject``'s ``depends_on`` to ``in_list(['Email', 'Slack'], doc.channel)``,
	so an "External Collaboration Tool" rule with ``send_system_notification`` ticked has an
	empty ``subject`` and keeps its headline only in ``notification_title``. Restricting the
	backfill to the channel silently loses those headlines.
	"""

	def test_backfill_covers_send_system_notification_rules(self):
		import inspect

		from frappe.patches.v16_0 import backfill_system_notification_rule_fields as patch

		source = inspect.getsource(patch.execute)
		self.assertIn(
			"send_system_notification",
			source,
			"@dokos: the backfill must also move notification_title -> subject for rules that "
			"only tick `send_system_notification` on another channel. dokos's External "
			"Collaboration Tool rules have an empty subject (upstream's 'Slack' depends_on hid "
			"the field), so a channel-only WHERE drops their in-app headline.",
		)


class TestDokosExternalLinkSummaryFields(FrappeTestCase):
	"""@dokos: get_external_links() keeps the summary_fields feature + base_filters naming.

	The fork extends the form-dashboard "external links" counts with per-doctype field
	sums: ``_get_linked_document_counts()`` builds a ``doctype -> summary_fields`` map from
	the transactions config (``# @dokos``) and threads ``summary_fields`` into *every*
	``get_external_links()`` call, which then computes ``total_sum`` / ``open_sum`` via
	``get_field_sum()`` (``# @dokos``). The body also renames its filter dict to
	``base_filters`` (``# @dokos: avoid mutation``) so open-count filters never leak into the
	count query.

	Upstream PR #40585 refactored ``get_external_links()`` into a 3-arg
	``(doctype, name, links)`` helper and extracted ``has_external_link_field()``. Merged
	naively this dropped the ``summary_fields`` parameter and renamed the local dict to
	``filters`` on the assignment line *only*, while the body still referenced
	``base_filters`` and ``summary_fields`` -> ``NameError`` on every external-link probe
	(form-dashboard counts for any doctype) and ``TypeError`` at the 4-arg call sites. It
	also dropped ``summary_fields`` from the new ``has_external_link_field`` branch. This
	guard fails if any leg regresses.
	"""

	def test_signature_keeps_summary_fields(self):
		import inspect

		from frappe.desk.notifications import get_external_links

		self.assertIn(
			"summary_fields",
			inspect.signature(get_external_links).parameters,
			"@dokos: get_external_links() must accept summary_fields — "
			"_get_linked_document_counts() calls it with 4 args to compute field sums.",
		)

	def test_external_link_probe_computes_summary_without_crashing(self):
		from frappe.desk.notifications import get_external_links

		# A well-formed links config + summary_fields must run end-to-end. On the botched
		# #40585 merge this raised NameError('base_filters') / NameError('summary_fields').
		result = get_external_links(
			"ToDo",
			"dokos-nonexistent-ref",
			{"fieldname": "reference_name"},
			summary_fields={"field": "reference_name", "label": "Ref"},
		)
		self.assertIn(
			"total_sum",
			result,
			"@dokos: summary_fields must yield a total_sum — the field-sum feature "
			"(get_field_sum) was dropped from get_external_links().",
		)

	def test_both_external_call_sites_thread_summary_fields(self):
		import inspect

		from frappe.desk import notifications

		source = inspect.getsource(notifications._get_linked_document_counts)
		self.assertEqual(
			source.count("get_external_links("),
			source.count("get_external_links(d, name, links, summary_fields"),
			"@dokos: every get_external_links() call in _get_linked_document_counts() must "
			"thread summary_fields — the has_external_link_field() branch added by PR #40585 "
			"must not silently drop it.",
		)

	def test_per_fieldname_probe_keeps_summary_fields(self):
		from frappe.desk.notifications import get_external_links

		# Upstream PR #44480 counts a doctype once per link field. Its snapshot port replaced
		# the summary_fields argument with the fieldname one, and the missing-field guard must
		# check the field being counted, not the dashboard-wide default.
		result = get_external_links(
			"ToDo",
			"dokos-nonexistent-ref",
			frappe._dict(fieldname="dokos_nonexistent_column"),
			{"field": "reference_name", "label": "Ref"},
			"reference_name",
		)
		self.assertEqual(result.get("fieldname"), "reference_name")
		self.assertIn(
			"total_sum",
			result,
			"@dokos: a per-fieldname external-link count must still compute the summary_fields sums.",
		)


class TestDokosExternalLinkMissingFieldnameGuard(FrappeTestCase):
	"""@dokos: a misconfigured link reports 0 instead of 500-ing the whole Connections tab.

	``Meta.add_doctype_links()`` promotes the first non-hidden DocType Link's
	``link_fieldname`` to the dashboard-wide default ``fieldname``, and
	``get_external_link_fieldname()`` then applies that default to *every* item without a
	``non_standard_fieldnames`` entry — items appended by ``override_doctype_dashboards``
	hooks (they run after ``add_doctype_links``), items pushed from the client via
	dashboard.js ``add_transactions()`` (the server never sees them), or a single mistyped
	Connections row. Probing a column the target doctype doesn't have raises
	``Unknown column ... in 'WHERE'`` out of the whitelisted ``get_open_count``, so *no*
	badge on the tab renders.

	Upstream (5377c75993) removed the ``try/except Exception -> {"count": 0}`` wrapper that
	used to absorb this and replaced it with a ``has_external_link_field()`` precondition on
	the *internal-links fallback* branch only, leaving the plain external branch and every
	direct caller unguarded. The fork moves the precondition inside ``get_external_links()``
	and lets ``get_doc_count()`` treat a missing column/table like a statement timeout.
	This guard fails if either leg regresses.
	"""

	def test_probe_with_unknown_fieldname_returns_zero(self):
		from frappe.desk.notifications import get_external_links

		result = get_external_links("ToDo", "dokos-nonexistent-ref", {"fieldname": "dokos_no_such_column"})
		self.assertEqual(
			result,
			{"doctype": "ToDo", "count": 0, "open_count": 0},
			"@dokos: get_external_links() must skip the probe when the resolved link fieldname "
			"exists on neither the doctype nor its child tables — querying it raises "
			"'Unknown column' and 500s the whole Connections tab.",
		)

	def test_doc_count_treats_missing_column_like_a_timeout(self):
		from frappe.desk.notifications import get_doc_count

		self.assertEqual(
			get_doc_count("ToDo", {"dokos_no_such_column": "x"}),
			"?",
			"@dokos: get_doc_count() must absorb a missing column/table "
			"(frappe.db.is_missing_table_or_column) instead of re-raising — it is the backstop "
			"for filters that slip past the has_external_link_field() guard.",
		)

	def test_open_count_survives_a_misconfigured_client_item(self):
		from frappe.desk.notifications import get_open_count

		todo = frappe.get_doc(doctype="ToDo", description="dokos external link guard").insert()

		# the whitelisted endpoint accepts caller-supplied items (dashboard.js
		# add_transactions); they inherit the dashboard-wide fieldname, which User lacks
		counts = get_open_count("ToDo", todo.name, items=["User"])["count"]
		self.assertIn(
			{"doctype": "User", "open_count": 0, "count": 0},
			counts["external_links_found"],
			"@dokos: a client-supplied item whose link fieldname does not exist must report 0 — "
			"raising here takes down every badge on the Connections tab.",
		)


class TestDokosOpenCountTimeoutContract(FrappeTestCase):
	"""@dokos: a statement timeout in get_open_count() never masquerades as "no connections".

	Two legs (origin 825325e27c1): a timed-out heatmap (``get_timeline_data``) query must
	keep the link counts already computed, and a timed-out *count* query must return an
	explicit ``"error": "timeout"`` with empty link lists — upstream returns
	``{"count": []}``, which form/dashboard.js caches as a successful load, leaving every
	connection blank until a reload.

	These guards used to live only in the upstream-owned test_dashboard_connections.py,
	which the #43399 port (execution_timeout context manager) overwrote wholesale,
	deleting them. This guard fails if either leg regresses.
	"""

	def setUp(self):
		self.todo = frappe.get_doc(doctype="ToDo", description="dokos open count timeout guard").insert()

	def test_heatmap_timeout_keeps_counts(self):
		from frappe.desk.notifications import get_open_count

		def slow_timeline(doctype, name):
			raise Exception("statement timeout")

		with (
			patch.object(
				frappe, "get_meta_module", return_value=frappe._dict(get_timeline_data=slow_timeline)
			),
			patch.object(frappe.db, "is_statement_timeout", return_value=True),
		):
			result = get_open_count("ToDo", self.todo.name, items=[])

		self.assertNotIn(
			"error",
			result,
			"@dokos: a heatmap (get_timeline_data) timeout must be absorbed in "
			"_get_linked_document_counts — letting it escape discards the counts computed before it.",
		)
		self.assertNotIn("timeline_data", result)
		self.assertEqual(result["count"], {"external_links_found": [], "internal_links_found": []})

	def test_count_timeout_is_flagged(self):
		from frappe.desk.notifications import get_open_count

		with (
			patch("frappe.desk.notifications._get_linked_document_counts", side_effect=Exception("timeout")),
			patch.object(frappe.db, "is_statement_timeout", return_value=True),
		):
			result = get_open_count("ToDo", self.todo.name)

		self.assertEqual(
			result,
			{"count": {"external_links_found": [], "internal_links_found": []}, "error": "timeout"},
			"@dokos: a timed-out count must be flagged with 'error': 'timeout' — upstream's "
			"{'count': []} is cached by form/dashboard.js as a successful, empty load.",
		)


class TestDokosExternalLinkDuplicateChildTablePath(FrappeTestCase):
	"""@dokos: the duplicate-child-link external-link path keeps the fork's card contract.

	Upstream PR #42377 added a second external-link path: when *several* child tables of the
	target doctype carry the same link fieldname, a plain ``{fieldname: name}`` filter resolves
	to whichever child table is scanned first, so ``get_external_links()`` hands off to
	``get_external_links_in_child_tables()``, which ``or_filters`` across all of them and
	returns the matching ``names`` for the client to route by.

	Ported naively, that hand-off is written against upstream's 3-arg
	``get_external_links(doctype, name, links)`` and upstream's 2-arg
	``get_doc_count(doctype, filters)``, so it:

	* drops the ``summary_fields`` parameter and the ``base_filters``/``with_first_name``
	  locals the fork's body still references -> ``NameError`` on *every* external-link probe
	  (Mode A: the whole Connections tab 500s, not just this path);
	* drops the ``has_external_link_field()`` precondition that keeps a misconfigured
	  dashboard fieldname from raising "Unknown column ... in 'WHERE'";
	* inlines ``frappe.get_meta(df.options)`` unguarded in the extracted
	  ``get_child_doctypes_with_field()``, losing the fork's ``DoesNotExistError`` skip for a
	  stale table field pointing at a deleted child doctype;
	* returns no ``docname`` and no ``total_sum``/``open_sum``, so a connection card resolved
	  through this path silently loses the fork's click-straight-through-to-the-only-match
	  behaviour and its financial summary (Mode B: compiles, upstream tests pass).

	This guard fails if any leg regresses.
	"""

	def test_child_table_path_signature_carries_summary_fields(self):
		import inspect

		from frappe.desk.notifications import get_external_links_in_child_tables

		self.assertIn(
			"summary_fields",
			inspect.signature(get_external_links_in_child_tables).parameters,
			"@dokos: get_external_links_in_child_tables() must accept summary_fields — "
			"a connection card resolved through the duplicate-child-link path must still "
			"render total_sum/open_sum like every other external link.",
		)

	def test_get_external_links_hands_summary_fields_to_the_child_table_path(self):
		import inspect

		from frappe.desk import notifications

		source = inspect.getsource(notifications.get_external_links)
		self.assertIn(
			"summary_fields",
			source.split("get_external_links_in_child_tables(")[1].split(")")[0],
			"@dokos: the get_external_links_in_child_tables() hand-off must thread "
			"summary_fields — upstream's 5-arg call drops the fork's field sums.",
		)

	def test_child_table_path_returns_docname_and_summary(self):
		from frappe.desk.notifications import get_external_links_in_child_tables

		todo = frappe.get_doc(doctype="ToDo", description="dokos duplicate child link guard").insert()

		# stand in for the real duplicate-child-table topology: `names` is what the fork's
		# card contract is built on, whatever produced it.
		result = get_external_links_in_child_tables(
			"ToDo",
			todo.name,
			"name",
			["ToDo"],
			{"name": todo.name},
			summary_fields={"field": "name", "label": "Ref"},
		)

		self.assertEqual(result["names"], [todo.name])
		self.assertEqual(
			result.get("docname"),
			todo.name,
			"@dokos: a single match must come back as `docname` — dashboard.js turns it into "
			"an href on the connection card so the user goes straight to the document "
			"instead of a one-row list view.",
		)
		self.assertIn(
			"total_sum",
			result,
			"@dokos: summary_fields must yield a total_sum on this path too — the field-sum "
			"feature was dropped from get_external_links_in_child_tables().",
		)

	def test_get_doc_count_keeps_with_first_name(self):
		import inspect

		from frappe.desk.notifications import get_doc_count

		self.assertIn(
			"with_first_name",
			inspect.signature(get_doc_count).parameters,
			"@dokos: get_doc_count() must keep with_first_name — get_external_links() unpacks "
			"a 2-tuple from it to fill the card's `docname`.",
		)

	def test_child_doctypes_skips_a_deleted_child_doctype(self):
		from frappe.desk.notifications import get_child_doctypes_with_field

		meta = frappe.get_meta("ToDo")
		stale = frappe._dict(fieldname="dokos_stale", fieldtype="Table", options="Dokos No Such Child")

		with (
			patch.object(meta, "get_table_fields", return_value=[stale]),
			patch.object(
				frappe,
				"get_meta",
				side_effect=lambda dt, *a, **kw: meta if dt == "ToDo" else _raise_missing(dt),
			),
		):
			self.assertEqual(
				get_child_doctypes_with_field("ToDo", "dokos_no_such_column"),
				[],
				"@dokos: a stale table field pointing at a deleted child doctype must be "
				"skipped, not blow up the whole Connections tab.",
			)


def _raise_missing(doctype):
	raise frappe.DoesNotExistError(doctype)


class TestDokosNotificationDefaultCalendar(FrappeTestCase):
	"""@dokos: Notification Settings keeps the per-user "Default displayed calendar" control.

	dokos lets each user choose which calendar doctype the notification bell's Events tab
	shows: the ``default_calendar`` Select field, populated from the ``calendars`` hook via
	``get_calendar_options()`` (``# @dokos``) and consumed by notifications.js
	(``EventsView``: ``this.settings.default_calendar || "Event"``). Upstream frappe has no
	such field.

	The unified-notification refactor (#39930) rebuilt the Notification Settings form to add
	the email-types grid and, in doing so, dropped ``default_calendar`` from ``field_order``
	and deleted the ``setup_calendar_options`` form handler — orphaning the whitelisted
	endpoint and the JS reader (the ``frm.trigger("setup_calendar_options")`` call was left
	dangling). This guard fails if any leg of the feature regresses.

	The panel-redesign port (#41651) hit the other end: ``EventsView`` was rewritten to call
	``frappe.desk.doctype.event.event.get_events`` on a hardcoded ``Event``, dropping the
	``default_calendar`` read, the ``__calendar_js`` resolution of ``get_events_method`` /
	``field_map`` and the ``/desk/<slug(calendar)>/`` route — the setting became dead again
	and any non-Event calendar rendered blank rows. Restored + re-tagged; ``_events_view_js``
	guards it.
	"""

	@staticmethod
	def _settings_path(filename):
		return Path(frappe.get_app_path("frappe")) / "desk/doctype/notification_settings" / filename

	@staticmethod
	def _events_view_js():
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/notifications/notifications.js"
		source = path.read_text(encoding="utf-8")
		return source[source.index("class EventsView") :]

	def test_default_calendar_in_field_order(self):
		meta = json.loads(self._settings_path("notification_settings.json").read_text(encoding="utf-8"))
		self.assertIn(
			"default_calendar",
			meta["field_order"],
			"@dokos: 'default_calendar' must stay in Notification Settings field_order — "
			"dropping it hides the per-user 'Default displayed calendar' control while "
			"notifications.js still reads settings.default_calendar.",
		)

	def test_get_calendar_options_endpoint_exists(self):
		from frappe.desk.doctype.notification_settings.notification_settings import get_calendar_options

		self.assertTrue(
			callable(get_calendar_options),
			"@dokos: get_calendar_options() is the whitelisted source of the default_calendar "
			"options and must not be removed as dead code.",
		)

	def test_events_view_reads_the_default_calendar(self):
		self.assertIn(
			"default_calendar",
			self._events_view_js(),
			"@dokos: notifications.js EventsView must read settings.default_calendar — "
			"hardcoding the Event doctype makes the per-user 'Default displayed calendar' "
			"setting (and get_calendar_options) dead code.",
		)

	def test_events_view_resolves_the_calendar_options(self):
		source = self._events_view_js()
		for token, why in (
			(
				"__calendar_js",
				"the calendar's own <doctype>_calendar.js is what declares its endpoint and field map",
			),
			(
				"get_events_method",
				"a dokos calendar fetches through its own method, not "
				"frappe.desk.doctype.event.event.get_events",
			),
			(
				"field_map",
				"a non-Event calendar names its start/end/title/color columns itself, so "
				"the rows render blank without the field_map fallbacks",
			),
			(
				"frappe.router.slug(",
				"an event must link to its own doctype's form, not always /desk/event",
			),
		):
			self.assertIn(
				token,
				source,
				f"@dokos: notifications.js EventsView must keep '{token}' — {why}.",
			)

	def test_events_view_reads_calendar_options_from_the_registry(self):
		# An app's `doctype_calendar_js` hook is appended after the doctype's own
		# <doctype>_calendar.js; when it doesn't end on an expression, eval()'s completion
		# value is undefined (seen with vt_internal's Event calendar: TypeError on
		# `get_events_method` at every desk load, and the notification panel never built).
		source = self._events_view_js()
		self.assertIn(
			"frappe.views.calendar[this.calendar]",
			source,
			"@dokos: EventsView must read the calendar options from frappe.views.calendar, "
			"like calendar.js does — not from eval()'s return value.",
		)
		self.assertIsNone(
			re.search(r"=\s*\(?[^;\n]*\beval\(", source),
			"@dokos: EventsView must not assign eval(meta.__calendar_js)'s completion value — "
			"it is undefined whenever a hooked calendar script ends on a statement.",
		)


class TestDokosEventsPortalMenu(FrappeTestCase):
	"""@dokos: the Events portal menu item (standard_portal_menu_items hook) is preserved.

	dokos ships an Events portal page (``/events``, "feat: Event portal" 7749a516da) and
	surfaces it in Portal Settings via the ``standard_portal_menu_items`` hook (consumed by
	portal_settings.py). Upstream frappe has no such entry. The unified-notification port
	(#39930) removed the whole hook block inside an unrelated notification commit; this guard
	fails if it is dropped again.
	"""

	def test_events_portal_menu_item_present(self):
		items = frappe.get_hooks("standard_portal_menu_items") or []
		routes = [item.get("route") for item in items if isinstance(item, dict)]
		self.assertIn(
			"/events",
			routes,
			"@dokos: the '/events' standard_portal_menu_items entry must stay in hooks.py — "
			"without it the dokos Events portal page disappears from Portal Settings.",
		)

	def test_events_route_resolves_to_the_event_list(self):
		"""The menu item points at ``/events``; only the ``website_route_rules`` hook serves it.

		``Event`` has a web view but no DocType route, so nothing else maps ``/events`` to the
		Event list (origin 999a54f5166, "New list view for event portal"). The Studio merge port
		(#44825) replaced that rule with its own ``/studio`` one, which left the menu item
		pointing at a 404.
		"""
		from frappe.utils import set_request
		from frappe.website.path_resolver import resolve_from_map

		frappe.cache.delete_value("website_route_rules")
		set_request(method="GET", path="/events")
		self.assertEqual(
			resolve_from_map("events"),
			"Event",
			"@dokos: '/events' no longer resolves to the Event list — restore the "
			'{"from_route": "/events", "to_route": "Event"} entry in hooks.py website_route_rules.',
		)


class TestDokosNotificationFormEditorSelect(FrappeTestCase):
	"""@dokos: the Notification form keeps its Editor selector and its Expedition section.

	Two fork-only pieces of ``notification.js`` / ``notification.json`` sit exactly where an
	upstream port lands, and neither carries an ``@dokos`` marker of its own — a marker diff
	sees nothing:

	* ``frappe.notification.setup_editor_type_select()`` (origin d5961509dd8, "Add Block
	  Editor and change form"). The fork's ``message_type`` Select is labelled "Editor" and
	  offers Rich Text / Block Editor on top of upstream's Markdown / HTML / Plain Text; the
	  ``message_type`` handler swaps the ``message`` control for the matching editor. This
	  helper unlocks the selector for Email / System Notification, pins the channels that
	  cannot carry rich content (Webhook, SMS) to Markdown, and — via its
	  trailing ``frm.trigger("message_type")`` — is what actually installs the right editor on
	  ``refresh`` and on every ``channel`` change. Upstream has no equivalent.
	* the "Expedition" block of ``field_order``: ``notification_webhook_url`` (formerly
	  ``incoming_webhook_url``), ``column_break_10`` and ``trigger_section``. Upstream's
	  neighbouring entries are ``filters_section`` / ``event``; #44113 spliced them over it.

	The Email-Template fetch port (#42438) wrote its new ``fetch_email_template`` helper over
	``setup_editor_type_select`` — deleted while ``refresh()`` and ``channel()`` both still
	called it (``TypeError: ... is not a function`` on opening any Notification, and the
	``message`` control never becoming the selected editor) — and spliced upstream's
	``field_order`` context in on top of the Expedition block, leaving ``slack_webhook_url``
	dangling, ``event`` duplicated and the fork's webhook field unrenderable. The Email-Template
	link port (#42950) repeated both clobbers while reverting #42438.

	The ``message_type`` handler also rebuilds ``message`` from a bare df, so it must carry the
	meta's ``depends_on`` over (``!doc.email_template`` since #42950) — upstream never swaps the
	control, so its port cannot see that interaction.
	"""

	@staticmethod
	def _notification_js():
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.js"
		return path.read_text(encoding="utf-8")

	@staticmethod
	def _notification_json():
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		return json.loads(path.read_text(encoding="utf-8"))

	@classmethod
	def _namespace_members(cls):
		"""Top-level keys of the ``frappe.notification = { ... }` object literal."""
		source = cls._notification_js()
		start = source.index("frappe.notification = {")
		body = source[start : source.index("\n};", start)]
		return set(re.findall(r"^\t([A-Za-z_$][\w$]*)\s*[:(]", body, re.MULTILINE))

	def test_every_frappe_notification_call_site_is_defined(self):
		source = self._notification_js()
		called = set(re.findall(r"frappe\.notification\.([A-Za-z_$][\w$]*)\s*\(", source))
		self.assertTrue(called, "no frappe.notification.*() call sites found — revisit this guard.")
		missing = sorted(called - self._namespace_members())
		self.assertEqual(
			missing,
			[],
			f"@dokos: notification.js calls frappe.notification.{{{','.join(missing)}}}() but no "
			"longer defines it. A port written against upstream's file overwrote a fork-only "
			"helper and left its call sites in place — the form throws "
			"'TypeError: ... is not a function' the moment it is opened.",
		)

	def test_setup_editor_type_select_keeps_the_fork_channels(self):
		self.assertIn(
			"setup_editor_type_select",
			self._namespace_members(),
			"@dokos: frappe.notification.setup_editor_type_select() is the fork's Editor "
			"(message_type) gate — dropping it leaves the message control stuck on the "
			"default editor.",
		)
		source = self._notification_js()
		body = source[source.index("\tsetup_editor_type_select: function") :]
		body = body[: body.index("\n\t},")]
		for token, why in (
			(
				'"System Notification"',
				"a System Notification rule may pick any editor, like an Email one",
			),
			(
				'"Webhook"',
				"the webhook channel is pinned to Markdown like SMS",
			),
			(
				'frm.set_value("message_type", "Markdown")',
				"channels that cannot carry rich content are pinned to Markdown",
			),
			(
				'frm.trigger("message_type")',
				"this is what swaps the `message` control for the selected editor "
				"(Rich Text / Block Editor / Markdown / HTML / Plain Text)",
			),
		):
			self.assertIn(
				token,
				body,
				f"@dokos: setup_editor_type_select() must keep {token} — {why}.",
			)

	def test_message_editor_swap_keeps_the_message_depends_on(self):
		"""The swapped-in ``message`` control must inherit the meta's ``depends_on``.

		``layout.replace_field()`` installs the df it is given verbatim, so a bare
		``{label, fieldtype, fieldname}`` drops the JSON's ``depends_on: !doc.email_template``
		(upstream PR #42950) and the Message stays on the form next to an Email Template.
		"""
		source = self._notification_js()
		body = source[source.index("\tmessage_type(frm) {") :]
		body = body[: body.index("\n\t},")]
		self.assertIn(
			'depends_on: frappe.meta.get_docfield("Notification", "message")?.depends_on',
			body,
			"@dokos: the message_type handler rebuilds the `message` control for the selected "
			"editor — it must carry the meta's depends_on over, or the Message is shown even "
			"when an Email Template supplies the content.",
		)
		message = next(f for f in self._notification_json()["fields"] if f["fieldname"] == "message")
		self.assertIn("doc.email_template", message.get("depends_on") or "")

	def test_expedition_block_survives_an_upstream_field_order_splice(self):
		field_order = self._notification_json()["field_order"]
		for fieldname, why in (
			(
				"notification_webhook_url",
				"the generalized webhook target (formerly incoming_webhook_url)",
			),
			("column_break_10", "the Expedition section's column break"),
			("trigger_section", "the fork's Trigger section break"),
		):
			self.assertIn(
				fieldname,
				field_order,
				f"@dokos: Notification.field_order must keep '{fieldname}' — {why}. "
				"Meta.sort_fields() emits one DocField per field_order entry, so a dropped "
				"entry silently removes the field from the form.",
			)
		self.assertNotIn(
			"slack_webhook_url",
			field_order,
			"@dokos: 'slack_webhook_url' is upstream's fieldname and is not defined on the "
			"fork's Notification — its presence in field_order means an upstream block was "
			"spliced in over the fork's Expedition section.",
		)


class TestDokosNotificationWebhookUrlDoctypeIdentity(FrappeTestCase):
	"""@dokos: one webhook DocType, "Notification Webhook URL", with the dokos defaults.

	The fork generalized "Slack Webhook URL" into "Incoming Webhook URL"; upstream #44113 did
	the same as "Notification Webhook URL" and the fork converged on that name. The port left
	the old ``incoming_webhook_url/`` folder in place with its fixture renamed to "Notification
	Webhook URL" too — two fixtures for one DocType, each re-imported on ``bench migrate``.
	It also switched the Discord avatar fallback to ``frappe-logo.png``, which the fork does not
	ship (broken image); the fork uses ``dokos-logo-round.png`` (origin 1e2d95f0912).
	"""

	def _doctype_dir(self, folder):
		return Path(frappe.get_app_path("frappe")) / "integrations/doctype" / folder

	def test_single_webhook_doctype_fixture(self):
		self.assertFalse(
			self._doctype_dir("incoming_webhook_url").exists(),
			"@dokos: the pre-#44113 incoming_webhook_url/ folder must be gone — it duplicates "
			"the 'Notification Webhook URL' DocType.",
		)
		fixture = json.loads(
			(self._doctype_dir("notification_webhook_url") / "notification_webhook_url.json").read_text(
				encoding="utf-8"
			)
		)
		self.assertEqual(fixture.get("name"), "Notification Webhook URL")
		self.assertEqual(fixture.get("icon"), "webhook")
		self.assertEqual(
			fixture.get("title_field"),
			"service",
			"@dokos: the fork titles webhook records by their service (origin fe587859c0b).",
		)
		fieldnames = [f["fieldname"] for f in fixture["fields"]]
		self.assertIn(
			"show_document_link",
			fieldnames,
			"@dokos: the controller reads show_document_link; the fork's add_document_link "
			"name must not come back in the fixture.",
		)

	def test_discord_default_avatar_is_dokos(self):
		from frappe.integrations.doctype.notification_webhook_url.notification_webhook_url import (
			DiscordParameters,
		)

		params = frappe._dict(show_document_link=0, webhook_url="https://discord.example.com/hook")
		with patch.object(frappe, "get_website_settings", return_value=None):
			data = DiscordParameters(params, "Hello", "ToDo", "x").build_data()
		self.assertTrue(
			data["avatar_url"].endswith("/assets/frappe/images/dokos-logo-round.png"),
			"@dokos: the Discord avatar fallback must be dokos-logo-round.png — frappe-logo.png "
			"is not shipped by the fork.",
		)
		self.assertTrue((Path(frappe.get_app_path("frappe")) / "public/images/dokos-logo-round.png").exists())


class TestDokosNotificationPreviewUsesEmailTemplate(FrappeTestCase):
	"""@dokos: ``Notification.preview_message`` previews the Email Template body when one is set.

	Sending already uses ``get_email_template_content`` (origin 51b9d230f58); the preview must
	match what is sent. The #42927 port resolved its ``preview_message`` hunk by dropping the
	whole template branch, so the preview rendered the (hidden) Message field instead.
	"""

	def test_preview_renders_email_template(self):
		template = frappe.get_doc(
			doctype="Email Template",
			name="_Test Dokos Preview Template",
			subject="Subject {{ name }}",
			response="Template body for {{ description }}",
		).insert(ignore_if_duplicate=True)
		todo = frappe.get_doc(doctype="ToDo", description="dokos preview").insert()
		notification = frappe.get_doc(
			doctype="Notification",
			document_type="ToDo",
			channel="Email",
			email_template=template.name,
			message="Message field body",
		)

		preview = notification.preview_message(todo.name)

		self.assertIn("Template body for dokos preview", preview)
		self.assertNotIn("Message field body", preview)


class TestDokosNotificationSkipsNoreplyRecipients(FrappeTestCase):
	"""@dokos: ``Notification.get_list_of_recipients`` never returns a no-reply address.

	The fork filters every recipient / cc / bcc list through ``is_a_noreply_email_address``
	so an automatic notification is never sent to noreply@ / postmaster@-style mailboxes.
	The function is imported from ``frappe.utils`` at the top of the controller. The #43340
	port (owner notifications for Administrator) rewrote that import block to add
	``get_email_address`` and dropped ``is_a_noreply_email_address`` while the filter stayed
	(Mode A: ``NameError`` on every email notification). The upstream-file test
	``test_no_notification_to_noreply_addresses`` would be deleted along with the behaviour.
	The #46455 port (mail users at their email) resolved its conflict to upstream's plain
	``list(set(...))`` return and dropped both the filter and the import (Mode A, silent).
	"""

	def test_noreply_addresses_are_filtered_out(self):
		notification = frappe.new_doc("Notification")
		notification.append(
			"recipients",
			{"cc": "noreply@example.com\ncustomer@example.com", "bcc": "postmaster@example.com"},
		)
		todo = frappe.new_doc("ToDo")

		recipients, cc, bcc = notification.get_list_of_recipients(todo, {"doc": todo})

		self.assertEqual(recipients, [])
		self.assertEqual(cc, ["customer@example.com"])
		self.assertEqual(bcc, [])


class TestDokosNotificationLogUnknownFromUser(FrappeTestCase):
	"""@dokos: ``make_notification_logs`` clears a ``from_user`` that is not a User.

	Notification rules fill ``from_user`` from the reference document's owner, which can be
	an external sender's email address (document created from an inbound email). The Link
	validation then fails and no recipient gets the log (origin 7db0901078c). The #46455
	port replaced the upstream-file test ``test_unknown_from_user_does_not_block_notification``
	with its own test; this guard keeps the behaviour covered outside the upstream file.
	"""

	def test_unknown_from_user_is_dropped(self):
		from frappe.desk.doctype.notification_log.notification_log import _drop_unknown_from_user

		doc = frappe._dict(from_user="external_sender@example.com")
		_drop_unknown_from_user(doc)
		self.assertIsNone(doc.from_user)

		doc = frappe._dict(from_user="Administrator")
		_drop_unknown_from_user(doc)
		self.assertEqual(doc.from_user, "Administrator")

	def test_make_notification_logs_drops_unknown_from_user(self):
		import inspect

		from frappe.desk.doctype.notification_log import notification_log

		self.assertIn(
			"_drop_unknown_from_user(doc)", inspect.getsource(notification_log.make_notification_logs)
		)
