<template>
	<!-- @dokos -->
	<div class="email-group-copy-addresses">
		<p class="email-group-copy-addresses__subtitle">{{ title }}</p>
		<div class="email-group-copy-addresses__label">{{ __("Separator") }}</div>
		<div
			class="email-group-copy-addresses__separators"
			role="group"
			:aria-label="__(`Separator`)"
		>
			<button
				v-for="option in separators"
				:key="option.value"
				type="button"
				class="email-group-copy-addresses__separator"
				:class="{ 'is-active': separator === option.value }"
				:aria-pressed="separator === option.value"
				@click="set_separator(option.value)"
			>
				<strong>{{ option.label }}</strong>
				<small>{{ option.help }}</small>
			</button>
		</div>
		<p class="email-group-copy-addresses__hint">
			{{ __("Dokos will remember your choice next time.") }}
		</p>
		<div class="email-group-copy-addresses__label">{{ __("Addresses to copy") }}</div>
		<div class="email-group-copy-addresses__options">
			<!-- @dokos -->
			<label
				><input type="checkbox" checked disabled />
				{{ __("Exclude inactive people") }} ({{ counts.inactive }})
				<span class="email-group-copy-addresses__always">{{ __("Always") }}</span></label
			>
			<label
				><input type="checkbox" checked disabled />
				{{ __("Exclude unsubscribed people") }} ({{ counts.unsubscribed }})
				<span class="email-group-copy-addresses__always">{{ __("Always") }}</span></label
			>
			<label
				><input type="checkbox" checked disabled />
				{{ __("Exclude invalid addresses") }} ({{ counts.invalid }})
				<span class="email-group-copy-addresses__always">{{ __("Always") }}</span></label
			>
			<label
				><input v-model="include_generic" type="checkbox" @change="load_data" />
				{{ __("Include generic addresses") }} ({{ counts.generic }})</label
			>
		</div>
		<div class="email-group-copy-addresses__preview-heading">
			<span>{{ __("Preview") }}</span
			><span>{{ __("{0} addresses", [counts.recipients]) }}</span>
		</div>
		<div class="email-group-copy-addresses__preview">{{ preview }}</div>
		<div v-if="manual_copy" class="email-group-copy-addresses__manual">
			<p role="alert">
				{{ __("Clipboard access was denied. Select and copy the addresses below.") }}
			</p>
			<textarea
				ref="manual_input"
				class="form-control"
				rows="4"
				readonly
				:value="manual_copy"
			></textarea>
		</div>
		<div class="email-group-copy-addresses__notice email-group-copy-addresses__notice--info">
			<span v-html="frappe.utils.icon('shield', 'sm')"></span>
			<div>
				{{
					__("Paste these addresses in Bcc to avoid exposing them to other recipients.")
				}}
			</div>
		</div>
		<div
			class="email-group-copy-addresses__notice email-group-copy-addresses__notice--warning"
		>
			<!-- @dokos -->
			<span v-html="frappe.utils.icon('triangle-alert', 'sm')"></span>
			<div>
				{{
					__(
						"{0} recipients. Many email clients limit the number of recipients per message.",
						[counts.recipients],
					)
				}}
				<button type="button" class="btn btn-link btn-xs" @click="$emit('write')">
					{{ __("Write to the list in Dokos") }}
				</button>
				<button
					v-if="hasNewsletters"
					type="button"
					class="btn btn-link btn-xs"
					@click="$emit('newsletters')"
				>
					{{ __("Open linked Newsletters") }}
				</button>
			</div>
		</div>
	</div>
</template>

<script>
// @dokos
import { build_copy_address_csv, build_copy_address_preview } from "./utils.mjs";

export default {
	name: "CopyAddressesDialog",
	props: {
		emailGroup: { type: String, required: true },
		title: { type: String, required: true },
		hasNewsletters: { type: Boolean, default: false },
	},
	emits: ["write", "newsletters", "close", "state"],
	data() {
		const settings = frappe.get_user_settings("Email Group", "copy_addresses") || {};
		return {
			separator: settings.separator === "semicolon" ? ";" : ",",
			include_generic: true,
			data: null,
			loading: false,
			manual_copy: "",
			request_id: 0,
			separators: [
				{
					value: ",",
					label: __("Comma ( , )"),
					help: __("Gmail, Thunderbird and most email clients"),
				},
				{ value: ";", label: __("Semicolon ( ; )"), help: __("Outlook") },
			],
		};
	},
	computed: {
		counts() {
			return (
				this.data?.counts || {
					recipients: 0,
					inactive: 0,
					unsubscribed: 0,
					invalid: 0,
					generic: 0,
				}
			);
		},
		preview() {
			if (this.loading) return __("Loading…");
			if (!this.data) return __("Could not load eligible email addresses.");
			const emails = this.data.emails || [];
			return build_copy_address_preview(emails, this.separator, __);
		},
	},
	mounted() {
		this.load_data();
	},
	methods: {
		async load_data() {
			const request_id = ++this.request_id;
			this.loading = true;
			this.data = null;
			try {
				this.data = await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.get_copy_addresses_data",
					{ email_group: this.emailGroup, include_generic: this.include_generic },
				);
			} catch (error) {
				if (request_id === this.request_id) {
					frappe.show_alert({
						message: error.message || __("Could not load eligible email addresses."),
						indicator: "red",
					});
				}
			} finally {
				if (request_id === this.request_id) {
					this.loading = false;
					this.$emit("state", {
						ready: Boolean(this.data?.emails?.length),
						recipients: this.counts.recipients,
					});
				}
			}
		},
		set_separator(separator) {
			this.separator = separator;
			frappe.model.user_settings.save("Email Group", "copy_addresses", {
				separator: separator === ";" ? "semicolon" : "comma",
			});
			this.$emit("separator", separator);
		},
		async copy_addresses() {
			await this.load_data();
			const emails = this.data?.emails || [];
			if (!emails.length) return;
			const addresses = emails.join(`${this.separator} `);
			try {
				if (!navigator.clipboard || !window.isSecureContext)
					throw new Error("clipboard_unavailable");
				await navigator.clipboard.writeText(addresses);
			} catch {
				if (!this.copy_fallback(addresses)) {
					this.manual_copy = addresses;
					this.$nextTick(() => {
						this.$refs.manual_input?.focus();
						this.$refs.manual_input?.select();
					});
					return;
				}
			}
			frappe.show_alert({ message: __("Email addresses copied"), indicator: "green" });
			this.$emit("close");
		},
		copy_fallback(addresses) {
			const textarea = document.createElement("textarea");
			textarea.value = addresses;
			document.body.appendChild(textarea);
			textarea.focus();
			textarea.select();
			let copied = false;
			try {
				copied = document.execCommand("copy");
			} catch {
				copied = false;
			}
			textarea.remove();
			return copied;
		},
		async export_csv() {
			await this.load_data();
			if (!this.data) return;
			frappe.tools.downloadify(
				build_copy_address_csv(this.data.emails || [], __),
				null,
				frappe.scrub(this.title),
			);
		},
	},
};
</script>
