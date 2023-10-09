<script setup>
import BigmenuColumn from "./BigmenuColumn.vue";
import BigmenuItem from "./BigmenuItem.vue";
import { useRelatedDoctypes } from "./hooks";

const items = useRelatedDoctypes();
</script>

<template>
	<BigmenuColumn :empty="!items.length">
		<template #title>
			{{ __("Linked Documents") }}
		</template>

		<BigmenuItem
			v-for="item in items"
			v-bind="item"
			:key="item.label"
		/>

		<div class="small text-muted" style="padding: 2px;">
			{{ __("No linked documents") }}
		</div>
	</BigmenuColumn>
</template>
