# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Regression guard for Dokos-specific (``@dokos`` / ``@lne``) customizations in frappe (Dodock).

This module asserts the *behaviour* of fork customizations directly, so a future
upstream port or refactor cannot drop them again without a red test.

Coverage catalog — every identified specificity and where it is guarded.
"HERE" = a test in this module; otherwise the existing test file that exercises it,
or "inline // @dokos in <path>" for JS/Vue/HTML behaviour that has no runtime Python test.

List dashboard
- Native list filters and cards remain accepted by get_list_dashboard_data.            -> test_reportview.py (test_get_list_dashboard_data_accepts_native)

Document controllers
- `import_controller()` skips an `override_doctype_class` path whose class already      -> HERE (TestDokosOverrideFallbackForExtension)
  inherits an `extend_doctype_class` mixin of the DocType, and `_get_extended_class()`
  skips a mixin the base already inherits. Apps (CRM 1.89) add that override as a
  fallback when `frappe.__version__ < 16`, always true on Dodock: the fallback replaced
  Helpdesk's Assignment Rule override and its MRO conflicted with the mixin, so inbound
  emails failed to create HD Tickets.

User / password
- Legacy role desk settings survive metadata sync without overwriting Dock.          -> HERE (TestDokosRoleDeskSettingsMigration)
- update_password() refuses a new password equal to the current one through            -> HERE (TestDokosPasswordReuseCheck)
  frappe.utils.password.is_password_reused (fork backport, dokos/dodock!9146). The
  setup-flow port (PR #47520, dokos/dodock!13125, -Xtheirs) deleted the helper and its
  import while the call in user.update_password stayed: NameError on every change.
- set_first_password() refuses an oversized password with the message that              -> HERE (TestDokosFirstPasswordSizeMessage)
  update_password() uses, which fr.po translates. The PR #47641 port swapped it for
  upstream's "{0} size exceeded the maximum allowed size.", which has no French entry.

File uploader
- Let the dialog manage its loading state so failed uploads remain retryable.          -> inline // @dokos in frappe/public/js/frappe/file_uploader/FileUploader.vue

List view
- Date and Datetime column headers carry a period picker that sets a Timespan     -> inline // @dokos in frappe/public/js/frappe/list/list_view.js
  filter on that column (no upstream counterpart).                                   + playwright/tests/list_view.spec.js

Map view
- Popups are built from the full row in get_popup (get_feature_properties returns   -> inline // @dokos in frappe/public/js/frappe/views/map/map_view.js
  the row, get_popup_content stays disabled); the PR #48334 port of the
  show_title_field_in_link title is applied in get_popup_title instead.

Web form
- accept() uploads an Attach value only when it is a data URL (";base64"),      -> inline # @dokos in frappe/website/doctype/web_form/web_form.py
  so a file URL with "base64" in its name is kept as is.

Studio
- Containers render as semantic elements (CONTAINER_ELEMENTS)                     -> inline // @dokos in studio/frontend/src/runtime/utils/block.ts

Email composer
- get_signature() treats an HTML-only user signature as empty before it falls back    -> inline // @dokos in frappe/public/js/frappe/views/communication.js
  to the Email Account signature.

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
- `execute:frappe.db.set_single_value(...)` patches must name a field that exists      -> HERE (TestDokosPatchesTxtSingleValueFieldsExist)
  on this branch. Resolvability above only proves the Python attribute chain imports;
  the string arguments can still name a DocType field this branch never defined.
  Origin: ft-pr-42287/v5-dev (dokos/dodock!10736) cherry-picked a commit whose conflict
  context dragged in an unrelated sibling patch (Contact Us Settings.send_acknowledgement_email,
  belonging to not-yet-backported PR #38337) that this branch's doctype doesn't have.

DocType layout integrity (field_order — the other marker-less clobber)
- Every field defined by the ported notification doctypes stays reachable in            -> HERE (TestDokosDocTypeFieldOrderIntegrity)
  field_order, with no duplicate and no undefined entry. Pasting upstream's field_order
  over the fork's leaves fork-only field *definitions* behind while removing them from
  the layout: never rendered, never saved, and any `frm.fields_dict.<name>` JS throws.
  Origin: PR #41513 dropped default_calendar from Notification Settings and, on
  Notification, swapped col_break_1 for an undefined section_break_9 while listing
  sender / sender_email / send_system_notification twice.
- Web Form keeps the fork-only `footer_text` (rendered under the form by web_form.html)  -> HERE (TestDokosDocTypeFieldOrderIntegrity)
  in `field_order`. Origin: the Web Form redesign port (PR #45519, dokos/dodock!13056,
  -Xtheirs) replaced `web_form_fields, footer_text` with upstream's form-builder tab.
- Form Builder canvas keeps no grey background (`.form-container`, origin 21e13503ffe). -> inline // @dokos in
                                                                                          frappe/public/js/form_builder/FormBuilder.vue
- Notification Settings keeps `default_calendar` (fed by the @dokos                     -> HERE (TestDokosNotificationSettingsDefaultCalendar)
  get_calendar_options endpoint); the desk bell reads it to choose which calendar
  doctype the Events panel lists — the fork ships several, upstream only "Event".
  Its options come from frappe.views.calendar, not eval()'s completion value.
- Notification.subject stays visible/mandatory for the fork's "External Collaboration   -> HERE (TestDokosNotificationExternalCollaboration)
  Tool" channel, and the Message section keeps its collapsible + document_type/event
  visibility rule (origin b9658f877d). PR #41513 pasted upstream's `['Email', 'Slack']`
  and `doc.channel != 'System Notification'` over both.
  Since PR #43573 (notification_title / notification_message removed), Subject is the
  only headline of a System Notification rule: the subject rule and the Message section
  must both keep showing the "System Notification" channel.
- Notification Log form strips Quill's ql-editor class off dodock-block-editor content  -> HERE (TestDokosNotificationLogBlockEditorStyles)
  -> also inline // @dokos in frappe/desk/doctype/notification_log/notification_log.js

- Every fork patch module under frappe/patches/dokos stays listed, plus the inline      -> HERE (TestDokosPatchesTxtIsResolvable)
  Email Group Member Legacy -> Historical rename. Origin: the automation-engine port
  (PR #43590) dropped the whole `# @dokos` block of patches.txt.
  The MCP port (PR #44449, dokos/dodock!12099, -Xtheirs) dropped it again, together
  with the Contact Us Settings send_acknowledgement_email patch, now also required.
- Every patch module shipped under frappe/patches/v16_0, v17_0 and the studio         -> HERE (TestDokosPatchesTxtIsResolvable)
  `patches/` packages stays listed. Origin: the indexing refresh token port (PR #44854,
  dokos/dodock!13210, -Xtheirs) cut the last 32 entries (Studio, Flow, hashed sessions)
  to append its own patch, the third tail-clobber after #47312 and #44449.

MCP server (opt-in)
- System Settings.enable_mcp defaults to 0 and no patch in frappe/patches.txt turns    -> HERE (TestDokosMcpIsOptIn)
  it on: the /api/v2/mcp endpoint stays off until a System Manager enables it.
  Upstream enables it by default and ships a patch enabling it on existing sites
  (PR #44449, dokos/dodock!12099). JSON cannot carry an inline @dokos marker.

Scheduler
- index_docs_in_queue (every 5 min) and the @dokos retry_failed_webhooks job stay        -> HERE (TestDokosSchedulerJobsKept)
  hooked. Origin: the automation-engine port (PR #43590) overwrote both entries.

Install-time setup
- App installation resolves Dokos aliases and adapts app version checks.               -> HERE (TestDokosInstallerCompatibility)
- after_install() still calls update_domains(): after_migrate only covers upgrading      -> HERE (TestDokosAfterInstallUpdatesDomains)
  sites, so replacing (rather than extending) the call leaves fresh sites with no
  Domain Settings — silently, since nothing raises. Origin: PR #41513.

Error logging (a v5-dev divergence from develop, no marker)
- log_error() without a title still logs it as method "Error". Develop dropped the      -> HERE (TestDokosLogErrorDefaultTitle)
  `title = title or "Error"` line because it derives titles from error fingerprints,
  which v5-dev does not ship. Ports of develop log fixes paste the removal in, and
  untitled Error Logs get method None. Origin: the PR #43104 backport (b227eafb74)
  and again its re-port PR #43648 (dokos/dodock!11551).

Contacts <-> Email Groups (fork-only distribution lists on the Contact form)
- get_email_groups_for_contact / add_to_email_group / remove_from_email_group are       -> HERE (TestDokosContactEmailGroupBinding)
  fork-only (origin dokos/dodock!9146); the "Distribution lists" form-sidebar card
  (email_group_dialog/access.js, dokos/dodock!11375) replaced the old contact.js card,
  and contact.js renders communication preferences. Upstream has none of it,
  so a verbatim upstream port of contact.py or contact.js drops the feature silently.
- Contact communication preferences retain their fields, endpoints and form integration.  -> email_groups.py (TestDokosContactCommunicationPreferences)
- Contact.validate() calls normalize_email_ids() BEFORE set_primary_email().            -> HERE (TestDokosContactEmailGroupBinding)
  The three endpoints compare Contact Email.email_id against Email Group Member.email
  verbatim and MariaDB ignores trailing spaces but not leading ones, so an untrimmed
  child row makes the membership invisible and un-removable. The fork's old `.strip()`
  inside set_primary_email() only covered the parent field; normalize_email_ids() now
  trims every child row, which is what lets that `.strip()` go away. Reordering the two
  calls — or dropping normalize_email_ids() as "redundant" — breaks the lookups again.
- add_subscribers() reports the already-subscribed count separately (upstream swallows   -> HERE (TestDokosContactEmailGroupBinding)
  it in a bare `else: pass` and always prints "0 subscribers added").
- ...and it still counts an address that is ALREADY an active member as "already        -> HERE (TestDokosContactEmailGroupBinding)
  subscribed" (no welcome email) when the Email Group service merely attaches a new
  Manual source to it. The multi-source service (dokos/dodock!11211) reports that case
  as "added", so every migrated (Legacy-sourced) or imported member re-added from the
  Contact card printed "1 subscribers added" and got the welcome email again.
- Contact grants full create/read/write to the automatic Desk User role, and All stays    -> HERE (TestDokosContactPermissions)
  owner-scoped (origin 8dfad0cf07). Upstream instead lists the ERPNext roles (Sales User,
  Purchase User, ...), which Dodock does not ship. contact.json has no @dokos marker, so a
  re-import pastes them back. Upstream tests that use those roles must be adapted: the
  PR #44553 port (dokos/dodock!12077) made a "Sales User" test user for the Data Import
  create-permission tests, and the insert failed with "Could not find Role: Sales User".

Desk UI
- An `add_to_apps_screen` `has_permission` callback gets `app_info` only when its first   -> HERE (TestDokosAppScreenPermissionCallback)
  parameter is named `app_info` or has no default. Insights' check_app_permission(user=None)
  got the dict as `user`, frappe.get_roles raised, and Insights left the apps screen.
- Query report "Save" works with the fork's Tabulator renderer (use_tabulator):     -> inline // @dokos in frappe/public/js/frappe/views/reports/tabulator.js
  TabulatorDataTable exposes getResizedColumnWidths(), as frappe-datatable does.
  The port of PR #46150 (dokos/dodock!13226) read the resized widths from
  this.datatable, so Save Report threw a TypeError on Tabulator reports.
- The Save Report primary_action returns the frappe.call, so the fork dialog keeps   -> inline // @dokos in frappe/public/js/frappe/views/reports/query_report.js
  the button busy (aria-busy) until the save resolves. PR #46150 (-Xtheirs) dropped
  the `return` (fork side came from dokos/dodock!9146).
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
- Email sidebar keeps the `Mailing List` link to the `Email Group` DocType, and the       -> dokos_specificities/desk_ui.py
  form sidebar explains that a linked Contact can be added to a mailing list, naming the      (TestDokosEmailSidebarMailingList)
  current DocType in its tooltip. JSON cannot carry an inline `@dokos` marker.
- DocType / Report documentation links resolve to doc.dokos.io, or are absent, and       -> dokos_specificities/desk_ui.py
  help_links.js registers no help link: upstream's entries point at docs.erpnext.com /         (TestDokosDocumentation-
  frappeframework.com and the fork removed them all (63a04073bf3). ft-pr-44476 (-Xtheirs)      LinksPointAtDokos)
  re-added the whole list because upstream relabelled one entry. Before this, the class was
  never imported here, so it never ran.
- Attach / Attach Image fields: attach_files_to_document creates the File in the          -> dokos_specificities/desk_ui.py
  is_attachments_folder folder with is_private from the URL; upstream hardcodes               (TestDokosAttachFieldFileFolder)
  "Home/Attachments" (absent on dokos). Re-tagged during the LDAP photo port #45793.

Color control swatches (palette + Recent Colors + Custom Colors sections)
- ControlColor.get_swatches() feeds the Picker the Dodock palette plus titled            -> dokos_specificities/desk_ui.py
  "divider:<title>" sections; Picker.set_swatches()/make_collection() render them in          (TestDokosColorPickerSwatchSections)
  .swatch-section. The Espresso restyle port #44140 hard-coded upstream's palette and         + playwright/tests/control_color.spec.js
  dropped set_swatches()/the dividers/the swatch background while the control still           + inline // @dokos in color_picker.js
  called them: a TypeError when opening any Color field.

Link control (`link_filters` with operators + `eval:`) — JS, no runtime Python test
- ControlLink.parse_filters() returns a LIST of [fieldname, operator, value] triples,   -> inline // @dokos in
  NOT a dict, so that operators (!=, in, like, >, …) and `eval:` values survive              public/js/frappe/form/controls/link.js
  (origin 2f5c3d2ca7 "feat: Add eval support for link field filters"; upstream's              + playwright/tests/control_link_filters.spec.js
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
  Guarded by playwright/tests/control_link_filters.spec.js (6 of its 7 assertions fail
  against the un-fixed port).
  The ft-pr-43035 port (upstream #43035, list-format merge) clobbered it again: it called
  Object.keys() on the triples list (-> filters on column "0") and object-spread it in the
  dict branch. Restored merge_link_field_filters(); upstream's intent (a 4-element filter on
  ANOTHER doctype sharing the fieldname is kept) folded into its list branch.

Date control and list filters — JS, no runtime Python test
- ControlDate.parse() is the fork's own (99996b6fec8): it always returns a string,     -> inline // @dokos in
  "" for an empty box, and never calls eval_expression. The PR #47992 port              public/js/frappe/form/controls/date.js
  (dokos/dodock!13443, -Xtheirs) appended upstream's parse() as a second method of        + playwright/tests/list_filter.spec.js
  the class, which silently replaced the fork's ("today"/"now" stopped working).
- Filter.make_field() gives JSON / Code / Markdown Editor / HTML Editor fields a plain    -> inline // @dokos in
  Data box (819f988cacb); set_fieldtype() skips JSON and any given fieldtype. The         public/js/frappe/ui/filters/filter.js
  same port dropped it with the same_field change.

Email receiver
- The incoming email module imports successfully with its fork-only type hints. -> HERE (TestDokosEmailReceiverImport)
- EMail.make encodes the Subject with email.header.Header (a2140d2d0aa, policy.SMTP):      -> HERE (TestDokosEmailSubjectHeader)
  upstream dropped Header, so the backport of frappe#48439 removed its import and left the
  fork's Subject line with an undefined name (NameError on every outgoing email).

Email Account (per-folder IMAP sync)
- EmailAccount's per-folder IMAP sync (`# @dokos`): build_email_sync_rule(folder) reads    -> frappe/email/doctype/email_account/
  each folder's own UID cursor rather than one account-wide cursor, update_folder_sync_       test_email_account.py
  cursor/flush_folder_sync_state stage cursor+UIDVALIDITY bookkeeping without writing it
  until the fetch succeeds, and a mail first seen in a folder without `append_to` (INBOX)
  is linked to its reference document once seen again in a folder that has one. The
  forktool port of frappe#42381 ("ignore reindexed uids when building IMAP sync rule",
  v5-dev backport of frappe#42092) replaced the test file's tail with upstream's own new
  test, silently deleting all six tests covering this feature (Mode A — production code
  untouched, only its test coverage dropped). Restored alongside the upstream test; the
  production code was already tagged `# @dokos` and untouched by the port.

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
- frappe/model/document.py holds BaseDocument's code since upstream #44765 merged it     -> HERE (TestDokosDocumentModelMerge,
  into Document (base_document.py is a re-export shim). The port (dokos/dodock!12093)       dokos_specificities/document_model.py)
  resolved every conflict to upstream: it dropped all fork changes of both files and
  pasted the controller helpers twice (the upstream copy winning). Guarded: no duplicated
  top-level def, the shim, name_after_submit (_draft_name, set_new_name(draft_name),
  rename on submit), submitted record/seal calls, bulk link prefetch (link_value_cache),
  get_virtual_field_value (desk/search.py), notify_update(all_users) (communication.py),
  get_docs, PythonBlock code validation, the translatable "modified after you opened it"
  message, extended-instance unpickling with the doctype, and the Python 3.14
  FORWARDREF signature inspection of doc event handlers.

Desk boot (Frappe Cloud / marketplace features disabled)
- get_bootinfo() keeps the subscription_conf / marketplace_apps / is_fc_site lines        -> HERE (TestDokosBootFCFeaturesDisabled)
  commented out (`# @dokos`) — they are Frappe Cloud / marketplace features absent from
  Dodock, and the `is_fc_site` import is commented out too. The custom-permission-types
  port #40251 (which legitimately adds `bootinfo.doctype_ptype_map`) re-enabled all three
  FC assignments while their import stayed commented -> `bootinfo.is_fc_site = is_fc_site()`
  NameErrors on every desk boot. Restored + re-tagged with a why-comment in boot.py.
- frappe/integrations/frappe_providers/cloud_settings.py was kept out of v5 (!11619) but
  ships since the one-click mailbox sign-in backport (#44677 via #45204, dokos/dodock!12261),
  whose email_oauth.py and connected_app.py import it. Same as develop: its boot context
  stays off unless the bench writes `pilot_endpoint`/`pilot_auth_token` into the site config.
- get_bootinfo() sends `is_google_maps_enabled` (`# @dokos`; address.js, geolocation.js and  -> HERE (TestDokosBootGoogleMapsEnabled)
  map_view.js read it). #45204 replaced it with `bootinfo.is_v2_site`, re-enabled the
  subscription_conf / is_fc_site lines and made the frappecloud_billing import live again.
  Restored. Same drop on develop with #44677.
  #45209 (dokos/dodock!12262) only removes the one_click_email_services boot key, but its
  boot.py conflict made the frappecloud_billing import live again. Restored; caught by
  TestDokosBootFCFeaturesDisabled.test_is_fc_site_not_in_boot_namespace.

Desk views (DeskViews extraction, backported to the v5 line)
- is_item_allowed() hides an orphan doctype instead of raising DoesNotExistError            -> HERE (TestDokosDeskViewsExtraction)
  (upstream #40675 / #40674). v5 predated upstream's extraction of the desk helpers out of
  boot.py into desk/desk_views.py + desk/utils.py, so both fixes failed to cherry-pick and
  landed as an unused 262-line phantom desk_views.py while the real crash path
  (boot.get_sidebar_items -> WorkspaceSidebar.is_item_allowed -> frappe.has_permission ->
  get_meta) stayed unguarded. The extraction is now backported.
  Upstream #44358 (ported in dokos/dodock!11792) re-added the same except clause and
  dropped the `# @dokos` marker on it; the marker was restored.
- DeskViews._build_user_pages_or_reports keeps the restrict_to_domain report filter         -> HERE (TestDokosDeskViewsExtraction)
  (origin 0146aa1163; dropped once by the desk-entity extraction — reports of inactive
  domains leak into boot).
- WorkspaceSidebar must not shadow DeskViews.can_read with a None-returning                 -> HERE (TestDokosDeskViewsExtraction)
  get_can_read_items() (doctype sidebar items silently vanish on a cache miss).
- every frappe.desk.desktop.* method the desk JS calls exists and is whitelisted          -> HERE (TestDokosDeskViewsExtraction)
  (upstream renamed it to get_workspaces; workspace.js reaches it via frappe.xcall).
- bootinfo.page_info / dashboards / workspaces["pages"] / workspace_sidebar_item / app_data -> HERE (TestDokosDeskViewsExtraction)
  survive the boot rewiring (app_data sorted by app_title is dokos-only).
- Workspace save_page keeps accepting new_widgets as a JSON string (the v5 desk posts it   -> test_workspace.py (test_save_page_with_new_widgets_as_str)
  form-encoded; origin f4b30d43fdf, dropped by a port once and restored in bf5e7c5707).
- sidebar.js resolve_sidebar() falls back to the first sidebar linking the entity even when  -> RETIRED by #43291 (code removed upstream; develop retired it too)
  the app filter of rule 3 emptied the list (origin 95d92d79ac). Reading the filtered list
  left a reloaded /desk/event/view/calendar/<name> with an empty sidebar: Event's app is
  frappe, and only custom / bookings sidebars list it.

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

Permission hooks resolve (hooks.py)
- Every dotted path in hooks.py `permission_query_conditions` / `has_permission`          -> HERE (TestDokosPermissionHooksResolve)
  resolves on this branch. The mailing-list backport (!12275, from develop !12263)
  carried develop's "Report" entries (report.get_permission_query_conditions,
  report.has_permission, app_state.get_module_permission_query_conditions) in through the
  hooks.py conflict; none of them exist on v5-dev, so every Report list query and
  permission check would raise. Dropped.

Fork identity (hooks.py)
- The head of hooks.py keeps the Dodock identity block: app_title "Dodock", publisher      -> HERE (TestDokosHooksIdentity)
  "Dokos SAS", source_link on gitlab.com/dokos, app_logo_url dodock-logo.svg,
  develop_version "6.x.x-develop", app_home "/app", app_email hello@dokos.io. The
  landing-ladder port #44311 (backport #44321, !11737) only needed upstream's one-line
  `app_home` move ("/app/build" -> "/desk/build") and took upstream's block: Frappe logo,
  "15.x.x-develop", and a landing route into the Build workspace. Mode B, no marker,
  nothing fails (the Frappe logo ships too). Same port overwrote the `# @dokos` "/desk"
  assertion in test_dock_preferences.py (TestTheLandingFloor), and its Playwright spec
  looks the framework tile up by upstream's title "Framework" (here: "Administration").
  Restored + tagged inline.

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
  The datatable 1.21.2 bump #43238 clobbered it a third time and also re-added
  upstream's @sentry/browser, which the fork does not ship (browser Sentry is disabled
  in boot.py) — now guarded too.
  The datatable 1.21.3 bump #44482 clobbered it a fourth time and also downgraded
  highlight.js ^11 -> ^10 and unpinned vue / vue-router / pinia / sass. Guarded
  generically: every package.json spec must have a yarn.lock entry. The Moment bump
  #48209 (!13535) repeated the manifest clobber; repository metadata is guarded too.

UI tests (Cypress -> Playwright, upstream #44053)
- The fork's UI tests stay in playwright/tests and run there. The Playwright port took      -> dokos_specificities/desk_ui.py
  upstream's copy of every spec, which dropped each @dokos UI test (awesome bar frecency      (TestDokosPlaywrightSpecs)
  and pins, filter banner, desktop-launcher crumb, route history, currency precision
  fallback, get_form_link guard), and moved the dokos-only control_check / control_link_
  filters specs as raw Cypress code to *.js files that Playwright never collects. The same
  port also took upstream's package.json (identity, deps, pins) and upstream's
  change-log check in desk.js (`cint(frappe.boot.sysdefaults.disable_change_log_
  notification)`, origin abcbf542faf) -> restored, the latter re-tagged inline // @dokos.
  The socket.io 4.8.4 backport frappe#46158 (!12513, v5-dev) took upstream's package.json
  and a merged yarn.lock again (fork entries such as big.js / emojis-list dropped):
  restored from v5-dev, bumped only the two socket.io specs and re-resolved the lockfile.
- cypress/integration stays deleted. A version-16 backport that touches a Cypress spec
  (ft-pr-43526) resolves modify/delete to upstream and restores the whole 205-line spec,
  which nothing runs, while the new test never reaches playwright/tests.

Shared UI package manifest (ui/package.json)
- ui/package.json stays parseable, keeps every "exports" subpath inside the "exports"    -> HERE (TestDokosUiPackageJson)
  object, points each subpath at a file that exists, and stays formatted the way the
  fork's pre-commit `pretty-format-json --indent=1 --no-sort-keys` writes it. Upstream
  frappe formats this manifest with prettier (2 spaces), so an upstream "add my subpath
  to exports" hunk never applies to the fork's 1-space file: the conflict resolution
  (`git checkout --theirs .`) appends upstream's whole re-indented manifest on top of
  the fork's and leaves the fork's tail dangling after the closing brace. The result is
  syntactically invalid JSON — `check-json` / prettier abort on *every* other file in
  the commit, and `yarn`/vite cannot resolve a single `@framework/ui/*` subpath.
  Origin: the ConditionBuilder backport (PR #42711, dokos/dodock!10918), whose
  ui/package.json ended with a duplicated exports block and a stray `},` at line 117.
  The move-out-of-frappe-ui backport (PR #43664, dokos/dodock!11357) clobbered it a
  second way that stays valid JSON: 12 subpaths (FileUpload … vite, "./*") were
  replaced by a `peerDependencies` object nested *inside* "exports", and upstream's
  one real edit (the `@vueuse/core` peer) never reached the actual peerDependencies.
  The group by backport (PR #44548, dokos/dodock!11901) re-indented the whole manifest
  to two spaces to add `./GroupBy` and left a stray ` }` after the closing brace.
  Every entry of the fork's subpath set is now pinned, and "exports" may only hold
  "./…" keys.

Build / dependency manifest (pyproject.toml)
- pyproject.toml keeps the fork-specific Python dependencies that upstream frappe          -> HERE (TestDokosPyprojectToml)
  does not ship or pins differently: "googlemaps~=4.10.0" (# @dokos, imported by
  Address.get_coordinates()) and "Faker~=40.23.0" (# @dokos, upstream ships 18.10.1).
  Every gunicorn bump is written against upstream's pyproject.toml and re-clobbers
  both — gunicorn bump #39978 dropped googlemaps entirely (ImportError when the
  Google Settings geolocation path runs) and downgraded Faker, exactly as the two
  prior bumps did (restored by fixes 500337439d and e84c866e20).
  "sentry-sdk~=2.60.0" (# @dokos): frappe/utils/sentry.py uses the 2.x API, but upstream
  version-16 pins 1.45.1, so v16 backport #48371 (!13619) reverted it.

Sign up (separate first/last name)
- sign_up(email, first_name, last_name, redirect_to) takes first_name and last_name,    -> HERE (TestDokosSignUpNameContract)
  not a single full_name (the User is created with both fields). The login redesign
  port #39997 reverted the signup form + login.js to upstream's single "full name"
  field, which posts `full_name` to an API that requires `first_name`/`last_name`
  -> sign_up raises TypeError on every signup. Frontend wiring guarded inline via
  // @dokos in templates/signup.html + templates/includes/login/login.js.

Email login link form
- login.js keeps the translated "Valid Login id required." message of the login link       -> HERE (TestDokosLoginLinkForm)
  form while posting redirect_to; v16 backport #48724 swapped in "Invalid Email.".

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

Currency control (precision fallback chain) — JS, guarded by a Playwright spec
- ControlCurrency.get_precision() with no field precision honours a Currency Precision    -> inline // @dokos in
  of 0, and an unset one falls back to Float Precision before the number format, the same    public/js/frappe/form/controls/currency.js
  chain as frappe.utils.data.fmt_money on the server. The port of #43880 (#43809, stop      + playwright/tests/control_currency.spec.js
  caching the precision in df so a currency change applies) put back upstream's
  `currency_precision || number format`: 0 was treated as unset and Float Precision was
  skipped, so desk amounts were rounded differently from printed ones. The chain is
  restored and still resolved on every call, never cached.

Dialog primary actions (values passed to the callback, upstream #44530) — JS, no runtime test
- QuickEntryForm.register_primary_action() runs the optional script_manager `validate`    -> inline // @dokos in
  script before saving and re-reads the dialog afterwards; in skip_insert mode it runs        public/js/frappe/form/quick_entry.js
  frappe.route_hooks.after_save and the `after_save` script before handle_after_callbacks();
  the insert path does NOT consume route_hooks.after_save (the hook belongs to the form that
  set it, e.g. the Contact form opened by the email group dialog). The port of #44530
  (-Xtheirs) dropped the validate trigger and both skip_insert hooks, and added upstream's
  module-onboarding route_hooks call to the insert path. Restored with the passed values.
- AssignToDialog and BulkOperations "Add Tags" primary actions `return frappe.call(...)`  -> inline // @dokos in
  so the primary button shows its busy state. The same port replaced the return with          public/js/frappe/form/sidebar/assign_to.js
  untranslated set_message("Assigning..." / "Adding Tags...") calls.                         + public/js/frappe/list/bulk_operations.js

Query report view (Tabulator grid + CSV prepared reports) — JS, no runtime test
- query_report.js imports TabulatorDataTable (the fork's report grid), copies the         -> inline // @dokos in
  prepared report attachments onto data.doc, and the "Download Report" button picks          public/js/frappe/views/reports/query_report.js
  CSV or JSON from them. The port of upstream #43534 (prepared report errors, -Xtheirs)
  dropped all three: `TabulatorDataTable` / `label` / `format` were undefined (eslint
  no-undef, runtime ReferenceError on every report render). Restored next to upstream's
  ONE_MINUTE constant, prepared_report_error and the "no download on Error" check.
- query_report.py imports get_attachments for the prepared report attachments that      -> TestDokosQueryReportAttachments
  query_report.js reads. The port of upstream #45817 (latest complete DuckDB sync,
  -Xtheirs) replaced the import with get_latest_complete_sync: NameError on every
  prepared report run. Restored next to the new import.
  The #44765 port (dokos/dodock!12093) dropped them again through its merge of upstream    -> HERE (TestDokosQueryReportTabulatorAndCsv,
  version-16-hotfix, so the definitions now have a source-level guard.                         dokos_specificities/desk_ui.py)
- search.build_for_autosuggest computes virtual title fields per row (dodock!9146).     -> TestDokosAutosuggestMissingTitle
- Link search must not bypass user permissions for hidden or read-only fields.          -> TestDokosAutosuggestMissingTitle
  A row without its title column (select-only access to a permlevel title, from the
  port of upstream #43391) raised UnboundLocalError on title_value. It now falls back
  to the name, as upstream does.

Query builder (child table permissions)
- Engine keeps `child_permission_filters` (the query filters, None with or_filters) and  -> HERE (TestDokosChildPermissionQueryFilters)
  hands them to the fork's `child_permission_query_conditions` hooks when a child table
  is read through its parent (Email Group Member Source, origin 842cbfe74e4). The PR
  #48365 port (dokos/dodock!13660, -Xtheirs) deleted the assignment while the @dokos
  hook call stayed: AttributeError on every permission-checked child table query.

Query builder (postgres support)
- The date-part query functions Month/Quarter/Year (frappe/query_builder/custom.py)        -> HERE (TestDokosPostgresDatePartFunctions)
  emit dialect-specific SQL: on MariaDB the native YEAR()/MONTH()/QUARTER(), on
  postgres CAST(date_part(...) AS INTEGER) via the _PostgresIntDatePart mixin so the
  result matches MariaDB's integer (otherwise a `2.0` leaks into report JSON/UI). This
  whole postgres branch is a dokos specificity — upstream frappe is MariaDB-only — and
  carries no @dokos marker. Year was added by the YEAR port (PR #40063) and correctly
  followed the pattern; this guard fails if a future port "simplifies" any of these back
  to bare MySQL functions, silently breaking dokos on postgres.
- information_schema queries stay scoped to the site *schema* on postgres, not to the      -> HERE (TestDokosPostgresSchemaScopedQueries)
  database. `db_schema` (site_config, origin 2c2d5009da) lets several dokos sites share one
  postgres database under different schemas, so "the site's own tables" means
  `schemaname`/`table_schema` == frappe.db.db_schema — never cur_db_name, which is the same
  string for every one of them. Two shapes must hold, neither carrying a @dokos marker:
  build_table_count_cache() branches per dialect (postgres reads pg_stat_all_tables — the
  qb schema_translation target — filtered on `schemaname`; information_schema.tables has no
  table_rows there, so collapsing the branches is not a style change, it is a login-time
  crash), and PostgresDatabase keeps its *own* get_db_table_columns/get_column_type instead
  of inheriting the base ones. Upstream PR #43067 (dokos/dodock!11103) added a
  `table_schema == cur_db_name` filter to the base Database.get_db_table_columns, which now
  makes the postgres override look redundant — deleting it would send every non-public
  schema to the wrong table (or to [] -> TableMissingError) with nothing failing on MariaDB.

Automation Flow (Trigger Notification)
- Trigger Notification (frappe/automation_engine/actions/notification.py) is in            -> frappe/automation_engine/tests/
  CORE_ACTIONS. It calls evaluate_alert(doc, notification, "Automation", extra_context=...),     test_trigger_notification.py
  which passes `extra_context` to Notification.send(); send() adds it to the template
  context as `automation` (payload, steps). Notification.event has the option "Automation"
  (sent only by flows). A port of evaluate_alert()/send() that drops the kwarg breaks every
  flow-sent notification. The patch move_repeating_notifications_to_automation_flows
  replaced the former Notification.repeat fields with Date Based flows.

Flow Knowledge (URL sources)
- _extract_url_source() fetches through get_safe_request_session(), which checks the       -> frappe/flow/tests/test_knowledge.py
  address it connects to, so a host that resolves public for _validate_public_url() and       (test_url_fetch_rechecks_resolved_address)
  then rebinds to 127.0.0.1 is refused (fork fix 7ff94bb0c8). Upstream #48561 adopted the
  same session; its -Xtheirs port (dokos/dodock!13749) dropped the `# @dokos` why-comment.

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
  Recurred in PR #43568 (Email Template content, dokos/dodock!11314): the port re-imported
  upstream's notification.json (Slack channel, no incoming_webhook_url, fork layout gone)
  and again swapped the Slack dispatch + a bare render_template into send_an_email.
- Notification.message_type keeps the "Rich Text" / "Block Editor" options              -> HERE (TestDokosNotificationExternalCollaboration)
  (JSON-only; dropped by the same PR #43568 re-import).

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
- Connection cards keep their summary sums (`total_sum` / `open_sum`, from the           -> HERE (TestDokosConnectionSummaryFields)
  transactions `summary_fields` config) and the single-match `docname` shortcut, also
  when a doctype is linked through several fields and gets one count per field.
  Origin: the PR #44615 backport (dokos/dodock!11917) resolved its conflict by taking
  upstream's get_external_links(), which returns a bare dict and drops both.
  The PR #48336 port (dokos/dodock!13575, -Xtheirs) rewrote get_external_links_in_child_tables
  as one query per child table and dropped `base_filters` (NameError for any doctype with an
  open filter or summary field) and the get_list_unless_timed_out savepoint/missing-column guard.
  -> also inline // @dokos in frappe/public/js/frappe/form/dashboard.js
     (set_badge_count_for_external_link keeps docname + extra and targets .connection-card)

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

Calendar readability (month view, event order, palette)
- Month-view events stay on one line with the time first; events sort by start, longest   -> desk_ui.py (TestDokosCalendarReadableMonthView)
  first, before the list order (multi-day events on top); event colors use the
  surface-3 / ink-9 pair (WCAG AA). Upstream #41278 stacked title over time
  (column-reverse) and #41804 ordered events strictly by the list sort.

Chart custom options (array merge)
- A chart's custom array options (e.g. "colors") are prepended to the defaults, not      -> desk_ui.py (TestDokosChartCustomOptionArrays)
  merged index by index (origin 953beb236c). The __proto__ port (#45945,
  dokos/dodock!12477) resolved its conflict to upstream's Object.assign loop.

Dashboard widgets (chart / number card — the Insights islands port)
- ChartWidget keeps clear_unsupported_filter_values(), called from make_chart() to       -> HERE (TestDokosDashboardWidgets)
  drop a saved "[object Object]" time_interval/timespan. The Insights dashboards port
  (PR #45046, dokos/dodock!13060) replaced the method with make_island() but kept the
  @dokos call: every classic chart threw a TypeError. Every `this.<method>(` on a
  `// @dokos` line of a widget must resolve to a method of the same file.
- NumberCardWidget sets the card colour as the `--card-color` CSS variable, read by      -> HERE (TestDokosDashboardWidgets)
  the top-bar inset shadow in desktop.scss. The same port dropped the block.

Gantt view (Today button, result height)
- The Today button reads __("Today") and carries `btn btn-default` (origin e39a5d7b90).   -> desk_ui.py (TestDokosGanttViewSpecificities)
  frappe-gantt rebuilds it in English on every render(); #44781 (port #45383,
  dokos/dodock!12299) added more re-renders (on_view_change, scroll_to_today), so the
  one-shot styling after the constructor was lost -> Mode B. Moved to
  style_today_button(), called after each re-render, tagged.
- #44781 added a second set_result_height() under the fork's own: the last duplicate
  wins, so the fork's copy was dead and ESLint failed (no-dupe-class-members).
  Upstream's version does the same job (paging bar pinned); the fork's copy was deleted.

Printing (NF525 fiscal print certification)
- Print format lists exclude report formats and hide Standard when the default is usable. -> inline // @dokos in frappe/public/js/frappe/model/meta.js
- Email raw HTML requires an HTML-enabled template. -> HERE (TestDokosEmailRawHtml)
- frappe.utils.print_utils wraps get_print and attach_print with the @sas hook               -> HERE (TestDokosPrintCertificationHook)
  (sas_hook_get_print, resolved from the optional `certification_caisse` app inside a
  try/except ImportError with a no-op fallback). The Chromium extraction #40089
  (commit b833181456) replaced that try/except wrapper with a comment but left the
  indented fallback `def` dangling -> `IndentationError: unexpected indent` made the
  whole module unimportable, taking get_print and all PDF/printing down with it.
- frappe.utils.print_format keeps the User.bulk_actions gate on                             -> HERE (TestDokosPrintFormatLetterPort)
  download_multi_pdf(_async), and appends Letter Head.custom_css to the rendered header.
  Origin: the letterhead tag-balancing backport (PR #43583, dokos/dodock!11334) resolved
  its conflict by pasting upstream's whole print_format.py and dropped both.
- The Letters feature (letter_to_pdf, get_formatted_letter, views/letter.js,             -> HERE (TestDokosLetterToPdfStaysRemoved)
  templates/letters/standard.html) stays removed: its UI had not been bundled since
  67719c0ee76, so the whitelisted endpoint was unused.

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

Mailing lists (Email Group service, resolver, oppositions)
- The resolver reads a client-supplied generic_email_field only if it is an Email field   -> HERE (TestDokosResolverGenericEmailField)
  the user can read; error rows no longer count as memberships. !11281 echoed any column
  (permlevel ones included) of a readable document back through get_document_memberships.
- EmailGroup.import_data raises when synchronize_members rolled the batch back, so        -> HERE (TestDokosEmailGroupImportFailsLoudly)
  auto_update_email_groups logs it; malformed source addresses are skipped, not fatal.
- An opposition change keeps an opt-out recorded outside the service (member checkbox,   -> HERE (TestDokosOppositionKeepsExternalOptOut)
  Email Campaign, Newsletter): preserve_legacy_unsubscribes turns it into a List
  opposition before refresh_legacy_unsubscribed rebuilds the flag from oppositions.
- has_global_email_unsubscribe matches case/space-insensitively (frappe.qb, no raw SQL). -> HERE (TestDokosGlobalUnsubscribeMatch)
- frappe.email.queue.unsubscribe routes an Email Group link to the preference pages      -> email_groups.py (TestDokosEmailGroupUnsubscribeEndpoint)
  (List/Marketing oppositions), accepts POST and keeps MAILING_LIST_PREFERENCE_*_TTL. The
  frappe#48305 port (!13559, -Xtheirs) deleted all three; upstream's encrypted `token` is
  decoded after the "request"/"verify" actions, whose `token` is a cache token.
  Follow-up: the fork's preference/confirmation links (get_mailing_list_action_url) carry
  the encrypted `token` too; verify_mailing_list_confirmation still accepts `email` links.
- EmailQueue.send() sends a mailing list email only to the addresses still eligible     -> email_groups.py (TestDokosEmailQueueMailingListEligibility)
  when it runs, and marks the queue "Sent" when none is left. The frappe#48557 backport
  (!13748, -Xtheirs) replaced the block with upstream's claim(); restored around it:
  eligibility before the claim (a refusal stays "Not Sent"), filter after its reload.
- The mailing-list dialog resumes after "Complete the record" through                     -> inline // @dokos in email_group_dialog/dialog.js
  frappe.route_hooks.after_save, and "Create a contact" pre-fills email_ids (v5 has no
  ContactQuickEntryForm to map a contact_email field).

Email Group (distribution lists)
- A mailing list nature is locked once used to send an email.                              -> email_groups.py (TestDokosEmailGroupNatureLock)
- Sending preferences stay in settings and open tracking is captured for each message.    -> email_groups.py (TestDokosEmailGroupSendingPreferences)
- The composer keeps the list sender and the per-message open tracking choice.             -> inline @dokos in frappe/views/communication.js
- Dynamic lists keep the HTML mount for SourcesTable in their settings, while the legacy   -> email_groups.py (TestDokosEmailGroupSourcesDisplay)
  import DocType and filters stay hidden. The form cannot mount the table without its field.
- EmailGroup.import_data raises "No Email field found" when the import doctype has no      -> email_groups.py (TestDokosEmailGroupImportSource)
  Email field and no contact source, so auto_update_email_groups logs the broken group.
  The dokos#721 resolver refactor (MR !11402) dropped it: the import silently did nothing.
- import_data passes the source record's `unsubscribed` flag to synchronize_members, which  -> email_groups.py (TestDokosEmailGroupImportSource)
  creates a List opposition. Same refactor dropped it; opted-out records became members.
- Email Group Unsubscribe.active_key keeps `"unique": 1` (one active opposition per        -> email_groups.py (TestDokosEmailGroupUnsubscribeActiveKey)
  target). The !11402 JSON re-export dropped the attribute.
- Desk email-group dialogs only Link to existing DocTypes: !11402 deleted Email Group Type /  -> email_groups.py (TestDokosEmailGroupDialogLinks)
  Email Legal Basis but dialog.js still linked to both.
- An opposition needs write on every Email Group its scope covers (List: the group; Type:   -> email_groups.py (TestDokosEmailGroupOppositionTargetPermission)
  every group of the type; All: every group), checked in the controller so Desk/REST
  inserts are covered. The "Type" check tested the empty email_group instead.
- communication.email.make runs validate_email_group_recipients for an Email Group     -> email_groups.py (TestDokosEmailGroupComposerRecipients)
  before _make (list addresses in BCC only, still eligible). The #44558 port (!11878)
  replaced the block with upstream's `else:` Communication create fallback.

Contact Us (public website form)
- frappe.www.contact.send_message forwards a submission to Contact Us               -> HERE (TestDokosContactFormRevealsSenderEmail)
  Settings.forward_to_email with reply_to=sender only — the visitor's address never
  appeared as visible text in the body, only in the Reply-To header, which most mail
  clients hide and which a further forward drops entirely. Dokos prepends a
  translated "From: <email>" line to the forwarded body so the sender's address
  always travels with the message text. No @dokos marker (new logic, not a modified
  upstream line); guarded by asserting the sender's address appears in the queued
  Email Queue message.
- Contact Us Settings.acknowledgement_email_template (Link -> Email Template): when set,  -> HERE (TestDokosContactFormAcknowledgementTemplate)
  send_message renders it with sender / subject / message (sender and subject
  HTML-escaped) instead of the fixed "We've received your query!" text; empty -> default
  text. Backported from develop (!11813) together with the upstream
  send_acknowledgement_email toggle it depends on (#38337). The backport's -Xtheirs
  resolution dropped #38337's patches.txt line: without it the new Check field has no
  tabSingles row on existing sites, get_single_value() returns 0 and every site silently
  stops sending acknowledgements after the update. The patch line is asserted here.

Website navbar (dropdown_items.html)
- templates/includes/navbar/dropdown_items.html ends with navbar_login.html (the avatar    -> HERE (TestDokosNavbarDropdownItems)
  dropdown shared with navbar_items.html) and keeps navbar_right_extension inside the         + inline {# @dokos #} in the template
  `only_static` guard. Upstream still ships the legacy tail (`<li class="divider">` +
  dropdown_login.html). HTML templates carry no marker, so the navbar-search removal port
  (#43333, dokos/dodock!11216) pasted upstream's whole tail over the fork's while only
  meaning to drop the navbar_search.html include.

Data protection (GDPR / data retention)
- Address personal-data fields keep is_personal_identification_data so                -> HERE (TestDokosAddressPIIFields)
  DataRetentionPolicy.get_pii_fields() anonymizes them (origin 731e76a5f4, data
  retention policies). The quick-entry/mandatory port #40149 re-imported address.json
  and silently dropped the flag from address_title (DocType JSON carries no @dokos
  marker) -> the address title would leak past its retention period.
- hooks.py `data_retention_handlers["User"]` resolves to UserRetentionHandler, a         -> HERE (TestDokosDataRetentionHandlersResolve)
  DataRetentionHandler subclass (origin 44e7f7a9a6d). The owner-sweep port (PR #48459,
  -Xtheirs) replaced the DataRetentionHandler import in personal_data_deletion_request.py
  with upstream's rewrite_owner_fields: the module raised NameError on import, which broke
  every Personal Data Deletion Request and the User retention policy.
- UserRetentionHandler.get_notice_args() builds the account-deletion notice with         -> HERE (TestDokosUserRetentionNoticeArgs)
  format_date and get_url (origin 44e7f7a9a6d). The SQLite port (PR #48605, -Xtheirs)
  replaced that import line with upstream's add_days/now_datetime one: NameError when the
  User retention policy sends its notice.

Desk theme / SCSS (recorded, not all guarded)
- #40139 re-enabled letter-spacing (espresso/_typography.scss) and the ::selection         -> accepted by maintainer
  override (desk/desktop.scss) that dokos had deliberately disabled, and switched the        (kept Espresso); no longer
  highlight.js code theme tomorrow-night-blue -> tomorrow. Maintainer accepted these as      a tracked dokos specificity
  intended Espresso behaviour — recorded here so the decision is auditable, not guarded.

Desk boot (Desktop Icon permissions — App icon permission helper)
- desktop_icon.get_desktop_icons() inlines the per-icon permission check and resolves       -> RETIRED by #43291 (code removed upstream; develop retired it too)
  App-type icons through the module-level helper check_app_permission(label, app). The
  whole Desktop Icon doctype is a dokos specificity (removed from upstream frappe), so it
  carries no @dokos marker. The "respect roles for desktop icons" port (MR !9526, commit
  830033e179) applied only the call-site half of the develop refactor (5817414d92): it
  kept `check_app_permission(s.label, s.app)` in get_desktop_icons but dropped the
  module-level `def check_app_permission(label, app)` (the only same-name definitions left
  were the now-dead `is_permitted`/`check_app_permission(self)` methods) -> NameError on
  every desk boot (boot.py calls get_desktop_icons(bootinfo=bootinfo)) as soon as an
  App-type icon is processed. Restored the module-level helper + removed the dead methods.
- get_desktop_icons() hides a Workspace Sidebar icon whose sidebar exposes only Section     -> RETIRED by #43291 (code removed upstream; develop retired it too)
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
- The nine Administration child icons (desktop_icon/{automation,build,data,…}.json) ship with  -> HERE (TestDokosAdministrationSurfaceRoles)
  `parent_icon: Administration`. #43291 deleted them as "unused" (develop's #40518), so a
  migrate removed them as orphans; #43812 restored upstream's copies, which hang off
  "Framework" and gate Data on Accounts User. Restored the dokos copies instead, no framework.json.

- The desktop launcher's user menu opens from a <button class="desktop-avatar"> with an        -> HERE (TestDokosDesktopAvatarButton)
  aria-label, not a bare <div> (backport of upstream "feat: user menu made accessible",           + inline @dokos in
  49048a8f2a6). version-16-hotfix lacks it, so a hotfix port that resolves desktop.html to         desk/page/desktop/desktop.html
  upstream's side drops keyboard access to the user menu. Origin: the Desktop Icons grid port
  (PR #43811, dokos/dodock!11449).

Desk workspace view (workspace.js — reconciled against frappe version-16)
- workspace.js carries fork deltas over version-16. Backend invariants guarded HERE; the         -> HERE (TestDokosWorkspaceCustomizations)
  JS-only behaviour is guarded by inline `// @dokos` markers (a bench unit test cannot drive         + inline // @dokos in
  the editor UI): the page list comes from boot (upstream get_workspaces, since #43291);           public/js/frappe/views/
  instance-scoped this.workspace_actions_button + .remove() (no             workspace/workspace.js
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
- frappe.desk.form.utils imports follow_document (# @dokos), which add_comment() calls.     -> HERE (TestDokosFollowDocumentThrow)
  Upstream imports _follow_document; the sqlite backport #48385 (!13621) took that
  import and left the call dangling (NameError on comment with auto-follow) (Mode A).

Assignments (assign_to.add)
- The whitelisted assign_to.add() honours `ignore_permissions=True` from a Python        -> frappe/tests/test_assign.py
  caller and forces it off only when it arrives in form_dict over a request (origin        (test_ignore_permissions_honoured_for_server_side_call,
  902b7fe684). CRM assigns leads and deals with assign(..., ignore_permissions=True).      test_ignore_permissions_blocked_for_web_request)
  The user-permission backport #45803 hard-coded ignore_permissions=False in add(),
  so those assignments failed the permission check for agents without write access.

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

Translation extraction (gettext extractors)
- DocType JSON extraction keeps the @dokos action labels (extract_messages_from_actions)   -> HERE (TestDokosGettextDocTypeExtraction)
  and the @dokos default-value strings (minus NOT_TRANSLATED_DEFAULT_VALUES), and both
  yield the same `(lineno, message, comment)` shape as the other docfield messages.
  Origin: the line-number port (PR #44609, dokos/dodock!11916) dropped the actions
  helper and left the default-value yield as a 2-tuple, which crashed the unpacking
  for every DocType with a translatable default.
- NOT a specificity (do not restore): gettext/translate.py csv_to_po() carried a `# @dokos:    (superseded, guarded by
  Improved CSV migration` block writing a fresh `catalog2` of CSV rows only.                   gettext/test_translate.py
  It cloned POT entries, so any CSV string already in the POT lost its translation.            test_migrate_csv_to_po*)
  Upstream #44726/#44729 fix the same migration properly: load the existing PO, merge the
  POT, fill empty strings from the CSV, write that catalog. The -Xtheirs port left the
  `catalog2` line behind and wrote the empty catalog; it was removed.

Translations in background jobs
- A deliberate language override owns frappe.local.lang for as long as it is in force:      -> HERE (TestDokosJobLanguageResolution)
  print_language(...) (the Email Queue worker renders attachments through it, so an invoice
  addressed to a German customer prints in German) and an explicit frappe.set_user_lang(...)
  (send_event_digest switches to each recipient's language before rendering their digest).
  The job-language port (#40777) resolves the job *user's* language lazily, on the first _()
  call of the job — and that call can land anywhere, including inside such an override, where
  it silently overwrote it: the document then went out in the job user's language instead of
  the party's. set_user_lang() marks the resolution done (`# @dokos` in
  utils.translations.set_user_lang); print_language() settles it *before* switching
  (upstream #43773, `# @dokos` why-comment in translate.print_language), so it is never
  consumed inside the override and the job user's language still applies outside it — and a
  print with no explicit language (attach_print(lang=None)) uses the job user's language. execute_job() also drops
  frappe.local.job on the inline (is_async=False) path, where it shares the caller's
  frappe.local and never reaches frappe.destroy() — a stale job context kept resolving the job
  user's language into the caller's request on every later _() call.

Google OAuth callback (server-side state port #41169)
- google_oauth.callback() falls back to "/desk" when the authorization attempt carries    -> HERE (TestDokosGoogleOAuthCallbackRedirect)
  no explicit redirect — dodock serves the desk at /desk, upstream at /app (see the
  /app -> /desk rewrite in hooks.py). The divergence carries no @dokos marker, and the
  port that replaced the JSON `state` payload with a server-side, single-use cache token
  rewrote exactly that block: re-applying upstream's version verbatim sends every Google
  Contacts / Indexing / Gmail authorization that omits `redirect` to a route the fork
  only rewrites, instead of the desk itself. Tagged inline (`# @dokos`) + guarded here.

Connected App — Google offline access & missing refresh token
- A Google-targeting Connected App gets access_type=offline / prompt=consent added on     -> test_connected_app.py (test_google_offline_access_defaults,
  save (no duplicates) and injected at authorization time; get_active_token() returns       test_authorization_query_params_inject_google_offline_defaults,
  None + logs instead of throwing when an expired token has no refresh_token.               test_get_active_token_without_refresh_token)
  The upstream permission port #42972 (dokos/dodock!11050) appended its new test over
  the fork's three `# @dokos` tests and deleted them all; restored alongside it.
  Recurrence: #45204 (Frappe Cloud relay refresh, dokos/dodock!12261) dropped the
  no-refresh-token early return, the explicit `refresh_token=` argument and the `urlparse`
  import that is_google_app() needs (NameError on every Connected App save). Restored ahead
  of the relay/oauthlib branch. The test passed without the guard (the bare except also
  returns None and logs), so it now counts only this app's "no refresh token stored" log.

Desk sidebar card (card.scss — "rename sidebar to card" port #40954)
- --frappe-card-button-color must reference a token dodock's ink-blue palette defines     -> HERE (TestDokosCardButtonColorToken)
  (which stops at --ink-blue-3). The rename port (5ea5b81ea2) set it to --ink-blue-6,
  undefined in the fork, so var(--ink-blue-6) resolves to nothing and the card button
  loses its blue text/icon colour. SCSS carries no @dokos marker — the divergence is the
  fork's narrower palette. Restored to --ink-blue-3 + re-tagged inline (`// @dokos`).

Desk page toolbar (page.js — frappe.ui.Page)
- add_action_icon(): no `text-muted` on icon buttons, one-regex `es-*` prefix strip,       -> HERE (TestDokosPageToolbar)
  `.on("click")` binding and an `aria-label` (origin 5de3acc0e3); get_icon_label() puts        + inline // @dokos in
  the icon to the RIGHT of the label (origin d10b6fb806); add_field() downgrades JSON /          public/js/frappe/ui/page.js
  Code / Markdown Editor / HTML Editor filters to Data (origin 819f988cac). The v5-dev
  backport of the button busy-state fix (ft-pr-42833, #42833) resolved its conflict by
  taking upstream version-16's whole page.js: all six `// @dokos` markers gone, plus the
  untagged set_inner_btn_group_as_primary() empty-group hide (d059e64287) and an unrelated
  menu-tooltip hunk. Restored the v5-dev file and re-applied only the upstream one-liner
  (`response.finally` checked before `.always`).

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

Link helpers (utils.js — get_form_link)
- get_form_link() returns "" when doctype or name is falsy, instead of building a           -> inline // @dokos in
  route/link out of an empty or `undefined` value. JS-only, no runtime Python test.              public/js/frappe/utils/utils.js
  The XSS-escaping backport (PR #42317, upstream get_form_link docname-escaping fix)             + playwright/tests/utils.spec.js
  rewrote the function body and dropped the guard clause along with its `// @dokos` tag —
  every caller that can hit a missing doctype/name (e.g. dashboard.js's
  `get_form_link(doctype, names[0])` on an empty names array) would then render a link to
  ".../undefined" instead of getting back "". Restored + re-tagged inline.
  The shorten_number backport (ft-pr-43805, upstream #43805) then deleted the cypress case   + dokos_specificities/desk_ui.py
  itself: upstream's `+6/-0` test hunk landed as `+3/-8`, replacing the dokos `it(...)`       (TestDokosGetFormLinkEmptyGuard)
  with the new shorten_number one. Restored; the Python guard now pins both the guard
  clause and the presence of its UI test case, from outside the upstream spec file.
- The Link field clear button stays a focusable <button tabIndex='-1'> (6d478402899).     -> dokos_specificities/desk_ui.py
  The dodock CSS hides it unless the input or the button has focus, so a mouse press      (TestDokosLinkClear-
  on a plain <a> blurs the input and the click is lost. The #40571 port ("make icons        ButtonFocusable)
  consistent") put back upstream's <a class="btn-clear">. After that, the x did nothing.

Web Forms (request-key / one-time-link port #39194)
- accept() calls web_form.webform_validate_doc(doc=doc) (# @dokos) — the fork's           -> HERE (TestDokosWebFormRequestKeyPort)
  server-side validation extension point and the only caller of validate_mandatory(),
  so a field marked `reqd` on the Web Form but not on the DocType is enforced.
  Upstream's accept() has no equivalent call; the port replaced the line with upstream's
  `if web_form_request:` block, leaving the tagged method as dead code and web-form-only
  mandatory validation silently off.
- web_form.py keeps `Literal` and `cstr` imported. Upstream's import block carries        -> HERE (TestDokosWebFormRequestKeyPort)
  neither; taking it verbatim breaks the module at *import* time, because
  webform_accept_doc()'s (# @dokos) return annotation `dict[Literal["redirect"], str]`
  is evaluated when the class body runs (no `from __future__ import annotations`).
  `cstr` is used by make_route_string().
- accept() parses its payload with frappe.parse_json, not json.loads — the port widened   -> HERE (TestDokosWebFormRequestKeyPort)
  the signature to `data: str | dict` but kept json.loads, which raises TypeError on a dict.
- Web Form DocType keeps "allow_rename": 1 (upstream ships "allow_bulk_edit": 1).         -> HERE (TestDokosWebFormRequestKeyPort)
  No @dokos marker is possible in a DocType JSON — see the doctype-clobber pattern.
- web_form.js must NOT forward `for_payment` to accept(): dokos moved Web Form payments   -> HERE (TestDokosWebFormRequestKeyPort)
  to the `payments` app, so neither `this.accept_payment` nor the server argument exists.
  Upstream declares the variable in save(); porting only the argument raises
  `ReferenceError: for_payment is not defined` on every submit.
- Portal translation contexts the fork adds and upstream lacks:                           -> HERE (TestDokosWebFormRequestKeyPort)
  `__("Discard", null, "Button in web form")` and
  `__("Create a new {0}", [__(this.doctype)], this.doctype)` (translated_doctype).
- load_translations() MERGES into context.translated_messages (# @dokos) instead of       -> HERE (TestDokosWebFormRequestKeyPort)
  overwriting it, so the DocType translations collected via get_dict() survive next to the
  template/include messages seeded by website_settings.get_website_settings(). The merge
  assumed the key was always pre-seeded, which only the website renderer does: the port's
  new tests call get_context() on a bare context (upstream assigns, so it works there) and
  died on `'NoneType' object has no attribute 'update'`. Now creates the dict when absent.
- The desk Web Form form (// @dokos(file)) derives the Login/Key Required labels of        -> inline // @dokos in
  render_list_settings_message() from the Web Form meta rather than hardcoding English         website/doctype/web_form/web_form.js
  strings, so they follow the translatable field labels. Upstream hardcodes them.

DuckDB sync (snapshot reports)
- The duckdb type maps cover "Block Editor", a dodock-only fieldtype (the MariaDB map     -> HERE (TestDokosDuckDBBlockEditorFieldtype)
  carries it tagged `# @dokos`). The whole frappe/database/duckdb/ package came from
  upstream, whose maps do not know the fieldtype, so the specificity was dropped on
  arrival with no marker: get_definition(duckdb=True) returns None -> the column is
  silently omitted from `create table`, and DuckDBTable.get_arrow_schema() indexes
  get_pyarrow_type_map() unfiltered -> KeyError aborting the whole sync job.
- sync_data_to_duckdb()'s arrow-streaming body must have its prerequisites present.       -> HERE (TestDokosDuckDBSyncArrowPortIsComplete)
  Upstream rewrote it in two commits; ft-pr-41199 cherry-picked only the follow-up
  ("refactor: drop memory heavy objects on each iteration") onto v5-dev, leaving a body
  that references `pa`, `time`, `timedelta` and `duck_tb.get_arrow_schema()` — none of
  which existed on this branch. All inside a function body, so nothing failed at import:
  the background sync job just died with NameError/AttributeError. The parent commit
  (pyarrow imports, get_pyarrow_type_map(), get_all_columns()/get_arrow_schema(), the
  pyarrow dependency) is now backported alongside it.

Bench CLI and the test runner
- frappe.commands.translate registers `cleanup-translations` and `import-translations`    -> HERE (TestDokosTranslateCommands)
  under distinct names. bench aggregates each module's `commands` list into a name-keyed
  registry (bench_helper.get_app_commands: `ret[command.name] = command`), so a duplicate
  name silently overwrites the earlier entry — no import error, no crash. The #40202
  `click.Path` port clobbered the fork's `cleanup_translations` decorator into a second
  `@click.command("import-translations")`, which dropped `cleanup-translations` from the
  CLI entirely.
- `--with-coverage` honours the tested app's own `[tool.coverage]` config                 -> HERE (TestDokosAppCoverageConfig)
  (get_app_coverage_config in frappe/coverage.py). CodeCoverage only extends its omit list
  with FRAPPE_EXCLUSIONS — the list that drops */tests/* and */commands/* — when the app
  under test *is* frappe, and the explicit `omit=` it hands Coverage() overrides the config
  file rather than merging with it, so an app could not opt out on its own either. Every
  other app therefore counted its own test code, patches and declarative config as
  production coverage. An upstream port of frappe/coverage.py would drop this and quietly
  inflate every app's published percentage again.

Event reminders and Google Calendar deletions
- The daily digest filters out terminal statuses (INACTIVE_EVENT_STATUSES) before          -> HERE (TestDokosEventReminderGuards)
  mailing. get_events() itself deliberately keeps returning Cancelled/Closed/Completed
  events — the calendar and the website list must still show them — so the guard lives in
  send_event_digest(). Without it, an event cancelled by hand keeps mailing daily for ever,
  because send_reminder stays 1 and the query never looks at status.
- set_status_of_events() closes a *repeating* event on repeat_till, never on ends_on:      -> HERE (TestDokosEventReminderGuards)
  ends_on is the end of the first occurrence, and events pulled from Google Calendar get an
  rrule but no repeat_till at all. Keying on ends_on would close every recurring event on
  the first nightly run and silence all recurring reminders. It is also registered in the
  daily scheduler — it was dead code, defined but hooked nowhere.
- Google Calendar keeps upstream Event push helper names for dependent apps -> HERE (TestDokosGoogleCalendarUpstreamHelpers)
- sync_events_from_google_calendar() advances next_sync_token only after every event in     -> HERE (TestDokosGoogleCalendarSyncGuards)
  the batch was applied. Persisting it up front (upstream's shape) loses a deletion
  tombstone for good whenever the per-event `except` swallows a failure: Google never
  resends that delta, so the local Event stays alive and keeps reminding. Each event also
  gets its own savepoint, so one failure cannot poison the transaction on Postgres.
- pull_delete() routes a cancelled *occurrence* of a recurring series to cancel_occurrence()  -> HERE (TestDokosGoogleCalendarSyncGuards)
  instead of dropping it. Google delivers those with a compound id (`<masterId>_<stamp>`)
  that matches no stored document; only recurringEventId points at the master. Exclusions
  are stored in Event.excluded_occurrences, NOT as EXDATE inside Event.rrule — the desk
  recurrence editor parses rrule with RRule.fromString(), which throws on EXDATE and would
  wipe it on the next save (frappe/public/js/frappe/calendar_recurrence.js).

Communication relink search (frappe.email.get_communication_doctype)
- The readable-doctype list comes from frappe.permissions.get_doctypes_with_read()        -> HERE (TestDokosCommunicationDoctypeSearch)
  (DocPerm / Custom DocPerm), not UserPermissions.can_read: upstream's
  frappe.get_user().get_can_read() strips every "User Cannot Search" doctype and folds in
  DocShare grants. Origin dd6aae36b6.
- `txt` still filters, and matches the *translated* doctype label, so a localised install  -> HERE (TestDokosCommunicationDoctypeSearch)
  can search doctypes in its own language. Upstream #39479 dropped the filter outright,
  which turns the Relink link field into an unfiltered dump of every readable doctype.

Whitelisted-method type hints (upstream #37044, ported as dokos/dodock!10419)
- form_tour.update_user_status() keeps the telemetry import commented out                  -> HERE (TestDokosWhitelistTypeHintPort)
  (`# @dokos: No telemetry`) — the fork ships no telemetry at all.
- prepared_report.download_attachment() keeps its `format` parameter: the body passes it   -> HERE (TestDokosWhitelistTypeHintPort)
  to get_prepared_data(), so dropping it binds Python's *builtin* `format` instead of
  raising, and silently ignores the `&format=csv` the Download Report button sends.
- auto_repeat.make_auto_repeat() keeps `str | datetime | None` on start_date/end_date.     -> HERE (TestDokosWhitelistTypeHintPort)
  #37044 is precisely what makes annotations enforced, so narrowing them turns every
  server-side caller passing a date object into a FrappeTypeError.
- assignment_rule.bulk_apply() keeps its User.bulk_actions permission gate, like every     -> HERE (TestDokosWhitelistTypeHintPort)
  other bulk endpoint (bulk_update, tag, assign_to, reportview).
- reconcile_deleted_events() (daily_long) re-checks stored documents against Google and    -> HERE
  cancels the ones it no longer has, repairing the orphan case where a deletion             (TestDokosGoogleCalendarReconciliation)
  tombstone was lost from the incremental sync above. Its reconcile() must classify errors
  via classify_gcal_error() before acting — a rate-limited or otherwise transient error
  must never be read as "the event was deleted" and cancel a document that is still very
  much alive. Backported from develop.

CSV export (configurable quoting)
- frappe.utils.csvutils.QUOTE_MAP (# @dokos) backs the quoting= kwarg on to_csv() /            -> HERE
  UnicodeWriter, a fork-only addition (origin d6b58d8347, "feat: Contextual translations",     (TestDokosCsvQuoteMap)
  2020) that upstream frappe does not have. frappe/translate.py's PO/CSV export calls
  to_csv(..., quoting="QUOTE_MINIMAL", ...), so it is load-bearing, not incidental. The
  formula-injection-escaping backport (#42002/#41945) matched context around the QUOTE_MAP
  dict literal and replaced it outright with the new FORMULA_TRIGGER_CHARS block instead of
  inserting alongside it — UnicodeWriter.__init__'s `QUOTE_MAP.get(quoting)` call site
  survived, so every to_csv()/UnicodeWriter() call (including the fork's own translate.py
  export) raised NameError. Restored the dict + re-tagged.
- The `Check` fieldtype reads "Case à cocher" in French in every fieldtype Select         -> dokos_specificities/
  (dodock#112). controls/select.js translates options in the context of the field's         translations.py
  parent DocType, so frappe/contextual_translations.py + fr.po carry a `Check` entry for      (TestDokosFieldtypeCheck
  DocField, Custom Field, Customize Form Field, Report Column, Report Filter, Web Form         TranslatedAsCheckbox)
  Field and Web Template Field. Without one, the lookup falls back to the context-free
  "Check", which ERPNext's fr catalog translates as "Chèque" (Customize Form showed it).
- fr.po defines each (msgctxt, msgid) once. Backport bots resolve fr.po conflicts with     -> dokos_specificities/
  -Xtheirs and append the source's entries even when the target has them (dodock!13470       translations.py
  added a second "Connected"); gettext then rejects the catalog.                             (TestDokosFrenchCatalog
                                                                                              HasNoDuplicateEntry)

DocType JSON permission grants (link-target `select` port, upstream #42018/#42014)
- Domain / Dashboard Chart Source / Email Account / Currency / Help Category /              -> HERE
  Web Template keep their fork-specific field/permission/icon state alongside the new           (TestDokosLinkTargetSelectPermissionPort)
  `select` grants this port adds. The backport (dokos/dodock!10618) hit merge conflicts on
  every one of these DocType JSONs and resolved them with a wholesale "take theirs", which
  silently pulled in unrelated, never-ported upstream drift instead of just the PR's own
  (purely additive) hunk. DocType JSON carries no @dokos marker, so a `git grep @dokos`
  audit would not see any of this: Domain.title_field reverted "title" -> "domain" (the
  fork's own Title field on Domain, origin unclear, would stop being used as the display
  title everywhere a Domain link is rendered); Email Account and Currency each lost their
  `{"role": "All", ...}` permission row — a genuine, unrelated permission-tightening from
  upstream riding along uninvited (see the "must not lock out" precedent below); Currency
  additionally lost its "All" row.select_field="title" (`# @dokos` free); Help Category
  lost its `icon`, its Help Articles dashboard `links` connection, and
  `make_attachments_public`; Dashboard Chart Source and Web Template both lost
  `translated_doctype`. None of this is what the true upstream commit (94e20b2f70) touched —
  its own diff, taken in isolation, is purely additive (a new permission dict + row_format +
  the modified timestamp). Fixed by re-applying only that additive diff onto the fork's
  pre-port file state.

Automation Flow (Date Based repeat rule)
- Automation Flow.rrule repeats a Date Based trigger: the document's date, shifted by the    -> frappe/automation_engine/tests/
  offset, starts an RRULE (frappe/automation_engine/recurrence.py). _queue_date_rule()          test_scheduler.py (TestDateBasedRepeat)
  hands rules with an rrule to _due_repeat_names() and adds "occurrence" to the payload;
  _date_based_rules() must read the rrule column. The form edits it with the calendar's
  RecurrenceButton (exposed as frappe.RecurrenceButton, with a field_map). An upstream
  rewrite of the Date Based sweep that drops the dispatch fires repeated rules only once.

Auto Repeat (fork-only title sync, `submit_after_creation` field name, repeat log)
- AutoRepeat.validate() keeps calling get_reference_title(), and the method exists.        -> HERE (TestDokosAutoRepeatSpecificities)
  `document_title` is the Auto Repeat DocType's `title_field` and is fork-only: upstream
  has neither the field nor the method, so a backport that pastes upstream's validate()
  drops the call and the method together and every Auto Repeat silently loses its title.
- AutoRepeat keeps the field name `submit_after_creation`; upstream renamed it to          -> HERE (TestDokosAutoRepeatSpecificities)
  `submit_on_creation`. Following the upstream rename in Python without patching
  auto_repeat.json makes validate() read an attribute the doc does not carry, and leaves
  the surviving `# @dokos` line in make_new_document() reading the real field.
- create_documents() calls add_auto_repeat_log() on BOTH notification branches            -> HERE (TestDokosAutoRepeatSpecificities)
  (list and single). The `# @dokos` marker on the single-document branch was dropped by
  the #42609 backport (dokos/dodock!10876) while the list branch kept it, so half the
  fork's Auto Repeat Log rows stopped being written.
- AutoRepeat.add_auto_repeat_log() itself stays defined. The port of upstream #44193      -> HERE (TestDokosAutoRepeatSpecificities)
  (ft-pr-44193) deleted the method but kept both `# @dokos` call sites.
- customize_form.create_auto_repeat_custom_field_if_required() keeps the fork's            -> HERE (TestDokosAutoRepeatSpecificities)
  `meta.has_field` / `df = dict(...)` shape. The #48602 port (!13769) took upstream's
  inline create_custom_field(dict(...)) with -Xtheirs, left an unclosed `dict(` and made
  the module a SyntaxError.
- AutoRepeatScheduler (fork-only) keeps its frappe.utils imports. The same port            -> HERE (TestDokosAutoRepeatSpecificities)
  stripped add_months/add_years/add_to_date/cint/get_first_day/get_last_day, which only
  the scheduler uses, so every schedule computation raised NameError.

Automation Flow (data actions)
- Run Report and Read Number Card (frappe/automation_engine/actions/data.py) are core        -> frappe/automation_engine/tests/
  actions: actions/base.py `_iter_action_classes()` yields DATA_ACTIONS after CORE_ACTIONS.      test_data_actions.py
  render_context() exposes `steps` (earlier step outputs) to Jinja, so a message can use
  `{{ steps.<key>.html }}`. SendNotification.requires_document is False: a Scheduled or
  Manual flow emails a digest; the System channel still needs a Document Type.
- Auto Email Report's period logic is the module function get_period_date_range(), shared   -> frappe/automation_engine/tests/
  with Run Report; get_half_year_start() returns 1 July of the current year (upstream adds       test_data_actions.py
  a year). The auto_email_report.html footer shows the settings link only when one is given.

OAuth grant types (fork-only machine-to-machine client_credentials grant)
- OAuthWebRequestValidator.validate_grant_type() accepts "client_credentials" (`# @dokos`,  -> HERE
  for the Dokops Bridge Proxy): it verifies the client secret itself with                       (TestDokosOAuthClientCredentialsGrant)
  hmac.compare_digest — the fork's authenticate_client only *loads* the client without
  proving secret possession — and binds request.user to the OAuth Client's service user.
  Upstream has no such branch, so every upstream port that rewrites the method's single
  `return grant_type in [...]` statement is written against a body that is one line long
  and takes the whole @dokos block with it. The ROPC-removal backport (#43126,
  dokos/dodock!11145) rewrote exactly that return statement; the block survived there, but
  nothing in frappe's own suite would have caught it if it had not — the only coverage was
  in a *different* app (dokops/bridge_proxy/tests/test_bridge_proxy.py), which frappe CI
  never runs.
- validate_user() rejects unconditionally: the Resource Owner Password Credentials Grant     -> HERE
  is not supported (#43126). oauthlib's ROPC handler calls validate_user *before*                (TestDokosOAuthClientCredentialsGrant)
  validate_grant_type, so dropping "password" from the allowed list alone is not enough —
  without the stub, oauthlib's base RequestValidator raises NotImplementedError (500)
  instead of a clean 400 invalid_grant. The client_credentials grant is unaffected:
  oauthlib's ClientCredentialsGrant never calls validate_user.
- authenticate_client() returns False when the request names no client: no client_id,    -> HERE
  no token in the form and no usable Authorization header (missing, or "Bearer" alone),      (TestDokosOAuthClientCredentialsGrant)
  or a client that does not exist. Upstream (version-16) still reads
  `get_request_header("Authorization").split(" ")[1]` unguarded, so a credential-less
  client_credentials request from a misconfigured bank connector raised a 500 and wrote
  an Error Log every night on the Bridge proxy. Upstream develop fixed it only inside the
  #41546 rewrite, which is not backported.
Desk JS class integrity (shadowed methods — the conflict-resolution clobber)
- No desk JS class defines the same method twice. In a class the last definition       -> HERE (TestDokosDeskJsNoShadowedMethods)
  wins silently, so a conflict resolution that keeps both sides leaves the stale copy
  live. Origin: the re-resolution of the version-16-polished port (269ebeeae84) kept
  the old Sidebar.setup_user_menu (calls the removed frappe.ui.create_menu: every page
  route froze on the splash, dodock!11482), upstream's TreeView.move_node(node) over
  the @dokos drag-and-drop move_node(node, target), a 2nd Filter.add_condition_help
  and a 2nd copy of DesktopPage.render/render_app_icons/add_icon/setup.

v16 sidebar upgrade (patches.v16_0.sidebar_archive)
- is_custom() does not count v16's copy of an app's workspace as one the site made.        -> HERE (TestDokosV16SidebarMirrorsAreTheApps)
  v16's create_workspace_sidebar_for_workspaces wrote such copies with neither `standard`
  nor `app`. Most of Dodock's own workspaces (Administration, Settings, Tools, Utilities,
  Blog, ...) shipped no v16 sidebar, so every Dokos site holds 5-15 of them. The port of
  #43871 (MR !11512) took each one as the site's own: a duplicate custom module, added to
  the app's dock on every site. The port of #44299 (MR !11775) kept only the copies whose
  workspace is still there and standard; one whose workspace was removed as an app's orphan
  is the app's too (sidebar_archive.opens_on_removed_workspace).
- convert_custom_sidebars asks the apps-screen hook, and frappe's `# @dokos` tile           -> frappe/tests/test_v16_upgrade.py
  (frappe.utils.desk.check_app_permission) is open to every desk user, so a sidebar under    (TestCustomSidebars)
  it is not blocked. The upstream test assumed upstream's System Manager gate.

Block-module editor (User / Module Profile `all_modules` onload)
- The editor lists the modules that carry a Workspace for the active domains (and, on    -> HERE (TestDokosBlockableModules)
  a User, the workspaces private to that user), not every app module: code-only
  modules such as Core have no navigation to block. Origin a47a2e732ba. The rows are
  `{name, label}` dicts with a translated label, sorted by label, because
  frappe.ModuleEditor (public/js/frappe/module_editor.js) reads `module.name` /
  `module.label`. The custom-module port (upstream #43895, dokos/dodock!11517) swapped
  the Workspace query for every app module and sent bare strings: every checkbox lost
  its label and value, and saving the form blocked nothing. Custom modules and modules
  already blocked are still added on top (the port's own fix).

Email Template link search
- get_email_templates stays permission-aware (frappe.get_list, origin 66b742088d) and    -> frappe/email/doctype/email_template/test_email_template.py
  keeps the `as_dict` / `reference_doctype` / `ignore_user_permissions` context that       (TestEmailTemplatePermissions)
  search_widget forwards; upstream declares `filters` only and uses frappe.get_all.
  The email composer port (#42170) deleted the fork's permission tests, so the next port
  (#44308, dokos/dodock!11722) removed the three arguments while the body kept using them
  -> NameError on every Email Template search from the composer.
  Recurred in PR #46313 (dokos/dodock!13208): the conflict resolution of the test file
  replaced TestEmailTemplatePermissions with upstream's single test again.

Email composer draft restore
- CommunicationComposer.set_values_from_last_edited_communication never restores        -> inline // @dokos in
  recipients/cc/bcc/sender from the per-document draft cache (origin 2571b117948), so a     frappe/public/js/frappe/views/communication.js
  "Reply" after a "Reply All" does not inherit stale addressing. The print-page email port (#44356,
  dokos/dodock!11789) dropped the block while adding its print-format/letter-head skips.

Telemetry (no telemetry in the fork)
- frappe.utils.telemetry.capture_doc stays bound to the posthog provider's capture_doc,   -> HERE (TestDokosNoDocumentTelemetry)
  whose capture() is a `# @dokos: no telemetry` no-op. The #43233 port (dokos/dodock!11807)
  pasted upstream's own capture_doc into __init__.py: dropping the backward-compat alias to
  "fix" the F811 would route document events to the pulse provider.
- desk/form/save.py never calls capture_doc (removed in c40199a13f8 / a38e7af111a).      -> HERE (TestDokosNoDocumentTelemetry)

Notifications dropdown
- Clicking an unread item in the navbar notifications dropdown marks it read             -> inline // @dokos in
  (NotificationsView.get_dropdown_item_html). Upstream version-16 has no such handler, so      frappe/public/js/frappe/ui/notifications/notifications.js
  the #44595 port (dokos/dodock!11906) dropped the line while removing the cached GET.

Test skips (fork-only `@unittest.skip("@dokos: ...")` decorators)
- Every frappe test module that references `unittest` still imports it.               -> HERE (TestDokosTestModulesImportUnittest)
  The fork skips CI-flaky upstream tests with `@unittest.skip`. A -Xtheirs conflict
  resolution swaps the fork's `import unittest` for upstream's import line and the module
  raises NameError at collection. Origin: the #44631 port (dokos/dodock!11937) replaced it
  with `from unittest.mock import patch` in core/doctype/rq_job/test_rq_job.py.

Lazy imports (perf port #41843 / #44696, dokos/dodock!11984)
- get_pdf() keeps its `cover` parameter (Cover Page front/back pages, CoverPages) and      -> HERE (TestDokosPdfCoverPagesLazyImports)
  its signature stays evaluable. The -Xtheirs resolution pasted upstream's one-line
  signature: `cover` vanished while the body still builds CoverPages(cover), and the
  now TYPE_CHECKING-only `PdfWriter` annotation NameErrors when the signature is read.
  Same regression as 40b5d14899. CoverPages.read() imports PdfReader itself: the port
  moved pypdf out of the module scope and only patched upstream's call sites.
- get_print() passes the Print Format's cover pages to get_pdf(cover=...). The #45706    -> HERE (TestDokosPdfCoverPagesLazyImports)
  port resolved that call to upstream's one-liner, so cover pages were silently dropped.
- transform_parameter_types(force_types=True) skips *args/**kwargs: it reads              -> HERE (TestDokosTypingValidationsLazyImports)
  `inspect.Parameter`, so typing_validations keeps `import inspect`. Upstream's version of
  this block does not use it, so the conflict resolution dropped the import.
- google_calendar.py keeps the fork's controller-based sync (classify_gcal_error,         -> TestDokosGoogleCalendarSyncGuards, test_google_calendar.py
  reconcile_deleted_events). The same port spliced upstream's event hooks into
  classify_gcal_error and left the module a SyntaxError; only the imports may move.
- cloud_settings.py was re-added again by the same port (see the Desk boot entry).
Query builder (frappe/database/query.py)
- Engine.get_query() initialises is_aggregate_query / _grouped_queries before build:       -> HERE (TestDokosQueryEngineAggregateState)
  the Postgres order-by normalisation (backport !9146) reads both, also when the query
  has no GROUP BY. Origin: the link-alias port (PR #44918, dokos/dodock!12109) resolved
  its -Xtheirs conflict by swapping both lines for upstream's link_table_* init:
  every Postgres query with an ORDER BY then raised AttributeError.
Mailing list sync cancellation (v5: plain RQ jobs, no Background Task DocType)
- Email Group sync listing / stale marking / cancellation work on the sync's RQ job       -> HERE (TestDokosEmailGroupSyncCancellationUsesRq)
  (background_task_id = f"email_group_sync::{log}"), never on `Background Task`, which
  only exists on develop. Origin: the develop -> v5-dev backport of dokos/dodock!12110
  (dokos/dodock!12150, -Xtheirs) pasted develop's Background Task queries, a lone
  background_task.py controller and the develop-only CSV import task endpoints in:
  every mailing list dashboard poll then hit a missing table.
- Every DocType controller ships with its DocType JSON (no orphan <name>.py).             -> HERE (TestDokosEmailGroupSyncCancellationUsesRq)
- patches.txt only uses sections this branch's patch_handler reads. The same backport    -> HERE (TestDokosEmailGroupSyncCancellationUsesRq)
  pasted develop's [post_fixture_sync] section, which v5 skips without a word.
SBOM (frappe/utils/sbom/spdx.py)
- An app's repository purl is "pkg:gitlab/<owner>/<repo>@<commit>", not "pkg:github/":    -> HERE (TestDokosSBOMGitLabPurl)
  the fork's parse_github_url() matches gitlab.com URLs only. Origin: the SBOM port
  (PR #46772, dokos/dodock!12839) labelled every GitLab-hosted Dokos app as GitHub.
Email Account auto-replies (frappe/email/doctype/email_account/email_account.py)
- send_auto_reply() skips no-reply/bounce senders, "Re:"/"RE :"/"AW:" subjects and        -> dokos_specificities/email_auto_reply.py
  automatic mails, Precedence: list and List-Id included (upstream's is_auto_submitted()     (TestDokosAutoReplyFilters)
  auto-replies to lists). The backport of frappe#48224 (dokos/dodock!13524, -Xtheirs)     + test_email_account.py
  deleted the fork's tests for these filters.                                               (test_no_auto_reply_to_*)
- QueueBuilder sets List-Unsubscribe to reply_to when add_unsubscribe_link is on. The     -> dokos_specificities/email_auto_reply.py
  backport of frappe#48289 (dokos/dodock!13555, -Xtheirs) deleted it with the old            (TestDokosListUnsubscribeHeader)
  In-Reply-To block it followed, and the fork's auto-reply tests again.
Fork tests clobbered by the service-aware test port (PR #48312, dokos/dodock!13600, -Xtheirs)
- get_token() answers 400 invalid_client, with no Error Log, to a client_credentials       -> test_oauth20.py
  request carrying no credentials. The port deleted the fork's test for it.                  (test_token_request_without_client_credentials_is_rejected)
- test_multi_queue_burst_consumption_worker_pool stays skipped ("@dokos: Not working       -> inline @dokos in
  in CI"); requires_test_service(BACKGROUND_WORKER) replaced the skip.                        frappe/core/doctype/rq_job/test_rq_job.py
Fork code clobbered by the SQLite minor fixes port (PR #48510, dokos/dodock!13732, -Xtheirs)
- frappe.tests.utils.wait_for_job() (fork helper, dokos/dodock 6599b683a7a) was deleted   -> HERE (TestDokosWaitForJobHelper)
  while test_email_oauth.py still imports it: the whole module failed to import. Upstream
  only wanted it to return at once when the run declares no background worker.
Fork code clobbered by the SQLite hardening port (PR #48387, dokos/dodock!13642, -Xtheirs)
- frappe.model.document.get_docs() and its helpers were deleted while frappe/__init__.py  -> dokos_specificities/document_model.py
  still imports get_docs: `import frappe` failed.
- execute_job() drops frappe.local.job after an inline (is_async=False) job.              -> HERE (TestDokosJobLanguageResolution)
- SQLiteSearch._set_pragmas() sets PRAGMA busy_timeout so a concurrent indexer waits     -> HERE (TestDokosSQLiteSearchBusyTimeout)
  instead of failing with "database is locked".
- TestFrappeClientPostProcess (remote message kept when only exc_type is returned).       -> test_frappe_client.py
Fork code clobbered by the SQLite query builder port (PR #48383, dokos/dodock!13644, -Xtheirs)
- Month/Quarter/Year/MonthName lost their postgres branches when upstream added SQLite    -> HERE (TestDokosPostgresDatePartFunctions)
  ones. The fork's _PostgresIntDatePart cast now lives in upstream's _IntegerDatePart.
- frappe.desk.form.utils imported _follow_document again (add_comment NameError).         -> HERE (TestDokosFollowDocumentThrow)
- test_update_fields was re-enabled (Event has no Repeat On field in Dodock).            -> commented out in test_global_search.py
Fork code clobbered by the SQLite sequences port (PR #48517, dokos/dodock!13730, -Xtheirs)
- create_missing_sequences() starts a recreated sequence after the highest *numeric*     -> HERE (TestDokosMissingSequenceNumericSeed)
  name (_get_max_numeric_name), so a legacy varchar name like "stock" no longer wins      + test_sequence.py
  MAX(name). The port deleted the helper while its call stayed (NameError) and deleted      (test_create_missing_sequences_ignores_non_numeric_names)
  the fork's test for it.
"""

import inspect
import io
import json
import os
import re
import tempfile
import textwrap
from collections import Counter
from pathlib import Path
from typing import ClassVar
from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.commands.translate import commands as translate_commands
from frappe.coverage import STANDARD_EXCLUSIONS, get_app_coverage_config
from frappe.desk.doctype.todo.todo import ToDo
from frappe.email.doctype.email_group import email_group_service
from frappe.email.doctype.email_group.email_group_resolver import (
	get_document_memberships,
	preview_candidates,
)
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.model.document import _get_extended_class, get_controller
from frappe.tests.classes import IntegrationTestCase
from frappe.tests.dokos_specificities.desk_ui import (
	TestDokosAttachFieldFileFolder,
	TestDokosDocumentationLinksPointAtDokos,
	TestDokosEmailSidebarMailingList,
	TestDokosGanttViewSpecificities,
	TestDokosLinkClearButtonFocusable,
	TestDokosQueryReportTabulatorAndCsv,
)
from frappe.tests.dokos_specificities.document_model import TestDokosDocumentModelMerge
from frappe.tests.dokos_specificities.email_auto_reply import (
	TestDokosAutoReplyFilters,
	TestDokosListUnsubscribeHeader,
)
from frappe.tests.dokos_specificities.email_groups import (
	TestDokosContactCommunicationPreferences,
	TestDokosEmailGroupNatureLock,
	TestDokosEmailGroupSendingPreferences,
	TestDokosEmailGroupSourcesDisplay,
	TestDokosEmailGroupUnsubscribeEndpoint,
	TestDokosEmailQueueMailingListEligibility,
)
from frappe.tests.dokos_specificities.role_migration import TestDokosRoleDeskSettingsMigration
from frappe.tests.utils import FrappeTestCase
from frappe.translate import print_language
from frappe.utils.formatters import format_value

# TestDokosWebFormRequestKeyPort exercises the "manage-events" Web Form, which lives in the
# Web Form DocType's test_records.json, not here. CI splits the suite by file
# (run-parallel-tests) and preloads only the dependencies each file declares, so without this
# the record simply does not exist when this module runs in a chunk of its own — the same
# declaration is what gets it created for
# frappe/website/doctype/web_form/test_web_form.py.
EXTRA_TEST_RECORD_DEPENDENCIES = ["Web Form"]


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


class TestDokosDesktopAvatarButton(FrappeTestCase):
	"""The desktop launcher's user menu stays a labelled <button>, reachable by keyboard.

	version-16-hotfix still ships ``<div class="desktop-avatar">``; the Desktop Icons grid
	port (PR #43811) resolved desktop.html to upstream's side and reverted the backported
	accessible button (49048a8f2a6, "feat: user menu made accessible").
	"""

	def test_avatar_is_a_labelled_button(self):
		html = Path(frappe.get_app_path("frappe")) / "desk/page/desktop/desktop.html"
		source = html.read_text(encoding="utf-8")

		self.assertRegex(
			source,
			r'<button class="desktop-avatar[^"]*"[^>]*aria-label=',
			"The desktop user menu must open from a <button> with an aria-label, "
			"not a bare <div> (backport 49048a8f2a6).",
		)
		self.assertNotIn('<div class="desktop-avatar"', source)
		self.assertIn("@dokos", source, "@dokos marker on the desktop avatar button was dropped.")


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


class TestDokosBootGoogleMapsEnabled(FrappeTestCase):
	"""@dokos: get_bootinfo() must send ``is_google_maps_enabled``.

	address.js, geolocation.js and map_view.js read ``frappe.boot.is_google_maps_enabled`` to
	turn on the Google Maps integration. Upstream has no such key, and the line sits in the
	hunk where upstream keeps adding boot keys, so ports drop it (#45204 put ``is_v2_site`` in
	its place). Nothing fails when it goes; the maps just stop.
	It must be a bool: ``Google Settings.api_key`` is a Data field, so ``enable and api_key``
	would send the raw key to the browser.
	"""

	def test_bootinfo_carries_google_maps_flag(self):
		from frappe.boot import get_bootinfo

		frappe.db.set_single_value("Google Settings", {"enable": 1, "api_key": "guard-key"})
		self.addCleanup(frappe.db.rollback)

		# a bool, not the key: the boot payload goes to every desk user
		self.assertIs(get_bootinfo().get("is_google_maps_enabled"), True)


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

	def test_desk_js_only_calls_existing_desktop_endpoints(self):
		"""@dokos: every `frappe.desk.desktop.*` method the desk JS calls must exist and be whitelisted.

		The fork used to expose `get_workspace_sidebar_items`; the version-16-polished port
		(#43291, !11448) moved to upstream's `get_workspaces` and the boot payload, but left
		workspace.js calling the old name — the workspace page would 404 on load. Instead of
		pinning one name, pin the invariant that broke: no client call to a missing endpoint.
		"""
		from frappe.desk import desktop

		js_root = Path(frappe.get_app_path("frappe")) / "public/js"
		called = set()
		for path in js_root.rglob("*.js"):
			if "/lib/" in str(path) or path.name.endswith(".min.js"):
				continue
			called.update(
				re.findall(r"[\"']frappe\.desk\.desktop\.([a-z_]+)[\"']", path.read_text(encoding="utf-8"))
			)

		self.assertTrue(called, "the desk JS should reach frappe.desk.desktop at least once")
		for name in sorted(called):
			fn = getattr(desktop, name, None)
			self.assertIsNotNone(
				fn, f"@dokos: desk JS calls frappe.desk.desktop.{name}, which no longer exists."
			)
			self.assertTrue(
				fn in frappe.whitelisted,
				f"@dokos: frappe.desk.desktop.{name} is called from the desk JS but is not whitelisted.",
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

		# get_workspaces() -> {"pages": [...]}; load_desktop_data indexes it.
		self.assertIn("pages", bootinfo.workspaces)
		# upstream's per-module sidebar payload replaced the fork's `workspace_sidebar_item` (#43291)
		self.assertIsInstance(bootinfo.module_sidebars, dict)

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


class TestDokosHooksIdentity(FrappeTestCase):
	"""@dokos: the head of hooks.py is the fork's identity, not upstream's.

	``app_title`` / ``app_publisher`` / ``source_link`` / ``app_logo_url`` /
	``develop_version`` / ``app_home`` / ``app_email`` sit in one block at the top of
	hooks.py. An upstream port that changes a single one of them is written against
	upstream's block, and the conflict resolution takes all of it: #44311 (backport #44321,
	MR !11737) only moved upstream's ``app_home`` from "/app/build" to "/desk/build", and
	arrived with Frappe's logo (``frappe-framework-logo.svg``), Frappe's ``develop_version``
	("15.x.x-develop") and a landing route into the Build workspace. The lines carried no
	marker, and nothing fails: the Frappe logo ships in the tree too.

	``app_home`` is "/app" because Dodock has no dedicated landing workspace: the framework
	tile falls back to the desk itself when the user's dock opens nothing.
	"""

	def test_identity_block_is_dodock(self):
		from frappe import hooks

		for name, expected in (
			("app_title", "Dodock"),
			("app_publisher", "Dokos SAS"),
			("source_link", "https://gitlab.com/dokos/dodock"),
			("app_logo_url", "/assets/frappe/images/dodock-logo.svg"),
			("develop_version", "6.x.x-develop"),
			("app_home", "/app"),
			("app_email", "hello@dokos.io"),
		):
			self.assertEqual(
				getattr(hooks, name),
				expected,
				f"@dokos: hooks.py `{name}` is no longer the fork's value. A port took "
				"upstream's identity block (see #44311).",
			)

	def test_the_logo_ships_and_reaches_the_apps_screen(self):
		from frappe import hooks

		logo = Path(frappe.get_app_path("frappe")) / "public/images/dodock-logo.svg"
		self.assertTrue(logo.is_file(), "@dokos: dodock-logo.svg is gone from public/images.")

		[tile] = hooks.add_to_apps_screen
		self.assertEqual(tile["logo"], "/assets/frappe/images/dodock-logo.svg")
		self.assertEqual(tile["title"], "Administration")
		self.assertEqual(tile["route"], "/desk")


class TestDokosPermissionHooksResolve(FrappeTestCase):
	"""@dokos: every permission hook path in hooks.py must point at a function on this branch.

	A develop -> v5-dev backport resolves the hooks.py conflict to the develop side, which
	can register hooks for functions that only exist on develop (!12275 brought develop's
	"Report" hooks). hooks.py imports nothing, so the module loads fine; the broken path only
	raises when ``frappe.get_attr`` runs it, i.e. on every list query or permission check of
	that DocType.
	"""

	def test_permission_hook_paths_resolve(self):
		from frappe import hooks

		for hook_name in ("permission_query_conditions", "has_permission"):
			for doctype, paths in getattr(hooks, hook_name).items():
				for path in paths if isinstance(paths, list) else [paths]:
					with self.subTest(hook=hook_name, doctype=doctype, path=path):
						try:
							frappe.get_attr(path)
						except Exception as e:
							self.fail(
								f"@dokos: hooks.py {hook_name}[{doctype!r}] -> {path} does not "
								f"resolve ({e!r}). A backport carried a develop-only hook."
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

	The *next* datatable bump (#41182) reproduced the clobber exactly: the cherry-pick
	committed upstream's whole manifest with literal conflict markers and the follow-up
	"resolve merge conflicts" commit just deleted the markers, keeping the datatable bump
	and reverting everything else. That instance also revealed two specificities this
	guard did not yet cover, because they are *downgrades* rather than removals — the dep
	is present in both manifests, only the version differs, so a presence check sees
	nothing wrong:
	  - ``frappe-gantt`` reverted ``^1.2.1`` -> upstream's ``^0.6.0``. ``gantt_view.js``
	    loads ``frappe-gantt/dist/frappe-gantt.umd.js``, a file only 1.x ships (0.6.x
	    ships ``frappe-gantt.min.js``) -> the Gantt view 404s on its own asset.
	  - the ``esbuild-plugin-vue3/esbuild`` resolution, which forces the nested esbuild
	    the vue3 plugin pulls in up to the version the fork builds against.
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

	def test_package_keeps_dodock_metadata(self):
		pkg = self._load_package_json()
		self.assertEqual(pkg["repository"]["url"], "git+https://gitlab.com/dokos/dodock.git")
		self.assertEqual(pkg["author"], "Dokos SAS")
		self.assertEqual(pkg["bugs"]["url"], "https://gitlab.com/dokos/dokos/issues")
		self.assertEqual(pkg["homepage"], "https://dokos.io")

	def test_fork_specific_dependencies_present(self):
		pkg = self._load_package_json()
		deps = pkg.get("dependencies", {})
		for dep, used_by in (
			("@fullcalendar/resource", "calendar.bundle.js"),
			("@fullcalendar/resource-timeline", "calendar.bundle.js"),
			("@fullcalendar/resource-timegrid", "calendar.bundle.js"),
			("@fullcalendar/adaptive", "calendar.bundle.js"),
			# The whole @editorjs plugin suite, not a sample of it: #41182 dropped all
			# ten at once, and a guard that checks two of them still passes on a
			# manifest missing the other eight.
			("@editorjs/delimiter", "block_editor/tools/index.js"),
			("@editorjs/header", "block_editor/tools/index.js"),
			("@editorjs/image", "block_editor/tools/image.js"),
			("@editorjs/inline-code", "block_editor/tools/index.js"),
			("@editorjs/list", "block_editor/tools/index.js"),
			("@editorjs/marker", "block_editor/tools/index.js"),
			("@editorjs/paragraph", "block_editor/tools/index.js"),
			("@editorjs/raw", "block_editor/tools/index.js"),
			("@editorjs/table", "block_editor/tools/table.js"),
			("@editorjs/underline", "block_editor/tools/index.js"),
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

	def test_esbuild_plugin_vue3_resolution_present(self):
		# Forces the esbuild that esbuild-plugin-vue3 pulls in transitively up to the
		# version the fork builds against; without it the plugin resolves its own much
		# older esbuild and the desk bundles are built by two different compilers.
		pkg = self._load_package_json()
		self.assertIn(
			"esbuild-plugin-vue3/esbuild",
			pkg.get("resolutions", {}),
			"@dokos: the 'esbuild-plugin-vue3/esbuild' resolution was dropped from "
			"package.json — the vue3 plugin falls back to its own pinned esbuild. "
			"Upstream ships no 'resolutions' block at all, so every wholesale manifest "
			"port deletes this one along with '**/sass'.",
		)

	def test_frappe_gantt_major_version_not_downgraded(self):
		# gantt_view.js loads "frappe-gantt/dist/frappe-gantt.umd.js" — a dist file that
		# only frappe-gantt 1.x ships (0.6.x ships frappe-gantt.min.js). Upstream frappe
		# is still on ^0.6.0, so a manifest clobber *downgrades* rather than removes the
		# dep: it stays in "dependencies" and every presence check keeps passing while
		# the Gantt view 404s on its own asset. Assert the major version, not presence.
		pkg = self._load_package_json()
		spec = pkg.get("dependencies", {}).get("frappe-gantt")
		self.assertIsNotNone(spec, "@dokos: 'frappe-gantt' missing from package.json.")
		match = re.search(r"(\d+)", spec)
		self.assertIsNotNone(match, f"@dokos: unparseable frappe-gantt version spec {spec!r}.")
		self.assertGreaterEqual(
			int(match.group(1)),
			1,
			f"@dokos: 'frappe-gantt' was downgraded to {spec} — upstream's ^0.6.0 does not "
			"ship dist/frappe-gantt.umd.js, which gantt_view.js loads by path, so the Gantt "
			"view breaks. A manifest clobber reverts this silently (the dep is still there).",
		)

	def test_browser_sentry_not_reintroduced(self):
		# The fork disables browser-side Sentry (boot.py no longer sends sentry_dsn) and
		# does not ship the SDK. Upstream's manifest lists "@sentry/browser", so every
		# wholesale manifest port (#43238 was the latest) silently re-adds the telemetry dep.
		pkg = self._load_package_json()
		sentry = sorted(d for d in pkg.get("dependencies", {}) if d.startswith("@sentry/"))
		self.assertEqual(
			sentry,
			[],
			f"@dokos: {sentry} re-added to package.json — the fork does not ship browser "
			"Sentry; this means upstream's manifest was pasted over the fork's.",
		)

	def test_every_dependency_spec_is_locked(self):
		# The datatable 1.21.3 bump #44482 clobbered the manifest a fourth time, and
		# also reverted versions no presence check sees: highlight.js ^11.11.1 -> ^10.4.1,
		# the exact vue / vue-router / pinia / sass pins -> upstream's caret ranges.
		# The port only touches yarn.lock for the bumped package, so every reverted spec
		# has no yarn.lock entry. Assert that each spec resolves in the lockfile.
		pkg = self._load_package_json()
		lock = (Path(frappe.get_app_path("frappe")).parent / "yarn.lock").read_text(encoding="utf-8")
		locked = {
			key.strip().strip('"')
			for line in lock.splitlines()
			if line.endswith(":") and not line.startswith((" ", "#"))
			for key in line[:-1].split(",")
		}
		unlocked = [
			f"{name}@{spec}"
			for section in ("dependencies", "devDependencies", "optionalDependencies")
			for name, spec in pkg.get(section, {}).items()
			if f"{name}@{spec}" not in locked
		]
		self.assertEqual(
			unlocked,
			[],
			f"@dokos: {unlocked} in package.json have no yarn.lock entry — the fork's "
			"version specs were replaced by upstream's (a manifest clobber), or a bump "
			"forgot to update yarn.lock.",
		)


class TestDokosUiPackageJson(FrappeTestCase):
	"""@dokos: ui/package.json survives an upstream "exports" hunk intact and parseable.

	The fork formats every JSON file with pre-commit's
	``pretty-format-json --no-sort-keys --indent=1``; upstream frappe formats
	``ui/package.json`` with prettier, i.e. two spaces. The content is otherwise
	identical, so the two files differ on *every* line — an upstream commit that only
	adds one subpath to ``exports`` therefore conflicts over the whole manifest, and the
	forktool checkout instructions resolve that with ``git checkout --theirs .``.

	What lands is upstream's re-indented manifest *followed by* the fork's leftover tail:
	a second copy of the export subpaths at the top level, then ``files`` / ``repository``
	/ ``dependencies`` / ``peerDependencies``, closed by a stray ``},``. That file is not
	JSON. ``check-json`` and prettier then abort on every other file in the commit (this
	is how the ConditionBuilder backport, dokos/dodock!10918, was caught), and vite cannot
	resolve any ``@framework/ui/<Subpath>`` import because ``exports`` is unreadable.

	Presence checks cannot see this: the keys are all still there, twice. Assert that the
	manifest parses, that the subpaths live inside ``exports``, that each one resolves to
	a file on disk, and that the file is byte-for-byte what the fork's own formatter emits.

	develop carries a richer counterpart of this class in
	``frappe/tests/dokos_specificities/build_manifests.py``; the extra guards there read
	fork specificities this branch's manifest does not have yet (the ``@tiptap/core`` /
	``reka-ui`` peers, the ``vitest`` dev dependency, the raised ``frappe-ui`` peer floor
	behind ``ui/src/experimental/List``). Only the two shared shape guards are meaningful
	here, so port a new guard across only once the specificity it reads exists on both
	lines. The four export-shape tests below have no develop counterpart yet.
	"""

	# Every subpath v5-dev's manifest exports. Sibling apps import these by name
	# (`@framework/ui/ListView`, `@framework/ui/vite`, …), so a port that drops one
	# breaks their build even though this manifest still parses. Extend it when a
	# port legitimately adds a subpath; never shrink it without a matching removal
	# upstream.
	FORK_EXPORT_SUBPATHS = (
		".",
		"./socket",
		"./FormLayout",
		"./ActivityTimeline",
		"./FileUpload",
		"./InviteUser",
		"./experimental/List",
		"./AutomationCanvas",
		"./AutomationBuilder",
		"./ListView",
		"./SortBy",
		"./Filter",
		"./ConditionBuilder",
		"./QuickFilter",
		"./ColumnSettings",
		"./GroupBy",
		"./fields",
		"./utils",
		"./vite",
		"./*",
	)

	@classmethod
	def _ui_manifest_path(cls):
		return Path(frappe.get_app_path("frappe")).parent / "ui" / "package.json"

	def _load_ui_package_json(self):
		text = self._ui_manifest_path().read_text(encoding="utf-8")
		try:
			return json.loads(text)
		except json.JSONDecodeError as e:
			self.fail(
				f"@dokos: ui/package.json is not valid JSON ({e}) — an upstream 'exports' "
				"hunk was resolved by appending upstream's whole manifest over the fork's, "
				"leaving the fork's tail dangling after the closing brace. Rebuild the file "
				"from the fork's version plus the single subpath the port actually adds."
			)

	def test_manifest_is_valid_json(self):
		self.assertIsInstance(self._load_ui_package_json(), dict)

	def test_export_subpaths_stay_inside_exports(self):
		# The duplicated block lands the subpaths at the top level of the manifest, next
		# to "name" and "dependencies", where nothing reads them.
		pkg = self._load_ui_package_json()
		stray = sorted(k for k in pkg if k.startswith("."))
		self.assertEqual(
			stray,
			[],
			f"@dokos: ui/package.json declares export subpaths {stray} at the top level "
			"instead of inside 'exports' — the manifest was merged with a duplicated "
			"exports block.",
		)

	def test_every_export_subpath_resolves(self):
		pkg = self._load_ui_package_json()
		exports = pkg.get("exports", {})
		self.assertIn(
			"./ConditionBuilder",
			exports,
			"@dokos: the './ConditionBuilder' export was dropped from ui/package.json — "
			"`import ... from '@framework/ui/ConditionBuilder'` stops resolving.",
		)
		ui_dir = self._ui_manifest_path().parent
		for subpath, entry in exports.items():
			if "*" in subpath:
				# The "./*" catch-all points at a directory glob, not a file.
				continue
			# An export is a conditions object or, like the desk islands' "./island/Island.vue", a bare path.
			targets = entry.items() if isinstance(entry, dict) else [("default", entry)]
			for kind, target in targets:
				self.assertTrue(
					(ui_dir / target).exists(),
					f"@dokos: ui/package.json export '{subpath}' ({kind}) points at "
					f"'{target}', which does not exist — the subpath cannot resolve.",
				)

	def test_exports_only_holds_subpaths(self):
		# PR #43664's port nested a `peerDependencies` block inside "exports": still
		# valid JSON, but Node reads it as a (nonsensical) conditional export and the
		# real peers never see the new entry.
		exports = self._load_ui_package_json().get("exports", {})
		stray = sorted(k for k in exports if not k.startswith("."))
		self.assertEqual(
			stray,
			[],
			f"@dokos: ui/package.json 'exports' contains non-subpath keys {stray} — a "
			"top-level manifest section was merged into the exports map.",
		)

	def test_fork_export_subpaths_present(self):
		exports = self._load_ui_package_json().get("exports", {})
		missing = [s for s in self.FORK_EXPORT_SUBPATHS if s not in exports]
		self.assertEqual(
			missing,
			[],
			f"@dokos: ui/package.json dropped the export subpaths {missing} — "
			"`import ... from '@framework/ui/<Subpath>'` stops resolving in every app "
			"that uses them. Rebuild the manifest from the fork's version plus the "
			"upstream PR's own ui/package.json hunk.",
		)

	def test_manifest_keeps_the_one_space_indent(self):
		# `.pre-commit-config.yaml` runs pretty-format-json with --no-sort-keys
		# --no-ensure-ascii --indent=1 over every JSON file in the repo. Upstream's
		# 2-space prettier output fails that hook, and the next contributor's pre-commit
		# run reformats the whole file — reproducing the every-line conflict that caused
		# the clobber in the first place.
		path = self._ui_manifest_path()
		text = path.read_text(encoding="utf-8")
		expected = json.dumps(self._load_ui_package_json(), indent=1, ensure_ascii=False) + "\n"
		self.assertEqual(
			text,
			expected,
			"@dokos: ui/package.json is not formatted the way the fork's pre-commit "
			"`pretty-format-json --no-sort-keys --indent=1` writes it (upstream uses "
			"prettier's 2 spaces). Reformat it, or the next upstream 'exports' hunk "
			"conflicts over every line again.",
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

	def test_sentry_sdk_pinned_to_2x(self):
		# frappe/utils/sentry.py calls sentry_sdk.get_current_scope / new_scope /
		# get_client, which only exist in sentry-sdk 2.x. Upstream version-16 still
		# pins 1.45.1, so v16 backports touching pyproject.toml revert the pin (#48371).
		pyproject = self._read_pyproject()
		self.assertRegex(
			pyproject,
			r'"sentry-sdk~=[\d.]+",\s*#\s*@dokos',
			"@dokos: the '# @dokos' marker on the 'sentry-sdk' pin was dropped.",
		)
		match = re.search(r'"sentry-sdk~=(\d+)', pyproject)
		self.assertIsNotNone(match, "@dokos: 'sentry-sdk' dependency missing from pyproject.toml.")
		self.assertGreaterEqual(
			int(match.group(1)),
			2,
			"@dokos: 'sentry-sdk' was downgraded below 2.x — frappe/utils/sentry.py needs the 2.x API.",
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


class TestDokosLoginLinkForm(FrappeTestCase):
	"""@dokos: the email login link form keeps the fork's error message.

	The v16 backport #48724 only had to add ``redirect_to`` here, but its conflict was resolved
	to upstream's redesigned check, whose "Invalid Email." message has no French translation.
	"""

	def test_login_link_form_keeps_fork_message_and_sends_redirect(self):
		js = (Path(frappe.get_app_path("frappe")) / "templates/includes/login/login.js").read_text(
			encoding="utf-8"
		)
		handler = js.split('args.cmd = "frappe.www.login.send_login_link";', 1)[1].split("login.call(", 1)[0]
		self.assertIn("args.redirect_to", handler)
		self.assertIn("Valid Login id required.", handler)
		self.assertNotIn("Invalid Email.", handler)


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
		# the redesign renders the error in a red banner, so `indicator` is no longer read; the
		# object payload's message and its "Send me a new link" action still are
		for needle in (
			"show_error_banner_with_action(responseJSON.message)",
			"message.message",
			"message.primary_action",
		):
			self.assertIn(
				needle,
				html,
				f"@dokos: update-password.html's 410 handler must read '{needle}' — the dokos "
				"payload is an object {message, indicator, primary_action}, not a plain string.",
			)


class TestDokosChildPermissionQueryFilters(FrappeTestCase):
	"""child_permission_query_conditions hooks receive the query filters (see catalog)."""

	HOOK = "frappe.email.doctype.email_group_member_source.email_group_member_source.get_permission_query_conditions"

	def _build(self, **kwargs):
		calls = []

		def fake_hook(user=None, filters=None):
			calls.append(filters)
			return "1 = 0"

		with patch(self.HOOK, side_effect=fake_hook):
			query = frappe.qb.get_query(
				"Email Group Member Source",
				fields=["name"],
				parent_doctype="Email Group Member",
				ignore_permissions=False,
				**kwargs,
			)
		return calls, query.get_sql()

	def test_hook_receives_query_filters(self):
		calls, sql = self._build(filters={"parent": "EGM-guard"})
		self.assertEqual(calls, [{"parent": "EGM-guard"}])
		self.assertIn("(1 = 0)", sql)

	def test_hook_receives_no_filters_with_or_filters(self):
		calls, _sql = self._build(filters={"parent": "EGM-guard"}, or_filters={"origin_type": "Manual"})
		self.assertEqual(calls, [None])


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


class TestDokosPostgresSchemaScopedQueries(FrappeTestCase):
	"""@dokos: information_schema lookups are scoped to the site *schema* on postgres.

	The fork lets a site pick its postgres schema through ``db_schema`` in site_config
	(origin ``2c2d5009da``, hardened by dokos/dodock!9146), so several dokos sites can live
	in one database. "The site's own tables" is therefore ``frappe.db.db_schema`` — not
	``cur_db_name``, which is identical for all of them. Upstream frappe has no such notion,
	so every port in this area is written against a one-schema-per-database model.

	Two untagged shapes carry the specificity:

	* ``build_table_count_cache()`` branches per dialect. On postgres the query builder
	  rewrites ``information_schema.tables`` to ``pg_stat_all_tables`` (``schema_translation``
	  in frappe/query_builder/builder.py) and ``table_name``/``table_rows`` to
	  ``relname``/``n_tup_ins``; that relation is filtered on ``schemaname``. Collapsing the
	  branches into a single ``table_schema`` filter is not a simplification — the column does
	  not exist there, and the query runs on every login (PR #43067's own
	  "login fails on postgres while building table counts").
	* ``PostgresDatabase`` keeps its own ``get_db_table_columns`` / ``get_column_type``.
	  PR #43067 (dokos/dodock!11103) added ``table_schema == self.cur_db_name`` to the *base*
	  ``Database`` implementations, which makes the postgres overrides look redundant. Dropping
	  them would read columns from whichever schema happens to own a table of that name — or
	  from none at all, raising ``TableMissingError`` — and nothing fails on MariaDB.
	"""

	@staticmethod
	def _table_count_sql(db_type):
		"""Run the real build_table_count_cache() against a dialect.

		Return the SQL with its bound parameters inlined — the query builder parameterizes
		literals, so the schema/database name only shows up in ``params``.
		"""
		from frappe.cache_manager import build_table_count_cache
		from frappe.query_builder.builder import MariaDB, Postgres

		captured = []

		def fake_sql(query, params=None, *args, **kwargs):
			sql = str(query)
			for key, value in (params or {}).items():
				sql = sql.replace(f"%({key})s", repr(value))
			captured.append(sql)
			return []

		db = frappe.local.db
		with (
			patch.object(db, "db_type", db_type),
			patch.object(db, "db_schema", "alt_schema", create=True),
			patch.object(db, "cur_db_name", "site_db", create=True),
			patch.object(db, "sql", fake_sql),
			patch.object(frappe.local, "qb", Postgres if db_type == "postgres" else MariaDB),
		):
			try:
				build_table_count_cache()
			finally:
				# the run above cached an empty dict; get_table_with_counts() rebuilds on falsy,
				# but leave no stale key behind for the rest of the suite
				frappe.cache.delete_value("information_schema:counts")

		return captured[0] if captured else ""

	def test_table_count_cache_scopes_postgres_by_schema(self):
		sql = self._table_count_sql("postgres")

		self.assertIn(
			"pg_stat_all_tables",
			sql,
			"@dokos: on postgres the table-count query must go through the query builder's "
			"information_schema.tables -> pg_stat_all_tables translation.",
		)
		self.assertIn(
			"schemaname",
			sql,
			"@dokos: the postgres table-count query must filter on schemaname so a site only "
			"counts the tables of its own db_schema.",
		)
		self.assertIn(
			"alt_schema",
			sql,
			"@dokos: the postgres table-count filter must use frappe.db.db_schema, not the "
			"database name — several dokos sites share one database.",
		)
		self.assertNotIn(
			"table_schema",
			sql,
			"@dokos: pg_stat_all_tables has no table_schema column; filtering on it makes every "
			"login fail on postgres.",
		)

	def test_table_count_cache_scopes_mariadb_by_database(self):
		sql = self._table_count_sql("mariadb")

		self.assertIn("information_schema", sql)
		self.assertIn(
			"table_schema",
			sql,
			"@dokos: on MariaDB the table-count query must stay scoped to the site database.",
		)
		self.assertIn("site_db", sql)
		self.assertNotIn(
			"schemaname",
			sql,
			"@dokos: schemaname is the postgres/pg_stat_all_tables column; MariaDB must keep "
			"information_schema.tables.table_schema.",
		)

	def test_postgres_keeps_its_schema_scoped_column_lookups(self):
		from frappe.database.database import Database
		from frappe.database.postgres.database import PostgresDatabase

		for method in ("get_db_table_columns", "get_column_type"):
			pg_impl = getattr(PostgresDatabase, method, None)
			self.assertIsNotNone(pg_impl, f"@dokos: PostgresDatabase.{method} must exist.")
			self.assertIsNot(
				pg_impl,
				getattr(Database, method, None),
				f"@dokos: PostgresDatabase must keep its own {method}; the base one scopes "
				"information_schema by cur_db_name, which is the *database*, not the site's "
				"db_schema.",
			)

			source = inspect.getsource(pg_impl)
			self.assertIn(
				"self.db_schema",
				source,
				f"@dokos: PostgresDatabase.{method} must scope information_schema on self.db_schema.",
			)
			self.assertNotIn(
				"cur_db_name",
				source,
				f"@dokos: PostgresDatabase.{method} must not fall back to cur_db_name — every "
				"site sharing the database would answer for the others.",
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

	def test_subject_visibility_uses_the_dokos_channel_name(self):
		"""`subject` must be shown/mandatory for the fork's channel, not upstream's 'Slack'.

		The channel *option* guard above only covers the Select options; the `subject` field's
		own depends_on / mandatory_depends_on names the channel too. The v16 notification-panel
		port (PR #41513) pasted upstream's `in_list(['Email', 'Slack'], doc.channel)` over the
		fork's list — 'Slack' is not a channel here, so Subject silently disappeared (and stopped
		being mandatory) on every "External Collaboration Tool" notification.
		"""
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		subject = next(f for f in meta["fields"] if f.get("fieldname") == "subject")

		for prop in ("depends_on", "mandatory_depends_on"):
			expression = subject.get(prop) or ""
			self.assertIn(
				"External Collaboration Tool",
				expression,
				f"@dokos: Notification.subject.{prop} must name the fork's "
				f"'External Collaboration Tool' channel, got {expression!r}.",
			)
			self.assertNotIn(
				"'Slack'",
				expression,
				f"@dokos: Notification.subject.{prop} names upstream's 'Slack' channel, which "
				"does not exist in the fork — Subject is hidden for every webhook notification.",
			)

	def test_message_section_keeps_the_dokos_visibility_rule(self):
		"""The Message section stays collapsible and hidden until document_type + event are set.

		Origin: b9658f877d "fix(notification): show alert fields after setting document type".
		The v16 port replaced the whole rule with upstream's `doc.channel != 'System
		Notification'`, so the Message section reappeared on a blank new Notification.
		"""
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		message_sb = next(f for f in meta["fields"] if f.get("fieldname") == "message_sb")

		self.assertTrue(
			message_sb.get("collapsible"),
			"@dokos: the Notification 'Message' section must stay collapsible.",
		)
		expression = message_sb.get("depends_on") or ""
		self.assertIn(
			"doc.document_type && doc.event",
			expression,
			"@dokos: the Notification 'Message' section must stay hidden until both "
			f"document_type and event are set, got {expression!r}.",
		)

	def test_system_notification_subject_stays_reachable(self):
		"""System Notification rules can see and must fill Subject, inside the fork's Message section.

		Upstream PR #43573 removed Notification.notification_title / notification_message: Subject
		is now the in-app headline and the autoname source. Upstream drops its Message section
		rule; the fork keeps its own (document_type + event), so it must not re-add the old
		`doc.channel != 'System Notification'` clause — Subject would be mandatory but hidden.
		"""
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		fields = {f.get("fieldname"): f for f in meta["fields"]}

		for prop in ("depends_on", "mandatory_depends_on"):
			self.assertIn(
				"'System Notification'",
				fields["subject"].get(prop) or "",
				f"@dokos: Notification.subject.{prop} must include the 'System Notification' channel.",
			)
		self.assertNotIn(
			"System Notification",
			fields["message_sb"].get("depends_on") or "",
			"@dokos: the Message section holds Subject, the only headline of a System "
			"Notification rule — it must not be hidden for that channel.",
		)

	def test_message_type_keeps_the_dokos_editors(self):
		"""`message_type` keeps the fork's "Rich Text" and "Block Editor" editors.

		render() / validate() branch on "Block Editor" and the DF.Literal still lists both, but
		the options live only in the JSON. Upstream PR #43568 (dokos/dodock!11314) re-imported
		upstream's notification.json wholesale, leaving `Markdown / HTML / Plain Text`: existing
		Block Editor / Rich Text rules then fail Select validation on their next save.
		"""
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/notification/notification.json"
		meta = json.loads(path.read_text(encoding="utf-8"))
		message_type = next(f for f in meta["fields"] if f.get("fieldname") == "message_type")
		options = (message_type.get("options") or "").split("\n")
		for option in ("Rich Text", "Block Editor"):
			self.assertIn(
				option,
				options,
				f"@dokos: Notification.message_type must offer {option!r} — an upstream JSON "
				f"re-import dropped it, got {options!r}.",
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

	def test_get_print_and_attach_print_are_both_hooked(self):
		"""Each printing entry point must carry the decorator, not only the module.

		The certification hook treats attach_print on its own: it forces the certified PDF
		and records one emission per send, even when the e-mail queue rebuilds the
		attachment for every recipient. The print format builder backport (2a2f5b5e75a)
		dropped the decorator from attach_print while get_print kept it, so the source
		check above still passed. Builder and weasyprint attachments then skipped the
		hook, and a mail to three recipients recorded one original and two duplicatas.
		"""
		import ast
		import inspect

		from frappe.utils import print_utils

		tree = ast.parse(inspect.getsource(print_utils))
		hooked = {
			node.name
			for node in tree.body
			if isinstance(node, ast.FunctionDef)
			and any(
				isinstance(decorator, ast.Name) and decorator.id == "sas_hook_get_print"
				for decorator in node.decorator_list
			)
		}
		for function_name in ("get_print", "attach_print"):
			self.assertIn(
				function_name,
				hooked,
				f"@sas: {function_name} must be decorated with @sas_hook_get_print. "
				"certification_caisse hooks both functions, and attach_print is how a "
				"document is sent by e-mail.",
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


class TestDokosDataRetentionHandlersResolve(FrappeTestCase):
	"""@dokos: every hooks.py ``data_retention_handlers`` path resolves to a DataRetentionHandler.

	The handlers live next to the DocType they process (the User one in
	personal_data_deletion_request.py, origin 44e7f7a9a6d). The PR #48459 port resolved the
	import conflict in that module to the upstream side and dropped the DataRetentionHandler
	import, while ``class UserRetentionHandler(DataRetentionHandler)`` stayed: NameError on
	import, so Personal Data Deletion Requests and the User retention policy both failed.
	"""

	def test_data_retention_handler_paths_resolve(self):
		from frappe import hooks
		from frappe.core.doctype.data_retention_policy.data_retention_policy import DataRetentionHandler

		for doctype, path in hooks.data_retention_handlers.items():
			with self.subTest(doctype=doctype, path=path):
				try:
					handler = frappe.get_attr(path)
				except Exception as e:
					self.fail(
						f"@dokos: data_retention_handlers[{doctype!r}] -> {path} does not resolve ({e!r})."
					)
				self.assertTrue(issubclass(handler, DataRetentionHandler))


class TestDokosUserRetentionNoticeArgs(TestCase):
	"""@dokos: the User retention notice keeps the names it formats its arguments with.

	The PR #48605 port resolved the ``frappe.utils`` import conflict in
	personal_data_deletion_request.py to the upstream side and dropped ``format_date`` and
	``get_url``, which only UserRetentionHandler.get_notice_args (origin 44e7f7a9a6d) uses.
	"""

	def test_get_notice_args_formats_date_and_urls(self):
		from frappe.website.doctype.personal_data_deletion_request import (
			personal_data_deletion_request as pddr,
		)

		for name in ("format_date", "get_url"):
			self.assertTrue(hasattr(pddr, name), f"@dokos: {name} must stay imported in {pddr.__name__}")

		handler = pddr.UserRetentionHandler.__new__(pddr.UserRetentionHandler)
		with (
			patch.object(pddr, "get_url", side_effect=lambda path=None: f"https://site{path or ''}"),
			patch.object(pddr, "format_date", return_value="01-01-2027"),
		):
			args = handler.get_notice_args(frappe._dict(email="user@example.com"), "2027-01-01")
		self.assertEqual(
			args,
			{
				"email": "user@example.com",
				"host_name": "https://site",
				"deletion_date": "01-01-2027",
				"login_url": "https://site/login",
			},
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

	def test_add_comment_resolves_follow_document(self):
		# add_comment() auto-follows through the fork's follow_document(); the sqlite
		# backport #48385 (!13621) imported upstream's _follow_document instead, so a
		# comment by a user with follow_commented_documents raised NameError.
		import frappe.desk.form.utils as form_utils

		self.assertIn(
			"follow_document",
			vars(form_utils),
			"@dokos: frappe.desk.form.utils no longer imports follow_document, which "
			"add_comment() calls — commenting with auto-follow on raises NameError.",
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

	``set_user_lang()`` marks the resolution done; ``print_language()`` settles it *before*
	switching (upstream #43773), so the port's behaviour still applies *outside* an override. This guard fails if a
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

	def test_job_language_still_applies_around_print_language(self):
		"""The override is scoped to the block — the port's own behaviour (#40777) must still apply.

		print_language() settles the job user's language *before* switching (upstream #43773), so
		the resolution is never consumed while the print language is active: on exit the job is
		back in its user's language, not in whatever lang the worker booted with.
		"""
		self._user_languages({"job.user@example.com": "de"})
		self._pin_lang("en")
		self._in_a_job()

		with print_language("fr"):
			frappe._("Home")
			self.assertEqual(frappe.local.lang, "fr")

		self.assertEqual(
			frappe.local.lang,
			"de",
			"The job user's language must apply once the print-language override is over (#40777).",
		)
		frappe._("Home")
		self.assertEqual(frappe.local.lang, "de")

	def test_print_without_explicit_language_uses_the_job_users_language(self):
		"""attach_print(lang=None) in a worker must print in the job user's language (#43773)."""
		self._user_languages({"job.user@example.com": "de"})
		self._pin_lang("en")
		self._in_a_job()

		with print_language(None):
			self.assertEqual(
				frappe.local.lang,
				"de",
				"A print without an explicit language, rendered in a background job, must use the "
				"job user's language — not the language the worker booted with.",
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


class TestDokosFormTourButtonOnNewDoc(FrappeTestCase):
	"""@dokos: the "Show tour" action icon is surfaced on unsaved (new) documents.

	Origin 3ca38eee6b ("fix: Show tour button when document is new"). On a new document
	``Toolbar.refresh()`` calls ``page.hide_menu()``, so the "Show tour" entry added by
	``add_form_tour_menu_btn()`` is unreachable. Dokos therefore calls
	``add_form_tour_custom_btn()`` in that branch to surface the tour as a page action
	icon instead.

	The ft-pr-41116 port cherry-picked upstream's "refactor(form): remove dead print icon
	references" (f7ae70f3a4), which deleted the two genuinely-dead ``this.print_icon &&
	...`` lines from that same ``__islocal`` branch — and swept the adjacent
	``this.add_form_tour_custom_btn(); // @dokos`` call out with them. Upstream has no
	such method, so nothing looked wrong: the *definition* survived, no linter flagged it,
	no error was raised. The tour button simply stopped appearing on new documents.

	This is the "call site dropped, definition kept" shape, which a plain grep for the
	symbol cannot catch — the definition still matches. The guard below therefore asserts
	the *call site*, inside the ``__islocal`` branch specifically.
	"""

	@staticmethod
	def _balanced_block(source: str, anchor: str) -> str:
		"""Return the ``{...}`` block that opens right after ``anchor``, brace-matched."""
		start = source.index(anchor)
		open_brace = source.index("{", start)
		depth = 0
		for i in range(open_brace, len(source)):
			if source[i] == "{":
				depth += 1
			elif source[i] == "}":
				depth -= 1
				if depth == 0:
					return source[open_brace : i + 1]
		raise AssertionError(f"unbalanced braces after {anchor!r}")

	@property
	def _toolbar_source(self) -> str:
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/toolbar.js"
		return js.read_text(encoding="utf-8")

	def test_new_doc_branch_calls_form_tour_custom_btn(self):
		source = self._toolbar_source
		branch = self._balanced_block(source, "if (this.frm.doc.__islocal)")

		self.assertIn(
			"this.add_form_tour_custom_btn()",
			branch,
			"@dokos: Toolbar.refresh() must call add_form_tour_custom_btn() in the "
			"`__islocal` branch (origin 3ca38eee6b). The menu is hidden on new documents, "
			"so without this call the 'Show tour' entry is unreachable and the tour button "
			"disappears on new documents. Dropped by the ft-pr-41116 cherry-pick of "
			"'refactor(form): remove dead print icon references' (f7ae70f3a4).",
		)

	def test_form_tour_custom_btn_call_site_is_not_orphaned(self):
		"""The definition must have at least one caller — otherwise it is dead code."""
		source = self._toolbar_source

		self.assertIn(
			"add_form_tour_custom_btn() {",
			source,
			"@dokos: add_form_tour_custom_btn() must stay defined in toolbar.js.",
		)
		self.assertIn(
			"this.add_form_tour_custom_btn()",
			source,
			"@dokos: add_form_tour_custom_btn() is defined but never called — the "
			"customization is dead code and the tour button never renders on new documents.",
		)

	def test_call_site_carries_dokos_marker(self):
		source = self._toolbar_source
		call_lines = [line for line in source.splitlines() if "this.add_form_tour_custom_btn()" in line]
		self.assertTrue(call_lines, "no add_form_tour_custom_btn() call site found in toolbar.js.")
		self.assertTrue(
			any("@dokos" in line for line in call_lines),
			"@dokos: the add_form_tour_custom_btn() call site must keep its `// @dokos` marker "
			"so the next upstream port does not sweep it away as adjacent dead code again.",
		)


class TestDokosWebFormRequestKeyPort(FrappeTestCase):
	"""@dokos: the Web Form fork specificities that the request-key port (#39194) dropped.

	The port rewrote web_form.py / web_form.js / web_form_list.js / web_form.json against
	upstream's versions of those files. Five fork behaviours went out with the rewrite, and
	none of them is visible to a `@dokos` marker grep — three had no marker at all, and the
	two that did lost only their *call site*, not the tagged definition.
	"""

	@property
	def _web_form_py(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/web_form/web_form.py"
		return path.read_text(encoding="utf-8")

	@property
	def _portal_web_form_js(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/web_form/web_form.js"
		return path.read_text(encoding="utf-8")

	@property
	def _portal_web_form_list_js(self) -> str:
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/web_form/web_form_list.js"
		return path.read_text(encoding="utf-8")

	# --- webform_validate_doc: the @dokos extension point accept() must still call ---

	def test_accept_invokes_the_webform_validate_doc_hook(self):
		"""accept() must run the fork's server-side validation hook.

		`webform_validate_doc` (# @dokos) is the fork's extension point for server-side web
		form validation — downstream apps override it — and it is the *only* caller of
		`validate_mandatory`. Upstream's accept() has no equivalent call, so the port replaced
		the line with upstream's `if web_form_request:` block: the tagged method survived as
		dead code and web-form-level mandatory validation silently stopped running.
		"""
		from frappe.website.doctype.web_form.web_form import WebForm, accept

		frappe.set_user("Administrator")
		calls = []
		original = WebForm.webform_validate_doc

		def spy(self, doc):
			calls.append(doc)
			return original(self, doc)

		with patch.object(WebForm, "webform_validate_doc", spy):
			accept(
				web_form="manage-events",
				data=json.dumps(
					{
						"doctype": "Event",
						"subject": "_Test Dokos Guard Validate Hook",
						"starts_on": "2014-09-09",
					}
				),
			)

		self.assertTrue(
			calls,
			"@dokos: accept() must call web_form.webform_validate_doc(doc=doc). It is the fork's "
			"server-side validation extension point and the only caller of validate_mandatory(); "
			"upstream has no such call, so porting accept() verbatim leaves both dead.",
		)

	def test_web_form_only_mandatory_field_is_enforced_server_side(self):
		"""A field marked reqd on the *Web Form* (but not on the DocType) must still be enforced.

		This is what webform_validate_doc -> validate_mandatory buys the fork: doc.insert()
		only enforces DocType-level mandatory fields, so without the hook a web-form-only
		`reqd` flag is honoured by the browser and by nothing else.
		"""
		from frappe.website.doctype.web_form.web_form import accept

		frappe.set_user("Administrator")
		web_form = frappe.get_doc("Web Form", "manage-events")
		description = next(f for f in web_form.web_form_fields if f.fieldname == "description")
		self.assertFalse(
			frappe.get_meta("Event").get_field("description").reqd,
			"guard precondition: Event.description must NOT be mandatory on the DocType, "
			"otherwise doc.insert() would raise and the test could not discriminate.",
		)

		description.db_set("reqd", 1)
		frappe.clear_cache(doctype="Web Form")
		try:
			with self.assertRaises(frappe.ValidationError) as raised:
				accept(
					web_form="manage-events",
					data=json.dumps(
						{
							"doctype": "Event",
							"subject": "_Test Dokos Guard Web Form Reqd",
							"starts_on": "2014-09-09",
						}
					),
				)
			self.assertIn("Mandatory Information missing", str(raised.exception))
		finally:
			description.db_set("reqd", 0)
			frappe.clear_cache(doctype="Web Form")

	# --- module-level names the upstream import block does not carry ---

	def test_literal_and_cstr_stay_imported(self):
		"""`Literal` and `cstr` are used by fork-only code and are evaluated eagerly.

		Upstream's import block has neither (`from typing import TYPE_CHECKING`,
		`from frappe.utils import cint, ...`). Taking it verbatim breaks the module at *import*
		time: `webform_accept_doc`'s (# @dokos) return annotation
		`Document | dict[Literal["redirect"], str]` is evaluated when the class body runs —
		there is no `from __future__ import annotations` here — so the whole
		website.doctype.web_form module raises NameError.
		"""
		from frappe.website.doctype.web_form import web_form as web_form_module

		self.assertTrue(
			hasattr(web_form_module, "Literal"),
			"@dokos: `Literal` must stay imported — webform_accept_doc()'s return annotation "
			"evaluates it at class-definition time, so dropping it makes web_form.py unimportable.",
		)
		self.assertTrue(
			hasattr(web_form_module, "cstr"),
			"@dokos: `cstr` must stay imported — make_route_string() calls it at runtime.",
		)

	def test_make_route_string_runs(self):
		"""Exercises the `cstr` call site rather than just the import."""
		from frappe.website.doctype.web_form.web_form import make_route_string

		route_string, delimiter = make_route_string({"web_form_name": "manage-events", "ref": 42})
		self.assertIn("ref=42", route_string)
		self.assertEqual(delimiter, "&")

	def test_accept_parses_both_str_and_dict_payloads(self):
		"""accept()'s signature advertises `str | dict`; json.loads() would raise on a dict.

		The port took upstream's widened `data: str | dict` annotation but kept the fork's
		`json.loads(data)`, so a dict payload dies with
		`TypeError: the JSON object must be str, bytes or bytearray`.
		"""
		from frappe.website.doctype.web_form.web_form import accept

		frappe.set_user("Administrator")
		accept(
			web_form="manage-events",
			data={
				"doctype": "Event",
				"subject": "_Test Dokos Guard Dict Payload",
				"starts_on": "2014-09-09",
			},
		)
		self.assertTrue(frappe.db.exists("Event", {"subject": "_Test Dokos Guard Dict Payload"}))

	# --- DocType JSON clobber (no @dokos marker possible) ---

	def test_web_form_doctype_keeps_allow_rename(self):
		"""Web Form is renameable in the fork; upstream ships allow_bulk_edit instead.

		DocType JSON fixtures carry no `@dokos` marker, so only an explicit assertion can
		see this. The port pasted upstream's JSON wholesale and swapped the two flags.
		"""
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/web_form/web_form.json"
		doctype_json = json.loads(path.read_text(encoding="utf-8"))

		self.assertEqual(
			doctype_json.get("allow_rename"),
			1,
			'@dokos: Web Form must keep "allow_rename": 1. Upstream carries '
			'"allow_bulk_edit": 1 instead, so every re-serialization of this fixture drops it.',
		)
		self.assertNotIn(
			"allow_bulk_edit",
			doctype_json,
			"@dokos: allow_bulk_edit is upstream's flag and was never enabled on the fork.",
		)

	# --- portal JS: payments were removed from Web Forms in the fork ---

	def test_accept_call_does_not_pass_for_payment(self):
		"""The fork has no Web Form payments — `for_payment` is undefined in this scope.

		Upstream's save() computes `let for_payment = Boolean(this.accept_payment && ...)` and
		forwards it to accept(). Dokos moved payments to the `payments` app and has neither the
		`accept_payment` field nor the server-side argument, so porting the argument alone
		raises `ReferenceError: for_payment is not defined` on *every* web form submit.
		"""
		source = self._portal_web_form_js
		declares = re.search(r"\b(?:let|const|var)\s+for_payment\b", source)
		uses = re.search(r"^\s*for_payment,\s*$", source, re.MULTILINE)

		self.assertFalse(
			uses and not declares,
			"@dokos: web_form.js passes `for_payment` to accept() without declaring it — dokos "
			"removed Web Form payments, so this is a ReferenceError on every submit.",
		)

	# --- portal JS: translation contexts the fork adds and upstream does not have ---

	def test_discard_button_keeps_its_translation_context(self):
		self.assertIn(
			'__("Discard", null, "Button in web form")',
			self._portal_web_form_js,
			'@dokos: the Discard button keeps the "Button in web form" translation context '
			'(upstream: bare __("Discard")), matching the other web form button labels.',
		)

	def test_create_a_new_label_keeps_the_doctype_translation_context(self):
		self.assertIn(
			'__("Create a new {0}", [__(this.doctype)], this.doctype)',
			self._portal_web_form_list_js,
			"@dokos: the empty-state label passes the doctype as translation context so it "
			"follows the per-DocType translations (translated_doctype). Upstream omits it.",
		)

	# --- the @dokos translation block must not assume a pre-seeded context ---

	def test_load_translations_merges_into_a_missing_translated_messages(self):
		"""load_translations() must tolerate a context with no translated_messages yet.

		Upstream *assigns* `context.translated_messages = frappe.as_json(...)`; the fork
		*merges* into the dict seeded by website_settings.get_website_settings(), so that the
		DocType translations collected by get_dict() (# @dokos) survive alongside the template
		and include translations. That merge is only safe when the key exists — calling
		get_context() on a bare context (which upstream supports, and which the port's own
		tests do) hit `AttributeError: 'NoneType' object has no attribute 'update'`.
		"""
		web_form = frappe.get_doc("Web Form", "manage-events")
		context = frappe._dict()

		web_form.load_translations(context)

		self.assertIsInstance(
			context.translated_messages,
			dict,
			"@dokos: load_translations() must merge into translated_messages, creating it when "
			"absent, so get_context() works on a bare context.",
		)

	def test_load_translations_keeps_messages_already_collected(self):
		"""The merge is the point: pre-seeded website messages must survive."""
		web_form = frappe.get_doc("Web Form", "manage-events")
		context = frappe._dict(translated_messages={"_dokos_seeded_": "kept"})

		web_form.load_translations(context)

		self.assertEqual(
			context.translated_messages.get("_dokos_seeded_"),
			"kept",
			"@dokos: load_translations() must MERGE into the messages already collected by "
			"website_settings.get_website_settings(), not overwrite them as upstream does.",
		)


class TestDokosGoogleOAuthCallbackRedirect(FrappeTestCase):
	"""The Google OAuth callback must land on dodock's desk route.

	`google_oauth.callback()` redirects to `state["redirect"]`, defaulting to **/desk** —
	dodock serves the desk there, upstream frappe at /app (frappe/hooks.py rewrites
	/app -> /desk). The divergence carries no `@dokos` marker, so the server-side-state
	port (#41169), which rewrote the head of `callback()` to swap the client-supplied JSON
	`state` for a single-use cache token, could have re-applied upstream's `/app` default
	without anything failing loudly.
	"""

	def test_callback_defaults_to_the_dodock_desk_route(self):
		from frappe.integrations.google_oauth import callback, create_google_oauth_state

		frappe.local.response = frappe._dict()
		# no "redirect" key -> the default is what we are asserting
		state_token = create_google_oauth_state({"domain": "contacts"})

		callback(state=state_token, error="access_denied")

		location = frappe.local.response.get("location") or ""
		self.assertTrue(
			location.startswith("/desk"),
			"@dokos: google_oauth.callback() must fall back to dodock's desk route (/desk), "
			f"not upstream's /app. Got {location!r}.",
		)


class TestDokosDuckDBBlockEditorFieldtype(FrappeTestCase):
	"""@dokos: the DuckDB type maps must cover the dodock-only "Block Editor" fieldtype.

	"Block Editor" is a fork-only fieldtype (``frappe/model/__init__.py``); the MariaDB
	type map carries it explicitly tagged ``# @dokos`` and postgres carries it too. The
	whole ``frappe/database/duckdb/`` package was ported from upstream, whose type map
	knows nothing about it, so the specificity was dropped on arrival — with no ``@dokos``
	marker anywhere to notice.

	Two distinct breakages follow, and the second only appeared with the arrow-streaming
	sync (#41199 / its parent "refactor: unbuffered sync from mariadb to duckdb"):

	* ``get_definition(..., duckdb=True)`` returns ``None`` for an unmapped fieldtype, so
	  ``get_column_definitions()`` silently omits the column from ``create table`` — a
	  Block Editor field is simply absent from the synced duckdb table.
	* ``DuckDBTable.get_arrow_schema()`` indexes ``get_pyarrow_type_map()`` directly
	  (``arrow_typemap[v.fieldtype]``) over **all** columns, unfiltered — an unmapped
	  fieldtype is a hard ``KeyError`` that aborts the whole sync job.

	The two maps must therefore stay in lockstep and cover every ``data_fieldtypes`` entry.
	"""

	def test_duckdb_type_map_covers_every_dodock_fieldtype(self):
		from frappe.database.duckdb.database import get_type_map
		from frappe.model import data_fieldtypes

		missing = sorted(set(data_fieldtypes) - set(get_type_map()))
		self.assertEqual(
			missing,
			[],
			"@dokos: duckdb get_type_map() does not cover the fork's fieldtype(s) "
			f"{missing} — get_definition() returns None so the column is dropped from "
			"`create table` and never syncs. 'Block Editor' is dodock-only (see the "
			"'# @dokos' entry in the MariaDB type map).",
		)

	def test_duckdb_pyarrow_type_map_covers_every_dodock_fieldtype(self):
		from frappe.database.duckdb.database import get_pyarrow_type_map
		from frappe.model import data_fieldtypes

		missing = sorted(set(data_fieldtypes) - set(get_pyarrow_type_map()))
		self.assertEqual(
			missing,
			[],
			"@dokos: duckdb get_pyarrow_type_map() does not cover the fork's fieldtype(s) "
			f"{missing} — DuckDBTable.get_arrow_schema() indexes this map directly, so any "
			"doctype carrying such a field raises KeyError and aborts sync_data_to_duckdb().",
		)

	def test_arrow_schema_builds_for_a_doctype_with_a_block_editor_field(self):
		"""End-to-end: the KeyError this guard exists for, on a real DuckDBTable."""
		from frappe.database.duckdb.schema import DuckDBTable

		meta = frappe.get_meta("Note")
		# resolved *before* patching, otherwise the stub calls itself
		fields = [
			*meta.get_fieldnames_with_value(with_field_meta=True),
			frappe._dict(
				fieldname="dokos_block_editor_probe",
				fieldtype="Block Editor",
				label="Block Editor Probe",
			),
		]
		with patch.object(
			type(meta),
			"get_fieldnames_with_value",
			lambda self, with_field_meta=False: fields,
		):
			schema = DuckDBTable("Note").get_arrow_schema()

		self.assertIn(
			"dokos_block_editor_probe",
			schema.names,
			"@dokos: a 'Block Editor' column must reach the arrow schema — the duckdb "
			"table and the streamed RecordBatch would otherwise disagree on columns.",
		)


class TestDokosDuckDBSyncArrowPortIsComplete(FrappeTestCase):
	"""The arrow-streaming duckdb sync must not be cherry-picked half-way.

	``sync_data_to_duckdb()`` was rewritten upstream in two steps: the parent commit
	introduced the pyarrow streaming path (module imports, ``get_pyarrow_type_map()``,
	``DuckDBTable.get_arrow_schema()``, the ``pyarrow`` dependency), and #41199 then
	refactored it to drop memory-heavy objects per iteration. Cherry-picking only the
	follow-up onto v5-dev left a body referencing ``pa``, ``time``, ``timedelta`` and
	``duck_tb.get_arrow_schema()`` that nothing defined — ``NameError``/``AttributeError``
	the moment the background sync job runs, and nothing catches it at import time because
	it is all inside the function body.
	"""

	def test_module_defines_every_symbol_the_sync_body_uses(self):
		import ast

		from frappe.core.doctype.duckdb_sync import duckdb_sync

		for symbol in ("time", "timedelta"):
			self.assertTrue(
				hasattr(duckdb_sync, symbol),
				f"duckdb_sync.py uses {symbol!r} inside sync_data_to_duckdb() but never "
				"imports it — the arrow-streaming port is incomplete (NameError at runtime).",
			)

		# pyarrow may be imported lazily, inside the function that uses it
		tree = ast.parse(Path(duckdb_sync.__file__).read_text(encoding="utf-8"))
		outer_funcs = [
			node
			for top in tree.body
			for node in (top.body if isinstance(top, ast.ClassDef) else [top])
			if isinstance(node, ast.FunctionDef)
		]
		for func in outer_funcs:
			uses_pa = any(isinstance(n, ast.Name) and n.id == "pa" for n in ast.walk(func))
			if not uses_pa or hasattr(duckdb_sync, "pa"):
				continue
			imports_pa = any(
				isinstance(n, ast.Import) and any(a.asname == "pa" for a in n.names) for n in ast.walk(func)
			)
			self.assertTrue(
				imports_pa,
				f"duckdb_sync.{func.name}() uses 'pa' but never imports pyarrow — the "
				"arrow-streaming port is incomplete (NameError at runtime).",
			)

	def test_duckdb_table_exposes_get_arrow_schema(self):
		from frappe.database.duckdb.schema import DuckDBTable

		self.assertTrue(
			callable(getattr(DuckDBTable, "get_arrow_schema", None)),
			"sync_data_to_duckdb() calls duck_tb.get_arrow_schema(); DuckDBTable must "
			"define it (AttributeError at runtime otherwise).",
		)

	def test_pyarrow_is_declared_in_pyproject(self):
		toml = Path(frappe.get_app_path("frappe")).parent / "pyproject.toml"
		self.assertRegex(
			toml.read_text(encoding="utf-8"),
			r'"pyarrow~=[\d.]+",',
			"duckdb_sync.py and frappe/database/duckdb/schema.py import pyarrow; it must be a "
			"declared dependency.",
		)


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
		# coverage.py is in the optional `test` extra, not a runtime dependency — CodeCoverage
		# imports it lazily inside __enter__ for that reason, so skip rather than error on a
		# bench that has no dev dependencies installed. CI runs with the extra.
		try:
			from coverage import Coverage
		except ImportError:
			self.skipTest("coverage.py is not installed (optional `test` extra)")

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


class TestDokosEventReminderGuards(FrappeTestCase):
	"""@dokos: the daily event digest must not report events that are over or cancelled.

	`get_events()` deliberately has no status filter of its own — the calendar view, the
	website event list and `get_prepared_events()` all have to keep showing cancelled
	events. The reminder guard therefore lives in `send_event_digest()`, and an upstream
	port of either function can silently drop it.
	"""

	def test_inactive_statuses_cover_every_terminal_state(self):
		from frappe.desk.doctype.event.event import INACTIVE_EVENT_STATUSES

		self.assertEqual(sorted(INACTIVE_EVENT_STATUSES), ["Cancelled", "Closed", "Completed"])

	def test_digest_filters_out_inactive_statuses(self):
		from frappe.desk.doctype.event.event import send_event_digest

		source = inspect.getsource(send_event_digest)
		self.assertIn(
			"INACTIVE_EVENT_STATUSES",
			source,
			"@dokos: send_event_digest() must exclude terminal statuses when calling get_events(); "
			"without it a cancelled event keeps mailing daily, because send_reminder stays 1 and "
			"the query never looks at status.",
		)

	def test_set_status_of_events_closes_series_on_repeat_till_not_ends_on(self):
		from frappe.desk.doctype.event.event import set_status_of_events

		source = inspect.getsource(set_status_of_events)
		self.assertIn(
			"repeat_this_event",
			source,
			"@dokos: set_status_of_events() must branch on whether the event repeats. A repeating "
			"event's ends_on is the end of its *first* occurrence, and Google-pulled recurring "
			"events have no repeat_till, so closing on ends_on would close every one of them and "
			"silence all recurring reminders.",
		)

	def test_scheduler_runs_both_daily_event_jobs(self):
		daily = frappe.get_hooks("scheduler_events")["daily"]
		self.assertIn(
			"frappe.desk.doctype.event.event.set_status_of_events",
			daily,
			"@dokos: set_status_of_events() was defined but hooked nowhere, so stale events were "
			"never closed.",
		)
		self.assertIn("frappe.desk.doctype.event.event.send_event_digest", daily)

	def test_reconciliation_job_is_scheduled(self):
		daily_long = frappe.get_hooks("scheduler_events")["daily_long"]
		self.assertIn(
			"frappe.integrations.doctype.google_calendar.google_calendar.reconcile_deleted_events",
			daily_long,
			"@dokos: without the reconciliation job, an Event whose Google tombstone was lost "
			"stays alive and keeps reminding for ever — nothing else ever re-checks.",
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
			"swallowed failure loses the delta for good: Google never resends a tombstone, so "
			"the local document stays alive and keeps reminding.",
		)
		self.assertIn(
			"frappe.db.savepoint(savepoint)",
			source,
			"@dokos: each event needs its own savepoint; on Postgres a failed statement poisons "
			"the whole transaction, so every later event in the batch would fail too.",
		)

	def test_cancelled_recurring_occurrences_are_not_dropped(self):
		from frappe.integrations.doctype.google_calendar.google_calendar_sync import (
			GoogleCalendarSyncController,
		)

		source = inspect.getsource(GoogleCalendarSyncController.pull_delete)
		self.assertIn(
			"recurringEventId",
			source,
			"@dokos: a cancelled occurrence of a recurring series arrives with a compound id "
			"that matches no stored document; only recurringEventId points at the master. "
			"Without this branch the occurrence keeps firing for ever.",
		)

	def test_exclusions_are_not_stored_as_exdate_in_rrule(self):
		"""The desk recurrence editor cannot round-trip EXDATE inside Event.rrule."""
		self.assertTrue(
			frappe.get_meta("Event").has_field("excluded_occurrences"),
			"@dokos: cancelled occurrences must live in their own field. Putting EXDATE into "
			"Event.rrule breaks calendar_recurrence.js, which parses it with RRule.fromString() "
			"(throws on EXDATE) and reassigns rrule = rule.toString() on save (wipes it).",
		)

	def test_rate_limited_403_is_never_read_as_a_deletion(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import classify_gcal_error

		source = inspect.getsource(classify_gcal_error)
		self.assertIn(
			"GCAL_TRANSIENT_403_REASONS",
			source,
			"@dokos: Google reports rate limits and permission failures with the same 403 status; "
			"only the reason differs. Treating a rate limit as 'gone' would cancel live events.",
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

	def test_branch_patches_are_not_dropped_by_a_port(self):
		"""The fork's own v16 patches must stay listed.

		Resolvability (above) only catches *surplus* entries. The v16 notification-panel port
		(PR #41513) pasted develop's tail over this branch's, which also *removed* three fork
		patches — they simply never run on an upgrading site, silently leaving the data they
		fix unmigrated. Nothing errors, so only this guard notices. The MCP port (PR #44449,
		dokos/dodock!12099) dropped the Contact Us Settings acknowledgement-email patch the same way.
		The submission-queue-timeout port (PR #47312, dokos/dodock!13127, -Xtheirs) cut the
		last 30 entries, classic charts/dashboards included.
		"""
		entries = set(self._patch_entries())
		required = [
			"frappe.patches.v16_0.populate_email_group_member_contact_user",
			"frappe.patches.v16_0.remove_empty_navbar_settings",
			"frappe.patches.v16_0.trim_contact_email_ids",
			'execute:frappe.db.set_single_value("Contact Us Settings", "send_acknowledgement_email", 1)',
			"frappe.patches.v16_0.set_classic_dashboards",
			"frappe.patches.v17_0.keep_existing_sites_on_classic_charts",
		]

		missing = [p for p in required if p not in entries]
		self.assertEqual(
			missing,
			[],
			"@dokos: these patches are shipped by this branch but no longer listed in "
			f"frappe/patches.txt, so they never run on an upgrading site: {missing}",
		)

	def test_dokos_patches_are_not_dropped_by_a_port(self):
		"""Every fork patch module under frappe/patches/dokos must stay listed.

		The automation-engine port (PR #43590, dokos/dodock!11315) pasted upstream's tail over
		this branch's and dropped the whole ``# @dokos`` block (migrate_legacy_email_groups and
		the Legacy -> Historical legal_basis_source rename) — silently, like any removal.
		"""
		entries = {p.split(maxsplit=1)[0] for p in self._patch_entries()}
		patches_dir = Path(frappe.get_app_path("frappe", "patches", "dokos"))
		shipped = sorted(
			".".join(("frappe", "patches", "dokos", *path.relative_to(patches_dir).with_suffix("").parts))
			for path in patches_dir.rglob("*.py")
			if path.name != "__init__.py"
		)
		self.assertTrue(shipped)

		missing = [p for p in shipped if p not in entries]
		self.assertEqual(
			missing,
			[],
			"@dokos: these fork patches ship under frappe/patches/dokos but are no longer listed "
			f"in frappe/patches.txt, so they never run on an upgrading site: {missing}",
		)
		self.assertTrue(
			any('"legal_basis_source": "Legacy"' in p for p in self._patch_entries()),
			"@dokos: the Email Group Member Legacy -> Historical legal_basis_source rename was "
			"dropped from frappe/patches.txt.",
		)

	def test_shipped_patch_modules_are_listed(self):
		"""Every patch module this branch ships must stay listed in frappe/patches.txt.

		A -Xtheirs port resolves the patches.txt conflict to upstream's tail and drops every
		fork entry after it. The indexing refresh token port (PR #44854, dokos/dodock!13210)
		cut 32 entries (Studio, Flow, hashed sessions) to append its own patch.
		"""
		# helper modules imported by patches or tests, not patches themselves
		helpers = {"frappe.patches.v16_0.sidebar_archive"}
		app_dir = Path(frappe.get_app_path("frappe")).parent
		patch_files = [
			*Path(frappe.get_app_path("frappe", "patches", "v16_0")).rglob("*.py"),
			*Path(frappe.get_app_path("frappe", "patches", "v17_0")).rglob("*.py"),
			*Path(frappe.get_app_path("frappe", "studio")).rglob("patches/*.py"),
		]
		shipped = {
			".".join(path.relative_to(app_dir).with_suffix("").parts)
			for path in patch_files
			if path.name != "__init__.py"
		} - helpers
		self.assertTrue(shipped)

		entries = {p.split(maxsplit=1)[0] for p in self._patch_entries()}
		missing = sorted(shipped - entries)
		self.assertEqual(
			missing,
			[],
			"@dokos: these patch modules ship on this branch but are no longer listed in "
			f"frappe/patches.txt, so they never run on an upgrading site: {missing}",
		)


class TestDokosPatchesTxtSingleValueFieldsExist(FrappeTestCase):
	"""@dokos: inline `execute:frappe.db.set_single_value(...)` patches must name a field that
	actually exists on this branch.

	`TestDokosPatchesTxtIsResolvable.test_inline_execute_patches_reference_existing_attributes`
	only resolves the Python attribute chain (``frappe.db.set_single_value`` itself resolves
	fine) — it cannot notice that the *string arguments* name a DocType field this branch never
	defined. A backport that cherry-picks a single upstream commit onto a branch that is a few
	commits behind can drag in an unrelated sibling patch line from the cherry-pick's conflict
	context: the call still imports and runs, silently writing a value into ``tabSingles`` for
	a field the DocType JSON does not (yet) define.

	Origin: ft-pr-42287/v5-dev (dokos/dodock!10736, backport of upstream PR #42287,
	"add roles table to sms settings") cherry-picked a commit whose patches.txt tail, on real
	upstream, already carried the unrelated ``Contact Us Settings.send_acknowledgement_email``
	patch from a different, not-yet-backported PR (#38337 / ft-pr-38337). Conflict resolution
	kept that line verbatim even though this branch's ``Contact Us Settings`` doctype has no
	such field yet.
	"""

	@staticmethod
	def _single_value_calls() -> list[tuple[str, str]]:
		import ast

		from frappe.modules.patch_handler import get_patches_from_app

		calls = []
		for entry in get_patches_from_app("frappe"):
			if not entry or not entry.startswith("execute:"):
				continue

			try:
				tree = ast.parse(entry.split("execute:", 1)[1])
			except SyntaxError:
				continue

			for node in ast.walk(tree):
				if not isinstance(node, ast.Call):
					continue
				func = node.func
				if not (
					isinstance(func, ast.Attribute)
					and func.attr == "set_single_value"
					and isinstance(func.value, ast.Attribute)
					and func.value.attr == "db"
				):
					continue

				args = node.args
				if len(args) >= 2 and isinstance(args[0], ast.Constant) and isinstance(args[1], ast.Constant):
					calls.append((args[0].value, args[1].value))

		return calls

	def test_referenced_fields_exist_on_this_branch(self):
		missing = []
		for doctype, fieldname in self._single_value_calls():
			meta = frappe.get_meta(doctype)
			if not meta.has_field(fieldname):
				missing.append(f"{doctype}.{fieldname}")

		self.assertEqual(
			missing,
			[],
			"@dokos: these frappe/patches.txt `execute:frappe.db.set_single_value(...)` calls "
			"reference DocType fields that do not exist on this branch. This is sibling-PR "
			"spillover dragged in by a stale cherry-pick/conflict resolution, not a patch this "
			f"branch is ready to run: {missing}",
		)


class TestDokosDocTypeFieldOrderIntegrity(FrappeTestCase):
	"""Every field of the ported notification doctypes stays reachable in `field_order`.

	A DocType JSON carries no ``@dokos`` marker, so a port that pastes upstream's
	``field_order`` over the fork's drops fork-only fields from the layout while leaving their
	definitions behind. The field is then never rendered and never saved, and any JS that
	reaches for it via ``frm.fields_dict.<name>`` throws — while a plain JSON diff review reads
	as a harmless reordering.

	Origin: the v16 notification-panel port (PR #41513) dropped ``section_break_9`` +
	``default_calendar`` from Notification Settings (see
	``TestDokosNotificationSettingsDefaultCalendar``) and, on Notification, replaced
	``col_break_1`` with a ``section_break_9`` that has no definition while duplicating
	``sender`` / ``sender_email`` / ``send_system_notification`` into the layout twice.
	"""

	DOCTYPE_PATHS: ClassVar[list[str]] = [
		"email/doctype/notification/notification.json",
		"desk/doctype/notification_settings/notification_settings.json",
		"desk/doctype/notification_log/notification_log.json",
		# @dokos: footer_text is fork-only; the Web Form redesign port (PR #45519) dropped it
		"website/doctype/web_form/web_form.json",
	]

	# `filters_section` predates this guard: it is defined but deliberately unordered.
	KNOWN_UNORDERED: ClassVar[set[str]] = {"filters_section"}

	def _load(self, relative_path):
		path = Path(frappe.get_app_path("frappe")) / relative_path
		return json.loads(path.read_text(encoding="utf-8"))

	def test_field_order_has_no_undefined_entries(self):
		for relative_path in self.DOCTYPE_PATHS:
			with self.subTest(doctype=relative_path):
				meta = self._load(relative_path)
				defined = {f["fieldname"] for f in meta["fields"]}
				undefined = [f for f in meta["field_order"] if f not in defined]
				self.assertEqual(
					undefined,
					[],
					f"@dokos: {relative_path} lists fields in `field_order` that it does not "
					f"define — pasted in from another branch's layout: {undefined}",
				)

	def test_every_defined_field_is_ordered(self):
		for relative_path in self.DOCTYPE_PATHS:
			with self.subTest(doctype=relative_path):
				meta = self._load(relative_path)
				ordered = set(meta["field_order"])
				orphans = [
					f["fieldname"]
					for f in meta["fields"]
					if f["fieldname"] not in ordered and f["fieldname"] not in self.KNOWN_UNORDERED
				]
				self.assertEqual(
					orphans,
					[],
					f"@dokos: {relative_path} defines fields that no longer appear in "
					f"`field_order`, so they are never rendered or saved: {orphans}",
				)

	def test_field_order_has_no_duplicates(self):
		for relative_path in self.DOCTYPE_PATHS:
			with self.subTest(doctype=relative_path):
				meta = self._load(relative_path)
				duplicates = [name for name, count in Counter(meta["field_order"]).items() if count > 1]
				self.assertEqual(
					duplicates,
					[],
					f"@dokos: {relative_path} lists these fields twice in `field_order`, a sign "
					f"an upstream layout block was pasted over the fork's: {duplicates}",
				)


class TestDokosNotificationSettingsDefaultCalendar(FrappeTestCase):
	"""Notification Settings keeps the dokos `default_calendar` field.

	``get_calendar_options()`` (``# @dokos``) feeds this Select, ``notification_settings.js``
	assigns straight into ``frm.fields_dict.default_calendar.df.options``, and the desk bell
	reads ``this.settings.default_calendar || "Event"`` to pick which calendar doctype the
	Events panel lists — the fork ships several, upstream only ``Event``.

	The v16 notification-panel port (PR #41513) dropped ``default_calendar`` (and its
	``section_break_9``) from ``field_order`` while leaving both definitions in place: the
	field stopped rendering, the JS threw on ``.df`` of undefined, and the panel silently
	fell back to ``Event`` for everyone.
	"""

	def _meta(self):
		path = (
			Path(frappe.get_app_path("frappe"))
			/ "desk/doctype/notification_settings/notification_settings.json"
		)
		return json.loads(path.read_text(encoding="utf-8"))

	def test_default_calendar_is_rendered(self):
		meta = self._meta()
		self.assertIn(
			"default_calendar",
			meta["field_order"],
			"@dokos: Notification Settings must keep `default_calendar` in `field_order` — "
			"notification_settings.js sets `frm.fields_dict.default_calendar.df.options` and "
			"throws when the field is not rendered.",
		)
		self.assertTrue(
			any(f["fieldname"] == "default_calendar" for f in meta["fields"]),
			"@dokos: the `default_calendar` field definition was removed.",
		)

	def test_calendar_options_endpoint_is_whitelisted(self):
		from frappe.desk.doctype.notification_settings import notification_settings

		self.assertIn(
			notification_settings.get_calendar_options,
			frappe.whitelisted,
			"@dokos: get_calendar_options() must stay whitelisted — notification_settings.js "
			"calls it to populate the `default_calendar` options.",
		)

	def test_events_view_reads_calendar_options_from_the_registry(self):
		# An app's `doctype_calendar_js` hook is appended after the doctype's own
		# <doctype>_calendar.js; when it doesn't end on an expression, eval()'s completion
		# value is undefined (seen with vt_internal's Event calendar: TypeError on
		# `get_events_method` at every desk load, and the notification panel never built).
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/notifications/notifications.js"
		source = path.read_text(encoding="utf-8")
		source = source[source.index("class EventsView") :]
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


class TestDokosNotificationLogBlockEditorStyles(FrappeTestCase):
	"""The Notification Log form strips Quill styling off block-editor content.

	``block_editor_render.py`` wraps rendered Block Editor output in
	``.dodock-block-editor--readonly``; Frappe's Text Editor display area also carries Quill's
	``ql-editor`` class, which double-styles it. ``notification_log.js`` removes that class
	when the content came from the block editor.

	This is JS behaviour with no Python entry point, so the durable guard is the inline
	``// @dokos`` marker in the file — asserted here because the v16 notification-panel port
	(PR #41513) deleted the whole block while adding its own `refresh` logic.
	"""

	def test_refresh_still_strips_the_quill_class(self):
		path = Path(frappe.get_app_path("frappe")) / "desk/doctype/notification_log/notification_log.js"
		source = path.read_text(encoding="utf-8")

		self.assertIn(
			"dodock-block-editor--readonly",
			source,
			"@dokos: notification_log.js must keep the block-editor branch — Block Editor "
			"notification content renders with Quill styles bleeding into it.",
		)
		self.assertIn(
			'classList.remove("ql-editor")',
			source,
			"@dokos: notification_log.js must still remove the `ql-editor` class from block-editor content.",
		)


class TestDokosAfterInstallUpdatesDomains(FrappeTestCase):
	"""`after_install` still calls `update_domains()`.

	A fresh site needs Domain Settings materialised at install time; ``after_migrate`` only
	covers sites that upgrade. The v16 notification-panel port (PR #41513) replaced the
	``update_domains()`` call *and* its import with ``install_notification_types()`` rather
	than adding alongside, so new sites came up with no domains configured — nothing raises,
	the data is simply absent.
	"""

	def test_update_domains_is_called(self):
		from frappe.utils import install

		source = inspect.getsource(install.after_install)
		self.assertIn(
			"update_domains()",
			source,
			"@dokos: frappe.utils.install.after_install() must call update_domains() — a fresh "
			"site otherwise starts with no Domain Settings.",
		)
		self.assertTrue(
			callable(getattr(install, "update_domains", None)),
			"@dokos: the update_domains import was dropped from frappe/utils/install.py, so the "
			"call raises NameError during install.",
		)


class TestDokosContactEmailGroupBinding(FrappeTestCase):
	"""@dokos: the Contact <-> Email Group binding, and the address normalisation it needs.

	`get_email_groups_for_contact` / `add_to_email_group` / `remove_from_email_group` are
	fork-only (origin dokos/dodock!9146), and so is the "Distribution lists" form-sidebar card
	(`email_group_dialog/access.js`, dokos/dodock!11375) that replaced the old contact.js
	`EmailGroupsTable` card — upstream frappe has none of it, so an upstream port of contact.py
	or contact.js drops them wholesale with nothing to notice.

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

	def test_form_sidebar_keeps_the_distribution_lists_card(self):
		app_path = Path(frappe.get_app_path("frappe"))
		dialog_dir = app_path / "public/js/frappe/email/email_group_dialog"
		access_js = (dialog_dir / "access.js").read_text(encoding="utf-8")

		self.assertIn(
			'import "./frappe/email/email_group_dialog/access";',
			(app_path / "public/js/form.bundle.js").read_text(encoding="utf-8"),
			"@dokos: form.bundle.js must import email_group_dialog/access, which wires the "
			"Distribution lists sidebar card into every eligible form (dokos/dodock!11375).",
		)
		for symbol in (
			"function render_card",
			"function setup_form_access",
			'"form-refresh"',
			"email_group_resolver.check_doctype_eligibility",
			"email_group_resolver.get_document_memberships",
		):
			self.assertIn(
				symbol,
				access_js,
				f"@dokos: access.js lost `{symbol}` — the Distribution lists form-sidebar card "
				"(dokos/dodock!11375) has no upstream equivalent.",
			)

		contact_js = (app_path / "contacts/doctype/contact/contact.js").read_text(encoding="utf-8")
		self.assertIn(
			"render_communication_preferences(frm)",
			contact_js,
			"@dokos: the Contact form must render its communication preferences section.",
		)
		self.assertIn(
			"function render_contact_card",
			access_js,
			"@dokos: the Contact form must retain its dedicated mailing lists sidebar card.",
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

		group = make_email_group("Guarded Membership")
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

		group = make_email_group("Guarded Untrimmed")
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

		group = make_email_group("Guarded Duplicate")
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

	def test_add_subscribers_treats_an_active_non_manual_member_as_already_subscribed(self):
		from frappe.email.doctype.email_group import email_group as email_group_module

		group = make_email_group("Guarded Legacy Member")
		email = "guarded.legacy@example.com"
		# what the legacy migration / an import leaves behind: an active member with no Manual source.
		# A new Legacy origin is refused on validate, so flip an existing one like the migration does.
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": group.name,
				"email": email,
				"sources": [{"origin_type": "Manual", "active": 1}],
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value(
			"Email Group Member Source",
			member.sources[0].name,
			{"origin_type": "Legacy", "origin_key": "legacy|||"},
		)

		frappe.clear_messages()
		with patch.object(email_group_module, "send_welcome_email") as send_welcome_email:
			email_group_module.add_subscribers(group.name, [email])

		messages = " ".join(msg.get("message", "") for msg in frappe.get_message_log())
		self.assertIn(
			"already subscribed",
			messages,
			"@dokos: an address that is already an active member must be reported as already "
			"subscribed, even when the service attaches a new Manual source to it.",
		)
		send_welcome_email.assert_not_called()


class TestDokosCommunicationDoctypeSearch(FrappeTestCase):
	"""@dokos: ``frappe.email.get_communication_doctype`` keeps two fork behaviours.

	The link query behind the Communication "Relink" dialog diverges from upstream on two
	points, both introduced by dd6aae36b6 ("fix: realign with Dokos code"):

	1. the readable-doctype list comes from ``frappe.permissions.get_doctypes_with_read()``
	   (DocPerm / Custom DocPerm) instead of ``UserPermissions.can_read``, which drops every
	   doctype flagged "User Cannot Search" (``read_only``) and folds in DocShare grants;
	2. the ``txt`` match runs against the **translated** doctype label
	   (``re.search(..., _(dt), re.IGNORECASE)``), so a localised install can search
	   doctypes by their own language.

	Upstream #39479 ("unify doctype sources in email relink search") rewrote the whole body:
	it swapped (1) back to ``frappe.get_user().get_can_read()`` and dropped (2) entirely —
	``txt`` became unused, so the link field returned every readable doctype whatever the
	user typed. Mode A for the three stripped ``# @dokos`` markers, Mode B for the silent
	behaviour swap. Reached this branch through the #37044 port (dokos/dodock!10419), whose
	conflict resolution kept the plain-upstream side of the whole function. Restored on top
	of the port's actual intent (always query DocType rather than the
	``communication_doctypes`` dashboard hook), which is kept.
	"""

	def _search(self, txt):
		import frappe.email

		return frappe.email.get_communication_doctype(
			doctype="DocType", txt=txt, searchfield="name", start=0, page_len=20, filters=None
		)

	def test_read_list_comes_from_doctypes_with_read(self):
		"""The permitted set must be DocPerm-derived, not ``UserPermissions.can_read``."""
		with (
			patch("frappe.permissions.get_doctypes_with_read", return_value=["ToDo"]),
			patch("frappe.utils.user.UserPermissions.get_can_read", return_value=["Note"]),
		):
			found = {row[0] for row in self._search("")}

		self.assertIn(
			"ToDo",
			found,
			"@dokos: get_communication_doctype must source its readable doctypes from "
			"frappe.permissions.get_doctypes_with_read() — upstream #39479 reverted it to "
			"frappe.get_user().get_can_read().",
		)
		self.assertNotIn(
			"Note",
			found,
			"@dokos: get_communication_doctype is reading UserPermissions.can_read again "
			"(upstream #39479) instead of frappe.permissions.get_doctypes_with_read().",
		)

	def test_results_are_filtered_on_the_translated_label(self):
		"""``txt`` must still filter, and must match the translated label."""
		translations = {"ToDo": "Tâche"}

		with (
			patch("frappe.permissions.get_doctypes_with_read", return_value=["ToDo", "Note"]),
			patch("frappe.email._", side_effect=lambda dt, *args, **kwargs: translations.get(dt, dt)),
		):
			found = {row[0] for row in self._search("tâch")}

		self.assertIn(
			"ToDo",
			found,
			"@dokos: get_communication_doctype must match `txt` against the *translated* "
			"doctype label so localised installs can search in their own language.",
		)
		self.assertNotIn(
			"Note",
			found,
			"@dokos: get_communication_doctype stopped filtering on `txt` — upstream #39479 "
			"dropped the filter, turning the relink link field into an unfiltered dump of "
			"every readable doctype.",
		)


class TestDokosWhitelistTypeHintPort(FrappeTestCase):
	"""Guards for the collateral damage of upstream #37044 ("force type check in
	whitelisted methods"), ported as dokos/dodock!10419.

	That PR touches nothing but signatures upstream, so its port is easy to wave through —
	but its conflict resolution kept the plain-upstream side of four hunks and quietly took
	a fork behaviour, a permission check and two *used* parameters with it. Each assertion
	below fails on exactly one of those.
	"""

	def test_form_tour_does_not_import_telemetry(self):
		"""``@dokos: No telemetry`` — the telemetry import stays commented out."""
		import ast

		from frappe.desk.doctype.form_tour import form_tour

		source = Path(form_tour.__file__).read_text()
		tree = ast.parse(source)

		imported = set()
		for node in ast.walk(tree):
			if isinstance(node, ast.ImportFrom) and node.module:
				imported.add(node.module)
			elif isinstance(node, ast.Import):
				imported.update(alias.name for alias in node.names)

		self.assertNotIn(
			"frappe.utils.telemetry",
			imported,
			"@dokos: the fork ships no telemetry — frappe/utils/telemetry.py must not be "
			"imported from form_tour.py. update_user_status() keeps the import commented out "
			"behind a `# @dokos: No telemetry` marker; upstream #37044 un-commented it.",
		)
		self.assertIn(
			"# @dokos: No telemetry",
			source,
			"@dokos: keep the `# @dokos: No telemetry` marker in form_tour.py — it is the only "
			"thing telling the next port why that import is commented out.",
		)

	def test_download_attachment_keeps_its_format_parameter(self):
		"""``format`` is read by the body — dropping it silently binds the builtin."""
		from frappe.core.doctype.prepared_report.prepared_report import download_attachment

		params = inspect.signature(download_attachment).parameters
		self.assertIn(
			"format",
			params,
			"download_attachment() passes `format` on to get_prepared_data(). Dropping it from "
			"the signature does not raise NameError — `format` resolves to the *builtin*, which "
			"is handed to get_prepared_data() as a function object, and the "
			"`&format=csv` the Download Report button sends is ignored.",
		)

	def test_make_auto_repeat_still_accepts_datetime_dates(self):
		"""``start_date``/``end_date`` accept datetime objects, not just strings."""
		from datetime import datetime

		from frappe.automation.doctype.auto_repeat.auto_repeat import make_auto_repeat
		from frappe.utils.typing_validations import transform_parameter_types

		payload = {
			"doctype": "ToDo",
			"docname": "dummy",
			"start_date": datetime(2026, 1, 1),
			"end_date": datetime(2026, 12, 31),
		}

		try:
			transform_parameter_types(make_auto_repeat, (), dict(payload), force_types=True)
		except frappe.exceptions.FrappeTypeError as e:
			self.fail(
				"make_auto_repeat() must keep `str | datetime | None` on start_date/end_date. "
				"#37044 makes the annotation *enforced*, so narrowing it to `str | None` turns "
				f"every server-side caller passing a date object into a hard error: {e}",
			)

	def test_bulk_apply_requires_the_bulk_actions_permission(self):
		"""The ``User.bulk_actions`` gate in front of bulk assignment stays."""
		from frappe.automation.doctype.assignment_rule.assignment_rule import bulk_apply

		todo = frappe.get_doc({"doctype": "ToDo", "description": "Guarded bulk apply"}).insert()

		user = frappe.session.user
		original = frappe.db.get_value("User", user, "bulk_actions")
		try:
			frappe.db.set_value("User", user, "bulk_actions", 0)
			frappe.clear_document_cache("User", user)

			with self.assertRaises(
				frappe.PermissionError,
				msg="bulk_apply() must refuse a user without User.bulk_actions, like every other "
				"bulk endpoint (bulk_update, tag, assign_to, reportview). #37044 deleted the "
				"check while retyping the signature, leaving bulk assignment-rule application "
				"as the one bulk action anybody can trigger.",
			):
				bulk_apply("ToDo", [todo.name])
		finally:
			frappe.db.set_value("User", user, "bulk_actions", original)
			frappe.clear_document_cache("User", user)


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

	def test_core_admin_workspaces_declare_system_manager(self):
		for name in ("build", "users"):
			with self.subTest(workspace=name):
				# moved out of core by #43291 (version-16-polished)
				fixture = self._fixture(f"{name}/workspace/{name}/{name}.json")
				self.assertIn(
					"System Manager",
					self._roles_of(fixture),
					f"@dokos: the {fixture['label']} workspace must declare System Manager. An "
					"empty `roles` table is NOT 'unset' — Workspace.is_permitted() returns True "
					"outright on this line, so it opens the surface to every desk user.",
				)

	ADMINISTRATION_CHILDREN = (
		"automation",
		"build",
		"data",
		"email",
		"integrations",
		"printing",
		"system",
		"users",
		"website",
	)

	def test_administration_children_ship_under_administration(self):
		import os

		# @dokos: #43291 carried develop's "delete unused json" (#40518), so a migrate deleted these
		# icons as orphans. #43812 restored them upstream under "Framework", which dokos renames.
		for name in self.ADMINISTRATION_CHILDREN:
			with self.subTest(icon=name):
				fixture = self._fixture(f"desktop_icon/{name}.json")
				self.assertEqual(
					fixture.get("parent_icon"),
					"Administration",
					f"@dokos: the {fixture['label']} icon must hang off the Administration folder.",
				)

		self.assertFalse(
			os.path.exists(os.path.join(frappe.get_app_path("frappe"), "desktop_icon", "framework.json")),
			"@dokos: upstream's Framework folder is shipped as Administration on this line.",
		)
		self.assertEqual(
			self._roles_of(self._fixture("desktop_icon/data.json")),
			{"System Manager"},
			"@dokos: the Data icon fronts Core data tools; upstream gates it on Accounts User.",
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
			# A frappe sidebar both users can open, so the roles table stays the only discriminator.
			bootinfo = frappe._dict(
				workspace_sidebar_item={}, module_sidebars={"Core": {"module": "Core", "app": "frappe"}}
			)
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
		"""Non-lockout: `Workspace Manager` bypasses is_permitted() in get_workspaces()."""
		from frappe.desk.desktop import get_workspaces

		frappe.set_user(self.WSM_USER)
		try:
			# request_cache keys on the function, not the user; drop it so the previous user's
			# result can't be handed back when this runs inside a request.
			if getattr(frappe.local, "request_cache", None):
				frappe.local.request_cache.clear()
			result = get_workspaces()
		finally:
			frappe.set_user("Administrator")
			if getattr(frappe.local, "request_cache", None):
				frappe.local.request_cache.clear()

		self.assertTrue(
			result["has_access"],
			"@dokos: Workspace Manager must keep the get_workspaces() has_access bypass.",
		)
		self.assertIn(
			"Build",
			{page["name"] for page in result["pages"]},
			"@dokos: restricting Build to System Manager must not lock out Workspace Manager — "
			"get_workspaces() short-circuits is_permitted() for that role by design.",
		)


class TestDokosGoogleCalendarReconciliation(FrappeTestCase):
	"""@dokos: the incremental pull can lose a deletion tombstone for good (a single
	swallowed failure, a missed poll while sync_token still advanced); reconciliation is
	the only thing that repairs the resulting orphan.
	"""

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


class TestDokosCsvQuoteMap(FrappeTestCase):
	"""@dokos: to_csv() / UnicodeWriter must keep their configurable ``quoting=`` kwarg.

	``QUOTE_MAP`` (origin d6b58d8347, "feat: Contextual translations") is a fork-only
	addition — upstream frappe's ``to_csv``/``UnicodeWriter`` take no ``quoting`` argument
	at all. ``frappe/translate.py`` relies on it for PO/CSV export
	(``to_csv(output, quoting="QUOTE_MINIMAL", ...)``). The formula-injection-escaping
	backport (#42002/#41945) replaced the ``QUOTE_MAP`` dict literal with its new
	``FORMULA_TRIGGER_CHARS`` block instead of adding alongside it, while
	``UnicodeWriter.__init__``'s ``QUOTE_MAP.get(quoting)`` call site was untouched —
	NameError on every ``to_csv()`` / ``UnicodeWriter()`` call. This guard fails if
	``QUOTE_MAP`` (or the kwarg it backs) is dropped again.
	"""

	def test_quote_map_backs_unicode_writer(self):
		from frappe.utils.csvutils import QUOTE_MAP, UnicodeWriter

		for name in ("QUOTE_NONNUMERIC", "QUOTE_ALL", "QUOTE_MINIMAL", "QUOTE_NONE"):
			self.assertIn(
				name,
				QUOTE_MAP,
				f"@dokos: csvutils.QUOTE_MAP must keep {name} — UnicodeWriter(quoting={name!r}) "
				"resolves through it.",
			)

		# Without QUOTE_MAP this raises NameError before the csv.writer is even constructed.
		writer = UnicodeWriter(quoting="QUOTE_MINIMAL")
		self.assertEqual(writer.quoting, QUOTE_MAP["QUOTE_MINIMAL"])

	def test_to_csv_honours_quoting_kwarg_like_translate_export(self):
		from frappe.utils.csvutils import to_csv

		# Mirrors frappe/translate.py's PO/CSV export call shape.
		out = to_csv([["a", "b"], ["1", "2"]], quoting="QUOTE_MINIMAL", lineterminator="\n")
		self.assertEqual(out, "a,b\n1,2\n")


class TestDokosLinkTargetSelectPermissionPort(FrappeTestCase):
	"""@dokos: DocType JSON state that must survive the link-target `select` permission port.

	Upstream #42018/#42014 ("grant select on link targets to roles that need them") is a
	small, purely additive commit: for each DocType it touches, it adds one new permission
	row (plus ``row_format: Dynamic`` and a refreshed ``modified`` timestamp) and changes
	nothing else. The backport (dokos/dodock!10618) hit merge conflicts on every one of these
	files and resolved them by taking the incoming side wholesale, which silently pulled in
	unrelated upstream drift the fork had never synced — DocType JSON carries no ``@dokos``
	marker, so none of this shows up in a marker grep. This guard reads each JSON straight off
	disk and fails if any of the fork-specific state below regresses, while still requiring
	the port's actual `select` grants to be present.
	"""

	def test_domain_keeps_title_field(self):
		path = Path(frappe.get_app_path("frappe")) / "core/doctype/domain/domain.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		self.assertEqual(
			schema.get("title_field"),
			"title",
			"@dokos: Domain.title_field must stay 'title' — the fork's own Title field, not "
			"the upstream 'domain' code, is what should render wherever a Domain link shows "
			"its title.",
		)
		self.assertIn(
			{"role": "Workspace Manager", "select": 1},
			schema["permissions"],
			"the port's own Workspace Manager select grant must still be present.",
		)

	def test_dashboard_chart_source_keeps_translated_doctype(self):
		path = (
			Path(frappe.get_app_path("frappe"))
			/ "desk/doctype/dashboard_chart_source/dashboard_chart_source.json"
		)
		schema = json.loads(path.read_text(encoding="utf-8"))
		self.assertTrue(
			schema.get("translated_doctype"),
			"@dokos: Dashboard Chart Source must keep translated_doctype — dropped as "
			"collateral by a wholesale merge-conflict resolution, not touched by the actual "
			"upstream commit.",
		)
		self.assertIn({"role": "Dashboard Manager", "select": 1}, schema["permissions"])

	def test_email_account_keeps_all_role_access(self):
		path = Path(frappe.get_app_path("frappe")) / "email/doctype/email_account/email_account.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		self.assertIn(
			{"read": 1, "role": "All", "select": 1},
			schema["permissions"],
			"@dokos: Email Account must keep the 'All' role's read+select access — the port "
			"replaced it outright with the new Report Manager row instead of adding "
			"alongside it, which is an unreviewed permission tightening riding along on an "
			"unrelated fix.",
		)
		self.assertIn({"role": "Report Manager", "select": 1}, schema["permissions"])

	def test_currency_keeps_all_role_read_access(self):
		path = Path(frappe.get_app_path("frappe")) / "geo/doctype/currency/currency.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		self.assertIn(
			{"read": 1, "role": "All"},
			schema["permissions"],
			"@dokos: Currency must keep the 'All' role's read access — the port replaced it "
			"with a handful of ERPNext-specific roles (Accounts Manager/User, Sales User, "
			"Purchase User) that upstream had tightened to in commits this fork never "
			"reviewed or synced; a Currency lookup is used far more broadly than that.",
		)
		self.assertIn({"role": "Desk User", "select": 1}, schema["permissions"])

	def test_help_category_keeps_fork_fields(self):
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/help_category/help_category.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		self.assertEqual(
			schema.get("icon"),
			"list",
			"@dokos: Help Category must keep the fork's lucide 'list' icon, not upstream's "
			"legacy icon-font 'icon-list'.",
		)
		self.assertTrue(
			schema.get("make_attachments_public"),
			"@dokos: Help Category must keep make_attachments_public — needed for the "
			"category cover image (image_field=cover_image) to be viewable.",
		)
		self.assertIn(
			{
				"group": "Help Articles",
				"link_doctype": "Help Article",
				"link_fieldname": "category",
			},
			schema.get("links", []),
			"@dokos: Help Category must keep its Help Articles dashboard connection.",
		)
		self.assertIn({"role": "Knowledge Base Contributor", "select": 1}, schema["permissions"])
		self.assertIn({"role": "Knowledge Base Editor", "select": 1}, schema["permissions"])

	def test_web_template_keeps_translated_doctype(self):
		path = Path(frappe.get_app_path("frappe")) / "website/doctype/web_template/web_template.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		self.assertTrue(
			schema.get("translated_doctype"),
			"@dokos: Web Template must keep translated_doctype — dropped as collateral by a "
			"wholesale merge-conflict resolution, not touched by the actual upstream commit.",
		)
		self.assertIn({"role": "Website Manager", "select": 1}, schema["permissions"])


class TestDokosContactFormRevealsSenderEmail(FrappeTestCase):
	"""@dokos: the staff notification email names the real visitor, not just a header.

	``frappe.www.contact.send_message`` forwards a Contact Us submission to
	``Contact Us Settings.forward_to_email`` with ``reply_to=sender`` — the visitor's
	address only ever reached the ``Reply-To`` header, never the visible body. A staff
	member reading the notification (or forwarding it on again, which drops Reply-To
	entirely) had no way to see who actually submitted the query; they only saw the
	site's internal outgoing account as "From". Dokos prepends a translated
	``From: <email>`` line to the forwarded body so the sender's address always travels
	with the message text itself, independent of any header.
	"""

	def setUp(self):
		self.settings = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		self._original = self.settings.as_dict()
		self.settings.is_disabled = 0
		self.settings.forward_to_email = "staff@example.com"
		self.settings.save()
		frappe.db.delete("Email Queue")
		frappe.db.delete("Email Queue Recipient")

	def tearDown(self):
		doc = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		doc.is_disabled = self._original.is_disabled
		doc.forward_to_email = self._original.forward_to_email
		doc.save()

	def test_forwarded_email_body_contains_sender_address(self):
		from frappe.www.contact import send_message

		visitor_email = "morgane.batigne@example.com"
		send_message(sender=visitor_email, message="We need a room for 150 people.")

		queued = frappe.get_all("Email Queue", fields=["message"], order_by="creation asc")
		self.assertTrue(queued, "@dokos: send_message did not queue the forwarded email.")
		self.assertTrue(
			any(visitor_email in q.message for q in queued),
			"@dokos: the forwarded Contact Us email no longer names the real sender's "
			"address in its body — it is only reachable via the Reply-To header, which "
			"most mail clients hide and which forwarding drops entirely.",
		)


class TestDokosContactFormAcknowledgementTemplate(FrappeTestCase):
	"""@dokos: the acknowledgement sent to the visitor can use a site Email Template.

	Upstream ``send_message`` sends a fixed, translated "We've received your query!"
	message, so a site cannot adapt the reply to its own tone or add useful details.
	Dokos adds ``Contact Us Settings.acknowledgement_email_template``: when it is set,
	the template is rendered with ``sender``, ``subject`` and ``message`` and used
	instead of the default text. When it is empty, the default text is still sent.
	"""

	template_name = "_Test Contact Acknowledgement"

	def setUp(self):
		self.settings = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		self._original = self.settings.as_dict()
		if not frappe.db.exists("Email Template", self.template_name):
			frappe.get_doc(
				doctype="Email Template",
				name=self.template_name,
				subject="Re: {{ subject }}",
				response="Hello {{ sender }}, we read your message: {{ message }}",
			).insert()
		self.settings.is_disabled = 0
		self.settings.forward_to_email = None
		self.settings.send_acknowledgement_email = 1
		self.settings.save()
		frappe.db.delete("Email Queue")
		frappe.db.delete("Email Queue Recipient")

	def tearDown(self):
		doc = frappe.get_doc("Contact Us Settings", "Contact Us Settings")
		doc.is_disabled = self._original.is_disabled
		doc.forward_to_email = self._original.forward_to_email
		doc.send_acknowledgement_email = self._original.send_acknowledgement_email
		doc.acknowledgement_email_template = self._original.acknowledgement_email_template
		doc.save()

	def _last_queued_email(self):
		"""Return the decoded subject and body of the last queued email."""
		from email import message_from_string
		from email.policy import default

		queued = frappe.get_all("Email Queue", fields=["message"], order_by="creation desc", limit=1)
		self.assertTrue(queued, "@dokos: send_message did not queue the acknowledgement email.")
		mail = message_from_string(queued[0].message, policy=default)
		body = "".join(part.get_content() for part in mail.walk() if part.get_content_type() == "text/html")
		return mail["Subject"], body

	def test_acknowledgement_uses_email_template(self):
		from frappe.www.contact import send_message

		self.settings.acknowledgement_email_template = self.template_name
		self.settings.save()

		visitor_email = "camille.durand@example.com"
		send_message(sender=visitor_email, message="Is the room free on Monday?", subject="Room booking")

		subject, body = self._last_queued_email()
		self.assertIn(
			f"Hello {visitor_email}, we read your message: Is the room free on Monday?",
			body,
			"@dokos: the acknowledgement no longer uses the Email Template set in Contact Us Settings.",
		)
		self.assertEqual(subject, "Re: Room booking")

	def test_acknowledgement_falls_back_to_default_text(self):
		from frappe.www.contact import send_message

		self.settings.acknowledgement_email_template = None
		self.settings.save()

		send_message(sender="camille.durand@example.com", message="Hello")

		self.assertIn(
			"Thank you for reaching out to us",
			self._last_queued_email()[1],
			"@dokos: without an Email Template, the default acknowledgement text must still be sent.",
		)

	def test_existing_sites_keep_sending_acknowledgements(self):
		patches = Path(frappe.get_app_path("frappe", "patches.txt")).read_text()
		self.assertIn(
			'execute:frappe.db.set_single_value("Contact Us Settings", "send_acknowledgement_email", 1)',
			patches,
			"@dokos: the send_acknowledgement_email backfill patch is missing — on existing sites the "
			"new Check field has no tabSingles row, reads as 0, and acknowledgements stop being sent.",
		)


class TestDokosAutoRepeatSpecificities(FrappeTestCase):
	"""@dokos: Auto Repeat's fork-only title sync, field name and repeat-log calls.

	Origin: the backport of upstream frappe#42609 ("check reference document permission
	in auto repeat", dokos/dodock!10876) resolved its conflicts by taking upstream's
	surrounding context wholesale. That added the intended permission checks but also
	deleted ``get_reference_title`` (fork-only), renamed
	``validate_submit_after_creation``/``submit_after_creation`` to upstream's
	``submit_on_creation`` without touching auto_repeat.json, and dropped the
	``# @dokos`` ``add_auto_repeat_log(new_docs)`` call from the single-document
	notification branch.
	"""

	@staticmethod
	def _source(func):
		return textwrap.dedent(inspect.getsource(func))

	def test_document_title_is_the_title_field_and_is_synced(self):
		from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat

		meta = frappe.get_meta("Auto Repeat")
		self.assertEqual(
			meta.get_title_field(),
			"document_title",
			"@dokos: Auto Repeat's title_field must stay `document_title` — the fork-only "
			"field that get_reference_title() populates.",
		)
		self.assertTrue(
			hasattr(AutoRepeat, "get_reference_title"),
			"@dokos: AutoRepeat.get_reference_title() was dropped. Upstream has no such "
			"method, so an upstream-shaped port deletes it and every Auto Repeat record "
			"loses its title.",
		)
		self.assertIn(
			"self.get_reference_title()",
			self._source(AutoRepeat.validate),
			"@dokos: AutoRepeat.validate() no longer calls get_reference_title(); "
			"document_title stops being kept in sync with the reference document.",
		)

		todo = frappe.get_doc(
			doctype="ToDo", description="dokos auto repeat title sync", assigned_by="Administrator"
		).insert(ignore_permissions=True)
		doc = frappe.get_doc(
			doctype="Auto Repeat",
			reference_doctype="ToDo",
			reference_document=todo.name,
			frequency="Daily",
			start_date=frappe.utils.today(),
		)
		doc.flags.ignore_permissions = True
		doc.get_reference_title()
		self.assertEqual(
			doc.document_title,
			frappe.db.get_value("ToDo", todo.name, frappe.get_meta("ToDo").get_title_field() or "name"),
			"@dokos: get_reference_title() no longer copies the reference document's title "
			"into document_title.",
		)

	def test_submit_after_creation_field_name_is_not_renamed(self):
		from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat

		self.assertTrue(
			frappe.get_meta("Auto Repeat").has_field("submit_after_creation"),
			"@dokos: Auto Repeat still defines `submit_after_creation`, not upstream's `submit_on_creation`.",
		)
		self.assertTrue(
			hasattr(AutoRepeat, "validate_submit_after_creation"),
			"@dokos: validate_submit_after_creation() was renamed to upstream's "
			"validate_submit_on_creation().",
		)
		for func in (AutoRepeat.validate, AutoRepeat.validate_submit_after_creation):
			source = self._source(func)
			self.assertNotIn(
				"submit_on_creation",
				source,
				f"@dokos: {func.__name__}() reads `submit_on_creation`, a field this fork's "
				"auto_repeat.json does not define — the check silently never fires while "
				"make_new_document()'s surviving `# @dokos` line still reads "
				"`submit_after_creation`.",
			)

	def test_repeat_log_is_written_on_both_notification_branches(self):
		from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat

		source = self._source(AutoRepeat.create_documents)
		self.assertEqual(
			source.count("self.add_auto_repeat_log("),
			2,
			"@dokos: create_documents() must call add_auto_repeat_log() on BOTH notification "
			"branches (the list branch and the single-document branch). Dropping either one "
			"stops half the fork's Auto Repeat Log rows from being written.",
		)

	def test_repeat_log_method_exists(self):
		from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat

		self.assertTrue(
			callable(getattr(AutoRepeat, "add_auto_repeat_log", None)),
			"@dokos: AutoRepeat.add_auto_repeat_log() was dropped while create_documents() "
			"still calls it: every generation with a notification raises AttributeError and "
			"disables the Auto Repeat. Upstream has no such method (ft-pr-44193 removed it).",
		)

	def test_scheduler_runs_for_every_frequency(self):
		from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeatScheduler

		start = frappe.utils.getdate("2025-01-15")
		variants = (
			{},
			{"repeat_on_day": 5},
			{"repeat_on_last_day": 1},
			{"repeat_on_days": [frappe._dict(day="Monday"), frappe._dict(day="Thursday")]},
		)
		for frequency in AutoRepeatScheduler(frappe._dict()).frequency_map:
			for variant in variants:
				auto_repeat = frappe._dict(frequency=frequency, start_date=start, **variant)
				with self.subTest(frequency=frequency, variant=list(variant)):
					next_date = AutoRepeatScheduler(auto_repeat, start).get_next_date(start)
					self.assertGreater(
						frappe.utils.getdate(next_date),
						start,
						"@dokos: AutoRepeatScheduler (fork-only) must compute a later date for "
						"every frequency. A port that strips its frappe.utils imports "
						"(add_months, add_years, add_to_date, cint, get_first_day, get_last_day) "
						"makes it raise NameError.",
					)

	def test_customize_form_auto_repeat_field_keeps_fork_shape(self):
		"""The frappe#48602 port (!13769) merged upstream's create_custom_field(...) call
		into the fork's ``df = dict(...)`` block with -Xtheirs, which left an unclosed
		``dict(`` and made customize_form.py a SyntaxError. Import the module and run the
		method on a DocType without fields: it must add the field with no insert_after.
		"""
		from frappe.custom.doctype.customize_form import customize_form

		form = frappe._dict(allow_auto_repeat=1, doc_type="_Test Dokos Empty", fields=[])
		meta = frappe._dict(has_field=lambda fieldname: False)
		with patch.object(customize_form, "create_custom_field") as create:
			customize_form.CustomizeForm.create_auto_repeat_custom_field_if_required(form, meta)

		create.assert_called_once()
		doctype, df = create.call_args.args
		self.assertEqual(
			(doctype, df["fieldname"], df["insert_after"]), ("_Test Dokos Empty", "auto_repeat", None)
		)


class TestDokosPageToolbar(FrappeTestCase):
	"""@dokos: frappe.ui.Page keeps the fork's toolbar customizations.

	JS-only, so the source is scanned. A conflict resolution that takes upstream's whole
	page.js (ft-pr-42833) silently reverts every one of them.
	"""

	def setUp(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/ui/page.js"
		self.source = path.read_text(encoding="utf-8")

	def _method(self, name, next_name):
		start = self.source.index(f"\t{name}(")
		return self.source[start : self.source.index(f"\t{next_name}(", start)]

	def test_action_icon_customizations(self):
		method = self._method("add_action_icon", "clear_indicator")
		self.assertIn(
			'<button class="btn btn-default ${css_class} icon-btn">',
			method,
			"@dokos: icon buttons must not be text-muted.",
		)
		self.assertIn('.attr("aria-label", __(tooltip_label))', method)
		self.assertIn('button.on("click", click)', method)
		self.assertIn('icon.replace(/^es-(line|solid|small)-*/g, "")', method)

	def test_icon_is_rendered_after_the_label(self):
		method = self._method("get_icon_label", "set_action")
		self.assertIn('<span class="hidden-xs">${__(label)}</span>${iconHtml}', method)

	def test_editor_filter_fields_are_downgraded_to_data(self):
		method = self._method("add_field", "restyle_field")
		self.assertIn('["JSON", "Code", "Markdown Editor", "HTML Editor"].includes(df.fieldtype)', method)
		self.assertIn('fieldtype: "Data"', method)

	def test_markers_are_kept(self):
		self.assertGreaterEqual(
			self.source.count("@dokos"),
			6,
			"@dokos markers dropped from page.js — the next port will silently remove the customizations.",
		)


class TestDokosOAuthClientCredentialsGrant(FrappeTestCase):
	"""@dokos: the machine-to-machine client_credentials grant survives OAuth ports.

	`OAuthWebRequestValidator.validate_grant_type()` is a one-statement method upstream
	(`return grant_type in [...]`), so any upstream port that touches it rewrites the whole
	body — and the fork's `# @dokos` client_credentials branch sits right above that return.
	The ROPC-removal backport (#43126, dokos/dodock!11145) rewrote exactly that statement.
	The only coverage for the branch lived in another app (dokops), which frappe CI never
	runs; this pins it inside frappe itself.
	"""

	def _request(self, client_secret, sent_secret, user="Administrator"):
		from oauthlib.common import Request

		request = Request("http://localhost/api/method/frappe.integrations.oauth2.get_token")
		request.client = {"client_secret": client_secret, "user": user}
		request.client_secret = sent_secret
		request.body = {}
		return request

	def _validator(self):
		from frappe.oauth import OAuthWebRequestValidator

		return OAuthWebRequestValidator()

	def test_client_credentials_is_accepted_and_binds_the_service_user(self):
		request = self._request("s3cret", "s3cret")
		self.assertTrue(
			self._validator().validate_grant_type(None, "client_credentials", request.client, request),
			"@dokos: the client_credentials grant used by the Dokops Bridge Proxy was dropped "
			"from validate_grant_type().",
		)
		self.assertEqual(
			request.user,
			"Administrator",
			"@dokos: the issued token must be bound to the OAuth Client's configured service user.",
		)

	def test_client_credentials_verifies_the_secret_itself(self):
		# authenticate_client() only loads the client without proving secret possession,
		# so this branch is the only place the secret is checked for this grant.
		validator = self._validator()
		for label, client_secret, sent_secret in (
			("wrong secret", "s3cret", "wrong-secret"),
			("no secret sent", "s3cret", None),
			("client has no secret", None, "s3cret"),
		):
			with self.subTest(label):
				request = self._request(client_secret, sent_secret)
				self.assertFalse(
					validator.validate_grant_type(None, "client_credentials", request.client, request),
					f"@dokos: client_credentials must reject '{label}' — authenticate_client() "
					"does not prove secret possession.",
				)

	def test_client_credentials_requires_a_service_user_on_the_client(self):
		request = self._request("s3cret", "s3cret", user=None)
		self.assertFalse(
			self._validator().validate_grant_type(None, "client_credentials", request.client, request),
			"@dokos: a client with no service user must not get a token bound to nobody.",
		)

	def test_authorization_code_and_refresh_token_stay_allowed(self):
		validator = self._validator()
		for grant_type in ("authorization_code", "refresh_token"):
			with self.subTest(grant_type):
				request = self._request("s3cret", None)
				self.assertTrue(validator.validate_grant_type(None, grant_type, request.client, request))

	def test_resource_owner_password_credentials_grant_is_rejected(self):
		# Upstream #43126 removed "password" from the allowed grant types.
		validator = self._validator()
		request = self._request("s3cret", None)
		self.assertFalse(validator.validate_grant_type(None, "password", request.client, request))

		# oauthlib's ROPC handler calls validate_user BEFORE validate_grant_type, so the
		# stub must exist and return False — the base RequestValidator raises
		# NotImplementedError (500) instead of a clean 400 invalid_grant.
		self.assertFalse(
			validator.validate_user("Administrator", "admin", request.client, request),
			"validate_user() must reject: the Resource Owner Password Credentials Grant "
			"is not supported (#43126).",
		)

	def test_client_credentials_grant_never_reaches_validate_user(self):
		# The blanket `validate_user -> False` above must not be able to break the @dokos
		# grant. oauthlib's ClientCredentialsGrant does not call validate_user at all.
		from oauthlib.oauth2.rfc6749.grant_types import ClientCredentialsGrant

		self.assertNotIn(
			"validate_user",
			inspect.getsource(ClientCredentialsGrant),
			"oauthlib's ClientCredentialsGrant now calls validate_user() — the @dokos "
			"machine-to-machine grant would be rejected by the ROPC stub.",
		)

	def test_a_request_without_client_credentials_names_no_client(self):
		from oauthlib.common import Request

		for label, header in (
			("no Authorization header", None),
			("scheme without a token", "Bearer"),
			("blank token", "Bearer   "),
		):
			with (
				self.subTest(label),
				patch("frappe.get_request_header", return_value=header),
				patch.object(frappe.local, "form_dict", frappe._dict()),
			):
				request = Request("http://localhost/api/method/frappe.integrations.oauth2.get_token")
				self.assertFalse(
					self._validator().authenticate_client(request),
					f"authenticate_client() must reject a request with {label}, not raise.",
				)

	def test_an_unknown_client_is_rejected(self):
		from oauthlib.common import Request

		request = Request("http://localhost/api/method/frappe.integrations.oauth2.get_token")
		request.client_id = "_Test Unknown OAuth Client"
		self.assertFalse(self._validator().authenticate_client(request))

		request = Request("http://localhost/api/method/frappe.integrations.oauth2.get_token")
		with (
			patch("frappe.get_request_header", return_value="Bearer _test_unknown_token"),
			patch.object(frappe.local, "form_dict", frappe._dict()),
		):
			self.assertFalse(self._validator().authenticate_client(request))

	def test_the_dokos_marker_is_kept(self):
		from frappe import oauth

		source = inspect.getsource(oauth.OAuthWebRequestValidator.validate_grant_type)
		self.assertIn(
			"@dokos",
			source,
			"@dokos marker dropped from validate_grant_type() — the next port will silently "
			"remove the client_credentials branch.",
		)
		self.assertIn("hmac.compare_digest", source)


class TestDokosNavbarDropdownItems(FrappeTestCase):
	"""@dokos: the navbar dropdown template renders the fork's login block, not upstream's.

	Upstream's dropdown_items.html ends with a divider and dropdown_login.html; the fork
	ends with navbar_login.html, the same avatar dropdown navbar_items.html uses. A port
	that only meant to remove the navbar search include (#43333) replaced the whole tail.
	"""

	TEMPLATE = "templates/includes/navbar/dropdown_items.html"

	def test_renders_navbar_login_without_upstream_divider(self):
		html = frappe.render_template(self.TEMPLATE, {"top_bar_items": [], "post_login": []})
		self.assertIn('id="website-post-login"', html, "navbar_login.html is no longer included")
		self.assertNotIn('class="divider"', html, "upstream's divider + dropdown_login.html is back")

	def test_only_static_hides_login(self):
		html = frappe.render_template(
			self.TEMPLATE, {"top_bar_items": [], "post_login": [], "only_static": True}
		)
		self.assertNotIn("website-post-login", html)
		self.assertNotIn("btn-login-area", html)


class TestDokosMcpIsOptIn(FrappeTestCase):
	"""@dokos: the built-in MCP server is opt-in.

	Upstream (PR #44449) defaults System Settings.enable_mcp to 1 and adds a patch that sets
	it on every existing site. Dokos keeps the endpoint off until a System Manager enables it.
	"""

	def test_enable_mcp_defaults_to_off(self):
		path = Path(
			frappe.get_app_path("frappe", "core", "doctype", "system_settings", "system_settings.json")
		)
		field = next(f for f in json.loads(path.read_text())["fields"] if f["fieldname"] == "enable_mcp")
		self.assertEqual(
			str(field.get("default", "0")),
			"0",
			"@dokos: System Settings.enable_mcp must default to 0 — MCP is opt-in on Dokos.",
		)

	def test_no_patch_enables_mcp(self):
		from frappe.modules.patch_handler import get_patches_from_app

		enabling = [p for p in get_patches_from_app("frappe") if p and "enable_mcp" in p]
		self.assertEqual(
			enabling,
			[],
			"@dokos: frappe/patches.txt must not turn MCP on for existing sites — it is opt-in.",
		)


class TestDokosSchedulerJobsKept(FrappeTestCase):
	"""@dokos: fork scheduler jobs must survive a port that rewrites ``scheduler_events``.

	The automation-engine port (PR #43590, dokos/dodock!11315) replaced two list entries in
	place instead of appending: the 5-minute search indexer and the ``# @dokos`` daily webhook
	retry vanished. Nothing errors — the index just stops refreshing and failed webhooks are
	never retried.
	"""

	def test_search_index_queue_runs_every_five_minutes(self):
		self.assertTrue(
			"frappe.search.sqlite_search.index_docs_in_queue"
			in frappe.get_hooks("scheduler_events")["cron"]["0/5 * * * *"],
			"@dokos: index_docs_in_queue was unhooked, so queued documents are never indexed.",
		)

	def test_failed_webhooks_are_retried(self):
		events = frappe.get_hooks("scheduler_events")
		jobs = [job for key, value in events.items() if key != "cron" for job in value]
		self.assertTrue(
			"frappe.integrations.doctype.integration_request.integration_request.retry_failed_webhooks"
			in jobs,
			"@dokos: retry_failed_webhooks was unhooked, so failed webhooks are never retried.",
		)


class TestDokosPrintFormatLetterPort(FrappeTestCase):
	"""@dokos: fork additions to frappe.utils.print_format survive an upstream port.

	PR #43583 (dokos/dodock!11334) resolved a one-hunk conflict by taking upstream's whole
	file: bulk PDF downloads lost their permission gate and the letterhead's custom CSS
	stopped reaching the PDF.
	"""

	def test_bulk_pdf_downloads_require_the_bulk_actions_permission(self):
		from frappe.utils.print_format import download_multi_pdf, download_multi_pdf_async

		user = frappe.session.user
		original = frappe.db.get_value("User", user, "bulk_actions")
		try:
			frappe.db.set_value("User", user, "bulk_actions", 0)
			frappe.clear_document_cache("User", user)
			for method in (download_multi_pdf, download_multi_pdf_async):
				with self.assertRaises(
					frappe.PermissionError,
					msg=f"@dokos: {method.__name__}() must refuse a user without User.bulk_actions.",
				):
					method("ToDo", "[]")
		finally:
			frappe.db.set_value("User", user, "bulk_actions", original)
			frappe.clear_document_cache("User", user)

	def test_letter_head_custom_css_reaches_the_rendered_header(self):
		from frappe.utils.print_format import render_letterhead_for_print

		letter_head = frappe.get_doc(
			{
				"doctype": "Letter Head",
				"letter_head_name": "Test Dokos Letter Head Custom CSS",
				"source": "HTML",
				"content": "<div class='dokos-logo'>{% if doc.company %}<b>{{ doc.company }}</div>{% endif %}",
				"custom_css": ".dokos-logo { color: red; }",
			}
		).insert(ignore_if_duplicate=True)

		header = render_letterhead_for_print(letter_head.name, {"company": "ACME"})["header"]
		self.assertIn(
			".dokos-logo { color: red; }",
			header,
			"@dokos: Letter Head.custom_css must be appended to the rendered letterhead header.",
		)
		self.assertIn("<b>ACME</b></div>", header, "the rendered header must stay balanced (#43583)")


class TestDokosLetterToPdfStaysRemoved(FrappeTestCase):
	"""@dokos: the Letters feature (letter_to_pdf) stays removed.

	Its only UI, views/letter.js, had not been bundled since commit 67719c0ee76, so the
	whitelisted endpoint, get_formatted_letter and the letter template were dead code and
	were removed. A port or rebase that brings any of it back fails here.
	"""

	def test_letter_endpoint_is_gone(self):
		from frappe.utils import print_format

		for name in ("letter_to_pdf", "get_formatted_letter"):
			with self.subTest(name=name):
				self.assertFalse(hasattr(print_format, name), f"print_format.{name} was re-added")

		exposed = {f"{fn.__module__}.{fn.__qualname__}" for fn in frappe.whitelisted}
		self.assertNotIn("frappe.utils.print_format.letter_to_pdf", exposed)

	def test_letter_ui_and_template_are_gone(self):
		for path in (
			("public", "js", "frappe", "views", "letter.js"),
			("templates", "letters", "standard.html"),
		):
			with self.subTest(path="/".join(path)):
				self.assertFalse(os.path.exists(frappe.get_app_path("frappe", *path)))


# @dokos: mailing-list review fixes
def _make_mailing_list_user(prefix):
	email = f"{prefix}_{frappe.generate_hash(length=8)}@example.com"
	return frappe.get_doc(
		{"doctype": "User", "email": email, "first_name": f"Secret{frappe.generate_hash(length=6)}"}
	).insert(ignore_permissions=True)


class TestDokosResolverGenericEmailField(FrappeTestCase):
	"""@dokos: the resolver only reads a client-supplied ``generic_email_field`` if it is an
	Email field the user can read.

	The fieldname went straight into ``frappe.db.get_value``; when the value was not an email,
	the error row echoed it back as ``email``/``canonical_email``, and
	``get_document_memberships`` returned it in ``emails``. Any column of a readable document
	(permlevel-restricted ones included) could be read that way (!11281).
	"""

	def setUp(self):
		self.group = make_email_group(f"_Test Guard Resolver {frappe.generate_hash(length=8)}")
		self.user = _make_mailing_list_user("_test_guard_resolver")

	def test_memberships_do_not_echo_a_non_email_field(self):
		result = get_document_memberships("User", self.user.name, generic_email_field="first_name")
		self.assertNotIn(self.user.first_name.casefold(), result["emails"])

	def test_preview_rejects_a_non_email_field(self):
		with self.assertRaises(frappe.PermissionError):
			preview_candidates(
				[{"reference_doctype": "User", "reference_name": self.user.name}],
				self.group.name,
				generic_email_field="first_name",
			)


class TestDokosEmailGroupImportFailsLoudly(FrappeTestCase):
	"""@dokos: an import whose synchronisation rolled back must raise.

	``synchronize_members`` rolls the whole batch back on any candidate error and returns
	normally. ``import_data`` returned 0 and ``auto_update_email_groups`` saw a success, so
	the list stopped updating without an Error Log (!11280).
	"""

	def test_rolled_back_import_raises(self):
		group = make_email_group(f"_Test Guard Rollback {frappe.generate_hash(length=8)}")
		with (
			patch.object(email_group_service, "add_member", side_effect=frappe.ValidationError("boom")),
			self.assertRaises(frappe.ValidationError),
		):
			group.import_from("User")


class TestDokosOppositionKeepsExternalOptOut(FrappeTestCase):
	"""@dokos: an opposition change must not clear an opt-out recorded elsewhere.

	``refresh_legacy_unsubscribed`` rebuilds ``unsubscribed`` from oppositions only, so a flag
	set by the member checkbox, an ERPNext Email Campaign or a Newsletter unsubscribe (no
	opposition behind it) was reset to 0 by any opposition created or revoked for the same
	address — re-subscribing the person (!11211).
	"""

	def test_opposition_on_another_list_keeps_the_flag(self):
		email = f"_test_guard_optout_{frappe.generate_hash(length=8)}@example.com"
		group = make_email_group(f"_Test Guard Opt-out {frappe.generate_hash(length=8)}")
		other = make_email_group(f"_Test Guard Other {frappe.generate_hash(length=8)}")
		email_group_service.add_members(group.name, [email])
		member = frappe.db.get_value("Email Group Member", {"email_group": group.name, "email": email})
		frappe.db.set_value("Email Group Member", member, "unsubscribed", 1)

		opposition = email_group_service.create_opposition(email, scope="List", email_group=other.name)
		self.assertTrue(frappe.db.get_value("Email Group Member", member, "unsubscribed"))

		email_group_service.revoke_opposition(opposition.name, "guard")
		self.assertTrue(frappe.db.get_value("Email Group Member", member, "unsubscribed"))


class TestDokosGlobalUnsubscribeMatch(FrappeTestCase):
	"""@dokos: a global Email Unsubscribe matches whatever its case or surrounding spaces.

	Rewritten from raw SQL to frappe.qb; this pins the normalisation it must keep.
	"""

	def test_global_unsubscribe_is_normalised(self):
		local = f"_test_guard_global_{frappe.generate_hash(length=8)}"
		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": f" {local.upper()}@Example.com",
				"global_unsubscribe": 1,
			}
		).db_insert()
		self.assertTrue(email_group_service.has_global_email_unsubscribe(f"{local}@example.com"))


class TestDokosDeskJsNoShadowedMethods(FrappeTestCase):
	"""No desk JS class or object literal defines a method twice (the second copy silently wins)."""

	# Every top-level statement (a class, an object literal, anything not indented) starts a
	# new scope; a one-tab-indented `name(...) {` inside it is one of its methods.
	SCOPE_START = re.compile(r"^[^\s}/)\]]")
	METHOD = re.compile(r"^\t(?:async\s+|static\s+)?(?:(get|set)\s+)?(\w+)\s*\([^)]*\)\s*\{")
	KEYWORDS = frozenset({"if", "for", "while", "switch", "catch", "function", "return"})

	def shadowed_methods(self, path: Path) -> list[str]:
		found, seen = [], {}
		for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
			if self.SCOPE_START.match(line):
				seen = {}
				continue
			match = self.METHOD.match(line)
			if not match or match.group(2) in self.KEYWORDS:
				continue
			key = (match.group(1) or "", match.group(2))
			if key in seen:
				found.append(f"{path}:{lineno} {match.group(2)} (first at line {seen[key]})")
			else:
				seen[key] = lineno
		return found

	def test_no_desk_js_class_defines_a_method_twice(self):
		root = Path(frappe.get_app_path("frappe"))
		files = [
			path
			for path in root.rglob("*.js")
			if "node_modules" not in path.parts and "dist" not in path.parts and "lib" not in path.parts
		]
		shadowed = [entry for path in sorted(files) for entry in self.shadowed_methods(path)]
		self.assertEqual(shadowed, [], "A desk JS method is defined twice; the stale copy wins")


class TestDokosV16SidebarMirrorsAreTheApps(FrappeTestCase):
	"""@dokos: v16's copy of an app's workspace is not a sidebar the site made.

	`create_workspace_sidebar_for_workspaces` wrote a row opening on its own workspace, with
	neither `standard` nor `app`, for every public workspace that shipped no sidebar.
	"""

	@staticmethod
	def row(name: str, link_to: str | None = None) -> frappe._dict:
		home = frappe._dict(type="Link", link_type="Workspace", link_to=link_to or name, label="Home")
		return frappe._dict(name=name, standard=0, app=None, rows=[home])

	def test_a_copy_of_a_standard_workspace_is_the_apps(self):
		from frappe.patches.v16_0.sidebar_archive import is_custom

		workspace = frappe.get_all("Workspace", filters={"standard": 1}, pluck="name", limit=1)
		if not workspace:
			self.skipTest("no standard workspace on this site")
		self.assertFalse(is_custom(self.row(workspace[0])))

	def test_a_copy_of_a_removed_workspace_is_the_apps(self):
		from frappe.patches.v16_0.sidebar_archive import is_custom

		self.assertFalse(is_custom(self.row("Test Dokos Removed V16 Workspace")))

	def test_a_sidebar_the_site_made_stays_custom(self):
		from frappe.patches.v16_0.sidebar_archive import is_custom

		with patch.object(frappe.db, "get_value", return_value=0):
			self.assertTrue(is_custom(self.row("Test Dokos Site Workspace")))
		# a row that opens on another workspace is the site's arrangement, whatever that one is
		self.assertTrue(is_custom(self.row("Test Dokos Showroom", link_to="Website")))


class TestDokosBlockableModules(FrappeTestCase):
	"""@dokos: the block-module editor lists Workspace modules as `{name, label}` rows."""

	def test_rows_are_translated_name_label_dicts(self):
		from frappe.utils.modules import get_blockable_modules

		rows = get_blockable_modules()
		self.assertTrue(rows)
		for row in rows:
			self.assertEqual(set(row), {"name", "label"})
			self.assertEqual(row["label"], frappe._(row["name"]))
		self.assertEqual([r["label"] for r in rows], sorted(r["label"] for r in rows))

	def test_modules_come_from_workspaces(self):
		from frappe.utils.modules import get_blockable_module_names, get_modules_from_all_apps

		names = set(get_blockable_module_names())
		self.assertIn("Website", names)
		with_workspace = set(frappe.get_all("Workspace", pluck="module", distinct=1))
		without_workspace = {m.module_name for m in get_modules_from_all_apps()} - with_workspace
		self.assertTrue(without_workspace)
		self.assertFalse(
			names & without_workspace,
			"App modules without a Workspace are listed: the list must not be every app module",
		)

	def test_inactive_domain_workspace_is_hidden(self):
		from frappe.utils.modules import get_blockable_module_names

		workspace = frappe.get_doc(
			{
				"doctype": "Workspace",
				"name": "_Test Dokos Domain Workspace",
				"label": "_Test Dokos Domain Workspace",
				"title": "_Test Dokos Domain Workspace",
				"module": "Contacts",
				"restrict_to_domain": "_Test Dokos Domain",
			}
		)
		workspace.db_insert()
		self.addCleanup(frappe.db.delete, "Workspace", {"name": workspace.name})

		self.assertNotIn("Contacts", get_blockable_module_names())
		with patch("frappe.get_active_domains", return_value=["", "_Test Dokos Domain"]):
			self.assertIn("Contacts", get_blockable_module_names())

	def test_user_onload_sends_editor_rows(self):
		from frappe.desk.form.load import getdoc

		frappe.response.docs = []
		getdoc("User", "Administrator")
		rows = frappe.response.docs[0].get("__onload").get("all_modules")
		self.assertIn("Website", [r["name"] for r in rows])

	def test_module_editor_reads_name_and_label(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/module_editor.js"
		source = js.read_text(encoding="utf-8")
		self.assertIn("label: module.label", source)
		self.assertIn("value: module.name", source)


class TestDokosLogErrorDefaultTitle(FrappeTestCase):
	def test_untitled_error_log_is_titled_error(self):
		try:
			raise ValueError("_test dokos untitled error")
		except ValueError:
			error_log = frappe.log_error()
		self.addCleanup(frappe.db.delete, "Error Log", {"name": error_log.name})

		self.assertEqual(error_log.method, "Error")


class TestDokosNoDocumentTelemetry(FrappeTestCase):
	"""@dokos: saving, cancelling or discarding a document sends no telemetry event."""

	def test_capture_doc_does_not_reach_any_provider(self):
		from frappe.utils import telemetry

		with (
			patch.object(telemetry, "site_age", return_value=1),
			patch.object(telemetry, "is_pulse_enabled", return_value=True),
			patch.object(telemetry, "pulse_capture") as pulse_capture,
		):
			telemetry.capture_doc(frappe.new_doc("ToDo"), "Insert")

		pulse_capture.assert_not_called()
		self.assertIs(
			telemetry.capture_doc,
			telemetry._ph_capture_doc,
			"@dokos: frappe.utils.telemetry.capture_doc must stay the posthog provider's no-op "
			"(see #43233 port, dokos/dodock!11807).",
		)

	def test_form_save_does_not_capture_doc(self):
		from frappe.desk.form import save

		self.assertNotIn(
			"capture_doc",
			Path(save.__file__).read_text(),
			"@dokos: the fork ships no telemetry — desk/form/save.py must not call capture_doc "
			"(removed in c40199a13f8 / a38e7af111a).",
		)


class TestDokosGettextDocTypeExtraction(FrappeTestCase):
	"""DocType extraction keeps action labels and default values, with line numbers."""

	def test_actions_and_defaults_are_extracted(self):
		from io import BytesIO

		from frappe.gettext.extractors.doctype import extract

		doctype_json = frappe.as_json(
			{
				"doctype": "DocType",
				"name": "Test Ticket",
				"fields": [
					{"fieldname": "status", "fieldtype": "Data", "label": "Status", "default": "Draft"},
					{"fieldname": "count", "fieldtype": "Int", "label": "Count", "default": "0"},
				],
				"actions": [{"label": "Escalate", "action_type": "Server Action"}],
			}
		)
		lines = doctype_json.splitlines()
		messages = {
			message: lineno
			for lineno, _funcname, message, _comments in extract(BytesIO(doctype_json.encode()))
		}

		self.assertIn("Draft", messages)
		self.assertNotIn("0", messages)
		self.assertIn("Escalate", messages)
		self.assertIn('"label": "Escalate"', lines[messages["Escalate"] - 1])
		self.assertIn('"default": "Draft"', lines[messages["Draft"] - 1])


class TestDokosConnectionSummaryFields(FrappeTestCase):
	"""get_open_count() carries summary_fields and docname into every external-link count."""

	LINKS = frappe._dict(
		fieldname="customer",
		transactions=[
			{
				"items": ["Sales Invoice"],
				"summary_fields": {"Sales Invoice": {"field": "grand_total", "label": "Total"}},
			},
			{"items": ["Sales Invoice"], "fieldname": "party"},
		],
	)

	def get_counts(self):
		from frappe.desk import notifications

		doc = frappe._dict(meta=frappe._dict(get_dashboard_data=lambda: self.LINKS, custom=1))
		with (
			patch.object(notifications.frappe, "get_lazy_doc", return_value=doc),
			patch.object(notifications, "has_external_link_field", return_value=True),
			patch.object(notifications, "get_dynamic_link_filters", return_value=None),
			patch.object(notifications, "get_child_doctypes_with_field", return_value=[]),
			patch.object(notifications, "get_doc_count", return_value=(1, "SINV-1")),
			patch.object(notifications, "get_filters_for", return_value=None),
			patch.object(notifications, "get_field_sum", return_value=42),
		):
			return notifications._get_linked_document_counts("Customer", "CUST-1")["count"]

	def test_each_link_field_keeps_summary_and_docname(self):
		found = self.get_counts()["external_links_found"]
		self.assertEqual([d["fieldname"] for d in found], ["customer", "party"])
		for d in found:
			self.assertEqual(d["docname"], "SINV-1")
			self.assertEqual(d["total_sum"], 42)
			self.assertEqual(d["total_sum_label"], "Total")

	def test_link_shared_by_child_tables_keeps_summary_and_open_filters(self):
		from frappe.desk import notifications

		get_doc_count = patch.object(notifications, "get_doc_count", return_value=1)
		with (
			patch.object(notifications.frappe, "get_list", side_effect=[["SINV-1"], ["SINV-1", "SINV-2"]]),
			patch.object(notifications, "get_filters_for", return_value={"status": "Unpaid"}),
			patch.object(notifications, "get_field_sum", return_value=42),
			get_doc_count as doc_count,
		):
			result = notifications.get_external_links_in_child_tables(
				"Sales Invoice",
				"ITEM-1",
				"item_code",
				["Sales Invoice Item", "Packed Item"],
				{},
				{"field": "grand_total", "label": "Total"},
			)

		self.assertEqual(result["names"], ["SINV-1", "SINV-2"])
		self.assertEqual(result["total_sum"], 42)
		self.assertEqual(
			doc_count.call_args.args[1], {"name": ("in", ["SINV-1", "SINV-2"]), "status": "Unpaid"}
		)

	def test_link_shared_by_child_tables_counts_unknown_column_as_unknown(self):
		from frappe.desk import notifications

		with (
			patch.object(notifications.frappe, "get_list", side_effect=Exception("Unknown column")),
			patch.object(notifications.frappe.db, "is_missing_table_or_column", return_value=True),
		):
			result = notifications.get_external_links_in_child_tables(
				"Sales Invoice", "ITEM-1", "item_code", ["Sales Invoice Item", "Packed Item"], {}
			)

		self.assertEqual(result["count"], "?")


class TestDokosTestModulesImportUnittest(FrappeTestCase):
	"""A test module that uses ``unittest.<x>`` (the fork's @dokos skips) keeps ``import unittest``."""

	def test_unittest_references_are_imported(self):
		import ast

		missing = []
		for path in Path(frappe.get_app_path("frappe")).rglob("test_*.py"):
			tree = ast.parse(path.read_text())
			uses = any(
				isinstance(node, ast.Name) and node.id == "unittest" and isinstance(node.ctx, ast.Load)
				for node in ast.walk(tree)
			)
			imports = any(
				isinstance(node, ast.Import) and any((a.asname or a.name) == "unittest" for a in node.names)
				for node in ast.walk(tree)
			)
			if uses and not imports:
				missing.append(str(path.relative_to(frappe.get_app_path("frappe"))))

		self.assertEqual(
			missing,
			[],
			"@dokos: these test modules reference `unittest` without importing it "
			"(an upstream import line replaced `import unittest` during a port).",
		)


class TestDokosPdfCoverPagesLazyImports(FrappeTestCase):
	"""@dokos: get_pdf() cover pages survive the pypdf lazy-import port (dokos/dodock!11984)."""

	def test_get_pdf_keeps_cover_parameter(self):
		from frappe.utils.pdf import get_pdf

		self.assertIn(
			"cover",
			inspect.signature(get_pdf).parameters,
			"@dokos: get_pdf() must keep its `cover` parameter (CoverPages). Its annotations must "
			"also stay quoted when pypdf is only imported under TYPE_CHECKING.",
		)

	def test_get_print_passes_cover_pages_to_get_pdf(self):
		# @dokos: the #45706 port resolved get_print's get_pdf call to upstream's
		# one-liner, so the Print Format's cover pages were never sent.
		from pypdf import PdfWriter

		from frappe.utils.print_utils import get_print

		todo = frappe.get_doc({"doctype": "ToDo", "description": "cover page guard"}).insert()
		self.addCleanup(todo.delete)
		writer, pdf = PdfWriter(), io.BytesIO()
		writer.add_blank_page(width=72, height=72)
		writer.write(pdf)
		with patch("frappe.utils.pdf.get_pdf", return_value=pdf.getvalue()) as get_pdf:
			get_print("ToDo", todo.name, as_pdf=True, pdf_generator="wkhtmltopdf")

		cover = get_pdf.call_args.kwargs.get("cover")
		self.assertIsNotNone(
			cover, "@dokos: get_print() must pass the Print Format's cover pages to get_pdf(cover=...)."
		)
		self.assertEqual(set(cover), {"front", "back"})

	def test_cover_page_read_returns_a_reader(self):
		from pypdf import PdfReader, PdfWriter

		from frappe.utils.pdf import CoverPages

		writer = PdfWriter()
		writer.add_blank_page(width=72, height=72)
		with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
			writer.write(f)
			f.flush()
			file_doc = frappe._dict(get_full_path=lambda: f.name)
			with (
				patch.object(frappe.db, "get_value", return_value="/files/cover.pdf"),
				patch.object(frappe.db, "exists", return_value="cover-file"),
				patch.object(frappe, "get_doc", return_value=file_doc),
			):
				reader = CoverPages("Cover").read("Cover")

		self.assertIsInstance(reader, PdfReader)
		self.assertEqual(len(reader.pages), 1)


class TestDokosTypingValidationsLazyImports(FrappeTestCase):
	"""@dokos: forced type checking still skips *args/**kwargs (needs ``import inspect``)."""

	def test_force_types_skips_var_parameters(self):
		from frappe.utils.typing_validations import transform_parameter_types

		def method(name: str, **kwargs):
			return name

		args, _kwargs = transform_parameter_types(method, ("x",), {"extra": 1}, force_types=True)
		self.assertEqual(args, ["x"])


class TestDokosContactPermissions(FrappeTestCase):
	"""@dokos: Contact is open to every desk user, not to the ERPNext role list (8dfad0cf07)."""

	@staticmethod
	def _permissions():
		path = Path(frappe.get_app_path("frappe")) / "contacts/doctype/contact/contact.json"
		return {perm["role"]: perm for perm in json.loads(path.read_text())["permissions"]}

	def test_desk_user_has_full_access_and_all_stays_owner_scoped(self):
		perms = self._permissions()
		desk_user = perms.get("Desk User") or {}
		for right in ("create", "read", "write", "delete"):
			self.assertEqual(
				desk_user.get(right),
				1,
				f"@dokos: Contact must grant {right} to Desk User, so any desk user can manage contacts.",
			)
		self.assertFalse(desk_user.get("if_owner"), "@dokos: the Desk User row must not be owner-scoped.")
		self.assertEqual(
			(perms.get("All") or {}).get("if_owner"),
			1,
			"@dokos: the All row must stay owner-scoped, so website users only see their own contacts.",
		)

	def test_no_erpnext_role_rows(self):
		self.assertNotIn(
			"Sales User",
			self._permissions(),
			"@dokos: Contact must not list the ERPNext roles. Dodock does not ship them; "
			"a re-import of upstream's contact.json pasted them back.",
		)


class TestDokosQueryEngineAggregateState(FrappeTestCase):
	"""@dokos: Engine keeps the Postgres order-by state that backport !9146 added."""

	def test_plain_query_initialises_aggregate_state(self):
		from frappe.database.query import Engine

		engine = Engine()
		engine.get_query("ToDo", fields=["name"], order_by="modified desc")
		self.assertIs(
			getattr(engine, "is_aggregate_query", None),
			False,
			"@dokos: get_query() must set is_aggregate_query, the Postgres order-by path reads it.",
		)
		self.assertEqual(
			getattr(engine, "_grouped_queries", None),
			set(),
			"@dokos: get_query() must set _grouped_queries, the Postgres order-by path reads it.",
		)

	def test_order_field_normalisation_works_without_group_by(self):
		from frappe.database.query import Engine
		from frappe.query_builder import functions

		engine = Engine()
		engine.get_query("ToDo", fields=["name"])
		field = frappe.qb.DocType("ToDo").modified
		self.assertIsInstance(engine._normalize_postgres_order_field(field), functions.Max)


class TestDokosEmailGroupSyncCancellationUsesRq(FrappeTestCase):
	"""@dokos: v5 mailing list syncs are RQ jobs; the develop-only Background Task must not leak in."""

	def make_running_log(self):
		group = make_email_group(f"Guard Sync Cancel {frappe.generate_hash(length=8)}")
		log = frappe.get_doc(
			{
				"doctype": "Email Group Sync Log",
				"email_group": group.name,
				"trigger": "Manual",
				"status": "Running",
				"details": '{"sources": []}',
			}
		).insert()
		log.db_set("background_task_id", f"email_group_sync::{log.name}")
		return group, log

	def fake_job(self, log, status):
		from unittest.mock import Mock

		return Mock(id=f"site||email_group_sync||{log.name}", get_status=Mock(return_value=status))

	def test_sync_history_reads_the_rq_job(self):
		from rq.job import JobStatus

		from frappe.email.doctype.email_group.email_group import get_email_group_sync_logs

		group, log = self.make_running_log()
		with patch(
			"frappe.utils.background_jobs.get_job", return_value=self.fake_job(log, JobStatus.STARTED)
		) as get_job:
			runs = get_email_group_sync_logs(group.name)

		get_job.assert_called_with(f"email_group_sync::{log.name}")
		self.assertTrue(
			runs[0].can_cancel, "@dokos: a running sync must be cancellable from its RQ job status."
		)

	def test_cancel_stops_the_rq_job(self):
		from rq.job import JobStatus

		from frappe.email.doctype.email_group.email_group import cancel_email_group_sync

		_group, log = self.make_running_log()
		job = self.fake_job(log, JobStatus.STARTED)
		with (
			patch("frappe.utils.background_jobs.get_job", return_value=job),
			patch("rq.command.send_stop_job_command") as stop_job,
		):
			cancel_email_group_sync(log.name)

		self.assertEqual(stop_job.call_args.kwargs["job_id"], job.id)
		self.assertEqual(frappe.db.get_value("Email Group Sync Log", log.name, "status"), "Cancelled")

	def test_no_orphan_doctype_controller(self):
		root = Path(frappe.get_app_path("frappe"))
		# Pre-existing controller shim kept for an old DocType name.
		legacy = {"integrations/doctype/social_login_keys/social_login_keys.py"}
		orphans = [
			str(controller.relative_to(root))
			for controller in root.glob("*/doctype/*/*.py")
			if controller.stem == controller.parent.name
			and not controller.with_suffix(".json").exists()
			and str(controller.relative_to(root)) not in legacy
		]
		self.assertEqual(
			orphans, [], "@dokos: a DocType controller without its JSON was ported from another branch."
		)

	def test_patches_txt_has_only_known_sections(self):
		from frappe.modules.patch_handler import PatchType

		known = {f"[{patch_type.value}]" for patch_type in PatchType}
		path = Path(frappe.get_app_path("frappe", "patches.txt"))
		sections = {line.strip() for line in path.read_text().splitlines() if line.startswith("[")}
		self.assertEqual(
			sections - known,
			set(),
			"@dokos: patch_handler silently skips unknown sections, so their patches never run.",
		)


class DokosAssignmentMixin:
	"""An app's `extend_doctype_class` mixin for ToDo."""

	def dokos_mixin_marker(self):
		return "mixin"


class DokosOtherAppToDo(ToDo):
	"""Another app's `override_doctype_class` for ToDo."""


class DokosFallbackToDo(DokosAssignmentMixin, ToDo):
	"""The same app's fallback override for Frappe < 16: the mixin baked into the controller."""


class DokosStandaloneToDo(ToDo):
	"""An override that does not carry the app's mixin, kept alongside the extension."""


class TestDokosOverrideFallbackForExtension(IntegrationTestCase):
	"""@dokos: an override that already inherits an extension class of the DocType is skipped.

	Apps such as CRM declare an `extend_doctype_class` mixin and, when
	`frappe.__version__ < 16`, an `override_doctype_class` fallback that is the mixin plus the
	controller. Dodock reports its own major version (5, 6), so both hooks apply. The fallback then
	replaces the overrides of other apps (Helpdesk's Assignment Rule), and the extended class
	`(Mixin, Fallback)` has no consistent MRO: inbound emails failed to create HD Tickets.
	"""

	EXTENSION = "frappe.tests.test_dokos_specificities.DokosAssignmentMixin"
	OTHER = "frappe.tests.test_dokos_specificities.DokosOtherAppToDo"
	FALLBACK = "frappe.tests.test_dokos_specificities.DokosFallbackToDo"
	STANDALONE = "frappe.tests.test_dokos_specificities.DokosStandaloneToDo"

	def get_todo_controller(self, overrides):
		hooks = {
			"override_doctype_class": {"ToDo": overrides},
			"extend_doctype_class": {"ToDo": [self.EXTENSION]},
		}
		with self.patch_hooks(hooks), patch.dict(frappe.controllers, {frappe.local.site: {}}):
			return get_controller("ToDo")

	def test_fallback_override_keeps_other_app_override(self):
		controller = self.get_todo_controller([self.OTHER, self.FALLBACK])
		self.assertTrue(issubclass(controller, DokosOtherAppToDo))
		self.assertTrue(issubclass(controller, DokosAssignmentMixin))
		self.assertFalse(issubclass(controller, DokosFallbackToDo))

	def test_fallback_override_alone_does_not_break_the_mro(self):
		controller = self.get_todo_controller([self.FALLBACK])
		self.assertTrue(issubclass(controller, DokosAssignmentMixin))
		self.assertEqual(controller({"doctype": "ToDo"}).dokos_mixin_marker(), "mixin")

	def test_override_without_the_mixin_is_kept(self):
		controller = self.get_todo_controller([self.STANDALONE])
		self.assertTrue(issubclass(controller, DokosStandaloneToDo))
		self.assertTrue(issubclass(controller, DokosAssignmentMixin))

	def test_extension_already_inherited_by_the_base_is_skipped(self):
		with self.patch_hooks({"extend_doctype_class": {"ToDo": [self.EXTENSION]}}):
			self.assertIs(_get_extended_class(DokosFallbackToDo, "ToDo"), DokosFallbackToDo)


class TestDokosQueryReportAttachments(FrappeTestCase):
	"""query_report.run returns the prepared report attachments (see catalog)."""

	def test_query_report_imports_get_attachments(self):
		from frappe.desk import query_report
		from frappe.desk.form.load import get_attachments

		self.assertIs(getattr(query_report, "get_attachments", None), get_attachments)


class TestDokosAutosuggestMissingTitle(FrappeTestCase):
	"""A link search row without its non-virtual title column falls back to the name (see catalog)."""

	def test_row_without_title_falls_back_to_name(self):
		from unittest.mock import patch

		from frappe.desk import search

		meta = frappe._dict(
			name="Dokos Titled",
			show_title_field_in_link=1,
			title_field="title",
			translated_doctype=0,
			get_field=lambda fieldname: frappe._dict(fieldname=fieldname, is_virtual=0),
		)
		with patch.object(search.frappe, "get_meta", return_value=meta):
			rows = search.build_for_autosuggest([("DOC-0001",)], "Dokos Titled")

		self.assertEqual(rows[0]["value"], "DOC-0001")
		self.assertEqual(rows[0]["label"], "DOC-0001")

	def test_virtual_title_is_computed(self):
		from unittest.mock import patch

		from frappe.desk import search

		field = frappe._dict(fieldname="title", is_virtual=1)
		meta = frappe._dict(
			name="Dokos Titled",
			show_title_field_in_link=1,
			title_field="title",
			translated_doctype=0,
			get_field=lambda fieldname: field,
		)
		doc = frappe._dict(get_virtual_field_value=lambda docfield: "Computed title")
		with (
			patch.object(search.frappe, "get_meta", return_value=meta),
			patch.object(search.frappe, "get_doc", return_value=doc),
		):
			rows = search.build_for_autosuggest([("DOC-0001",)], "Dokos Titled")

		self.assertEqual(rows[0]["label"], "Computed title")

	def test_hidden_link_cannot_ignore_user_permissions(self):
		from unittest.mock import patch

		from frappe.desk import search

		field = frappe._dict(fieldtype="Link", options="User", ignore_user_permissions=1, hidden=1)
		meta = frappe._dict(fields=[field], get_table_fields=lambda: [], get_field=lambda name: field)
		with patch.object(search.frappe, "get_meta", return_value=meta):
			allowed = search.validate_ignore_user_permissions("Parent", "user", "User")

		self.assertIs(allowed, False)


class TestDokosSBOMGitLabPurl(FrappeTestCase):
	"""The repository purl of a GitLab-hosted app says "gitlab" (see catalog: SBOM)."""

	def test_gitlab_repository_gives_gitlab_purl(self):
		from frappe.utils.sbom.spdx import _repository_purl

		self.assertEqual(
			_repository_purl("https://gitlab.com/dokos/dodock.git", "ABC123"),
			"pkg:gitlab/dokos/dodock@abc123",
		)

	def test_app_package_uses_gitlab_purl(self):
		from frappe.utils.sbom.collector import App
		from frappe.utils.sbom.spdx import _app_package, _SPDXIds

		app = App(name="dodock", repository_url="https://gitlab.com/dokos/dodock", commit="abc123")
		refs = [ref["referenceLocator"] for ref in _app_package(app, _SPDXIds())["externalRefs"]]

		self.assertEqual(refs, ["pkg:gitlab/dokos/dodock@abc123"])


class TestDokosDashboardWidgets(FrappeTestCase):
	"""@dokos: the chart and number card widgets keep their fork code through the islands port.

	The Insights dashboards port (PR #45046, dokos/dodock!13060) rewrote both widgets
	to mount islands. It removed ChartWidget.clear_unsupported_filter_values() but kept
	its `// @dokos` call in make_chart(), and dropped the number card's `--card-color`.
	"""

	WIDGETS = ("chart_widget.js", "number_card_widget.js")

	def _source(self, name):
		return (Path(frappe.get_app_path("frappe")) / "public/js/frappe/widgets" / name).read_text()

	def test_dokos_method_calls_resolve(self):
		for name in self.WIDGETS:
			source = self._source(name)
			defined = set(re.findall(r"^\t(?:async )?(\w+)\([^)]*\) \{$", source, re.M))
			called = {
				method
				for line in source.splitlines()
				if "@dokos" in line
				for method in re.findall(r"\bthis\.(\w+)\(", line)
			}
			with self.subTest(widget=name):
				self.assertFalse(
					called - defined,
					f"@dokos: {name} calls methods it no longer defines: {sorted(called - defined)}",
				)

	def test_number_card_exposes_card_color(self):
		self.assertIn(
			'style.setProperty("--card-color", this.card_doc.color)',
			self._source("number_card_widget.js"),
			"@dokos: the number card must expose its colour as --card-color for desktop.scss.",
		)


class TestDokosPasswordReuseCheck(FrappeTestCase):
	"""@dokos: a new password equal to the current one is refused (dokos/dodock!9146)."""

	def test_update_password_resolves_the_reuse_check(self):
		from frappe.core.doctype.user import user as user_module

		self.assertTrue(
			callable(getattr(user_module, "is_password_reused", None)),
			"@dokos: frappe/core/doctype/user/user.py must import is_password_reused; "
			"update_password() calls it.",
		)

	def test_is_password_reused_matches_only_the_current_password(self):
		from frappe.utils.password import is_password_reused, update_password

		user = "test@example.com"
		current = frappe.generate_hash()
		update_password(user, current)

		self.assertTrue(is_password_reused(user, current))
		self.assertFalse(is_password_reused(user, frappe.generate_hash()))


class TestDokosFirstPasswordSizeMessage(FrappeTestCase):
	"""@dokos: the oversize error of set_first_password stays translated (PR #47641 port)."""

	def test_oversized_first_password_message_is_translated(self):
		from frappe.auth import MAX_PASSWORD_SIZE
		from frappe.core.doctype.user.user import set_first_password

		with print_language("fr"), self.assertRaises(frappe.ValidationError) as raised:
			set_first_password("x" * (MAX_PASSWORD_SIZE + 1))

		self.assertEqual(
			str(raised.exception),
			"La taille du mot de passe dépasse la taille maximum autorisée.",
		)


class TestDokosWaitForJobHelper(TestCase):
	"""@dokos: frappe.tests.utils.wait_for_job() stays, test_email_oauth.py imports it."""

	def test_wait_for_job_returns_at_once_without_a_worker(self):
		import time

		from frappe.tests import utils

		with patch("frappe.tests.utils.test_capabilities.is_test_service_available", return_value=False):
			started = time.monotonic()
			utils.wait_for_job("dokos-never-enqueued", wait_timeout=5)
		self.assertLess(time.monotonic() - started, 1)


class TestDokosInstallerCompatibility(FrappeTestCase):
	"""@dokos: app aliases and Dodock version compatibility survive upstream ports."""

	def test_dokos_alias_is_normalized_before_installation(self):
		from frappe.installer import install_app

		with (
			patch.dict(frappe.local.flags, {"in_install": None}),
			patch("frappe.clear_cache", side_effect=RuntimeError("stop")),
		):
			with self.assertRaisesRegex(RuntimeError, "stop"):
				install_app("dokos")
			self.assertEqual(frappe.flags.in_install, "erpnext")

	def test_supported_apps_use_dodock_version_check(self):
		from types import SimpleNamespace

		from frappe.installer import monkey_patch_before_install_version_check

		module = SimpleNamespace()
		with patch("frappe.get_module", return_value=module), patch("frappe.__version__", "5.0.0"):
			monkey_patch_before_install_version_check("gameplan")
			module.check_frappe_version()


class TestDokosEmailRawHtml(FrappeTestCase):
	def test_raw_html_without_template_is_disabled(self):
		from frappe.core.doctype.communication.email import make

		with (
			patch("frappe.permissions.is_system_user", return_value=True),
			patch("frappe.has_permission"),
			patch("frappe.core.doctype.communication.email._make") as make_communication,
			self.assertWarns(UserWarning),
		):
			make(raw_html=True)

		self.assertFalse(make_communication.call_args.kwargs["raw_html"])


class TestDokosEmailReceiverImport(TestCase):
	"""@dokos: incoming email keeps its type-checking imports."""

	def test_email_receiver_imports(self):
		from frappe.email.receive import Email

		self.assertTrue(callable(Email))


class TestDokosEmailSubjectHeader(FrappeTestCase):
	"""@dokos: ``EMail.make`` encodes the Subject with ``email.header.Header``.

	Dodock sends mail with ``policy.SMTP`` (a2140d2d0aa) and encodes the subject itself.
	Upstream builds the Subject from the plain string and no longer imports ``Header``, so a
	port that takes the upstream import block leaves the fork's Subject line with an undefined
	name: every outgoing email fails with ``NameError``.
	"""

	def test_non_ascii_subject_is_encoded(self):
		from frappe.email.email_body import get_email

		mail = get_email(
			recipients=["recipient@example.com"],
			sender="sender@example.com",
			subject="Réunion d'équipe",
			msg="Bonjour",
		).as_string()

		subject_line = next(line for line in mail.splitlines() if line.startswith("Subject:"))
		self.assertIn("=?utf-8?", subject_line.lower())


class TestDokosSQLiteSearchBusyTimeout(TestCase):
	"""@dokos: the search index connection waits on a locked database instead of failing."""

	def test_set_pragmas_sets_busy_timeout(self):
		from unittest.mock import MagicMock

		from frappe.search.sqlite_search import SQLiteSearch

		cursor = MagicMock()
		SQLiteSearch._set_pragmas(None, cursor)

		statements = [call.args[0] for call in cursor.execute.call_args_list]
		self.assertTrue(
			any("busy_timeout" in statement for statement in statements),
			"@dokos: SQLiteSearch._set_pragmas() lost PRAGMA busy_timeout",
		)


class TestDokosMissingSequenceNumericSeed(TestCase):
	"""@dokos: a recreated sequence starts after the highest numeric name (PR #48517 port)."""

	def test_create_missing_sequences_seeds_from_numeric_names(self):
		from unittest.mock import MagicMock

		from frappe.database import sequence

		fake_db = MagicMock(db_type="mariadb")
		fake_db.sql.return_value = [[10]]
		with (
			patch("frappe.get_all", return_value=["Legacy Autoincrement"]),
			patch.object(sequence, "db", fake_db),
			patch.object(sequence, "_get_existing_sequences", return_value=set()),
			patch.object(sequence, "create_sequence") as create_sequence,
		):
			self.assertEqual(sequence.create_missing_sequences(), ["Legacy Autoincrement"])

		query = fake_db.sql.call_args.args[0]
		self.assertIn("REGEXP '^[0-9]+$'", query, "@dokos: non-numeric names must be ignored")
		create_sequence.assert_called_once_with("Legacy Autoincrement", check_not_exists=True, start_value=11)


def app_screen_permission_with_app_info(app_info):
	"""Guard fixture: an `add_to_apps_screen` callback that takes app_info."""
	return app_info.get("name") == "guard-app"


def app_screen_permission_no_args():
	"""Guard fixture: the upstream zero-argument callback shape."""
	return True


def app_screen_permission_with_optional_user(user=None):
	"""Guard fixture: a callback whose optional first argument is not app_info (Insights shape)."""
	return user is None


class TestDokosAppScreenPermissionCallback(TestCase):
	"""@dokos: `_has_app_screen_permission()` passes app_info only to callbacks that ask for it."""

	def test_callback_receives_app_info_when_it_asks_for_it(self):
		from frappe.boot import _has_app_screen_permission

		path = f"{__name__}.app_screen_permission_with_app_info"
		self.assertTrue(_has_app_screen_permission(path, {"name": "guard-app"}))
		self.assertFalse(_has_app_screen_permission(path, {"name": "other-app"}))

	def test_zero_argument_callback_still_supported(self):
		from frappe.boot import _has_app_screen_permission

		path = f"{__name__}.app_screen_permission_no_args"
		self.assertTrue(_has_app_screen_permission(path, {"name": "guard-app"}))

	def test_optional_argument_with_another_name_keeps_its_default(self):
		from frappe.boot import _has_app_screen_permission

		path = f"{__name__}.app_screen_permission_with_optional_user"
		self.assertTrue(_has_app_screen_permission(path, {"name": "guard-app"}))
