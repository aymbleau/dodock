# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Regression guard for Dokos-specific (``@dokos`` / ``@lne``) customizations in frappe (Dodock).

This module asserts the *behaviour* of fork customizations directly, so a future
upstream port or refactor cannot drop them again without a red test.

This is the **index** for the guard suite: the test classes themselves live in
per-domain modules under ``frappe/tests/dokos_specificities/`` and are aggregated here by
the imports at the bottom. Running ``--module frappe.tests.test_dokos_specificities`` runs
every guard exactly once (the sub-modules are intentionally *not* ``test_*.py``, so app-wide
discovery does not pick them up a second time). A single domain can be run directly with
``--module frappe.tests.dokos_specificities.<module>``.

Source-text guards have moved to forktool
-----------------------------------------
The assertions that only ever read a file — "this literal is still in this
source" — now live in forktool's ``config/hotspots.yaml`` as ``assert:`` blocks
and are evaluated by ``ft do guard-lint`` and by ``ft do maintain-mrs`` against
an MR's diff. They needed a bench and a site here to do something a checkout can
answer, and a pointer from that file back to a class here had already rotted
once (three entries named a class that never existed).

What stays here is what a substring predicate cannot express: statement
ordering, AST binding, rendered JSON ``field_order``, directory walks,
properties of a *set* of matches, and guards that must tell a live line from a
commented one. Rows below that were migrated are marked "-> forktool hotspots".
Where a class is still named, it still exists but may now guard less than the
row implies — check the class before relying on the row.

Coverage catalog — every identified specificity and where it is guarded.
- Quick entry runs post-save callbacks for submittable drafts -> playwright/tests/dialog_primary_action.spec.js; inline // @dokos in frappe/public/js/frappe/form/quick_entry.js
- Cached link fields remain available after conflicting metadata ports -> document_runtime.py (TestDokosCachedLinkFields)
- PackageRelease.export_files() calls create_folders() before writing the package files    -> document_runtime.py (TestDokosPackageReleaseCreatesFolders)
  (origin 34fa69d45f1). The frappe#48218 port (!13550) dropped the call (Mode A).
"HERE" = a test in the suite (see the file manifest below for which module);
otherwise the existing test file that exercises it, or "inline // @dokos in <path>" for
JS/Vue/HTML behaviour that has no runtime Python test.

- Queued mail with an unsubscribe link sets List-Unsubscribe to Reply-To (5ceea19f334);      -> communication.py (TestDokosListUnsubscribeHeader)
  the frappe#48265 port (!13569) dropped it with the set_thread_headers extraction (Mode A).
- Auto email report links retain encoded filters -> email/doctype/auto_email_report/test_auto_email_report.py (test_report_url_has_filters)
  and query_report.py (TestDokosAutoEmailReportUrlFilters): the frappe#48330 port (!13632) dropped
  the get_url_to_report_with_filters import (Mode A, NameError).
- The User Type "set the {2} field" message translates its role, label and DocType     -> permissions.py (TestDokosUserTypePermissionMessageTranslated)
  (f6809d49ea2); the frappe#48330 port (!13632) took upstream's untranslated arguments (Mode B).
- Web Form accept() only decodes Attach values holding the ';base64' data-URI marker     -> web_form.py (TestDokosWebFormBase64AttachDetection)
  (39753101e58); the frappe#48489 port (!13696) took upstream's bare "base64" (Mode B).
- Mailing-list preference links accept POST and omit email; help categories retain their list provider -> guest_endpoints.py (TestDokosGuestPort)

Desk UI
- Comment deletion updates the timeline without realtime (06ec8a398b4), delete_doc shares  -> desk_ui.py (TestDokosDeskRestV2PortSpecificities)
  one request with skip_confirm, MultiSelectDialog accepts get_child_result overrides.
  The frappe#48636 port (!13793) broke the three.
- Playwright locates the framework tile by the Dodock title -> inline // @dokos in playwright/tests/app_landing.spec.js
- Web-form uploads and table controls retain Vue and Sortable globals -> inline // @dokos in frappe/public/js/web_form.bundle.js
- Studio repository builds include only published page scripts -> frappe/studio/doctype/studio_app/test_studio_app.py (TestStudioAppBuilder)
- Studio custom component discovery is scoped to the active app -> inline // @dokos in studio/frontend/src/runtime/renderer.ts and src/runtime/data/vueComponents.ts
- Studio containers render as semantic elements (CONTAINER_ELEMENTS) -> inline // @dokos in studio/frontend/src/runtime/utils/block.ts, cypress/component/blocks.cy.ts
- Attach control renders filenames as text to prevent HTML injection -> inline // @dokos in frappe/public/js/frappe/form/controls/attach.js
- List sidebar group-by and quick filters offer "Submitted By" (_submitted_by) next to       -> inline // @dokos in
  assigned_to/owner/tags. The frappe#48396 port (!13648) took upstream's is_virtual guard      frappe/public/js/frappe/list/list_view.js
  over both lines and dropped it (Mode A); restored inside the is_virtual guard.              and list/base_list.js
- Workspace block dropdown hides the translated Shrink item when allow_resize is false;       -> inline // @dokos in
  the frappe#48396 port (!13648) compared against the raw "Shrink" label (Mode B).            frappe/public/js/frappe/views/workspace/blocks/block.js
- Website Theme text_color also sets $text-color (e19912a401d); the frappe#48396 port        -> website_theme_template.scss (no marker:
  (!13648) dropped it with upstream's one-line text_color block (Mode B).                       SCSS Jinja template, restored verbatim)
- Map view popups come from get_popup() with the full row (list/preview fields) and         -> inline // @dokos in
  get_popup_content() stays disabled (c63fb09694a). The frappe#48327 port (!13595)             frappe/public/js/frappe/views/map/map_view.js
  re-enabled upstream's name-only properties and popup (Mode A); restored, and its
  show_title_field_in_link title moved into get_popup().
- The awesome bar records each pick in frappe.search.memory and re-pins it after the        -> desk_ui.py (TestDokosAwesomeBarSearchMemory)
  awesomebar_search hook results. The mobile-shell port (frappe#44070, !11869) moved both
  paths into open_option / merge_hook_results and dropped the two calls; the phone search
  page now records and pins through the same methods. The frappe#45680 port (!12485)
  dropped the phone page's record call again; restored. The frappe#48367 port (!13630)
  dropped it a third time (the page now wraps each option as item.option); restored.
- The phone notifications page labels its Unread / Read tabs in the "Notifications tab"   -> desk_ui.py (TestDokosPhoneNotificationsTabContext)
  context ("Non lues" / "Lues", 9bf92f7578d). The frappe#48367 port (!13630) moved the
  tabs into @framework/ui/mobile without context; the page passes its own tabs again.
- The awesome bar's "Search for {0}" option starts with the search icon, kept outside     -> desk_ui.py (TestDokosAwesomeBarSearchForIcon)
  the translated string (make_icon("search") + __(...)). The frappe#48394 port (!13636)
  took upstream's label without the icon; restored.
- Page menu items pass their menu_description data to the menu as `description`           -> desk_ui.py (TestDokosPageMenuItemDescription)
  (grouped list actions, 5f0813df1fc). The frappe#45680 port (!12485) replaced it with
  upstream's `theme`; both are kept.
- Playwright: the date-column period picker test ("filters by period from a date column   -> inline // @dokos in playwright/tests/list_view.spec.js
  header (@dokos)") was deleted by the frappe#45680 port (!12485); restored.
- File uploader: an Attach field with forced visibility (forced_file_visibility) hides    -> inline <!-- @dokos --> in
  the Private toggle in FilePreview. The frappe#46201 port (!12554) dropped the              frappe/public/js/frappe/file_uploader/FileUploader.vue
  `&& !forced_file_visibility`; restored. The DocType's force_private_attachments wins
  over a field forced to "Public" on upload.
- Form Builder: the options property editor clears max_height (2b137bd23ac, untagged).     -> desk_ui.py (TestDokosFormBuilderOptionsMaxHeight)
  The !11869 rewrite of that block dropped it.
- List filters (frappe#44063 port): the filter banner's Filter.get_filter_button_text(),    -> desk_ui.py (TestDokosFilterPanelPortSpecificities)
  the virtual child-table field skip in FieldSelect (326277669a8) and the
  has-active-filters tint of the Filter / dashboard chart button. The port dropped all three.
  The frappe#47986 port (!13320) dropped the JSON / Code / Markdown Editor / HTML Editor
  -> Data coercion of Filter.make_field() (819f988cacb, untagged); restored and tagged.
- Form Builder: .form-container keeps no background-color (21e13503ffe).                 -> desk_ui.py (TestDokosFormBuilderContainerBackground)
- Calendar get_system_datetime() formats in English (ec397d6d417): ar/fa locales write    -> desk_ui.py (TestDokosCalendarSystemDatetimeEnglish)
  non-Latin digits. The frappe#48345 port (!13609) dropped `locale("en")`; restored.          + inline // @dokos in views/calendar/calendar.js
- frappe.FullCalendar.LimitedPlugins / ResourcesPlugins (calendar view, Planning view,     -> inline // @dokos in
  bookings app) and the calendar's preferred_language cookie locale. The frappe#48400 port    frappe/public/js/calendar.bundle.js
  (!13649) replaced the bundle with upstream's and dropped both sets (Mode A); restored         and views/calendar/calendar.js
  next to upstream's locales-all and user time format.
  The frappe#45027 port (!12166) turned it back on.
- A Server Script form is disabled while server scripts are off (93e6440086f). The         -> desk_ui.py (TestDokosServerScriptDisabledFormReadOnly)
  frappe#47763 port (!13633) dropped frm.disable_form(); restored.
- Trim Table has one handler, on DocTypeController (index.js, 2ff4ae1b1db). The           -> desk_ui.py (TestDokosTrimTableSingleHandler)
  frappe#47763 port (!13633) re-added upstream's customize_form.js handler (double
  confirm); removed.
- A number card sets --card-color from its color in render_card(), island cards too    -> desk_ui.py (TestDokosNumberCardColorVariable)
  (57fdfe6d2fd). The frappe#45074 port (!12222) dropped it.
- Flow's launcher treats /desk as an app root through frappe's apps-screen tile.         -> desk_ui.py (TestDokosFlowLauncherDeskRoot)
  The frappe#45525 port (!12344) dropped the "desk" root, so no launcher on Desk pages.
  The frappe#46291 port (!12561, Raven exclusion) dropped it again via -Xtheirs. Since
  the frappe#46396 port (!12596) app_home is "/desk", and launcher.py is upstream's.
- Chart custom options prepend their arrays (colors) to the defaults in make_chart     -> desk_ui.py (TestDokosChartCustomOptionsPrependArrays)
  (953beb236c). The frappe#45942 port (!12494) dropped it.
- The Text Editor imports TemplateFieldSelector (template field picker, ed8344d49ae).      -> desk_ui.py (TestDokosTextEditorTemplateFieldSelector)
  The frappe#48141 port (!13573, quill image resize) dropped the import via -Xtheirs
  while the call site stayed; restored and tagged. The same port also clobbered
  package.json / yarn.lock (thirteenth recurrence, caught by TestDokosPackageJson).
- The About dialog (frappe.ui.misc.about, toolbar/about.js) carries Dokos/Dodock         -> HERE (TestDokosAboutDialogBranding)
  branding, not Frappe's: the dodock-logo.svg wordmark, the dokos tagline, the dokos
  community links (dokos.io / gitlab.com/dokos / community.dokos.io), the "Dodock
  Framework Version" row label and the "Dokos SAS, Frappe Technologies…" footer. The
  espresso/utility rebuild #40980 was written against upstream's dialog and reverted
  every one back to Frappe (frappe-comp-logo.svg, frappe.io / github.com/frappe /
  discuss.frappe.io, "Frappe Framework Version", footer dropping "Dokos SAS") — Mode B,
  compiles and renders but ships Frappe branding on a dokos desk. Restored + re-tagged
  inline with // @dokos markers; guarded by a source-read test.
- Interaction composer "Add Attachment" rendered as a button (btn btn-default),     -> forktool hotspots: frappe/interaction-attachment-button
  not a plain text-muted link (origin d3260d1bf0; survived the Octicons rewrite
  #39836 but the marker was stripped and re-added).
- Workspace._prepare_item() attaches `open_count` to DocType desktop items via         -> HERE (TestDokosDesktopOpenCount)
  get_notification_for_doctype() (`# @dokos`). The workspace/sidebar redesign
  (ft-pr-39927) rewrote desktop.py's import block and dropped the
  `from frappe.desk.notifications import get_notification_for_doctype` import while
  leaving the call site -> NameError on preparing any DocType desktop/onboarding item.
  Restored + re-tagged the import.
- Timeline email-delivery-status badge (fork feature, origin ce732b02a0) hides its      -> HERE (TestDokosTimelineEmailStatusBadge)
  label on mobile: the text sits in a `<span class="hidden-xs small">` so a phone shows
  only the coloured pill + tooltip in the cramped actions row. The es-badge ->
  frappe.ui.badge migration (ft-commit-c9e00567ecd8f1) routed the markup through the
  shared helper, which renders the label as a bare text node -> wrapper gone, full status
  text back on mobile. Restored via the helper's (new, opt-in) `label_class` option;
  guarded at both the call site and the helper, since the option is silently ignored if
  badge.js drops support for it. The ft-pr-43679 port (#43679, label in its own
  `.es-badge__label` span) dropped it again from the helper only — label_class is now
  appended to that span.
- Email composer lists the document's files as *unchecked* opt-in rows                  -> communication.py
  (`get_attachment_row(attachment, checked)`). Dokos never took upstream's pill-based       (TestDokosComposerAttachment
  composer; the ft-pr-43679 port dragged in its always-checked hidden-input row, which      RowsOptIn)
  would have mailed every file of the document with every email.
- A route never finishes with no sidebar at all, whatever it names (the navigation bug  -> HERE (TestDokosSidebarAlways
  fixed in 95d92d79ac, originally `setup(sidebars[0]); // @dokos` as the last arm of        ResolvesAShell)
  set_workspace_sidebar's ladder). The resolver has been rewritten twice since and the
  behaviour survived both, but the marker did not: ft-pr-39927 moved it into
  resolve_initial_sidebar's step 4 and stripped the tag, ft-pr-42903 (#42903, "prefix the
  shell name in the url") deleted the ladder outright. This row named that inline marker
  as its guard, so from ft-pr-39927 on it was guarding nothing. Upstream has converged on
  the invariant and now holds it in two places, both asserted HERE: the server
  (build_canonical_shells places every readable entity, falling back to a shell of its app
  and then to home_shell) and the client (shell_for_current_route falls back to the shell
  on screen, then default_shell()). Re-tagged inline on the client arm as well.
- Fork integrity (not a divergence): the sidebar user dropdown spreads               -> HERE (TestDokosSidebarUserMenu
  `navbar_settings.settings_dropdown` exactly once. Dodock cherry-picked upstream's       SettingsDropdownSpread)
  "sidebar header is now workspace and app selector" (e8e5c1cd52) *after* #40186
  (a2e1756816), the reverse of upstream's order — so the former re-introduced the extra
  spread, the extra divider and the `session-defaults`/`desktop` entries that #40186 had
  just cleaned up. Every custom Navbar Settings item rendered twice. ft-pr-41277 (#41277,
  a pure +8 insertion adding "Reload") was ported as a region snapshot rather than the
  delta and incidentally repaired it; the guard keeps the spread/divider counts at one.
- Navbar Settings refuses to delete a standard item (validate_standard_navbar_items), and    -> desk_ui.py (TestDokosNavbarStandardItems)
  sync_table() drops standard items no hook declares. The frappe#46534 port (!12912)
  replaced validate() with upstream's row checks and dropped both. Restored.
- frappe.request.report_error()'s show_communication() raises the composer above        -> inline // @dokos in
  msg_dialog only when `frappe.msg_dialog` exists (origin a0033b9e7e4): "Report" comes      public/js/frappe/request.js
  from frappe.error_dialog, so msg_dialog is unset when no msgprint ran this session. The
  dialog-stacking port ft-pr-45362 (#45362) resolved its conflict to upstream's unguarded
  line -> TypeError on "Report". Restored the guard.
- rename_notify() routes to the renamed doc with replaceState (not a pushed history         -> inline // @dokos in
  entry) and only when `dont_update_route_after_rename` is unset (used by POS): the             public/js/frappe/form/form.js
  `if` guards on both `!frappe.route_flags.replace_route = true` (origin 31c2b71d39) and
  `!frappe.ui?.form?.dont_update_route_after_rename` (origin a36c2091c0). The intro-message
  port ft-pr-40842 (#40842) rewrote this block against upstream (adding then dropping a
  transient `route_refresh_pending` flag), collapsing the condition to the single upstream
  guard and deleting `frappe.route_flags.replace_route = true` -> renames push a spurious
  history entry and POS routes away despite its opt-out. Restored both + why-comment.
- On a *new* document the form tour is reached through a standalone toolbar action        -> HERE (TestDokosFormTourCustomButton)
  icon: `refresh()` calls `add_form_tour_custom_btn()` from its `__islocal` branch
  (`// @dokos`), because `add_form_tour_menu_btn()` returns early for a local doc and
  the menu is hidden there anyway. The print-in-menu refactor (ft-pr-41042) rewrote that
  branch to drop the dead `this.print_icon` references and deleted the adjacent tagged
  call with them (Mode A) — the method stayed defined but unreachable, silently removing
  the form tour from every new document. Restored + why-comment; guarded as a pair.
- `Page.add_action_icon()` labels its icon-only button with an `aria-label` as well as     -> HERE (TestDokosActionIconAriaLabel)
  upstream's `title` (`// @dokos` in public/js/frappe/ui/page.js) — the button's only
  content is an inline SVG, so without it a screen reader announces bare "button". Any
  caller that later *restates* the button's meaning must restate both, because aria-label
  wins over title in the accessible-name computation. The print-format-builder preview
  toggle (ft-pr-41129) replaced its "Show Preview"/"Hide Preview" text button with an
  action icon and refreshed only `title` + `data-original-title` on toggle — sighted users
  saw "Hide Preview", screen-reader users kept hearing "Show Preview" with the preview
  open. Mode B: no marker to grep, nothing throws. Fixed + why-comment; guarded as a pair
  with add_action_icon itself, since the guard is vacuous if page.js drops aria-label.
  The preview dock's own icon-only controls (components/Preview.vue) follow the same
  convention inline.

Grid (table field) UI — JS, no runtime Python test
- Opening a grid row keeps the original row visible: `this.row.toggle(false)`            -> HERE (TestDokosGridRowSpecificities)
  stays commented out (origin b001f6b096, "Don't hide row when opening it").
- Web-form grids set `frappe.web_form.cur_grid` on open (origin c7a2348002). The        -> HERE (TestDokosGridRowSpecificities)
  dom.js freeze backdrop's `@dokos` block (web-form wrapper as container, cur_grid
  on click) was replaced by upstream #42757 (ft-pr-42757 / !11278) with a portal-safe
  version: document.body fallback, open row found through get_open_grid_form(). The
  guard now checks dom.js keeps that version.
- The grid footer toolbar is hidden in read-only grids alongside row-actions             -> HERE (TestDokosGridRowSpecificities)
  (toggle_add_delete_button_display). Dropped a second time by ft-pr-42681 (#42681,
  !10904), which landed grid_row_form.js as a whole-file snapshot of upstream's file.
  All three were silently dropped by the imperfect revert of the grid-sidebar feature
  in branch ft-pr-40178 (#40178); the markers were not restored. Re-tagged with
  why-comments + origin commits so the next grid refactor cannot re-drop them.
- Grid pagination disables First/Prev at page 1 and Next/Last on the last page via       -> HERE (TestDokosGridPaginationButtons)
  `update_pagination_buttons()` (origin facabdad3e); upstream leaves them clickable
  no-ops. The Espresso button migration (#41451) swapped the fork's
  `get_pagination_elements()` for upstream's `get_pagination_html()` wholesale, deleting
  that method too while keeping all three `@dokos` call sites -> TypeError on every grid
  with more rows than its page length, so no pagination strip rendered at all (Mode A).
  Restored + re-tagged; the guard also scans the module for any `this.<method>()` with no
  definition, which is what catches the rename itself.
- Grid rows added without a form (dialog / field group) take their defaults from        -> HERE (TestDokosGridRowSpecificities)
  `frappe.model.set_default_values` when the grid has a doctype (origin bc3733da10f), so
  dynamic defaults and the doctype key are set. ft-pr-48201 (#48201, !13515) re-applied
  upstream's raw `df.default` reduce over it; restored, with upstream's numeric parsing
  kept in the no-doctype branch.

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
  The ft-pr-42864 port did it again: it replaced the merge_link_field_filters() call with
  upstream's dict-based merge, so every link field with `link_filters` sent
  `{"0": [...]}` and got a 403 from search.py. Call restored; upstream's rule that a
  4-element filter on another doctype is not overridden now lives in
  merge_link_field_filters(). Also guarded HERE (TestDokosLinkFiltersListMerge), which
  runs in the unit test job.

Datetime control (datepicker selection kept in sync with the field value) — JS, no runtime test
- ControlDatetime.set_formatted_input() re-selects the datepicker date whenever its       -> retired by #46237
  current selectedDates[0] differs from the field value, comparing against the value in          (now upstream behaviour)
  the *user* timezone (user_to_obj(user_value)), and wraps the programmatic selectDate()
  in `_suppress_change = true/false` so onSelect does not fire a spurious change event
  (origin bd357fbf43 "fix(datetime): sync datepicker selection with field value" — the
  control is reused across docs, so a stale selection otherwise persists: calendar slot ->
  Back -> new slot). The datepicker-clear port ft-pr-40970 (#40970) re-applied upstream's
  set_formatted_input verbatim, which (1) dropped the `_suppress_change` guard -> spurious
  change event dirties the form, (2) passed the raw system `value` to user_to_obj instead
  of `date_obj` (user tz) -> wrong/mis-parsed date, and (3) reintroduced an `else if` branch
  reading `raw_value`, a variable bd357fbf43 had deleted -> ReferenceError at runtime.
  Restored all three + re-tagged with // @dokos markers and provenance.
  The picker-state refactor ft-pr-41069 ("fix(datetime): synchronize picker state on
  form refresh") added sync_datepicker_state() (mutates selectedDates/lastSelectedDate/
  date + timepicker directly, no selectDate -> no event) for the no-change path, but on
  the value-changed path (`should_refresh = last_value && last_value !== value`, true when
  a reused control loads a different doc) it again called selectDate() WITHOUT the
  `_suppress_change` guard -> the spurious change event returned. Re-restored the guard on
  that branch (the sync_datepicker_state branch legitimately needs none).
  The air-datepicker v3 port #46237 retired this divergence: upstream's set_formatted_input
  now re-syncs through select_date_silently(), which covers all three points above.
- ControlDate.set_formatted_input() clears + resets the datepicker view to now inside the  -> HERE (TestDokosDatepickerControls)
  early `if (!value)` @dokos branch (origin 99996b6fec). The same port added upstream's         + inline // @dokos in
  view-reset (`datepicker.date = get_now_date()`) after the standard `if (!this.datepicker)`      public/js/frappe/form/controls/date.js
  guard, which is unreachable here because the early @dokos branch already returns on !value
  -> the #40970 feature was dead for Date fields. Moved the reset into the reachable branch.
  The v3 port #46237 did it again (v2 `.date =` kept, v3 clear after the return); the branch
  now calls clear_datepicker() + setViewDate().
- ControlDate keeps one parse(), the fork's (origin 99996b6fec). The frappe#47986 port     -> HERE (TestDokosDatepickerControls)
  (!13320) added upstream's parse() after it; that one calls eval_expression(), which         + inline // @dokos in
  ControlDate does not have here, so every typed date threw TypeError. Removed.               public/js/frappe/form/controls/date.js
- get_datepicker_locale() falls back to `frappe.boot.lang` before English (origin          -> HERE (TestDokosDatepickerControls)
  a6e6fb91e2c): web forms have no frappe.boot.user. The v3 port #46237 replaced the fork's        + inline // @dokos in
  get_datepicker_language() with upstream's helper, which skipped the page language.             public/js/frappe/form/controls/datepicker_i18n.js
- frappe.utils.get_form_link() returns "" when doctype or name are falsy (`// @dokos`,       -> HERE (TestDokosGetFormLinkEmptyGuard)
  origin 7ddd8a586b6 "fix: inbox view") instead of throwing on `doctype.toLowerCase()` of        + inline // @dokos in
                                                                                                 public/js/frappe/utils/utils.js
  undefined. Several callers (form/dashboard.js, ui/notifications/notifications.js,
  views/calendar/event_popup.js) don't guard their own call site and depend on this.
  PR#42159's XSS-escaping port (!10713, "escape docname used as default link text")
  rewrote the function against upstream's unguarded version and dropped the check
  (Mode A). Restored above the (kept) escape_html() fix; re-tagged; UI-guarded by
  "should return an empty string when doctype or name is missing" in
  playwright/tests/utils.spec.js.
  PR#43802's port (number card NaN for zero) took upstream's whole
  cypress/integration/utils.js and deleted that spec (Mode A) while the behaviour stayed.
  Restored the spec; the Python guard now checks the early return and the spec.
- Espresso menu rows forward `item.attrs` onto the rendered element (build_item in      -> forktool hotspots: frappe/espresso-menu-item-attrs
  ui/components/menu.js, a604adc1e74). Grid bulk actions, attachment rows and              + inline // @dokos in
  add_inner_button groups pass data-label / data-action through it; upstream has no        public/js/frappe/ui/components/menu.js
  such option, so a menu.js re-export drops it silently and those rows can no longer be
  selected. The BottomSheet port #43767 exported build_item and moved helpers out of
  menu.js; the block survived but carried no marker. Tagged.

Color control (dynamic swatch collections) — JS, no runtime Python test
- ControlColor builds the picker's swatches with get_swatches(): DEFAULT_SWATCHES plus     -> inline // @dokos in
  "Recent Colors" (colours used in similar documents), the colours picked this session and     public/js/frappe/color_picker/color_picker.js
  "Custom Colors" (frappe.boot.custom_colors), separated by "divider:<label>" entries, and     + public/js/frappe/form/controls/color.js
  rebuilds them through Picker.set_swatches() after the async lookup and on refresh             + playwright/tests/control_color.spec.js
  (origin eab69de6a4 "feat: Revamp color picker"). Swatches carry an upper-cased data-color.
  The Espresso restyle port ft-pr-44139 (#44139) replaced the list with upstream's fixed
  13-colour palette, removed set_swatches() / the divider collections while
  refresh_swatches() still called them (TypeError on every refresh), and pointed
  swatches_wrapper at a `.swatch-section` the new template no longer had (TypeError on
  setup -> no picker at all). Restored on top of the restyle; the active ring compares
  case-insensitively.

Communication (email relink search, inbound mail)
- frappe.email.get_communication_doctype() sources its readable-doctype set from        -> HERE (TestDokosCommunicationDoctypeSearch)
  `frappe.permissions.get_doctypes_with_read()` rather than `UserPermissions.can_read`
  (which strips "User Cannot Search" doctypes and folds in DocShare grants), and matches
  `txt` against the *translated* label via `re.search(..., _(dt), re.IGNORECASE)` so a
  localised install can search doctypes in its own language (both origin dd6aae36b6,
  three `# @dokos` markers). Upstream #39479 ("unify doctype sources in email relink
  search") rewrote the body: it reverted the read list to `frappe.get_user().get_can_read()`
  (Mode B — silent permission-source swap) and dropped the `txt` filter entirely (Mode A —
  `txt` became unused, so the relink link field returned every readable doctype whatever
  the user typed; the control does no client-side filtering for a custom `query`). Both
  restored + re-tagged on top of the port's actual intent — always querying DocType instead
  of the `communication_doctypes` dashboard hook — which is kept.
- InboundMail.process() reloads the Communication *after* save_attachments_in_doc(),      -> HERE (TestDokosInboundMail
  not right after insert() as upstream does (origin be08c61d43b, four `# @dokos`               ReloadsAfterAttachments)
  markers, one of them the commented-out upstream `communication.reload()`). Saving an
  attachment fires add_comment on the Communication, bumping its `modified` in the DB, so
  upstream's early reload leaves the in-memory doc stale and every incoming mail with an
  attachment dies on save() with TimestampMismatchError. The port of #42613 ("Sanitize
  html in email without overwriting content") re-snapshotted the whole hunk instead of
  only the `content` assignment it needed: the early reload came back, the post-attachment
  one went away with its explanatory comment and all four markers (Mode A). Restored +
  re-tagged; the port's intent (escape_html for non-`text/html` bodies) is kept.
- frappe/email/receive.py keeps `from typing import TYPE_CHECKING` (# @dokos) for the     -> communication.py (module import)
  fork's TYPE_CHECKING-only Communication import (be08c61d43b). The port of #45167 merged
  `Header` into the `email.header` line with -Xtheirs and dropped it: the module died on
  import with NameError (Mode A). communication.py imports InboundMail at module level.

Email Account (per-folder IMAP sync, outgoing account lookup)
- Per-folder IMAP sync is now **upstream's** implementation, not the fork's. The fork got   -> HERE (TestDokosImapCursorMigration,
  there first (origin e1a5f0930d: a `last_synced_uid` cursor per IMAP Folder, plus            TestDokosInboundMailCrossFolderRelink)
  update_folder_sync_cursor/flush_folder_sync_state staging the cursor+UIDVALIDITY
  bookkeeping until the fetch succeeded); frappe#42094 re-implemented the same fix with a
  `sync_from_uid` field and a per-mail cursor advance. The port of #42094 renamed the
  fork's field into upstream's and dropped the staging's producer, leaving ~30 lines of
  unreachable fork code still pinned to the deleted field, both `@dokos` comments asserting
  guarantees the code no longer gave, and every live watermark orphaned. Resolved by
  converging: the staging is gone (upstream writes the *start* of the range it is about to
  fetch and advances only after each mail's own commit, so it is redundant), and the
  persisted cursor is carried over by `migrate_imap_folder_sync_cursor` — the two fields
  differ by exactly one, which is what TestDokosImapCursorMigration pins.
  Two fork behaviours are kept: a folder mapped to an `append_to` doctype starts at UID 1
  so it drains the mail already filed into it (`set_imap_folder_sync_cursor`, since
  upstream's clamp starts at `uidnext` and matches nothing existing), and a mail first seen
  in a folder without `append_to` is linked to its reference document once seen again in a
  folder that has one. This is the **second** clobber of this feature from the same upstream
  series — #42092 deleted all six of the fork's tests, they were restored into
  test_email_account.py, and #42094 deleted them again. Hence the guard lives HERE: a guard
  kept in the file these ports rewrite dies with the behaviour it protects.
- The "no outgoing Email Account" error sends the user to "Administration > Settings >      -> HERE (TestDokosOutgoingAccountErrorMessage)
  Email Account", not upstream's "Tools > Email Account" — a menu Dokos does not have —
  and `frappe/locale/fr.po` is keyed on that fork msgid (every other shipped locale still
  carries upstream's). The sentence sits untagged in the trailing context of the hunk every
  port of `EmailAccount.find_outgoing()` lands on; ft-pr-43032 (#43032, the outgoing-account
  cache rewrite) rewrote the three `return`s immediately above it. Reverting the wording
  compiles, still throws `OutgoingEmailError`, and only stops the French translation from
  resolving — pure mode B, so the guard asserts the *raised* message and pins it against the
  catalog entry. Re-tagged inline with a `# @dokos:` why-comment.

Desk form meta
- get_code_files_via_hooks(hook, name, country=None) keeps its `country` argument: the   -> HERE (TestDokosRegionalJsHookCountry)
  fork-only doctype_regional_js hook ({doctype: {country: [paths]}}) loads per-country
  form scripts through FormMeta.add_code_via_hook. The conditional-workflow port #42689
  reverted the signature to upstream's (hook, name) while the body still read `country`
  (Mode A, F821) -> TypeError on every form load of a site with a country set.

Workflow
- The workflow Help dialog title is translated (`__("Workflow: ")`). The                 -> inline // @dokos in
  conditional-workflow port #42689 rewrote the line with upstream's bare string (Mode B).   public/js/frappe/form/workflow.js

Formatters
- format_value() coerces Text/Small Text/Long Text values to str before formatting   -> HERE (TestDokosFormatValueResilience)
  (origin ccffcea380). The marker has been dropped by two successive upstream ports:
  #39892 replaced the block with escape_html(safe_decode(value)).replace, and the
  rich-text port #40140 replaced it again with a BLOCK_TAGS_PATTERN.search(value)
  branch (no escaping). Either way a non-str value flows through unchanged and crashes
  — now even earlier, on re.search with TypeError, then on .replace with AttributeError.
- An unset Currency Precision falls back to Float Precision before the currency's      -> HERE (TestDokosCurrencyPrecisionFloatFallback)
  number format, in fmt_money() and get_field_precision() (explicit 0 still wins,         + inline // @dokos in
  origin 1028915550e). The zero-precision port #42083 swapped the blocks for upstream's     public/js/frappe/model/meta.js
  get_currency_precision() helper and dropped the Float Precision step in Python and
  JS alike (Mode A); the JS port also redeclared `var currency_precision` (eslint).
- The Currency control (ControlCurrency.get_precision) follows the same chain: explicit   -> HERE (TestDokosCurrencyControlPrecision)
  0 wins, unset falls back to Float Precision. The stale-precision port #43809 swapped      + inline // @dokos in
  it for upstream's `currency_precision || number format` (Mode A). The website boot      public/js/frappe/form/controls/currency.js
  must send a blank Currency Precision as None, not 0 (0 means "zero decimals" here).

JSON response serialization
- orjson_dumps() falls back to the stdlib json module for integers outside orjson's      -> HERE (TestDokosOutOfRangeIntSerialization)
  [-2^63, 2^64-1] range (origin 5ddb0451b0), which orjson refuses *and* refuses to route
  through `default`. Upstream lets that TypeError reach the user; Dodock serializes the
  value. Consequence for tests: frappe.tests.test_api.test_unserializable_response cannot
  use upstream's 2**70 fixture (it serializes fine here and never reaches report_error) —
  it uses a bare object() instead, carrying a `# @dokos` why-comment. The QUERY-method
  port ft-pr-41135 reverted that fixture (and its marker) to upstream's 2**70, leaving
  test_unserializable_response_v1 asserting a 500 that no longer happens (Mode A/B).
  Fixture restored; the fallback itself is now guarded here.

- TreeView keeps two fork-only methods that make_tree() calls unconditionally:            -> HERE (TestDokosTreeViewForkMethods)
  move_node(node, target) reparents a dragged node by writing parent_<doctype> (origin
  f5af7a975b, drag-and-drop is fork-only — upstream's Tree has no `on_drop` at all), and
  before_render() records last_view = "Tree" in the doctype's user settings so the view
  switcher comes back to it. The Expand/Collapse-All port #41435 rewrote the tail of
  make_tree() and deleted both bodies while leaving both call sites (Mode A) ->
  `this.before_render is not a function` on EVERY tree view of EVERY doctype, plus a
  TypeError on every drag-and-drop reparent. Cypress covers the tree view but ui_tests
  are allow_failure in dodock CI, so nothing gated it; the same file had already been
  repaired once for the same reason (a9e616a878, "fix: keep Dokos customizations").
  The cleaner-tree-view-UI port #42189 repeated the same Mode A break AND deleted
  Tree.setup_drag()/_clear_drag_over() in tree.js (the on_drop wiring TreeView's
  move_node() actually depends on) while adding its own `move_node(node)` — kept
  as `move_node_dialog(node)`, the click-driven "Move to..." menu item, to avoid
  clashing with the fork's two-arg drag-and-drop move_node(). It also switched the
  view-switcher icon source from BaseList.icon_map to frappe.views.view_icon_map,
  silently breaking registerCustomListView()'s icon registration (Mode B) until
  registerCustomListView was updated to write both maps.

Desk UI / Setup Wizard
- Role desk migration copies legacy checkboxes and skips the Dock select. -> HERE (TestDokosRoleDeskMigration)
- SetupWizard.translate_buttons() translates the wizard nav buttons                  -> HERE (TestDokosSetupWizardTranslateButtons)
  (Complete Setup / Next / Previous); upstream has no such method (origin
  f6196bcfd3, "fix: translations in setup wizard"). The telemetry-opt-out port
  #40036 replaced the method body wholesale with sync_telemetry_preference() while
  leaving the call site in refresh_slides() -> TypeError: this.translate_buttons is
  not a function on every slide refresh, plus lost FR button i18n.
- setup_wizard.js only calls Slide methods Dodock's slides.js defines, and reads          -> HERE (TestDokosSetupWizardSlideApi)
  frappe.telemetry null-safely. The telemetry opt-out port #41378 (65accdbc8f) brought
  upstream's current_slide.set_values() / this.reset_action_button_state() and an
  unguarded frappe.telemetry.enabled (telemetry.bundle.js is not loaded in Dodock) ->
  TypeError on every slide build and on Complete Setup; the wizard froze (!11202).
- Dodock's frappe.ui.Slides engine (slide_instances, should_skip navigation, async          -> HERE (TestDokosSlidesEngine)
  validate, text_*_btn labels) survives setup-wizard redesign ports. frappe#43713 (!11407)
  deleted show_previous/next_slide + find_next_nonskipped_slide with call sites left (and a
  syntax error), re-bound complete-btn (setup_complete posted twice), and moved the nav
  buttons to es-buttons that the `.btn.action` selector and `.text()` labels no longer fit.
  Also restored there: the commented-out enable_telemetry field (-> inline // @dokos in
  setup_wizard.js) and has_errors() instead of upstream's Slide.set_values().
- set_timezone() also applies the chosen time zone to the initial System Manager           -> HERE (TestDokosSetupWizardTimezone)
  identified by `email` (`# @dokos` block, on top of STANDARD_USERS). The enqueue port
  frappe#40488 reshaped set_timezone(args) into set_timezone(timezone=None) and enqueued
  it, leaving the @dokos block referencing the now-removed `args` AND mis-indented ->
  IndentationError made the whole setup_wizard module unimportable. Threaded `email`
  through the signature + the enqueue call; restored + re-tagged with a why-comment.
  The frappe#46538 port (!13282) made user IDs independent of emails: the admin is now
  looked up by email (any case) instead of the email being used as the User name.
  The sqlite-hardening port frappe#42986 then re-snapshotted update_global_settings(),
  dropping `email=` from the enqueue and reading `args.lang` instead of `args.language`
  (origin 372bfd3549) -> both restored, guarded by test_update_global_settings_forwards_email_and_language.

Telemetry
- An opt-out sends no telemetry event at all (founder decision 2026-11): the setup          -> document_runtime.py (TestDokosTelemetryOptOut)
  wizard stores the choice before its first event. telemetry.bundle.js is loaded again;
  pulse.client.is_enabled() needs pulse_api_key + pulse_host + the opt-in (gate tests in
  frappe/utils/telemetry/pulse/test_pulse_client.py).
- Desk save/discard emit no telemetry: savedocs()/cancel()/discard() in                   -> HERE (TestDokosDeskSaveEmitsNoTelemetry)
  frappe/desk/form/save.py carry no capture_doc() call (Dodock removed telemetry,
  c40199a13f / a38e7af111). Untagged absence, so a save.py re-sync restores it silently;
  the JSON-body port did (NameError on every save, fixed in 0cc4e20cdf). The legacy
  frappe/utils/telemetry.py no-op stub is shadowed by the frappe/utils/telemetry/ package,
  so it protects nothing. The app-attribution port frappe#43226 only changes which app
  capture_doc() reports and is harmless while nothing calls it.
- Onboarding emits no telemetry: module_onboarding.py defines a no-op `capture`           -> HERE (TestDokosOnboardingEmitsNoTelemetry)
  (`# @dokos`) in place of upstream's `from frappe.utils.telemetry import capture`, so
  capture_step_update() / capture_onboarding_completed() send nothing. The pre-port
  marker was a commented-out capture() in desktop.update_onboarding_step (5de3acc0e37);
  the onboarding port #43789 deleted it and re-wired the reporting under new names.
  The JS half needs nothing: frappe.telemetry is the fork's MockTelemetryManager.

Onboarding (per-language)
- Onboarding Step keeps its `language` Link field (reqd, default "en"); Dodock            -> HERE (TestDokosOnboardingStepLanguage)
  onboardings are per-language (Workspace.get_onboarding_doc() swaps in the Module
  Onboarding matching reference_module_onboarding + user language). The onboarding port
  #43789 appended upstream's `module_onboarding` field where `language` sat and dropped
  it, leaving field_order pointing at nothing. JSON, so no marker. Restored.
- Email sidebar keeps the `Mailing List` link to the `Email Group` DocType, and the          -> HERE (TestDokosEmailSidebarMailingList)
  form sidebar explains that a linked Contact can be added to a mailing list, naming the
  current DocType in its tooltip. JSON cannot carry an inline `@dokos` marker.

Desk boot (Frappe Cloud / marketplace features disabled)
- get_bootinfo() keeps the subscription_conf / marketplace_apps / is_fc_site lines        -> HERE (TestDokosBootFCFeaturesDisabled)
  commented out (`# @dokos`) — they are Frappe Cloud / marketplace features absent from
  Dodock, and the `is_fc_site` import is commented out too. The custom-permission-types
  port #40251 (which legitimately adds `bootinfo.doctype_ptype_map`) re-enabled all three
  FC assignments while their import stayed commented -> `bootinfo.is_fc_site = is_fc_site()`
  NameErrors on every desk boot. Restored + re-tagged with a why-comment in boot.py.
  Recurrence: the in-app cloud-settings port #41293 did it again, this time also making the
  `is_fc_site` import real. Its own addition (`bootinfo.cloud_settings`) is provider-agnostic
  and stays — it returns `{"enabled": False}` unless the bench wrote pilot credentials into
  the site config — so only the two FC lines + the import were re-disabled.
  Recurrence: the desktop-icons branch ft-pr-41218 re-enabled the pair *four lines below* the
  `# @dokos` comment that warns against exactly that, as `if bootinfo.is_fc_site:` /
  `bootinfo.site_info = current_site_info()`. Neither statement starts with a `bootinfo.<fc
  name>` assignment, so the original guard stayed green while `current_site_info` sat
  undefined in the module (latent NameError, dormant only because `bootinfo` is a
  `frappe._dict` and `.is_fc_site` reads as None). Re-commented; the guard now matches the
  FC *names* on any live line rather than the statement shape.
  Recurrence: #45002 (one-click Gmail/Yahoo/Yandex) only dropped the one_click_email_services
  import beside the commented billing import, but -Xtheirs made the billing import live again.
  Re-commented.
- A sidebar is emitted only when a real *link* survived the permission filter               -> HERE (TestDokosSidebarEntryVisibility)
  (origin b3c431c113) — a `Section Break` carries no `link_type` by design and is
  decoration, so it must not keep a sidebar alive on its own. ft-pr-41218 relaxed the gate
  (then living in `boot.add_sidebar_entry()`) to `any(i["type"] != "Section Break" ...)` as
  collateral in a commit titled "fix: pagination issues", leaving `has_allowed_link` computed
  and unused (Mode B — it compiles, and agrees for the common Section-Break-only sidebar).
  Under that reading a workspace whose links are all denied still ships its sidebar — and its
  Desktop Icon, since `is_icon_permitted` reads this very payload. Restored + re-tagged with a
  why-comment. ft-pr-41636 (the module-sidebar rework) moved the gate from
  `add_sidebar_entry()` into `sidebar.resolve_sidebar()`'s `not any(row.get("type") !=
  "Section Break" ...)` check — same rule, new home; the guard now builds a `SidebarContext`
  directly instead of calling the retired `add_sidebar_entry()`.
- Item `type` must route through `normalize_sidebar_item_type()`                             -> HERE (TestDokosSidebarItemType
  (frappe/desk/utils.py, origin b3c431c113), which degrades a legacy/malformed type — e.g. a       Normalization)
  `Card Break` copy-pasted from a workspace's `links` table, or (since ft-pr-41636) a v16
  `Spacer`/`Sidebar Item Group` row the new `Sidebar Item` doctype no longer offers as a
  Select option — to `Section Break`, since both the client's renderer and (now) the
  doctype's own Select validation raise on a type they don't have. ft-pr-41218 rewrote
  boot.py's import block against an upstream that has no such helper and dropped the name
  while leaving the call site (Mode A); `add_sidebar_entry` ran for every workspace with
  sidebar items on every boot -> `NameError` and an unusable desk for everyone. Import
  restored; guarded as a pair (call resolves *and* still normalizes). ft-pr-41636 moved the
  live call site from `add_sidebar_entry()` (retired) to `sidebar.merge_items()`'s `take()`
  closure — the only funnel all three v16->v16 conversion writers (`write_base`,
  `write_user_layer`, the app-fixture converter) share — without porting the normalization
  call across, so `bench migrate`'s `convert_sidebars` patch failed outright the first time it
  met a site with a `Spacer`/`Sidebar Item Group` row on disk. Also narrowed
  `SIDEBAR_ITEM_TYPES` itself to `{Link, Section Break}` (the new doctype's actual options) —
  the old 4-value set let `Spacer`/`Sidebar Item Group` straight through unchanged, which
  defeated the fix.
  ft-pr-43813 (upstream's own v16 spacer fix) then made `Spacer` a real `Sidebar Item.type`
  option with a client renderer, so the fork's degradation turned every converted spacer into
  a visible "Spacer 1 <hash>" Section Break and failed the port's tests. `Spacer` joined
  `SIDEBAR_ITEM_TYPES`; `Sidebar Item Group`/`Card Break` still degrade, and a second guard
  pins the set to the doctype's Select options so the two cannot drift apart again.
- `is_item_allowed()` denies an item with no link type instead of raising                  -> HERE (TestDokosLinklessSidebar
  (frappe/desk/utils.py, origin b3c431c113, untagged until ft-pr-43185). ft-pr-43185 hoisted      ItemIsDenied)
  `item_type.lower()` above the Administrator early return and dropped the `if not item_type`
  check (Mode B) -> `AttributeError` on a link-less row for every user. Restored + tagged.
- `doc_view` (drives which DocType view — Calendar/Planning/Kanban... — a sidebar link        -> HERE (TestDokosSidebarItemDocView)
  opens) must round-trip from an authored sidebar item to the boot payload.
  `sidebar_item.js` has always read `item.doc_view` client-side. ft-pr-41636 introduced the
  `Sidebar Item` doctype (replacing `Workspace Sidebar Item`, which had the field) without it,
  and `sidebar.filter_sidebar_items()` without reading or forwarding it — Mode A, a dropped
  field with its consuming code left in place, silently losing the view choice (and with it
  the fork's Planning-view sidebar shortcuts — see the ListViewSelect fork surface hotspot)
  for every DocType link on the new sidebar model. Field + propagation restored.
  ft-pr-43050 then dropped `doc_view` from `field_order` while resolving its `route` insertion
  (field definition kept), so it is also guarded there.
  ft-pr-48631 moved `ADDED_ITEM_FIELDS` to `custom_sidebar/arrangement.py` without it (Mode A):
  an added Calendar or Planning link lost its view, and its save raised a KeyError. Restored
  and guarded there.
  ft-pr-48639 (item types as records) dropped it from `filter_sidebar_items()` again and from
  `item_key()`, whose unpacking then changed the identity of every linked item (Mode B). Its
  `depends_on` also read the now hidden `type`/`link_type`, and `convert_sidebar_item_types`
  computed identities without it. It dropped the `normalize_sidebar_item_type` import as well.
  ft-pr-48701 (!13823) refuses two rows for one item: two views of one DocType stay two items, and
  an added item reads a blank view and a missing one the same (`shape_added_item`).
- get_app_data()'s "allowed" branch (comment, `dock = get_app_entry_set(app_name)`,           -> HERE (TestDeskViewsDokosSpecificities
  `app_data.append(dict(...))`) must stay indented *inside*                                        in test_boot.py,
  `for app_info in apps or [{}]:` — ft-pr-41636 dedented it one level, so every                    TestDokosAppDataRowIntegrity)
  `add_to_apps_screen` entry after the first silently stopped getting its own row (see the
  #39785/#40829/#41106/#41255 recurrences logged in `TestDeskViewsDokosSpecificities`'s class
  docstring — same shape, fifth time). The same change also left `.orderby(
  Workspace.sequence_id).run()` — debris from the old, since-removed workspace query — chained
  onto a tuple/bool expression in `app_title`, which does not even parse (`SyntaxError`,
  unclosed paren): this is what broke every import of `frappe.boot`, i.e. almost the whole
  desk, for this MR. Re-indented; debris removed.
- `add_to_apps_screen`'s optional `has_permission(app_info)` callback signature must go       -> HERE (TestDokosAppScreenPermissionCallback)
  through `_has_app_screen_permission()` (`inspect`-detected argument count; a raising
  callback is logged and denies only that app, never aborts the boot). ft-pr-41636 dropped
  the helper's definition and call site outright, replacing the call with a bare
  `frappe.get_attr(has_permission)()` — any callback expecting the optional `app_info`
  argument now raises `TypeError` on every boot that reaches it. Helper + call site restored.
- `desktop.py`'s desktop-icon item counts call `get_notification_for_doctype()`               -> HERE (TestDokosDesktopNotificationImport)
  (`frappe.desk.notifications`) but ft-pr-41636 dropped the import while leaving the call
  site — Mode A, `NameError` on the first item with a notification count. Import restored.
- Seeding the icon grid gives each app one App icon, with its workspace icons visible under  -> HERE (TestDokosDesktopIconSeeding)
  it: shipped icons first, no generated icon for an app that ships one, App icon found by
  `app`, `/desk` read as a desk link. These went to v5 only; develop never had them.
- /app/desktop stays on the Apps screen unless a system manager switches it: no migration    -> HERE (TestDokosDesktopPageDefaultsToApps)
  may write `Desktop Settings.desktop_page`. Upstream frappe v16 shipped the Desktop Icon
  grid, so an upstream-shaped port carries a patch that moves existing sites *onto*
  `Desktop Icons` to preserve what they had. Dodock never had that grid (types-only
  controller stub, no `desktop_icons.bundle.js`, boot never set `bootinfo.desktop_icons`) —
  every dokos site has always been on the Apps screen. ft-pr-41218's
  `keep_existing_sites_on_desktop_icons` therefore did the opposite of its own docstring:
  `bench migrate` moved the navigation out from under every customer (reproduced on the
  `test` site). Patch dropped; the field default (`Apps`) already covers fresh installs.
  ft-pr-41409 added a second home for that default: `get_desktop_page()` short-circuits to
  `Apps` when the doctype doesn't know `desktop_page` yet (code pulled, `bench migrate` not
  run), so `get_single_value` can't take session boot down. A migrated test site never fires
  that branch, so it is guarded separately.
- The Core administration workspaces (Build, System) declare                                 -> HERE (TestDokosAdministrationSurfaceRoles)
  `roles: [{"role": "System Manager"}]`, and so does the Administration Desktop Icon.
  Workspace.is_permitted() *fails open* on an empty `roles` table — it falls back to the
  user's blocked modules, and Core is never blocked — so an empty table publishes DocType,
  Custom Field, Server Script, Package Import, System Console, Data Import and Bulk Update to
  every desk user. Those workspaces are the merged remains of Administration, Settings
  and Customization, all of which carried the System Manager gate; 268256b72a ("chore:
  realign workspaces with Frappe") deleted them and replaced them with a `build.json` that
  carried none, silently opening `/desk/build`. Restoring it is parity, not new tightening:
  Report / Dashboard / Translation / Server Script all lived inside the gated Customization
  workspace. The icon's row is belt-and-braces — it is otherwise gated only incidentally, by
  check_app_permission resolving through its `icon_type: App` + `app: frappe` pair. Guarded
  with an explicit non-lockout case (Workspace Manager keeps Build via get_workspaces()).
  A third workspace, Data, used to carry the same gate but ft-pr-42412 ("fix: remove data
  workspace", upstream #42412) deleted its always-empty fixture (`"links": []`) along with the
  sidebar's link to it; the DocTypes it used to gate an entry point for are still reached only
  through the permission-filtered `module_sidebars` boot payload and each independently
  declares a System-Manager-only permission row, so dropping "data" from `GATED_WORKSPACES`
  tracks a deletion, not a regression.
- get_bootinfo() keeps the Dodock-only bootinfo keys `default_doctype_views`                -> forktool hotspots: frappe/bootinfo-dodock-keys
  (via get_default_doctype_views(), `# @dokos`) and `is_google_maps_enabled` (`# @dokos`).
  The marketplace/what's-new removal port #40472 was written against upstream boot.py and
  deleted the get_default_doctype_views() definition (leaving its call site -> NameError on
  desk boot) and the is_google_maps_enabled assignment (silently killing the Google Maps
  integration read by address.js / geolocation.js / map_view.js). Restored + re-tagged.
  Recurrence: #41293 deleted the is_google_maps_enabled assignment again (it sat in the
  hunk the port rewrote to add `bootinfo.cloud_settings`). Restored.
  Recurrence: #44677 (one-click mailbox sign-in) replaced it with `bootinfo.is_v2_site`,
  and also re-enabled the frappecloud_billing import and switched `get_controller` to
  `frappe.model.base_document`, which Dodock does not have (ImportError on every desk
  boot). Restored; is_google_maps_enabled now guarded HERE (TestDokosBootGoogleMapsEnabled).
- load_desktop_data() evaluates every `add_to_apps_screen` `has_permission` callback         -> HERE (TestDokosAppScreenPermissionCallback)
  through `_has_app_screen_permission()` (`# @dokos`), which passes `app_info` only when the
  callback's signature accepts one and treats any failure as "no permission" for that app.
  Upstream's `frappe.get_attr(has_permission)()` one-liner TypeErrors on an app_info-taking
  callback and lets a broken third-party app abort the whole desk boot. The nav rework first
  reverted the call site (orphaning the helper), then the workspace-rail port #40829 deleted
  the helper outright. Restored + rewired.
- get_app_data() assembles each app row as one `dict(...)` carrying the fork's extra keys      -> HERE (TestDokosAppDataRowIntegrity)
  (`on_apps_screen`, `sequence_id`, translated `app_title`, `display`). Upstream keeps
  editing the *tail* of that literal, so every port conflicts exactly where the fork's keys
  sit. #41266 ("show modules as fallback for dock") resolved it by keeping the fork's dict
  **and** appending upstream's tail after it, outside the call —
  `app_data.append(dict(...) or ... or "", app_logo_url=..., modules=..., workspaces=...)`.
  Valid syntax, so nothing flagged it; `TypeError: list.append() takes no keyword arguments`
  on the first app of every desk boot and of `mount_workspace`, and the change being ported
  (`modules=get_app_modules(...)`) never reached the row. Rebuilt as a single dict.
  The module-icons port #46487 (`-Xtheirs`) did it again, appending upstream's whole tail
  (`app_route=...`, `module_icons=...`) after the closed dict(). Rebuilt with `module_icons` in.
- The workspace dock's fallback letter icon calls `desktop_icon(label, "gray", "sm")` —       -> HERE (TestDokosDesktopIconArgumentShape)
  the helper is `(label, color, size, style)` and its palette is fork-branded
  (`blue: "#024a70" // @dokos`). #41266 dropped the colour argument, shifting "sm" into
  `color`: `desktop_pallete["sm"]` is undefined -> `undefined1A` background, size back to md.
  Nothing throws, and the PR's own comment says the icon should match the sidebar header's.
  Restored + tagged inline; the guard sweeps every call site, not just this one.
- load_desktop_data()'s app loop: `for app_info in apps or [{}]` (`# @dokos`) surfaces        -> frappe/tests/test_boot.py
  *every* add_to_apps_screen entry (upstream reads only `apps[0]`), and `bootinfo.app_data`      (TestDeskViewsDokosSpecificities)
  is sorted alphabetically by `app_title` (`# @dokos`; desktop.js then sorts by `sequence_id`
  with a stable sort, so this stays the tie-break order). Port #40829 garbled the whole block
  into invalid Python (unclosed `bootinfo.app_data.append(`) — boot.py stopped importing, so
  the site would not even install. Reconstructed on top of the port's new fields (sequence_id,
  rail folding, allowed_pages filter). The dock-rename port #41106 hit the *same* block a
  third time: it applied upstream's de-indented `load_desktop_data` over the extra
  `for app_info in ...` level, dropping `app_row = dict(  # @dokos)` and again leaving boot.py
  unparseable (duplicated `.orderby().run()`, dangling `]`). Rebuilt from the new base with
  only the port's real intent (the `bootinfo.app_rail_host` term on `on_apps_screen`) applied.
  The unmount-from-the-rail port #41255 made it *four*, the same way: upstream extracted the
  block into `get_app_data()` and the port took upstream's indentation wholesale, so the body
  fell out of the `for app_info in ...` loop, `app_row = dict(  # @dokos)` went again and the
  pre-port tail (`bootinfo.app_data.append(app_row)` + the `# @dokos` sort) was left behind —
  unparseable a third time, and `app_data.sort()` reduced to a dangling `bootinfo` reference.
  Rebuilt from the new base; the sort now runs on the local list before `return app_data`.
  This block is the single most repeatedly-clobbered dokos specificity in boot.py — any port
  touching it should be diffed against it line by line, and it now carries an indentation guard
  (`test_app_row_is_built_inside_the_app_info_loop`) plus a permission-leak guard, because the
  de-indentation is what silently reverts the fork's multi-entry loop and its `continue`.
- The `add_to_apps_screen` hook keeps `"title": app_title` — i.e. "Dodock" (`# @dokos`).       -> frappe/tests/test_boot.py
  Port #40829's "rename framework app" commit hardcoded `"title": "Framework"` inside the        (TestDeskViewsDokosSpecificities)
  `# @dokos` block, renaming the fork's own app on the desktop. Reverted.

Desk home page (setup wizard)

- add_home_page() boots a set-up site to "desktop" even when the desktop:home_page default  -> HERE (TestDokosHomePageLeavesSetupWizard)

  is still "setup-wizard" (# @dokos in boot.py, origin 3f9d56dde82 for the tests). The port

  of #41709 deleted the two @dokos tests from tests/test_boot.py. Restored there and guarded

  here.

Server Scripts / safe_exec
- exec_safe_globals() exposes frappe.redirect_to_message to server scripts           -> HERE (TestDokosSafeExecNamespace)
  (the `# @dokos` line was dropped by the render/exec separation refactor #39891
  which rebuilt the exec namespace from a fresh literal; server scripts calling
  frappe.redirect_to_message break with AttributeError on the safe namespace).
- safe_exec_flags() (`# @dokos`, feat 630dafc4ff) treats in_safe_exec as a BOOLEAN       -> HERE (TestDokosSafeExecRecursionFlag)
  guard and tracks nesting depth via a separate safe_exec_stack, keeping the flag truthy
  for the whole duration of any recursive safe_exec (consumers in handler.py /
  query_builder/utils.py read it as a bool). The "More assertions" port #40554 rewrote the
  exit path to decrement it like a counter (`-= 1`) while entry still set it to True: the
  inner exit turned the flag falsy mid-execution and the outer exit drove it negative
  (AssertionError). Restored the stack-based clear; re-tagged with a why-comment.

Document lifecycle (data integrity)
- Document.add_submitted_record() records _submitted/_submitted_by on submit         -> HERE (TestDokosSubmitLifecycle)
  (origin a6fe991ba7). It is called in _save() on submit; #39891 deleted the
  method body while leaving the call site -> AttributeError on every submit.
- The whitelisted follow_document() endpoint keeps a `throw` flag that it forwards to  -> HERE (TestDokosDocumentFollowThrowFeedback)
  _follow_document(), which is what activates the four `if throw:` (`# @dokos`) toast
  branches explaining a refused follow (untrackable doctype, track_changes off,
  Administrator, notifications disabled). The desk form menu is the only caller that sets
  it, via `update_follow` (`# @dokos`, called from toolbar.js `follow()`). The #41368 port
  ("scope follow and unfollow endpoints to the session user") rewrote the endpoint
  signature to drop its `user` parameter and took `throw` with it (Mode A): the tagged
  branches stayed in _follow_document but became unreachable, so clicking Follow on an
  unfollowable document silently did nothing. Restored on top of the port's intent (the
  endpoint still refuses to follow on behalf of another user). The flag originally came
  back on `form/sidebar/document_follow.js`, but that widget was never instantiated —
  upstream #41618 rightly deleted it — so the forwarding lives on `update_follow`, the
  live path. Guarded as a pair, endpoint parameter + desk call site.
  Dropped a second time by #43412 (MR !11650, "validate string and Literal annotations"),
  which widened `doc_name` to `str | int` on upstream's signature: `update_follow` kept
  passing `throw=True`, so every Follow click raised TypeError. Same port dropped the
  `Desk User` revoke in test_contact.py::test_get_recipient_avatars   -> HERE (TestDokosContactPermissions)
- `name_after_submit` doctypes are renamed server-side on submit, so the save response    -> HERE (TestDokosDraftNameClientRename)
  carries the new name and no `localname`. `BaseDocument.as_dict()` ships `_draft_name`
  (`# @dokos: Name after submit`) and `frappe.model.sync()` copies it onto `d.localname`
  so `rename_after_save()` re-keys `locals` and fires the `rename` event (origin
  369f7d0034). The print-format namespacing port #39414 added upstream's
  `if (d.doctype === "Print Format")` branch at exactly the position the `// @dokos`
  `_draft_name` block occupied and took the hunk wholesale (Mode A) -> submitting such a
  doctype left the desk holding the document under its stale draft key. Restored +
  re-tagged in model/sync.js; guarded as a pair, producer + its only consumer.
- The BaseDocument -> Document merge (frappe#44686, !11971) was ported by taking         -> HERE (TestDokosDocumentMergeSpecificities)
  upstream's rewritten `document.py` wholesale, dropping every fork hunk of both former
  files at once (all 8 markers gone, plus untagged drift). Restored: unpickled extended
  classes rewrap computed child tables (doctype in the reduced state, `__dict__`-only
  `_computed_ct_props_updated`, origin 5979744085e — its tests had been lost earlier and
  are back here); `_accepts_method_argument` reads signatures with FORWARDREF (py3.14);
  run_notifications leaves `notifications_executed` to notification.py (dc615e3f4b5);
  `notify_update(all_users=)`; PythonBlock code-field validation (1b6620ddb13);
  `set_new_name(draft_name=)` / `_draft_name` (name_after_submit); the translated
  check_if_latest message (`_("Error: {1} {0} ...").format(name, _(doctype))`, which
  the timestamp port #44486, !12011, edited right around).
- `set_new_name()` reads `flags.draft_name_set` for draft names and `flags.name_set`     -> HERE (TestDokosDraftNameSetNewName)
  for final names, and a prompted name is final (`name_set`, no `_draft_name`). The
  Server Script environment variables port (frappe#45005, !12264) took upstream's single
  `name_set` guard and prompt fall-through with -Xtheirs (Mode B): already-named drafts
  were renamed again and prompted names became draft names renamed on submit.
- `import_controller()` skips an `override_doctype_class` path whose class already      -> HERE (TestDokosOverrideFallbackForExtension)
  inherits an `extend_doctype_class` mixin of the DocType, and `_get_extended_class()`
  skips a mixin the base already inherits. Apps (CRM 1.89) add that override as a
  fallback when `frappe.__version__ < 16`, always true on Dodock: the fallback replaced
  Helpdesk's Assignment Rule override and its MRO conflicted with the mixin, so inbound
  emails failed to create HD Tickets.
- `Document.get_tags()` returns every tag: `[tag for tag in tags.split(",") if tag]`,   -> HERE (TestDokosDocumentGetTags)
  not upstream's `.split(",")[1:]`. `_user_tags` lost its leading comma in b1aeb299e9
  ("fix: count correction when a tag is deleted") but upstream never updated the reader,
  so `frappe/develop` still swallows the first tag of every document. Fixed fork-side in
  !10902; the filter form is also format-agnostic, so pre-b1aeb299e9 rows (",tag1,tag2")
  read back without a data patch. No marker protects it — a `document.py` re-sync would
  restore the slice and still pass every upstream test (Mode B), hence a behavioural
  guard here rather than in the upstream-owned desk/doctype/tag/test_tag.py.

Site bootstrap (new-site output)
- get_system_settings() returns early for the `frappe.flags.in_install_db` window        -> HERE (TestDokosSystemSettingsDuringBootstrap)
  (`# @dokos`) so nothing queries the database while `bootstrap_database()` is still
  importing the schema. `Database.connect()` reads the time zone on every connection,
  and on a freshly created (empty) database that lookup hits a missing `tabDocType`:
  upstream only guards DoesNotExistError, so the ProgrammingError reaches
  `Database.sql()`, which prints a full stack trace under developer_mode before
  `connect()` swallows it — a healthy `bench new-site` looks like it crashed, and the
  bootstrap connection keeps the server's default timezone instead of UTC.

Dashboards (dashboard-view page, chart widget, sidebar base)
- chart_widget.js keeps clear_unsupported_filter_values() (`// @dokos:` — drops the             -> HERE (TestDokosChartWidgetForkMethods)
  "[object Object]" time_interval/timespan the filter dropdowns used to persist, which
  fails the chart server-side). The island port ft-pr-41714 (#41714) inserted
  make_island() where the method lived and deleted the definition while keeping the
  tagged call in make_chart() — Mode A, TypeError on every non-island dashboard chart.
  Restored; the guard pairs every `this.x(); // @dokos` call with a method definition.
  The onboarding/empty-state port #43789 hit the same file twice: it dropped the
  `// @dokos` TIME_INTERVAL_OPTIONS / TIMESPAN_OPTIONS constants the filter dropdowns
  still read (ReferenceError), and rewrote get_chart_colors() without the fork's
  `this.colors` fallback (report-chart colours ignored). Both restored, same guard class.
- Dashboard.clear_cache() calls clear_computed_base_for(self) (17837121aab) so a saved    -> HERE (TestDokosDashboardClearsSidebarBase)
  or deleted Dashboard invalidates its module's computed sidebar base. #41714 never
  touches dashboard.py upstream, yet ft-pr-41714 resolved the file to an older snapshot
  and dropped the override (no marker — port-order resurrection). Restored from develop.
- DeskViews.get_allowed_dashboards() rows carry `module` (4617488f190) so                  -> frappe/tests/test_boot.py
  sidebar.js can resolve a dashboard's home sidebar from boot. ft-pr-41714 took the       (test asserting row["module"])
  pre-`module` upstream hunk (`{"name": name}`); restored to upstream's own final hunk.
- dashboard_view.js: the two `// @dokos` markers on `title = __(this.dashboard_name)` /   -> nothing to guard
  `page.set_title(title)` were a no-op reorder of upstream's `set_title(__(title))`; the
  port's `frappe.utils.set_title(__(title))` + `__(label)` in set_dashboard_breadcrumb
  translate the same way. Dropped deliberately, no behaviour lost.

DocType fixtures rewritten wholesale by the icon / documentation-link port (#43092, !11110)
- Every DocType the fork translates keeps `translated_doctype: 1` (fork-only flag;      -> translations.py
  frappe.translate.get_translated_doctypes -> bootinfo.translated_doctypes, consumed    (TestDokosTranslatedDoctypeFlag)
  by the `# @dokos` branch in frappe/client.py). The select-grant port dropped it from
  Dashboard Chart Source and Web Template and was guarded per-file; #43092 then dropped
  it from Page and Dashboard Chart — files that guard did not name — and passed. The
  guard is now manifest-driven over every DocType carrying the flag, so the next
  wholesale rewrite fails wherever it lands rather than only where we were burned before.
- Event participants match a user by their email (any case) or by a Contact whose `user`   -> calendar_events.py
  is that user. Dokos Event Participants link a mandatory Contact and have no             (TestDokosEventParticipant-
  reference_doctype/reference_docname. The frappe#47563 port (!13281) read those columns   ContactMatch)
  (unknown column on every Event list) and its -Xtheirs resolution replaced the fork's
  query-builder _get_events (field_map, cancelled occurrences, dedup) with raw SQL.
- Test fixtures follow the fork's schema and role set: Event participants are built from a  -> the tests themselves
  Contact + email (test_event, test_web_form_request.create_participant), Dodock roles      (test_event, test_web_form_request,
  stand in for ERPNext ones (Desk User in test_importer, Translator in test_permissions,     test_importer, test_permissions,
  recreated Accounts/Sales User grants in test_form_load), notifications are unmuted in     test_form_load, test_notification)
  test_notification. The frappe#48056 port (!13574, -Xtheirs) reverted all of them to
  upstream, dropped imports still in use (nowdate, connection_for, get_datetime,
  db_type_is, run_only_if) and revived the legacy test_build_match_conditions that the
  fork removed with the db_query engine (5676dc2ba40); restored.
- Event keeps `has_web_view: 1` + `is_published_field: published`, and its controller    -> calendar_events.py
  stays a WebsiteGenerator (fork commit fb3c5b6e33 "feat: Event registrations").         (TestDokosEventWebView)
  Upstream's Event has no web view, so #43092 dropped the flag while adding an icon:
  the public event route stops being registered and desk/doctype/event/templates/
  becomes dead code, with nothing failing to say so.
- An Address created by a System User is not auto-linked to the parties of their own   -> contacts.py
  Contact (e8b505804ca). The frappe#46595 port (!13283) dropped the user_type check.    (TestDokosAddressNoAuto-
                                                                                          LinkForSystemUser)
- Address keeps `title_field: address_title` (fork commit 2434bfbffc "fix: Address       -> contacts.py
  title"; Address.autoname builds the name from it). Upstream sets no title_field, and   (TestDokosAddressTitleField)
  the same shape had already cost Domain its title_field one port earlier.
- One webhook DocType, "Notification Webhook URL" (upstream #44113 name; the fork's        -> notifications.py
  "Incoming Webhook URL" converged on it). The #44113 port left the old                    (TestDokosNotification-
  incoming_webhook_url/ folder with a second "Notification Webhook URL" fixture, kept the   WebhookUrlDoctypeIdentity)
  fork's add_document_link fieldname (controller reads show_document_link), dropped the
  fork's title_field "service", and set the Discord avatar fallback to frappe-logo.png,
  which the fork does not ship (dokos-logo-round.png restored).
- Every DocType icon resolves in public/icons/lucide/icons.svg (or via aliases.json /    -> desk_ui.py
  extra/). #43092 regenerated the sprite from lucide 1.47, which renamed history ->       (TestDokosDocTypeIcons-
  rotate-ccw-clock and trash-2 -> trash and retired ~30 glyphs. An unresolved icon         Resolve)
  renders as an empty box: no error, and invisible in review because the fixture and
  the sprite are never read together.
- Link-target DocTypes keep the lucide icons 724d39d772 chose for them (75-entry         -> desk_ui.py
  manifest). Upstream's "fix icon names" series (#43634) re-exported Email Domain, Web    (TestDokosLinkTarget-
  Form and Help Category wholesale: it swapped at-sign -> inbox and clipboard-list ->      DocTypeIcons; Help Category
  pencil, and again dropped Help Category's links + make_attachments_public. The new       keys: TestDokosSelectGrant-
  icons still resolve, so the sprite guard cannot see the swap.                            PortPreservesFixtures)
- DocType / Report documentation links resolve to doc.dokos.io, or are absent.        -> desk_ui.py
  #43092 populated ~100 fixtures with docs.frappe.io URLs, 49 of them into the ERPNext    (TestDokosDocumentation-
  manual. list_view.js renders this as the "Need Help?" link on an empty list, so it       LinksPointAtDokos)
  would have sent Dokos users into a competitor's docs from inside the product. The 83
  with a dokos equivalent were remapped to verified pages; the other 18 had the key
  dropped. Field-level documentation_url values that document the Frappe REST API
  itself are deliberately left alone. help_links.js stays empty for the same reason:
  ft-pr-44474 (-Xtheirs) re-added upstream's whole docs.erpnext.com list (fork 63a04073bf3).
- The link hover preview is rebuilt when its element points at another document         -> desk_ui.py
  (reused Link inputs / Connections badges change without a `change` event), and a        (TestDokosLinkPreview-
  response arriving after another link is hovered is dropped. Fork fix 5fdfc876f35,        FollowsTheElement)
  converged on upstream's `link-preview-key` fix by ft-pr-43852. The fork's own hover
  delays (500 / 500 / 10 ms, 50996606ded) are pinned too; upstream uses 100/1000/1000.
  The guard class existed since 5fdfc876f35 but was never imported here, so it never ran.
- The Link field clear button stays a focusable <button tabIndex='-1'> (6d478402899).     -> desk_ui.py
  The dodock CSS hides it unless the input or the button has focus, so a mouse press      (TestDokosLinkClear-
  on a plain <a> blurs the input and the click is lost. The #40571 port ("make icons        ButtonFocusable)
  consistent") put back upstream's <a class="btn-clear">. After that, the x did nothing.
- System Settings `allow_clearing_link_fields` defaults to 1 and is hidden (a4b1eee1a79):  -> desk_ui.py (TestDokosLinkClearSettingHidden)
  dokos Link fields always show the clear button, so the setting does nothing. The #44725
  port dropped `hidden`; the #45666 port (!12383) set the default back to 0.
- The "event colours as a border" feature (26febab27a) keeps its coverage:               -> calendar_events.py
  System Settings.calendar_event_color_style (default Background, exported to            (TestDokosCalendarEvent-
  sysdefaults) and the per-view Calendar View.event_color_style override, whose empty     ColorStyle)
  first option means "inherit". Its tests lived in the upstream-owned
  desk/doctype/calendar_view/test_calendar_view.py, which #43092 replaced with
  upstream's empty boilerplate stub — deleting every assertion while leaving the
  feature in place. Re-homed here, where an upstream test-file rewrite cannot reach it.

Fork identity (hooks.py)
- The head of hooks.py keeps the Dodock identity block: app_title "Dodock", publisher      -> HERE (TestDokosHooksIdentity)
  "Dokos SAS", source_link on gitlab.com/dokos, app_logo_url dodock-logo.svg,
  develop_version on the Dodock major, app_home "/desk", app_email hello@dokos.io. The
  landing-ladder port #44311 (!11727) only needed upstream's one-line `app_home` move
  ("/app/build" -> "/desk/build") and took upstream's whole block: Frappe logo,
  "17.x.x-develop", and a landing route into the Build workspace. Mode B, no marker,
  nothing fails (the Frappe logo ships too). Same port deleted the `# @dokos` "/app"
  assertion in test_dock_preferences.py (TestTheLandingFloor) and its Playwright spec
  looks the framework tile up by upstream's title "Framework" (Dodock: "Dodock").
  Restored + tagged inline.

Build / dependency manifest (package.json)
- The frappe-charts 2.3.0 port (!13415) must preserve the Dodock manifest.               -> HERE (TestDokosPackageJson)
- The frappe-datatable 1.22.0 port (!12570) must preserve the Dodock manifest.             -> HERE (TestDokosPackageJson)
- package.json keeps the whole Dodock identity block, not just "name": author            -> HERE (TestDokosPackageJson)
  ("Dokos SAS"), homepage (dokos.io) and the repository/bugs URLs on gitlab.com/dokos.
  The icon + documentation-link port #43092 (!11110) reverted all four to Frappe's
  while the name-only guard was the single assertion standing between the clobber and
  a merge. Asserting the block means a half-reverted manifest cannot pass.
- package.json keeps the Dodock identity ("dodock") and the fork-specific frontend       -> HERE (TestDokosPackageJson)
  dependencies that upstream frappe does not ship: the full @editorjs/* plugin
  suite (block editor), @fullcalendar/resource*/adaptive (calendar resource views),
  and the "**/sass" resolution. The datatable
  bump #39963 replaced the whole file with upstream's package.json, dropping every
  one of these (the deps are still imported by calendar.bundle.js and
  block_editor.bundle.js -> broken build).
- package.json keeps the fork's *exact* version pins (sass, vue, vue-router, pinia,     -> HERE (TestDokosPackageJson)
  plyr), keeps "sass" equal to the "**/sass" resolution, and keeps highlight.js on
  11.x. Upstream ships caret ranges and highlight.js ^10.4.1, so every clobbered
  manifest loosens all of them at once — recurrences #39963, #40651, #41163 and
  #41164. Unlike a dropped dependency this leaves the key present, so the identity
  and dep guards above pass; only these assertions discriminate it.
- yarn.lock must stay the fork's own lockfile: it has to resolve the fork-only         -> HERE (TestDokosPackageJson)
  dependencies above and honour the exact pins declared in package.json. Ports are
  generated against upstream frappe and carry its lockfile along with its manifest
  (recurrence #41167), and every guard above reads package.json only — so a manifest
  restored by hand next to an upstream lockfile passes them all while "yarn install"
  resolves upstream's versions, or fails outright on the fork-only deps.
- package.json must NOT re-acquire the upstream-only dependencies the fork removed        -> HERE (TestDokosPackageJson)
  on purpose (autoprefixer #41164; cssnano, @vue/component-compiler, touch and
  vue-router #41167; @sentry/browser; vuex). Every guard above only asserts that
  something is *present*, so a clobber that brings the whole dropped set back
  (recurrence #39934, the esbuild 0.28.1 bump) passes them while silently undoing
  the PRs that removed them.
- package.json must keep the *caret floors* the fork raised above upstream's             -> HERE (TestDokosPackageJson)
  (@popperjs/core ^2.11.8 vs ^2.11.2, qz-tray ^2.2.3 vs ^2.0.8, highlight.js ^11 vs
  ^10). The exact-pin guard above cannot see these — the caret is legitimate here —
  so the datatable 1.21.1 bump #43030 lowered both floors without tripping any of the
  eight failures it did cause. Only the floor comparison discriminates it.
- ui/package.json must stay valid JSON and keep the fork-declared peer deps               -> HERE (TestDokosUiPackageJson)
  (@tiptap/core, reka-ui) and the vitest devDependency. A develop merge into a port
  branch leaves a duplicate tail after the closing brace (1-space vs 2-space indent
  three-way merge) — recurrences 141eb189c11, 7474bfb5eb8, ft-pr-41714, ft-pr-42661,
  ft-pr-42672 — and the wholesale upstream manifest drops the fork deps with it. The
  guard also pins the 1-space indent, which is what *causes* the duplicate tail: it
  catches the reformat one recurrence early, while the file is still valid JSON.
- ui/package.json's frappe-ui peer floor must not drop below the version holding every  -> HERE (TestDokosUiPackageJson)
  subpath check_ui_imports.py knows about (1.0.0-beta.20, for "frappe-ui/list").
  The fork raises this floor above upstream's; it is one line, so a wholesale upstream
  manifest reverts it while every shape guard above still passes.
- ui/package.json export subpaths stay inside "exports", "exports" holds only subpaths,  -> HERE (TestDokosUiPackageJson)
  and every subpath target exists on disk (incl. "./GroupBy" and "./EmailAccounts"). The duplicated block can
  land the subpaths at the root, or a manifest section inside "exports", and still be
  valid JSON — ft-pr-43664/v5-dev, ft-pr-44420.

Studio (upstream formatting)
- studio/ stays byte-identical to upstream's formatting: the pretty-format-json and       -> HERE (TestDokosStudioUpstreamFormat)
  prettier pre-commit hooks exclude it, and every studio/ JSON file parses. Dodock's
  --indent=1 JSON hook had rewritten studio/'s JSON, so the frappe-ui 1.1.0 port #46391
  (ft-pr-46391) conflicted on whole files and -Xtheirs left seven json_types files invalid.

Asset build (rtlcss control directives)
- Every rtlcss control comment in public/ must use the *legal* form "/*!rtl:...*/"     -> HERE (TestRtlControlDirectives)
  and be textually unique. Since the RTL derivation port #41157, RTL stylesheets are
  produced by running rtlcss over the already-compiled LTR CSS rather than compiling
  each bundle twice, so esbuild's printer sees the directives first and strips any
  plain "/*rtl:...*/" comment before rtlcss can act on it (the directive silently
  stops applying). The port converted the four directives upstream ships under scss/
  but missed public/js/lib/leaflet/leaflet.css, whose ignore block keeps leaflet's
  absolute pane positioning (left: 0) from being flipped in RTL — leaflet.bundle.scss
  is a real entry point behind the geolocation control and the Map view. Uniqueness
  matters because esbuild's minifier dedupes identical legal comments, which breaks
  begin/end pairing (hence the :leaflet / :quill / :datepicker params).

Build / dependency manifest (pyproject.toml)
- pyproject.toml keeps the fork-specific Python dependencies that upstream frappe          -> HERE (TestDokosPyprojectToml)
  does not ship: "googlemaps~=4.10.0" (# @dokos, imported by Address.get_coordinates()).
  Every gunicorn bump is written against upstream's pyproject.toml and re-clobbers
  it — gunicorn bump #39978 dropped googlemaps entirely (ImportError when the
  Google Settings geolocation path runs), exactly as the two prior bumps did
  (restored by fixes 500337439d and e84c866e20). Faker is no longer fork code
  (upstream is on 40.x since #41257); only its 40.x floor stays guarded.

Build / SBOM (frappe/utils/sbom/vendored_libraries.json)
- The SBOM's vendored-library list matches Dodock's public/js/lib tree: no vendored      -> HERE (TestDokosSbomVendoredLibraries)
  fullcalendar (removed in c99b18df8fa, npm @fullcalendar/* 6.x instead) and the
  fork-vendored rrule (0682cfad79c, calendar recurrence) is listed. The frappe#46771
  port (!12837) shipped upstream's list.

Repository README
- README.md stays the Dokos README: "Installation and use" / "How to contribute"        -> HERE (TestDokosReadmeIdentity)
  sections, no upstream feature list. The MCP server port #44431 took upstream's side
  of the README conflict (-Xtheirs) and replaced the Dokos heading with upstream bullets.

Sign up (separate first/last name)
- OAuth header authentication retains all route variants and IP checks.                  -> HERE (TestDokosOAuthHeaderAuth)
- login_via_frappe signs in with the "dodock" Social Login Key (origin 4a243ef59bc). Port     -> auth.py (TestDokosDodock
  #48298 (MR !13582) resolved oauth2_logins.py to upstream's "frappe" key. Mode B. Restored.     SocialLoginProvider)
- float.js: ControlFloat extends ControlData and owns eval_expression/set_input/           -> inline // @dokos in
  get_number_format (Float is the base for Int, origin 4f037011f89). Port #48298 (MR !13582)    frappe/public/js/frappe/
  resolved it to upstream's lines: methods deleted, syntax error. Mode A. Restored.             form/controls/float.js
- sign_up(email, first_name, last_name, redirect_to) takes first_name and last_name,    -> HERE (TestDokosSignUpNameContract)
  not a single full_name (the User is created with both fields). The login redesign
  port #39997 reverted the signup form + login.js to upstream's single "full name"
  field, which posts `full_name` to an API that requires `first_name`/`last_name`
  -> sign_up raises TypeError on every signup. Frontend wiring guarded inline via
  // @dokos in templates/signup.html + templates/includes/login/login.js.

API keys (revoke)
- revoke_keys(user) clears api_key and deletes the stored api_secret, so the old token   -> HERE (TestDokosRevokeApiKeys)
  is rejected; System Manager only (origin 9abec25d3d). The port of #42581 (bulk role
  actions) replaced the `# @dokos` test_revoke_keys in user/test_user.py with upstream's
  tests, leaving the feature untested. Restored there and guarded here.
  The port of #45512 (!12479) dropped the `generate_keys` import that test_revoke_keys
  needs (F821); restored.

Update check (GitLab remotes)
- check_for_update() reads app remotes with parse_github_url, which only matches          -> tests/test_utils.py (TestChangeLog.test_check_for_update_skips_develop_branch)
  gitlab.com. The port of #45512 (!12479) set the test's mocked remote back to
  github.com, so the "released" app is skipped and the test fails. Restored the
  `# @dokos` GitLab URL.

Update popup links (GitLab)
- show_update_popup() links each app to gitlab.com/<org>/<app>/-/releases/v<version>.     -> HERE (TestDokosUpdatePopupGitlabLinks)
  The port of #48344 (!13610) took upstream's github.com/releases/tag block with
  -Xtheirs; restored the `# @dokos` line.
- web_form.py keeps its Document / DoesNotExistError / load_doctype_module imports        -> HERE (TestWebFormModuleImports)
  (the same port dropped them while the callers stayed).
- web_form.py keeps `docfield_properties` imported for the fork-only use_meta_fields().    -> HERE (TestWebFormModuleImports)
  The frappe#48590 port (!13767) resolved its import conflict with -Xtheirs and dropped it.

Password changed notification
- User.set_new_password() sends an Alert "Your password was changed by {0}" when someone   -> HERE (TestDokosPasswordChangedNotification)
  else sets the password (upstream #44525). The port of #44396 resolved its conflict with
  -Xtheirs and deleted the block, leaving no test to fail. Restored and guarded here.

Two-factor authentication
- System Settings `otp_issuer_name` defaults to "Dokos" (origin 1e5807b16ee): the account  -> HERE (TestDokosOtpIssuerDefault)
  label shown in authenticator apps. The port of #44725 resolved its JSON conflict with
  -Xtheirs and put back "Frappe Framework".
- patches/v17_0/delete_otp_qr_code_images finds the home folder by `is_home_folder`, not   -> HERE (TestDokosOtpQrCode
  by the name "Home" (origin 14845649d7a). The #44725 port hardcoded "Home/Barcodes", which       CleanupHomeFolder)
  left the old QR images, which contain the OTP secret, on sites with a renamed home folder.

Website Settings (custom signup form)
- Website Settings keeps `custom_signup` (a Link to Web Form, `# @dokos`-free but only         -> HERE (TestDokosWebsiteSettings
  consumed by fork code): `validate_custom_signup()`, `www/login.py` and                            CustomSignup)
  `templates/includes/login/login.js` all read it. The signup-hardening port #38339 added
  `max_signups_per_minute` to the DocType JSON by replacing this field_order entry and field
  definition outright (Mode A, no marker to grep) — every consumer stayed in place, so a
  migrated site would silently lose the custom-signup-form redirect. Restored alongside the
  new field.

Update password (expired reset-link UX)
- _get_user_for_update_password() returns the 410 payload as an object carrying          -> HERE (TestDokosUpdatePasswordExpiredLink)
  `indicator` ("red") and `primary_action` ("Send me a new link") for an expired
  link (origins 04f1ccd9fe, f4d96a9a76 — both dokos). The redesign port #39997
  rewrote www/update-password.html's 410 handler to treat `responseJSON.message`
  as a plain string, dropping both `// @dokos` lines -> the message renders as
  [object Object] and the expired-link action is lost. Frontend wiring guarded
  inline via // @dokos in www/update-password.html.

Query builder (postgres support)
- Link searches sort drafts first for submittable DocTypes.                            -> HERE (TestDokosLinkSearchDraftOrder)
- The date-part query functions Month/Quarter/Year (frappe/query_builder/custom.py)        -> HERE (TestDokosPostgresDatePartFunctions)
  emit dialect-specific SQL: on MariaDB the native YEAR()/MONTH()/QUARTER(), on
  postgres CAST(date_part(...) AS INTEGER) via the _IntegerDatePart mixin so the
  result matches MariaDB's integer (otherwise a `2.0` leaks into report JSON/UI). This
  whole postgres branch is a dokos specificity — upstream frappe is MariaDB-only — and
  carries no @dokos marker. Year was added by the YEAR port (PR #40063) and correctly
  followed the pattern; this guard fails if a future port "simplifies" any of these back
  to bare MySQL functions, silently breaking dokos on postgres.
- Fork integrity (not a divergence): the postgres casts in frappe/database/query.py     -> HERE (TestDokosPostgres
  (_cast_autoincrement_name in LinkTableField.apply_join, and the _cast_json_column         QueryEngineCasts)
  comparison field in _build_criterion_for_simple_filter). The file carries no @dokos
  marker and matches upstream, but dodock CI is MariaDB-only, so upstream's own tests
  for these branches assert `assertNotIn("CAST(", ...)` here and pass vacuously.
  ft-pr-40625 (#40625, link-join aliasing) snapshotted a stale revision of query.py and
  dropped both at once — the second one left filter_field_name/comparison_field/
  is_json_column undefined while their uses stayed, i.e. NameError on any filtered
  query on every database. These guards spy on the call sites, so they are red on
  MariaDB too.

Notifications (generalized external collaboration webhook + Block Editor)
- Notification channel "Webhook" (was the fork's "External Collaboration Tool"; converged   -> HERE (TestDokosNotificationExternalCollaboration)
  on upstream #44113 with patches/dokos/v5_0/rename_incoming_webhook_url +
  migrate_external_collaboration_notifications, and prepare_for_import for old exports)
  dispatches to send_webhook_message(). send_an_email() and send_webhook_message() both
  go through render() so Block Editor messages render to HTML; render() forces
  restrict_globals (PR #39999 intent); validate() keeps validate_message_content() (Block
  Editor messages skip Jinja validation). The #44113 port rendered the webhook message
  with a direct render_template(self.message) and inlined upstream's validation instead.
  Earlier, #39999 had rewritten the method into a Slack-only send_a_slack_msg().
- create_system_notification() renders the System Notification subject/title/description    -> HERE (TestDokosNotificationExternalCollaboration)
  templates with restrict_globals=True, like every other render_template in the controller
  (PR #39999 intent). The unified-notification port #39930 added an inner _render() helper
  that called render_template WITHOUT restrict_globals, re-opening the SSTI surface the fork
  closes; restored + re-tagged with a # @dokos why-comment.
- Notification.subject's depends_on / mandatory_depends_on list the webhook channel           -> HERE (TestDokosNotificationExternalCollaboration)
  ("Webhook", formerly "External Collaboration Tool"), and subject is defined once (#44113
  added a duplicate). Formerly upstream used the non-existent "Slack". validate_message_content()
  validates subject for that channel and autoname() names the rule after it, so the field must
  stay visible AND required. The unified-notification form-layout commit rewrote both evals to
  in_list(['Email', 'Slack'], doc.channel) -> Subject silently disappears from every External
  Collaboration Tool rule (unnamed doc); PR #42472 re-touched the same two expressions.
- Notification.field_order carries no duplicate and no dangling entry, and keeps the         -> HERE (TestDokosNotificationExternalCollaboration)
  fork's `col_break_1`. The unified-notification port spliced upstream's
  sender/send_system_notification/notification_type/notification_title/notification_message/
  sender_email/section_break_9 block over `col_break_1`, on top of a fork field_order that
  already listed sender/sender_email/send_system_notification in its own "Sending channel"
  section -> 3 duplicate entries + an orphan section_break_9 + a lost column break.
  Meta.sort_fields() emits one DocField per entry, so each duplicate rendered the field twice.
  The #44113 port again replaced the fork's sender/sender_email/send_system_notification/
  notification_type/trigger_section block with upstream's and duplicated `event`.
- frappe.patches.v16_0.backfill_system_notification_rule_fields (PR #42472, which drops         -> HERE (TestDokosSystemNotificationRuleBackfill)
  notification_title/notification_message) also backfills notification_title -> subject for
  rules that merely tick send_system_notification, not just channel == "System Notification"
  (# @dokos). Upstream's channel-only WHERE is complete upstream but not in the fork: the
  'Slack' depends_on above hid Subject on External Collaboration Tool rules, so their headline
  lives only in notification_title and a channel-only backfill loses it.
- notification.js keeps frappe.notification.setup_editor_type_select() (origin d5961509dd8), -> HERE (TestDokosNotificationFormEditorSelect)
  and notification.json's field_order keeps the fork's Expedition block
  (incoming_webhook_url / column_break_10 / trigger_section). The fork's `message_type` is an
  "Editor" Select offering Rich Text / Block Editor on top of upstream's three formats; the
  helper unlocks it for Email / System Notification, pins External Collaboration Tool + SMS to
  Markdown, and its trailing frm.trigger("message_type") is what installs the matching control.
  The Email-Template fetch port #42438 wrote its new fetch_email_template helper *over* it
  while refresh() and channel() kept calling it (Mode A: TypeError on opening any Notification,
  and the message control never becoming the selected editor), and spliced upstream's
  field_order context (slack_webhook_url / filters_section / event) on top of the Expedition
  block -- a dangling entry, a duplicated `event`, and the fork's webhook field unrenderable.
  Neither piece carries an @dokos marker of its own, so a marker diff sees nothing.
  The Email-Template link port #42950 (reverting #42438) repeated both clobbers.
- notification.js's message_type handler carries the meta's `message` depends_on into the     -> HERE (TestDokosNotificationFormEditorSelect)
  control it swaps in (# @dokos). replace_field() installs the bare df verbatim, so without it
  upstream #42950's `!doc.email_template` is lost and Message shows next to an Email Template.

Form dashboard external-link counts (per-doctype field sums)
- get_external_links() keeps its `summary_fields` param + `base_filters` naming so the       -> HERE (TestDokosExternalLinkSummaryFields)
  form-dashboard external-link counts can compute total_sum/open_sum via get_field_sum()
  (# @dokos); _get_linked_document_counts() threads summary_fields into every call. The
  external-link-probe refactor PR #40585 (has_external_link_field extraction) reduced
  get_external_links() to a 3-arg helper and renamed the filter dict to `filters` on the
  assignment line only, while the body still referenced `base_filters`/`summary_fields`
  -> NameError on every external-link probe + TypeError at the 4-arg call sites, and the new
  has_external_link_field branch dropped summary_fields. Reconciled + re-tagged inline.
  The per-link-field count port #44480 swapped the `summary_fields` argument for `fieldname`
  and replaced the result dicts with upstream's (no docname, no sums, dashboard.js stopped
  passing them): `fieldname` is now an extra last argument and has_external_link_field()
  checks the field being counted. dashboard.js matches cards by fieldname -> inline // @dokos.
- The duplicate-child-link external-link path (upstream PR #42377) keeps the fork's card         -> HERE (TestDokosExternalLinkDuplicateChildTablePath)
  contract: get_external_links() threads `summary_fields` into get_external_links_in_child_tables(),
  which returns `docname` for a single match and the configured total_sum/open_sum, and
  get_child_doctypes_with_field() keeps the DoesNotExistError skip for a stale table field.
  The port wrote the hand-off against upstream's 3-arg get_external_links()/2-arg get_doc_count()
  -> NameError('base_filters'/'summary_fields'/'with_first_name') on *every* external-link probe
  (Mode A), plus a silently unguarded frappe.get_meta(df.options), a dropped
  has_external_link_field() precondition and no docname/field sums on the new path (Mode B).
- get_external_links() refuses to probe with a fieldname the target doctype (or one of its      -> HERE (TestDokosExternalLinkMissingFieldnameGuard)
  child tables) doesn't have, and get_doc_count() treats a missing column/table like a
  statement timeout ("?") instead of re-raising (# @dokos). Meta.add_doctype_links() promotes
  the first DocType Link's link_fieldname to the dashboard-wide default, which then gets
  applied to every item that never declared one -- hook-appended items, client
  add_transactions() items, or a mistyped Connections row -> "Unknown column ... in 'WHERE'"
  out of the whitelisted get_open_count, 500ing the entire Connections tab instead of that one
  badge. Upstream PR (5377c75993) dropped the try/except that used to absorb this and guarded
  only the internal-links fallback branch, leaving the plain external branch unprotected.
- get_open_count() keeps the counts when the doctype's get_timeline_data() (heatmap) times out,     -> HERE (TestDokosOpenCountTimeoutContract)
  and returns an explicit `"error": "timeout"` with empty link lists when the counts themselves
  time out (# @dokos). Upstream returned `{"count": []}`, which form/dashboard.js cached as a
  successful load, so every connection stayed blank until a reload; dashboard.js now discards
  flagged/empty responses and failed requests so the next refresh retries (# @dokos).
  The guards first lived in test_dashboard_connections.py; the #43399 port deleted them.

Notification Settings (per-user default displayed calendar)
- Notification Settings keeps the `default_calendar` Select (origin: dokos calendar feature),    -> HERE (TestDokosNotificationDefaultCalendar)
  populated from the `calendars` hook via get_calendar_options() (# @dokos) and consumed by
  notifications.js EventsView (`settings.default_calendar || "Event"`). The unified-notification
  port #39930 rebuilt the settings form (email-types grid) and dropped `default_calendar` from
  field_order + deleted the setup_calendar_options JS handler while leaving its frm.trigger
  dangling -> the control vanished and get_calendar_options became dead code. Restored + re-tagged.
  The notification-panel redesign port #41651 hit the consumer end: EventsView was rewritten onto a
  hardcoded `Event` + frappe.desk.doctype.event.event.get_events, dropping the default_calendar read,
  the `__calendar_js` resolution of get_events_method/field_map and the /desk/<slug(calendar)>/ route
  -> the setting went dead again and any non-Event calendar rendered blank rows. Restored + re-tagged.

Portal (Events portal menu)
- hooks.py keeps the `standard_portal_menu_items` Events entry (/events, role Customer;            -> HERE (TestDokosEventsPortalMenu)
  origin "feat: Event portal" 7749a516da). Upstream has no such entry; portal_settings.py
  consumes it via frappe.get_hooks. The unified-notification port #39930 removed the whole hook
  block inside an unrelated notification commit (no @dokos marker, added 2020) -> the Events
  portal page disappeared from Portal Settings. Restored + re-tagged with a # @dokos why-comment.
- hooks.py `website_route_rules` keeps `/events` -> Event (origin 999a54f5166). Event has no      -> HERE (TestDokosEventsPortalMenu)
  DocType route, so this rule alone serves the page. The Studio merge port #44825 replaced it
  with its `/studio` rule -> the menu item above linked to a 404. Restored + tagged # @dokos.

Website (knowledge base)
- help_article.get_sidebar_items() selects the bare `category_name` as the sidebar         -> HERE (TestDokosHelpArticleSidebarTitle)
  title, not upstream's `concat(category_name, " (", help_articles, ")")` (origin
  22e1ad8082, 2020) — untagged, no `@dokos` marker. The postgres-quoting port #42290 took
  upstream's SQL hunk verbatim to fix an unrelated double/single-quote issue elsewhere in
  the same string and silently reintroduced the article-count suffix. Mode B: the query
  still runs, only the rendered title differs. Restored + re-tagged with a why-comment.
- global_search.web_search() quotes each `&`-separated term so MariaDB's full-text      -> HERE (TestDokosWebSearchPhraseMatch)
  query is a phrase (`+"foo bar"*`) rather than upstream's `+foo bar*` (first word
  required only). Untagged survivor of the 2019 upstream update ff06b2c641. The SQLite
  search port #42984 renamed the loop variable to `search_text` and left the quoting
  line rebinding the outer `text` — dead code, phrase matching silently lost (Mode B).
  Restored on `search_text` + re-tagged `# @dokos`.
- templates/includes/navbar/dropdown_items.html keeps its Bootstrap 4 tail (d3274e5e61):  -> HERE (TestDokosDropdownItemsNavbarLogin)
  `navbar_login.html` (nav-item/nav-link), no divider, `only_static` around
  navbar_right_extension. The navbar-search removal port #43328 took upstream's whole tail
  (dropdown_login.html + divider) instead of dropping only the navbar_search include.

Assignments (ignore_permissions for server-side callers)
- assign_to.add() keeps its `ignore_permissions` kwarg and passes it to _add() for Python  -> frappe/tests/test_assign.py
  callers (CRM's assign(), downstream apps), but forces it to False when it arrives via   (test_ignore_permissions_*)
  form_dict during a request. The user-permission port #45743 rewrote add() to hardcode
  ignore_permissions=False, leaving the `# @dokos` kwarg in the signature silently ignored.

Calendar (PlanningView drag-to-reschedule / drag-to-reassign)
- frappe.desk.calendar.update_event() persists a dragged/resized event (w.save) and        -> HERE (TestDokosCalendarUpdateEvent)
  honours the dokos PlanningView `_assign`-as-resource branch (origin bf774a1b8f) that
  reassigns the underlying ToDo via assign_to.add/remove. The #39974 follow-up #40075
  (commit ad8af38b03), meant only to move ERPNext-only qb helpers out of frappe,
  over-deleted the *entire* body of this whitelisted endpoint while the JS calendar
  kept POSTing to it on every drag -> a silent no-op: reschedules/reassignments looked
  fine but were never written. Dropped a *third* time by the JSON-request-body port #40237
  (commit 79816368e2 rewrote update_event to a bare get_doc/set/save, losing the resourceId
  branch and for_update lock); restored + re-tagged inline.
- update_event() normalizes the posted start/end through get_datetime() +                  -> HERE (TestDokosCalendarUpdateEvent)
  .replace(tzinfo=None) so FullCalendar/PlanningView tz-aware ISO datetimes are stored
  naive (Frappe stores Datetime fields naive). The #40237 restore collapsed this to raw
  string values, which would shift every drag-reschedule by the client's UTC offset.
  Re-tagged inline with a why-comment.

Calendar (desk view: fork-only status legend, FullCalendar instance, stylesheet imports)
- frappe.views.Calendar renders a secondary-status legend upstream has no notion of:      -> HERE (TestDokosCalendarViewHeaderLegend)
  `add_header()` (called from the constructor) inserts a `.calendar-view-header` with a
  `.pm-legend-container`, and `show_secondary_status_legend()` (called from `make()` when
  the Calendar View defines secondary_status_field) fills it with indicator-pill swatches.
  ft-pr-41278 (#41278, "clean up tab buttons and calendar UI") rewrote calendar.js against
  upstream's file and deleted *both* methods while leaving the constructor's
  `this.add_header()` call -> Mode A: every calendar view died on `TypeError:
  this.add_header is not a function` before FullCalendar was ever built. The same rewrite
  dropped upstream's own `this.fullCalendar = new frappe.FullCalendar(...)` + `.render()`
  from make() and only half-applied the #41278 `fullcalendar` -> `fullCalendar` rename, so
  the fork-only methods (refresh, set_min_max_times, bind's weekend toggle) reached for an
  unassigned property. Restored all three; the guard asserts definitions *and* call sites,
  since an orphaned call crashes and an orphaned definition silently drops the legend.
- desk/calendar.scss is the *only* importer of `../calendar-base` and `./event_popup`.    -> HERE (TestDokosCalendarViewHeaderLegend)
  #41278 rewrote the stylesheet from upstream's copy and dropped both `@import`s,
  orphaning desk/event_popup.scss entirely (the dokos event popup used by calendar.js and
  planning_view.js lost all its styling). The same rewrite spliced the fork's
  `.calendar-status-section` body into upstream's `.fc-daygrid-dot-event` block, leaving
  an unclosed brace and an `@include status-color()` with no surviving `@mixin` -> the
  desk SCSS bundle no longer compiled at all. Imports restored + tagged; the dead
  `.calendar-status-section` / `@mixin status-color` pair (no consumer anywhere in the
  bench since the 2020 sidebar legend was replaced by add_header) stays dropped, as does
  `.fc.fc--micro` (likewise consumer-less).
- prepare_events() converts the fork's *inclusive* end date to FullCalendar's exclusive    -> HERE (TestDokosCalendarViewHeaderLegend)
  one. Upstream does it inline (`if (d.allDay) d.end = add_days(d.end, 1)`); the fork
  routes it through `fix_end_date_for_event_render()` so the shifted value round-trips
  via get_system_datetime. #41278 rewrote prepare_events() around upstream's copy and kept
  *neither* — it dropped the fork's call site and never picked up upstream's inline rule,
  while still porting the new all-day inference whose own comment promises "the
  exclusive-end rule below" -> Mode A, silent: the method stayed defined so nothing threw,
  and every all-day / multi-day event simply drew one day short. Call site restored.
- prepare_events()'s all-day fallback keeps checking `!me.no_all_day` alongside            -> HERE (TestDokosCalendarViewHeaderLegend)
  upstream's typed guard. Upstream PR #41439 fixed a real bug (assigning a
  `field_map.allDay` fieldname string straight to `d.allDay`) by rewriting the condition
  from the fork's `!me.field_map.allDay && !me.no_all_day` shape to
  `typeof d.allDay === "undefined" && typeof me.field_map.allDay !== "string"` — a
  faithful port would have dropped `no_all_day` outright, the opt-out bookings' Event
  Slot / Event Slot Booking calendars (`no_all_day: true`, no `allDay` in field_map)
  depend on to keep their Datetime-backed events from defaulting to all-day. Currently a
  no-op for those two configs (an absent field_map.allDay already ends up falsy either
  way) but would silently stop working the moment either config also maps `allDay` to a
  fieldname. Re-tagged inline.
- `.fc:not(.fc--unstyled)` is a fork-only escape hatch with two live consumers: erpnext's  -> HERE (TestDokosCalendarViewHeaderLegend)
  PMViewBaseCalendar and calendar_print.js both add `fc--unstyled` to keep desk styling
  off a calendar that brings its own chrome. #41278 rewrote the stylesheet from upstream's
  copy, which has no such block, so the guard *and* the four rules it wrapped (2.5rem
  timegrid slots, header-toolbar spacing, the >=992px toolbar-title centering, the event
  hover shadow) went with it; the same rewrite dropped the top-level
  `.fc-event { max-height: var(--resource-row-height, auto) }`, which is how planning_view.js
  keeps events from outgrowing the resource rows it sizes resource_header.html from.
  Both restored. The `.fc-event` border/radius/margin/padding inside the block stays
  dropped — #41278 rebuilt the chip geometry and now owns it.

Calendar readability (month view, event order, palette)
- Month-view events stay on one line with the time first; events sort by start, longest   -> desk_ui.py (TestDokosCalendarReadableMonthView)
  first, before the list order (multi-day events on top); event colors use the
  surface-3 / ink-9 pair (WCAG AA). Upstream #41278 stacked title over time
  (column-reverse) and #41804 ordered events strictly by the list sort. The calendar
  toolbar wraps on phones (#41278 made it one line, wider than the screen).

List paging area (footer layout)
- setup_paging_area() puts "Load More" in `.level-left` and the page-size group in         -> HERE (TestDokosListPagingAreaLayout)
  `.level-right`; upstream has them the other way round (origin d3260d1bf0, "fix: multiple
  UI style fixes"). The left rail is shared — gantt_view.js appends its view-mode group to
  `.level-left` too — so the swap is what keeps Load More and the gantt pills together.
  #41278 rebuilt the whole method around frappe.ui.TabButtons and took upstream's placement
  verbatim -> Mode B, silent: nothing broke, the footer just flipped back to upstream's
  layout. Sides restored + tagged.

Gantt view (Today button, result height)
- The Today button reads __("Today") and carries `btn btn-default` (origin e39a5d7b90).   -> desk_ui.py (TestDokosGanttViewSpecificities)
  frappe-gantt rebuilds it in English on every render(); #44781 added more re-renders
  (on_view_change, scroll_to_today), so the one-shot styling after the constructor was
  lost -> Mode B. Moved to style_today_button(), called after each re-render, tagged.
- #44781 added a second set_result_height() under the fork's own (e39a5d7b90): the last
  duplicate wins, so the fork's copy was dead and ESLint failed (no-dupe-class-members).
  Upstream's version does the same job (paging bar pinned); the fork's copy was deleted.

List row activity (comment-count icon/highlight)
- ListView.get_meta_html() gives the comment-count pill a distinct icon                   -> inline // @dokos in
  ("message-circle-more" vs "message-circle") and CSS classes ("unseen"/"zero") when            public/js/frappe/list/list_view.js
  a document has unseen communications or none at all (`// @dokos`); desk/dodock/list.scss's
  `.comment-count.unseen`/`.comment-count.zero` rules (blue pill / dimmed opacity) key off
  those classes. The layout-shift port #42466 kept the `has_unseen_communications` /
  `comment_classes_dokos` / `comment_icon` variables (and the `@dokos` comment above them)
  but stopped reading them in the rendered `<span>`, hardcoding the upstream icon and
  dropping the class attribute — Mode B: compiles, nothing throws, the icon/highlight
  distinction is just silently gone since the variables look "still there" to a marker grep.
  Restored the class attribute + icon read; re-tagged. No runtime Python test can see
  rendered list-row HTML, so this is guarded by the inline markers only.
- The `seen` flag behind that indicator lives in the parent's `_comments` cache: each      -> communication.py (TestDokosCommentCacheSeenFlag)
  entry is `{"name", "seen"}` and update_comment_in_doc rewrites a known entry when `seen`
  flips (Communication.on_update, inbox read/unread); load._mark_all_comms_as_seen reads it
  too. #42927 cut entries to `{"name"}`, skipped already-cached entries and stopped returning
  `_comments` from list queries -> indicator permanently off (Mode B). Restored on top of the
  port's no-blob intent: list rows get a derived `_has_unseen_communications`
  (frappe.model.utils.has_unseen_communications, both query engines) and list_view.js reads it.
  The db_query import of the helper looks unused to an upstream eye: the import-cleanup port
  #43684 dropped it (Mode A, NameError on every with_comment_count list); re-tagged `# @dokos`.
  #44391 counts comments on distinct rows that alias the name (`name as id`); the flag must
  ride along on that path in both engines (audited clean, guarded).
- Notification.preview_message previews the Email Template body when `email_template` is  -> HERE (TestDokosNotificationPreviewUsesEmailTemplate)
  set, like sending does (origin 51b9d230f58). The #42927 port dropped the branch while
  resolving its hunk (Mode B); restored + tagged.
- Notification.get_list_of_recipients drops no-reply addresses from recipients/cc/bcc via     -> HERE (TestDokosNotificationSkipsNoreplyRecipients)
  is_a_noreply_email_address (`# @dokos`). The #43340 port rewrote the frappe.utils import
  block to add get_email_address and dropped the helper while the filter stayed (Mode A,
  NameError on every email notification); import restored + tagged. #46455 resolved its
  conflict to upstream's plain return and dropped filter + import (Mode A); restored.
  The frappe#48330 port (!13632) dropped the import again; restored.
- Notification Log clears a from_user that is not a User (_drop_unknown_from_user, origin  -> HERE (TestDokosNotificationLogUnknownFromUser)
  7db0901078c). #46455 overwrote the upstream-file test that covered it; test restored.
- frappe.model.std_fields labels are all `_lt()`-wrapped (dokos revert 7c4948ce08c of       -> HERE (TestDokosStdFieldLabelsLazyTranslated)
  upstream #24662). #42927 reverted four of them to bare strings via upstream context lines.
- The email composer's draft restore (set_values_from_last_edited_communication) deletes  -> HERE (TestDokosComposerDraftDropsAddressing)
  recipients/cc/bcc/sender from the per-document draft cache before dialog.set_values, so    + inline // @dokos in
  a Reply opened after a Reply All keeps its own addressing (origin 2571b117948). The        public/js/frappe/views/communication.js
  composer redesign port #42170 rewrote the method without the unmarked loop (Mode B).
  #44357 added two lines right below it and its conflict resolution deleted the tagged
  loop again (Mode A, +2/-0 upstream arriving as +2/-7); restored.
- Email Account auto-replies skip no-reply senders, "Re:"/"AW:" subjects and automatic    -> HERE (TestDokosAutoReplySkipsAutomaticMail)
  mail (Auto-Submitted, Precedence bulk/junk/list, List-Id) via is_an_automatic_email.
  The frappe#48224 port (!13547) deleted the five fork tests in test_email_account.py
  (Mode A); restored. Upstream's own is_auto_submitted() runs first and lets
  Precedence: list through; the fork's helper still blocks it.
- The form footer adds a posted comment to the timeline from the add_comment response    -> HERE (TestDokosCommentAppliedFromResponse)
  (origin 06ec8a398b4). The frappe#48204 port (!13546) made the callback drop the        + inline // @dokos in
  response, so apply_docinfo_update got the HTML content and ignored it (Mode B).          public/js/frappe/form/footer/footer.js
- The Select formatter translates `fieldtype` with the "DocField" context and other       -> HERE (TestDokosSelectFormatterTranslationContext)
  Selects with df.parent (origin 4563a32282f). The frappe#48204 port (!13546) resolved     + inline // @dokos in
  its conflict to upstream's context-free __() (Mode A); restored after the label lookup.  public/js/frappe/form/formatters.js
  The frappe#48682 port adopted df.parent upstream but dropped the DocField case (Mode A).
- Email Template link search (get_email_templates) applies User Permissions yet stays      -> HERE (TestDokosEmailTemplatePermissions)
  readable to every plain desk user; get_email_template checks read (origin 0130b957b93).
  Its tests lived in the upstream email_template/test_email_template.py, which #42170
  replaced wholesale — moved here so the next port of that file can't delete them.
  #44306 dropped as_dict/reference_doctype/ignore_user_permissions from the signature
  while get_list still used them (NameError, Mode A); the forwarding is guarded too.

DocType assets (fork-only client scripts)
- frappe.model.init_doctype() executes the fork-only `__tour_js` / `__timeline_js` assets   -> HERE (TestDokosDoctypeAssetScripts)
  that desk/form/meta.py builds (`_add_code` for <doctype>_tour.js / <doctype>_timeline.js,
  plus the `doctype_timeline_js` hook). #41278 reordered the asset loop so custom scripts
  run last (upstream #37460) and took upstream's key list verbatim, dropping both keys —
  Mode A, silent: the server kept shipping the code in the meta payload while every Tour
  and Timeline client script stopped running. Restored inside the new ordering + re-tagged;
  the guard asserts both halves of the producer/consumer contract.

Calendar / Events feed (field_map extra columns)
- frappe.desk.doctype.event.get_events() (a `# @dokos` endpoint) builds `additional_fields`    -> HERE (TestDokosGetEventsFieldMap)
  from its field_map arg and the SQL consumes it via the `{additional_fields}` placeholder +
  `.format(additional_fields=...)`. The JSON-request-body port #40237 dropped the
  `additional_fields` assignment while leaving both consumers -> NameError on *every*
  get_events() call. Both the website events feed and the calendar/PlanningView pass
  field_map, so the whole calendar feed crashed. Restored + re-tagged inline.
- _get_events() is a query-builder rewrite, so upstream raw-SQL hunks to its WHERE clause   -> test_event.py
  never apply. #43845 (participants see their events) landed its `OR EXISTS(... tabEvent   (test_get_events_includes_
  Participants ...)` inside the process_recurring_events() call: a SyntaxError on import.   participant_events)
  Re-expressed as an ExistsCriterion in `is_visible`, matched on `ep.email` as
  get_permission_query_conditions does. The fork's Event Participants row has a mandatory
  `contact` and no reference_doctype/reference_docname, so the upstream test was adapted.

Event participants and Google Calendar owner
- One Communication per Event, shared by every participant: update_communication() adds and   -> HERE (TestDokosEventSharedParticipantCommunication)
  removes its timeline links. Upstream's delete_removed_participant_communications()
  (frappe#46534) deletes a removed participant's Communication; the port (!12912) kept it,
  which deletes the shared entry. Not ported. after_insert() gives an event created on a
  Google Calendar to the calendar user; the same port dropped it. Restored.
- event.js keeps the recurrence before_save, the sync_with_google_calendar handler and the   -> inline // @dokos in
  Event tour. The !12912 port overwrote the file with upstream's.                               frappe/desk/doctype/event/event.js
- The interaction composer offers a Participants (Event Participants) multiselect where       -> inline // @dokos in
  upstream has Assigned To; the fork's Assigned To sits in the first column. !12912 clobbered.   frappe/public/js/frappe/views/interaction.js
  Its "created successfully" alert shows the DocType name translated (bd420f274ff); the
  frappe#48704 port (!13824) took upstream's untranslated name (Mode B).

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
- google_calendar keeps upstream's insert/update/delete_event_*_google_calendar names as   -> HERE (TestDokosGoogleCalendarUpstreamHelpers)
  aliases of EventGCalSync: LMS imports delete_event_from_google_calendar at module level,
  and the missing name aborted the migration of a site running LMS.
- sync_events_from_google_calendar() advances next_sync_token only after every event in    -> HERE (TestDokosGoogleCalendarSyncGuards)
  the batch was applied. Persisting it up front (upstream's shape) loses a deletion
  tombstone for good whenever the per-event `except` swallows a failure: Google never
  resends that delta, so the local Event stays alive and keeps reminding. Each event also
  gets its own savepoint, so one failure cannot poison the transaction on Postgres.
- pull_delete() routes a cancelled *occurrence* of a recurring series to                   -> HERE (TestDokosGoogleCalendarSyncGuards)
  cancel_occurrence() instead of dropping it. Google delivers those with a compound id
  (`<masterId>_<stamp>`) that matches no stored document; only recurringEventId points at
  the master. Exclusions are stored in Event.excluded_occurrences, NOT as EXDATE inside
  Event.rrule — the desk recurrence editor parses rrule with RRule.fromString(), which
  throws on EXDATE and would wipe it on the next save
  (frappe/public/js/frappe/calendar_recurrence.js).

Query report
- frappe.desk.query_report.run() parses a JSON-string `custom_columns` via frappe.parse_json    -> HERE (TestDokosRunCustomColumnsParsing)
  before passing it to generate_report_result (origins f287559a15 "keep Dokos columns parsing",
  4a97703a73 "keep Dokos customization"). run() is whitelisted with `custom_columns: str | list`,
  so the desk posts unsaved custom columns as a JSON *string*; generate_report_result iterates
  the value (`for c in custom_columns: c["fieldname"]`), so an unparsed string is walked
  char-by-char -> TypeError on every run with custom columns. The DuckDB-sync work (commit
  87f2d3bbdb) dropped both `# @dokos` lines; restored + re-tagged inline with a why-comment.
- frappe.desk.query_report._export_query() names the exported file from                         -> HERE (TestDokosCustomExportFileName)
  `form_params.file_name` when the caller supplies one, falling back to `_(report_name)`
  (origins a6a5f040d2d, 95a6267f151). The override reaches both exits: the direct download
  (provide_binary_file) and the background export, whose return value run_export_query_job
  passes to send_report_email as the attached File's name. Upstream #42864 ("drop filter
  values from export file name", ft-pr-42864) deleted the `include_filters` suffix block
  sitting immediately above the `# @dokos` binding and the conflict resolution swallowed the
  binding with it, leaving both consumers in place -> NameError on *every* query-report
  export (caught as F821 by pre-commit and as 3 red tests in CI). Restored + re-tagged.
- Standard reports keep the site's snapshot switch on migrate: `snapshot_report` is in      -> HERE (TestDokosReportPrintDefaultsPort)
  import_file.ignore_values["Report"] (4161fe78675). The frappe#45229 port (!13074) replaced
  the list with upstream's and dropped it, and dropped FRAMEWORK_FILTER_KEYS from report.py
  (NameError in get_validated_filters). Both restored.

Report view (List dashboards feature)
- frappe.desk.reportview.get_list_dashboard_data is the whitelisted endpoint of the dokos     -> HERE (TestDokosListDashboardData)
  "List dashboards" feature (origin 98ed93ecf0): it powers
  frappe/public/js/frappe/ui/list_dashboard.js and is called by *string* method name from
  ERPNext list views (sales_invoice / purchase_invoice / payment_entry / sales_order /
  quotation _list.js). The JSON-request-body port #40237 (commit 79816368e2) deleted the
  whole function; because callers reference it by string, nothing broke at import time but the
  list dashboards raise "Method not found" at runtime. Restored + re-tagged inline.
- reportview.delete_bulk's success msgprint interpolates `_(doctype)` (translated doctype     -> HERE (TestDokosBulkDelete
  label, like the `_("Deleting {0}").format(_(doctype))` progress title above) and keeps the       SuccessMessage)
  `{}` placeholders the msgid was extracted with — frappe/locale/fr.po carries
  `msgid "Deleted {} records from {} doctype"` (origin 760e41678e, `# @dokos`). The #41522 port
  (commit 133e72b0b8) took upstream's `_("Deleted {0} records from {1} doctype").format(len(items),
  doctype)` verbatim: Mode B, the delete still works but a French desk gets an untranslated,
  msgid-orphaned confirmation. Restored + re-tagged with a why-comment.
  Dropped again by the background-task port #45906 (!12510, conflict resolved to upstream);
  restored inside its `if not task:` branch.
- Report.build_standard_report_columns keeps the fork's body (one `field` variable: DocField /   -> reportview.py (TestDokosStandard
  aggregate / `meta.get_label` standard field; origin 6130e29b5fa + 20e3625c4f7), which differs      ReportColumns)
  from upstream's `column` + `get_default_df` body. The multi group-by port #44219 (MR !11668)
  spliced the two: a dead `get_group_by_column_field(group_by_args, ...)` branch (both names
  deleted by the port) and upstream's `column = ...` under a loop appending `field` ->
  NameError / UnboundLocalError on every saved Report Builder report (Auto Email Report).
- group_by.js: the "Group By" button lives in `.filter-section` with `btn-xs` buttons (origin     -> reportview.py (TestDokosGroupBy
  51b0942b5b9) and a plain-text `__("Grouped by {0}")` label reused as its tooltip (origin           Button) + inline // @dokos
  0dc707950a9; the only wording fr.po translates). Untagged until #44219 (MR !11668) replaced
  both with upstream's `btn-sm` and markup-in-msgid label: Mode B. Restored + tagged.
- listview.py `get_group_by_count` accepts the tracking columns (`get_tracking_fields`,       -> reportview.py (TestDokosGroupBy
  origin 73d22d13439). The assignee group-by port #48281 (MR !13579) took upstream's import    CountTrackingFields)
  line and dropped the `# @dokos` import while the check stayed: NameError. Mode A. Restored.

Printing (NF525 fiscal print certification, cover pages)
- Print Designer cleanup clears retained design fields -> printing.py (TestDokosPrintDesignerCleanup)
- Print editor preserves role controls, document-value conditions, and HTML field markup -> printing.py (TestPrintEditorPortIntegrity); inline @dokos in PrintSettingsPanel.vue
- frappe.utils.print_utils wraps get_print with the @sas certification hook                 -> HERE (TestDokosPrintCertificationHook)
  (sas_hook_get_print, resolved from the optional `certification_caisse` app inside a
  try/except ImportError with a no-op fallback). The Chromium extraction #40089
  (commit b833181456) replaced that try/except wrapper with a comment but left the
  indented fallback `def` dangling -> `IndentationError: unexpected indent` made the
  whole module unimportable, taking get_print and all PDF/printing down with it.
  Re-broken by the classic-builder removal #40805 (commit 83192b4776), which overwrote
  the fallback `def` with `_print_format_doc_or_none` and dropped the @sas decorator.
  Dropped a third time by the print style picker #44232 (ft-pr-44232), which inserted
  `_run_print_pdf_hooks` right above get_print: the hook stayed defined, so the existing
  guard still passed. The decorator itself is now asserted from the source.
- Print Format keeps `cover_page` / `cover_page_back` link fields, and print_utils'          -> HERE (TestDokosCoverPages)
  `get_pdf` prepends/appends them via `cover=dict(front=[...], back=[...])` (the
  `# @dokos: Cover pages` block). The classic-builder removal #40805 (commit d43f96619e)
  regenerated the Print Format type stub from an upstream-shaped JSON and dropped both
  cover_page fields from the stub; restored so the stub matches the (retained) doctype.
  #47322 dropped them again; the guard now checks the type declarations too.
  #44644 (PlutoPrint) rewrote get_pdf again without `cover` (NameError on every PDF) and
  added a `get_plutoprint_pdf` hook with no `cover` param, which frappe.call silently drops:
  both engines now wrap the document, and the PlutoPrint hook forwards `cover`.
- get_print keeps its `# @dokos` print tracking (`_printed` stamped on track_print          -> HERE (TestDokosGetPrintSpecificities)
  doctypes) and passes `cover=dict(front=..., back=...)` to get_pdf. #43337 (commit
  73cdba628f) moved the PDF pipeline inside get_print's try/finally, rewrote the tail
  upstream-shaped and dropped both blocks (Mode A, silent: no call site left to crash).
  #47109 gave the print view's builder `download_pdf` the access log and print hooks
  but not the stamp: it calls `_track_print` too (Mode B).
  #44253 (wkhtmltopdf removal) dropped the cover block again and made get_pdf
  Chromium-only with no `cover`: get_print now hands `cover` to the `pdf_generator` hooks
  (get_chrome_pdf) as well, and get_pdf applies it with `CoverPages.apply_to` / `.wrap`.
  The stamp is committed with the request (flags.commit), never on the spot: a
  commit=True there committed everything the caller had written before printing.
  #44232 sends Standard PDFs through the builder renderer and returns before the HTML
  render (Mode B): the stamp moved to `_track_print`, called on that early return too.
- safer_get_visible_columns (sandboxed print-format `get_visible_columns`) rehydrates     -> HERE (TestDokosSaferGetVisibleColumnsRehydration)
  plain-dict child rows into real child documents of df.options before calling
  get_visible_columns (commit e8aa2fca54c; upstream only re-fetches the Meta). Its only
  tests sat in test_safe_exec.py (TestSaferGetVisibleColumns), which the #43374 port
  (ft-pr-43374) deleted wholesale while resolving a conflict in that file.
- printview.get_page_margin (print preview @page margin) must resolve every name it     -> HERE (TestDokosPrintPreviewPageMargin)
  uses. The #44255 port was cut from an upstream tree that already carried #44253
  (wkhtmltopdf removal, not in the fork): it rewrote the generator check to
  `resolve_pdf_generator(print_format)` without the import #44253 adds to printview.py
  -> NameError on the preview of every print format with custom CSS (F821 in the MR
  diagnostics). It also carried two #44253 tests (page sizes, landscape) that fail
  without that PR. Check restored to its pre-port form; the tests left to #44253.
- frappe.meta.get_print_formats (model/meta.js) drops "Standard" when the doctype has a   -> HERE (TestDokosPrintFormatListDropsStandard)
  default format (`// @dokos`, 5de3acc0e37). The print format roles port frappe#45242
  (!12509) rewrote that branch and dropped the line (Mode A, silent). Restored inside the
  new branch, so a default limited to other roles still falls back to Standard. The same
  port moved print_format.json's `modified` backwards (conflict resolved to upstream):
  sites would not have synced the new `roles` field. Bumped.
- The Letters feature (letter_to_pdf, get_formatted_letter, views/letter.js,             -> HERE (TestDokosLetterToPdfStaysRemoved)
  templates/letters/standard.html) stays removed: its UI had not been bundled since
  67719c0ee76, so the whitelisted endpoint was unused.

Web Form (submission validation hook)
- accept() preserves webform_accept_doc redirects, including payment redirects, while       -> HERE (TestDokosWebFormValidateHookDispatch)
  applying field-level read permissions to document responses.
- accept() must call the `webform_validate_doc` hook (`# @dokos`) after setting field      -> forktool hotspots: frappe/web-form-validate-hook;
  values and before save/insert. The base hook runs validate_mandatory(doc); the             behavioral hand-off -> HERE
  **payments fork** overrides it (payment_webform.py) to set payment_gateway + run           (TestDokosWebFormValidateHookDispatch)
  validate_payment. The one-time-link port #39194 (commit 06dce5be73) rewrote accept()
  and dropped `web_form.webform_validate_doc(doc=doc)` while leaving the method defined ->
  web-form mandatory validation skipped, and paid web forms insert without their payment
  gateway while webform_accept_doc still redirects to payment. Restored + re-tagged with a
  why-comment in web_form.py. #42051 ("validate submission in web forms") did it again:
  it replaced validate_mandatory(doc) with a richer validate_submission(doc,
  uploaded_fields=...) (also checks Data-field Email/Name/Phone/URL options, skips
  mandatory-checking attach fields mid-upload) and rewired accept() to call it directly,
  bypassing webform_validate_doc again. Restored by making webform_validate_doc delegate
  to validate_submission and threading uploaded_fields through self.flags instead of a
  new kwarg, so the payments override's `(self, doc)` signature never has to change.
- The same #39194 rewrite reworked web_form.py's imports and dropped `Literal`            -> HERE (TestWebFormModuleImports)
  (from typing, used in the @dokos webform_accept_doc annotation) and `cstr` (from
  frappe.utils, used in get_full_route_string) while their call sites stayed -> F821 /
  NameError. A bare `render_template` call (pre-existing) was also qualified to
  frappe.render_template. Imports restored.
- Web Form keeps its `footer_text` field (origin c1fa2ead43) in field_order, on the        -> HERE (TestDokosWebFormFooterText)
  Details tab. The #42757 port (ft-pr-42757 / !11278) dropped it from field_order when
  it moved web_form_fields, which sent the field to the last tab.
- Web Form field_order lists each field once. The fork kept `hide_navbar` / `hide_footer`    -> HERE (TestDokosWebFormFieldOrderHasNoDuplicates)
  in the Access Control section (origin 246d6421933). The #44168 port (ft-pr-44168 /
  !11733) moved them to the Page Display section and merged cleanly, so both positions
  stayed and Customize Form failed on Web Form. The upstream position is kept.
- Table MultiSelect Link options come from the fork-only get_table_multiselect_fields     -> HERE (TestDokosWebFormTableMultiSelectLinkFilters)
  (origin b6e4994226). The #43533 port (!11303) made web form Link fields honour DocField
  link_filters but only wired process_link_field; the MultiSelect path is now passed the
  child Link field's link_filters too (dokos Event.event_participants is one).
  The #45558 port (ft-pr-45558 / !12560) resolved a conflict on that call with -Xtheirs
  and dropped `link_filters=` again when it added apply/ignore_user_permissions. Restored.
- Web Form Field keeps its fork-only `configuration` JSON field annotated in              -> HERE (TestDokosWebFormFieldTypeHints)
  WebFormField's type hints. The #45558 port (!12560) replaced that line with the new
  `apply_user_permissions` hint during -Xtheirs conflict resolution. Restored.
- The @dokos load_translations() merges web-form strings into                              -> forktool hotspots: frappe/web-form-validate-hook
  context.translated_messages, normally seeded by the website render pipeline. #39194
  added tests calling get_context() directly (no pipeline) -> the merge target was None ->
  AttributeError on .update(). Seed translated_messages to {} when absent before merging.

Desk theme (Espresso migration / SCSS bundle)
- desk.bundle.scss imports dokos-desk.scss, which aggregates the 33 dodock/* desk          -> HERE (TestDokosDeskTheme)
  partials (fonts, controls, sidebar, navbar, workspace, forms, grid, report…). The
  Espresso migration #40139 replaced only the badge components (espresso_components.scss)
  but dropped `@import "./dokos-desk.scss"`, orphaning the whole dokos desk theme while
  the dodock partials stayed on disk (login.bundle.scss still uses dodock/css_variables,
  so the theme was NOT retired — the drop was collateral). Restored + re-tagged inline
  (bc29c9528d). #40755 (generic utilities) rewrote the bundle tail and dropped it AGAIN
  alongside the highlight theme — a recurring collateral clobber; restored + re-tagged.
- $danger (#e03636) / $light-yellow (#fef4e2) Bootstrap-bridge values kept distinct        -> HERE (TestDokosDeskTheme)
  from upstream Espresso, consumed by desk/variables.scss ("danger") and desk/list.scss
  (button-variant). #40139 stripped their `// @dokos` markers while the values survived;
  re-tagged inline in espresso/_colors.scss.

Desk bundle (desk.bundle.js — the JS twin of the SCSS bundle above)
- desk.bundle.js carries 6 fork-only `// @dokos` imports (list_dashboard,                 -> HERE (TestDokosDeskBundleJs)
  multi_options_dialog, card_group, web_template, document_timeline, dynamic_links_cards)
  that exist in no upstream bundle. Upstream rewrites this aggregator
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
- website/index.scss `.ql-editor.read-mode` carries `background-color: transparent` and     -> HERE (TestDokosWebsiteBundleScss)
  `overflow: hidden`, both `// @dokos` (origin 5de3acc0e37); upstream has neither. The
  text-editor typography port (#42926) deleted upstream's heading-margin block inside that
  rule and took the two adjacent fork declarations with it (Mode A, silent: SCSS still
  compiles, web pages just lose the transparent surface / content clipping). Restored.

Contacts (Address portal web list)
- get_address_list appends a `disabled = 0` filter so the portal Address list never        -> HERE (TestDokosAddressListHidesDisabled)
  shows a customer's disabled addresses (origin 1e78ac35ba). Upstream frappe has no
  `disabled` field, so the portal-list rewrite #40180 ("reuse address templates in
  portal list") silently dropped the filter (no @dokos marker). Both the list-filter
  and dict-filter branches of the rewrite must apply the exclusion. Re-tagged inline
  with a why-comment + origin in contacts/doctype/address/address.py.
- Contact email-group workflow (normalize_email_ids trimming, add_to_email_group /   -> HERE (TestDokosContactEmailGroupTrimming)
  remove_from_email_group, get_email_groups_for_contact) keeps four regression tests
  covering leading/trailing-space handling. They used to live in the upstream-owned
  contacts/doctype/contact/test_contact.py and were broken there twice: the
  contact_query→query-builder port (#42376, PR!10766) deleted all four, and the
  contact-search port (#43594, PR!11318) dropped their `make_email_group` import
  (NameError, Mode A). Moved here so a rewrite of test_contact.py cannot reach them.
  The frappe#48013 port (!13552) replaced the normalize_email_ids() definition with
  upstream's validate_user() and kept the call in validate() (AttributeError on every
  Contact save, Mode A); restored and tagged. It also swapped test_user.py's
  `generate_keys` import for `create_contact` (NameError in test_revoke_keys).

Email Group (distribution lists)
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
- communication.email.make checks an Email Group send (BCC only, eligible members) before  -> email_groups.py (TestDokosEmailGroupComposerRecipientsCheck)
  _make builds the print and attachments. The frappe#44537 port (!11872) dropped it.
- QueueBuilder drops Email Group recipients that are not eligible members of the group.     -> email_groups.py (TestDokosEmailGroupQueueEligibleMembers)
  The frappe#47921 port (!13274) dropped it.

Mailing lists (Email Group service, resolver, oppositions)
- The resolver reads a client-supplied generic_email_field only if it is an Email field   -> mailing_lists.py (TestDokosResolverGenericEmailField)
  the user can read; error rows no longer count as memberships. !11281 echoed any column
  (permlevel ones included) of a readable document back through get_document_memberships.
- EmailGroup.import_data raises when synchronize_members rolled the batch back, so        -> mailing_lists.py (TestDokosEmailGroupImportFailsLoudly)
  auto_update_email_groups logs it; malformed source addresses are skipped, not fatal.
- An opposition change keeps an opt-out recorded outside the service (member checkbox,   -> mailing_lists.py (TestDokosOppositionKeepsExternalOptOut)
  Email Campaign, Newsletter): preserve_legacy_unsubscribes turns it into a List
  opposition before refresh_legacy_unsubscribed rebuilds the flag from oppositions.
- has_global_email_unsubscribe matches case/space-insensitively (frappe.qb, no raw SQL). -> mailing_lists.py (TestDokosGlobalUnsubscribeMatch)
- add_subscribers reports an already-active member as "already subscribed", no welcome   -> mailing_lists.py (TestDokosAddSubscribersAlreadyActive)
  email (4524b1427b1, which had only landed on v5-dev).
- frappe.email.queue.unsubscribe decrypts upstream's `token` (#48294) after the        -> mailing_lists.py (TestDokosUnsubscribe
  request/verify branches (`verify` reads `token` as its own cache key) and before the     TokenKeepsPreferenceFlow)
  `if not email` check; keeps POST, the preference TTL constants and the Email Group
  preference branch. The port (!13580) dropped all three and broke every token link.
- EmailQueue.send() resolves the Email Group audience before upstream's claim() (#48548) -> mailing_lists.py (TestDokosEmailQueue
  and filters the reloaded recipients after it; a validation error leaves the queue         SendRechecksEmailGroup)
  "Not Sent". The port (!13744) dropped the block and mailed opposed members.
- The mailing-list dialog resumes after "Complete the record" through                     -> inline // @dokos in email_group_dialog/dialog.js
  frappe.route_hooks.after_save (route_options.after_save is never called).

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
- Every DocType JSON keeps the is_personal_identification_data flags it ships          -> HERE (TestDokosPIIFieldManifest)
  (14 files, pinned as a manifest). The import-template port #43800 replaced the
  flag with in_import_template on eleven Address, Contact and User fields instead
  of adding it alongside; the Address-only guard above does not name the other two.
- The DocField schema itself keeps the Data Retention fields                          -> HERE (TestDokosDocFieldData
  (data_retention_section + is_personal_identification_data, origin 731e76a5f4).          RetentionSchema)
  The Attachment Gallery port #40781 re-imported docfield.json from upstream and
  deleted both field *definitions* while leaving them in field_order (broken schema);
  after migrate the tabDocField column and every stored flag would be dropped, so
  DataRetentionPolicy.get_pii_fields() could never anonymize anything again. Also
  guards field_order against orphan entries generally.
- UserRetentionHandler (fork-only, in personal_data_deletion_request.py) builds its      -> HERE (TestDokosUserRetention
  inactive-account notice with get_url and format_date, two fork imports in the           NoticeArgs)
  upstream `from frappe.utils import (...)` block. The frappe#47929 port (!13295)
  resolved a conflict there to the upstream side and dropped get_url: NameError in
  the daily retention job as soon as a user is warned.
- Every class in the data_retention_handlers hook (fork-only) resolves. The             -> HERE (TestDokosDataRetention
  frappe#48299 port (!13585) took the upstream side of personal_data_deletion_request.py   HandlersResolve)
  and deleted UserRetentionHandler while hooks.py still named it.

Emails (transactional templates)
- The standard email masthead (templates/emails/standard.html) falls back to Dokos       -> HERE (TestDokosEmailMastheadBranding)
  branding when no custom brand logo / site_url is configured: the link defaults to
  https://dokos.io and the logo to /assets/frappe/images/dokos-logo.png. Both are plain
  Jinja fallbacks with no @dokos marker, so the espresso email redesign (frappe#41026)
  reverted them to Frappe's (frappeframework.com / frappe-framework-logo.svg) — a Mode-B
  clobber that renders fine but ships Frappe branding on a dokos email. Restored +
  re-tagged inline with a {# @dokos #} marker.
- EMail.make encodes the Subject with email.header.Header (a2140d2d0aa, policy.SMTP):      -> email_templates.py (TestDokosEmailSubjectHeader)
  upstream dropped Header, so the port of frappe#48155 removed its import and left the
  fork's Subject line with an undefined name (NameError on every outgoing email).

Fieldtypes (fork-only "Block Editor" control)
- "Block Editor" stays selectable: present in the fieldtype Select options of         -> HERE (TestDokosBlockEditor
  DocField, Custom Field and Customize Form Field, and in                                  Fieldtype)
  frappe.model.data_fieldtypes. The Attachment Gallery port #40781 replaced all
  three options lists with upstream's (adding "Attachment Gallery") and silently
  dropped "Block Editor" — a JSON options list carries no @dokos marker. The Python
  tuple and model.js (`// @dokos`) kept it, so the type would render but be
  impossible to pick in any field-type picker (and the next typing regeneration
  would drop it from the DF.Literal blocks).
- "Block Editor" stays in version.get_diff's blacklisted_fields, so its JSON is        -> HERE (TestDokosBlockEditor
  compared and logged raw, never through get_formatted. The Ignore Versioning port         Fieldtype)
  #42624 copied upstream's list verbatim and dropped it (Mode B, no marker).
  Restored + tagged `# @dokos`.
- "Block Editor" keeps a column type in the type_map of MariaDB and Postgres. The       -> HERE (TestDokosBlockEditor
  PyMySQL removal port #47981 replaced mariadb/database.py with upstream's                Fieldtype)
  mysqlclient module, which never had the entry: a Block Editor field gets no column.

Form sidebar attachments (configurable attachments folder) — JS, source-read guard
- Attachments.new_attachment() uploads into frappe.boot.attachments_folder (the       -> HERE (TestDokosAttachments
  File flagged is_attachments_folder; boot.py `# @dokos`), never upstream's                FolderUpload)
  hardcoded "Home/Attachments", which does not exist on a dokos site (v4 patch
  rename_home_and_attachments_folders). The Attachment Gallery port #40781 rewrote
  new_attachment() against upstream and restored the hardcoded literal (stripping
  the `// @dokos` marker) -> every sidebar and gallery-control upload lands in a
  non-existent folder path. Restored + re-tagged with a why-comment.
  The upload-first port !12517 (upstream 0159d3ef) shipped upload_first.js with the
  same literal; restored there too and the guard now reads both uploaders.
- handler.upload_file() adds the desk user's upload `tags` (JSON list) to the new      -> HERE (TestDokosUploadFile
  File (origin 12740efac4). The upstream "add upload file hook" port a684116a94           Tags)
  rewrote the function tail and dropped the `doc.add_tag` loop, leaving `tags`
  parsed but unused (ruff F841). Restored + tagged `# @dokos`.

Migrations (patches.txt fork patch block)
- patches.txt keeps the dokos [pre_model_sync] block (21 frappe.patches.dokos.* entries     -> HERE (TestDokosPatchesTxt)
  wrapped in `# @dokos` markers). The List Layout port #40105 added two rename_list_*
  patches right above the block; its merge commit d4e735367d resolved the conflict by
  deleting the entire dokos block -> a fresh install / migrate silently skips every dokos
  pre_model_sync migration. Restored verbatim from the PR head.
- patches.txt keeps its fork-specific [post_model_sync] tail (workspace sidebar migration,   -> HERE (TestDokosPatchesTxt,
  SQLite sequence table, notification-log backfills). These carry no `# @dokos` marker —        test_dokos_post_model_
  they look like plain upstream v16_0 entries — so the if_owner port #40291 (commit             sync_patches_present)
  b0a3f28f28) deleted seven of them as collateral while appending its own single patch to
  the tail, and also stripped the file's trailing newline. A fresh migrate would never build
  the workspace sidebar nor create the SQLite sequence table. Restored + now guarded.
- patches.txt keeps its `# @dokos`-tagged remove_orphan_navigation_records entry at the      -> HERE (TestDokosPatchesTxt,
  tail of [post_model_sync] (must run after migrate_workspace_sidebar_to_workspace so it        test_dokos_post_model_
  sees the folded state). The post_fixture_sync port (#42106, commit ec543ecfe6) appended        sync_patches_present,
  its new `[post_fixture_sync]` section header in place of this tagged block instead of          test_dokos_patch_
  after it, and also stripped the file's trailing newline -> a fresh migrate silently skips      markers_present)
  cleaning up orphan navigation records. Restored verbatim + strengthened the marker-count
  guard from >=4 to >=6 (it previously tolerated exactly this loss).
- patches.txt must name every patch module that exists under frappe/patches/. The          -> HERE (TestDokosPatchesTxt,
  automation-engine port (MR !10993, commit 717364bb25) appended its own dedup-key patch        test_every_patch_module_
  by *overwriting* its two neighbours (backfill_social_login_key_trust_flags,                   on_disk_stays_listed)
  seed_naming_rule_series); a later commit then dropped its own line too, leaving both
  modules on disk and named nowhere — importable, green on migrate, never executed.
  Restored both; the guard is now derived from the tree instead of a literal list, so the
  next overwritten neighbour fails without anyone having to add it here first.
  Caught again by the S3 blob cache port (#46494, MR !12822): its -Xtheirs resolution
  replaced mark_flow_embedding_model with set_default_max_cached_file_size, which a later
  upstream commit removed -> the Flow embedding-model patch was left unlisted. Restored.
  And again by the submission queue timeout port (#47311, MR !13140): its -Xtheirs
  resolution replaced drop_flow_lancedb with a System Settings default `execute:` line,
  which a later upstream commit removed -> the Flow LanceDB cleanup was left unlisted. Restored.

Scheduled jobs (the `# @dokos` entries in hooks.py's scheduler_events)
- Every `# @dokos`-tagged entry in hooks.py's `scheduler_events` must stay registered in a  -> HERE (TestDokosTagged
  bucket and resolve to a callable. The fork's own background jobs are tagged inline in         SchedulerEvents)
  the dict, so a port needing a slot in one of those buckets — written against upstream's
  hooks.py, where the line does not exist — *replaces* the tagged line instead of appending
  after it. Nothing breaks: the function is still on disk and importable, it just stops
  running for ever on every site. The automation-engine port (MR !10993) swapped the fork's
  `integration_request.retry_failed_webhooks` (the only retry path the fork has for failed
  integration requests) for its own `drainer.purge_queue` in daily_maintenance. Restored,
  and the guard now derives its expectation from the file so a newly tagged job is covered
  the moment it is written.

Permissions (the fork-only `mask` right at permlevel > 0)
- `mask` is a Dodock-only DocPerm right (origin de9df47c95): a DocField flagged `mask` is    -> HERE (TestDokosMaskRight
  blanked out unless the user's role holds `mask` at that field's permlevel                      SurvivesPermlevelCollapse)
  (Meta.get_masked_fields -> get_permlevel_access(permission_type="mask")). It is absent
  from upstream's `std_rights`, so nothing upstream knows it exists. The if_owner port
  #40291 clears `if_owner` above permlevel 0 (correct) and then collapsed the resulting
  duplicate rows by *exact value equality* — but two level-N rows for one role routinely
  differ by exactly one right (granting `mask` to owners is precisely that shape), so both
  survived the dedup and then collided in check_double() once if_owner was equalized ->
  ValidationError "Only one rule allowed with the same Role, Level and If Owner" made the
  DocType unsaveable and would fail `bench migrate`. Fixed by unioning the group's rights
  (access-preserving: get_permlevel_access already ORs each right across rows), matching
  what the clear_if_owner_above_permlevel_zero patch does to the stored data.
- `frappe.app_state` is a Dodock-only module: get_module_permission_query_conditions()      -> HERE (TestDokosDisabledApp
  hides records whose `module` belongs to a disabled module, and                                QueryConditions)
  get_app_permission_query_conditions() does the same by `app` field (Desktop Icon).
  hooks.py `permission_query_conditions` is their *only* registration point, so a dropped
  entry is silent — the disabled app's DocTypes/Workspaces/Print Formats/Client Scripts
  simply reappear in the desk. The #41633 port ("add hooks for perm. chks for doc. follow")
  needed a two-line hooks.py addition but replaced the tail of the dict wholesale and took
  all eleven fork entries with it (Mode A; also "Scheduled Job Type", which has no upstream
  entry either). Restored + `# @dokos` block comment on the group. Guarded as a pair,
  registrations + the callables they name.
- Currency, Email Account, Dashboard Chart Source, Web Template and Help Category              -> HERE (TestDokosSelectGrantPort
  each carry a fork-specific permission/meta row with no `@dokos` marker (DocType JSON has          PreservesFixtures)
  no comment syntax): Currency and Email Account each grant a broad `{"role": "All", ...}`
  read (Email Account also `select`); Dashboard Chart Source and Web Template set
  `translated_doctype: 1` (`# @dokos` in client.py/desk/search.py); Help
  Category keeps `make_attachments_public`, its `links` connection to Help Article, and the
  "list" icon. Upstream #42014 ("grant select on link targets to roles that need them") is a
  small incremental diff on each file (a handful of new `select`-only permission rows), but
  the port applied it as a whole-file re-export of each fixture's *current upstream* content
  instead — silently replacing every one of the rows above with upstream's narrower/absent
  version (Mode A: no marker to grep, nothing throws, `bench migrate` succeeds). Restored all
  five fixtures to keep both the fork's pre-existing rows and the upstream PR's genuine new
  `select` grants.
- User Doctype Permissions report: get_columns() and get_data() share get_perm_types()      -> HERE (TestDokosUserDoctype
  (PERM_TYPES + custom `Permission Type` records, upstream 0630193939). The late port of         PermissionsReportColumns)
  9855fd045a (2025 upstream commit applied as a whole-file snapshot) deleted the helper and
  reverted get_data() to bare PERM_TYPES, leaving the get_columns() call -> NameError on
  every run (surfaced as F821 in the ft-pr-43173 / !11160 diagnostics). Restored upstream's
  helper; guarded by running the report and checking custom types reach columns and rows.
- User / Module Profile `all_modules` onload: `{name, label}` rows from the modules     -> HERE (TestDokosBlockableModulesFromWorkspaces)
  of the workspaces + custom modules + already-blocked modules (port #43881)
- Dashboard Chart has_permission() also accepts read on `parent_document_type`, so a     -> HERE (TestDokosDashboardChart
  chart on a child table is readable through its parent (origin 74875fe3725, `# @dokos`)      ChildTablePermission)
  — matching the list query. The per-request cache port #45218 (!12260) took upstream's
  `document_type`-only check: such charts listed but failed to open for non-System Managers.
- create_dashboard_settings() inserts with `ignore_if_duplicate=True` (origin cf7369f71ac),  -> HERE (TestDokosDashboardSettings
  so two pages loading at once do not raise DuplicateEntryError. The permission-hook port        ConcurrentCreate)
  #45732 (!12387) took upstream's insert and dropped the flag.

List view switcher (view dropdown + saved layouts) — JS, guarded via source-read tests
- The header control shows the *active saved-layout name* rather than the static view/     -> HERE (TestDokosListLayoutActiveLabel)
  group label (origin 4b61cd0357, "show active filter label on btn when applying saved
  filter"); upstream shows only the view name. The behaviour has been relocated three
  times and must follow the control: `Saved Filters` selector in list_filter.js -> the
  List Filter/List Layout rewrite (#40105) moved it to
  list_filter_menu.update_active_filter_label() -> the espresso-button migration (#40957)
  moved the write into the `.es-button__label` span -> the single-dropdown consolidation
  (#41261) deleted the Saved Layouts inner-group button entirely and folded it into
  ListViewSelect. That last port dropped the method AND its `// @dokos` block; restored as
  ListViewSelect.get_trigger_label() (prefers list_filter.active_layout_label) +
  refresh_trigger(), called from list_filter_menu.js on select/restore. Both re-tagged.
- Date/Datetime column headers carry a period picker (Timespan filter on that column),     -> HERE (TestDokosListView
  fork-only. Its sole behavioural coverage is the `(@dokos)` spec at the end of                PeriodFilter)
  playwright/tests/list_view.spec.js. The #43420 port (!11412) added and then removed an
  upstream test at the end of that file, and its conflict resolution deleted our trailing
  spec along with it (Mode A, on a test file). Restored; the guard checks that the picker
  is wired and that the spec is still there.
  The Cypress -> Playwright port #43757 (!11456) deleted every Cypress spec and took
  upstream's Playwright specs, which carry none of the fork's UI tests (26 dokos-only
  tests and the fork's adaptations in 29 specs). They were ported into playwright/tests/
  and both spec guards (list_view, utils) now read the Playwright files.
- The `Planning` view row is fork-only (origin 5de3acc0e3) and is gated on the doctype's    -> HERE (TestDokosViewSwitcher
  declared views via the fork method frappe.model.get_views_of_doctype (origin 65cba236e0),     PlanningView)
  which is why the old setup_views() was `async`. #41261 rewrote the view table into a
  SYNCHRONOUS get_views() but kept the fork's `condition: available_views.includes(
  "Planning")` with nothing defining `available_views`. The bundle is an ES module (strict
  mode) -> ReferenceError out of get_view_options() on the first open, i.e. the view
  switcher does not open on ANY list view of ANY doctype. Restored by making get_views()
  async over a cached get_available_views() (frappe.ui.Dropdown resolves promise options).
- frappe.views.registerCustomListView() (origin 990b612c42) is a fork-only registry that   -> HERE (TestDokosViewSwitcher
  lets apps add list views; setup_views() merged frappe.views.custom_views into the view       CustomViews)
  table and appended each key to the view modes. #41261's render loop iterates only
  frappe.views.view_modes against a fixed table, dropping the merge — while keeping both
  registerCustomListView and the custom_views lookup in set_current_view(). Nothing
  crashes: registered views stay reachable by URL but vanish from the switcher, so no user
  can reach them. Note registerCustomListView keys BaseList.icon_map by the registered
  LABEL, not the title-cased route key, so the row must resolve through `config.label`.
- setup_dropdown_in_navbar() labels its inner-button group `__(view)` where upstream uses   -> HERE (TestDokosViewSelect
  `__("Select {0}", [__(view)])` — the fork header has no room for the verb. #41261 moved       GroupPlaceholder)
  the method into a "legacy API" block at the bottom of the file and, while relocating it,
  re-pasted the upstream form and dropped the `// @dokos` marker.
- The switcher labels each view with its SHORT name ("List", "Kanban", not upstream's      -> HERE (TestDokosViewSwitcher
  "List View"), origin "feat(ui): Use short label in view picker". The #42189 port (tree      ShortLabels)
  view UI) moved the labels into the shared frappe.views.get_view_label_map() and dropped      + inline // @dokos in
  the fork's short_label_map (Mode A). Nothing crashed: list_saved_layouts and kanban           base_list.js and the
  went red on develop, matching ^List$ / ^Kanban$, and were taken for a broken baseline.       saved-layouts, kanban
  The #43828 port (!11460) then took upstream's whole list_saved_layouts.spec.js and            and report_view specs
  dropped the fork's view_row() helper. Restored the short labels (Planning included),
  re-tagged, and adapted report_view.spec.js to the exact short labels.
- playwright/tests/list_view_column_width.spec.js waits for the settings modal to take     -> HERE (TestDokosListColumn
  focus before typing, and checks the input value (lost keystrokes turned "180" into           WidthSpecFocusWait)
  "150180"). The #43828 port (!11460) took upstream's whole file and dropped both
  (Mode A, on a test file). Restored and tagged.
- playwright/tests/grid_pagination.spec.js runs on the fork's fixture doctype (grid         -> HERE (TestDokosGridPagination
  child_table_1), because Dodock hides Contact's standard phone_nos grid. The #43513 port      SpecFixture)
  (!11760) added upstream's "deletes selected rows from every page" test verbatim, reading     + inline // @dokos in
  cur_frm.doc.phone_nos — undefined on that form (Mode B, on a test file) — and resurrected    the spec
  cypress/integration/grid_pagination.js from an intermediate upstream commit, although
  Cypress left the fork with #43757. Field adapted and tagged, Cypress spec deleted.
- Not guarded: the dodock SCSS rules keying off `.view-actions` (list.scss dropdown-menu
  icon alignment, page.scss flex) are now dead — #41261 removed the `.view-actions` wrapper
  that base_list.js used to insert and appends the switcher straight into `.custom-actions`
  / `.custom-mobile-actions` (which page.scss already flexes). The new control is an
  es-dropdown with different markup, so the old rules have no new target to move to.

Kanban board (JS, guarded via source-read tests)
- The Kanban `store` is a module-level singleton shared by every board instance (vuex       -> HERE (TestDokosKanban
  until the pinia port #41170; its `watch_store()` adapter keeps vuex-watch semantics),         WatcherTeardown)
  so a store watcher outlives the board that registered it. Two fork commits fix the leak:
  9c8e3aac3e added `self.unwatchers` + the per-column `self.unwatch` handle, and 8a5d1abc87
  added the module-level `active_board` so an *abandoned* board (re-render / board switch)
  is torn down too. None of it is marked, and upstream has no equivalent. The pagination
  port #40343 rewrote the region against upstream's copy: it resurrected upstream's pre-fix
  `columns_unwatcher` and dropped `let active_board`, `self.teardown()`, the column teardown
  in make_columns() and the column's `self.unwatch` — while KEEPING the
  `active_board && active_board.teardown()` call site. The bundle is an ES module (strict
  mode), so reading the undeclared `active_board` is a ReferenceError on the FIRST init() ->
  the Kanban board does not render at all. Restored + re-tagged.
- An unset column indicator falls back to *beige*, not upstream's gray: `Beige` is the      -> HERE (TestDokosKanban
  default of Kanban Board Column.indicator, a fork-only entry in that field's options,          IndicatorDefault)
  and `--bg-beige` is a dodock token (origin d3260d1bf0). #40343 added three NEW default
  sites all written against upstream (`|| "gray"`): map_kanban_board_columns(), the
  make_columns() fast path and apply_column_indicator(). The pre-existing `|| "beige"` kept
  its `// @dokos` marker and so passed a marker grep — but map_kanban_board_columns() runs
  UPSTREAM of it and coerces the value to "gray" first, leaving the marked line inert. This
  is the Mode-B shape worth remembering: the marker survives, the behaviour does not.
- `beige` is a first-class indicator COLOUR PAIR (--bg-beige + --text-on-beige) and an       -> HERE (TestDokosKanban
  entry in $indicator-colors (common/indicator.scss AND desk/dark.scss), not merely a            IndicatorDefault)
  background token. #41807 stopped tinting the kanban column with `--bg-<indicator>` and
  renders a `.kanban-col-dot indicator <indicator>` dot instead; that mechanism only paints
  colours enumerated in $indicator-colors, which upstream has no reason to extend with the
  fork-only beige. Left alone, the fork's DEFAULT column indicator becomes an invisible
  transparent dot (and so does the Beige swatch in the column colour dropdown).

Bench CLI commands (translate)
- frappe.commands.translate keeps `cleanup-translations` (--app/--lang, APP_MAPPING       -> HERE (TestDokosTranslateCommands)
  fork app-name mapping) distinct from the deprecated `import-translations` stub. The
  click.Path argument port #40202 clobbered the cleanup_translations decorator into a
  second `@click.command("import-translations")`; since bench keys commands by name
  (bench_helper.get_app_commands: ret[command.name] = command), the duplicate silently
  overwrote the stub and removed `cleanup-translations` from the CLI. Re-tagged inline
  with a why-comment in frappe/commands/translate.py.
- frappe.commands.site does not define the upstream `migrate-to` command: the fork       -> HERE (TestDokosNoFrappeCloudMigrateCommand)
  deleted frappe.integrations.frappe_providers.frappecloud, so its migrator import can
  only raise. The Whoosh-search removal port #43318 resurrected it from hunk context when
  moving `build-search-index` next to `migrate` (Mode A, latent until re-registered).

Parallel test runner (frappe.parallel_test_runner)
- run-parallel-tests splits shards by `<app>/tests/test_durations.json` when the app      -> HERE (TestDokosParallelShardsByRecordedDuration)
  ships one, through get_test_durations() (15475076bd6). The frappe#46522 port (!12657)
  replaced the function with upstream's report_flaky() in a conflict and left its call
  in get_test_file_list() (Mode A: NameError on every parallel run); restored.

Test runner coverage config (frappe.coverage)
- CodeCoverage honours the tested app's own `[tool.coverage]` table via                    -> HERE (TestDokosAppCoverageConfig)
  get_app_coverage_config() (`# @dokos`). FRAPPE_EXCLUSIONS — the list that drops
  `*/tests/*` — is applied only when the app under test *is* frappe, and the explicit
  `omit=` passed to Coverage() overrides the config file instead of merging with it, so
  no other app could opt out: every one of them reported its own test code, patches and
  declarative config (hooks.py) as production coverage. Two details are load-bearing and
  guarded: app patterns are anchored to the app dir (coverage.py absolutizes non-wildcard
  patterns against the cwd, i.e. the bench), and a pyproject with no `[tool.coverage]`
  table must yield no config_file (Coverage() raises ConfigError on a specified file that
  sets nothing — the case for nearly every app). A port of frappe/coverage.py that drops
  this silently inflates every app's reported percentage again.

Test-service-aware test skips (ft-pr-42506, frappe.tests.utils.test_capabilities)
- test_auto_repeat.py's test_next_schedule_date `@unittest.skipIf(getdate(nowdate())...)`  -> HERE (TestDokosAutoRepeatTest
  (fork-only leap-day guard, no upstream equivalent) calls nowdate() at class-definition       ModuleImports)
  time. The service-annotation port replaced the `from frappe.utils import add_days,
  add_months, getdate, nowdate, today` line with upstream's `...getdate, today` (upstream's
  file never imports nowdate), dropping the name the skipIf still calls -> NameError
  importing the whole module, which also aborts unrelated test runs that need AutoRepeat
  as a global test-record dependency. Restored the import + tagged the skipIf `# @dokos`.
- rq_job's `test_multi_queue_burst_consumption_worker_pool` carries                        -> HERE (TestDokosRQJobWorkerPool
  `@unittest.skip("@dokos: Not working in CI")` (worker-pool burst mode unsupported in         StaysSkipped)
  dokos CI runners). The port replaced that skip decorator outright with
  `@requires_test_service(TestService.BACKGROUND_WORKER)` instead of stacking both,
  resurrecting a test dokos deliberately disabled. Restored the skip stacked above the
  service decorator.
- test_frappe_client.py's test_update_child_doc `@unittest.skip("Skipped in CI")  # @dokos`  -> HERE (TestDokosFrappeClientTest
  (Event Participants has another shape in dokos) is evaluated at class-definition time.       ModuleImports)
  The FrappeException remote-error port (ft-pr-42644, #42644) took upstream's import block,
  which never imports unittest, dropping the name the skip still uses -> NameError importing
  the whole module (every FrappeClient test, including the port's own new ones). Restored
  the import, tagged `# @dokos`.

Translation (frappe.utils.translations._())
- _() keys contextual translations `message:::context`, where upstream uses a single         -> HERE (TestDokosTranslation
  colon (`# @dokos`). `:::` is the fork-wide separator: translate.py writes it when it          ContextKey)
  loads the .po/.mo catalogs (get_all_translations, get_messages_from_*) and translate.js
  looks it up client-side. A port that "simplifies" _() back to upstream's `:` misses every
  contextual entry and silently falls back to the context-free translation.
- The `js_extend_translations` jinja global (frappe/utils/jinja_globals.py) inlines the      -> HERE (TestDokosJsExtend
  web translation catalog into the rendered page; upstream instead fetches                     Translations)
  frappe.translate.get_boot_translations from the browser, so the function has no upstream
  counterpart. base.html and web_form/templates/web_list.html call it. The rtl-layout port
  #41748 rewrote jinja_globals.py's is_rtl() from the upstream file and deleted the whole
  function with it while both call sites stayed — Mode A: imports fine, then every website
  page render raises a jinja UndefinedError. Restored + tagged with a `# @dokos:` why-comment.
- Message extraction (frappe/gettext/extractors/) carries four fork-only additions that      -> HERE (TestDokosGettext
  upstream has no counterpart for. They are module-level code with no call site outside         Extractors)
  the package, so a port that rewrites one of these files from the upstream blob drops
  them silently: nothing raises, the catalog just loses the strings.
    * utils.extract_messages_from_actions + its use in doctype.extract — DocType
      `actions[].label` is translatable (upstream extracts `links[].group` only).
    * utils.NOT_TRANSLATED_DEFAULT_VALUES — a DocField `default` IS extracted, except for
      the sentinels "0"/"1"/"Today"/"__user"/"[]"/"{}" (upstream extracts no default).
    * workspace.extract keys the Workspace name off `title`, upstream off `label`.
    * workspace.extract yields header/paragraph content through strip_html_tags(), so the
      msgid is plain text, not the raw HTML upstream emits.
    * dashboard_chart.extract also yields the document `name`; update_po keeps its
      `keep_obsolete` argument; babel_extractors.csv keeps the ui/src .vue/.ts lines
      (TestDokosGettextPortSurvivors; ft-pr-48341 dropped all three).
  Known defect, left alone (needs a human decision): the second, `# @dokos`-tagged
  header/paragraph block in workspace.extract has its `yield` indented inside the `else`
  of the ASCII-match branch, so it emits nothing when the text matches `[\u0000-\u007f]+`
  and a duplicate of the first block otherwise. Fixing the indentation changes extracted
  catalog content, which is beyond restoring a pre-port status quo.
- The python extractor (gettext/extractors/python.py) reads the message context off the
  parsed AST — the `context` keyword, else the third positional arg of `_()`/`_lt()` —
  instead of guessing it from babel's flattened argument values. Upstream #40597/#43103;
  the file is byte-identical to upstream and carries no fork divergence. Do not "simplify"
  it back to a per-line heuristic: `_("msg", lang="de")` and `_("msg", context="ctx")` look
  identical to babel, and the fork's frappe.translate.extract_messages_from_python_code
  relies on the pgettext funcname this wrapper emits.
- NOT a specificity (do not restore): gettext/translate.py csv_to_po() carried a `# @dokos:    (superseded, guarded by
  Improved CSV migration` block (40c2524d4ba) writing a fresh `catalog2` of CSV rows only.     gettext/test_translate.py
  It cloned POT entries, so any CSV string already in the POT lost its translation.            test_migrate_csv_to_po*)
  Upstream #44726 (ft-pr-44726) fixes the same migration properly: load the existing PO,
  merge the POT, fill empty strings from the CSV, write that catalog. The -Xtheirs port
  left the `catalog2` line behind and wrote the empty catalog; it was removed.
- NOT a specificity (do not restore): _() used to carry a `# @dokos: Fix language detection
  for request` branch resolving the language via get_user_lang() when `frappe.local.lang`
  was unset. It was unreachable — init() always sets both local.lang (`conf.lang or "en"`)
  and local.session, and nothing ever unsets them, which is why the dangling get_user_lang
  left behind by #33283 never raised in production. Requests get their language from
  auth.set_lang()/Session.resume; background jobs get it from set_user_lang(job.user) on the
  first _() (upstream #40637). Reverted to upstream's `lang or "en"`.
- The `Check` fieldtype reads "Case à cocher" in French in every fieldtype Select         -> translations.py
  (dodock#112). controls/select.js translates options in the context of the field's         (TestDokosFieldtypeCheck
  parent DocType, so frappe/contextual_translations.py + fr.po carry a `Check` entry for      TranslatedAsCheckbox)
  DocField, Custom Field, Customize Form Field, Report Column, Report Filter, Web Form
  Field and Web Template Field. Without one, the lookup falls back to the context-free
  "Check", which ERPNext's fr catalog translates as "Chèque" (Customize Form showed it).
- Names of translated DocTypes are translated with their DocType as context (`# @dokos`):  -> translations.py
  desk/search.py (filter_translated, relevance_sorter, build_for_autosuggest), client.py      (TestDokosTranslated
  validate_link_and_fetch, reportview export (`translation_context`), dashboard_chart         DoctypeNameContext)
  group-by labels, and link.js / formatters.js / list_view.js. Upstream passes no context.
  It lets ERPNext ship `msgctxt "Mode of Payment"` "Check" -> "Chèque" (the US cheque
  Mode of Payment) without forcing "Chèque" on every other "Check". _() and __() fall back
  to the context-free entry, so names without a contextual translation are unaffected.
  Both search_widget paths (standard and custom `query`) must pass the context to the
  filter and the sort: port #44448 (`if txt:` sort guard) took upstream's context-free
  calls at both call sites; the helper-level tests alone did not see it.
  Port #48340 (!13614) took upstream's context-free dashboard_chart group-by call (Mode A).
  The combobox port #42733 moved both call sites into page_translated() and dropped the
  context again; page_translated() now takes the DocType (`# @dokos` in search.py).
  Port #43751 replaced page_translated() with filter_translated(get_values) and
  get_translated_relevance() without a context; both take the DocType as `context` again.
  Port #48298 (MR !13582) also matches the untranslated name; it took upstream's context-free
  signatures (TypeError at both call sites). The three helpers take `context` again.

Connected App / OAuth (token refresh resilience + Google offline access)
- ConnectedApp.get_active_token() degrades gracefully when an expired Token Cache has   -> test_connected_app.py
  no stored refresh_token: it logs the actionable title "Token Refresh Error: no          (TestConnectedApp,
  refresh token stored" and returns None instead of letting oauthlib raise, so the         integrations/doctype/
  email scheduler's connection handler can auto-disable the account (origin: dokos          connected_app/)
  graceful-degradation feature). The concurrency port #40399 wrapped the refresh in a
  filelock and dropped the whole `if not refresh_token:  # @dokos` block; a bare except
  still returned None but logged only a generic "Token Refresh Error" traceback, losing
  the actionable guidance. Restored inside the lock + re-tagged; guarded by
  test_get_active_token_without_refresh_token (asserts the specific Error Log title,
  scoped to the app's per-test name so a stale log can't pass it).
  Recurrence: #44677 (Frappe Cloud relay refresh) dropped the block again, plus the
  `urlparse` import that is_google_app() needs and the explicit `refresh_token=` argument.
  Restored ahead of the relay/oauthlib branch so both paths get it.
- The Google offline-access defaults (access_type=offline / prompt=consent injected      -> test_connected_app.py
  for Google Connected Apps, in validate() and get_authorization_query_params(); # @dokos)  (test_google_offline_*,
  survive in connected_app.py, but #40399 deleted their two regression tests. Restored.     test_authorization_*)
- tearDown's `time.sleep(2)  # @dokos` (lets the live OAuth server settle between tests)  -> test_connected_app.py
  survived but #40399 removed its `import time` -> NameError in *every* test in the file.    (inline import time # @dokos)
  Restored the import.
- The #42935 port (write check on get_openid_configuration) deleted the three @dokos     -> HERE
  tests above again while resolving the test-file conflict. This was the second clobber      (TestDokosConnectedAppForkTests)
  after #40399. Restored. A guard outside test_connected_app.py now checks that they exist
  and checks the Google offline-access params directly.

OAuth2 provider (endpoints, token storage, M2M grant, consent screen)
- frappe/integrations/oauth2.py must import cleanly.  The #40770 port cherry-picked        -> HERE (TestOAuth2ModuleImports)
  upstream commits that `import get_oauth_token_hash`, but the commit *defining* it
  (upstream ca7d104bca "fix(oauth): hash bearer tokens at rest") was never ported. The
  dangling import is evaluated at module import time, so it raised ImportError and took
  down *every* OAuth2 endpoint on the fork — authorize, get_token, revoke_token,
  openid_profile, introspect_token, register_client and the .well-known metadata routes.
  Fixed by porting the missing feature (below), not by deleting the import.
- OAuth Bearer Tokens are stored hashed at rest (sha256): `before_insert` digests         -> HERE (TestOAuthBearerTokenHashing)
  access_token/refresh_token, autoname moved from `field:access_token` to `hash` (the         + test_oauth_bearer_token.py
  row was previously *named* after the plaintext token), and every lookup in oauth.py /        + patches/v16_0/
  auth.py / oauth2.py hashes the incoming token first. Ported from ca7d104bca with the           hash_oauth_bearer_tokens.py
  migration patch for existing sites. Reverting any single lookup to a plaintext/`name`
  filter silently stops resolving tokens -> "invalid token" on live integrations.
- The `@dokos` machine-to-machine `client_credentials` grant (Dokops Bridge Proxy) in     -> HERE (TestDokosClientCredentialsGrant)
  OAuthWebRequestValidator.validate_grant_type: verifies the client secret itself with
  hmac.compare_digest (authenticate_client only *loads* the client, it does not prove
  secret possession) and binds the issued token to the client's configured service user.
  Upstream allows only authorization_code / refresh_token, so any rewrite of
  validate_grant_type will drop this branch. #42501 briefly moved the check into
  authenticate_client and #42662 reverted it, so the check here is load-bearing again;
  a guard asserts authenticate_client still does not prove secret possession. The branch
  also owns `import hmac` in frappe/oauth.py — the #42662 revert deleted it, because the
  upstream fix it reverts had added the same line this fork already carried, which left
  every M2M token request raising NameError.
- The Resource Owner Password Credentials grant stays closed (upstream #42692, ported      -> HERE (TestDokosClientCredentialsGrant)
  clean): "password" is out of validate_grant_type's allow-list *and* validate_user
  rejects unconditionally — oauthlib calls validate_user before validate_grant_type, so
  the allow-list alone does not close ROPC. Both live in the same method the fork rewrote
  for client_credentials, and this area churns (#42501 moved the secret check, #42662
  reverted it); a revert or an M2M edit that restores the old return statement hands ROPC
  back to every OAuth Client, bypassing MFA, SSO and the fork's auth hooks. ClientCredentials-
  Grant never calls validate_user, so rejecting there cannot break the Bridge Proxy.
  frappe/oauth.py must also stay free of the `from frappe.auth import LoginManager` import,
  which existed only for that grant.
- The OAuth consent screen translates the app name and each requested scope               -> HERE (TestDokosOAuthConsentTranslation)
  (`_(client_id)`, `_(detail.title())`; origin 9a9d4b9b04 "Translate OAuth confirmation       + inline {# @dokos #} in
  details" — upstream renders both raw). Carried no marker, so the #40770 espresso               templates/includes/
  rewrite of the whole template preserved it only by luck. Re-tagged inline.                     oauth_confirmation.html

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
- background_task.py keeps the `_stop_task(task)` helper that `stop_task` delegates to.     -> background_jobs.py (TestDokosStopTaskHelper)
  cancel_email_group_sync imports it to stop a mailing-list sync without the owner /
  allow_user_cancellation checks (origin bfa0182e2aa). The port of upstream #43507
  (ft-pr-43507, MR !12321) resolved to upstream's single stop_task and deleted the helper.
  Restored it, with upstream's handle_internal_doctypes() call inside.
- enqueue(deduplicate=True) without job_id throws "`job_id` parameter is required ..."     -> background_jobs.py (TestDokosDeduplicationJobIdMessage)
  (dokos fixed upstream's "paramater" typo, f6ad672fc79), the msgid fr.po translates.
  The port of #45840 (!12482) put the typo back, so the French text was lost.

Automation Flow (Date Based repeat rule)
- Automation Flow.rrule repeats a Date Based trigger: the document's date, shifted by the    -> frappe/automation_engine/tests/
  offset, starts an RRULE (frappe/automation_engine/recurrence.py). _queue_date_rule()          test_scheduler.py (TestDateBasedRepeat)
  hands rules with an rrule to _due_repeat_names() and adds "occurrence" to the payload;
  _date_based_rules() must read the rrule column. The form edits it with the calendar's
  RecurrenceButton (exposed as frappe.RecurrenceButton, with a field_map). An upstream
  rewrite of the Date Based sweep that drops the dispatch fires repeated rules only once.

Automation Flow (Trigger Notification)
- Trigger Notification (frappe/automation_engine/actions/notification.py) is in            -> frappe/automation_engine/tests/
  CORE_ACTIONS. It calls evaluate_alert(doc, notification, "Automation", extra_context=...),     test_trigger_notification.py
  which passes `extra_context` to Notification.send(); send() adds it to the template
  context as `automation` (payload, steps). Notification.event has the option "Automation"
  (sent only by flows). A port of evaluate_alert()/send() that drops the kwarg breaks every
  flow-sent notification. The patch move_repeating_notifications_to_automation_flows
  replaced the former Notification.repeat fields with Date Based flows.

Automation (Auto Repeat)
- Auto Repeat fills its own title field: the DocType declares                            -> HERE (TestDokosAutoRepeatReferenceTitle)
  `"title_field": "document_title"` and `validate()` calls the fork-only
  `get_reference_title()` to track the reference document's title. Upstream has neither
  the field nor the method. The PR #42604 permission port (ft-pr-42604 / MR !10872)
  rewrote the head of validate() against upstream's copy and, in the hunk that inserted
  `validate_reference_permission()`, dropped both the call and the method definition
  (Mode A, untagged). Nothing crashes — every Auto Repeat just renders untitled in list
  views, link fields and breadcrumbs. Restored + tagged. The PR #47228 port (MR !13068)
  dropped the call again; restored.
- Auto Repeat's Check field is `submit_after_creation`; upstream renamed it to           -> HERE (TestDokosAutoRepeatSubmitAfterCreation)
  `submit_on_creation` and the fork did not follow. The JSON, auto_repeat.js
  (toggle_submit_after_creation), the generated DF.Check annotation and
  make_new_document()'s `# @dokos` submit line all use the fork name. The same port
  carried upstream's *context* lines in and renamed validate_submit_after_creation ->
  validate_submit_on_creation together with its field read (Mode B). `Document` has no
  `__getattr__`, so `self.submit_on_creation` raises AttributeError — and validate()
  calls it unconditionally, so *every* Auto Repeat save breaks. Restored + tagged.
  The PR #47228 port (ft-pr-47228 / MR !13068) did it again, and its new
  validate_attach_print() read `self.submit_on_creation` too; now every method is checked.
- auto_repeat.json keeps the definition of every field in field_order, `repeat_on_days`  -> HERE (TestDokosAutoRepeatFieldDefinitions)
  (Table of Auto Repeat Day) included. The PR #47228 port (MR !13068, `-Xtheirs`)
  replaced that last field definition with upstream's `attach_print`; field_order and
  AutoRepeatScheduler still used it (Mode A, untagged JSON). Restored.
- create_documents() records an `Auto Repeat Log` (a fork-only DocType) on both          -> HERE (TestDokosAutoRepeatLog)
  notification branches — the per-assignee loop and the single-document `else` — each
  line tagged `# @dokos`. The same port added upstream's owner-permission guard at the
  top of that `try:` block and deleted the `else` branch's
  `self.add_auto_repeat_log(new_docs)` while leaving the loop's copy (Mode A, asymmetric:
  the branch lost is the common one, taken whenever
  generate_separate_documents_for_each_assignee is off, so history silently stopped being
  recorded for ordinary schedules while the marker count still looked nearly right).
  Restored. The frappe#48394 port (!13636) dropped the same `else` line again in its
  deadlock-retry hunk; restored.
- Auto Repeat's shipped DocPerms grant `System Manager` and nothing else.              -> HERE (TestDokosAutoRepeatRoleFixture)
  Upstream's auto_repeat.json also grants `Accounts Manager` and `Accounts User`, ERPNext
  roles Dodock does not ship; a29ac30640 ("Remove Dokos specific roles") stripped them.
  Re-importing upstream's JSON hands every "Accounts User" full rights on every Auto
  Repeat (Mode B, untagged, invisible in a Python diff). It bites the other way too:
  PR #42682's (ft-pr-42682 / MR !11125) new reference-permission tests assert
  `has_permission("Auto Repeat", "write"/"delete", user=...)` as a *precondition*, which
  upstream's fixture grants and the fork's does not — both failed on dokos until
  create_user_without_reference_access() was taught to grant the role explicitly
  (grant_auto_repeat_access() in test_auto_repeat.py, tagged, dropped again in
  tearDownClass because every test in that file commits).
- on_trash() purges the record's `Auto Repeat Log`s (fork-only DocType) with              -> HERE (TestDokosAutoRepeatOnTrashPermissionOrder)
  `force=True`. PR #42682 added `validate_reference_permission()` as on_trash()'s *first*
  statement, so a refused delete stops before that purge. The two only coexist safely in
  that order — a later port that reproduces upstream's on_trash and re-appends the fork's
  cleanup above the check, or slides the check down next to the unlink it guards, makes a
  denied delete destroy the auto repeat history first, irrecoverably. Ordering guarded.
- Auto Repeat keeps the names its fork-only code calls at runtime: the                  -> HERE (TestDokosAutoRepeatRuntimeBindings)
  `add_auto_repeat_log()` method (called by both `# @dokos` lines in create_documents())
  and the add_months / add_years / add_to_date / cint / get_first_day / get_last_day
  imports AutoRepeatScheduler uses. The PR #44189 port (ft-pr-44189 / MR !11793,
  `-Xtheirs`) deleted the method and those imports, and did not import upstream's
  month_diff / relativedelta (Mode A). The module imports fine, then every scheduled run
  raises NameError/AttributeError and create_documents() disables the Auto Repeat.
  Restored; method re-tagged.

Automation Flow (data actions)
- Run Report and Read Number Card (frappe/automation_engine/actions/data.py) are core        -> frappe/automation_engine/tests/
  actions: actions/base.py `_iter_action_classes()` yields DATA_ACTIONS after CORE_ACTIONS.      test_data_actions.py
  render_context() exposes `steps` (earlier step outputs) to Jinja, so a message can use
  `{{ steps.<key>.html }}`. SendNotification.requires_document is False: a Scheduled or
  Manual flow emails a digest; the System channel still needs a Document Type.
- Auto Email Report's period logic is the module function get_period_date_range(), shared   -> frappe/automation_engine/tests/
  with Run Report; get_half_year_start() returns 1 July of the current year (upstream adds       test_data_actions.py
  a year). The auto_email_report.html footer shows the settings link only when one is given.

Log storage (SQLite log database, #43000)
- Route History, Activity Log, Error Log, Access Log and Web Page View keep their rows in    -> HERE (TestDokosLogReaders
  the SQLite log database since #43000 (ft-pr-43000). Upstream readers were rewritten;         UseTheLogDatabase)
  the dokos-only ones were not: route_history.daily_visits() (frecency ranking behind
  frequently_visited_links, read at boot) and the User Connections report kept querying
  frappe.qb, i.e. the site database, which no longer gets the rows (Mode B — both returned
  nothing). The port also dropped the frecency constants, the CalendarDate/Count import and
  the DeskViews TYPE_CHECKING import (Mode A — NameError in boot). Restored + re-tagged;
  daily_visits reads log_table()/get_log_db(), User Connections counts logins per user in
  the log database and folds them into user types from frappe.db (no cross-database join).
- Data Retention Policy's DataAnonymizer writes through connection_for(doctype), so an     -> test_data_retention_policy
  Activity Log / Access Log policy anonymizes the rows where they now live. It used          (test_activity_log_
  frappe.db.set_value, which after #43000 updated nothing (Mode B). Its tests backdated and   anonymization)
  checked log rows through frappe.db too, so the deletion test passed vacuously.
- Website Analytics formats chart labels with global_date_format and translates dataset     -> HERE (TestDokosWebsite
  and summary names with _(). The #43000 port took upstream's import block and dropped       AnalyticsLabels)
  both imports while the code still used them (Mode A — NameError). Restored + tagged.
- Route History frecency (score_visits, visit_key draft folding, _is_permitted_link,     -> route_history.py
  frequently_visited_links) had its tests in test_route_history.py. The #44774 port          (TestDokosFrecency*,
  (ft-pr-44774, `-Xtheirs`) replaced that file with upstream's deferred_insert tests and     TestDokosFrequently
  dropped the `Count, Date` import daily_visits() uses (Mode A — NameError at boot).          VisitedLinks)
  Import restored + tagged; the frecency tests moved here so the next port of that file
  cannot delete them.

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
  Retired by the Cypress -> Playwright port #43757 (!11456): the Cypress spec is gone and
  playwright/tests/file_uploader.spec.js waits for the dialog to be visible instead of
  sleeping, so there is no blind wait left to protect.

File manifest — which sub-module guards each domain (all under frappe/tests/dokos_specificities/):
  desk_ui.py           -> TestDokosAboutDialogBranding,
                          TestDokosGridPaginationSpecFixture,
                          TestDokosSetupWizardSlideApi, TestDokosSlidesEngine,
                          TestDokosSetupWizardTranslateButtons,
                          TestDokosSetupWizardTimezone, TestDokosGridRowSpecificities,
                          TestDokosListLayoutActiveLabel, TestDokosListPagingAreaLayout,
                          TestDokosGanttViewSpecificities,
                          TestDokosListViewPeriodFilter,
                          TestDokosGetFormLinkEmptyGuard,
                          TestDokosLinkClearButtonFocusable, TestDokosLinkClearSettingHidden,
                          TestDokosKanbanWatcherTeardown,
                          TestDokosKanbanIndicatorDefault, TestDokosDeskTheme,
                          TestDokosDeskBundleJs, TestDokosWebsiteBundleScss,
                          TestDokosAttachmentsFolderUpload,
                          TestDokosViewSwitcherPlanningView, TestDokosViewSwitcherCustomViews,
                          TestDokosViewSelectGroupPlaceholder,
                          TestDokosViewSwitcherShortLabels,
                          TestDokosListColumnWidthSpecFocusWait,
                          TestDokosDesktopIconArgumentShape, TestDokosChartWidgetForkMethods,
                          TestDokosOnboardingStepLanguage,
                          TestDokosLinkPreviewFollowsTheElement,
                          TestDokosAwesomeBarSearchMemory, TestDokosAwesomeBarSearchForIcon,
                          TestDokosFormBuilderOptionsMaxHeight,
                          TestDokosFilterPanelPortSpecificities,
                          TestDokosFormBuilderContainerBackground,
                          TestDokosPageMenuItemDescription,
                          TestDokosCalendarSystemDatetimeEnglish,
                          TestDokosPhoneNotificationsTabContext,
                          TestDokosServerScriptDisabledFormReadOnly, TestDokosTrimTableSingleHandler
  auth.py              -> TestDokosOAuthHeaderAuth, TestDokosSignUpNameContract, TestDokosUpdatePasswordExpiredLink,
                          TestDokosRevokeApiKeys,
                          TestDokosPasswordChangedNotification,
                          TestDokosOtpIssuerDefault, TestDokosOtpQrCodeCleanupHomeFolder,
                          TestDokosDodockSocialLoginProvider
  automation.py        -> TestDokosAutoRepeatReferenceTitle,
                          TestDokosAutoRepeatSubmitAfterCreation, TestDokosAutoRepeatLog,
                          TestDokosAutoRepeatRuntimeBindings
  background_jobs.py   -> TestDokosSchedulerLazyImports, TestDokosStopTaskHelper,
                          TestDokosDeduplicationJobIdMessage
  document_runtime.py  -> TestDokosCachedLinkFields, TestDokosFormatValueResilience, TestDokosSafeExecNamespace,
                          TestDokosSubmitLifecycle, TestDokosBootFCFeaturesDisabled,
                          TestDokosPackageReleaseCreatesFolders,
                          TestDokosBootGoogleMapsEnabled,
                          TestDokosDeskSaveEmitsNoTelemetry, TestDokosTelemetryOptOut,
                          TestDokosOnboardingEmitsNoTelemetry,
                          TestDokosAppScreenPermissionCallback,
                          TestDokosAppDataRowIntegrity,
                          TestDokosOutOfRangeIntSerialization,
                          TestDokosSystemSettingsDuringBootstrap,
                          TestDokosSidebarEntryVisibility,
                          TestDokosSidebarItemTypeNormalization,
                          TestDokosLinklessSidebarItemIsDenied,
                          TestDokosDesktopIconSeeding,
                          TestDokosDesktopPageDefaultsToApps,
                          TestDokosDraftNameClientRename, TestDokosDashboardClearsSidebarBase,
                          TestDokosDocumentGetTags, TestDokosRegionalJsHookCountry,
                          TestDokosUploadFileTags,
                          TestDokosHomePageLeavesSetupWizard,
                          TestDokosOverrideFallbackForExtension
  build_manifests.py   -> TestDokosHooksIdentity, TestDokosPackageJson, TestDokosPyprojectToml,
                          TestDokosPatchesTxt,
                          TestDokosTaggedSchedulerEvents, TestRtlControlDirectives,
                          TestDokosThemeGeneratorSilentLogger, TestDokosUiPackageJson,
                          TestDokosStudioUpstreamFormat, TestDokosSbomVendoredLibraries
  cli_commands.py      -> TestDokosTranslateCommands, TestDokosAppCoverageConfig,
                          TestDokosAutoRepeatTestModuleImports, TestDokosRQJobWorkerPoolStaysSkipped,
                          TestDokosNoFrappeCloudMigrateCommand,
                          TestDokosCommandsDatabaseTestsStaySkipped,
                          TestDokosParallelShardsByRecordedDuration
  impact_map.py        -> TestDokosImpactMapBuild, TestDokosSelectedTestsFile,
                          TestDokosImpactMapContexts, TestDokosImpactMapSharedRecords
  query_builder.py     -> TestDokosLinkSearchDraftOrder, TestDokosPostgresDatePartFunctions,
                          TestDokosPostgresQueryEngineCasts
  log_storage.py       -> TestDokosLogReadersUseTheLogDatabase, TestDokosWebsiteAnalyticsLabels
  route_history.py     -> TestDokosFrecencyScoreVisits, TestDokosFrecencyVisitKey,
                          TestDokosFrecencyIsPermittedLink, TestDokosFrequentlyVisitedLinks
  query_report.py      -> TestDokosRunCustomColumnsParsing, TestDokosCustomExportFileName,
                          TestDokosReportPrintDefaultsPort, TestDokosAutoEmailReportUrlFilters
  permissions.py       -> TestDokosMaskRightSurvivesPermlevelCollapse,
                          TestDokosDisabledAppQueryConditions,
                          TestDokosAdministrationSurfaceRoles,
                          TestDokosSelectGrantPortPreservesFixtures,
                          TestDokosContactPermissions,
                          TestDokosUserDoctypePermissionsReportColumns,
                          TestDokosBlockableModulesFromWorkspaces,
                          TestDokosDashboardChartChildTablePermission,
                          TestDokosDashboardSettingsConcurrentCreate,
                          TestDokosUserTypePermissionMessageTranslated
  notifications.py     -> TestDokosNotificationExternalCollaboration, TestDokosNotificationDefaultCalendar,
                          TestDokosSystemNotificationRuleBackfill, TestDokosEventsPortalMenu,
                          TestDokosExternalLinkSummaryFields, TestDokosNotificationFormEditorSelect,
                          TestDokosExternalLinkMissingFieldnameGuard, TestDokosOpenCountTimeoutContract,
                          TestDokosNotificationPreviewUsesEmailTemplate,
                          TestDokosNotificationSkipsNoreplyRecipients,
                          TestDokosNotificationLogUnknownFromUser
  calendar_events.py   -> TestDokosCalendarUpdateEvent, TestDokosGetEventsFieldMap,
                          TestDokosEventReminderGuards, TestDokosGoogleCalendarSyncGuards,
                          TestDokosGoogleCalendarUpstreamHelpers,
                          TestDokosCalendarPyForkSurface, TestDokosCalendarSortingPortGuards,
                          TestDokosEventParticipantContactMatch
  reportview.py        -> TestDokosListDashboardData, TestDokosBulkDeleteSuccessMessage,
                          TestDokosStandardReportColumns, TestDokosGroupByButton,
                          TestDokosGroupByCountTrackingFields
  printing.py          -> TestDokosPrintCertificationHook, TestDokosCoverPages,
                          TestDokosGetPrintSpecificities,
                          TestDokosSaferGetVisibleColumnsRehydration,
                          TestDokosLetterToPdfStaysRemoved,
                          TestDokosPrintPreviewPageMargin
  web_form.py          -> TestWebFormModuleImports, TestDokosWebFormValidateHookDispatch,
                          TestDokosWebFormFooterText,
                          TestDokosWebFormTableMultiSelectLinkFilters,
                          TestDokosWebFormFieldTypeHints,
  data_protection.py   -> TestDokosAddressPIIFields, TestDokosDocFieldDataRetentionSchema,
                          TestDokosPIIFieldManifest, TestDokosUserRetentionNoticeArgs,
                          TestDokosDataRetentionHandlersResolve
  email_templates.py   -> TestDokosEmailMastheadBranding, TestDokosEmailSubjectHeader,
                          TestDokosEmailTemplatePermissions
  fieldtypes.py        -> TestDokosBlockEditorFieldtype
  formatters.py        -> TestDokosCurrencyPrecisionFloatFallback, TestDokosCurrencyControlPrecision,
                          TestDokosSelectFormatterTranslationContext
  contacts.py          -> TestDokosAddressListHidesDisabled, TestDokosContactEmailGroupTrimming,
                          TestDokosAddressNoAutoLinkForSystemUser
  contact_us.py        -> TestDokosContactFormRevealsSenderEmail,
                          TestDokosContactFormAcknowledgementTemplate
  communication.py     -> TestDokosCommunicationDoctypeSearch,
                          TestDokosInboundMailReloadsAfterAttachments, TestDokosCommentCacheSeenFlag,
                          TestDokosComposerDraftDropsAddressing, TestDokosCommentAppliedFromResponse,
                          TestDokosAutoReplySkipsAutomaticMail, TestDokosListUnsubscribeHeader
  translations.py      -> TestDokosTranslationContextKey, TestDokosJsExtendTranslations,
                          TestDokosStdFieldLabelsLazyTranslated
  gettext_extractors.py-> TestDokosGettextExtractors
  website.py           -> TestDokosHelpArticleSidebarTitle, TestDokosWebSearchPhraseMatch,
                          TestDokosDropdownItemsNavbarLogin
"""

# Aggregate every per-domain guard so this module runs the full suite (once). The imports
# are consumed by the unittest loader, not by code — hence the explicit __all__ below.
from frappe.tests.dokos_specificities.auth import (
	TestDokosDodockSocialLoginProvider,
	TestDokosOAuthHeaderAuth,
	TestDokosOtpIssuerDefault,
	TestDokosOtpQrCodeCleanupHomeFolder,
	TestDokosPasswordChangedNotification,
	TestDokosRevokeApiKeys,
	TestDokosSignUpNameContract,
	TestDokosUpdatePasswordExpiredLink,
)
from frappe.tests.dokos_specificities.automation import (
	TestDokosAutoRepeatFieldDefinitions,
	TestDokosAutoRepeatLog,
	TestDokosAutoRepeatReferenceTitle,
	TestDokosAutoRepeatRuntimeBindings,
	TestDokosAutoRepeatSubmitAfterCreation,
)
from frappe.tests.dokos_specificities.background_jobs import (
	TestDokosDeduplicationJobIdMessage,
	TestDokosSchedulerLazyImports,
	TestDokosStopTaskHelper,
)
from frappe.tests.dokos_specificities.build_manifests import (
	TestDokosHooksIdentity,
	TestDokosPackageJson,
	TestDokosPatchesTxt,
	TestDokosPyprojectToml,
	TestDokosReadmeIdentity,
	TestDokosSbomVendoredLibraries,
	TestDokosStudioUpstreamFormat,
	TestDokosTaggedSchedulerEvents,
	TestDokosThemeGeneratorSilentLogger,
	TestDokosUiPackageJson,
	TestRtlControlDirectives,
)
from frappe.tests.dokos_specificities.calendar_events import (
	TestDokosCalendarEventColorStyle,
	TestDokosCalendarPyForkSurface,
	TestDokosCalendarSortingPortGuards,
	TestDokosCalendarUpdateEvent,
	TestDokosCalendarViewHeaderLegend,
	TestDokosDoctypeAssetScripts,
	TestDokosEventParticipantContactMatch,
	TestDokosEventReminderGuards,
	TestDokosEventSharedParticipantCommunication,
	TestDokosEventWebView,
	TestDokosGetEventsFieldMap,
	TestDokosGoogleCalendarSyncGuards,
	TestDokosGoogleCalendarUpstreamHelpers,
)
from frappe.tests.dokos_specificities.cli_commands import (
	TestDokosAppCoverageConfig,
	TestDokosAutoRepeatTestModuleImports,
	TestDokosCommandsDatabaseTestsStaySkipped,
	TestDokosFrappeClientTestModuleImports,
	TestDokosNoFrappeCloudMigrateCommand,
	TestDokosParallelShardsByRecordedDuration,
	TestDokosRQJobWorkerPoolStaysSkipped,
	TestDokosTranslateCommands,
)
from frappe.tests.dokos_specificities.communication import (
	TestDokosAutoReplySkipsAutomaticMail,
	TestDokosCommentAppliedFromResponse,
	TestDokosCommentCacheSeenFlag,
	TestDokosCommunicationDoctypeSearch,
	TestDokosComposerDraftDropsAddressing,
	TestDokosInboundMailReloadsAfterAttachments,
	TestDokosListUnsubscribeHeader,
)
from frappe.tests.dokos_specificities.contact_us import (
	TestDokosContactFormAcknowledgementTemplate,
	TestDokosContactFormRevealsSenderEmail,
)
from frappe.tests.dokos_specificities.contacts import (
	TestDokosAddressListHidesDisabled,
	TestDokosAddressNoAutoLinkForSystemUser,
	TestDokosAddressTitleField,
	TestDokosContactEmailGroupTrimming,
)
from frappe.tests.dokos_specificities.data_protection import (
	TestDokosAddressPIIFields,
	TestDokosDataRetentionHandlersResolve,
	TestDokosDocFieldDataRetentionSchema,
	TestDokosPIIFieldManifest,
	TestDokosUserRetentionNoticeArgs,
)
from frappe.tests.dokos_specificities.desk_ui import (
	TestDokosAboutDialogBranding,
	TestDokosActionIconAriaLabel,
	TestDokosAttachmentsFolderUpload,
	TestDokosAwesomeBarSearchForIcon,
	TestDokosAwesomeBarSearchMemory,
	TestDokosCalendarSystemDatetimeEnglish,
	TestDokosChartCustomOptionsPrependArrays,
	TestDokosChartWidgetForkMethods,
	TestDokosDatepickerControls,
	TestDokosDeskBundleJs,
	TestDokosDeskRestV2PortSpecificities,
	TestDokosDeskTheme,
	TestDokosDesktopIconArgumentShape,
	TestDokosDesktopOpenCount,
	TestDokosDocTypeIconsResolve,
	TestDokosDocumentationLinksPointAtDokos,
	TestDokosEmailSidebarMailingList,
	TestDokosFilterPanelPortSpecificities,
	TestDokosFormBuilderContainerBackground,
	TestDokosFormBuilderOptionsMaxHeight,
	TestDokosFormTourCustomButton,
	TestDokosGanttViewSpecificities,
	TestDokosGetFormLinkEmptyGuard,
	TestDokosGridPaginationButtons,
	TestDokosGridRowSpecificities,
	TestDokosKanbanIndicatorDefault,
	TestDokosKanbanWatcherTeardown,
	TestDokosLinkClearButtonFocusable,
	TestDokosLinkClearSettingHidden,
	TestDokosLinkFiltersListMerge,
	TestDokosLinkPreviewFollowsTheElement,
	TestDokosLinkTargetDocTypeIcons,
	TestDokosListColumnWidthSpecFocusWait,
	TestDokosListLayoutActiveLabel,
	TestDokosListPagingAreaLayout,
	TestDokosListViewPeriodFilter,
	TestDokosNavbarStandardItems,
	TestDokosOnboardingStepLanguage,
	TestDokosPageMenuItemDescription,
	TestDokosPhoneNotificationsTabContext,
	TestDokosServerScriptDisabledFormReadOnly,
	TestDokosSetupWizardSlideApi,
	TestDokosSetupWizardTimezone,
	TestDokosSetupWizardTranslateButtons,
	TestDokosSidebarAlwaysResolvesAShell,
	TestDokosSidebarUserMenuSettingsDropdownSpread,
	TestDokosSlidesEngine,
	TestDokosTimelineEmailStatusBadge,
	TestDokosTreeViewForkMethods,
	TestDokosTrimTableSingleHandler,
	TestDokosViewSelectGroupPlaceholder,
	TestDokosViewSwitcherCustomViews,
	TestDokosViewSwitcherPlanningView,
	TestDokosViewSwitcherShortLabels,
	TestDokosWebsiteBundleScss,
)
from frappe.tests.dokos_specificities.document_runtime import (
	TestDokosAppDataRowIntegrity,
	TestDokosAppScreenPermissionCallback,
	TestDokosBootFCFeaturesDisabled,
	TestDokosBootGoogleMapsEnabled,
	TestDokosCachedLinkFields,
	TestDokosDashboardClearsSidebarBase,
	TestDokosDeskSaveEmitsNoTelemetry,
	TestDokosDesktopIconSeeding,
	TestDokosDesktopPageDefaultsToApps,
	TestDokosDocumentFollowThrowFeedback,
	TestDokosDocumentGetTags,
	TestDokosDocumentMergeSpecificities,
	TestDokosDraftNameClientRename,
	TestDokosFormatValueResilience,
	TestDokosHomePageLeavesSetupWizard,
	TestDokosLinklessSidebarItemIsDenied,
	TestDokosOnboardingEmitsNoTelemetry,
	TestDokosOutOfRangeIntSerialization,
	TestDokosOverrideFallbackForExtension,
	TestDokosPackageReleaseCreatesFolders,
	TestDokosRegionalJsHookCountry,
	TestDokosSafeExecNamespace,
	TestDokosSafeExecRecursionFlag,
	TestDokosSidebarEntryVisibility,
	TestDokosSidebarItemTypeNormalization,
	TestDokosSubmitLifecycle,
	TestDokosSystemSettingsDuringBootstrap,
	TestDokosTelemetryOptOut,
	TestDokosUploadFileTags,
)
from frappe.tests.dokos_specificities.email_account import (
	TestDokosImapCursorMigration,
	TestDokosInboundMailCrossFolderRelink,
	TestDokosOutgoingAccountErrorMessage,
)
from frappe.tests.dokos_specificities.email_groups import (
	TestDokosEmailGroupComposerRecipientsCheck,
	TestDokosEmailGroupDialogLinks,
	TestDokosEmailGroupImportSource,
	TestDokosEmailGroupOppositionTargetPermission,
	TestDokosEmailGroupQueueEligibleMembers,
	TestDokosEmailGroupUnsubscribeActiveKey,
)
from frappe.tests.dokos_specificities.email_templates import (
	TestDokosEmailMastheadBranding,
	TestDokosEmailSubjectHeader,
	TestDokosEmailTemplatePermissions,
)
from frappe.tests.dokos_specificities.fieldtypes import TestDokosBlockEditorFieldtype
from frappe.tests.dokos_specificities.formatters import (
	TestDokosCurrencyControlPrecision,
	TestDokosCurrencyPrecisionFloatFallback,
	TestDokosSelectFormatterTranslationContext,
)
from frappe.tests.dokos_specificities.gettext_extractors import (
	TestDokosGettextExtractors,
	TestDokosGettextPortSurvivors,
)
from frappe.tests.dokos_specificities.guest_endpoints import TestDokosGuestPort
from frappe.tests.dokos_specificities.impact_map import (
	TestDokosImpactMapBuild,
	TestDokosImpactMapContexts,
	TestDokosImpactMapSharedRecords,
	TestDokosSelectedTestsFile,
)
from frappe.tests.dokos_specificities.integrations import (
	TestDokosClientCredentialsGrant,
	TestDokosConnectedAppForkTests,
	TestDokosOAuthConsentTranslation,
	TestOAuth2ModuleImports,
	TestOAuthBearerTokenHashing,
)
from frappe.tests.dokos_specificities.log_storage import (
	TestDokosLogReadersUseTheLogDatabase,
	TestDokosWebsiteAnalyticsLabels,
)
from frappe.tests.dokos_specificities.mailing_lists import (
	TestDokosAddSubscribersAlreadyActive,
	TestDokosEmailGroupImportFailsLoudly,
	TestDokosEmailQueueSendRechecksEmailGroup,
	TestDokosGlobalUnsubscribeMatch,
	TestDokosOppositionKeepsExternalOptOut,
	TestDokosResolverGenericEmailField,
	TestDokosUnsubscribeTokenKeepsPreferenceFlow,
)
from frappe.tests.dokos_specificities.notifications import (
	TestDokosEventsPortalMenu,
	TestDokosExternalLinkDuplicateChildTablePath,
	TestDokosExternalLinkMissingFieldnameGuard,
	TestDokosExternalLinkSummaryFields,
	TestDokosNotificationDefaultCalendar,
	TestDokosNotificationExternalCollaboration,
	TestDokosNotificationFormEditorSelect,
	TestDokosNotificationLogUnknownFromUser,
	TestDokosNotificationPreviewUsesEmailTemplate,
	TestDokosNotificationSkipsNoreplyRecipients,
	TestDokosNotificationWebhookUrlDoctypeIdentity,
	TestDokosOpenCountTimeoutContract,
	TestDokosSystemNotificationRuleBackfill,
)
from frappe.tests.dokos_specificities.permissions import (
	TestDokosAdministrationSurfaceRoles,
	TestDokosBlockableModulesFromWorkspaces,
	TestDokosContactPermissions,
	TestDokosDashboardChartChildTablePermission,
	TestDokosDashboardSettingsConcurrentCreate,
	TestDokosDisabledAppQueryConditions,
	TestDokosMaskRightSurvivesPermlevelCollapse,
	TestDokosSelectGrantPortPreservesFixtures,
	TestDokosUserDoctypePermissionsReportColumns,
	TestDokosUserTypePermissionMessageTranslated,
)
from frappe.tests.dokos_specificities.printing import (
	TestDokosCoverPages,
	TestDokosGetPrintSpecificities,
	TestDokosLetterToPdfStaysRemoved,
	TestDokosPrintCertificationHook,
	TestDokosPrintDesignerCleanup,
	TestDokosPrintFormatListDropsStandard,
	TestDokosPrintPreviewPageMargin,
	TestDokosSaferGetVisibleColumnsRehydration,
	TestPrintEditorPortIntegrity,
)
from frappe.tests.dokos_specificities.query_builder import (
	TestDokosLinkSearchDraftOrder,
	TestDokosPostgresDatePartFunctions,
	TestDokosPostgresQueryEngineCasts,
)
from frappe.tests.dokos_specificities.query_report import (
	TestDokosAutoEmailReportUrlFilters,
	TestDokosCustomExportFileName,
	TestDokosReportPrintDefaultsPort,
	TestDokosRunCustomColumnsParsing,
)
from frappe.tests.dokos_specificities.reportview import (
	TestDokosBulkDeleteSuccessMessage,
	TestDokosGroupByButton,
	TestDokosGroupByCountTrackingFields,
	TestDokosListDashboardData,
	TestDokosStandardReportColumns,
)
from frappe.tests.dokos_specificities.role_desk_migration import TestDokosRoleDeskMigration
from frappe.tests.dokos_specificities.route_history import (
	TestDokosFrecencyIsPermittedLink,
	TestDokosFrecencyScoreVisits,
	TestDokosFrecencyVisitKey,
	TestDokosFrequentlyVisitedLinks,
)
from frappe.tests.dokos_specificities.translations import (
	TestDokosJsExtendTranslations,
	TestDokosStdFieldLabelsLazyTranslated,
	TestDokosTranslatedDoctypeFlag,
	TestDokosTranslationContextKey,
)
from frappe.tests.dokos_specificities.web_form import (
	TestDokosWebFormFieldTypeHints,
	TestDokosWebFormFooterText,
	TestDokosWebFormTableMultiSelectLinkFilters,
	TestDokosWebFormValidateHookDispatch,
	TestWebFormModuleImports,
)
from frappe.tests.dokos_specificities.website import (
	TestDokosDropdownItemsNavbarLogin,
	TestDokosHelpArticleSidebarTitle,
	TestDokosUpdatePopupGitlabLinks,
	TestDokosWebSearchPhraseMatch,
)

__all__ = [
	"TestDokosAboutDialogBranding",
	"TestDokosActionIconAriaLabel",
	"TestDokosAddSubscribersAlreadyActive",
	"TestDokosAddressListHidesDisabled",
	"TestDokosAddressNoAutoLinkForSystemUser",
	"TestDokosAddressPIIFields",
	"TestDokosAddressTitleField",
	"TestDokosAdministrationSurfaceRoles",
	"TestDokosAppCoverageConfig",
	"TestDokosAppDataRowIntegrity",
	"TestDokosAppScreenPermissionCallback",
	"TestDokosAttachmentsFolderUpload",
	"TestDokosAutoEmailReportUrlFilters",
	"TestDokosAutoRepeatFieldDefinitions",
	"TestDokosAutoRepeatLog",
	"TestDokosAutoRepeatReferenceTitle",
	"TestDokosAutoRepeatRuntimeBindings",
	"TestDokosAutoRepeatSubmitAfterCreation",
	"TestDokosAutoRepeatTestModuleImports",
	"TestDokosAutoReplySkipsAutomaticMail",
	"TestDokosAwesomeBarSearchForIcon",
	"TestDokosAwesomeBarSearchMemory",
	"TestDokosBlockEditorFieldtype",
	"TestDokosBlockableModulesFromWorkspaces",
	"TestDokosBootFCFeaturesDisabled",
	"TestDokosBootGoogleMapsEnabled",
	"TestDokosCachedLinkFields",
	"TestDokosCalendarEventColorStyle",
	"TestDokosCalendarPyForkSurface",
	"TestDokosCalendarSortingPortGuards",
	"TestDokosCalendarSystemDatetimeEnglish",
	"TestDokosCalendarUpdateEvent",
	"TestDokosCalendarViewHeaderLegend",
	"TestDokosChartWidgetForkMethods",
	"TestDokosClientCredentialsGrant",
	"TestDokosCommentAppliedFromResponse",
	"TestDokosCommentCacheSeenFlag",
	"TestDokosCommunicationDoctypeSearch",
	"TestDokosComposerDraftDropsAddressing",
	"TestDokosConnectedAppForkTests",
	"TestDokosContactEmailGroupTrimming",
	"TestDokosContactFormRevealsSenderEmail",
	"TestDokosContactPermissions",
	"TestDokosCoverPages",
	"TestDokosCurrencyControlPrecision",
	"TestDokosCurrencyPrecisionFloatFallback",
	"TestDokosDashboardChartChildTablePermission",
	"TestDokosDashboardClearsSidebarBase",
	"TestDokosDashboardSettingsConcurrentCreate",
	"TestDokosDatepickerControls",
	"TestDokosDeduplicationJobIdMessage",
	"TestDokosDeskRestV2PortSpecificities",
	"TestDokosDeskSaveEmitsNoTelemetry",
	"TestDokosDeskTheme",
	"TestDokosDesktopIconArgumentShape",
	"TestDokosDesktopIconSeeding",
	"TestDokosDesktopOpenCount",
	"TestDokosDesktopPageDefaultsToApps",
	"TestDokosDisabledAppQueryConditions",
	"TestDokosDocFieldDataRetentionSchema",
	"TestDokosDocTypeIconsResolve",
	"TestDokosDoctypeAssetScripts",
	"TestDokosDocumentFollowThrowFeedback",
	"TestDokosDocumentGetTags",
	"TestDokosDocumentationLinksPointAtDokos",
	"TestDokosDodockSocialLoginProvider",
	"TestDokosDraftNameClientRename",
	"TestDokosDropdownItemsNavbarLogin",
	"TestDokosEmailGroupComposerRecipientsCheck",
	"TestDokosEmailGroupDialogLinks",
	"TestDokosEmailGroupImportFailsLoudly",
	"TestDokosEmailGroupImportSource",
	"TestDokosEmailGroupOppositionTargetPermission",
	"TestDokosEmailGroupUnsubscribeActiveKey",
	"TestDokosEmailMastheadBranding",
	"TestDokosEmailSubjectHeader",
	"TestDokosEmailTemplatePermissions",
	"TestDokosEventParticipantContactMatch",
	"TestDokosEventReminderGuards",
	"TestDokosEventSharedParticipantCommunication",
	"TestDokosEventWebView",
	"TestDokosEventsPortalMenu",
	"TestDokosExternalLinkDuplicateChildTablePath",
	"TestDokosExternalLinkMissingFieldnameGuard",
	"TestDokosExternalLinkSummaryFields",
	"TestDokosFormBuilderContainerBackground",
	"TestDokosFormBuilderOptionsMaxHeight",
	"TestDokosFormTourCustomButton",
	"TestDokosFormatValueResilience",
	"TestDokosFrecencyIsPermittedLink",
	"TestDokosFrecencyScoreVisits",
	"TestDokosFrecencyVisitKey",
	"TestDokosFrequentlyVisitedLinks",
	"TestDokosGetEventsFieldMap",
	"TestDokosGetPrintSpecificities",
	"TestDokosGettextExtractors",
	"TestDokosGettextPortSurvivors",
	"TestDokosGlobalUnsubscribeMatch",
	"TestDokosGoogleCalendarSyncGuards",
	"TestDokosGridPaginationButtons",
	"TestDokosGridRowSpecificities",
	"TestDokosGuestPort",
	"TestDokosHelpArticleSidebarTitle",
	"TestDokosHomePageLeavesSetupWizard",
	"TestDokosHooksIdentity",
	"TestDokosImapCursorMigration",
	"TestDokosInboundMailCrossFolderRelink",
	"TestDokosInboundMailReloadsAfterAttachments",
	"TestDokosJsExtendTranslations",
	"TestDokosKanbanIndicatorDefault",
	"TestDokosKanbanWatcherTeardown",
	"TestDokosLinkClearButtonFocusable",
	"TestDokosLinkClearSettingHidden",
	"TestDokosLinkFiltersListMerge",
	"TestDokosLinkPreviewFollowsTheElement",
	"TestDokosLinkSearchDraftOrder",
	"TestDokosLinkTargetDocTypeIcons",
	"TestDokosLinklessSidebarItemIsDenied",
	"TestDokosListColumnWidthSpecFocusWait",
	"TestDokosListDashboardData",
	"TestDokosListLayoutActiveLabel",
	"TestDokosListPagingAreaLayout",
	"TestDokosListUnsubscribeHeader",
	"TestDokosLogReadersUseTheLogDatabase",
	"TestDokosMaskRightSurvivesPermlevelCollapse",
	"TestDokosNavbarStandardItems",
	"TestDokosNotificationDefaultCalendar",
	"TestDokosNotificationExternalCollaboration",
	"TestDokosNotificationFormEditorSelect",
	"TestDokosNotificationLogUnknownFromUser",
	"TestDokosNotificationPreviewUsesEmailTemplate",
	"TestDokosNotificationSkipsNoreplyRecipients",
	"TestDokosNotificationWebhookUrlDoctypeIdentity",
	"TestDokosOAuthConsentTranslation",
	"TestDokosOAuthHeaderAuth",
	"TestDokosOnboardingEmitsNoTelemetry",
	"TestDokosOnboardingStepLanguage",
	"TestDokosOpenCountTimeoutContract",
	"TestDokosOppositionKeepsExternalOptOut",
	"TestDokosOtpIssuerDefault",
	"TestDokosOtpQrCodeCleanupHomeFolder",
	"TestDokosOutOfRangeIntSerialization",
	"TestDokosOverrideFallbackForExtension",
	"TestDokosPIIFieldManifest",
	"TestDokosPackageJson",
	"TestDokosPackageReleaseCreatesFolders",
	"TestDokosPageMenuItemDescription",
	"TestDokosPasswordChangedNotification",
	"TestDokosPatchesTxt",
	"TestDokosPhoneNotificationsTabContext",
	"TestDokosPostgresDatePartFunctions",
	"TestDokosPostgresQueryEngineCasts",
	"TestDokosPrintCertificationHook",
	"TestDokosPrintDesignerCleanup",
	"TestDokosPyprojectToml",
	"TestDokosRQJobWorkerPoolStaysSkipped",
	"TestDokosRegionalJsHookCountry",
	"TestDokosReportPrintDefaultsPort",
	"TestDokosResolverGenericEmailField",
	"TestDokosRevokeApiKeys",
	"TestDokosRoleDeskMigration",
	"TestDokosRunCustomColumnsParsing",
	"TestDokosSafeExecNamespace",
	"TestDokosSaferGetVisibleColumnsRehydration",
	"TestDokosSchedulerLazyImports",
	"TestDokosSelectFormatterTranslationContext",
	"TestDokosSelectGrantPortPreservesFixtures",
	"TestDokosServerScriptDisabledFormReadOnly",
	"TestDokosSetupWizardSlideApi",
	"TestDokosSetupWizardTimezone",
	"TestDokosSetupWizardTranslateButtons",
	"TestDokosSidebarAlwaysResolvesAShell",
	"TestDokosSidebarEntryVisibility",
	"TestDokosSidebarItemTypeNormalization",
	"TestDokosSidebarUserMenuSettingsDropdownSpread",
	"TestDokosSignUpNameContract",
	"TestDokosSlidesEngine",
	"TestDokosStdFieldLabelsLazyTranslated",
	"TestDokosStudioUpstreamFormat",
	"TestDokosSubmitLifecycle",
	"TestDokosSystemNotificationRuleBackfill",
	"TestDokosSystemSettingsDuringBootstrap",
	"TestDokosTaggedSchedulerEvents",
	"TestDokosTelemetryOptOut",
	"TestDokosThemeGeneratorSilentLogger",
	"TestDokosTimelineEmailStatusBadge",
	"TestDokosTranslateCommands",
	"TestDokosTranslatedDoctypeFlag",
	"TestDokosTranslationContextKey",
	"TestDokosTreeViewForkMethods",
	"TestDokosTrimTableSingleHandler",
	"TestDokosUiPackageJson",
	"TestDokosUpdatePasswordExpiredLink",
	"TestDokosUpdatePopupGitlabLinks",
	"TestDokosUploadFileTags",
	"TestDokosUserDoctypePermissionsReportColumns",
	"TestDokosUserRetentionNoticeArgs",
	"TestDokosUserTypePermissionMessageTranslated",
	"TestDokosViewSelectGroupPlaceholder",
	"TestDokosViewSwitcherCustomViews",
	"TestDokosViewSwitcherPlanningView",
	"TestDokosViewSwitcherShortLabels",
	"TestDokosWebFormFieldTypeHints",
	"TestDokosWebFormFooterText",
	"TestDokosWebFormTableMultiSelectLinkFilters",
	"TestDokosWebFormValidateHookDispatch",
	"TestDokosWebSearchPhraseMatch",
	"TestDokosWebsiteAnalyticsLabels",
	"TestDokosWebsiteBundleScss",
	"TestOAuth2ModuleImports",
	"TestOAuthBearerTokenHashing",
	"TestRtlControlDirectives",
	"TestWebFormModuleImports",
]
