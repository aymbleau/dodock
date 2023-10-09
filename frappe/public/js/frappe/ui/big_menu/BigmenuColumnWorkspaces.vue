<script setup>
import BigmenuColumn from "./BigmenuColumn.vue";
import BigmenuItem from "./BigmenuItem.vue";
import { useFrequentWorkspaces } from "./hooks";

const workspaces = useFrequentWorkspaces();
</script>

<template>
	<BigmenuColumn>
		<template #title>
			{{ __("Workspaces") }}
		</template>

		<BigmenuItem
			v-for="item in workspaces"
			v-bind="item"
			:key="item.label"
		/>
	</BigmenuColumn>
</template>
