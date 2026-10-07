<template>
	<!-- @dokos -->
	<div class="email-group-dialog-row">
		<span class="email-group-avatar" aria-hidden="true">
			<img v-if="row.image" :src="row.image" :alt="title" />
			<span v-else>{{ initials }}</span>
		</span>
		<div class="flex-grow-1">
			<div class="font-weight-bold">{{ title }}</div>
			<div v-if="row.designation" class="text-muted small">{{ row.designation }}</div>
			<div v-for="email in emails" :key="email.row_key" class="email-group-dialog-email">
				<div v-if="email.show_exclusive_generic_choice" class="email-group-generic-choice">
					<label>
						<input
							type="radio"
							:name="`generic-choice-${email.row_key}`"
							value="generic"
							:checked="generic_choice(email) === 'generic'"
							:disabled="selection_read_only"
							@change="$emit('generic-choice', { email, choice: 'generic' })"
						/>
						<span>{{ __("Add as a generic address") }}</span>
						<span class="es-badge" data-theme="green">{{ __("Suggested") }}</span>
					</label>
					<small>{{ __("The address will be linked to the record without an associated person.") }}</small>
					<label>
						<input
							type="radio"
							:name="`generic-choice-${email.row_key}`"
							value="contact"
							:checked="generic_choice(email) === 'contact'"
							:disabled="selection_read_only"
							@change="$emit('generic-choice', { email, choice: 'contact' })"
						/>
						<span>{{ __("Create a contact from this address") }}</span>
					</label>
					<small>{{ __("Choose this if the address belongs to a person. The contact will be linked and subscribed.") }}</small>
					<div class="email-group-generic-choice__address">{{ email.email }}</div>
				</div>
				<input
					v-else
					type="checkbox"
					:checked="is_checked(email)"
					:disabled="!selectable(email)"
					@click="$emit('toggle', email)"
				/>
				<span v-if="!email.show_exclusive_generic_choice" class="text-muted small">{{ email.email || __("No email address") }}</span>
				<span v-if="badge(email) && !email.show_exclusive_generic_choice" class="es-badge" :data-theme="badge_theme(email)">{{
					badge(email)
				}}</span>
				<a v-if="show_complete(email)" @click.prevent="$emit('complete', email)">{{
					__("Complete the record")
				}}</a>
			</div>
		</div>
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
		checked_emails: {
			type: Array,
			default: () => [],
		},
		selection_read_only: {
			type: Boolean,
			default: false,
		},
	},
	emits: ["toggle", "complete", "generic-choice"],
	computed: {
		emails() {
			return this.row.emails || [this.row];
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
	},
	methods: {
		selectable(email) {
			return (
				email.status === "admissible" &&
				Boolean(email.canonical_email) &&
				!this.selection_read_only
			);
		},
		is_checked(email) {
			return (
				email.status === "admissible" &&
				this.checked_emails.includes(email.canonical_email)
			);
		},
		generic_choice(email) {
			return email.generic_choice || "generic";
		},
		badge(email) {
			if (email.is_fallback) {
				return __("Generic address");
			}
			if (email.is_primary_email && email.status === "admissible") {
				return __("Primary email");
			}
			if (email.status === "duplicate") {
				return __(REASON_LABELS[email.reason] || "Already subscribed");
			}
			if (email.status === "excluded" || email.status === "no_permission") {
				return __(REASON_LABELS[email.reason] || "Excluded");
			}
			return null;
		},
		badge_theme(email) {
			if (email.is_primary_email && email.status === "admissible") {
				return undefined;
			}
			if (email.status === "duplicate") {
				return "green";
			}
			if (email.status === "excluded" || email.status === "no_permission") {
				return "amber";
			}
			return undefined;
		},
		show_complete(email) {
			return email.status === "no_email" && Boolean(email.contact);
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

.email-group-dialog-email {
	display: flex;
	align-items: center;
	gap: var(--margin-xs);
	margin-top: var(--margin-xs);
}

/* @dokos */
.email-group-generic-choice {
	display: grid;
	gap: var(--padding-xs);
	padding: var(--padding-sm);
	border: 1px solid var(--border-color);
	border-radius: var(--radius-md);
}

.email-group-generic-choice__address {
	margin-left: 22px;
	color: var(--text-muted);
	font-size: var(--text-sm);
}

.email-group-generic-choice label {
	display: flex;
	align-items: center;
	gap: var(--margin-xs);
	margin: 0;
	font-weight: var(--weight-medium, 500);
}

.email-group-generic-choice small {
	margin-left: 22px;
	color: var(--text-muted);
}
</style>
