<template>
	<!-- @dokos -->
	<div>
		<div v-if="list_info && !embedded" class="text-muted small mb-2">
			<span>{{ __(list_info.nature, null, "Email Group") }}</span>
			<span class="es-badge ml-2">{{ __(list_info.mode) }}</span>
			<span class="ml-2">{{ list_info.active_count }}</span>
		</div>
		<div v-if="list_loaded" class="form-group">
			<label for="email-group-legal-basis">{{ __("Legal Basis") }}</label>
			<select id="email-group-legal-basis" v-model="legal_basis" class="form-control" :disabled="submitting">
				<option value="">{{ __("List Default") }}: {{ __(list_info.default_legal_basis || "—", null, "Email Group") }}</option>
				<option value="Consent (Opt-In)">{{ __("Consent (Opt-In)", null, "Email Group") }}</option>
				<option value="Legitimate Interest">{{ __("Legitimate Interest", null, "Email Group") }}</option>
				<option value="Contractual Necessity">{{ __("Contractual Necessity", null, "Email Group") }}</option>
			</select>
			<small v-if="keep_updated" class="text-muted">{{ __("Future synchronized additions use the mailing list's default legal basis.") }}</small>
		</div>

		<div v-if="!source_email_group" class="email-group-dialog__selection-mode mb-2">
			<span>{{ __("People to subscribe") }}</span>
			<div
				class="email-group-dialog__radio-group"
				role="radiogroup"
				:aria-label="__('People to subscribe')"
			>
				<label
					class="email-group-dialog__radio-button"
					:class="{ 'is-selected': selection_mode === 'Primary Contact' }"
				>
					<input
						type="radio"
						name="email-group-selection-mode"
						value="Primary Contact"
						:checked="selection_mode === 'Primary Contact'"
						:disabled="submitting"
						@change="set_mode('Primary Contact')"
					/>
					<span>{{ __("Primary contact") }}</span>
				</label>
				<label
					class="email-group-dialog__radio-button"
					:class="{ 'is-selected': selection_mode === 'All Contacts' }"
				>
					<input
						type="radio"
						name="email-group-selection-mode"
						value="All Contacts"
						:checked="selection_mode === 'All Contacts'"
						:disabled="submitting"
						@change="set_mode('All Contacts')"
					/>
					<span>{{ __("All contacts") }}</span>
				</label>
			</div>
			<label v-if="show_generic_fallback" class="email-group-dialog__fallback">
				<input v-model="allow_generic_fallback" type="checkbox" :disabled="submitting" @change="load_preview(list_name)" />
				{{ __("Without a contact, use the address on the record", null, "Email Group") }}
			</label>
		</div>

		<div v-if="list_loaded" class="mb-2" aria-live="polite">
			<div class="font-weight-bold">{{ add_summary }} <span class="text-muted font-weight-normal">{{ __("out of {0} records", [docnames.length], "Email Group") }}</span></div>
			<div v-if="is_sample" class="text-muted small">{{ __("Counts below apply to the preview only.") }}</div>
			<div class="email-group-dialog__counts">
				<span class="es-badge" data-theme="blue">{{ __("{0} contacts", [preview_counts.contacts], "Email Group") }}</span>
				<span class="es-badge" data-theme="blue">{{ __("{0} generic addresses", [preview_counts.generic], "Email Group") }}</span>
				<span class="es-badge">{{ __("{0} already members", [preview_counts.members], "Email Group") }}</span>
				<span class="es-badge" data-theme="orange">{{ __("{0} unsubscribed", [preview_counts.unsubscribed], "Email Group") }}</span>
				<span class="es-badge" data-theme="orange">{{ __("{0} without an email address", [preview_counts.no_email], "Email Group") }}</span>
			</div>
		</div>

		<!-- @dokos -->
		<div v-if="list_loaded" class="mb-2">
			<label class="email-group-dialog__select-all">
				<input
					type="checkbox"
					:checked="select_all_checked"
					:indeterminate="select_all_indeterminate"
					:disabled="
						!list_loaded ||
							!admissible_emails.length ||
							is_read_only ||
							selection_read_only ||
							submitting
					"
					:aria-describedby="sample_notice ? 'email-group-selection-help' : null"
					@change="toggle_all($event.target.checked)"
				/>
				{{ __("Select all admissible addresses") }}
			</label>
			<p
				v-if="sample_notice"
				id="email-group-selection-help"
				class="text-muted small mt-2"
				role="status"
			>
				{{ sample_notice }}
			</p>
		</div>

		<div v-if="loading" class="text-muted p-3 text-center" role="status" aria-live="polite">
			{{ preview_progress || __("Loading…") }}
		</div>

		<div v-else-if="load_error" class="text-muted p-3" role="alert">{{ load_error }}</div>

		<template v-else>
			<div v-if="visible_candidate_rows.length" class="email-group-dialog__results">
			<candidate-row
				v-for="item in visible_candidate_rows"
				:key="item.key"
				:row="item.row"
				:checked-emails="checked"
				:selection-read-only="is_read_only"
				:can-create-contact="can_create_contact && !submitting"
				@toggle="toggle"
				@complete="complete_record"
				@create-contact="create_missing_contact"
				@generic-choice="set_generic_choice"
			/>
			</div>

			<button
				v-if="displayable_candidate_rows.length > preview_row_limit"
				type="button"
				class="es-button email-group-dialog__show-all"
				@click="show_all_rows = !show_all_rows"
			>
				{{
					show_all_rows
						? __("Show fewer rows")
						: __("See all {0} rows", [displayable_candidate_rows.length])
				}}
			</button>

			<details
				v-if="missing_email_rows.length"
				class="email-group-dialog__missing-email-rows"
			>
				<summary>
					<span class="email-group-dialog__chevron" aria-hidden="true"></span>
					{{ __("Records without an email address ({0})", [missing_email_rows.length]) }}
				</summary>
				<candidate-row
					v-for="item in missing_email_rows"
					:key="item.key"
					:row="item.row"
					:checked-emails="checked"
					:selection-read-only="is_read_only"
					:can-create-contact="can_create_contact && !submitting"
					@toggle="toggle"
					@complete="complete_record"
					@create-contact="create_missing_contact"
					@generic-choice="set_generic_choice"
				/>
			</details>

			<div
				v-if="!contact_rows.length && !generic_rows.length && list_loaded"
				class="text-muted p-3 text-center"
			>
				{{ empty_message }}
			</div>
		</template>

		<div class="d-flex justify-content-between align-items-center mt-3 pt-2 border-top">
			<div class="d-flex align-items-center flex-grow-1 mr-3">
				<button
					v-if="on_back"
					type="button"
					class="es-button email-group-dialog__back mr-3"
					:disabled="submitting"
					@click="back_to_filters"
				>
					{{ __("Back to filters") }}
				</button>
				<div class="email-group-dialog__footer-summary">
					<div class="text-muted small">{{ exclusion_summary }}</div>
				</div>
			</div>
			<div>
				<button type="button" class="es-button mr-2" @click="close">
					{{ __("Cancel") }}
				</button>
				<button
					type="button"
					class="es-button"
					data-variant="solid"
					:disabled="!can_submit"
					@click="submit"
				>
					{{ add_label }}
				</button>
			</div>
		</div>
	</div>
</template>

<script>
import CandidateRow from "./CandidateRow.vue";

// @dokos: large selections are previewed on a sample so the request does not time out.
const PREVIEW_SAMPLE_LIMIT = 200;
const PREVIEW_METHOD = "frappe.email.doctype.email_group.email_group_resolver.preview_candidates";
const BACKGROUND_PREVIEW_METHOD =
	"frappe.email.doctype.email_group.email_group_resolver.start_candidate_preview";
const PREVIEW_STATUS_METHOD =
	"frappe.email.doctype.email_group.email_group_resolver.get_candidate_preview_job";
const BACKGROUND_PREVIEW_THRESHOLD = 100;
const ADD_METHOD = "frappe.email.doctype.email_group.email_group_resolver.add_candidate_selection";
const GENERIC_EMAIL_PREFIXES = new Set([
	"accueil",
	"admin",
	"administration",
	"billing",
	"compta",
	"comptabilite",
	"contact",
	"facturation",
	"info",
	"sav",
	"secretariat",
	"service-client",
	"serviceclient",
	"support"
]);

// @dokos
export default {
	name: "EmailGroupDialog",
	components: {
		CandidateRow
	},
	props: {
		show_generic_fallback: {
			type: Boolean,
			default: false
		},
		// @dokos
		embedded: {
			type: Boolean,
			default: false
		},
		doctype: {
			type: String,
			required: true
		},
		docnames: {
			type: Array,
			required: true
		},
		source_email_group: {
			type: String,
			default: null
		},
		filter_context: {
			type: Object,
			default: null
		},
		// @dokos
		keep_updated: {
			type: Boolean,
			default: false
		},
		on_submitting: {
			type: Function,
			default: null
		},
		on_back: {
			type: Function,
			default: null
		},
		on_added: {
			type: Function,
			default: null
		},
		on_create_list: {
			type: Function,
			default: null
		},
		on_create_contact: {
			type: Function,
			default: null
		},
		on_complete_record: {
			type: Function,
			default: null
		},
		can_create_contact: {
			type: Boolean,
			default: false
		},
		can_create_list: {
			type: Boolean,
			default: false
		},
		selection_read_only: {
			type: Boolean,
			default: false
		},
		preselect_admissible: {
			type: Boolean,
			default: false
		},
		on_close: {
			type: Function,
			required: true
		}
	},
	data() {
		return {
			list_name: null,
			list_info: null,
			// @dokos
			legal_basis: "",
			legal_basis_list: null,
			selection_mode: "Primary Contact",
			allow_generic_fallback: true,
			generic_field: null,
			generic_choices: {},
			candidates: [],
			checked: [],
			show_all_rows: false,
			preview_row_limit: 6,
			loading: false,
			submitting: false,
			list_loaded: false,
			load_error: null,
			preview_version: 0,
			preview_progress: "",
			preview_info: null
		};
	},
	beforeUnmount() {
		this.preview_version++;
	},
	computed: {
		// @dokos
		preview_counts() {
			const groups = { contacts: new Set(), generic: new Set(), members: new Set(), unsubscribed: new Set(), no_email: new Set() };
			for (const row of this.candidates) {
				const email = row.canonical_email;
				if (row.status === "admissible" && email) groups[row.is_fallback ? "generic" : "contacts"].add(email);
				if (row.reason === "already_member" && email) groups.members.add(email);
				if (row.status === "excluded" && email && row.reason !== "doctype_disabled") groups.unsubscribed.add(email);
				if (row.status === "no_email") groups.no_email.add(JSON.stringify([row.reference_doctype, row.reference_name, row.contact]));
			}
			return Object.fromEntries(Object.entries(groups).map(([key, values]) => [key, values.size]));
		},
		// @dokos
		is_sample() {
			return Boolean(this.preview_info?.truncated);
		},
		// @dokos
		is_read_only() {
			return this.selection_read_only || this.is_sample;
		},
		// @dokos
		sample_notice() {
			if (this.is_sample && this.selection_read_only) {
				return __(
					"Preview limited to the first 200 records. All eligible addresses will be added. To select addresses individually, use filters to reduce the selection to 200 records or fewer and turn off automatic updates."
				);
			}
			if (this.is_sample) {
				return __(
					"Preview limited to the first 200 records. All eligible addresses will be added. To select addresses individually, use filters to reduce the selection to 200 records or fewer."
				);
			}
			if (this.selection_read_only) {
				return __(
					"Automatic updates are enabled. All eligible addresses are selected automatically."
				);
			}
			return "";
		},
		references() {
			return this.docnames.map(name => ({
				reference_doctype: this.doctype,
				reference_name: name
			}));
		},
		candidate_count() {
			return new Set(this.candidates.map(row => row.canonical_email).filter(Boolean)).size;
		},
		// @dokos
		admissible_emails() {
			return [
				...new Set(
					this.candidates
						.filter(row => row.status === "admissible" && row.canonical_email)
						.map(row => row.canonical_email)
				)
			];
		},
		select_all_checked() {
			return (
				this.admissible_emails.length > 0 &&
				this.admissible_emails.every(email => this.selectable_checked.includes(email))
			);
		},
		select_all_indeterminate() {
			return this.selectable_checked.length > 0 && !this.select_all_checked;
		},
		contact_rows() {
			const groups = new Map();
			for (const candidate of this.candidates.filter(
				row => !row.is_fallback && row.status !== "no_permission"
			)) {
				const key = candidate.contact || candidate.row_key;
				const group = groups.get(key) || {
					...candidate,
					group_key: key,
					emails: []
				};
				if (!groups.has(key)) groups.set(key, group);
				const existing = group.emails.find(
					row => row.canonical_email && row.canonical_email === candidate.canonical_email
				);
				if (!existing || candidate.status === "admissible") {
					if (existing)
						group.emails.splice(group.emails.indexOf(existing), 1, candidate);
					else group.emails.push(candidate);
				}
			}
			return [...groups.values()];
		},
		generic_rows() {
			return this.candidates
				.filter(row => row.is_fallback && row.status !== "no_permission")
				.map(row => ({
					...row,
					show_exclusive_generic_choice: this.is_exclusive_generic_candidate(row),
					generic_choice: this.generic_choices[row.row_key] || "generic"
				}));
		},
		all_candidate_rows() {
			return [
				...this.contact_rows.map(row => ({ key: row.group_key, row })),
				...this.generic_rows.map(row => ({ key: row.row_key, row }))
			];
		},
		missing_email_rows() {
			return this.all_candidate_rows.filter(item => this.is_no_email_row(item));
		},
		displayable_candidate_rows() {
			return this.all_candidate_rows.filter(item => !this.is_no_email_row(item));
		},
		visible_candidate_rows() {
			const rows = this.displayable_candidate_rows;
			return this.show_all_rows ? rows : rows.slice(0, this.preview_row_limit);
		},
		selected_contact_rows() {
			return this.generic_rows.filter(
				row => row.show_exclusive_generic_choice && row.generic_choice === "contact"
			);
		},
		selectable_checked() {
			const admissible = new Set(
				this.candidates
					.filter(row => row.status === "admissible" && row.canonical_email)
					.map(row => row.canonical_email)
			);
			const selected_contacts = this.selected_contact_rows.map(row => row.canonical_email);
			return [...new Set([...this.checked, ...selected_contacts])].filter(email =>
				admissible.has(email)
			);
		},
		can_submit() {
			return (
				Boolean(this.list_name) &&
				(this.is_sample ||
					this.selectable_checked.length > 0 ||
					(Boolean(this.keep_updated) &&
						this.candidates.some(row => row.reason === "already_member"))) &&
				!this.submitting &&
				!this.loading &&
				this.list_loaded
			);
		},
		add_label() {
			if (this.is_sample) return __("Add all");
			return __("Add ({0})", [this.selectable_checked.length]);
		},
		add_summary() {
			if (this.is_sample) return __("All eligible addresses will be added");
			const count = this.selectable_checked.length;
			if (count === 0) {
				return this.admissible_emails.length
					? __("No address selected")
					: __("Nobody can be added from the selected documents.");
			}
			return count === 1
				? __("1 address will be added")
				: __("{0} addresses will be added", [count]);
		},
		exclusion_summary() {
			const counts = new Map();
			for (const row of this.candidates) {
				if (
					![
						"duplicate",
						"excluded",
						"no_permission",
						"no_email",
						"no_contact",
						"error"
					].includes(row.status)
				)
					continue;
				const key = row.status + ":" + (row.canonical_email || row.row_key);
				counts.set(key, row.status);
			}
			const totals = [...counts.values()].reduce(
				(result, status) => ({ ...result, [status]: (result[status] || 0) + 1 }),
				{}
			);
			return [
				totals.duplicate && __("{0} already included", [totals.duplicate]),
				totals.excluded && __("{0} excluded", [totals.excluded]),
				totals.no_permission && __("{0} not permitted", [totals.no_permission]),
				totals.no_email && __("{0} without an email address", [totals.no_email]),
				totals.no_contact && __("{0} without a contact", [totals.no_contact]),
				totals.error && __("{0} could not be processed", [totals.error])
			]
				.filter(Boolean)
				.join(" · ");
		},
		empty_message() {
			if (this.is_sample) {
				return __(
					"No eligible addresses were found in the preview. The remaining records will be checked when adding."
				);
			}
			return __("Nobody can be added from the selected documents.");
		}
	},
	// @dokos
	methods: {
		async create_missing_contact(row) {
			if (this.submitting || !this.can_create_contact || !this.on_create_contact) return;
			this.submitting = true;
			try {
				const available = await frappe.xcall(
					"frappe.email.doctype.email_group.email_group_resolver.can_create_customer_contact",
					{ customer: row.reference_name }
				);
				if (!available) {
					frappe.msgprint(__("A contact is already linked to this customer."));
					return;
				}
				const selected = [...this.selectable_checked];
				const result = await this.on_create_contact(row);
				if (result) {
					const emails = typeof result === "string" ? [...selected, result] : selected;
					await this.load_preview(this.list_name, emails);
				}
			} finally {
				this.submitting = false;
			}
		},
		is_no_email_row(item) {
			const emails = item.row.emails || [item.row];
			return emails.length > 0 && emails.every(email => email.status === "no_email");
		},
		display_name(row) {
			return row.full_name || row.email || row.reference_name || "";
		},
		create_list() {
			this.on_create_list?.();
		},
		set_mode(mode) {
			if (this.submitting || this.selection_mode === mode) {
				return;
			}
			this.selection_mode = mode;
			return this.load_preview(this.list_name);
		},
		async load_preview(list_name, preselected_email = null) {
			const version = ++this.preview_version;
			const selection_mode = this.selection_mode;
			this.list_name = list_name;
			this.loading = Boolean(list_name);
			this.checked = [];
			this.generic_choices = {};
			this.candidates = [];
			this.show_all_rows = false;
			this.list_info = null;
			// @dokos
			if (list_name !== this.legal_basis_list) this.legal_basis = "";
			this.legal_basis_list = list_name;
			this.preview_info = null;
			this.list_loaded = false;
			this.load_error = null;
			this.preview_progress = "";
			if (!list_name) return;
			try {
				const [doc] = await Promise.all([
					frappe.db.get_doc("Email Group", list_name),
					this.load_generic_field()
				]);
				if (version !== this.preview_version) return;
				let result = await frappe.xcall(
					this.references.length >= BACKGROUND_PREVIEW_THRESHOLD
						? BACKGROUND_PREVIEW_METHOD
						: PREVIEW_METHOD,
					{
						references: this.references,
						email_group: list_name,
						selection_mode,
						generic_email_field: this.generic_field,
						allow_generic_fallback: Number(this.allow_generic_fallback),
						source_email_group: this.source_email_group,
						sample_limit: PREVIEW_SAMPLE_LIMIT
					}
				);
				if (result.queued) {
					result = await this.wait_for_preview(list_name, result.job_id, version);
				}
				if (version !== this.preview_version) return;
				this.preview_info = result.preview || null;
				this.candidates = (result.results || []).map((row, index) => ({
					...row,
					row_key: JSON.stringify([
						row.reference_doctype,
						row.reference_name,
						row.contact,
						row.canonical_email,
						index
					])
				}));
				if (preselected_email) {
					const preselected_emails = Array.isArray(preselected_email)
						? preselected_email
						: [preselected_email];
					const preselected = new Set(
						preselected_emails.map(email =>
							String(email)
								.trim()
								.toLowerCase()
						)
					);
					this.checked = [
						...new Set(
							this.candidates
								.filter(
									row =>
										row.status === "admissible" &&
										preselected.has(row.canonical_email)
								)
								.map(row => row.canonical_email)
						)
					];
				} else if (this.is_read_only || this.preselect_admissible) {
					this.checked = [
						...new Set(
							this.candidates
								.filter(row => row.status === "admissible" && row.canonical_email)
								.map(row => row.canonical_email)
						)
					];
				} else {
					this.checked = this.candidates
						.filter(
							row =>
								row.is_fallback &&
								row.status === "admissible" &&
								GENERIC_EMAIL_PREFIXES.has(
									row.email.split("@", 1)[0].toLowerCase()
								)
						)
						.map(row => row.canonical_email);
				}
				for (const row of this.generic_rows) {
					if (
						row.show_exclusive_generic_choice &&
						!this.checked.includes(row.canonical_email)
					) {
						this.checked.push(row.canonical_email);
					}
				}
				this.list_info = {
					// @dokos
					default_legal_basis: doc.default_legal_basis,
					nature: doc.email_group_type,
					mode: doc.membership_mode,
					active_count: __("{0} active members", [doc.total_subscribers])
				};
				this.list_loaded = true;
			} catch (error) {
				if (version === this.preview_version) {
					this.load_error = __(
						"Unable to load the candidates. Try again or add a filter to reduce the number of records."
					);
				}
			} finally {
				if (version === this.preview_version) this.loading = false;
			}
		},
		async wait_for_preview(email_group, job_id, version) {
			this.preview_progress = __("Waiting for the preview to start…");
			while (version === this.preview_version) {
				await new Promise(resolve => setTimeout(resolve, 2000));
				if (version !== this.preview_version) return null;
				const response = await frappe.xcall(PREVIEW_STATUS_METHOD, {
					email_group,
					job_id
				});
				if (version !== this.preview_version) return null;
				if (response.status === "finished" && response.result) return response.result;
				if (["failed", "unavailable", "uncertain", "finished"].includes(response.status)) {
					throw new Error("Preview task unavailable");
				}
				if (response.status === "started") {
					this.preview_progress = response.progress
						? __("Checking records: {0} of {1}", [
								response.progress.processed,
								response.progress.total
						  ])
						: __("Checking records…");
				}
			}
			return null;
		},
		load_generic_field() {
			if (this.doctype === "Contact" || this.doctype === "User" || this.generic_field) {
				return Promise.resolve();
			}
			return new Promise(resolve => {
				frappe.model.with_doctype(this.doctype, () => {
					const meta = frappe.get_meta(this.doctype);
					const field = (meta.fields || []).find(f => f.options === "Email");
					this.generic_field = field ? field.fieldname : null;
					resolve();
				});
			});
		},
		is_checked(row) {
			return row.status === "admissible" && this.checked.includes(row.canonical_email);
		},
		// @dokos
		toggle_all(checked) {
			if (this.is_read_only || this.submitting) return;
			this.checked = checked ? [...this.admissible_emails] : [];
			if (!checked) this.generic_choices = {};
		},
		toggle(row) {
			if (this.is_read_only || !row.canonical_email || row.status !== "admissible") {
				return;
			}
			const index = this.checked.indexOf(row.canonical_email);
			if (index === -1) {
				this.checked.push(row.canonical_email);
			} else {
				this.checked.splice(index, 1);
			}
		},
		is_exclusive_generic_candidate(row) {
			if (!this.can_create_contact || this.is_read_only || row.status !== "admissible") {
				return false;
			}
			const peers = this.candidates.filter(
				candidate =>
					candidate.reference_doctype === row.reference_doctype &&
					candidate.reference_name === row.reference_name &&
					candidate.status !== "no_email"
			);
			return (
				peers.length === 1 &&
				peers[0].row_key === row.row_key &&
				Boolean(row.canonical_email)
			);
		},
		set_generic_choice({ email, choice }) {
			if (!email?.show_exclusive_generic_choice || this.is_read_only) return;
			this.generic_choices = { ...this.generic_choices, [email.row_key]: choice };
			const index = this.checked.indexOf(email.canonical_email);
			if (choice === "generic" && index === -1) {
				this.checked.push(email.canonical_email);
			} else if (choice === "contact" && index !== -1) {
				this.checked.splice(index, 1);
			}
		},
		complete_record(row) {
			const target =
				row.completion_target ||
				(row.contact ? { doctype: "Contact", name: row.contact } : null);
			if (!target) return;
			if (!this.on_complete_record) {
				if (this.on_complete_contact && target.doctype === "Contact") {
					this.on_complete_contact({
						contact: target.name,
						list_name: this.list_name,
						selection_mode: this.selection_mode
					});
					return;
				}
				frappe.set_route("Form", target.doctype, target.name);
				return;
			}
			this.on_complete_record({
				target,
				list_name: this.list_name,
				selection_mode: this.selection_mode
			});
		},
		async submit() {
			if (!this.can_submit) {
				return;
			}
			this.submitting = true;
			this.on_submitting?.(true);
			try {
				const selected_emails = [...this.selectable_checked];
				for (const row of this.selected_contact_rows) {
					const created_email = await this.on_create_contact?.({
						...row,
						list_name: this.list_name,
						selection_mode: this.selection_mode
					});
					if (!created_email) return;
				}
				if (this.selected_contact_rows.length) {
					await this.load_preview(this.list_name, selected_emails);
					if (!this.list_loaded || !this.selectable_checked.length) return;
				}
				const result = await frappe.xcall(ADD_METHOD, {
					references: this.references,
					email_group: this.list_name,
					selection: this.selectable_checked,
					selection_mode: this.selection_mode,
					generic_email_field: this.generic_field,
					allow_generic_fallback: Number(this.allow_generic_fallback),
					source_email_group: this.source_email_group,
					filter_context: this.filter_context,
					// @dokos
					legal_basis: this.legal_basis || null,
					keep_updated: this.keep_updated,
					select_all: this.is_sample
				});
				// @dokos
				if (result.queued) {
					this.track_add_job(this.list_name, result.job_id);
					this.on_close();
					return;
				}
				this.show_add_result(result);
			} catch {
				frappe.msgprint({
					message: __("Unable to add the selected addresses. Please try again."),
					indicator: "red"
				});
			} finally {
				this.submitting = false;
				this.on_submitting?.(false);
			}
		},
		// @dokos
		async track_add_job(email_group, job_id) {
			frappe.email_group_background_add.start(email_group, job_id, result =>
				this.show_add_result(result, false)
			);
		},
		// @dokos
		show_add_result(result, close = true) {
			if (result.filter_changed) {
				frappe.msgprint(
					__("The matching documents have changed. Preview the filter again.")
				);
				return;
			}
			frappe.email_group_background_add.show_result(result, {
				documents: this.docnames.length,
				candidates: this.candidate_count,
				selected: this.selectable_checked.length
			});
			if (this.on_added) {
				this.on_added(result);
			}
			if (close) this.on_close();
		},
		close() {
			this.on_close();
		},
		back_to_filters() {
			if (!this.submitting) this.on_back?.();
		}
	}
};
</script>

<style>
/* @dokos */
.email-group-dialog__selection-mode {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	justify-content: space-between;
	gap: var(--spacing-2, 8px);
	padding: var(--spacing-3, 12px);
	border-radius: var(--radius-md);
	background: var(--control-bg);
}

/* @dokos */
.email-group-dialog__fallback {
	display: flex;
	align-items: center;
	gap: var(--spacing-2, 8px);
	flex-basis: 100%;
	margin: var(--spacing-2, 8px) 0 0;
	font-weight: normal;
}

/* @dokos */
.email-group-add-tabs {
	display: inline-flex;
	flex-wrap: wrap;
	gap: var(--spacing-1, 4px);
	max-width: 100%;
	padding: var(--spacing-1, 4px);
	margin-bottom: var(--spacing-4, 16px);
	border-radius: var(--radius-md);
	background: var(--control-bg);
}

/* @dokos */
.email-group-add-tabs .es-button[aria-pressed="true"] {
	background: var(--card-bg);
	box-shadow: var(--shadow-sm);
	font-weight: var(--weight-semibold, 600);
}

/* @dokos */
.email-group-add-dialog .modal-dialog { max-width: min(800px, calc(100% - 2rem)); }

/* @dokos */
@media (min-width: 576px) {
	.email-group-add-dialog[data-source-tab="group"] .form-column > form {
		display: grid;
		grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
		column-gap: var(--spacing-4, 16px);
		align-items: end;
	}
	.email-group-add-dialog[data-source-tab="group"] .form-column > form > * {
		grid-column: 1 / -1;
	}
	.email-group-add-dialog[data-source-tab="group"] .frappe-control[data-fieldname="source_group"] {
		grid-column: 1;
	}
	.email-group-add-dialog[data-source-tab="group"] .frappe-control[data-fieldname="include_children"] {
		grid-column: 2;
	}
	.email-group-add-dialog[data-source-tab="group"] .frappe-control[data-fieldname="include_children"] .checkbox {
		display: flex;
		align-items: center;
		min-height: var(--input-height, 30px);
	}
}

/* @dokos */
.email-group-add-dialog__subtitle {
	margin-top: var(--spacing-1, 4px);
	color: var(--text-muted);
	font-size: var(--text-sm);
	font-weight: var(--weight-regular, 400);
}

/* @dokos */
.email-group-dialog__results {
	border: 1px solid var(--border-color);
	border-radius: var(--radius-md);
	overflow: hidden;
}

/* @dokos */
.email-group-dialog__results .email-group-dialog-row:last-child { border-bottom: 0; }

/* @dokos */
.email-group-dialog__counts {
	display: flex;
	flex-wrap: wrap;
	gap: var(--spacing-1, 4px);
	margin-top: var(--spacing-2, 8px);
}

/* @dokos */
.email-group-dialog__show-all {
	margin-top: var(--spacing-2, 8px);
}

.email-group-dialog__back {
	flex: 0 0 auto;
	white-space: nowrap;
}

.email-group-dialog__footer-summary {
	min-width: 0;
}

.email-group-dialog__missing-email-rows summary {
	display: flex;
	align-items: center;
	list-style: none;
	cursor: pointer;
}

.email-group-dialog__missing-email-rows summary::-webkit-details-marker {
	display: none;
}

.email-group-dialog__chevron {
	width: 7px;
	height: 7px;
	flex: 0 0 7px;
	margin: 0 var(--margin-sm) 2px 2px;
	border-right: 1.5px solid currentColor;
	border-bottom: 1.5px solid currentColor;
	transform: rotate(-45deg);
	transition: transform 120ms ease;
}

.email-group-dialog__missing-email-rows[open] .email-group-dialog__chevron {
	transform: rotate(45deg);
}
</style>
