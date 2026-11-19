<template>
	<div ref="dashboard" class="email-group-dashboard" data-category="All" data-start="0">
		<!-- @dokos -->
		<div class="email-group-dashboard__indicators">
			<button type="button" class="email-group-dashboard__active-members" data-open-active-members>
				<span>{{ __("Active Members") }}</span>
				<strong data-count="active">—</strong>
				<small v-html="includingGeneric"></small>
			</button>
			<div>
				<span>{{ __("Unsubscribed") }}</span>
				<strong data-count="unsubscribed">—</strong>
				<small>{{ __("Not automatically re-subscribed") }}</small>
			</div>
			<button type="button" data-open-error-members>
				<span>{{ __("Addresses in Error") }}</span>
				<strong data-count="error">—</strong>
				<small>{{ __("View addresses to check") }}</small>
			</button>
			<button type="button" class="email-group-dashboard__last-sync" data-open-sync-tab>
				<span>{{ __("Last Synchronization") }}</span>
				<strong data-last-sync>{{ __("Not synchronized") }}</strong>
				<small data-last-sync-summary></small>
				<small>{{ __("Synchronization Failures") }}: <span data-count="failed-sources">—</span></small>
			</button>
		</div>
		<!-- @dokos -->
		<div class="email-group-dashboard__empty-state" data-empty-add-from hidden>
			<div class="email-group-dashboard__empty-main">
				<div class="email-group-dashboard__empty-heading">
					<span class="email-group-dashboard__empty-icon" aria-hidden="true" v-html="icons.mail"></span>
					<h3>{{ __("No members yet", null, "Email Group") }}</h3>
					<p>{{ __("Preview eligible and excluded people before adding them from a source.", null, "Email Group") }}</p>
				</div>
				<div class="email-group-dashboard__source-cards">
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="customer-group" :hidden="!hasCustomerGroup" :disabled="!canWrite">
						<span class="email-group-dashboard__source-icon" aria-hidden="true" v-html="icons.home"></span>
						<span><strong>{{ __("From a customer group", null, "Email Group") }}</strong><span>{{ __("Include customers from a group and their contacts.", null, "Email Group") }}</span></span>
					</button>
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="filter" :disabled="!canWrite">
						<span class="email-group-dashboard__source-icon" aria-hidden="true" v-html="icons.filter"></span>
						<span><strong>{{ __("With a filter", null, "Email Group") }}</strong><span>{{ __("Choose customers, suppliers or leads using your criteria.", null, "Email Group") }}</span></span>
					</button>
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="csv" disabled>
						<span class="email-group-dashboard__source-icon" aria-hidden="true" v-html="icons.file"></span>
						<span><strong>{{ __("From a CSV file", null, "Email Group") }}</strong><span>{{ __("Import email addresses from a file.", null, "Email Group") }}</span><small>{{ __("Coming soon", null, "Email Group") }}</small></span>
					</button>
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="manual" :disabled="!canWrite">
						<span class="email-group-dashboard__source-icon" aria-hidden="true" v-html="icons.user"></span>
						<span><strong>{{ __("Enter addresses", null, "Email Group") }}</strong><span>{{ __("Add people who are not yet in Dokos.", null, "Email Group") }}</span></span>
					</button>
				</div>
				<p class="email-group-dashboard__empty-note"><span aria-hidden="true" v-html="icons.info"></span>{{ __("To add one person, use the Actions menu on a Customer, Supplier or Contact.", null, "Email Group") }}</p>
			</div>

		</div>
		<div class="email-group-dashboard__member-tools">
			<div class="email-group-dashboard__filters" role="group" :aria-label="__(`Member filters`)">
				<button type="button" class="email-group-dashboard__filter is-active" data-category="All" aria-pressed="true">
					{{ __("All") }} <span data-count="all">—</span>
				</button>
				<button type="button" class="email-group-dashboard__filter" aria-pressed="false" data-category="Active">
					{{ __("Active") }} <span data-count="active">—</span>
				</button>
				<button type="button" class="email-group-dashboard__filter" aria-pressed="false" data-category="Unsubscribed">
					{{ __("Unsubscribed") }} <span data-count="unsubscribed">—</span>
				</button>
				<!-- @dokos -->
				<button type="button" class="email-group-dashboard__filter" aria-pressed="false" data-category="Error">
					{{ __("In Error") }} <span data-count="error">—</span>
				</button>
				<!-- @dokos -->
				<button type="button" class="email-group-dashboard__filter" aria-pressed="false" data-category="Generic">
					{{ __("Generic", null, "Email Group Member Source") }} <span data-count="generic">—</span>
				</button>
			</div>
			<div class="email-group-dashboard__search-tools">
				<input
					type="search"
					class="form-control input-sm"
					data-search
					:placeholder="__(`Search members`)"
					:aria-label="__(`Search members`)"
				/>
				<span data-member-filter-group></span>
			</div>
			<div class="email-group-dashboard__page-navigation" role="group" :aria-label="__(`Member pages`, null, `Email Group`)">
				<button type="button" class="btn btn-default btn-sm" data-previous-page :aria-label="__(`Previous page`, null, `Email Group`)" disabled><span aria-hidden="true" v-html="icons.previous"></span></button>
				<button type="button" class="btn btn-default btn-sm" data-next-page :aria-label="__(`Next page`, null, `Email Group`)" disabled><span aria-hidden="true" v-html="icons.next"></span></button>
			</div>
		</div>
		<div class="email-group-dashboard__table-wrap">
			<table class="table email-group-dashboard__table email-group-dashboard__member-table">
				<thead>
					<tr>
						<th>
							<input type="checkbox" data-select-all :aria-label="__(`Select all visible members`)" />
						</th>
						<th>{{ __("Member") }}</th>
						<th>{{ __("Linked To") }}</th>
						<th>{{ __("Origin", null, "Email Group Member Source") }}</th>
						<th>{{ __("Status") }}</th>
						<th>
							<div class="email-group-dashboard__bulk-menu" data-bulk-menu>
								<button type="button" class="btn btn-default btn-sm" data-bulk-toggle :aria-label="__(`Actions for selected members`, null, `Email Group`)" aria-expanded="false" disabled>···</button>
								<div data-bulk-options hidden>
									<button type="button" data-bulk-remove>{{ __("Remove from list", null, "Email Group") }}</button>
									<button type="button" data-bulk-unsubscribe>{{ __("Unsubscribe", null, "Email Group") }}</button>
								</div>
							</div>
						</th>
					</tr>
				</thead>
				<tbody data-members>
					<tr>
						<td colspan="6" class="text-muted text-center">{{ __("Loading…") }}</td>
					</tr>
				</tbody>
			</table>
		</div>
		<!-- @dokos -->
		<div class="email-group-dashboard__table-footer">
			<span data-page-size></span>
			<span data-result-count aria-live="polite"></span>
			<div class="email-group-dashboard__page-navigation" role="group" :aria-label="__(`Member pages`, null, `Email Group`)">
				<button type="button" class="btn btn-default btn-sm" data-previous-page :aria-label="__(`Previous page`, null, `Email Group`)" disabled><span aria-hidden="true" v-html="icons.previous"></span></button>
				<button type="button" class="btn btn-default btn-sm" data-next-page :aria-label="__(`Next page`, null, `Email Group`)" disabled><span aria-hidden="true" v-html="icons.next"></span></button>
			</div>
			<span data-selection-summary hidden>
				<span data-selected-count>0</span> {{ __("selected") }}
				<button type="button" class="btn btn-link btn-xs" data-clear-selection>
					{{ __("Clear") }}
				</button>
			</span>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"; // @dokos

defineProps({
	hasCustomerGroup: Boolean,
	canWrite: Boolean,
});
// @dokos
const icons = Object.fromEntries(
	Object.entries({ mail: "mail", home: "home", filter: "list-filter", file: "file-text", user: "user-plus", info: "info", previous: "chevron-left", next: "chevron-right" })
		.map(([key, name]) => [key, window.frappe.utils.icon(name, "sm")])
);

const includingGeneric = computed(() => window.__("including {0} generic addresses", ["<span data-count='generic'>—</span>"]));

// @dokos
const dashboard = ref(null);

// @dokos
function closeMemberMenus(event) {
	dashboard.value?.querySelectorAll(".email-group-dashboard__member-actions-menu[open]").forEach((menu) => {
		if (!menu.contains(event.target)) menu.open = false;
	});
	const bulkMenu = dashboard.value?.querySelector("[data-bulk-menu]");
	if (bulkMenu && !bulkMenu.contains(event.target)) closeBulkMenu(bulkMenu);
}

// @dokos
function closeBulkMenu(menu) {
	menu.querySelector("[data-bulk-options]").hidden = true;
	menu.querySelector("[data-bulk-toggle]").setAttribute("aria-expanded", "false");
}

// @dokos
function closeMemberMenusOnEscape(event) {
	if (event.key !== "Escape") return;
	const bulkMenu = event.target.closest("[data-bulk-menu]");
	if (bulkMenu && !bulkMenu.querySelector("[data-bulk-options]").hidden) {
		closeBulkMenu(bulkMenu);
		bulkMenu.querySelector("[data-bulk-toggle]").focus();
		return;
	}
	const menu = event.target.closest(".email-group-dashboard__member-actions-menu[open]");
	if (!menu) return;
	menu.open = false;
	menu.querySelector("summary")?.focus();
}

// @dokos
onMounted(() => {
	document.addEventListener("click", closeMemberMenus);
	document.addEventListener("keydown", closeMemberMenusOnEscape);
});
onBeforeUnmount(() => {
	document.removeEventListener("click", closeMemberMenus);
	document.removeEventListener("keydown", closeMemberMenusOnEscape);
}); // @dokos
</script>
