<script setup>
import { onMounted, ref } from "vue";

const props = defineProps({
	emailGroup: { type: String, required: true },
	responsibleUser: { type: String, default: "" },
	canAdd: { type: Boolean, default: false },
	isDynamic: { type: Boolean, default: false }
});

const sources = ref([]);
const loading = ref(true);
const error = ref("");
const __ = window.__;
const frappe = window.frappe;

// @dokos
onMounted(async () => {
	try {
		sources.value = await frappe.xcall("frappe.client.get_list", {
			doctype: "Email Group Source",
			filters: { email_group: props.emailGroup },
			fields: ["name", "source_doctype", "filters", "enabled", "last_sync_at"],
			order_by: "modified desc",
			limit_page_length: 0,
		});
	} catch {
		error.value = __("Unable to load sources.");
	} finally {
		loading.value = false;
	}
});

// @dokos
function formatFilters(value) {
	if (!value) return "—";
	try {
		const filters = typeof value === "string" ? JSON.parse(value) : value;
		const conditions = Array.isArray(filters)
			? filters.map(condition => (condition.length === 4 ? condition.slice(1) : condition))
			: Object.entries(filters).map(([field, criterion]) => [
					field,
					...(Array.isArray(criterion) ? criterion : ["=", criterion])
			  ]);
		return (
			conditions
				.map(condition =>
					condition
						.map(part => (Array.isArray(part) ? part.join(", ") : String(part)))
						.join(" ")
				)
				.join("\n") || "—"
		);
	} catch {
		return __("Unable to display filters");
	}
}

// @dokos
function addSource() {
	frappe.new_doc("Email Group Source", {
		email_group: props.emailGroup,
		responsible_user: props.responsibleUser,
	});
}

// @dokos
function openSource(name) {
	frappe.set_route("Form", "Email Group Source", name);
}
</script>

<template>
	<div>
		<!-- Header -->
		<div class="email-group-sources-header">
			<!-- @dokos -->
			<strong>{{ __("Sources") }}</strong>
			<button v-if="canAdd" type="button" class="btn btn-default btn-xs" @click="addSource">
				{{ __("Add Source") }}
			</button>
		</div>
		<!-- Empty state -->
		<div v-if="loading" class="text-muted">{{ __("Loading…") }}</div>
		<div v-else-if="error" class="text-muted">{{ error }}</div>
		<div v-else-if="!sources.length" class="text-muted">
			{{ isDynamic ? __("Configuration incomplete: this dynamic list has no source. Add a source to synchronize it.") : __("No sources configured") }}
		</div>
		<div v-else class="email-group-sources-table-wrap">
			<div v-if="isDynamic && !sources.some(source => source.enabled)" class="text-muted">
				{{ __("Configuration incomplete: this dynamic list has no enabled source. Enable a source to synchronize it.") }}
			</div>
			<!-- Source table -->
			<table class="email-group-sources-table">
				<!-- Column headers -->
				<thead>
					<tr>
						<th>{{ __("Source DocType") }}</th>
						<th>{{ __("Filters") }}</th>
						<th>{{ __("Enabled") }}</th>
						<th>{{ __("Last Source Update") }}</th>
						<th></th>
					</tr>
				</thead>
				<!-- Source rows -->
				<tbody>
					<tr v-for="source in sources" :key="source.name">
						<td>{{ __(source.source_doctype) }}</td>
						<!-- @dokos -->
						<td style="white-space: pre-line">{{ formatFilters(source.filters) }}</td>
						<td>{{ source.enabled ? __("Enabled") : __("Disabled") }}</td>
						<td>{{ source.last_sync_at || "—" }}</td>
						<td>
							<button
								type="button"
								class="btn btn-default btn-xs"
								@click="openSource(source.name)"
							>
								{{ __("Open") }}
							</button>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
	</div>
</template>
