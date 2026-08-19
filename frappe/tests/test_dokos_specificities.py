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
Data protection (GDPR / data retention)
- Address personal-data fields keep is_personal_identification_data so                -> HERE (TestDokosAddressPIIFields)
  DataRetentionPolicy.get_pii_fields() anonymizes them (origin 731e76a5f4, data
  retention policies). The quick-entry/mandatory port #40149 re-imported address.json
  and silently dropped the flag from address_title (DocType JSON carries no @dokos
  marker) -> the address title would leak past its retention period.

Desk theme / SCSS (recorded, not all guarded)
- #40139 re-enabled letter-spacing (espresso/_typography.scss) and the ::selection         -> accepted by maintainer
  override (desk/desktop.scss) that dokos had deliberately disabled, and switched the        (kept Espresso); no longer
  highlight.js code theme tomorrow-night-blue -> tomorrow. Maintainer accepted these as      a tracked dokos specificity
  intended Espresso behaviour — recorded here so the decision is auditable, not guarded.

Desk boot (Desktop Icon permissions — App icon permission helper)
- desktop_icon.get_desktop_icons() inlines the per-icon permission check and resolves       -> HERE (TestDokosDesktopIconAppPermission)
  App-type icons through the module-level helper check_app_permission(label, app). The
  whole Desktop Icon doctype is a dokos specificity (removed from upstream frappe), so it
  carries no @dokos marker. The "respect roles for desktop icons" port (MR !9526, commit
  830033e179) applied only the call-site half of the develop refactor (5817414d92): it
  kept `check_app_permission(s.label, s.app)` in get_desktop_icons but dropped the
  module-level `def check_app_permission(label, app)` (the only same-name definitions left
  were the now-dead `is_permitted`/`check_app_permission(self)` methods) -> NameError on
  every desk boot (boot.py calls get_desktop_icons(bootinfo=bootinfo)) as soon as an
  App-type icon is processed. Restored the module-level helper + removed the dead methods.
- get_desktop_icons() hides a Workspace Sidebar icon whose sidebar exposes only Section     -> HERE (TestDokosDesktopIconSidebarVisibility)
  Break items (the user is allowed none of the real links). get_sidebar_items always
  appends Section Break items, so a non-empty items list is NOT proof the user can see
  anything — DesktopIcon.is_permitted's original rule was "items empty OR all Section
  Break => hide". The "respect roles for desktop icons" port (830033e179) reduced this to
  `bool(items)`, surfacing icons that open effectively-empty sidebars for role-restricted
  users. Restored + re-tagged inline (`# @dokos`) in get_desktop_icons.
- The Administration Desktop Icon and the Core admin workspaces it fronts (Build, Users)     -> HERE (TestDokosAdministrationSurfaceRoles)
  declare `roles: [{"role": "System Manager"}]`. On this line the icon's `roles` table is the
  ONLY thing gating that surface: the App branch resolves through the `add_to_apps_screen`
  hook to `frappe.utils.desk.check_app_permission`, whose entire body is `return True`, and
  boot.py populates `bootinfo.desktop_icons` unconditionally (there is no `desktop_page`
  switch on v5). With an empty table every desk user therefore got the Administration tile,
  its nine children, and `/desk/build` behind it — Workspace.is_permitted() likewise returns
  True outright when `roles` is empty. The `Data` icon was additionally restricted to
  `Accounts User`, gating a Core data-tools surface (Data Import/Export, Bulk Update, Deleted
  Document) on an ERPNext accounting role; corrected to System Manager. Guarded with an
  explicit non-lockout case: Workspace Manager keeps Build via the get_workspaces() bypass,
  and `My Workspaces` is a top-level icon so plain users keep their own navigation.

Desk workspace view (workspace.js — reconciled against frappe version-16)
- workspace.js carries fork deltas over version-16. Backend invariants guarded HERE; the         -> HERE (TestDokosWorkspaceCustomizations)
  JS-only behaviour is guarded by inline `// @dokos` markers (a bench unit test cannot drive         + inline // @dokos in
  the editor UI): get_pages() -> get_workspace_sidebar_items (Dokos sidebar architecture, not          public/js/frappe/views/
  upstream get_workspaces); instance-scoped this.workspace_actions_button + .remove() (no             workspace/workspace.js
  duplicate ellipsis button on repeated edit->save); a "New" item in the desktop ellipsis menu;
  the Color field replacing the indicator_color Select (backed by Workspace.color; the now-dead
  indicator_colors array was removed); the summary_card editorjs block; the "Administration"
  default page; and context-scoped set_title(__(title, null, "Workspace")). The port that added
  version-16's is_mobile menu restructure (1ea2812142) left a JS SyntaxError in the ellipsis
  create_menu (orphaned condition: + stray brace); repaired to match version-16's structure.

Document follow
- follow_document() accepts `throw` and toasts instead of failing silently (origin           -> HERE (TestDokosFollowDocumentThrow)
  19aa682a72), so the desk Follow button can tell the user why following did not
  happen while server-side auto-follow stays quiet. The auto-assignment backport
  #40765 dropped the parameter from both signatures while leaving the four
  `if throw:` guards in the body -> NameError on every early-return path.
- The Document Follow row is inserted with ignore_permissions=True unconditionally         -> HERE (TestDokosFollowDocumentIgnorePermissions)
  (origin dodock!9146). Only System Manager / Desk User hold create on Document
  Follow, so gating the insert on the session user's permission breaks every
  auto-follow path a Website User can reach (insert / like / comment / share) with
  a PermissionError that aborts the triggering operation. The same #40765 backport
  rewrote the insert as doc.save(ignore_permissions=ignore_permissions), and the
  whitelisted follow_document() passes False — upstream only bypasses on the
  assignment path, the fork bypasses on all of them.

Web Form fixtures (request-data)
- The "request-data" Web Form keeps the fork's public-facing routing and wording:               -> HERE (TestDokosRequestDataWebForm)
  success_url "/" (the form is login_required: 0 — upstream's "/desk" dumps an anonymous
  requester on the login-gated desk), title "Personal Data Download Request" and
  button_label "Send". Upstream has had "/desk" / "Request Data" for years, so any port
  that re-serializes this fixture drags them in. The "keep response agnostic" port (#40815)
  did exactly that: its cherry-pick took upstream's whole file, keeping only button_label.
  Web Form / DocType JSON fixtures carry no @dokos marker — the divergence is invisible to a
  marker grep, so it is asserted here. The agnostic success_message *is* the port's intent
  and is asserted as kept, so this guard cannot be "fixed" by reverting the port.

DocType export (deferred file writes)
- DocType.on_update defers the developer-mode file writes (export_doc /                     -> HERE (TestDokosDeferredDocTypeExport)
  make_controller_template / set_base_class_for_controller / export_types_to_controller)
  to request.after_response, so the client can sync the saved doc before the files are
  written (origin 2bd8ddcfea). The module-change warning port (#40536) was written against
  an export block that still called the four exporters inline, and its cherry-pick replaced
  the whole block with that older form -> every DocType save in developer mode writes its
  files inside the request again. warn_on_module_change() must stay *outside* the deferred
  closure: msgprint() only reaches the client while the response is still being built.

Translations in background jobs
- A deliberate language override owns frappe.local.lang for as long as it is in force:      -> HERE (TestDokosJobLanguageResolution)
  print_language(...) (the Email Queue worker renders attachments through it, so an invoice
  addressed to a German customer prints in German) and an explicit frappe.set_user_lang(...)
  (send_event_digest switches to each recipient's language before rendering their digest).
  The job-language port (#40777) resolves the job *user's* language lazily, on the first _()
  call of the job — and that call can land anywhere, including inside such an override, where
  it silently overwrote it: the document then went out in the job user's language instead of
  the party's. Both overrides now suppress the lazy resolution while they are in force
  (`# @dokos` in translate.print_language / utils.translations.set_user_lang) and re-arm it
  afterwards, so the port's own behaviour is preserved outside them. execute_job() also drops
  frappe.local.job on the inline (is_async=False) path, where it shares the caller's
  frappe.local and never reaches frappe.destroy() — a stale job context kept resolving the job
  user's language into the caller's request on every later _() call.

Desk sidebar card (card.scss — "rename sidebar to card" port #40954)
- --frappe-card-button-color must reference a token dodock's ink-blue palette defines     -> HERE (TestDokosCardButtonColorToken)
  (which stops at --ink-blue-3). The rename port (5ea5b81ea2) set it to --ink-blue-6,
  undefined in the fork, so var(--ink-blue-6) resolves to nothing and the card button
  loses its blue text/icon colour. SCSS carries no @dokos marker — the divergence is the
  fork's narrower palette. Restored to --ink-blue-3 + re-tagged inline (`// @dokos`).

Desk list view (list_view.js)
- Date and numeric list columns carry the `tabular-nums` class so figures stay          -> inline // @dokos in
  vertically aligned. JS-only rendering, no runtime Python test. The                       public/js/frappe/list/list_view.js
  fieldname-as-CSS-class port (#40936) dropped both `// @dokos` lines — and was itself
  entirely superseded: the fork already carried the PR's data-fieldname change via the
  newer upstream column-resize feature (list-col-resize-handle / headerFieldname /
  clamped apply_column_widths), which the stale diff reverted, leaving
  setup_column_resize() bound to a handle element no longer rendered (dead feature).
  Any port to this file that removes list-col-resize-handle or tabular-nums is
  applying an outdated upstream state.

Google Calendar sync (google_calendar.py / google_calendar_sync.py)
- next_sync_token must be persisted only after the whole event batch is applied, each     -> HERE
  event gets its own savepoint, and a failed event is counted and logged rather than       (TestDokosGoogleCalendarSyncGuards)
  aborting the run. Persisting the token as soon as the last page is fetched (upstream's
  shape) means a single swallowed failure loses that delta for good — Google never
  resends a consumed sync token, so a deletion tombstone is dropped and the local
  document stays alive and keeps reminding forever. Backported from develop.
- reconcile_deleted_events() (daily_long) re-checks stored documents against Google and    -> HERE
  cancels the ones it no longer has, repairing exactly the orphan case above. It must       (TestDokosGoogleCalendarReconciliation)
  classify errors via classify_gcal_error() before acting — a rate-limited or otherwise
  transient error must never be read as "the event was deleted" and cancel a document
  that is still very much alive. Backported from develop.
"""

import inspect
import json
import re
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.translate import print_language
from frappe.utils.formatters import format_value


def _noop_job():
	"""Target for the inline-job test below — execute_job() needs a callable."""


class TestDokosInteractionComposer(FrappeTestCase):
	"""@dokos: the InteractionComposer "Add Attachment" control is styled as a button.

	Origin d3260d1bf0 ("fix: multiple UI style fixes") added ``btn btn-default`` to what
	was a bare ``text-muted small`` link. The upstream Octicons removal (#39836) rewrote
	the block and happened to keep the button styling, but stripped the ``// @dokos``
	marker. We re-tagged it; this guard fails if a future refactor drops the styling.
	"""

	def test_add_attachment_keeps_button_styling(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/interaction.js"
		source = js.read_text(encoding="utf-8")

		self.assertIn(
			"btn btn-default",
			source,
			"@dokos: 'Add Attachment' must keep its button styling (btn btn-default), "
			"not regress to a plain text-muted link (origin d3260d1bf0).",
		)
		self.assertIn(
			"@dokos",
			source,
			"@dokos marker for the 'Add Attachment' button styling was dropped — "
			"the next refactor will silently remove the customization.",
		)


class TestDokosFormatValueResilience(FrappeTestCase):
	"""@dokos: format_value() must coerce Text/Small Text/Long Text values to str.

	Origin ccffcea380 ("resilient fix to make sure the value is always converted to
	string") added ``value = cstr(value)`` to the Text/Small Text branch. Two successive
	upstream ports rewrote this branch and dropped the coercion: #39892
	(``escape_html(safe_decode(value)).replace``) and the rich-text port #40140
	(``if not BLOCK_TAGS_PATTERN.search(value): return safe_decode(value).replace(...)``,
	now also covering Long Text). A non-str value (e.g. an int) is even more fragile under
	#40140: ``re.search`` raises ``TypeError`` immediately, and if it slipped past,
	``safe_decode`` returns the non-bytes value unchanged and ``.replace`` raises
	``AttributeError``. This guard fails if the coercion is dropped again.
	"""

	def test_non_string_text_value_does_not_crash(self):
		for fieldtype in ("Text", "Small Text", "Long Text"):
			# Without the @dokos cstr() coercion this raises TypeError (re.search) /
			# AttributeError (.replace) on a non-str value.
			result = format_value(12345, {"fieldtype": fieldtype})
			self.assertEqual(result, "12345")

	def test_line_breaks_still_rendered(self):
		# Plain text (no block tags) keeps the \n -> <br> conversion, alongside the coercion.
		self.assertEqual(format_value("a\nb", {"fieldtype": "Text"}), "a<br>b")

	def test_block_tag_html_rendered_as_rich_text(self):
		# Rich-text port #40140 intent: a value already carrying block HTML is returned
		# as-is rather than escaped, so it renders as rich text.
		self.assertEqual(format_value("<p>hello</p>", {"fieldtype": "Long Text"}), "<p>hello</p>")


class TestDokosSafeExecNamespace(FrappeTestCase):
	"""@dokos: server scripts must keep access to frappe.redirect_to_message in safe_exec.

	The exec namespace exposes ``frappe.redirect_to_message`` (``# @dokos``) so that
	server scripts can redirect with a message. The render/exec separation refactor
	(#39891) rebuilt ``exec_safe_globals`` from a fresh ``NamespaceDict`` literal and
	dropped the line. Server scripts calling ``frappe.redirect_to_message(...)`` then
	raise ``AttributeError`` on the restricted namespace. This guard fails if the
	exposure is dropped again.
	"""

	def test_redirect_to_message_exposed_in_exec_namespace(self):
		from frappe.utils.safe_exec import exec_safe_globals

		safe_globals = exec_safe_globals()
		self.assertIn(
			"redirect_to_message",
			safe_globals.frappe,
			"@dokos: frappe.redirect_to_message must stay exposed to server scripts (exec_safe_globals).",
		)
		self.assertIs(safe_globals.frappe.redirect_to_message, frappe.redirect_to_message)


class TestDokosSubmitLifecycle(FrappeTestCase):
	"""@dokos: submit must record submission metadata and seal sealed submittables.

	``Document.add_submitted_record`` (origin a6fe991ba7) writes ``_submitted`` /
	``_submitted_by`` on submit; ``Document.register_seal`` (origin 03200521f9) enqueues
	archiving for sealed submittables. Both are invoked from ``_save`` on submit. The
	render/exec separation branch (#39891) deleted both method bodies but left the call
	sites, so every submit of a submittable doctype raised ``AttributeError``. This guard
	fails if either method is dropped again.
	"""

	def test_submit_lifecycle_methods_exist(self):
		from frappe.model.document import Document

		self.assertTrue(
			hasattr(Document, "add_submitted_record"),
			"@dokos: Document.add_submitted_record() was dropped — submit will crash "
			"(call site in _save remains).",
		)
		self.assertTrue(
			hasattr(Document, "register_seal"),
			"@dokos: Document.register_seal() was dropped — submit will crash (call site in _save remains).",
		)

	def test_add_submitted_record_is_noop_for_non_submittable(self):
		# A non-submittable doc must pass through without raising — proving the method
		# exists and guards on is_submittable rather than crashing the call site.
		doc = frappe.new_doc("ToDo")
		doc.description = "guard"
		doc.add_submitted_record()
		doc.register_seal()


class TestDokosBootFCFeaturesDisabled(FrappeTestCase):
	"""@dokos: get_bootinfo() must keep the Frappe Cloud / marketplace lines disabled.

	``subscription_conf`` / ``marketplace_apps`` / ``is_fc_site`` are Frappe Cloud and
	marketplace features absent from Dodock, so the fork comments out their three
	``bootinfo.*`` assignments (``# @dokos``) *and* the ``is_fc_site`` import at the top of
	frappe/boot.py. The custom-permission-types port (#40251) only meant to add
	``bootinfo.doctype_ptype_map = get_doctype_ptype_map()`` but re-enabled all three FC
	lines while their import stayed commented out — ``bootinfo.is_fc_site = is_fc_site()``
	then raises ``NameError`` on *every* desk boot. This guard fails if any of the three is
	re-enabled.

	The same #40251 port also dragged in an upstream ``from frappe.desk.desk_views import
	DeskViews`` while that module did not yet exist in the fork, and with the symbol unused —
	which made ``frappe.boot`` (hence every site init / desk boot / bench command)
	unimportable. The DeskViews extraction has since been backported, so the module now
	legitimately exists; ``test_boot_imports_and_uses_desk_views`` keeps the original intent by
	asserting the import is real *and actually used*, which is what a phantom import is not.
	"""

	def test_fc_lines_stay_commented_in_get_bootinfo(self):
		import inspect

		import frappe.boot

		source = inspect.getsource(frappe.boot.get_bootinfo)
		for name in ("subscription_conf", "marketplace_apps", "is_fc_site"):
			active = [
				line.strip() for line in source.splitlines() if line.strip().startswith(f"bootinfo.{name}")
			]
			self.assertEqual(
				active,
				[],
				f"@dokos: bootinfo.{name} must stay disabled in get_bootinfo() — it is a "
				f"Frappe Cloud / marketplace feature absent from Dodock (re-enabling is_fc_site "
				f"NameErrors on every desk boot).",
			)

	def test_is_fc_site_not_in_boot_namespace(self):
		# The `is_fc_site` import stays commented out (# @dokos), so the name is absent from
		# the boot module — proof that re-enabling `bootinfo.is_fc_site = is_fc_site()` would
		# crash get_bootinfo() with NameError.
		import frappe.boot

		self.assertFalse(
			hasattr(frappe.boot, "is_fc_site"),
			"@dokos: is_fc_site must not be imported into frappe.boot — its import is "
			"intentionally commented out; a re-enabled call site would NameError on desk boot.",
		)

	def test_boot_imports_and_uses_desk_views(self):
		# The #40251 port added `from frappe.desk.desk_views import DeskViews` while the module
		# did not exist in the fork (and DeskViews was unused), making frappe.boot — and thus
		# every site init / bench command — crash with ModuleNotFoundError. The module exists now
		# that the extraction is backported, so the guard inverts: the import must resolve, and it
		# must actually be *used*. An import that resolves but is never called is the phantom.
		import importlib.util

		self.assertIsNotNone(
			importlib.util.find_spec("frappe.desk.desk_views"),
			"frappe.desk.desk_views must exist — the DeskViews extraction is backported to v5.",
		)

		import inspect

		import frappe.boot

		# assertTrue, not assertIn: assertIn would dump the whole get_bootinfo() source.
		self.assertTrue(
			"DeskViews()" in inspect.getsource(frappe.boot.get_bootinfo),
			"get_bootinfo() must wire DeskViews().build_entities().add_to_boot(bootinfo). A bare, "
			"unused `from frappe.desk.desk_views import DeskViews` is the #40251 phantom-import bug.",
		)


class TestDokosDeskViewsExtraction(FrappeTestCase):
	"""@dokos: guards for the DeskViews extraction backported onto the v5 line.

	The v5 branch long predated upstream's extraction of the desk permission helpers out of
	``frappe/boot.py`` into ``frappe/desk/desk_views.py`` + ``frappe/desk/utils.py``. Because
	the target files did not exist, every upstream fix touching them (#40674 / #40675, the
	orphan-doctype crash) failed to cherry-pick and landed as dead code. The extraction is now
	backported, and these guards pin the fork-specific parts of it.
	"""

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_orphan_doctype_is_hidden_not_fatal(self):
		"""@dokos: upstream #40675 — a sidebar link to a deleted DocType must not kill the boot.

		``is_item_allowed`` short-circuits on ``name in ctx.can_read``, so the orphan name must
		be present in *both* ``can_read`` and ``restricted_doctypes`` for ``has_permission`` —
		and therefore ``get_meta`` — to be reached at all. A test that skips that setup passes
		vacuously even with the try/except removed.
		"""
		from frappe.desk.utils import is_item_allowed

		# Administrator short-circuits to True before the doctype branch.
		frappe.set_user("test@example.com")

		orphan = "Ghost DocType That Does Not Exist"
		ctx = frappe._dict(can_read=[orphan], restricted_doctypes=[orphan])

		self.assertFalse(
			is_item_allowed(orphan, "doctype", ctx),
			"@dokos: an orphan doctype must be hidden, not raise. Without the "
			"`except frappe.DoesNotExistError` in frappe/desk/utils.py::is_item_allowed, "
			"frappe.has_permission -> frappe.get_meta raises and every desk boot crashes.",
		)

	def test_reports_stay_filtered_by_active_domain(self):
		"""@dokos: the restrict_to_domain filter in DeskViews._build_user_pages_or_reports.

		Dropped once already during the desk-entity extraction (restored in 0146aa1163); without
		it, reports belonging to inactive domains leak into the boot payload.
		"""
		from frappe.desk.desk_views import DeskViews

		domain = "Dokos Guard Inactive Domain"
		if not frappe.db.exists("Domain", domain):
			frappe.get_doc(doctype="Domain", domain=domain).insert(ignore_permissions=True)
		self.assertNotIn(domain, frappe.get_active_domains())

		def _report(name, restrict_to_domain=None):
			if frappe.db.exists("Report", name):
				frappe.delete_doc("Report", name, force=True)
			frappe.get_doc(
				doctype="Report",
				ref_doctype="ToDo",
				report_name=name,
				report_type="Report Builder",
				is_standard="No",
				restrict_to_domain=restrict_to_domain,
			).insert(ignore_permissions=True)
			return name

		control = _report("Dokos Guard Undomained Report")
		restricted = _report("Dokos Guard Domained Report", restrict_to_domain=domain)

		allowed = DeskViews.get_allowed_reports()

		# The control proves the mechanism actually surfaces role-less reports, so the assertion
		# below is about the domain filter and not about the report being invisible anyway.
		self.assertIn(control, allowed, "a role-less report should be allowed")
		self.assertNotIn(
			restricted,
			allowed,
			"@dokos: reports restricted to an inactive domain must not reach the boot payload — "
			"the IfNull(Field('restrict_to_domain'), '') filter in "
			"DeskViews._build_user_pages_or_reports was dropped.",
		)

	def test_workspace_sidebar_exposes_can_read(self):
		"""@dokos: WorkspaceSidebar must not shadow DeskViews.can_read with None.

		It used to assign ``self.can_read = self.get_cached(..., self.get_can_read_items)`` where
		``get_can_read_items`` had no ``return``. The instance attribute shadowed the inherited
		cached property, so the doctype branch of ``is_item_allowed`` was unconditionally False
		on a cache miss and doctype sidebar items silently vanished. (Bug still present upstream.)
		"""
		sidebar = frappe.new_doc("Workspace Sidebar")

		self.assertIsInstance(
			sidebar.can_read,
			list,
			"@dokos: WorkspaceSidebar.can_read must resolve to the user's readable doctypes, "
			"not None — re-adding a `self.can_read = ...` assignment shadows DeskViews.can_read.",
		)
		self.assertTrue(sidebar.can_read, "Administrator must be able to read some doctypes")

	def test_get_workspace_sidebar_items_stays_whitelisted(self):
		"""@dokos: upstream renamed this helper to `get_workspaces`; the fork cannot.

		It is called from the client as
		frappe.xcall("frappe.desk.desktop.get_workspace_sidebar_items") in workspace.js, so the
		rename would break the desk. DeskViews.build_entities()/allowed_workspaces call the
		fork's name.
		"""
		from frappe.desk import desktop

		fn = getattr(desktop, "get_workspace_sidebar_items", None)
		self.assertIsNotNone(fn, "@dokos: get_workspace_sidebar_items must not be renamed.")
		# assertTrue, not assertIn: assertIn would dump the whole whitelisted-function set.
		self.assertTrue(
			fn in frappe.whitelisted,
			"@dokos: get_workspace_sidebar_items must stay @frappe.whitelist() — workspace.js "
			"reaches it through frappe.xcall.",
		)

	def test_boot_desk_view_payload_shape(self):
		"""@dokos: the boot keys the desk JS reads must survive the extraction."""
		from frappe.boot import load_desktop_data
		from frappe.desk.desk_views import DeskViews

		frappe.set_user("Administrator")
		bootinfo = frappe._dict()
		DeskViews().build_entities().add_to_boot(bootinfo)
		load_desktop_data(bootinfo)

		# frappe/public/js/frappe/ui/toolbar/search_utils.js + desk.js read these shapes.
		self.assertIsInstance(bootinfo.page_info, dict)
		self.assertIsInstance(bootinfo.dashboards, list)
		for dashboard in bootinfo.dashboards:
			self.assertIn("name", dashboard)

		# get_workspace_sidebar_items() -> {"pages": [...]}; load_desktop_data indexes it.
		self.assertIn("pages", bootinfo.workspaces)
		self.assertIsNotNone(bootinfo.workspace_sidebar_item)  # @dokos: dokos-only boot key

		# @dokos: the app switcher needs app_data populated and sorted by app_title.
		self.assertTrue(bootinfo.app_data, "bootinfo.app_data must not be empty")
		app_titles = [app["app_title"] for app in bootinfo.app_data]
		self.assertEqual(app_titles, sorted(app_titles), "app_data must be sorted by app_title")


class TestDokosIdenticonHelper(FrappeTestCase):
	"""@dokos: frappe.utils.get_identicon is the canonical avatar helper and must stay wired.

	Upstream frappe renamed this helper to ``get_gravatar``; dokos keeps ``get_identicon`` and
	references it from ``frappe.utils.safe_exec`` (server-script sandbox) and the deprecated
	``get_gravatar`` shim in ``deprecation_dumpster``. The Gravatar-removal port (#39931)
	renamed ``get_identicon`` -> ``get_gravatar`` and redefined the deprecated stubs locally,
	so ``frappe.utils.get_identicon`` disappeared. That breaks ``exec_safe_globals`` (which
	does ``get_identicon=frappe.utils.get_identicon`` -> ``AttributeError``) and the
	``get_gravatar`` shim (``from frappe.utils import get_identicon`` -> ``ImportError``).
	This guard fails if ``get_identicon`` is renamed/dropped again.
	"""

	def test_get_identicon_exists_and_returns_base64(self):
		from frappe.utils import get_identicon

		url = get_identicon("developers@frappe.io")
		self.assertIsInstance(url, str)
		self.assertTrue(
			url.startswith("data:image/png;base64,"),
			"@dokos: frappe.utils.get_identicon must return a base64 identicon.",
		)

	def test_get_identicon_wired_into_safe_exec(self):
		from frappe.utils.safe_exec import render_safe_globals

		# Without frappe.utils.get_identicon this raises AttributeError while building the namespace.
		safe_globals = render_safe_globals()
		self.assertIn(
			"get_identicon",
			safe_globals.frappe,
			"@dokos: frappe.get_identicon must stay exposed to server scripts (render_safe_globals).",
		)
		self.assertIs(safe_globals.frappe.get_identicon, frappe.utils.get_identicon)

	def test_get_gravatar_shim_resolves(self):
		# The deprecated dumpster shim must still resolve get_identicon.
		from frappe.utils import get_gravatar

		url = get_gravatar("developers@frappe.io")
		self.assertTrue(url.startswith("data:image/png;base64,"))


class TestDokosUserContactImmediately(FrappeTestCase):
	"""@dokos: User.on_update honours flags.create_contact_immediately + ignore_links.

	Dokos creates the linked Contact synchronously (with ``ignore_links=True``) when
	``flags.create_contact_immediately`` is set, instead of always enqueuing — used by the
	User rename flow so the Contact exists before the rename runs (see
	``test_user.test_user_rename``). Upstream frappe has neither the flag nor ``ignore_links``
	in that call. The Gravatar-removal port (#39931) collapsed the branch to the upstream
	enqueue-only form, dropping both. This guard fails if the fork branch is removed again.
	"""

	def test_on_update_keeps_create_contact_immediately_branch(self):
		import inspect

		from frappe.core.doctype.user.user import User

		source = inspect.getsource(User.on_update)
		self.assertIn(
			"create_contact_immediately",
			source,
			"@dokos: User.on_update must honour flags.create_contact_immediately "
			"(synchronous Contact creation for the rename flow).",
		)
		self.assertIn(
			"ignore_links=True",
			source,
			"@dokos: User.on_update must pass ignore_links=True when creating the Contact.",
		)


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


class TestDokosSignUpNameContract(FrappeTestCase):
	"""@dokos: signup captures separate first/last name, and the API requires both.

	The fork's ``sign_up`` whitelisted API takes ``first_name`` and ``last_name`` (the User
	is created with both) — not a single ``full_name``. The login redesign port #39997
	reverted the signup template + ``login.js`` to upstream's single "full name" field,
	which posts ``full_name`` to an API that requires ``first_name``/``last_name`` —
	``sign_up`` then raises ``TypeError`` on every signup. This guard fails if the API
	contract or the frontend wiring regresses to the single-field form.
	"""

	def test_sign_up_api_requires_first_and_last_name(self):
		import inspect

		from frappe.core.doctype.user.user import sign_up

		params = inspect.signature(sign_up).parameters
		self.assertIn(
			"first_name",
			params,
			"@dokos: sign_up() must accept 'first_name' — the dokos signup posts separate "
			"first/last name. Reverting to a single 'full_name' breaks signup with TypeError.",
		)
		self.assertIn(
			"last_name",
			params,
			"@dokos: sign_up() must accept 'last_name' — the dokos signup posts separate "
			"first/last name. Reverting to a single 'full_name' breaks signup with TypeError.",
		)
		self.assertNotIn(
			"full_name",
			params,
			"@dokos: sign_up() must not take a single 'full_name' — the fork splits the name "
			"into first_name/last_name.",
		)

	def test_signup_template_uses_first_and_last_name_fields(self):
		html = (Path(frappe.get_app_path("frappe")) / "templates/signup.html").read_text(encoding="utf-8")
		self.assertIn(
			'id="signup_firstname"',
			html,
			"@dokos: signup.html must keep the separate first-name field (id=signup_firstname); "
			"a single full-name field posts the wrong args to sign_up().",
		)
		self.assertIn(
			'id="signup_lastname"',
			html,
			"@dokos: signup.html must keep the separate last-name field (id=signup_lastname); "
			"a single full-name field posts the wrong args to sign_up().",
		)
		self.assertNotIn(
			'id="signup_fullname"',
			html,
			"@dokos: signup.html must not regress to a single full-name field.",
		)

	def test_login_js_posts_first_and_last_name(self):
		js = (Path(frappe.get_app_path("frappe")) / "templates/includes/login/login.js").read_text(
			encoding="utf-8"
		)
		self.assertIn(
			"args.first_name",
			js,
			"@dokos: login.js must post 'first_name' to sign_up() (#signup_firstname).",
		)
		self.assertIn(
			"args.last_name",
			js,
			"@dokos: login.js must post 'last_name' to sign_up() (#signup_lastname).",
		)
		self.assertNotIn(
			"args.full_name",
			js,
			"@dokos: login.js must not post a single 'full_name' — sign_up() requires "
			"first_name/last_name and will raise TypeError.",
		)


class TestDokosUpdatePasswordExpiredLink(FrappeTestCase):
	"""@dokos: the expired reset-link 410 payload carries indicator + primary_action.

	``_get_user_for_update_password`` (origins 04f1ccd9fe, f4d96a9a76 — both dokos) returns
	an object with ``message``, ``indicator`` ("red") and ``primary_action`` ("Send me a
	new link") when the reset link has expired; ``update_password`` returns it verbatim with
	HTTP 410. The redesign port #39997 rewrote ``www/update-password.html``'s 410 handler to
	treat ``responseJSON.message`` as a plain string, dropping both ``// @dokos`` lines — the
	message renders as ``[object Object]`` and the expired-link action is lost. This guard
	fails if the backend payload shape or the frontend handling regresses.
	"""

	def _make_expired_reset_user(self):
		from frappe.utils import add_to_date, now_datetime
		from frappe.utils.data import sha256_hash

		email = "dokos_expired_reset@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Expired",
					"last_name": "Reset",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)

		# Set a reset key (hashed the way the backend looks it up), then backdate it past
		# the expiry window so _get_user_for_update_password treats the link as expired.
		key = frappe.generate_hash()
		frappe.db.set_value(
			"User",
			email,
			{
				"reset_password_key": sha256_hash(key),
				"last_reset_password_key_generated_on": add_to_date(now_datetime(), seconds=-3600),
			},
		)
		return key

	def test_expired_link_payload_has_indicator_and_action(self):
		from unittest.mock import patch

		from frappe.core.doctype.user.user import _get_user_for_update_password

		key = self._make_expired_reset_user()
		# Force a 1-second expiry window regardless of System Settings caching in the runner
		# (the link was backdated an hour, so it is unambiguously expired), while delegating
		# every other setting — get_system_settings also backs now_datetime()'s timezone read.
		real_get_system_settings = frappe.get_system_settings

		def fake_get_system_settings(key):
			if key == "reset_password_link_expiry_duration":
				return 1
			return real_get_system_settings(key)

		with patch("frappe.get_system_settings", side_effect=fake_get_system_settings):
			result = _get_user_for_update_password(key, None)

		self.assertTrue(
			result.get("message"),
			"@dokos: an expired reset link must return a message (drives the 410 response).",
		)
		self.assertEqual(
			result.get("indicator"),
			"red",
			"@dokos: an expired reset link must carry indicator='red' in the 410 payload "
			"(www/update-password.html reads message.indicator).",
		)
		self.assertTrue(
			result.get("primary_action"),
			"@dokos: an expired reset link must carry a primary_action ('Send me a new link') "
			"in the 410 payload (www/update-password.html reads message.primary_action).",
		)

	def test_update_password_template_reads_object_payload(self):
		html = (Path(frappe.get_app_path("frappe")) / "www/update-password.html").read_text(encoding="utf-8")
		for needle in ("message.message", "message.indicator", "message.primary_action"):
			self.assertIn(
				needle,
				html,
				f"@dokos: update-password.html's 410 handler must read '{needle}' — the dokos "
				"payload is an object {message, indicator, primary_action}, not a plain string.",
			)


class TestDokosPostgresDatePartFunctions(FrappeTestCase):
	"""@dokos: Month/Quarter/Year query functions emit postgres-compatible SQL.

	Upstream frappe is MariaDB-only and uses the native ``YEAR()`` / ``MONTH()`` /
	``QUARTER()`` functions. The fork adds postgres support (frappe/query_builder/custom.py):
	on postgres these emit ``CAST(date_part(...) AS INTEGER)`` via the ``_PostgresIntDatePart``
	mixin, so the result is an integer matching MariaDB's (otherwise ``date_part`` returns
	``double precision`` and a ``2.0`` leaks into report JSON / UI where MariaDB shows ``2``).
	``Year`` was added by the YEAR port (PR #40063) following the same pattern. This whole
	postgres branch carries no ``@dokos`` marker, so a future upstream port could "simplify"
	it back to bare MySQL functions and silently break dokos on postgres. This guard pins both
	dialects for all three functions, independent of the runner's database.
	"""

	@staticmethod
	def _build_sql(cls, postgres):
		from unittest.mock import patch

		from pypika import Field

		import frappe.query_builder.custom as custom

		# _is_postgres() is read in __init__ (selects the date_part vs native branch) and the
		# stored self._postgres drives the CAST wrapper in get_sql — patch it to exercise both
		# dialects regardless of the database the test runner is actually using.
		with patch.object(custom, "_is_postgres", return_value=postgres):
			fn = cls(Field("creation"))
		return fn.get_sql(quote_char='"' if postgres else "`")

	def test_mariadb_emits_native_functions(self):
		from frappe.query_builder.custom import Month, Quarter, Year

		for cls, native in ((Year, "YEAR"), (Month, "MONTH"), (Quarter, "QUARTER")):
			sql = self._build_sql(cls, postgres=False)
			self.assertIn(
				f"{native}(",
				sql,
				f"@dokos: {cls.__name__} must emit the native MariaDB {native}() function.",
			)
			self.assertNotIn(
				"date_part",
				sql,
				f"@dokos: {cls.__name__} must not emit postgres date_part() on MariaDB.",
			)

	def test_postgres_casts_date_part_to_integer(self):
		from frappe.query_builder.custom import Month, Quarter, Year

		for cls, part in ((Year, "year"), (Month, "month"), (Quarter, "quarter")):
			sql = self._build_sql(cls, postgres=True)
			self.assertIn(
				f"date_part('{part}'",
				sql,
				f"@dokos: {cls.__name__} must use date_part('{part}', ...) on postgres "
				"(upstream's native MySQL function does not exist there).",
			)
			self.assertIn(
				"CAST(",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST(... AS INTEGER) (via "
				"_PostgresIntDatePart) so the result is an int like MariaDB, not a 2.0 double.",
			)
			self.assertIn(
				"AS INTEGER)",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST the date_part result AS INTEGER.",
			)


class TestDokosNotificationExternalCollaboration(FrappeTestCase):
	"""@dokos: Notification keeps the generalized "External Collaboration Tool" webhook.

	The fork generalizes Slack into the "Incoming Webhook URL" doctype (Slack / Teams /
	Discord / ...): the Notification channel option is "External Collaboration Tool", the
	target is stored in ``incoming_webhook_url``, and ``send_notification_by_channel``
	dispatches it (``# @dokos``) to ``send_an_external_collaboration_tool_msg``. That method
	and ``send_an_email`` both render via ``render()`` so Block Editor messages render to
	HTML, and ``render()`` forces ``restrict_globals`` (the PR #39999 security intent).

	The restrict_globals port #39999 rewrote the method into upstream's Slack-only
	``send_a_slack_msg`` referencing ``send_slack_message()`` / ``self.slack_webhook_url``
	— neither exists in the fork — while the dispatch still called
	``send_an_external_collaboration_tool_msg`` by name (``AttributeError`` on every such
	notification), and replaced ``send_an_email``'s ``self.render(context)`` with a direct
	``render_template(self.message, ...)`` (Block Editor messages sent as raw JSON). This
	guard fails if any of those regress.
	"""

	@staticmethod
	def _method_source(name):
		import inspect

		from frappe.email.doctype.notification.notification import Notification

		return inspect.getsource(getattr(Notification, name))

	def test_dispatch_targets_an_existing_method(self):
		from frappe.email.doctype.notification.notification import Notification

		self.assertTrue(
			hasattr(Notification, "send_an_external_collaboration_tool_msg"),
			"@dokos: send_an_external_collaboration_tool_msg() was dropped — "
			"send_notification_by_channel() still dispatches 'External Collaboration Tool' "
			"to it by name, so the notification crashes with AttributeError.",
		)
		dispatch = self._method_source("send_notification_by_channel")
		self.assertIn(
			"self.send_an_external_collaboration_tool_msg(",
			dispatch,
			"@dokos: the 'External Collaboration Tool' channel must dispatch to "
			"send_an_external_collaboration_tool_msg() — a Slack-only rewrite breaks the fork.",
		)

	def test_webhook_method_uses_generalized_incoming_webhook(self):
		source = self._method_source("send_an_external_collaboration_tool_msg")
		self.assertIn(
			'"Incoming Webhook URL"',
			source,
			"@dokos: the webhook must post through the generalized 'Incoming Webhook URL' "
			"doctype, not Slack's send_slack_message().",
		)
		self.assertIn(
			"self.incoming_webhook_url",
			source,
			"@dokos: the webhook target is the 'incoming_webhook_url' field, not "
			"'slack_webhook_url' (which does not exist on the fork's Notification).",
		)
		self.assertIn(
			"self.render(context)",
			source,
			"@dokos: the webhook message must go through render() so Block Editor messages render to HTML.",
		)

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
			"the Email / External Collaboration Tool render path stays sandboxed.",
		)

	def test_notification_channel_options_are_dokos(self):
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		channel = next(f for f in meta["fields"] if f.get("fieldname") == "channel")
		self.assertIn(
			"External Collaboration Tool",
			channel["options"],
			"@dokos: the Notification 'channel' must offer 'External Collaboration Tool' — "
			"reverting to upstream's 'Slack' option clobbers the generalized webhook.",
		)
		self.assertTrue(
			any(f.get("fieldname") == "incoming_webhook_url" for f in meta["fields"]),
			"@dokos: the Notification doctype must keep the 'incoming_webhook_url' field "
			"(Link to 'Incoming Webhook URL'), not Slack's 'slack_webhook_url'.",
		)


class TestDokosCalendarUpdateEvent(FrappeTestCase):
	"""update_event() must persist the dragged event and honour the dokos PlanningView
	`_assign`-as-resource block.

	Follow-up PR #40075 (commit ad8af38b03), meant only to move the ERPNext-only
	get_match_conditions_qb / get_filter_conditions_qb helpers out of frappe, over-deleted:
	it stripped the *entire* body of the whitelisted `frappe.desk.calendar.update_event`
	endpoint — the `end` handling, the dokos PlanningView `_assign` ToDo reassignment
	(origin bf774a1b8f) and the final `w.save()`. The JS calendar still POSTs to this
	endpoint on every drag/resize, so the function became a silent no-op: reschedules and
	resource reassignments looked successful but were never written.
	"""

	def _source(self):
		import inspect

		from frappe.desk import calendar

		return inspect.getsource(calendar.update_event)

	def test_update_event_persists_the_change(self):
		source = self._source()
		self.assertIn(
			"w.save()",
			source,
			"@dokos: update_event() must persist the dragged event via w.save(); the body was "
			"over-deleted by the #39974 follow-up, turning the endpoint into a silent no-op.",
		)
		self.assertIn(
			"for_update=True",
			source,
			"@dokos: update_event() must reload the event doc (frappe.get_doc(..., "
			"for_update=True)) before setting start/end.",
		)

	def test_update_event_keeps_assign_resource_block(self):
		source = self._source()
		self.assertIn(
			'resourceId == "_assign"',
			source,
			"@dokos: update_event() must keep the PlanningView `_assign`-as-resource branch "
			"(origin bf774a1b8f) that reassigns the underlying ToDo when an event is dragged "
			"onto a user's resource row.",
		)
		self.assertIn(
			"from frappe.desk.form.assign_to import add, remove",
			source,
			"@dokos: the `_assign` resource branch reassigns ToDos via assign_to.add/remove; "
			"dropping it breaks PlanningView drag-to-reassign.",
		)

	def test_get_resource_ids_accepts_native(self):
		"""planning_view.js posts filter_area.get() as a native list, never a JSON string."""
		from frappe.desk.calendar import get_resource_ids

		resources = get_resource_ids(
			doctype="ToDo", resource="status", filters=[["ToDo", "status", "=", "Open", False]]
		)

		self.assertIn(
			"Open",
			[resource["id"] for resource in resources],
			"@dokos: frappe opts into JSON request bodies, so get_resource_ids() must accept the "
			"filter list PlanningView posts; a str-only annotation makes every resource load raise "
			"FrappeTypeError.",
		)


class TestDokosPrintCertificationHook(FrappeTestCase):
	"""frappe.utils.print_utils must stay importable and keep the @sas fiscal
	print-certification hook (NF525 / certification_caisse) wrapping get_print.

	get_print is wrapped with `@sas_hook_get_print`, resolved from an optional
	`certification_caisse` dependency with a no-op decorator fallback when the
	certification app isn't installed (try/except ImportError). The Chromium
	extraction #40089 (commit b833181456) replaced that try/except wrapper with a
	comment but left the indented fallback `def` dangling, so the whole module raised
	`IndentationError: unexpected indent` on import — taking down get_print and all
	PDF/printing with it.
	"""

	def test_print_utils_module_imports(self):
		import importlib

		# A bare import is enough to discriminate the bug: the dropped try/except left
		# an over-indented def that makes the module unparseable.
		module = importlib.import_module("frappe.utils.print_utils")
		self.assertTrue(callable(module.get_print))

	def test_sas_certification_hook_present(self):
		from frappe.utils import print_utils

		self.assertTrue(
			callable(getattr(print_utils, "sas_hook_get_print", None)),
			"@sas: print_utils must expose sas_hook_get_print (the NF525 / certification_caisse "
			"print-certification hook), with a no-op decorator fallback when the optional "
			"certification app isn't installed.",
		)

	def test_get_print_keeps_sas_marker_and_decorator(self):
		import inspect

		from frappe.utils import print_utils

		source = inspect.getsource(print_utils)
		self.assertIn(
			"@sas_hook_get_print",
			source,
			"@sas: get_print must stay decorated with @sas_hook_get_print so fiscal print "
			"certification (certification_caisse) can wrap every printed document.",
		)
		self.assertIn(
			"from certification_caisse import sas_hook_get_print",
			source,
			"@sas: the certification hook must be resolved from certification_caisse inside a "
			"try/except ImportError; #40089 dropped this wrapper and broke module import.",
		)


class TestDokosDeskTheme(FrappeTestCase):
	"""@dokos: the desk bundle must keep loading the dokos (dodock) desk theme.

	The Espresso migration (#40139) replaced only the badge components via
	espresso_components.scss but dropped ``@import "./dokos-desk.scss"`` from the desk
	bundle, orphaning all 33 ``dodock/*`` partials (fonts, controls, sidebar, navbar,
	workspace, forms, grid, report…). The dodock theme is not retired (login.bundle.scss
	still uses ``dodock/css_variables``), so the import must stay. The same PR also stripped
	the ``// @dokos`` markers off the ``$danger`` / ``$light-yellow`` Bootstrap-bridge values
	in espresso/_colors.scss while keeping the values; both are consumed by desk SCSS. This
	guard fails if the desk theme is dropped or those bridge values change again.
	"""

	@property
	def _scss_dir(self) -> Path:
		return Path(frappe.get_app_path("frappe")) / "public/scss"

	def test_desk_bundle_imports_dokos_desk(self):
		bundle = (self._scss_dir / "desk.bundle.scss").read_text(encoding="utf-8")
		self.assertIn(
			"dokos-desk.scss",
			bundle,
			"@dokos: desk.bundle.scss must import dokos-desk.scss (the dokos/dodock desk theme). "
			"The Espresso migration #40139 dropped it, orphaning all 33 dodock/* partials.",
		)

	def test_dokos_desk_aggregates_functional_dodock_partials(self):
		dokos_desk = self._scss_dir / "dokos-desk.scss"
		self.assertTrue(dokos_desk.exists(), "@dokos: dokos-desk.scss is missing.")
		content = dokos_desk.read_text(encoding="utf-8")
		# A spread of *functional* partials (not pure branding) Espresso does not replace.
		for partial in ("dodock/sidebar", "dodock/navbar", "dodock/workspace", "dodock/forms", "dodock/grid"):
			self.assertIn(
				partial,
				content,
				f"@dokos: dokos-desk.scss must aggregate {partial} (dokos desk styling Espresso "
				"does not replace).",
			)

	def test_bridge_colors_keep_dokos_values(self):
		colors = (self._scss_dir / "espresso/_colors.scss").read_text(encoding="utf-8")
		self.assertIn(
			"$danger: #e03636",
			colors,
			"@dokos: the $danger bridge value (#e03636) must stay distinct from upstream Espresso "
			"— it is consumed by desk/variables.scss ('danger' theme color).",
		)
		self.assertIn(
			"$light-yellow: #fef4e2",
			colors,
			"@dokos: the $light-yellow bridge value (#fef4e2) must stay — it is consumed by "
			"desk/list.scss (button-variant).",
		)


class TestDokosAddressPIIFields(FrappeTestCase):
	"""@dokos: personal fields on the Address DocType keep is_personal_identification_data.

	The Data Retention Policies feature (origin 731e76a5f4) flags personal-data fields with
	``is_personal_identification_data`` so DataRetentionPolicy.get_pii_fields() can anonymize
	them when a retention period elapses (GDPR — FR market). ``address_title`` carried the
	flag like every other personal field (address_line1/2, city, county, state, pincode,
	email_id, phone, fax, map_location).

	The quick-entry/mandatory port (#40149, fix: show address title requirement) re-imported
	address.json and silently dropped the flag from ``address_title`` while adding
	``allow_in_quick_entry`` / ``mandatory_depends_on``. DocType JSON carries no ``@dokos``
	marker, so nothing flagged the loss: the address title would no longer be anonymized,
	leaking personal data past its retention period. This guard reads the JSON on disk and
	fails if any personal Address field loses the flag.
	"""

	# Personal-data fields that must stay flagged for the retention/anonymization policy.
	_PII_FIELDS: ClassVar[set[str]] = {
		"address_title",
		"address_line1",
		"address_line2",
		"city",
		"county",
		"state",
		"pincode",
		"email_id",
		"phone",
		"fax",
		"map_location",
	}

	def test_personal_address_fields_keep_pii_flag(self):
		path = Path(frappe.get_app_path("frappe")) / "contacts/doctype/address/address.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		flagged = {f["fieldname"] for f in schema["fields"] if f.get("is_personal_identification_data")}
		missing = self._PII_FIELDS - flagged
		self.assertFalse(
			missing,
			f"@dokos: these Address personal-data fields lost is_personal_identification_data: "
			f"{sorted(missing)}. DataRetentionPolicy.get_pii_fields() will no longer anonymize "
			"them (GDPR leak). Re-add the flag — a DocType JSON re-import dropped it (origin "
			"731e76a5f4, data retention policies).",
		)


class TestDokosDesktopIconAppPermission(FrappeTestCase):
	"""get_desktop_icons() must resolve App-type Desktop Icons through the module-level
	helper check_app_permission(label, app).

	The Desktop Icon doctype is a dokos specificity (removed from upstream frappe), so this
	whole permission path carries no @dokos marker. The develop refactor (commit 5817414d92)
	extracted the old DesktopIcon.check_app_permission(self) method into a module-level
	function check_app_permission(label, app) and inlined the per-icon permission check into
	get_desktop_icons (dropping is_permitted()).

	The "respect roles for desktop icons" backport (MR !9526, commit 830033e179) applied
	only the call-site half: it kept `check_app_permission(s.label, s.app)` inside
	get_desktop_icons but never carried over the module-level `def check_app_permission`,
	leaving only the now-dead is_permitted()/check_app_permission(self) methods. Since
	boot.py calls get_desktop_icons(bootinfo=bootinfo) on every desk boot, the first
	App-type icon raised `NameError: name 'check_app_permission' is not defined`.

	This guard fails if the module-level helper goes missing or stops accepting (label, app),
	or if the get_desktop_icons call site and the definition drift apart again.
	"""

	def _module(self):
		from frappe.desk.doctype.desktop_icon import desktop_icon

		return desktop_icon

	def test_check_app_permission_is_a_module_level_callable(self):
		import inspect

		mod = self._module()
		fn = getattr(mod, "check_app_permission", None)
		self.assertTrue(
			inspect.isfunction(fn),
			"@dokos: check_app_permission must be a MODULE-LEVEL function check_app_permission"
			"(label, app) — get_desktop_icons() calls it unqualified. The !9526 backport dropped "
			"the definition while keeping the call site -> NameError on every desk boot. "
			"(origin refactor 5817414d92)",
		)
		params = list(inspect.signature(fn).parameters)
		self.assertEqual(
			params,
			["label", "app"],
			"@dokos: check_app_permission must accept (label, app); get_desktop_icons() calls "
			f"check_app_permission(s.label, s.app). Got signature {params}.",
		)

	def test_check_app_permission_runs_without_nameerror(self):
		# A real invocation: no installed app matches this label/app, so it iterates and
		# returns None without raising. Pre-fix this name did not exist at module scope.
		mod = self._module()
		self.assertIsNone(
			mod.check_app_permission("Dokos Guard Nonexistent App", "dokos_guard_nonexistent_app")
		)

	def test_get_desktop_icons_uses_the_helper(self):
		import inspect

		source = inspect.getsource(self._module().get_desktop_icons)
		self.assertIn(
			"check_app_permission(",
			source,
			"@dokos: get_desktop_icons() must resolve App-type icons through "
			"check_app_permission(); if this call site disappears the App permission check is lost.",
		)


class TestDokosDesktopIconSidebarVisibility(FrappeTestCase):
	"""get_desktop_icons() hides Workspace Sidebar icons that expose no real item.

	get_sidebar_items always appends Section Break items to a sidebar's `items`, even when
	the user is allowed none of the actual links. DesktopIcon.is_permitted's original rule
	was therefore "items empty OR all Section Break => hide". The "respect roles for desktop
	icons" refactor (830033e179) reduced the Workspace Sidebar branch to ``bool(items)``, so
	a sidebar containing only Section Breaks surfaced a desktop icon opening an effectively
	empty sidebar for role-restricted users. This guard pins the original behaviour.
	"""

	def _make_icon(self, label, **kwargs):
		frappe.delete_doc("Desktop Icon", label, force=True, ignore_missing=True)
		doc = frappe.get_doc({"doctype": "Desktop Icon", "label": label, "standard": 0, **kwargs})
		doc.owner = frappe.session.user
		doc.insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Desktop Icon", label, force=True, ignore_missing=True)
		self.addCleanup(self._clear_cache)
		return doc

	def _clear_cache(self):
		from frappe.desk.doctype.desktop_icon.desktop_icon import clear_desktop_icons_cache

		clear_desktop_icons_cache(frappe.session.user)

	def _icons(self, label, items):
		from frappe.desk.doctype.desktop_icon.desktop_icon import get_desktop_icons

		self._clear_cache()
		bootinfo = frappe._dict(workspace_sidebar_item={label.lower(): {"items": items}})
		return [i.name for i in get_desktop_icons(user=frappe.session.user, bootinfo=bootinfo)]

	def test_sidebar_with_only_section_breaks_is_hidden(self):
		label = "Test Dokos Section Break Only"
		self._make_icon(label, icon_type="Link", link_type="Workspace Sidebar")
		self.assertNotIn(
			label,
			self._icons(label, [{"type": "Section Break"}]),
			"@dokos: a Workspace Sidebar exposing only Section Breaks (no permitted link) must "
			"stay hidden; the role refactor reduced the check to bool(items) and surfaced it.",
		)

	def test_sidebar_with_a_real_item_is_shown(self):
		label = "Test Dokos Real Item Sidebar"
		self._make_icon(label, icon_type="Link", link_type="Workspace Sidebar")
		self.assertIn(
			label,
			self._icons(label, [{"type": "Link"}, {"type": "Section Break"}]),
			"a sidebar with at least one real item must still surface its desktop icon.",
		)


class TestDokosWorkspaceCustomizations(FrappeTestCase):
	"""Backend invariants the fork's workspace.js relies on (reconciled vs frappe version-16).

	workspace.js keeps several `// @dokos` deltas over version-16. Two of them are backed by
	server-side contracts that a unit test *can* pin (the JS editor UI itself cannot be exercised
	by a bench test, so its behaviour is guarded by the inline markers):

	- The New Workspace dialog offers a ``Color`` field (fieldname ``color``) instead of upstream's
	  ``indicator_color`` Select. It is persisted onto ``Workspace.color``. If the doctype loses that
	  field the fork dialog silently drops the value. This also confirms the now-removed
	  ``indicator_colors`` JS array had no doctype backing (there is no ``indicator_color`` field).
	- get_pages()/reload() fetch ``frappe.desk.desktop.get_workspace_sidebar_items`` (the Dokos
	  sidebar architecture), not upstream ``get_workspaces``. The endpoint must exist and stay
	  whitelisted or the workspace view cannot reload after save.
	"""

	def test_workspace_has_color_field_not_indicator_color(self):
		meta = frappe.get_meta("Workspace")
		self.assertTrue(
			meta.has_field("color"),
			"@dokos: Workspace needs a `color` field to back the fork's Color picker in the New "
			"Workspace dialog (workspace.js). Upstream version-16 uses an indicator_color Select.",
		)
		self.assertFalse(
			meta.has_field("indicator_color"),
			"Workspace should not carry upstream's `indicator_color` field — the fork replaced it "
			"with `color`, and the dead indicator_colors JS array was removed accordingly.",
		)

	def test_sidebar_items_endpoint_exists_and_is_whitelisted(self):
		from frappe.desk.desktop import get_workspace_sidebar_items

		self.assertIn(
			get_workspace_sidebar_items,
			frappe.whitelisted,
			"@dokos: workspace.js get_pages()/reload() xcall get_workspace_sidebar_items; it must "
			"stay whitelisted (the fork's sidebar architecture, not upstream get_workspaces).",
		)


class TestDokosSafeDocMeta(FrappeTestCase):
	"""@dokos: Meta reaching the sandbox is always dehydrated through DehydratedMeta.

	The fork never hands a live ``Meta`` object to server scripts / jinja: ``safer_get_meta()``
	returns ``DehydratedMeta(meta.as_dict())`` (``# @dokos``), a dict-backed stand-in that
	re-exposes the read-only lookups — ``get_field``, ``has_field``, ``get_options``,
	``get_label`` — so print formats can still legitimately call ``meta.get_field(...)`` over
	plain data.

	The SafeDoc backport (#40860) introduced a *second* route to meta — the ``SafeDoc.meta``
	property, reachable as ``doc.meta`` on everything ``frappe.get_doc()`` returns inside the
	sandbox — and had it return a bare ``meta.as_dict()``. That is a ``frappe._dict`` with no
	field lookups, and ``_dict.__getattr__`` answers None for an unknown key, so
	``doc.meta.get_field("x")`` dies on ``TypeError: 'NoneType' object is not callable`` while
	``frappe.get_meta(dt).get_field("x")`` works: same data, two different contracts.

	This guard fails if either door stops dehydrating through DehydratedMeta.
	"""

	def test_safedoc_meta_supports_field_lookups(self):
		from frappe.utils.safe_exec import DehydratedMeta, SafeDoc

		doc = SafeDoc({"doctype": "User", "name": "Administrator"})

		self.assertIsInstance(
			doc.meta,
			DehydratedMeta,
			"@dokos: SafeDoc.meta must dehydrate through DehydratedMeta, like safer_get_meta() "
			"does — a bare meta.as_dict() has no get_field()/get_label() for print formats.",
		)

		df = doc.meta.get_field("email")
		self.assertTrue(
			df and df.get("fieldname") == "email",
			"@dokos: doc.meta.get_field(...) must keep working inside the sandbox.",
		)

	def test_safer_get_meta_still_dehydrates(self):
		from frappe.utils.safe_exec import DehydratedMeta, safer_get_meta

		meta = safer_get_meta("User")
		self.assertIsInstance(
			meta,
			DehydratedMeta,
			"@dokos: frappe.get_meta() in the sandbox must return a DehydratedMeta, never a live "
			"Meta object (origin: the dehydration of the safe namespace).",
		)
		self.assertEqual(meta.get_field("email").get("fieldname"), "email")


class TestDokosFollowDocumentThrow(FrappeTestCase):
	"""@dokos: follow_document() accepts `throw` and toasts instead of failing silently.

	Origin 19aa682a72 ("Don't throw a message when follow document is triggered server side"):
	the fork added a `throw` flag so the *desk Follow button* can tell the user why following
	did not happen (toast), while the server-side auto-follow callers (insert / like / share /
	comment) stay silent. `frappe/public/js/frappe/form/sidebar/document_follow.js` sends
	`throw: true, // @dokos`.

	The auto-assignment backport #40765 refactored `follow_document` into
	`follow_document` + `_follow_document(..., ignore_permissions=...)` and dropped `throw`
	from BOTH signatures — while leaving all four `if throw:` guards in the body. `throw` is
	then an undefined name, so every early-return path raises
	`NameError: name 'throw' is not defined`: blocklisted doctypes, doctypes with
	`track_changes: 0` (~45% of them), Administrator, and users with notifications off. That
	fires on document insert, like, share, comment and on assignment itself — a 500, not a
	silent degradation. The MR's own test only covered a track_changes doctype with a
	notify-enabled non-admin assignee, so all four branches short-circuited and CI stayed green.

	These tests call the four early-return paths with throw=True: each must return False
	(and toast), never raise.
	"""

	def test_signature_accepts_throw(self):
		import inspect

		from frappe.desk.form.document_follow import _follow_document, follow_document

		self.assertIn(
			"throw",
			inspect.signature(follow_document).parameters,
			"@dokos: follow_document() lost its `throw` parameter (origin 19aa682a72) — the "
			"body still reads `throw`, so every early-return path is a NameError.",
		)
		self.assertIn(
			"throw",
			inspect.signature(_follow_document).parameters,
			"@dokos: _follow_document() lost its `throw` parameter — follow_document() forwards "
			"it, and the body's four `if throw:` guards read it.",
		)

	def test_blocklisted_doctype_toasts_instead_of_raising(self):
		from frappe.desk.form.document_follow import follow_document

		self.assertFalse(
			follow_document("ToDo", "does-not-matter", frappe.session.user, throw=True),
			"@dokos: following a blocklisted doctype must return False (and toast), not raise.",
		)

	def test_untracked_doctype_toasts_instead_of_raising(self):
		"""`track_changes: 0` is the widest path — roughly half of all doctypes."""
		from frappe.desk.form.document_follow import follow_document

		self.assertFalse(
			frappe.get_meta("Address Template").track_changes,
			"test fixture assumption broken: Address Template is expected to be untracked",
		)
		self.assertFalse(
			follow_document("Address Template", "does-not-matter", frappe.session.user, throw=True),
			"@dokos: following an untracked doctype must return False (and toast), not raise "
			"NameError. This path runs on every insert/like/share/comment of such a doctype.",
		)

	def test_administrator_toasts_instead_of_raising(self):
		from frappe.desk.form.document_follow import follow_document

		self.assertFalse(
			follow_document("Event", "does-not-matter", "Administrator", throw=True),
			"@dokos: following as Administrator must return False (and toast), not raise.",
		)

	def test_server_side_callers_stay_silent_by_default(self):
		"""throw defaults to False: the auto-follow callers must not toast at the user."""
		import inspect

		from frappe.desk.form.document_follow import follow_document

		self.assertIs(
			inspect.signature(follow_document).parameters["throw"].default,
			False,
			"@dokos: `throw` must default to False so server-side auto-follow (insert/like/"
			"share/comment) stays silent — that is the whole point of origin 19aa682a72.",
		)


class TestDokosFollowDocumentIgnorePermissions(FrappeTestCase):
	"""@dokos: creating the Document Follow row always bypasses permissions (origin dodock!9146).

	`Document Follow` grants create only to System Manager and Desk User, so a Website User
	holds none. The fork therefore inserts the follow row with `ignore_permissions=True`
	unconditionally (`doc.flags.ignore_permissions = True  # @dokos`) — the readability of the
	*followed* document is already checked just above, so the row itself is pure bookkeeping.

	The auto-assignment backport #40765 split the function into `follow_document` +
	`_follow_document(..., ignore_permissions=...)` and rewrote the insert as
	`doc.save(ignore_permissions=ignore_permissions)`, with the whitelisted `follow_document`
	passing `ignore_permissions=False`. Upstream only ever bypasses on the *assignment* path;
	the fork bypasses on all of them. So every non-assignment auto-follow path a Website User
	can reach — document insert (`model/document.py`), like (`desk/like.py`), comment
	(`desk/form/utils.py`) and share (`share.py`), each gated on their `follow_*` user setting
	— would raise PermissionError and abort the whole operation, not just the follow.

	The MR's own test only exercised the assign path with `ignore_permissions=True`, which
	bypasses regardless, so it stayed green. This one drives the path that actually broke.
	"""

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_website_user_can_follow_a_readable_document(self):
		from frappe.desk.form.document_follow import follow_document

		web_user = "dokos_follow_guard@example.com"
		if frappe.db.exists("User", web_user):
			frappe.delete_doc("User", web_user, force=True, ignore_permissions=True)

		user = frappe.new_doc("User")
		user.update(
			{
				"email": web_user,
				"first_name": "Dokos Follow Guard",
				"user_type": "Website User",
				"send_welcome_email": 0,
				"document_follow_notify": 1,
			}
		)
		user.insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "User", web_user, force=True, ignore_permissions=True)

		self.assertFalse(
			frappe.permissions.has_permission("Document Follow", "create", user=web_user),
			"test fixture assumption broken: a Website User is expected to hold no create "
			"permission on Document Follow — that is what makes this test discriminating.",
		)

		event = frappe.get_doc(
			{"doctype": "Event", "subject": "dokos follow guard", "starts_on": "2026-01-01 10:00:00"}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Event", event.name, force=True, ignore_permissions=True)

		# the followed document must be readable by the user — that check is upstream's, and stays
		frappe.share.add("Event", event.name, web_user, read=1)

		frappe.set_user(web_user)
		follow = follow_document("Event", event.name, web_user)

		self.assertTrue(
			follow,
			"@dokos: a Website User must be able to follow a document they can read. The insert "
			"of the Document Follow row must stay unconditionally ignore_permissions=True "
			"(origin dodock!9146); gating it on the session user's create permission raises "
			"PermissionError and aborts the insert/like/comment/share that triggered it.",
		)


class TestDokosRequestDataWebForm(FrappeTestCase):
	"""@dokos: the "request-data" Web Form keeps the fork's public routing and wording.

	The form is ``login_required: 0`` — anyone can ask for their data. The fork therefore
	sends them back to the website root on success; upstream's ``success_url`` of ``/desk``
	drops an anonymous requester onto the login-gated desk. The fork also keeps the explicit
	title "Personal Data Download Request" (upstream shortened it to "Request Data") and the
	"Send" button label.

	Upstream has carried ``/desk`` + "Request Data" for years, so *any* port that re-serializes
	this fixture drags them in. The "keep response agnostic" port (#40815) did: its cherry-pick
	replaced the whole file with upstream's, preserving only ``button_label``.

	Web Form / DocType JSON fixtures carry no ``@dokos`` marker, so a marker grep cannot see
	this — hence the explicit assertions. ``success_message`` is asserted to *stay* agnostic,
	so this guard can never be satisfied by reverting the port itself.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		path = Path(frappe.get_app_path("frappe")) / "website/web_form/request_data/request_data.json"
		cls.web_form = json.loads(path.read_text(encoding="utf-8"))

	def test_success_url_stays_on_the_website(self):
		self.assertEqual(
			self.web_form.get("login_required"),
			0,
			"request-data is a public form — the routing assertion below depends on it.",
		)
		self.assertEqual(
			self.web_form.get("success_url"),
			"/",
			"@dokos: request-data must route back to the website root on success. Upstream's "
			'"/desk" sends an anonymous requester to the login-gated desk.',
		)

	def test_title_and_button_label_are_the_fork_wording(self):
		self.assertEqual(
			self.web_form.get("title"),
			"Personal Data Download Request",
			'@dokos: the fork keeps the explicit title (upstream shortened it to "Request Data").',
		)
		self.assertEqual(
			self.web_form.get("button_label"),
			"Send",
			'@dokos: the fork keeps the "Send" button label (upstream: "Request Data").',
		)

	def test_success_message_stays_agnostic(self):
		"""The point of #40815 — the fork must not leak whether the email is registered."""
		self.assertEqual(
			self.web_form.get("success_message"),
			"If this email is registered with us, a download link will be sent to it.",
			"The success message must not reveal whether the address is a known user "
			"(port #40815). Restoring the fork's routing must not revert this.",
		)


class TestDokosDeferredDocTypeExport(FrappeTestCase):
	"""@dokos: DocType.on_update defers its developer-mode file writes to after_response.

	Origin 2bd8ddcfea ("fix: defer DocType exports until after save response"): the four
	exporters (``export_doc``, ``make_controller_template``, ``set_base_class_for_controller``,
	``export_types_to_controller``) are wrapped in a closure handed to
	``request.after_response`` when one is available, so the client can sync the saved doc
	before the files land on disk. Only the no-request path (bench, migrate, tests) exports
	inline.

	The module-change warning port (#40536) was written against the *older* upstream block,
	which called the four exporters inline, and its cherry-pick brought that block back
	wholesale — silently reverting the deferral for every DocType save in developer mode.

	``warn_on_module_change()`` must sit *before* the closure, not inside it: it emits a
	``frappe.msgprint(..., alert=True)``, and messages queued after the response has been
	built never reach the client.
	"""

	def _on_update_source(self):
		from frappe.core.doctype.doctype.doctype import DocType

		return inspect.getsource(DocType.on_update)

	def test_export_is_deferred_to_after_response(self):
		source = self._on_update_source()

		self.assertIn(
			"def export_doctype_files():",
			source,
			"@dokos: the DocType exporters must stay wrapped in a closure so they can be "
			"deferred (origin 2bd8ddcfea) — an inline call block means an upstream port "
			"clobbered the deferral.",
		)
		self.assertIn(
			"request.after_response.add(export_doctype_files)",
			source,
			"@dokos: DocType file writes must be handed to request.after_response, so the "
			"client can sync the saved doc before the files are written.",
		)

	def test_module_change_warning_is_not_deferred(self):
		source = self._on_update_source()

		self.assertEqual(
			source.count("self.warn_on_module_change()"),
			1,
			"warn_on_module_change() must be called exactly once in on_update.",
		)
		self.assertLess(
			source.index("self.warn_on_module_change()"),
			source.index("def export_doctype_files():"),
			"@dokos: warn_on_module_change() must run *before* the deferred export closure. "
			"Inside it, its msgprint(alert=True) is queued after the response is built and "
			"the user never sees the leftover-files warning.",
		)


class TestDokosJobLanguageResolution(FrappeTestCase):
	"""@dokos: a deliberate language override outranks a background job's lazy user-language resolution.

	The job-language port (#40777) makes the *first* ``_()`` call of a background job resolve the
	job user's language and write it to ``frappe.local.lang``. That first call can happen anywhere
	— including inside code that has deliberately switched the language for someone else:

	* ``print_language(...)`` — how ``frappe.attach_print`` renders a PDF in the party's language.
	  The Email Queue builds attachments in the worker, so an invoice addressed to a German
	  customer was silently rendered in the *job user's* language instead.
	* ``frappe.set_user_lang(recipient)`` — ``send_event_digest()`` switches to each recipient's
	  language before rendering their digest; the first recipient got the scheduler's language.

	Both overrides now suppress the lazy resolution while in force and re-arm it on exit, so the
	port's behaviour still applies to translations *outside* an override. This guard fails if a
	future refactor lets the job resolution overwrite an override again.
	"""

	def _in_a_job(self, user="job.user@example.com"):
		"""Put a background-job context on frappe.local, exactly like execute_job() does."""
		frappe.local.job = frappe._dict(user=user)
		self.addCleanup(self._clear_job)

	def _clear_job(self):
		if hasattr(frappe.local, "job"):
			delattr(frappe.local, "job")

	def _user_languages(self, languages: dict[str, str]):
		"""Pin User.language for the given users, so the resolution is deterministic."""
		real_get_cached_value = frappe.get_cached_value

		def fake(doctype, name, fieldname=None, *args, **kwargs):
			if doctype == "User" and fieldname == "language":
				return languages.get(name)
			return real_get_cached_value(doctype, name, fieldname, *args, **kwargs)

		patcher = patch("frappe.get_cached_value", side_effect=fake)
		patcher.start()
		self.addCleanup(patcher.stop)

	def _pin_lang(self, lang):
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.local.lang = lang

	def test_print_language_survives_the_first_translation_of_a_job(self):
		self._user_languages({"job.user@example.com": "de"})
		self._pin_lang("en")
		self._in_a_job()

		with print_language("fr"):
			frappe._("Home")  # first _() of the job — lands inside the override

			self.assertEqual(
				frappe.local.lang,
				"fr",
				"@dokos: print_language() owns frappe.local.lang for the whole block. The job's "
				"lazy user-language resolution must not overwrite it — the Email Queue worker "
				"renders attachments here, so the party's document would print in the job user's "
				"language.",
			)

	def test_job_language_resolution_is_rearmed_after_print_language(self):
		"""The suppression is scoped to the override — the port's own behaviour must still apply."""
		self._user_languages({"job.user@example.com": "de"})
		self._pin_lang("en")
		self._in_a_job()

		with print_language("fr"):
			frappe._("Home")

		self.assertEqual(frappe.local.lang, "en", "print_language() must restore the previous lang.")

		frappe._("Home")  # first _() *outside* an override — resolution applies again
		self.assertEqual(
			frappe.local.lang,
			"de",
			"The job user's language must still be resolved once the override is over (#40777).",
		)

	def test_explicit_set_user_lang_survives_the_first_translation_of_a_job(self):
		self._user_languages({"job.user@example.com": "de", "recipient@example.com": "fr"})
		self._pin_lang("en")
		self._in_a_job()

		# The send_event_digest() pattern: switch to the recipient's language, then render.
		frappe.set_user_lang("recipient@example.com")
		self.assertEqual(frappe.local.lang, "fr")

		frappe._("Home")  # first _() of the job
		self.assertEqual(
			frappe.local.lang,
			"fr",
			"@dokos: an explicit set_user_lang() decides the language for the rest of the job — "
			"the job's lazy resolution must not reset it to the job user's language.",
		)

	def test_inline_job_does_not_leak_its_context_into_the_caller(self):
		"""is_async=False runs in the caller's frappe.local and never reaches frappe.destroy()."""
		from frappe.utils.background_jobs import execute_job

		self.addCleanup(self._clear_job)
		execute_job(frappe.local.site, _noop_job, None, "test_dokos_inline_job", {}, is_async=False)

		self.assertFalse(
			getattr(frappe.local, "job", None),
			"@dokos: an inline job must drop frappe.local.job — left behind, it keeps resolving "
			"the job user's language into the caller's request on every later _() call.",
		)


class TestDokosCardButtonColorToken(FrappeTestCase):
	"""@dokos: the card button colour must reference a token the fork's palette defines.

	dodock's ``--ink-blue-*`` palette (espresso/_colors.scss) stops at ``--ink-blue-3`` —
	upstream frappe ships a wider blue ramp. The "rename sidebar to card" port (upstream
	#40954, commit 5ea5b81ea2) renamed ``sidebar_card.scss`` -> ``card.scss`` and, in the
	process, set ``--frappe-card-button-color`` to ``var(--ink-blue-6)``. ``--ink-blue-6`` is
	undefined in the fork, so the CSS variable resolves to nothing and the card button loses
	its blue text/icon colour — a silent behavioural drift (SCSS carries no @dokos marker of
	its own; the divergence is the palette). The pre-port fork value ``--ink-blue-3`` is
	restored, re-tagged with a ``// @dokos`` why-comment. This guard fails if any
	``--ink-blue-*`` token referenced in card.scss is not actually defined in the palette.
	"""

	@property
	def _scss_dir(self) -> Path:
		return Path(frappe.get_app_path("frappe")) / "public/scss"

	def test_card_button_ink_blue_token_is_defined(self):
		card = (self._scss_dir / "desk/card.scss").read_text(encoding="utf-8")

		referenced = set(re.findall(r"var\(\s*(--ink-blue-\d+)\s*\)", card))
		self.assertTrue(
			referenced,
			"card.scss should reference an --ink-blue-* token for the button colour "
			"(--frappe-card-button-color).",
		)

		# Every --ink-blue-N definition anywhere in the fork's SCSS palette.
		defined = set()
		for scss in self._scss_dir.rglob("*.scss"):
			defined.update(re.findall(r"(--ink-blue-\d+)\s*:", scss.read_text(encoding="utf-8")))

		undefined = referenced - defined
		self.assertEqual(
			undefined,
			set(),
			f"@dokos: card.scss references {sorted(undefined)}, undefined in dodock's ink-blue "
			"palette (which stops at --ink-blue-3). Upstream #40954 set the card button colour to "
			"--ink-blue-6; on the fork that resolves to nothing and drops the button's blue colour. "
			"Keep --frappe-card-button-color at a defined token (--ink-blue-3).",
		)

	def test_card_button_color_carries_dokos_marker(self):
		card = (self._scss_dir / "desk/card.scss").read_text(encoding="utf-8")
		button_color_lines = [line for line in card.splitlines() if "--frappe-card-button-color" in line]
		self.assertTrue(button_color_lines, "card.scss must declare --frappe-card-button-color.")
		self.assertTrue(
			any("@dokos" in line for line in button_color_lines),
			"@dokos: the --frappe-card-button-color declaration must keep its `// @dokos` marker so "
			"the next port does not silently re-adopt upstream's undefined --ink-blue-6.",
		)


class TestDokosPatchesTxtIsResolvable(FrappeTestCase):
	"""@dokos: every entry in frappe/patches.txt must resolve on *this* branch.

	patches.txt carries no ``@dokos`` marker, so it is clobbered exactly like DocType JSON:
	a port or backport written against another branch pastes that branch's whole patch list
	in, and the surplus entries name modules this branch does not ship. Nothing catches it
	until ``bench migrate`` aborts with ModuleNotFoundError on a customer site — and it
	aborts *before* running the patch the change actually needed.

	Origin: the v5-fix backport of the contact email-normalisation fix (dokos/dodock!10262)
	added 13 v5-dev entries alongside ``trim_contact_email_ids``; 12 of them
	(rename_print_format_builder_beta_route, sync_installed_apps_to_site_config, the four
	backfill_notification_* / backfill_list_layout_* patches, frappe.db.create_sequence_table,
	migrate_workspace_sidebar_to_workspace, populate_workspace_sidebar_from_shortcuts,
	workspace.patches.set_standard_flag, clear_if_owner_above_permlevel_zero,
	migrate_classic_print_formats, rename_lucide_workspace_icons) do not exist here.

	This guard resolves each entry the way ``execute_patch()`` does — module entries via
	``frappe.get_attr("<module>.execute")``, ``execute:`` entries by static analysis of the
	frappe attribute chains and imports they reference — without running any of them.
	"""

	@staticmethod
	def _patch_entries() -> list[str]:
		from frappe.modules.patch_handler import get_patches_from_app

		return [p for p in get_patches_from_app("frappe") if p and not p.startswith("finally:")]

	def test_patch_entries_are_non_empty(self):
		self.assertTrue(self._patch_entries(), "frappe/patches.txt should list patches.")

	def test_module_patches_expose_an_execute_callable(self):
		unresolvable = []

		for entry in self._patch_entries():
			if entry.startswith("execute:"):
				continue

			target = f"{entry.split(maxsplit=1)[0]}.execute"
			try:
				if not callable(frappe.get_attr(target)):
					unresolvable.append(f"{entry} ({target} is not callable)")
			except Exception as e:
				unresolvable.append(f"{entry} ({type(e).__name__}: {e})")

		self.assertEqual(
			unresolvable,
			[],
			"@dokos: these frappe/patches.txt entries do not resolve on this branch, so "
			"`bench migrate` aborts before reaching any later patch. They were most likely "
			f"pasted in from another branch's patches.txt: {unresolvable}",
		)

	def test_inline_execute_patches_reference_existing_attributes(self):
		import ast
		import importlib

		def resolve(parts: list[str]):
			"""Resolve `frappe.<parts>`, importing submodules that are not yet loaded.

			`bench migrate` imports much of frappe before running patches, so an entry like
			`frappe.permissions.reset_perms(...)` works there even though `frappe.permissions`
			is not an attribute of a freshly imported `frappe`.
			"""
			obj = frappe
			for i, part in enumerate(parts):
				try:
					obj = getattr(obj, part)
				except AttributeError:
					# maybe it is an unimported submodule rather than a missing symbol
					obj = importlib.import_module(".".join(["frappe", *parts[: i + 1]]))
			return obj

		unresolvable = []

		for entry in self._patch_entries():
			if not entry.startswith("execute:"):
				continue

			code = entry.split("execute:", 1)[1]
			try:
				tree = ast.parse(code)
			except SyntaxError as e:
				unresolvable.append(f"{entry} (SyntaxError: {e})")
				continue

			for node in ast.walk(tree):
				# `from frappe.x.y import z`
				if isinstance(node, ast.ImportFrom) and node.module:
					try:
						module = importlib.import_module(node.module)
						for alias in node.names:
							getattr(module, alias.name)
					except Exception as e:
						unresolvable.append(f"{entry} ({type(e).__name__}: {e})")
					continue

				# `frappe.a.b(...)` — resolve the attribute chain rooted at `frappe`
				if not isinstance(node, ast.Attribute):
					continue

				parts = []
				current = node
				while isinstance(current, ast.Attribute):
					parts.append(current.attr)
					current = current.value
				if not (isinstance(current, ast.Name) and current.id == "frappe"):
					continue

				parts.reverse()
				try:
					resolve(parts)
				except (AttributeError, ImportError) as e:
					unresolvable.append(f"{entry} ({type(e).__name__}: {e})")

		self.assertEqual(
			unresolvable,
			[],
			"@dokos: these inline `execute:` entries in frappe/patches.txt reference symbols "
			"that do not exist on this branch, so `bench migrate` crashes on them: "
			f"{unresolvable}",
		)


class TestDokosContactEmailGroupBinding(FrappeTestCase):
	"""@dokos: the Contact <-> Email Group binding, and the address normalisation it needs.

	`get_email_groups_for_contact` / `add_to_email_group` / `remove_from_email_group` and the
	`EmailGroupsTable` / `EmailGroupCard` classes in contact.js are fork-only (origin
	dokos/dodock!9146) — upstream frappe has no Email Groups card on the Contact form, so an
	upstream port of contact.py or contact.js drops them wholesale with nothing to notice.

	The behaviour they depend on is address normalisation: the three endpoints compare
	`Contact Email.email_id` against `Email Group Member.email` verbatim, and MariaDB ignores
	trailing spaces but not leading ones. `set_primary_email()` used to carry the fork's
	`.strip()` on the *parent* field only; `normalize_email_ids()` now trims every child row
	in `validate()` *before* `set_primary_email()` runs, which is what lets that `.strip()`
	go away without a behaviour change. A refactor that reorders those two calls, or drops
	`normalize_email_ids()` as "redundant", silently breaks every one of those lookups again.
	"""

	def test_contact_module_keeps_the_email_group_endpoints(self):
		from frappe.contacts.doctype.contact import contact as contact_module

		for name in (
			"get_contact_email_ids",
			"match_contact_email",
			"get_email_groups_for_contact",
			"add_to_email_group",
			"remove_from_email_group",
		):
			self.assertTrue(
				callable(getattr(contact_module, name, None)),
				f"@dokos: contact.{name}() is a fork addition (dokos/dodock!9146) backing the "
				"Email Groups card on the Contact form. contact.js calls it by name over "
				"frappe.call — dropping it breaks the card at runtime, not at import.",
			)

	def test_contact_js_keeps_the_email_groups_card(self):
		contact_js = Path(frappe.get_app_path("frappe")) / "contacts/doctype/contact/contact.js"
		source = contact_js.read_text(encoding="utf-8")

		for symbol in ("class EmailGroupsTable", "class EmailGroupCard"):
			self.assertIn(
				symbol,
				source,
				f"@dokos: {symbol} is fork-only (dokos/dodock!9146) and carries no upstream "
				"equivalent; a verbatim upstream contact.js drops the Email Groups card.",
			)

	def test_normalize_email_ids_runs_before_set_primary_email(self):
		"""The ordering is the contract — `set_primary_email` no longer strips on its own."""
		source = inspect.getsource(frappe.get_doc({"doctype": "Contact"}).__class__.validate)

		self.assertLess(
			source.index("self.normalize_email_ids()"),
			source.index("self.set_primary_email()"),
			"@dokos: Contact.validate() must call normalize_email_ids() before "
			"set_primary_email(). set_primary_email() copies the primary child row verbatim "
			"into Contact.email_id, so an untrimmed child row propagates the whitespace up.",
		)

	def test_untrimmed_email_still_resolves_to_its_group_memberships(self):
		from frappe.contacts.doctype.contact.contact import (
			get_email_groups_for_contact,
			match_contact_email,
		)

		email = "guarded.member@example.com"
		contact = frappe.get_doc({"doctype": "Contact", "first_name": "Guarded Member", "status": "Open"})
		contact.append("email_ids", {"email_id": f"  {email}  ", "is_primary": 1})
		contact.flags.ignore_permissions = True
		contact.insert()

		self.assertEqual(
			contact.email_ids[0].email_id,
			email,
			"@dokos: normalize_email_ids() must trim every Contact Email row on save.",
		)
		self.assertEqual(contact.email_id, email)

		group = frappe.get_doc({"doctype": "Email Group", "title": "Guarded Membership"}).insert()
		frappe.get_doc({"doctype": "Email Group Member", "email_group": group.name, "email": email}).insert(
			ignore_permissions=True
		)

		# a legacy row the patch has not reached yet must still resolve
		frappe.db.set_value("Contact Email", contact.email_ids[0].name, "email_id", f" {email}")

		self.assertEqual(
			match_contact_email(contact.name, email.upper()),
			email,
			"@dokos: match_contact_email() must match on trimmed, case-insensitive addresses "
			"so legacy untrimmed rows keep resolving.",
		)
		self.assertEqual(
			[m.email_group for m in get_email_groups_for_contact(contact.name)],
			[group.name],
			"@dokos: an untrimmed Contact Email row must not hide the group membership — "
			"MariaDB ignores trailing spaces but not leading ones.",
		)

	def test_add_to_email_group_matches_on_the_trimmed_address(self):
		from frappe.contacts.doctype.contact.contact import add_to_email_group

		email = "guarded.untrimmed@example.com"
		contact = frappe.get_doc({"doctype": "Contact", "first_name": "Guarded Untrimmed", "status": "Open"})
		contact.append("email_ids", {"email_id": email, "is_primary": 1})
		contact.flags.ignore_permissions = True
		contact.insert()

		group = frappe.get_doc({"doctype": "Email Group", "title": "Guarded Untrimmed"}).insert()
		add_to_email_group(contact.name, group.name, f"  {email} ")

		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": group.name, "email": email}),
			"@dokos: add_to_email_group() must accept an untrimmed address — the Select in "
			"contact.js is populated from Contact Email rows that may still be untrimmed.",
		)

		with self.assertRaises(
			frappe.ValidationError,
			msg="@dokos: add_to_email_group() must still reject an address the contact does not "
			"own — trimming must not weaken that ownership check into a no-op.",
		):
			add_to_email_group(contact.name, group.name, "someone.else@example.com")

	def test_add_subscribers_reports_the_already_subscribed_count(self):
		from frappe.email.doctype.email_group.email_group import add_subscribers

		group = frappe.get_doc({"doctype": "Email Group", "title": "Guarded Duplicate"}).insert()
		email = "guarded.duplicate@example.com"

		add_subscribers(group.name, [email])
		frappe.clear_messages()
		add_subscribers(group.name, [email])

		messages = " ".join(msg.get("message", "") for msg in frappe.get_message_log())
		self.assertIn(
			"already subscribed",
			messages,
			"@dokos: add_subscribers() must report the already-subscribed count. Upstream "
			'swallows it in a bare `else: pass` and always prints "0 subscribers added", '
			"which is what users saw when re-adding a contact from the Email Groups card.",
		)


class TestDokosAdministrationSurfaceRoles(FrappeTestCase):
	"""The Administration icon and the Core admin workspaces stay System-Manager-only.

	On this line the Desktop Icon's own `roles` table is the *only* thing gating that surface:

	* the App branch of get_desktop_icons() resolves through the `add_to_apps_screen` hook to
	  `frappe.utils.desk.check_app_permission`, whose entire body is `return True`;
	* boot.py sets `bootinfo.desktop_icons` unconditionally — there is no `desktop_page`
	  switch here, so the icon grid always renders;
	* Workspace.is_permitted() returns True outright when a workspace's `roles` table is empty.

	With `roles: []` every desk user therefore reached the Administration tile, its nine child
	icons and `/desk/build` behind them — DocType, Custom Field, Customize Form, Server Script,
	Package Import, System Console, Data Import, Bulk Update.

	The `Data` icon carried a second bug: it was restricted to `Accounts User`, gating a Core
	data-tools surface on an ERPNext accounting role.

	Non-lockout is part of the contract, so it is asserted rather than assumed: Workspace
	Manager keeps Build through the get_workspaces() `has_access` bypass, and `My Workspaces`
	stays a top-level icon so a plain desk user keeps their own navigation.
	"""

	PLAIN_USER = "dokos-guard-plain-desk@example.com"
	WSM_USER = "dokos-guard-workspace-manager@example.com"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Self-healing: these rows are committed outside the per-test transaction, so a previous
		# run's leftovers must be reconciled rather than re-inserted (that would throw).
		cls._ensure_user(cls.PLAIN_USER, [])
		cls._ensure_user(cls.WSM_USER, ["Workspace Manager"])
		frappe.db.commit()

	@staticmethod
	def _ensure_user(email, roles):
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
		else:
			user = frappe.new_doc("User")
			user.email = email
			user.first_name = email.split("@")[0]
		user.user_type = "System User"
		user.enabled = 1
		user.set("roles", [])
		for role in roles:
			user.append("roles", {"role": role})
		user.save(ignore_permissions=True)

	@staticmethod
	def _fixture(relative_path):
		import json
		import os

		return json.load(open(os.path.join(frappe.get_app_path("frappe"), relative_path)))

	def _roles_of(self, fixture):
		return {row["role"] for row in fixture.get("roles", [])}

	def test_administration_icon_declares_system_manager(self):
		self.assertIn(
			"System Manager",
			self._roles_of(self._fixture("desktop_icon/administration.json")),
			"@dokos: the Administration Desktop Icon's `roles` table is the only gate on this "
			"line — frappe.utils.desk.check_app_permission is `return True` and the icon grid "
			"always renders. An empty table publishes the whole admin surface to every desk user.",
		)

	def test_data_icon_is_not_gated_on_an_accounting_role(self):
		roles = self._roles_of(self._fixture("desktop_icon/data.json"))
		self.assertIn(
			"System Manager",
			roles,
			"@dokos: the Data icon fronts Data Import/Export, Bulk Update and Deleted Document — "
			"a System Manager surface.",
		)
		self.assertNotIn(
			"Accounts User",
			roles,
			"@dokos: `Accounts User` is an ERPNext accounting role and has no business gating a "
			"Core data-tools workspace; it also silently hid the icon from System Managers.",
		)

	def test_core_admin_workspaces_declare_system_manager(self):
		for name in ("build", "users"):
			with self.subTest(workspace=name):
				fixture = self._fixture(f"core/workspace/{name}/{name}.json")
				self.assertIn(
					"System Manager",
					self._roles_of(fixture),
					f"@dokos: the {fixture['label']} workspace must declare System Manager. An "
					"empty `roles` table is NOT 'unset' — Workspace.is_permitted() returns True "
					"outright on this line, so it opens the surface to every desk user.",
				)

	def _guard_icon(self, label, **kwargs):
		"""A non-standard App icon owned by Administrator, so any session user can load it."""
		frappe.delete_doc("Desktop Icon", label, force=True, ignore_missing=True)
		doc = frappe.get_doc({"doctype": "Desktop Icon", "label": label, "standard": 0, **kwargs})
		doc.owner = "Administrator"
		doc.insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Desktop Icon", label, force=True, ignore_missing=True)
		return doc

	def _icon_labels_for(self, user):
		from frappe.desk.doctype.desktop_icon.desktop_icon import (
			clear_desktop_icons_cache,
			get_desktop_icons,
		)

		frappe.set_user(user)
		try:
			clear_desktop_icons_cache(user)
			bootinfo = frappe._dict(workspace_sidebar_item={})
			return {icon.label for icon in get_desktop_icons(user=user, bootinfo=bootinfo)}
		finally:
			clear_desktop_icons_cache(user)
			frappe.set_user("Administrator")

	def test_role_restricted_app_icon_is_hidden_from_a_plain_desk_user(self):
		# app="frappe" so check_app_permission() resolves and returns True for both users --
		# the `roles` table is then the only discriminator, which is exactly the gate at issue.
		label = "ZZ Dokos Guard Administration"
		self._guard_icon(
			label,
			icon_type="App",
			link_type="External",
			link="/desk/build",
			app="frappe",
			roles=[{"role": "System Manager"}],
		)

		self.assertNotIn(
			label,
			self._icon_labels_for(self.PLAIN_USER),
			"@dokos: an App icon restricted to System Manager must not reach a user holding only "
			"the automatic Desk User role. If this passes with the roles table ignored, the "
			"Administration tile is open to everyone.",
		)
		self.assertIn(
			label,
			self._icon_labels_for("Administrator"),
			"the gate must stay a gate, not a blanket deny.",
		)

	def test_workspace_manager_is_not_locked_out(self):
		"""Non-lockout: `Workspace Manager` bypasses is_permitted() in get_workspace_sidebar_items()."""
		from frappe.desk.desktop import get_workspace_sidebar_items

		frappe.set_user(self.WSM_USER)
		try:
			result = get_workspace_sidebar_items()
		finally:
			frappe.set_user("Administrator")

		self.assertTrue(
			result["has_access"],
			"@dokos: Workspace Manager must keep the get_workspace_sidebar_items() has_access bypass.",
		)
		self.assertIn(
			"Build",
			{page["name"] for page in result["pages"]},
			"@dokos: restricting Build to System Manager must not lock out Workspace Manager — "
			"get_workspace_sidebar_items() short-circuits is_permitted() for that role by design.",
		)

	def test_my_workspaces_icon_stays_available_to_everyone(self):
		"""Plain users lose the admin children, not their own workspace navigation."""
		fixture = self._fixture("desktop_icon/my_workspaces.json")
		self.assertEqual(
			self._roles_of(fixture),
			set(),
			"@dokos: My Workspaces must stay unrestricted — it is the top-level icon that keeps a "
			"plain desk user's navigation alive once the Administration parent is gated.",
		)
		self.assertFalse(
			fixture.get("parent_icon"),
			"@dokos: My Workspaces must stay top-level; parenting it under Administration would "
			"prune it for every non-System-Manager.",
		)


class TestDokosGoogleCalendarSyncGuards(FrappeTestCase):
	"""@dokos: a lost Google Calendar deletion is unrecoverable, so both holes must stay shut."""

	def test_sync_token_is_advanced_only_after_the_batch_is_applied(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			sync_events_from_google_calendar,
		)

		source = inspect.getsource(sync_events_from_google_calendar)
		self.assertIn(
			"if pending_sync_token and not failed:",
			source,
			"@dokos: next_sync_token must be persisted only once every event was applied. "
			"Writing it as soon as the last page is fetched (upstream's shape) means a single "
			"swallowed failure loses the delta for good: Google never resends it, so a "
			"deletion tombstone would be dropped and the local document stays alive forever.",
		)
		self.assertIn(
			"frappe.db.savepoint(savepoint)",
			source,
			"@dokos: each event needs its own savepoint; on Postgres a failed statement poisons "
			"the whole transaction, so every later event in the batch would fail too.",
		)


class TestDokosGoogleCalendarReconciliation(FrappeTestCase):
	"""@dokos: the incremental pull can lose a deletion tombstone for good (a single
	swallowed failure, a missed poll while sync_token still advanced); reconciliation is
	the only thing that repairs the resulting orphan.
	"""

	def test_reconciliation_job_is_scheduled(self):
		daily_long = frappe.get_hooks("scheduler_events")["daily_long"]
		self.assertIn(
			"frappe.integrations.doctype.google_calendar.google_calendar.reconcile_deleted_events",
			daily_long,
			"@dokos: without the reconciliation job, an Event whose Google tombstone was lost "
			"stays alive and keeps reminding for ever - nothing else ever re-checks.",
		)

	def test_reconcile_classifies_errors_before_acting(self):
		from frappe.integrations.doctype.google_calendar.google_calendar_sync import (
			GoogleCalendarSyncController,
		)

		source = inspect.getsource(GoogleCalendarSyncController.reconcile)
		self.assertIn(
			'outcome == "gone"',
			source,
			"@dokos: reconcile() must only cancel a document when classify_gcal_error() says "
			"the event is definitively gone (404/410) - treating a rate-limited or transient "
			"error the same way would cancel documents that are still very much alive.",
		)
		self.assertIn(
			'outcome == "backoff"',
			source,
			"@dokos: reconcile() must stop the batch - not raise, not keep charging through - "
			"on a backoff-classified error rather than treating it as fatal or as 'gone'.",
		)
