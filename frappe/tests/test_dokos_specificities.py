# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Regression guard for Dokos-specific (``@dokos`` / ``@lne``) customizations in frappe (Dodock).

This module asserts the *behaviour* of fork customizations directly, so a future
upstream port or refactor cannot drop them again without a red test.

Coverage catalog — every identified specificity and where it is guarded.
"HERE" = a test in this module; otherwise the existing test file that exercises it,
or "inline // @dokos in <path>" for JS/Vue/HTML behaviour that has no runtime Python test.

Migration manifest (patches.txt — the marker-less clobber)
- Every entry in frappe/patches.txt must resolve on *this* branch.                  -> HERE (TestDokosPatchesTxtIsResolvable)
  patches.txt carries no @dokos marker, so it is clobbered exactly like DocType JSON:
  a backport written against another branch pastes that branch's whole list in and the
  surplus entries name modules this branch does not ship. `bench migrate` then aborts
  with ModuleNotFoundError *before* running the patch the change actually needed.
  Origin: the v5-fix backport of the contact email fix (dokos/dodock!10262) added 13
  v5-dev entries next to trim_contact_email_ids; 12 of them did not exist here.
- The fork's own v16 patches must stay *listed*: resolvability only catches surplus     -> HERE (TestDokosPatchesTxtIsResolvable)
  entries, never removals. The v16 notification-panel port (PR #41513) pasted develop's
  tail over this branch's and dropped populate_email_group_member_contact_user /
  remove_empty_navbar_settings / trim_contact_email_ids — they simply never run.

DocType layout integrity (field_order — the other marker-less clobber)
- Every field defined by the ported notification doctypes stays reachable in            -> HERE (TestDokosDocTypeFieldOrderIntegrity)
  field_order, with no duplicate and no undefined entry. Pasting upstream's field_order
  over the fork's leaves fork-only field *definitions* behind while removing them from
  the layout: never rendered, never saved, and any `frm.fields_dict.<name>` JS throws.
  Origin: PR #41513 dropped default_calendar from Notification Settings and, on
  Notification, swapped col_break_1 for an undefined section_break_9 while listing
  sender / sender_email / send_system_notification twice.
- Notification Settings keeps `default_calendar` (fed by the @dokos                     -> HERE (TestDokosNotificationSettingsDefaultCalendar)
  get_calendar_options endpoint); the desk bell reads it to choose which calendar
  doctype the Events panel lists — the fork ships several, upstream only "Event".
- Notification.subject stays visible/mandatory for the fork's "External Collaboration   -> HERE (TestDokosNotificationExternalCollaboration)
  Tool" channel, and the Message section keeps its collapsible + document_type/event
  visibility rule (origin b9658f877d). PR #41513 pasted upstream's `['Email', 'Slack']`
  and `doc.channel != 'System Notification'` over both.
- Notification Log form strips Quill's ql-editor class off dodock-block-editor content  -> HERE (TestDokosNotificationLogBlockEditorStyles)
  -> also inline // @dokos in frappe/desk/doctype/notification_log/notification_log.js

Install-time setup
- after_install() still calls update_domains(): after_migrate only covers upgrading      -> HERE (TestDokosAfterInstallUpdatesDomains)
  sites, so replacing (rather than extending) the call leaves fresh sites with no
  Domain Settings — silently, since nothing raises. Origin: PR #41513.

Contacts <-> Email Groups (fork-only card on the Contact form)
- get_email_groups_for_contact / add_to_email_group / remove_from_email_group and the   -> HERE (TestDokosContactEmailGroupBinding)
  EmailGroupsTable / EmailGroupCard classes in contact.js are fork-only (origin
  dokos/dodock!9146) — upstream has no Email Groups card on Contact, so a verbatim
  upstream port of contact.py or contact.js drops the whole feature silently.
- Contact.validate() calls normalize_email_ids() BEFORE set_primary_email().            -> HERE (TestDokosContactEmailGroupBinding)
  The three endpoints compare Contact Email.email_id against Email Group Member.email
  verbatim and MariaDB ignores trailing spaces but not leading ones, so an untrimmed
  child row makes the membership invisible and un-removable. The fork's old `.strip()`
  inside set_primary_email() only covered the parent field; normalize_email_ids() now
  trims every child row, which is what lets that `.strip()` go away. Reordering the two
  calls — or dropping normalize_email_ids() as "redundant" — breaks the lookups again.
- add_subscribers() reports the already-subscribed count separately (upstream swallows   -> HERE (TestDokosContactEmailGroupBinding)
  it in a bare `else: pass` and always prints "0 subscribers added").

Desk UI
- Interaction composer "Add Attachment" rendered as a button (btn btn-default),     -> HERE (TestDokosInteractionComposer)
  not a plain text-muted link (origin d3260d1bf0; survived the Octicons rewrite
  #39836 but the marker was stripped and re-added).
- Toolbar.refresh() calls add_form_tour_custom_btn() in the `__islocal` branch, so   -> HERE (TestDokosFormTourButtonOnNewDoc)
  the "Show tour" tour entry — unreachable on new documents because the menu is
  hidden there — is surfaced as a page action icon instead (origin 3ca38eee6b).
  The ft-pr-41116 cherry-pick of "refactor(form): remove dead print icon references"
  (f7ae70f3a4) removed the two genuinely-dead `this.print_icon && ...` lines from that
  same branch and swept the adjacent `this.add_form_tour_custom_btn(); // @dokos` call
  out with them. Upstream has no such method, so nothing crashed: the definition
  survived as dead code and the tour button silently stopped rendering on new
  documents. Call site restored + re-tagged with a why-comment.

Link control (`link_filters` with operators + `eval:`) — JS, no runtime Python test
- ControlLink.parse_filters() returns a LIST of [fieldname, operator, value] triples,   -> inline // @dokos in
  NOT a dict, so that operators (!=, in, like, >, …) and `eval:` values survive              public/js/frappe/form/controls/link.js
  (origin 2f5c3d2ca7 "feat: Add eval support for link field filters"; upstream's              + cypress/integration/control_link_filters.js
  equivalent returns a plain {fieldname: value} dict and merges it by object spread).
  The ft-pr-40413 port re-applied upstream's merge verbatim
  (`args.filters = { ...args.filters, ...this.apply_link_field_filters() }`), which
  object-spreads that list into `{"0": [...], "1": [...]}` -> search.py then filters on
  a column literally named "0", and any list-form get_query filter is overwritten on the
  same "0" key and silently lost. Same port dropped the `typeof link_filters === "string"`
  guard, so an already-parsed array hit an unconditional JSON.parse() and the follow-up
  try/catch swallowed it into {} (all filters dropped, console.error only).
  Fixed via merge_link_field_filters(), which merges into whichever shape args.filters
  already uses (list -> concat; dict -> {field: value} / {field: [op, value]} so keys
  search.py reads out of the dict itself, notably `include_disabled`, survive).
  Guarded by cypress/integration/control_link_filters.js (6 of its 7 assertions fail
  against the un-fixed port).

Formatters
- format_value() coerces Text/Small Text/Long Text values to str before formatting   -> HERE (TestDokosFormatValueResilience)
  (origin ccffcea380). The marker has been dropped by two successive upstream ports:
  #39892 replaced the block with escape_html(safe_decode(value)).replace, and the
  rich-text port #40140 replaced it again with a BLOCK_TAGS_PATTERN.search(value)
  branch (no escaping). Either way a non-str value flows through unchanged and crashes
  — now even earlier, on re.search with TypeError, then on .replace with AttributeError.

Server Scripts / safe_exec
- exec_safe_globals() exposes frappe.redirect_to_message to server scripts           -> HERE (TestDokosSafeExecNamespace)
  (the `# @dokos` line was dropped by the render/exec separation refactor #39891
  which rebuilt the exec namespace from a fresh literal; server scripts calling
  frappe.redirect_to_message break with AttributeError on the safe namespace).
- Every Meta handed to the sandbox is dehydrated through DehydratedMeta, which        -> HERE (TestDokosSafeDocMeta)
  re-exposes the read-only field lookups (get_field/has_field/get_options/get_label)
  over plain data, so print formats and server scripts can keep calling
  meta.get_field(...) without a live Meta object reaching the sandbox. safer_get_meta()
  does this for frappe.get_meta(); the SafeDoc backport (#40860) added a second door —
  the SafeDoc.meta property — that returned a bare meta.as_dict(), a frappe._dict with no
  field lookups, so doc.meta.get_field(...) died on "NoneType is not callable".

Document lifecycle (data integrity / NF203 sealing)
- Document.add_submitted_record() records _submitted/_submitted_by on submit         -> HERE (TestDokosSubmitLifecycle)
  (origin a6fe991ba7); Document.register_seal() archives sealed submittables
  (origin 03200521f9). Both are called in _save() on submit; #39891 deleted the
  method bodies while leaving the call sites -> AttributeError on every submit.

Desk boot (Frappe Cloud / marketplace features disabled)
- get_bootinfo() keeps the subscription_conf / marketplace_apps / is_fc_site lines        -> HERE (TestDokosBootFCFeaturesDisabled)
  commented out (`# @dokos`) — they are Frappe Cloud / marketplace features absent from
  Dodock, and the `is_fc_site` import is commented out too. The custom-permission-types
  port #40251 (which legitimately adds `bootinfo.doctype_ptype_map`) re-enabled all three
  FC assignments while their import stayed commented -> `bootinfo.is_fc_site = is_fc_site()`
  NameErrors on every desk boot. Restored + re-tagged with a why-comment in boot.py.

Desk views (DeskViews extraction, backported to the v5 line)
- is_item_allowed() hides an orphan doctype instead of raising DoesNotExistError            -> HERE (TestDokosDeskViewsExtraction)
  (upstream #40675 / #40674). v5 predated upstream's extraction of the desk helpers out of
  boot.py into desk/desk_views.py + desk/utils.py, so both fixes failed to cherry-pick and
  landed as an unused 262-line phantom desk_views.py while the real crash path
  (boot.get_sidebar_items -> WorkspaceSidebar.is_item_allowed -> frappe.has_permission ->
  get_meta) stayed unguarded. The extraction is now backported.
- DeskViews._build_user_pages_or_reports keeps the restrict_to_domain report filter         -> HERE (TestDokosDeskViewsExtraction)
  (origin 0146aa1163; dropped once by the desk-entity extraction — reports of inactive
  domains leak into boot).
- WorkspaceSidebar must not shadow DeskViews.can_read with a None-returning                 -> HERE (TestDokosDeskViewsExtraction)
  get_can_read_items() (doctype sidebar items silently vanish on a cache miss).
- frappe.desk.desktop.get_workspace_sidebar_items keeps its name and @frappe.whitelist()    -> HERE (TestDokosDeskViewsExtraction)
  (upstream renamed it to get_workspaces; workspace.js reaches it via frappe.xcall).
- bootinfo.page_info / dashboards / workspaces["pages"] / workspace_sidebar_item / app_data -> HERE (TestDokosDeskViewsExtraction)
  survive the boot rewiring (app_data sorted by app_title is dokos-only).

Avatars / identicon helper
- frappe.utils.get_identicon is the canonical avatar helper in the fork (upstream         -> HERE (TestDokosIdenticonHelper)
  renamed it to get_gravatar). It is wired into safe_exec (server-script sandbox,
  `get_identicon=frappe.utils.get_identicon`) and the deprecated get_gravatar shim in
  deprecation_dumpster (`from frappe.utils import get_identicon`). The Gravatar-removal
  port (#39931) renamed get_identicon -> get_gravatar and redefined the deprecated stubs
  locally, so frappe.utils.get_identicon vanished -> AttributeError when building the
  server-script namespace + ImportError in the get_gravatar shim.

User lifecycle (Contact creation)
- User.on_update honours the fork-only `flags.create_contact_immediately` to create the    -> HERE (TestDokosUserContactImmediately)
  linked Contact synchronously (with ignore_links=True), instead of always enqueuing.
  Used by the User rename flow so the Contact exists before rename (test_user_rename).
  Upstream has neither the flag nor ignore_links; the #39931 port collapsed the branch
  to the upstream enqueue-only form, silently dropping both.

Build / dependency manifest (package.json)
- package.json keeps the Dodock identity ("dodock") and the fork-specific frontend       -> HERE (TestDokosPackageJson)
  dependencies that upstream frappe does not ship: the full @editorjs/* plugin
  suite (block editor), @fullcalendar/resource*/adaptive (calendar resource views),
  tabulator-tables (query report grid), and the "**/sass" resolution / pinned
  versions. The datatable bump #39963 replaced the whole file with upstream's
  package.json, dropping every one of these (the deps are still imported by
  calendar.bundle.js, block_editor.bundle.js and report.bundle.js -> broken build).
  The next datatable bump #41182 did it again, the same way: the cherry-pick landed
  upstream's manifest with literal conflict markers and the "resolve merge conflicts"
  commit deleted the markers instead of restoring the fork's file. It also reverted
  two things a presence check cannot see, now guarded too: frappe-gantt ^1.2.1 ->
  upstream ^0.6.0 (gantt_view.js loads dist/frappe-gantt.umd.js, 1.x-only) and the
  "esbuild-plugin-vue3/esbuild" resolution.

Build / dependency manifest (pyproject.toml)
- pyproject.toml keeps the fork-specific Python dependencies that upstream frappe          -> HERE (TestDokosPyprojectToml)
  does not ship or pins differently: "googlemaps~=4.10.0" (# @dokos, imported by
  Address.get_coordinates()) and "Faker~=40.23.0" (# @dokos, upstream ships 18.10.1).
  Every gunicorn bump is written against upstream's pyproject.toml and re-clobbers
  both — gunicorn bump #39978 dropped googlemaps entirely (ImportError when the
  Google Settings geolocation path runs) and downgraded Faker, exactly as the two
  prior bumps did (restored by fixes 500337439d and e84c866e20).

Sign up (separate first/last name)
- sign_up(email, first_name, last_name, redirect_to) takes first_name and last_name,    -> HERE (TestDokosSignUpNameContract)
  not a single full_name (the User is created with both fields). The login redesign
  port #39997 reverted the signup form + login.js to upstream's single "full name"
  field, which posts `full_name` to an API that requires `first_name`/`last_name`
  -> sign_up raises TypeError on every signup. Frontend wiring guarded inline via
  // @dokos in templates/signup.html + templates/includes/login/login.js.

Update password (expired reset-link UX)
- _get_user_for_update_password() returns the 410 payload as an object carrying          -> HERE (TestDokosUpdatePasswordExpiredLink)
  `indicator` ("red") and `primary_action` ("Send me a new link") for an expired
  link (origins 04f1ccd9fe, f4d96a9a76 — both dokos). The redesign port #39997
  rewrote www/update-password.html's 410 handler to treat `responseJSON.message`
  as a plain string, dropping both `// @dokos` lines -> the message renders as
  [object Object] and the expired-link action is lost. Frontend wiring guarded
  inline via // @dokos in www/update-password.html.

Datetime / Date controls (datepicker selection kept in sync with the field value) — JS, no runtime test
- ControlDatetime.set_formatted_input() re-selects the datepicker date whenever its       -> inline // @dokos in
  current selectedDates[0] differs from the field value, comparing against the value in       public/js/frappe/form/controls/datetime.js
  the *user* timezone (user_to_obj(user_value)), and wraps the programmatic selectDate()
  in `_suppress_change = true/false` so onSelect does not fire a spurious change event
  (origin bd357fbf43 "fix(datetime): sync datepicker selection with field value" — the
  control is reused across docs, so a stale selection otherwise persists: calendar slot ->
  Back -> new slot). The stale-month port ft-pr-41029 (#41029, backport of #40970) re-applied
  upstream's set_formatted_input verbatim, which (1) dropped the `_suppress_change` guard ->
  spurious change event dirties the form, (2) passed the raw system `value` to user_to_obj
  instead of `date_obj` (user tz) -> wrong/mis-parsed date, and (3) reintroduced an `else if`
  branch reading `raw_value`, a variable bd357fbf43 had deleted -> ReferenceError at runtime.
  Restored all three + re-tagged with // @dokos markers and provenance.
- ControlDate.set_formatted_input() clears + resets the datepicker view to now inside the  -> inline // @dokos in
  early `if (!value)` @dokos branch (origin 99996b6fec). The same port added upstream's         public/js/frappe/form/controls/date.js
  view-reset (`datepicker.date = get_now_date()`) after the standard `if (!this.datepicker)`
  guard, which is unreachable here because the early @dokos branch already returns on !value
  -> the #40970 feature was dead for Date fields. Moved the reset into the reachable branch.

Query builder (postgres support)
- The date-part query functions Month/Quarter/Year (frappe/query_builder/custom.py)        -> HERE (TestDokosPostgresDatePartFunctions)
  emit dialect-specific SQL: on MariaDB the native YEAR()/MONTH()/QUARTER(), on
  postgres CAST(date_part(...) AS INTEGER) via the _PostgresIntDatePart mixin so the
  result matches MariaDB's integer (otherwise a `2.0` leaks into report JSON/UI). This
  whole postgres branch is a dokos specificity — upstream frappe is MariaDB-only — and
  carries no @dokos marker. Year was added by the YEAR port (PR #40063) and correctly
  followed the pattern; this guard fails if a future port "simplifies" any of these back
  to bare MySQL functions, silently breaking dokos on postgres.

Notifications (generalized external collaboration webhook + Block Editor)
- Notification dispatches channel "External Collaboration Tool" to                          -> HERE (TestDokosNotificationExternalCollaboration)
  send_an_external_collaboration_tool_msg(), which posts through the generalized
  "Incoming Webhook URL" doctype (Slack / Teams / Discord, field incoming_webhook_url).
  send_an_email() and the webhook method both go through render() so Block Editor
  messages render to HTML; render() forces restrict_globals (PR #39999 intent). The
  restrict_globals port #39999 rewrote this into upstream's Slack-only send_a_slack_msg()
  referencing send_slack_message()/self.slack_webhook_url (neither exists in the fork)
  while the dispatch still called send_an_external_collaboration_tool_msg by name
  -> AttributeError on every "External Collaboration Tool" notification; it also
  replaced send_an_email's self.render(context) with a direct render_template of
  self.message, dropping Block Editor handling.

Form dashboard external-link counts (misconfigured link must not 500 the tab)
- get_external_links() refuses to probe with a fieldname the target doctype (or one of its   -> test_dashboard_connections.py
  child tables) doesn't have, and get_doc_count() treats a missing column/table like a
  statement timeout ("?") instead of re-raising (# @dokos). Meta.add_doctype_links() promotes
  the first DocType Link's link_fieldname to the dashboard-wide default, which then gets
  applied to every item that never declared one -- hook-appended items, client
  add_transactions() items, or a mistyped Connections row -> "Unknown column ... in 'WHERE'"
  out of the whitelisted get_open_count, 500ing the entire Connections tab instead of that one
  badge. Upstream guards only the internal-links fallback call site, leaving the plain
  external branch and direct callers unprotected; the fork guards inside get_external_links().

Calendar (PlanningView drag-to-reschedule / drag-to-reassign)
- frappe.desk.calendar.update_event() persists a dragged/resized event (w.save) and        -> HERE (TestDokosCalendarUpdateEvent)
  honours the dokos PlanningView `_assign`-as-resource branch (origin bf774a1b8f) that
  reassigns the underlying ToDo via assign_to.add/remove. The #39974 follow-up #40075
  (commit ad8af38b03), meant only to move ERPNext-only qb helpers out of frappe,
  over-deleted the *entire* body of this whitelisted endpoint while the JS calendar
  kept POSTing to it on every drag -> a silent no-op: reschedules/reassignments looked
  fine but were never written.
- frappe.desk.calendar.get_resource_ids() must accept filters as a native list, not     -> HERE (TestDokosCalendarUpdateEvent)
  only a JSON string (origin dokos/dodock!10565): planning_view.js posts
  filter_area.get() as a native list; a str-only annotation makes every resource load
  raise FrappeTypeError.

Printing (NF525 fiscal print certification)
- frappe.utils.print_utils wraps get_print with the @sas certification hook                 -> HERE (TestDokosPrintCertificationHook)
  (sas_hook_get_print, resolved from the optional `certification_caisse` app inside a
  try/except ImportError with a no-op fallback). The Chromium extraction #40089
  (commit b833181456) replaced that try/except wrapper with a comment but left the
  indented fallback `def` dangling -> `IndentationError: unexpected indent` made the
  whole module unimportable, taking get_print and all PDF/printing down with it.

Desk theme (Espresso migration / SCSS bundle)
- desk.bundle.scss imports dokos-desk.scss, which aggregates the 33 dodock/* desk          -> HERE (TestDokosDeskTheme)
  partials (fonts, controls, sidebar, navbar, workspace, forms, grid, report…). The
  Espresso migration #40139 replaced only the badge components (espresso_components.scss)
  but dropped `@import "./dokos-desk.scss"`, orphaning the whole dokos desk theme while
  the dodock partials stayed on disk (login.bundle.scss still uses dodock/css_variables,
  so the theme was NOT retired — the drop was collateral). Restored + re-tagged inline.
- $danger (#e03636) / $light-yellow (#fef4e2) Bootstrap-bridge values kept distinct        -> HERE (TestDokosDeskTheme)
  from upstream Espresso, consumed by desk/variables.scss ("danger") and desk/list.scss
  (button-variant). #40139 stripped their `// @dokos` markers while the values survived;
  re-tagged inline in espresso/_colors.scss.

Desk bundle (desk.bundle.js — the JS twin of the SCSS bundle above)
- desk.bundle.js carries 7 fork-only `// @dokos` imports (list_dashboard,                 -> HERE (TestDokosDeskBundleJs)
  multi_options_dialog, card_group, web_template, document_timeline, dynamic_links_cards,
  desktop/launchpad) that exist in no upstream bundle. Upstream rewrites this aggregator
  often; a port written against upstream's copy drops them and the features never load.
- Every relative import in the bundle must resolve on disk. A cherry-pick regularly drags  -> HERE (TestDokosDeskBundleJs)
  in an import of a module added by a *sibling* commit that was never ported — esbuild
  cannot resolve it and the WHOLE desk bundle fails to build. The skeleton/divider port
  (87a11d632be827) imported components/badge.js + components/utils.js from 42611aa595,
  which was not in its base (fixed by rebasing onto develop, which carries 42611aa595).
  Fix = port the missing commit; never just delete the import.

Website bundle (website/index.scss — the website twin of the two aggregators above)
- website/index.scss carries 4 fork-only `// @dokos` imports (inter.css webfont,           -> HERE (TestDokosWebsiteBundleScss)
  common/css_variables, calendar-base, web_sidebar) that no upstream website bundle has.
  css_variables supplies $input-height and the --padding-* tokens; upstream loads it in
  the desk bundle only.
- Those imports must keep their `// @dokos` marker, not merely exist. The toast port       -> HERE (TestDokosWebsiteBundleScss)
  (bec5191ab06446) rewrote `@import "../common/css_variables"; // @dokos` into an untagged
  `@import "../common/css_variables.scss";` while legitimately dropping the neighbouring
  `@import "../desk/toast"`. Nothing broke and every test still passed — only the tag was
  lost, which is how a specificity really dies: the next refactor sees an upstream-looking
  line and removes it. A presence-only assertion passes both ways, so assert the marker.

Contacts (Address portal web list)
- get_address_list appends a `disabled = 0` filter so the portal Address list never        -> HERE (TestDokosAddressListHidesDisabled)
  shows a customer's disabled addresses (origin 1e78ac35ba). Upstream frappe has no
  `disabled` field, so the portal-list rewrite #40180 ("reuse address templates in
  portal list") silently dropped the filter (no @dokos marker). Both the list-filter
  and dict-filter branches of the rewrite must apply the exclusion. Re-tagged inline
  with a why-comment + origin in contacts/doctype/address/address.py.
- Contact email-group workflow (normalize_email_ids trimming, add_to_email_group /   -> contacts/doctype/contact/test_contact.py
  remove_from_email_group, match_contact_email) keeps four `# @dokos` regression
  tests covering leading/trailing-space handling. The contact_query→query-builder
  port (#42376, PR!10766) inserted its own new tests at the same location and
  silently dropped all four (Mode A, tests only — the guarded functions themselves
  were untouched and never broke at runtime). Restored alongside the port's new
  tests.

Contact Us (public website form)
- frappe.www.contact.send_message forwards a submission to Contact Us               -> HERE (TestDokosContactFormRevealsSenderEmail)
  Settings.forward_to_email with reply_to=sender only — the visitor's address never
  appeared as visible text in the body, only in the Reply-To header, which most mail
  clients hide and which a further forward drops entirely. Dokos prepends a
  translated "From: <email>" line to the forwarded body so the sender's address
  always travels with the message text. No @dokos marker (new logic, not a modified
  upstream line); guarded by asserting the sender's address appears in the queued
  Email Queue message.

Data protection (GDPR / data retention)
- Address personal-data fields keep is_personal_identification_data so                -> HERE (TestDokosAddressPIIFields)
  DataRetentionPolicy.get_pii_fields() anonymizes them (origin 731e76a5f4, data
  retention policies). The quick-entry/mandatory port #40149 re-imported address.json
  and silently dropped the flag from address_title (DocType JSON carries no @dokos
  marker) -> the address title would leak past its retention period.

Desk theme / SCSS (recorded, not all guarded)
- #40139 re-enabled letter-spacing (espresso/_typography.scss) and the ::selection         -> accepted by maintainer
  override (desk/desktop.scss) that dokos had deliberately disabled. Maintainer accepted      (kept Espresso); not
  these as intended Espresso behaviour — recorded here so the decision is auditable.          guarded.
- The highlight.js code theme tomorrow-night-blue was briefly switched to tomorrow by       -> HERE (TestDokosDeskTheme,
  #40139, but tomorrow.css does NOT ship in highlight.js v11 → build breakage. Restored        test_desk_bundle_uses_
  as a dokos specificity in 542adb754d and re-dropped by #40755 (generic utilities            shipping_highlight_theme)
  rewrote the bundle tail). Now guarded: the theme must stay tomorrow-night-blue.
- .text-ink-gray-7 was removed from espresso/_typography.scss by #40755 but is now          -> not a regression
  regenerated by common/utilities.scss (.text-ink-gray-1..9), so the removal is benign.       (superseded, not guarded)
- desk/variables.scss declares $spacers TWICE: upstream's 4px-grid remap, then a           -> inline // @dokos in
  dokos-owned map (`# @dokos`, steps 0…64) that plainly reassigns it and therefore            public/scss/desk/variables.scss
  wins. Values agree on every shared key — only step 7 is dokos-only-missing, and
  nothing uses p-7/m-7 — so there is no visual divergence and nothing to guard at
  runtime. Recorded because ft-pr-41264 ported an utilities.scss comment that tells
  future authors to rely on "the $spacers remap in desk/variables.scss": in the fork
  that upstream map is dead, so an upstream port editing it alone changes no CSS.
  Tagged inline at the upstream map so the trap is visible where it is stepped in.

Background jobs
- frappe/utils/scheduler.py keeps `croniter`/`filelock` as function-local imports          -> HERE (TestDokosSchedulerLazyImports)
  (in start_scheduler() and enqueue_events()), not module-level. Both pull in the asyncio
  stack, and this module is imported at module scope by request-path code
  (frappe.desk.form.save, frappe.model.rename_doc, bulk_update.py, ...), so a module-level
  import would load asyncio on every desk request. Upstream's current file is
  module-level because it applied 45b1e6b08f ("perf: lazy-import filelock and croniter")
  *before* f7ff829ea7 ("perf: Merge worker and scheduler", which moved the import to
  module scope as a side effect). Dokos has both commits too (f7ff829ea7 landed in 2024 as
  45150fadd6 - see FrappeWorker in background_jobs.py) but in the opposite order:
  45b1e6b08f landed much later (2026-08-12, via the ft-pr-41867 "reduce active memory
  footprint" sweep, upstream PR #39807) and is the one whose effect currently stands - not
  a missing port, a later deliberate one whose ordering differs from upstream's. That same
  sweep already caused two other dokos regressions (PDF cover pages, google calendar,
  fixed separately). ft-pr-40866 (upstream #40866, Redis heartbeat) reproduced upstream's
  now-module-level-import baseline's `+from croniter ...` / `+from filelock ...` lines
  verbatim as pure additions, leaving a duplicate/dead import at both scopes (ruff F811)
  and silently undoing the lazy-loading - the same failure shape a third time. No `@dokos`
  marker existed on this before. Restored the lazy-only form + tagged both local imports.

Cypress test tooling
- file_uploader.js open_upload_dialog() keeps `cy.wait(1000)`. Upstream reduced that     -> inline // @dokos in
  wait to 500ms as part of the cy.desk_ready() rollout (#41805), which also converts        cypress/integration/
  its beforeEach from a blind wait to desk_ready(). The dokos port deliberately does        file_uploader.js
  NOT convert this spec (espresso modal #41444 interaction), so beforeEach still uses
  `cy.wait(2000)` — there is no readiness gate to compensate the shorter dialog wait.
  ft-pr-41805 reverted the conversion but restored the wait at upstream's 500ms
  instead of the fork's 1000ms (Mode B, argument-level drift: half a stabilization
  wait in a spec already known to be flaky around modals). Restored + tagged inline;
  no Python test can observe a Cypress wait, so the marker is the guard.

File manifest — which sub-module guards each domain (all under frappe/tests/dokos_specificities/):
  desk_ui.py           -> TestDokosAboutDialogBranding,
                          TestDokosSetupWizardTranslateButtons,
                          TestDokosSetupWizardTimezone, TestDokosGridRowSpecificities,
                          TestDokosListLayoutActiveLabel, TestDokosListPagingAreaLayout,
                          TestDokosKanbanWatcherTeardown,
                          TestDokosKanbanIndicatorDefault, TestDokosDeskTheme,
                          TestDokosDeskBundleJs, TestDokosWebsiteBundleScss,
                          TestDokosBreadcrumbDeskLauncher, TestDokosAttachmentsFolderUpload,
                          TestDokosViewSwitcherPlanningView, TestDokosViewSwitcherCustomViews,
                          TestDokosViewSelectGroupPlaceholder,
                          TestDokosDesktopIconArgumentShape
  auth.py              -> TestDokosSignUpNameContract, TestDokosUpdatePasswordExpiredLink
  background_jobs.py   -> TestDokosSchedulerLazyImports
  document_runtime.py  -> TestDokosFormatValueResilience, TestDokosSafeExecNamespace,
                          TestDokosSubmitLifecycle, TestDokosBootFCFeaturesDisabled,
                          TestDokosAppScreenPermissionCallback,
                          TestDokosAppDataRowIntegrity,
                          TestDokosOutOfRangeIntSerialization,
                          TestDokosSystemSettingsDuringBootstrap,
                          TestDokosSidebarEntryVisibility,
                          TestDokosSidebarItemTypeNormalization,
                          TestDokosDesktopPageDefaultsToApps,
                          TestDokosDraftNameClientRename
  build_manifests.py   -> TestDokosPackageJson, TestDokosPyprojectToml, TestDokosPatchesTxt,
                          TestRtlControlDirectives, TestDokosThemeGeneratorSilentLogger
  cli_commands.py      -> TestDokosTranslateCommands, TestDokosAppCoverageConfig
  query_builder.py     -> TestDokosPostgresDatePartFunctions
  query_report.py      -> TestDokosRunCustomColumnsParsing
  permissions.py       -> TestDokosMaskRightSurvivesPermlevelCollapse,
                          TestDokosDisabledAppQueryConditions,
                          TestDokosAdministrationSurfaceRoles,
                          TestDokosSelectGrantPortPreservesFixtures
  notifications.py     -> TestDokosNotificationExternalCollaboration, TestDokosNotificationDefaultCalendar,
                          TestDokosEventsPortalMenu, TestDokosExternalLinkSummaryFields
  calendar_events.py   -> TestDokosCalendarUpdateEvent, TestDokosGetEventsFieldMap,
                          TestDokosEventReminderGuards, TestDokosGoogleCalendarSyncGuards,
                          TestDokosCalendarPyForkSurface, TestDokosCalendarSortingPortGuards
  reportview.py        -> TestDokosListDashboardData, TestDokosBulkDeleteSuccessMessage
  printing.py          -> TestDokosPrintCertificationHook, TestDokosCoverPages
  web_form.py          -> TestWebFormModuleImports, TestDokosWebFormValidateHookDispatch,
  data_protection.py   -> TestDokosAddressPIIFields, TestDokosDocFieldDataRetentionSchema
  email_templates.py   -> TestDokosEmailMastheadBranding
  fieldtypes.py        -> TestDokosBlockEditorFieldtype
  contacts.py          -> TestDokosAddressListHidesDisabled
  contact_us.py        -> TestDokosContactFormRevealsSenderEmail
  communication.py     -> TestDokosCommunicationDoctypeSearch
  translations.py      -> TestDokosTranslationContextKey, TestDokosJsExtendTranslations
  website.py           -> TestDokosHelpArticleSidebarTitle
"""

# Aggregate every per-domain guard so this module runs the full suite (once). The imports
# are consumed by the unittest loader, not by code — hence the explicit __all__ below.
from frappe.tests.dokos_specificities.auth import (
	TestDokosSignUpNameContract,
	TestDokosUpdatePasswordExpiredLink,
)
from frappe.tests.dokos_specificities.background_jobs import TestDokosSchedulerLazyImports
from frappe.tests.dokos_specificities.build_manifests import (
	TestDokosPackageJson,
	TestDokosPatchesTxt,
	TestDokosPyprojectToml,
	TestDokosThemeGeneratorSilentLogger,
	TestRtlControlDirectives,
)
from frappe.tests.dokos_specificities.calendar_events import (
	TestDokosCalendarPyForkSurface,
	TestDokosCalendarSortingPortGuards,
	TestDokosCalendarUpdateEvent,
	TestDokosCalendarViewHeaderLegend,
	TestDokosDoctypeAssetScripts,
	TestDokosEventReminderGuards,
	TestDokosGetEventsFieldMap,
	TestDokosGoogleCalendarSyncGuards,
)
from frappe.tests.dokos_specificities.cli_commands import (
	TestDokosAppCoverageConfig,
	TestDokosTranslateCommands,
)
from frappe.tests.dokos_specificities.communication import TestDokosCommunicationDoctypeSearch
from frappe.tests.dokos_specificities.contact_us import TestDokosContactFormRevealsSenderEmail
from frappe.tests.dokos_specificities.contacts import TestDokosAddressListHidesDisabled
from frappe.tests.dokos_specificities.data_protection import (
	TestDokosAddressPIIFields,
	TestDokosDocFieldDataRetentionSchema,
)
from frappe.tests.dokos_specificities.desk_ui import (
	TestDokosAboutDialogBranding,
	TestDokosActionIconAriaLabel,
	TestDokosAttachmentsFolderUpload,
	TestDokosBreadcrumbDeskLauncher,
	TestDokosDeskBundleJs,
	TestDokosDeskTheme,
	TestDokosDesktopIconArgumentShape,
	TestDokosDesktopOpenCount,
	TestDokosFormTourCustomButton,
	TestDokosGridPaginationButtons,
	TestDokosGridRowSpecificities,
	TestDokosKanbanIndicatorDefault,
	TestDokosKanbanWatcherTeardown,
	TestDokosListLayoutActiveLabel,
	TestDokosListPagingAreaLayout,
	TestDokosReportDomainFilter,
	TestDokosSetupWizardTimezone,
	TestDokosSetupWizardTranslateButtons,
	TestDokosSidebarUserMenuSettingsDropdownSpread,
	TestDokosTimelineEmailStatusBadge,
	TestDokosTreeViewForkMethods,
	TestDokosViewSelectGroupPlaceholder,
	TestDokosViewSwitcherCustomViews,
	TestDokosViewSwitcherPlanningView,
	TestDokosWebsiteBundleScss,
)
from frappe.tests.dokos_specificities.document_runtime import (
	TestDokosAppDataRowIntegrity,
	TestDokosAppScreenPermissionCallback,
	TestDokosBootFCFeaturesDisabled,
	TestDokosDesktopPageDefaultsToApps,
	TestDokosDocumentFollowThrowFeedback,
	TestDokosDraftNameClientRename,
	TestDokosFormatValueResilience,
	TestDokosOutOfRangeIntSerialization,
	TestDokosSafeExecNamespace,
	TestDokosSafeExecRecursionFlag,
	TestDokosSidebarEntryVisibility,
	TestDokosSidebarItemTypeNormalization,
	TestDokosSubmitLifecycle,
	TestDokosSystemSettingsDuringBootstrap,
)
from frappe.tests.dokos_specificities.email_templates import TestDokosEmailMastheadBranding
from frappe.tests.dokos_specificities.fieldtypes import TestDokosBlockEditorFieldtype
from frappe.tests.dokos_specificities.integrations import (
	TestDokosClientCredentialsGrant,
	TestDokosOAuthConsentTranslation,
	TestOAuth2ModuleImports,
	TestOAuthBearerTokenHashing,
)
from frappe.tests.dokos_specificities.notifications import (
	TestDokosEventsPortalMenu,
	TestDokosExternalLinkSummaryFields,
	TestDokosNotificationDefaultCalendar,
	TestDokosNotificationExternalCollaboration,
)
from frappe.tests.dokos_specificities.permissions import (
	TestDokosAdministrationSurfaceRoles,
	TestDokosDisabledAppQueryConditions,
	TestDokosMaskRightSurvivesPermlevelCollapse,
	TestDokosSelectGrantPortPreservesFixtures,
)
from frappe.tests.dokos_specificities.printing import (
	TestDokosCoverPages,
	TestDokosPrintCertificationHook,
)
from frappe.tests.dokos_specificities.query_builder import TestDokosPostgresDatePartFunctions
from frappe.tests.dokos_specificities.query_report import TestDokosRunCustomColumnsParsing
from frappe.tests.dokos_specificities.reportview import (
	TestDokosBulkDeleteSuccessMessage,
	TestDokosListDashboardData,
)
from frappe.tests.dokos_specificities.translations import (
	TestDokosJsExtendTranslations,
	TestDokosTranslationContextKey,
)
from frappe.tests.dokos_specificities.web_form import (
	TestDokosWebFormValidateHookDispatch,
	TestWebFormModuleImports,
)
from frappe.tests.dokos_specificities.website import TestDokosHelpArticleSidebarTitle

__all__ = [
	"TestDokosAboutDialogBranding",
	"TestDokosActionIconAriaLabel",
	"TestDokosAddressListHidesDisabled",
	"TestDokosAddressPIIFields",
	"TestDokosAdministrationSurfaceRoles",
	"TestDokosAppCoverageConfig",
	"TestDokosAppDataRowIntegrity",
	"TestDokosAppScreenPermissionCallback",
	"TestDokosAttachmentsFolderUpload",
	"TestDokosBlockEditorFieldtype",
	"TestDokosBootFCFeaturesDisabled",
	"TestDokosBreadcrumbDeskLauncher",
	"TestDokosCalendarPyForkSurface",
	"TestDokosCalendarSortingPortGuards",
	"TestDokosCalendarUpdateEvent",
	"TestDokosCalendarViewHeaderLegend",
	"TestDokosClientCredentialsGrant",
	"TestDokosCommunicationDoctypeSearch",
	"TestDokosContactFormRevealsSenderEmail",
	"TestDokosCoverPages",
	"TestDokosDeskTheme",
	"TestDokosDesktopIconArgumentShape",
	"TestDokosDesktopOpenCount",
	"TestDokosDesktopPageDefaultsToApps",
	"TestDokosDisabledAppQueryConditions",
	"TestDokosDocFieldDataRetentionSchema",
	"TestDokosDoctypeAssetScripts",
	"TestDokosDocumentFollowThrowFeedback",
	"TestDokosDraftNameClientRename",
	"TestDokosEmailMastheadBranding",
	"TestDokosEventReminderGuards",
	"TestDokosEventsPortalMenu",
	"TestDokosExternalLinkSummaryFields",
	"TestDokosFormTourCustomButton",
	"TestDokosFormatValueResilience",
	"TestDokosGetEventsFieldMap",
	"TestDokosGoogleCalendarSyncGuards",
	"TestDokosGridPaginationButtons",
	"TestDokosGridRowSpecificities",
	"TestDokosHelpArticleSidebarTitle",
	"TestDokosJsExtendTranslations",
	"TestDokosKanbanIndicatorDefault",
	"TestDokosKanbanWatcherTeardown",
	"TestDokosListDashboardData",
	"TestDokosListLayoutActiveLabel",
	"TestDokosListPagingAreaLayout",
	"TestDokosMaskRightSurvivesPermlevelCollapse",
	"TestDokosNotificationDefaultCalendar",
	"TestDokosNotificationExternalCollaboration",
	"TestDokosOAuthConsentTranslation",
	"TestDokosOutOfRangeIntSerialization",
	"TestDokosPackageJson",
	"TestDokosPatchesTxt",
	"TestDokosPostgresDatePartFunctions",
	"TestDokosPrintCertificationHook",
	"TestDokosPyprojectToml",
	"TestDokosReportDomainFilter",
	"TestDokosRunCustomColumnsParsing",
	"TestDokosSafeExecNamespace",
	"TestDokosSchedulerLazyImports",
	"TestDokosSelectGrantPortPreservesFixtures",
	"TestDokosSetupWizardTimezone",
	"TestDokosSetupWizardTranslateButtons",
	"TestDokosSidebarEntryVisibility",
	"TestDokosSidebarItemTypeNormalization",
	"TestDokosSidebarUserMenuSettingsDropdownSpread",
	"TestDokosSignUpNameContract",
	"TestDokosSubmitLifecycle",
	"TestDokosSystemSettingsDuringBootstrap",
	"TestDokosThemeGeneratorSilentLogger",
	"TestDokosTimelineEmailStatusBadge",
	"TestDokosTranslateCommands",
	"TestDokosTranslationContextKey",
	"TestDokosTreeViewForkMethods",
	"TestDokosUpdatePasswordExpiredLink",
	"TestDokosViewSelectGroupPlaceholder",
	"TestDokosViewSwitcherCustomViews",
	"TestDokosViewSwitcherPlanningView",
	"TestDokosWebFormValidateHookDispatch",
	"TestDokosWebsiteBundleScss",
	"TestOAuth2ModuleImports",
	"TestOAuthBearerTokenHashing",
	"TestRtlControlDirectives",
	"TestWebFormModuleImports",
]
