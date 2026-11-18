<script setup>
import { onMounted, ref } from "vue";

// @dokos
const props = defineProps({ source: { type: Object, required: true } });
const emit = defineEmits(["saved"]);
const fields = ref([]);
const loaded = ref(false);
const choosing = ref(false);
const saving = ref(false);
const message = ref("");
const __ = window.__;
const frappe = window.frappe;

// @dokos
onMounted(() => {
	frappe.model.with_doctype(props.source.source_doctype, () => {
		const types = ["Data", "Small Text", "Text", "Code", "Read Only"];
		fields.value = frappe.get_meta(props.source.source_doctype).fields
			.filter(field => types.includes(field.fieldtype) && field.options === "Email")
			.map(field => ({ value: field.fieldname, label: __(field.label, null, props.source.source_doctype) }));
		loaded.value = true;
	});
});

// @dokos
async function saveFallback(fieldname) {
	saving.value = true;
	message.value = "";
	try {
		const updated = await frappe.xcall("frappe.client.set_value", {
			doctype: "Email Group Source",
			name: props.source.name,
			fieldname: { generic_email_field: fieldname },
		});
		props.source.generic_email_field = updated.generic_email_field;
		choosing.value = false;
		emit("saved");
	} catch {
		choosing.value = false;
		message.value = __("Unable to update the source. Check your permissions and try again.", null, "Email Group Source");
	} finally {
		saving.value = false;
	}
}

// @dokos
function toggleFallback(event) {
	if (!event.target.checked) {
		if (choosing.value) choosing.value = false;
		else saveFallback("");
		return;
	}
	if (fields.value.length === 1) saveFallback(fields.value[0].value);
	else choosing.value = true;
}
</script>

<template>
	<!-- @dokos -->
	<div class="email-group-source__fallback">
		<label>
			<input type="checkbox" :checked="Boolean(source.generic_email_field) || choosing"
				:disabled="!loaded || saving || (!fields.length && !source.generic_email_field)"
				@change="toggleFallback" />
			{{ __("Use the source email address when no contact is found", null, "Email Group Source") }}
		</label>
		<label v-if="choosing">
			{{ __("Generic Email Field") }}
			<select class="form-control" :disabled="saving" @change="$event.target.value && saveFallback($event.target.value)">
				<option value="">{{ __("Select an email field", null, "Email Group Source") }}</option>
				<option v-for="field in fields" :key="field.value" :value="field.value">{{ field.label }}</option>
			</select>
		</label>
		<span v-if="loaded && !fields.length && !source.generic_email_field" class="text-muted">
			{{ __("No email field is available on this source.", null, "Email Group Source") }}
		</span>
		<span v-if="message" role="alert">{{ message }}</span>
	</div>
</template>
