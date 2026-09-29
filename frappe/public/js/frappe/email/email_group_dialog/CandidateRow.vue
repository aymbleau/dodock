<template>
	<!-- @dokos -->
	<div class="email-group-dialog-row">
		<input
			type="checkbox"
			:checked="checked"
			:disabled="!selectable"
			@click="$emit('toggle')"
		/>
		<div class="flex-grow-1">
			<div class="font-weight-bold">{{ title }}</div>
			<div class="text-muted small">{{ row.email || __("No email address") }}</div>
		</div>
		<span v-if="badge" class="es-badge" :data-theme="badge_theme">{{ badge }}</span>
		<a v-if="show_complete" @click.prevent="$emit('complete')">{{
			__("Complete the record")
		}}</a>
	</div>
</template>

<script>
const REASON_LABELS = {
	already_member: "Already subscribed",
	email_group: "Unsubscribed from this list",
	email_group_type: "Unsubscribed from this list",
	all_email_groups: "Unsubscribed from all lists",
	global_email_unsubscribe: "Globally unsubscribed",
	legacy_unsubscribe: "Unsubscribed",
	contact_unsubscribed: "Commercially opposed",
	duplicate_in_batch: "Already listed",
	doctype_disabled: "Disabled for this document",
	no_permission: "Not permitted",
};

// @dokos
export default {
	name: "CandidateRow",
	props: {
		row: {
			type: Object,
			required: true,
		},
		checked: {
			type: Boolean,
			default: false,
		},
	},
	emits: ["toggle", "complete"],
	computed: {
		selectable() {
			return this.row.status === "admissible" && Boolean(this.row.canonical_email);
		},
		title() {
			if (this.row.contact) {
				return this.row.contact;
			}
			if (this.row.is_fallback) {
				return this.row.email;
			}
			return this.row.reference_name || this.row.email || "";
		},
		badge() {
			if (this.row.is_fallback) {
				return __("Generic address");
			}
			if (this.row.status === "duplicate") {
				return __(REASON_LABELS[this.row.reason] || "Already subscribed");
			}
			if (this.row.status === "excluded" || this.row.status === "no_permission") {
				return __(REASON_LABELS[this.row.reason] || "Excluded");
			}
			return null;
		},
		badge_theme() {
			if (this.row.status === "duplicate") {
				return "green";
			}
			if (this.row.status === "excluded" || this.row.status === "no_permission") {
				return "amber";
			}
			return undefined;
		},
		show_complete() {
			return this.row.status === "no_email" && Boolean(this.row.contact);
		},
	},
};
</script>

<style>
.email-group-dialog-row {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	padding: var(--padding-xs) 0;
	border-bottom: 1px solid var(--border-color);
}
</style>
