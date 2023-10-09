<script setup>
import BigmenuColumnWorkspaces from "./BigmenuColumnWorkspaces.vue";
import BigmenuColumnLists from "./BigmenuColumnLists.vue";
import BigmenuColumnOpendocs from "./BigmenuColumnOpendocs.vue";
import BigmenuColumnRelated from "./BigmenuColumnRelated.vue";
</script>

<template>
	<header>
		<h3>Navigation rapide</h3>
	</header>

	<div class="BM--cols">
		<BigmenuColumnWorkspaces />
		<BigmenuColumnLists />
		<BigmenuColumnOpendocs />
		<BigmenuColumnRelated />
	</div>

	<footer class="small text-muted">
		Utilisez Ctrl-G pour accéder à la recherche rapide.
	</footer>
</template>

<style>
.BM--cols {
	display: flex;
	flex-wrap: wrap;
	gap: var(--padding-sm);
}
</style>
