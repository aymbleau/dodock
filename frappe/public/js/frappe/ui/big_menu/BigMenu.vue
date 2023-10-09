<script setup>
import { onMounted, onUnmounted, provide, ref, watch } from "vue";
import BigmenuContents from "./BigmenuContents.vue";

const isOpen = ref(false);
provide("isOpen", isOpen);

const element = ref(null);
const parentElement = ref(null);

watch(element, (newEl) => {
	if (newEl) {
		parentElement.value = newEl.closest(".BigMenu--wrapper");
	} else {
		parentElement.value = null;
	}
})

function updateIsOpen() {
	const opacity = parentElement.value ? window.getComputedStyle(parentElement.value).opacity : "?";
	isOpen.value = opacity !== "0"; // optimistic
}

const useEventListener = (eventName, handler, el) => {
	const on = () => el.value?.addEventListener(eventName, handler);
	const off = () => el.value?.removeEventListener(eventName, handler);
	onMounted(on);
	onUnmounted(off);
	watch(el, (newEl, prevEl) => {
		if (prevEl) off();
		if (newEl) on();
	});
};

onMounted(updateIsOpen);
useEventListener("transitionstart", updateIsOpen, parentElement);
useEventListener("transitionend", updateIsOpen, parentElement);
</script>

<template>
	<nav class="BigMenu" ref="element">
		<BigmenuContents />
	</nav>
</template>

<style>
/* Debug */
/* .BigMenu--trigger { border: 1px dashed cyan; } */
/* .BigMenu--wrapper { border: 1px dashed magenta; } */
/* .BigMenu--wrapper::before { border: 1px dashed orange; } */

/* Position */
.BigMenu--container {
	position: relative;
}
.BigMenu--trigger {
	z-index: 2;
}
.BigMenu--wrapper {
	position: absolute;
	top: 0px;
	left: 0px;
	z-index: 1;

	--offset-top: calc(var(--navbar-height) - var(--padding-xs));
	margin-top: var(--offset-top);
}
.BigMenu--wrapper::before {
	position: absolute;
	top: -48px;
	left: 0px;
	height: 48px;
	width: 256px;
	transform: rotate(10.5deg);
	content: "";
	transform-origin: bottom left;
	z-index: -1;
}

/* Visibility */
.BigMenu--wrapper {
	pointer-events: none;
	opacity: 0;
	visibility: hidden;
	transform: translateY(-0.5rem);

	transition: all 0.1s ease;
	transition-property: opacity, visibility, transform;
	will-change: opacity, visibility, transform;
}
.BigMenu--trigger:is(:hover,:focus-visible) ~ .BigMenu--wrapper,
.BigMenu--wrapper:hover,
.BigMenu--wrapper:has(:focus-visible) {
	pointer-events: auto;
	opacity: 1;
	visibility: visible;
	transform: translateY(0);
	will-change: auto; /* is blurry without this */
}

/* Styling */
.BigMenu {
	z-index: 1;
	/* margin-top: var(--offset-top); */
	background-color: var(--fg-color);
	box-shadow: var(--shadow-lg);
	padding: var(--padding-lg);
	border-radius: var(--border-radius);
	user-select: none;
	max-width: 90vw;
}
</style>
