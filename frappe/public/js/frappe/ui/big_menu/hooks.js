import { inject, onMounted, onUnmounted, ref, watch } from "vue";
import {
	enrich_route,
	get_frequently_used_lists,
	get_frequently_used_workspaces,
	get_last_used_docs,
	get_related_doctype_routes,
} from "./api";

export function useFrequentWorkspaces() {
	const items = ref([]);
	onMounted(async () => {
		items.value = await get_frequently_used_workspaces();
	});
	return items;
}

export function useFrequentListViews() {
	const items = ref([]);
	onMounted(async () => {
		items.value = await get_frequently_used_lists();
	});
	return items;
}

export function useOpenDocuments() {
	const items = ref([]);

	let lastUsedDocs = null;
	let fromLocalStorage = [];
	try {
		fromLocalStorage = JSON.parse(localStorage.getItem("bigmenu:history")) || [];
	} catch (e) {
		console.warn(e); // eslint-disable-line
	}

	async function update_items() {
		const unique_routes = new Set();
		const route_history = frappe.route_history?.slice() || [];
		const routes = route_history.filter((route) => route[0] === "Form");
		routes.push(...fromLocalStorage);
		localStorage.setItem("bigmenu:history", JSON.stringify(routes.slice(0, 15)));

		const open_docs = await Promise.all(routes.map(enrich_route));

		lastUsedDocs ??= await get_last_used_docs();

		items.value = [...open_docs, ...lastUsedDocs]
			.filter(({ route }) => {
				const key = route.join("/");
				if (unique_routes.has(key)) {
					return false;
				}
				unique_routes.add(key);
				return true;
			})
			.slice(0, 15);
	}

	onMounted(() => {
		update_items();
		frappe.router.on("change", update_items);
	});

	onUnmounted(() => {
		frappe.router.off("change", update_items);
	});

	return items;
}

export function useRelatedDoctypes() {
	const items = ref([]);

	const update_items = async () => {
		items.value = await get_related_doctype_routes(cur_frm);
	};

	onMounted(() => {
		update_items();
		frappe.router.on("change", update_items);
	});

	onUnmounted(() => {
		frappe.router.off("change", update_items);
	});

	watch(inject("isOpen"), update_items);

	return items;
}
