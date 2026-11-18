<script setup>
import { onMounted, ref } from "vue";
import SourceFilters from "./SourceFilters.vue"; // @dokos
import SourceFallback from "./SourceFallback.vue"; // @dokos

const props = defineProps({
	emailGroup: { type: String, required: true },
	responsibleUser: { type: String, default: "" },
	canAdd: { type: Boolean, default: false },
	canEdit: { type: Boolean, default: false },
	isDynamic: { type: Boolean, default: false },
	// @dokos
	onChanged: { type: Function, default: () => {} }
});

const sources = ref([]);
const loading = ref(true);
const error = ref("");
const __ = window.__;
const frappe = window.frappe;

// @dokos
async function loadSources() {
	loading.value = true;
	error.value = "";
	try {
		const records = await frappe.xcall("frappe.client.get_list", {
			doctype: "Email Group Source",
			filters: { email_group: props.emailGroup },
			// @dokos
			fields: [
				"name", "source_doctype", "filters", "enabled", "last_sync_at", "responsible_user",
				"selection_mode", "contact_discovery", "generic_email_field",
			],
			order_by: "modified desc",
			limit_page_length: 0,
		});
		sources.value = records.map(source => ({ ...source, filterRows: parseFilters(source.filters) }));
	} catch {
		error.value = __("Unable to load sources.");
	} finally {
		loading.value = false;
	}
}

// @dokos
onMounted(loadSources);

// @dokos
function formatDateTime(value) {
	return value ? frappe.datetime.str_to_user(value) : "—";
}

// @dokos
function parseFilters(value) {
	if (!value) return [];
	try {
		const filters = typeof value === "string" ? JSON.parse(value) : value;
		if (!filters || typeof filters !== "object") return null;
		if (Array.isArray(filters)) {
			if (filters.some(condition => !Array.isArray(condition) || ![3, 4].includes(condition.length))) {
				return null;
			}
			return filters.map(condition => (condition.length === 4 ? condition.slice(1) : condition));
		}
		return Object.entries(filters).map(([field, criterion]) => [
					field,
					...(Array.isArray(criterion) ? criterion : ["=", criterion])
			]);
	} catch {
		return null;
	}
}

// @dokos
function formatFilterPart(value) {
	if (Array.isArray(value)) return value.map(formatFilterPart).join(", ");
	if (value && typeof value === "object") return JSON.stringify(value);
	return value == null ? "" : String(value);
}

// @dokos
function addSource() {
	frappe.new_doc(
		"Email Group Source",
		{
			email_group: props.emailGroup,
			responsible_user: props.responsibleUser,
		},
		(dialog) => {
			if (dialog instanceof frappe.ui.form.QuickEntryForm) {
				dialog.after_insert = () => {
					props.onChanged();
					loadSources();
				};
				dialog.skip_redirect_on_error = true;
			}
		},
	);
}

// @dokos
async function updateSelectionMode(source, event) {
	const input = event.target;
	const previous = source.selection_mode;
	source.selectionSaving = true;
	try {
		const updated = await frappe.xcall("frappe.client.set_value", {
			doctype: "Email Group Source",
			name: source.name,
			fieldname: { selection_mode: input.value },
		});
		source.selection_mode = updated.selection_mode;
		props.onChanged();
	} catch {
		input.checked = false;
		const previousInput = input.closest("fieldset").querySelector(`input[value="${previous}"]`);
		if (previousInput) previousInput.checked = true;
		frappe.msgprint(__("Unable to update the source. Check your permissions and try again.", null, "Email Group Source"));
	} finally {
		source.selectionSaving = false;
	}
}

// @dokos
async function toggleSource(source, event) {
	const input = event.target;
	const enabled = input.checked ? 1 : 0;
	source.saving = true;
	try {
		const updated = await frappe.xcall("frappe.client.set_value", {
			doctype: "Email Group Source",
			name: source.name,
			fieldname: { enabled },
		});
		source.enabled = updated.enabled;
		props.onChanged();
	} catch {
		input.checked = Boolean(source.enabled);
		frappe.msgprint(__("Unable to update the source. Check your permissions and try again.", null, "Email Group Source"));
	} finally {
		source.saving = false;
	}
}
</script>

<template>
<!-- @dokos --> 
	<div>
		<!-- Header -->
		<div class="email-group-sources-header">
			<strong>{{ __("Sources") }}</strong>
		</div>
		<!-- Empty state -->
		<div v-if="loading" class="text-muted">{{ __("Loading…") }}</div>
		<div v-else-if="error" class="text-muted">{{ error }}</div>
		<div v-else-if="!sources.length" class="text-muted">
			{{ isDynamic ? __("Configuration incomplete: this dynamic list has no source. Add a source to synchronize it.", null, "Email Group Source") : __("No sources configured") }}
		</div>
		<div v-else class="email-group-sources-table-wrap">
			<div v-if="isDynamic && !sources.some(source => source.enabled)" class="text-muted">
				{{ __("Configuration incomplete: this dynamic list has no enabled source. Enable a source to synchronize it.", null, "Email Group Source") }}
			</div>
			<div v-for="source in sources" :key="source.name" class="email-group-source">
				<div class="email-group-source__heading">
					<a :href="frappe.utils.get_form_link('Email Group Source', source.name)">
						<strong>{{ __(source.source_doctype) }}</strong>
					</a>
					<div class="email-group-source__status">
						<span>{{ __("Enabled") }}</span>
							<label class="switch-control">
								<span class="input-area">
									<input type="checkbox" role="switch" :aria-label="__('Enable source {0}', [source.name])"
										:checked="Boolean(source.enabled)" :disabled="!canEdit || source.saving"
										@change="toggleSource(source, $event)" />
								</span>
								<span class="switch-visual" aria-hidden="true"><span class="switch-thumb"></span></span>
							</label>
					</div>
				</div>
				<div class="email-group-source__filters">
					<span class="text-muted">{{ __("Filters") }}</span>
					<p v-if="source.filterRows === null" class="text-muted">{{ __("Unable to display filters", null, "Email Group Source") }}</p>
					<SourceFilters v-else-if="canEdit" :source="source" @saved="onChanged" />
					<p v-else-if="!source.filterRows.length" class="text-muted">{{ __("None") }}</p>
					<ul v-else class="email-group-source__filter-list">
						<li v-for="(condition, index) in source.filterRows" :key="index">
							<span v-for="(part, partIndex) in condition" :key="partIndex">{{ formatFilterPart(part) }}</span>
						</li>
					</ul>
					<div v-if="canEdit && source.contact_discovery !== 'None' && source.selection_mode !== 'Direct Email'" class="email-group-source__selection-row">
						<span class="text-muted" aria-hidden="true">{{ __("Selection Mode") }}</span>
						<fieldset class="email-group-source__selection">
						<legend class="sr-only">{{ __("Selection Mode") }}</legend>
						<div class="email-group-source__selection-options es-tab-buttons">
							<label v-for="mode in ['Primary Contact', 'All Contacts']" :key="mode" class="es-pill"
								:data-state="source.selection_mode === mode ? 'active' : 'inactive'">
								<input type="radio" :name="`selection-${source.name}`" :value="mode"
									:checked="source.selection_mode === mode" :disabled="source.selectionSaving"
									@change="updateSelectionMode(source, $event)" />
								<span>{{ __(mode, null, "Email Group Source") }}</span>
							</label>
						</div>
						</fieldset>
					</div>
					<SourceFallback v-if="canEdit && source.contact_discovery !== 'None' && source.selection_mode !== 'Direct Email'"
						:source="source" @saved="onChanged" />
				</div>
				<div class="email-group-source__resolution">
					<div v-if="!canEdit || source.contact_discovery === 'None' || source.selection_mode === 'Direct Email'">
						<span class="text-muted">{{ __("Selection Mode") }}: </span>
						<strong>{{ __(source.selection_mode, null, "Email Group Source") }}</strong>
					</div>
					<div>
						<span class="text-muted">{{ __("Contact Discovery") }}: </span>
						<strong>{{ __(source.contact_discovery, null, "Email Group Source") }}</strong>
					</div>
					<div v-if="source.generic_email_field">
						<span class="text-muted">{{ __("Generic Email Field") }}: </span>
						<strong>{{ source.generic_email_field }}</strong>
					</div>
				</div>
				<div class="email-group-source__details text-muted">
					<span>{{ __("Last Source Update") }}: {{ formatDateTime(source.last_sync_at) }}</span>
					<span>{{ __("Responsible User") }}: {{ source.responsible_user || "—" }}</span>
				</div>
			</div>
		</div>
		<button v-if="canAdd && !loading" type="button" class="btn btn-default btn-xs email-group-sources-add" @click="addSource">
			{{ __("Add Source") }}
		</button>
	</div>
</template>
