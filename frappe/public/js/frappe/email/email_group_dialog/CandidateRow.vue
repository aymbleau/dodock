<template>
	<!-- @dokos -->
	<div class="email-group-dialog-row">
		<input
			v-if="single_selectable_email"
			type="checkbox"
			:aria-label="single_selectable_email.email || title"
			:checked="checkedEmails.includes(single_selectable_email.canonical_email)"
			:disabled="!selectable(single_selectable_email)"
			@change="$emit('toggle', single_selectable_email)"
		/>
		<span class="email-group-avatar" aria-hidden="true">
			<img v-if="row.image" :src="row.image" :alt="title" />
			<span v-else>{{ initials }}</span>
		</span>
		<div class="email-group-dialog-row__content" :class="{ 'has-generic-choice': emails.some(email => email.show_exclusive_generic_choice) }">
			<div class="font-weight-bold email-group-dialog-row__title" :title="title">{{ title }}</div>
			<div v-if="row.designation" class="text-muted small">{{ row.designation }}</div>
			<!-- @dokos -->
			<div v-for="email in emails" :key="email.row_key" class="email-group-dialog-email">
				<div
					v-if="email.show_exclusive_generic_choice"
					class="email-group-generic-choice"
					role="radiogroup"
					:aria-label="__('Address choice')"
				>
					<div class="email-group-generic-choice__option" :title="__('The address will be linked to the record without an associated person.')">
						<label
							class="email-group-dialog__radio-button"
							:class="{ 'is-selected': generic_choice(email) === 'generic' }"
						>
							<input
								type="radio"
								:name="`generic-choice-${email.row_key}`"
								value="generic"
								:aria-label="__('Add as a generic address')"
								:title="__('The address will be linked to the record without an associated person.')"
								:checked="generic_choice(email) === 'generic'"
							:disabled="selectionReadOnly"
								@change="$emit('generic-choice', { email, choice: 'generic' })"
							/>
							<span>{{ __("Generic address") }}</span>
						</label>
					</div>
					<div class="email-group-generic-choice__option" :title="__('Choose this if the address belongs to a person. The contact will be linked and subscribed.')">
						<label
							class="email-group-dialog__radio-button"
							:class="{ 'is-selected': generic_choice(email) === 'contact' }"
						>
							<input
								type="radio"
								:name="`generic-choice-${email.row_key}`"
								value="contact"
								:aria-label="__('Create a contact from this address')"
								:title="__('Choose this if the address belongs to a person. The contact will be linked and subscribed.')"
								:checked="generic_choice(email) === 'contact'"
							:disabled="selectionReadOnly"
								@change="$emit('generic-choice', { email, choice: 'contact' })"
							/>
							<span>{{ __("Create a contact") }}</span>
						</label>
					</div>
				</div>
				<input
					v-else-if="!single_selectable_email"
					type="checkbox"
					:aria-label="email.email || title"
					:checked="checkedEmails.includes(email.canonical_email)"
					:disabled="!selectable(email)"
					@change="$emit('toggle', email)"
				/>
				<span v-if="!email.show_exclusive_generic_choice && email.email !== title" class="text-muted small">{{
					email.email || __("No email address")
				}}</span>
				<span v-if="error_reason(email)" class="text-muted small">
					{{ error_reason(email) }}
				</span>
				<button
					v-if="show_create_contact(email)"
					type="button"
					class="es-button email-group-dialog__create-contact"
					@click="$emit('create-contact', email)"
				>
					{{ __("Create a contact") }}
				</button>
			</div>
		</div>
		<div v-if="row.reference_doctype === 'Customer' && row.reference_name && row.reference_name !== title" class="email-group-dialog-row__reference">
			{{ row.reference_name }}
		</div>
		<div class="email-group-dialog-row__statuses">
			<div v-for="email in emails" :key="email.row_key" class="email-group-dialog-row__status">
				<span v-if="emails.length > 1" class="text-muted small">{{ email.email }}</span>
				<button v-if="show_complete(email)" type="button" class="es-badge email-group-dialog-row__status-action" :data-theme="row_status_theme(email)" @click="$emit('complete', email)">{{ row_status(email) }}</button>
				<span v-else-if="row_status(email)" class="es-badge" :data-theme="row_status_theme(email)">{{ row_status(email) }}</span>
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
const ERROR_REASON_LABELS = {
	missing_reference: "The selected record is invalid",
	missing_document: "The selected record is no longer available",
	missing_email: "No email address was found",
	missing_generic_email_field: "No readable email field was found",
	invalid_email: "Invalid email address",
};

// @dokos
export default {
	name: "CandidateRow",
	props: {
		row: {
			type: Object,
			required: true,
		},
		checkedEmails: {
			type: Array,
			default: () => [],
		},
		selectionReadOnly: {
			type: Boolean,
			default: false,
		},
		canCreateContact: {
			type: Boolean,
			default: false,
		},
	},
	emits: ["toggle", "complete", "generic-choice", "create-contact"],
	computed: {
		emails() {
			return this.row.emails || [this.row];
		},
		single_selectable_email() {
			return this.emails.length === 1 && !this.emails[0].show_exclusive_generic_choice
				? this.emails[0] : null;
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
		row_status(email) {
			if (email.status === "no_email") return this.show_complete(email) ? __("Complete the record", null, "Email Group") : __("No email address");
			if (email.status === "duplicate" || email.status === "excluded" || email.status === "no_permission") return this.badge(email);
			if (email.status !== "admissible") return null;
			if (email.show_exclusive_generic_choice && this.generic_choice(email) === "contact") return __("Contact to create", null, "Email Group");
			if (!this.checkedEmails.includes(email.canonical_email)) return __("Not selected", null, "Email Group");
			return email.is_fallback ? __("Generic address") : __("Will be added", null, "Email Group");
		},
		row_status_theme(email) {
			if (email.status === "duplicate") return undefined;
			if (email.status === "excluded" || email.status === "no_permission" || email.status === "no_email") return "orange";
			if (email.status === "admissible" && this.checkedEmails.includes(email.canonical_email)) return email.is_fallback ? "blue" : "green";
			return undefined;
		},
		selectable(email) {
			return (
				email.status === "admissible" &&
				Boolean(email.canonical_email) &&
				!this.selectionReadOnly
			);
		},
		generic_choice(email) {
			return email.generic_choice || "generic";
		},
		badge(email) {
			if (email.status === "duplicate") {
				return __(REASON_LABELS[email.reason] || "Already subscribed");
			}
			if (email.status === "excluded" || email.status === "no_permission") {
				return __(REASON_LABELS[email.reason] || "Excluded");
			}
			if (email.is_fallback) {
				return __("Generic address");
			}
			if (email.is_primary_email && email.status === "admissible") {
				return __("Primary email");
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
		error_reason(email) {
			if (email.status !== "error") return null;
			return __(ERROR_REASON_LABELS[email.reason] || "Could not be processed");
		},
		show_complete(email) {
			return (
				email.status === "no_email" &&
				email.can_complete &&
				Boolean(email.completion_target)
			);
		},
		show_create_contact(email) {
			return this.canCreateContact && email.reference_doctype === "Customer" &&
				!email.contact && ["no_contact", "no_email"].includes(email.status);
		},
	},
};
</script>

<style>
/* @dokos */
.email-group-dialog-row {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	padding: var(--padding-sm);
	border-bottom: 1px solid var(--border-color);
}

/* @dokos */
.email-group-dialog-row__content {
	flex: 1 1 0;
	min-width: 0;
	overflow-wrap: anywhere;
}

/* @dokos */
.email-group-dialog-row__content.has-generic-choice {
	display: flex;
	align-items: center;
	gap: var(--spacing-2, 8px);
}

/* @dokos */
.has-generic-choice .email-group-dialog-row__title {
	min-width: 0;
	flex: 0 1 auto;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

/* @dokos */
.has-generic-choice .email-group-dialog-email {
	flex: 0 0 auto;
}

/* @dokos */
.email-group-dialog-row__reference {
	flex: 0 1 28%;
	min-width: 0;
	overflow-wrap: anywhere;
	color: var(--text-muted);
}

/* @dokos */
.email-group-dialog-row__statuses {
	flex: 0 0 auto;
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: var(--spacing-1, 4px);
	min-width: 0;
}

/* @dokos */
.email-group-dialog-row__status {
	display: flex;
	flex-wrap: wrap;
	justify-content: flex-end;
	gap: var(--spacing-1, 4px);
	text-align: right;
	overflow-wrap: anywhere;
}

/* @dokos */
.email-group-dialog-row__status-action {
	border: 0;
	cursor: pointer;
	text-align: inherit;
}

/* @dokos */
.email-group-dialog-row__status-action:hover {
	background: var(--primary);
	color: var(--white);
}

/* @dokos */
.email-group-dialog-row__status-action:focus-visible {
	outline: 2px solid var(--primary);
	outline-offset: 2px;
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
	flex-wrap: wrap;
	gap: var(--margin-xs);
	margin-top: 0;
}

/* @dokos */
@media (max-width: 576px) {
	.email-group-dialog-row { flex-wrap: wrap; }
	.email-group-dialog-row__content.has-generic-choice { flex-wrap: wrap; }
	.has-generic-choice .email-group-dialog-row__title { flex-basis: 100%; }
	.has-generic-choice .email-group-dialog-email { flex: 0 1 auto; min-width: 0; }
	.email-group-dialog-row__reference { flex-basis: 35%; }
	.email-group-dialog-row__statuses { flex-basis: 100%; }
}

/* @dokos */
.email-group-dialog__create-contact {
	flex: 0 0 auto;
	margin-left: auto;
	white-space: nowrap;
}

/* @dokos */
.email-group-dialog__select-all {
	display: inline-flex;
	align-items: center;
	gap: var(--margin-xs);
	margin: 0;
	color: var(--text-muted);
	cursor: pointer;
	font-size: var(--text-sm);
}

.email-group-dialog__radio-group {
	display: flex;
	gap: 0;
	border-radius: var(--radius-md);
}

.email-group-dialog__radio-button {
	position: relative;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: var(--margin-xs);
	min-height: 36px;
	padding: var(--padding-xs) var(--padding-sm);
	border: 1px solid var(--border-color);
	border-radius: 0;
	background: var(--control-bg);
	color: var(--text-color);
	cursor: pointer;
	font-weight: var(--weight-medium, 500);
	transition:
		background-color 120ms ease,
		border-color 120ms ease;
}

.email-group-dialog__radio-button:first-child {
	border-radius: var(--radius-md) 0 0 var(--radius-md);
}

.email-group-dialog__radio-button:last-child {
	border-radius: 0 var(--radius-md) var(--radius-md) 0;
}

.email-group-dialog__radio-button + .email-group-dialog__radio-button {
	margin-left: -1px;
}

.email-group-dialog__radio-button:hover:not(:has(input:disabled)) {
	background: var(--primary);
	color: var(--white);
}

.email-group-dialog__radio-button.is-selected {
	border-color: var(--outline-blue-3, var(--primary));
	background: var(--primary);
	color: var(--white);
	box-shadow: inset 0 0 0 1px var(--outline-blue-3, var(--primary));
}

.email-group-dialog__radio-button:has(input:focus-visible) {
	outline: 2px solid var(--outline-blue-3, var(--primary));
	outline-offset: 2px;
}

.email-group-dialog__radio-button input[type="radio"] {
	position: absolute;
	width: 1px;
	height: 1px;
	margin: -1px;
	overflow: hidden;
	clip: rect(0, 0, 0, 0);
	white-space: nowrap;
	clip-path: inset(50%);
}

.email-group-dialog__radio-button:has(input:disabled) {
	cursor: not-allowed;
	opacity: 0.65;
}

.email-group-generic-choice {
	display: flex;
	flex-wrap: nowrap;
	gap: var(--spacing-1, 4px);
}

/* @dokos */
@media (max-width: 576px) {
	.email-group-generic-choice { flex-wrap: wrap; }
}

.email-group-generic-choice__option {
	min-width: 0;
}

.email-group-generic-choice__option + .email-group-generic-choice__option {
	margin-left: 0;
}

.email-group-generic-choice label {
	justify-content: flex-start;
	width: 100%;
	min-height: 28px;
	margin: 0;
	padding: var(--spacing-1, 4px) var(--spacing-2, 8px);
	font-size: var(--text-sm);
}

.email-group-generic-choice__option:first-child label {
	border-radius: var(--radius-md);
}

.email-group-generic-choice__option:nth-child(2) label {
	border-radius: var(--radius-md);
}
</style>
