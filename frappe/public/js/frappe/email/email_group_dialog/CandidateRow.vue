<template>
	<!-- @dokos -->
	<div class="email-group-dialog-row">
		<input
			type="checkbox"
			:checked="checked"
			:disabled="!selectable"
			@click="$emit('toggle')"
		/>
		<span class="email-group-avatar" aria-hidden="true">
			<img v-if="row.image" :src="row.image" :alt="title" />
			<span v-else>{{ initials }}</span>
		</span>
		<div class="flex-grow-1">
			<div class="font-weight-bold">{{ title }}</div>
			<div v-if="row.designation" class="text-muted small">{{ row.designation }}</div>
			<div class="text-muted small">{{ row.email || __("No email address") }}</div>
		</div>
		<span v-if="badge" class="es-badge" :data-theme="badge_theme">{{ badge }}</span>
		<a v-if="show_complete" @click.prevent="$emit('complete')">{{
			__("Complete the record")
		}}</a>
		<a v-if="show_create_contact" @click.prevent="$emit('create-contact')">{{
			__("Create a contact")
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
		can_create_contact: {
			type: Boolean,
			default: false,
		},
	},
	emits: ["toggle", "complete", "create-contact"],
	computed: {
		selectable() {
			return this.row.status === "admissible" && Boolean(this.row.canonical_email);
		},
		title() {
			if (this.row.full_name) {
				return this.row.full_name;
			}
			if (this.row.is_fallback) {
				return this.row.email;
			}
			return this.row.reference_name || this.row.email || "";
		},
		initials() {
			const words = String(this.title).trim().split(/\s+/).filter(Boolean);
			if (!words.length) return "@";
			if (this.row.is_fallback && !this.row.full_name) return "@";
			return words
				.slice(0, 2)
				.map((word) => word[0])
				.join("")
				.toUpperCase();
		},
		badge() {
			if (this.row.is_fallback) {
				return __("Generic address");
			}
			if (this.row.is_primary_contact && this.row.status === "admissible") {
				return __("Primary contact");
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
			if (this.row.is_primary_contact && this.row.status === "admissible") {
				return undefined;
			}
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
		show_create_contact() {
			return (
				this.can_create_contact &&
				this.row.is_fallback &&
				Boolean(this.row.email && this.row.reference_doctype && this.row.reference_name)
			);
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

.email-group-avatar {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 32px;
	height: 32px;
	flex: 0 0 32px;
	border-radius: 50%;
	background-color: var(--control-bg);
	color: var(--text-muted);
	font-size: var(--text-sm);
	font-weight: var(--weight-bold);
	overflow: hidden;
}

.email-group-avatar img {
	width: 100%;
	height: 100%;
	object-fit: cover;
}
</style>
