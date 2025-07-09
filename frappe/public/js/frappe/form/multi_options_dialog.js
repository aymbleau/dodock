frappe.ui.form.MultiOptionsDialog = class MultiOptionsDialog {
	constructor(opts) {
		Object.assign(this, opts);
		this.init();
	}

	init() {
		this.buildContent();
		this.createDialog();
	}

	buildContent() {
		const options = this.options.map((option) => this.createOptionButton(option));
		this.content = this.createContainer(options);
	}

	createOptionButton(option) {
		const button = document.createElement("div");
		button.className = "multioptions-select-button";

		const innerButton = document.createElement("button");
		innerButton.className =
			"btn d-flex flex-column justify-content-center align-items-center h-100";

		this.applyButtonStyles(innerButton, option);

		if (option.icon) {
			const icon = document.createElement("div");
			icon.innerHTML = frappe.utils.icon(option.icon, "md");
			innerButton.appendChild(icon);
		}

		const label = document.createElement("div");
		label.textContent = option.label || "";
		innerButton.appendChild(label);

		button.appendChild(innerButton);
		button.addEventListener("click", option.action);

		return button;
	}

	applyButtonStyles(button, option) {
		if (option.primary) button.classList.add("btn-primary");
		if (option.secondary) button.classList.add("btn-secondary");
		if (option.classes) button.classList.add(option.classes);
	}

	createContainer(options) {
		const container = document.createElement("div");
		container.className = "container multioptions-select";

		const innerContainer = document.createElement("div");
		innerContainer.className =
			"d-flex flex-column justify-content-center align-items-center multioptions-select-container";

		const titleDiv = document.createElement("div");
		titleDiv.className = "title";
		titleDiv.textContent = this.title || "";

		const optionsDiv = document.createElement("div");
		optionsDiv.className = "multioptions-select-options";
		optionsDiv.style.gridTemplateColumns = `repeat(${Math.min(this.options.length, 6)}, 1fr)`;

		options.forEach((option) => optionsDiv.appendChild(option));

		innerContainer.append(titleDiv, optionsDiv);
		container.appendChild(innerContainer);

		return container;
	}

	createDialog() {
		this.dialog = new frappe.ui.Dialog({
			title: this.dialog_title || __("Select an option"),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "content",
				},
			],
			size: this.size,
			onhide: () => {
				this.dialog.is_visible = false;
			},
		});

		this.dialog.get_field("content").wrapper.appendChild(this.content);
		this.dialog.show();
	}
};
