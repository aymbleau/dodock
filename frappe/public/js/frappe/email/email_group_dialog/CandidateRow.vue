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
			<!-- @dokos -->
			<div v-for="email in emails" :key="email.row_key" class="email-group-dialog-email">
				<div
					v-if="email.show_exclusive_generic_choice"
					class="email-group-generic-choice"
					role="radiogroup"
					:aria-label="__('Address choice')"
				>
					<div class="email-group-generic-choice__option">
						<label
							class="email-group-dialog__radio-button"
							:class="{ 'is-selected': generic_choice(email) === 'generic' }"
						>
							<input
								type="radio"
								:name="`generic-choice-${email.row_key}`"
								value="generic"
								:checked="generic_choice(email) === 'generic'"
							:disabled="selectionReadOnly"
								@change="$emit('generic-choice', { email, choice: 'generic' })"
							/>
							<span>{{ __("Add as a generic address") }}</span>
							<span class="es-badge" data-theme="green">{{ __("Suggested") }}</span>
						</label>
						<small>{{
							__(
								"The address will be linked to the record without an associated person.",
							)
						}}</small>
					</div>
					<div class="email-group-generic-choice__option">
						<label
							class="email-group-dialog__radio-button"
							:class="{ 'is-selected': generic_choice(email) === 'contact' }"
						>
							<input
								type="radio"
								:name="`generic-choice-${email.row_key}`"
								value="contact"
								:checked="generic_choice(email) === 'contact'"
							:disabled="selectionReadOnly"
								@change="$emit('generic-choice', { email, choice: 'contact' })"
							/>
							<span>{{ __("Create a contact from this address") }}</span>
						</label>
						<small>{{
							__(
								"Choose this if the address belongs to a person. The contact will be linked and subscribed.",
							)
						}}</small>
					</div>
					<div class="email-group-generic-choice__address">{{ email.email }}</div>
				</div>
				<input
					v-else
					type="checkbox"
					:checked="checkedEmails.includes(email.canonical_email)"
					:disabled="!selectable(email)"
					@change="$emit('toggle', email)"
				/>
				<span v-if="!email.show_exclusive_generic_choice" class="text-muted small">{{
					email.email || __("No email address")
				}}</span>
				<span
					v-if="badge(email) && !email.show_exclusive_generic_choice"
					class="es-badge"
					:data-theme="badge_theme(email)"
					>{{ badge(email) }}</span
				>
				<span v-if="error_reason(email)" class="text-muted small">
					{{ error_reason(email) }}
				</span>
				<a v-if="show_complete(email)" class="email-group-dialog__create-contact" @click.prevent="$emit('complete', email)">{{
					__("Complete the record")
				}}</a>
				<a
					v-if="show_create_contact(email)"
					class="email-group-dialog__create-contact"
					@click.prevent="$emit('create-contact', email)"
				>
					{{ __("Create a contact") }}
				</a>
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
				!this.selectionReadOnly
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
	display: grid;
	grid-template-columns: 1fr 1fr;
	gap: var(--padding-xs) 0;
	padding: var(--padding-sm);
}

.email-group-generic-choice__option {
	min-width: 0;
}

.email-group-generic-choice__option + .email-group-generic-choice__option {
	margin-left: -1px;
}

.email-group-generic-choice__address {
	margin-left: 22px;
	grid-column: 1 / -1;
	margin-left: 22px;
	color: var(--text-muted);
	font-size: var(--text-sm);
}

.email-group-generic-choice label {
	justify-content: flex-start;
	width: 100%;
	margin: 0;
}

.email-group-generic-choice__option:first-child label {
	border-radius: var(--radius-md) 0 0 var(--radius-md);
}

.email-group-generic-choice__option:last-child label {
	border-radius: 0 var(--radius-md) var(--radius-md) 0;
}

.email-group-generic-choice small {
	display: block;
	margin: var(--padding-xs) var(--padding-xs) 0;
	color: var(--text-muted);
}
</style>
