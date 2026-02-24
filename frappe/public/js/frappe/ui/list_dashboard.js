frappe.provide("frappe.ui");

frappe.ui.ListDashboard = class ListDashboard {
	constructor({ list_view, settings }) {
		this.list_view = list_view;
		this.settings = settings;
		const page_toolbars = list_view.parent.getElementsByClassName("page-toolbar");
		if (!page_toolbars.length) {
			return;
		}
		this.page_toolbar = page_toolbars[0];
		this.data = {};
	}

	refresh() {
		this.build();
	}

	async build() {
		await this.get_data();
		this.page_toolbar.innerHTML = "";

		const dashboard_container = document.createElement("div");
		dashboard_container.classList.add("list-dashboard", "pb-4", "w-100");
		this.page_toolbar.appendChild(dashboard_container);

		this.settings.cards.forEach((card_settings) => {
			const status_data = this.data[card_settings.id || card_settings.value] || {
				count: 0,
				total: 0,
			};
			const card = document.createElement("div");
			card.classList.add("dashboard-card");

			const color = card_settings.color_map?.[card_settings.value] || card_settings.color;
			const bg = card_settings.bg_map?.[card_settings.value] || card_settings.bg;

			if (color) card.style.setProperty("--card-color", color);
			if (bg) card.style.setProperty("--card-bg-color", bg);

			card.onclick = () => {
				if (card_settings.filters) {
					this.list_view.filter_area.add(card_settings.filters);
				} else {
					this.list_view.filter_area.add(
						this.list_view.doctype,
						card_settings.field,
						"=",
						card_settings.value
					);
				}
			};

			// Icon container
			const icon_wrapper = document.createElement("div");
			icon_wrapper.classList.add("icon-wrapper");
			icon_wrapper.innerHTML = frappe.utils.icon(card_settings.icon, "lg");

			// Text container
			const text_content = document.createElement("div");
			text_content.classList.add("text-content");

			const label = document.createElement("div");
			label.classList.add("label");

			const label_text = document.createElement("span");
			label_text.innerText = card_settings.label;
			label.appendChild(label_text);

			const count_badge = document.createElement("span");
			count_badge.classList.add("count-badge");
			count_badge.innerText = status_data.count || 0;
			label.appendChild(count_badge);

			const value = document.createElement("div");
			value.classList.add("value");
			if (status_data.total !== undefined) {
				value.innerText = frappe.format(
					status_data.total || 0,
					{
						fieldtype: "Currency",
						currency: card_settings.currency || frappe.boot.sysdefaults.currency,
					},
					{
						only_value: true,
					}
				);
			} else {
				value.innerText = status_data.count || 0;
			}

			text_content.appendChild(label);
			text_content.appendChild(value);

			card.appendChild(icon_wrapper);
			card.appendChild(text_content);

			dashboard_container.appendChild(card);
		});

		this.page_toolbar.classList.remove("hide");
	}

	async get_data() {
		if (this.settings.get_data) {
			this.data = await this.settings.get_data(this.list_view);
			return;
		}

		return frappe.call({
			method: this.settings.method,
			args: {
				...this.settings.args,
				filters: this.list_view.get_filters_for_args(),
				cards: this.settings.cards,
			},
			callback: (response) => {
				this.data = response.message || {};
			},
		});
	}
};
