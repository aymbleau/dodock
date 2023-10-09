<script setup>
import { computed } from "vue";

const props = defineProps({
	tag: { type: String, default: "li", },
	href: { type: String, default: "", },
	label: { type: String, default: "" },
	color: { type: String, default: "currentColor" },
	icon: { type: String, default: "" },
	extras: { type: Object, default: null },
})

const innerProps = computed(() => {
	if (!frappe?.ui?.color?.color_to_hsl) return {};
	const color = frappe.ui.color_map?.[props.color]?.[2] || props.color;
	const theme = document.documentElement?.getAttribute("data-theme-mode") || "light";
	const defaultColor = { h: 0, s: 0, l: theme === "light" ? 0 : 100 };
	const hasColor = !!color;
	const hsl = (hasColor && frappe.ui.color.color_to_hsl(color)) || defaultColor;
	const hslString = `${hsl.h}, ${hsl.s}%, ${hsl.l}%`;
	const attrs = {
		style: {
			"--item-color": `hsl(${hslString})`,
			"--item-color-hsl": hslString,
		},
		tabindex: 0,
		href: props.href || null,
	}
	if (props.extras) {
		for (const key in props.extras) {
			attrs[`data-${key}`] = props.extras[key];
		}
	} else {
		attrs.title = props.label;
	}

	if (hasColor) {
		attrs.style["--icon-fill"] = `hsl(${hslString})`
	}
	return attrs;
})

const innerTag = computed(() => {
	if (props.href) {
		return "a"
	} else {
		return "button"
	}
})

const iconHtml = computed(() => {
	if (!frappe?.utils?.icon) return {};
	if (props.icon) {
		return frappe.utils.icon(props.icon, "md")
	}
})
</script>

<template>
	<component :is="props.tag" class="BigmenuItem">
		<component class="BM--link btn-reset" :is="innerTag" v-bind="innerProps">
			<span class="BM--icon flex" v-if="iconHtml" v-html="iconHtml" />
			<span class="BM--label ellipsis">{{ props.label }}</span>
		</component>
	</component>
</template>

<style>
/* Size */
.BM--link {
	display: flex;
	align-items: center;
	justify-content: flex-start;
	width: 100%;
	gap: var(--padding-xs);
}

/* Style */
.BM--link {
	border-radius: 4px;
	padding: 2px;
	text-decoration: none !important;
}

/* .BM--icon {
	--icon-fill: hsla(var(--item-color-hsl), 0.3);
	--icon-stroke: var(--item-color, currentColor);
} */

/* Hover */
.BM--link:is(:hover,:focus-visible) {
	background-color: hsla(var(--item-color-hsl), 0.1);
	box-shadow: 0 0 0 2px hsla(var(--item-color-hsl), 0.7);
}

.BM--link:is(:hover,:focus-visible) .BM--label {
	text-decoration: underline;
}

/* Transition */
.BM--link {
	transition: all 50ms ease;
}
</style>
