<script setup>
const props = defineProps({
	empty: { type: Boolean, default: false },
})
</script>

<template>
	<section class="BigmenuColumn" :class="{ 'BigmenuColumn--empty': empty }">
		<h4 class="BM--col-title">
			<slot name="title"></slot>
		</h4>
		<ul class="list-unstyled">
			<slot></slot>
		</ul>
	</section>
</template>

<style>
.BigmenuColumn {
	display: flex;
	flex-direction: column;
	align-items: stretch;
	gap: var(--padding-sm);
	width: 256px;
}

.BM--col-title {
	font-size: var(--font-size-sm);
	font-weight: 700;
	background-color: var(--bg-color);
	padding: var(--padding-sm) var(--padding-sm);
	margin: 0;
	border-radius: 2px;
	box-shadow: 0 0 0 2px var(--bg-color);
}

/* .BigmenuColumn:is(:hover,:focus-within) { } */

.BigmenuColumn > ul {
	display: flex;
	flex-direction: column;
	align-items: stretch;
	gap: var(--padding-xs);
}

.BigmenuColumn > ul > li {
	margin: 0;
	flex: 1;
}

.BigmenuColumn--empty {
	opacity: 0.4;
}
</style>
