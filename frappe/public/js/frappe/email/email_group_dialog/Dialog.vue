<template>
	<div>
		<div v-if="list_info" class="text-muted small mb-2">
			<span>{{ list_info.nature }}</span>
			<span class="badge ml-2">{{ list_info.mode }}</span>
			<span class="ml-2">{{ list_info.active_count }}</span>
			<a class="ml-2" @click.prevent>{{ __("Create a new list") }}</a>
		</div>

		<div class="d-flex justify-content-between align-items-center mb-2">
			<span>{{ __("People to subscribe") }}</span>
			<div class="btn-group btn-group-sm" role="group">
				<button
					type="button"
					class="btn"
					:class="selection_mode === 'Primary Contact' ? 'btn-primary' : 'btn-default'"
					@click="set_mode('Primary Contact')"
				>
					{{ __("Primary contact") }}
				</button>
				<button
					type="button"
					class="btn"
					:class="selection_mode === 'All Contacts' ? 'btn-primary' : 'btn-default'"
					@click="set_mode('All Contacts')"
				>
					{{ __("All contacts") }}
				</button>
			</div>
		</div>

		<div v-if="loading" class="text-muted p-3 text-center">{{ __("Loading…") }}</div>

		<template v-else>
			<div class="text-muted small mb-1">{{ __("Document contacts") }} · {{ contact_rows.length }}</div>
			<candidate-row
				v-for="row in contact_rows"
				:key="row.canonical_email || row.reference_name + (row.contact || '')"
				:row="row"
				:checked="is_checked(row)"
				@toggle="toggle(row)"
				@complete="complete_record(row)"
			/>

			<div v-if="generic_rows.length" class="text-muted small mt-3 mb-1">
				{{ __("Record address") }}
			</div>
			<candidate-row
				v-for="row in generic_rows"
				:key="row.canonical_email"
				:row="row"
				:checked="is_checked(row)"
				@toggle="toggle(row)"
			/>

			<div v-if="!contact_rows.length && !generic_rows.length && list_loaded" class="text-muted p-3 text-center">
				{{ empty_message }}
			</div>
		</template>

		<div class="d-flex justify-content-between align-items-center mt-3 pt-2 border-top">
			<div>
				<div class="font-weight-bold">{{ add_summary }}</div>
				<div class="text-muted small">{{ exclusion_summary }}</div>
			</div>
			<div>
				<button type="button" class="btn btn-default btn-sm mr-2" @click="close">
					{{ __("Cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-primary btn-sm"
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
		docname: {
			type: String,
			required: true,
		},
		get_list_name: {
			type: Function,
			required: true,
		},
		on_added: {
			type: Function,
			default: null,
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
		};
	},
	computed: {
		contact_rows() {
			return this.candidates.filter((row) => !row.is_fallback);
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
			return Boolean(this.list_name) && this.selectable_checked.length > 0 && !this.submitting;
		},
		add_label() {
			return __("Add ({0})", [this.selectable_checked.length]);
		},
		add_summary() {
			const count = this.selectable_checked.length;
			if (count === 0) {
				return __("No address can be added");
			}
			return count === 1 ? __("1 address will be added") : __("{0} addresses will be added", [count]);
		},
		exclusion_summary() {
			const names = {
				duplicate: [],
				excluded: [],
			};
			for (const row of this.candidates) {
				if (row.status === "duplicate" && row.email) {
					names.duplicate.push(row.email);
				} else if (row.status === "excluded" && row.email) {
					names.excluded.push(row.email);
				}
			}
			const parts = [];
			if (names.duplicate.length) {
				parts.push(__("{0} already listed", [names.duplicate.join(", ")]));
			}
			if (names.excluded.length) {
				parts.push(__("{0} stays unsubscribed", [names.excluded.join(", ")]));
			}
			return parts.join(" · ");
		},
		empty_message() {
			return __("Nobody can be added from this document.");
		},
	},
	methods: {
		set_mode(mode) {
			if (this.selection_mode === mode) {
				return;
			}
			this.selection_mode = mode;
			this.load_preview(this.list_name);
		},
		load_preview(list_name) {
			if (!list_name) {
				return;
			}
			this.list_name = list_name;
			this.loading = true;
			this.checked = [];
			Promise.all([this.load_list_info(list_name), this.load_generic_field()]).then(() => {
				frappe
					.xcall(PREVIEW_METHOD, {
						references: [{ reference_doctype: this.doctype, reference_name: this.docname }],
						email_group: list_name,
						selection_mode: this.selection_mode,
						generic_email_field: this.generic_field,
						allow_generic_fallback: true,
					})
					.then((result) => {
						this.candidates = result.results || [];
						this.list_loaded = true;
					})
					.finally(() => {
						this.loading = false;
					});
			});
		},
		load_list_info(list_name) {
			return frappe.db
				.get_doc("Email Group", list_name)
				.then((doc) => {
					this.list_info = {
						nature: doc.email_group_type,
						mode: doc.membership_mode,
						active_count: __("{0} active members", [doc.total_subscribers]),
					};
				})
				.catch(() => {
					this.list_info = null;
				});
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
			return row.canonical_email ? this.checked.includes(row.canonical_email) : false;
		},
		toggle(row) {
			if (!row.canonical_email || row.status !== "admissible") {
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
			if (row.contact) {
				frappe.set_route("Form", "Contact", row.contact);
			}
		},
		submit() {
			if (!this.can_submit) {
				return;
			}
			this.submitting = true;
			frappe
				.xcall(ADD_METHOD, {
					references: [{ reference_doctype: this.doctype, reference_name: this.docname }],
					email_group: this.list_name,
					selection: this.selectable_checked,
					selection_mode: this.selection_mode,
					generic_email_field: this.generic_field,
					allow_generic_fallback: true,
				})
				.then((result) => {
					this.submitting = false;
					const added = result.counts ? result.counts.added : 0;
					frappe.msgprint(__("{0} addresses added", [added]));
					if (this.on_added) {
						this.on_added(result);
					}
					this.on_close();
				})
				.catch(() => {
					this.submitting = false;
				});
		},
		close() {
			this.on_close();
		},
	},
};
</script>
