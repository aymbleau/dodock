<script setup>
import BigmenuColumn from "./BigmenuColumn.vue";
import BigmenuItem from "./BigmenuItem.vue";
import { useOpenDocuments } from "./hooks";

const items = useOpenDocuments();
</script>

<template>
	<BigmenuColumn>
		<template #title>
			{{ __("Recent Documents") }}
		</template>

		<BigmenuItem
			v-for="item in items"
			v-bind="item"
			:key="item.label"
		/>
	</BigmenuColumn>
</template>
