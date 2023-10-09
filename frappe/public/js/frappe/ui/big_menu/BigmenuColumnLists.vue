<script setup>
import BigmenuColumn from "./BigmenuColumn.vue";
import BigmenuItem from "./BigmenuItem.vue";
import { useFrequentListViews } from "./hooks";

const views = useFrequentListViews();
</script>

<template>
	<BigmenuColumn>
		<template #title>
			{{ __("Lists") }}
		</template>

		<BigmenuItem
			v-for="item in views"
			v-bind="item"
			:key="item.label"
		/>
	</BigmenuColumn>
</template>
