<script setup>
import { onMounted, ref } from "vue";

// @dokos
const props = defineProps({ source: { type: Object, required: true } });
// @dokos
const emit = defineEmits(["saved"]);
const container = ref(null);
const actions = ref(null);
const ready = ref(false);
const saving = ref(false);
const message = ref("");
const __ = window.__;
const frappe = window.frappe;
let filterGroup;

// @dokos
onMounted(() => {
	frappe.model.with_doctype(props.source.source_doctype, async () => {
		if (!container.value) return;
		try {
			filterGroup = new frappe.ui.FilterGroup({
				parent: window.$(container.value),
				doctype: props.source.source_doctype,
			});
			actions.value = container.value.querySelector(".filter-action-buttons");
			actions.value.querySelector(".add-filter .es-button__label").textContent = __("Add Filter");
			actions.value.querySelector(".clear-filters .es-button__label").textContent = __("Clear Filters");
			const saved = props.source.filters ? JSON.parse(props.source.filters) : [];
			const filters = Array.isArray(saved)
				? saved.map(condition => condition.length === 3
					? [props.source.source_doctype, ...condition] : condition)
				: props.source.filterRows.map(condition => [props.source.source_doctype, ...condition]);
			await filterGroup.add_filters(filters);
			ready.value = true;
		} catch {
			message.value = __("The saved filters could not be loaded.");
		}
	});
});

// @dokos
async function saveFilters() {
	if (filterGroup.filters.some(filter => !filterGroup.is_complete(filter))) {
		message.value = __("Complete or remove unfinished filters before saving.", null, "Email Group Source");
		return;
	}
	saving.value = true;
	message.value = "";
	try {
		const updated = await frappe.xcall("frappe.client.set_value", {
			doctype: "Email Group Source",
			name: props.source.name,
			fieldname: { filters: JSON.stringify(filterGroup.get_filters()) },
		});
		props.source.filters = updated.filters;
		emit("saved");
		message.value = __("Saved");
	} catch {
		message.value = __("Unable to update the source. Check your permissions and try again.", null, "Email Group Source");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<!-- @dokos -->
	<div class="email-group-source__filter-editor">
		<div ref="container" :inert="saving"></div>
		<Teleport v-if="actions" :to="actions">
			<button type="button" class="btn btn-default btn-xs email-group-source__save-filters" :disabled="!ready || saving" @click="saveFilters">
				{{ __("Save") }}
			</button>
		</Teleport>
		<span class="text-muted" role="status">{{ message }}</span>
	</div>
</template>
