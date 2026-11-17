<template>
	<div ref="dashboard" class="email-group-dashboard" data-category="All" data-start="0">
		<!-- Member and synchronization indicators -->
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
			<div>
				<span>{{ __("Synchronization Failures") }}</span>
				<strong data-count="failed-sources">—</strong>
				<small>{{ __("Sources with a failed last run") }}</small>
			</div>
			<button type="button" class="email-group-dashboard__last-sync" data-open-sync-tab>
				<span>{{ __("Last Synchronization") }}</span>
				<strong data-last-sync>{{ __("Not synchronized") }}</strong>
				<small data-last-sync-summary></small>
			</button>
		</div>
		<!-- Empty list guidance and source shortcuts -->
		<div class="email-group-dashboard__empty-state" data-empty-add-from hidden>
			<h3>{{ __("Add people to your mailing list") }}</h3>
			<p>{{ __("Choose a source to preview eligible people before adding them.") }}</p>
			<div class="email-group-dashboard__source-cards">
				<button
					type="button"
					class="email-group-dashboard__source-card"
					data-empty-source="customer-group"
					:hidden="!hasCustomerGroup"
				>
					<strong>{{ __("From a customer group") }}</strong>
					<span>{{ __("Include customers and their contacts, with child groups if needed.") }}</span>
					<small>{{ __("Recommended") }}</small>
				</button>
				<button type="button" class="email-group-dashboard__source-card" data-empty-source="filter">
					<strong>{{ __("From a custom filter") }}</strong>
					<span>{{ __("Choose a document type and define who to include.") }}</span>
				</button>
				<button type="button" class="email-group-dashboard__source-card" data-empty-source="csv" disabled>
					<strong>{{ __("From a CSV file") }}</strong>
					<span>{{ __("Preview email addresses from a CSV file.") }}</span>
					<small>{{ __("Coming soon") }}</small>
				</button>
			</div>
			<span v-html="addButton"></span>
			<p class="text-muted small">{{ __("You can also add one person from a Contact, Customer, or Supplier form.") }}</p>
		</div>
		<!-- Member filters and bulk actions -->
		<div class="email-group-dashboard__member-tools">
			<div class="email-group-dashboard__filters" role="group" :aria-label="__(`Member filters`)">
				<button type="button" class="email-group-dashboard__filter is-active" data-category="All">
					{{ __("All") }} <span data-count="all">—</span>
				</button>
				<button type="button" class="email-group-dashboard__filter" data-category="Active">
					{{ __("Active") }} <span data-count="active">—</span>
				</button>
				<button type="button" class="email-group-dashboard__filter" data-category="Unsubscribed">
					{{ __("Unsubscribed") }} <span data-count="unsubscribed">—</span>
				</button>
				<!-- @dokos -->
				<button type="button" class="email-group-dashboard__filter" data-category="Error">
					{{ __("In Error") }} <span data-count="error">—</span>
				</button>
				<!-- @dokos -->
				<button type="button" class="email-group-dashboard__filter" data-category="Generic">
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
				<span v-html="filterButton"></span>
			</div>
			<div class="email-group-dashboard__member-actions">
				<span v-html="addButton"></span>
				<span v-html="removeButton"></span>
			</div>
		</div>
		<!-- Paginated member table -->
		<div class="email-group-dashboard__table-wrap">
			<table class="table email-group-dashboard__table email-group-dashboard__member-table">
				<thead>
					<tr>
						<th>
							<input type="checkbox" data-select-all :aria-label="__(`Select all visible members`)" />
						</th>
						<th>{{ __("Member") }}</th>
						<th>{{ __("Linked To") }}</th>
						<th>{{ __("Legal Basis") }}</th>
						<th>{{ __("Sources") }}</th>
						<th>{{ __("Status") }}</th>
						<th><span class="sr-only">{{ __("Actions") }}</span></th>
					</tr>
				</thead>
				<tbody data-members>
					<tr>
						<td colspan="7" class="text-muted text-center">{{ __("Loading…") }}</td>
					</tr>
				</tbody>
			</table>
		</div>
		<!-- Result count, selection summary, and pagination -->
		<div class="email-group-dashboard__table-footer">
			<span data-result-count></span>
			<span data-selection-summary hidden>
				<span data-selected-count>0</span> {{ __("selected") }}
				<button type="button" class="btn btn-link btn-xs" data-clear-selection>
					{{ __("Clear") }}
				</button>
			</span>
			<button type="button" class="btn btn-default btn-sm" data-load-more hidden>
				{{ __("Load More") }}
			</button>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"; // @dokos

defineProps({
	hasCustomerGroup: Boolean,
	addButton: String,
	filterButton: String,
	removeButton: String,
});
const includingGeneric = computed(() => window.__("including {0} generic addresses", ["<span data-count='generic'>—</span>"]));

// @dokos
const dashboard = ref(null);

// @dokos
function closeMemberMenus(event) {
	dashboard.value?.querySelectorAll(".email-group-dashboard__member-actions-menu[open]").forEach((menu) => {
		if (!menu.contains(event.target)) menu.open = false;
	});
}

// @dokos
onMounted(() => document.addEventListener("click", closeMemberMenus));
onBeforeUnmount(() => document.removeEventListener("click", closeMemberMenus)); // @dokos
</script>
