<template>
	<div>
		<!-- @dokos -->
		<div class="text-muted small mb-2" aria-live="polite">
			{{ __("{0} documents selected", [docnames.length]) }}
			<span v-if="list_loaded">
				· {{ __("{0} unique candidate addresses", [candidate_count]) }}</span
			>
		</div>
		<div v-if="list_info" class="text-muted small mb-2">
			<span>{{ list_info.nature }}</span>
			<span class="es-badge ml-2">{{ list_info.mode }}</span>
			<span class="ml-2">{{ list_info.active_count }}</span>
		</div>

		<div class="d-flex justify-content-between align-items-center mb-2">
			<span>{{ __("People to subscribe") }}</span>
			<div role="radiogroup" :aria-label="__('People to subscribe')">
				<label class="mr-2">
					<input
						type="radio"
						name="email-group-selection-mode"
						value="Primary Contact"
						:checked="selection_mode === 'Primary Contact'"
						:disabled="submitting"
						@change="set_mode('Primary Contact')"
					/>
					{{ __("Primary contact") }}
				</label>
				<label>
					<input
						type="radio"
						name="email-group-selection-mode"
						value="All Contacts"
						:checked="selection_mode === 'All Contacts'"
						:disabled="submitting"
						@change="set_mode('All Contacts')"
					/>
					{{ __("All contacts") }}
				</label>
			</div>
		</div>

		<div v-if="loading" class="text-muted p-3 text-center">{{ __("Loading…") }}</div>

		<div v-else-if="load_error" class="text-muted p-3" role="alert">{{ load_error }}</div>

		<template v-else>
			<div class="text-muted small mb-1">
				{{ __("Document contacts") }} · {{ contact_rows.length }}
			</div>
			<candidate-row
				v-for="row in contact_rows"
				:key="row.group_key"
				:row="row"
				:checked-emails="checked"
				:selection-read-only="selection_read_only"
				:can-create-contact="can_create_contact"
				@toggle="toggle"
				@complete="complete_record"
			/>

			<div v-if="generic_rows.length" class="text-muted small mt-3 mb-1">
				{{ __("Record address") }}
			</div>
			<candidate-row
				v-for="row in generic_rows"
				:key="row.row_key"
				:row="row"
				:checked-emails="checked"
				:selection-read-only="selection_read_only"
				:can-create-contact="can_create_contact"
				@toggle="toggle"
				@create-contact="create_contact"
			/>
			<div v-if="generic_rows.length && can_create_contact" class="text-muted small mb-2">
				{{ __("Add this address as a generic address, or create a contact for it.") }}
			</div>

			<div
				v-if="!contact_rows.length && !generic_rows.length && list_loaded"
				class="text-muted p-3 text-center"
			>
				{{ empty_message }}
			</div>
		</template>

		<div class="d-flex justify-content-between align-items-center mt-3 pt-2 border-top">
			<div>
				<div class="font-weight-bold">{{ add_summary }}</div>
				<div class="text-muted small">{{ exclusion_summary }}</div>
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

const PREVIEW_METHOD = "frappe.email.doctype.email_group.email_group_resolver.preview_candidates";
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
	"support",
]);

// @dokos
export default {
	name: "EmailGroupDialog",
	components: {
		CandidateRow,
	},
	props: {
		doctype: {
			type: String,
			required: true,
		},
		docnames: {
			type: Array,
			required: true,
		},
		source_email_group: {
			type: String,
			default: null,
		},
		on_submitting: {
			type: Function,
			default: null,
		},
		on_added: {
			type: Function,
			default: null,
		},
		on_create_list: {
			type: Function,
			default: null,
		},
		on_create_contact: {
			type: Function,
			default: null,
		},
		on_complete_contact: {
			type: Function,
			default: null,
		},
		can_create_contact: {
			type: Boolean,
			default: false,
		},
		can_create_list: {
			type: Boolean,
			default: false,
		},
		selection_read_only: {
			type: Boolean,
			default: false,
		},
		on_close: {
			type: Function,
			required: true,
		},
	},
	data() {
		return {
			list_name: null,
			list_info: null,
			selection_mode: "Primary Contact",
			generic_field: null,
			candidates: [],
			checked: [],
			loading: false,
			submitting: false,
			list_loaded: false,
			load_error: null,
			preview_version: 0,
		};
	},
	beforeUnmount() {
		this.preview_version++;
	},
	computed: {
		references() {
			return this.docnames.map((name) => ({
				reference_doctype: this.doctype,
				reference_name: name,
			}));
		},
		candidate_count() {
			return new Set(this.candidates.map((row) => row.canonical_email).filter(Boolean)).size;
		},
		contact_rows() {
			const groups = new Map();
			for (const candidate of this.candidates.filter((row) => !row.is_fallback)) {
				const key = candidate.contact || candidate.row_key;
				const group = groups.get(key) || {
					...candidate,
					group_key: key,
					emails: [],
				};
				if (!groups.has(key)) groups.set(key, group);
				const existing = group.emails.find(
					(row) =>
						row.canonical_email && row.canonical_email === candidate.canonical_email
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
			return this.candidates.filter((row) => row.is_fallback);
		},
		selectable_checked() {
			const admissible = new Set(
				this.candidates
					.filter((row) => row.status === "admissible" && row.canonical_email)
					.map((row) => row.canonical_email)
			);
			return [...new Set(this.checked)].filter((email) => admissible.has(email));
		},
		can_submit() {
			return (
				Boolean(this.list_name) &&
				this.selectable_checked.length > 0 &&
				!this.submitting &&
				!this.loading &&
				this.list_loaded
			);
		},
		add_label() {
			return __("Add ({0})", [this.selectable_checked.length]);
		},
		add_summary() {
			const count = this.selectable_checked.length;
			if (count === 0) {
				return __("No address can be added");
			}
			return count === 1
				? __("1 address will be added")
				: __("{0} addresses will be added", [count]);
		},
		exclusion_summary() {
			const counts = new Map();
			for (const row of this.candidates) {
				if (!["duplicate", "excluded", "no_permission"].includes(row.status)) continue;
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
			]
				.filter(Boolean)
				.join(" · ");
		},
		empty_message() {
			return __("Nobody can be added from the selected documents.");
		},
	},
	methods: {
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
			this.candidates = [];
			this.list_info = null;
			this.list_loaded = false;
			this.load_error = null;
			if (!list_name) return;
			try {
				const [doc] = await Promise.all([
					frappe.db.get_doc("Email Group", list_name),
					this.load_generic_field(),
				]);
				if (version !== this.preview_version) return;
				const result = await frappe.xcall(PREVIEW_METHOD, {
					references: this.references,
					email_group: list_name,
					selection_mode,
					generic_email_field: this.generic_field,
					allow_generic_fallback: true,
					source_email_group: this.source_email_group,
				});
				if (version !== this.preview_version) return;
				this.candidates = (result.results || []).map((row, index) => ({
					...row,
					row_key: JSON.stringify([
						row.reference_doctype,
						row.reference_name,
						row.contact,
						row.canonical_email,
						index,
					]),
				}));
				if (preselected_email) {
					const matching = this.candidates.find(
						(row) =>
							row.status === "admissible" &&
							row.canonical_email === String(preselected_email).trim().toLowerCase()
					);
					if (matching) this.checked = [matching.canonical_email];
				} else if (this.selection_read_only) {
					this.checked = [
						...new Set(
							this.candidates
								.filter(
									(row) => row.status === "admissible" && row.canonical_email
								)
								.map((row) => row.canonical_email)
						),
					];
				} else {
					this.checked = this.candidates
						.filter(
							(row) =>
								row.is_fallback &&
								row.status === "admissible" &&
								GENERIC_EMAIL_PREFIXES.has(
									row.email.split("@", 1)[0].toLowerCase()
								)
						)
						.map((row) => row.canonical_email);
				}
				this.list_info = {
					nature: doc.email_group_type,
					mode: doc.membership_mode,
					active_count: __("{0} active members", [doc.total_subscribers]),
				};
				this.list_loaded = true;
			} catch (error) {
				if (version === this.preview_version) {
					this.load_error = __(
						"Unable to load the candidates. Select the mailing list again to retry."
					);
				}
			} finally {
				if (version === this.preview_version) this.loading = false;
			}
		},
		load_generic_field() {
			if (this.doctype === "Contact" || this.doctype === "User" || this.generic_field) {
				return Promise.resolve();
			}
			return new Promise((resolve) => {
				frappe.model.with_doctype(this.doctype, () => {
					const meta = frappe.get_meta(this.doctype);
					const field = (meta.fields || []).find((f) => f.options === "Email");
					this.generic_field = field ? field.fieldname : null;
					resolve();
				});
			});
		},
		is_checked(row) {
			return row.status === "admissible" && this.checked.includes(row.canonical_email);
		},
		toggle(row) {
			if (this.selection_read_only || !row.canonical_email || row.status !== "admissible") {
				return;
			}
			const index = this.checked.indexOf(row.canonical_email);
			if (index === -1) {
				this.checked.push(row.canonical_email);
			} else {
				this.checked.splice(index, 1);
			}
		},
		complete_record(row) {
			if (!row.contact) return;
			if (!this.on_complete_contact) {
				frappe.set_route("Form", "Contact", row.contact);
				return;
			}
			this.on_complete_contact({
				contact: row.contact,
				list_name: this.list_name,
				selection_mode: this.selection_mode,
			});
		},
		create_contact(row) {
			if (!this.can_create_contact || !row.email) return;
			this.on_create_contact?.(
				{
					...row,
					list_name: this.list_name,
					selection_mode: this.selection_mode,
				},
				(email) => this.load_preview(this.list_name, email)
			);
		},
		submit() {
			if (!this.can_submit) {
				return;
			}
			this.submitting = true;
			this.on_submitting?.(true);
			frappe
				.xcall(ADD_METHOD, {
					references: this.references,
					email_group: this.list_name,
					selection: this.selectable_checked,
					selection_mode: this.selection_mode,
					generic_email_field: this.generic_field,
					allow_generic_fallback: true,
					source_email_group: this.source_email_group,
				})
				.then((result) => {
					const summary = result.summary || {};
					const parts = [
						__(
							"{0} documents selected, {1} unique candidate addresses, {2} addresses added, {3} selected addresses not added",
							[
								summary.documents ?? this.docnames.length,
								summary.candidates ?? this.candidate_count,
								summary.added ?? 0,
								summary.not_added ?? 0,
							]
						),
					];
					if (summary.no_permission) {
						parts.push(__("{0} documents not permitted", [summary.no_permission]));
					}
					if (summary.excluded) {
						parts.push(__("{0} excluded addresses", [summary.excluded]));
					}
					if (summary.no_contact) {
						parts.push(__("{0} without a contact", [summary.no_contact]));
					}
					if (summary.no_email) {
						parts.push(__("{0} without an email address", [summary.no_email]));
					}
					frappe.msgprint(parts.join("<br>"));
					if (this.on_added) {
						this.on_added(result);
					}
					this.on_close();
				})
				.catch(() => {
					frappe.msgprint({
						message: __("Unable to add the selected addresses. Please try again."),
						indicator: "red",
					});
				})
				.finally(() => {
					this.submitting = false;
					this.on_submitting?.(false);
				});
		},
		close() {
			this.on_close();
		},
	},
};
</script>
