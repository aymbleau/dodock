/* eslint-disable no-console */
import { createApp } from "vue";
import bigMenuVue from "./BigMenu.vue";

export class BigMenu {
	static Simple() {
		const big_menu = new BigMenu("BigMenu");
		big_menu.mountAfter(".navbar .navbar-brand.navbar-home");
		return big_menu;
	}

	constructor(domId) {
		this.domId = domId;
	}

	mountAfter(selector) {
		const sibling = document.querySelector(selector);
		if (sibling) {
			sibling.after(this.domElement);
			sibling.classList.add("BigMenu--trigger");
			this.domElement.classList.add("BigMenu--wrapper");
			this.domElement.parentElement.classList.add("BigMenu--container");
			this._mount();
		} else {
			console.error(
				`Could not find '${selector}' to mount BigMenu#${this.domId} after. Doing nothing.`
			);
		}
	}

	/** @private */
	get domElement() {
		if (!this._domElement) {
			this._domElement = this._makeWrapper();
		}
		return this._domElement;
	}

	/** @private */
	_makeWrapper() {
		let big_menu = document.getElementById(this.domId);
		if (big_menu) {
			big_menu.remove();
		}
		big_menu = document.createElement("div");
		big_menu.id = this.domId;
		return big_menu;
	}

	/** @private */
	_mount() {
		const app = createApp(bigMenuVue);
		SetVueGlobals(app);
		app.provide("bigMenu", this);
		app.mount(this.domElement);
	}
}

frappe.provide("frappe.ui");
frappe.ui.BigMenu = BigMenu;

// Listen for: $(document).trigger("toolbar_setup");
// document.addEventListener("toolbar_setup", () => BigMenu.Simple());
