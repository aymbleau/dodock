<!-- Used as Button & Heading Control -->
<script setup>
import { computed } from "vue";
import { useStore } from "../../store"; // @dokos
import { show_configuration_dialog } from "../../../frappe/doctype/configuration"; // @dokos

const props = defineProps(["df", "value"]);

const isConfigurationButton = computed(() => {
	// @dokos
	return (
		props.df.fieldname == "configuration_button" &&
		props.df.parent === "DocField" &&
		props.df.parentfield === "fields"
	);
});

const openConfigurationModal = () => {
	// @dokos
	const store = useStore();
	const field = store.form.selected_field;
	show_configuration_dialog(field, (new_config) => {
		field.configuration = new_config;
	});
	// const store = useStore()
	// const { doctype, name } = store.form.selected_field;
	// cur_frm.trigger("configuration_button", doctype, name);
};

const button_class = computed(() => {
	const color_map = {
		Default: "btn-default",
		Primary: "btn-primary",
		Info: "btn-info",
		Success: "btn-success",
		Warning: "btn-warning",
		Danger: "btn-danger",
	};
	const color = props.df.button_color ?? "Default";

	return `btn btn-xs ${color_map[color] || color_map.Default}`;
});
</script>

<template>
	<button
		v-if="isConfigurationButton"
		class="btn btn-xs btn-primary-light"
		@click="openConfigurationModal"
	>
		{{ df.label }}
	</button>
	<div v-else class="control frappe-control editable" :data-fieldtype="df.fieldtype">
		<!-- label -->
		<div class="field-controls">
			<h4 v-if="df.fieldtype == 'Heading'">
				<slot name="label" />
			</h4>
			<button v-else :class="button_class">
				<slot name="label" />
			</button>
			<slot name="actions" />
		</div>

		<!-- description -->
		<div v-if="df.description" class="mt-2 description" v-html="df.description" />
	</div>
</template>

<style lang="scss" scoped>
h4 {
	margin-bottom: 0px;
}
</style>
