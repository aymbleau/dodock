frappe.ui.form.MultiStepOptionsDialog = class MultiStepOptionsDialog {
	constructor(opts) {
		Object.assign(this, opts);
		this.currentStep = 0;
		this.stepData = {};
		this.init();
	}

	init() {
		this.buildContent();
		this.createDialog();
	}

	buildContent() {
		this.content = this.createContainer();
		this.renderCurrentStep();
	}

	getCurrentStepConfig() {
		return this.steps[this.currentStep];
	}

	renderCurrentStep() {
		const stepConfig = this.getCurrentStepConfig();
		const container = this.content.querySelector(".multioptions-select-container");

		// Clear previous content
		container.innerHTML = "";

		// Add title
		const titleDiv = document.createElement("div");
		titleDiv.className = "title";
		titleDiv.textContent = stepConfig.title || "";
		container.appendChild(titleDiv);

		// Add progress indicator if more than one step
		if (this.steps.length > 1) {
			const progressDiv = this.createProgressIndicator();
			container.appendChild(progressDiv);
		}

		// Add step content
		if (stepConfig.type === "options") {
			const optionsDiv = this.createOptionsStep(stepConfig);
			container.appendChild(optionsDiv);
		} else if (stepConfig.type === "form") {
			const formDiv = this.createFormStep(stepConfig);
			container.appendChild(formDiv);
		}

		// Add navigation buttons
		const navDiv = this.createNavigation();
		container.appendChild(navDiv);
	}

	createProgressIndicator() {
		const progressContainer = document.createElement("div");
		progressContainer.className = "step-progress";
		progressContainer.innerHTML = `
	  <div class="progress-bar">
		<div class="progress-fill" style="width: ${
			((this.currentStep + 1) / this.steps.length) * 100
		}%"></div>
	  </div>
	  <div class="step-indicator">
		Étape ${this.currentStep + 1} sur ${this.steps.length}
	  </div>
	`;
		return progressContainer;
	}

	createOptionsStep(stepConfig) {
		const optionsDiv = document.createElement("div");
		optionsDiv.className = "multioptions-select-options";

		const options = stepConfig.options.map((option) =>
			this.createOptionButton(option, stepConfig)
		);
		options.forEach((option) => optionsDiv.appendChild(option));

		return optionsDiv;
	}

	createFormStep(stepConfig) {
		const formDiv = document.createElement("div");
		formDiv.className = "multioptions-form-step";

		stepConfig.fields.forEach((field) => {
			const fieldContainer = document.createElement("div");
			fieldContainer.className = "form-group";

			let control = frappe.ui.form.make_control({
				df: field,
				parent: fieldContainer,
				render_input: true,
			});

			if (control.wrapper) {
				formDiv.appendChild(fieldContainer);
			}
		});

		return formDiv;
	}

	setupLinkField(input, field) {
		// Basic autocomplete setup - you can enhance this with frappe.ui.form.LinkSelector
		input.addEventListener("input", (e) => {
			const value = e.target.value;
			if (value.length > 2 && field.options) {
				// Here you would typically call frappe.db.get_list or similar
				// For now, we'll just store the value
				this.stepData[field.fieldname] = value;
			}
		});
	}

	createNavigation() {
		const navDiv = document.createElement("div");
		navDiv.className = "step-navigation";

		// Previous button
		if (this.currentStep > 0) {
			const prevBtn = document.createElement("button");
			prevBtn.className = "btn btn-default mr-3";
			prevBtn.textContent = __("Previous");
			prevBtn.addEventListener("click", () => this.previousStep());
			navDiv.appendChild(prevBtn);
		}

		// Next/Finish button
		const nextBtn = document.createElement("button");
		nextBtn.className = "btn btn-primary";

		if (this.currentStep === this.steps.length - 1) {
			nextBtn.textContent = __("Save");
			nextBtn.addEventListener("click", () => this.finish());
		} else {
			nextBtn.textContent = __("Next");
			nextBtn.addEventListener("click", () => this.nextStep());
		}

		navDiv.appendChild(nextBtn);

		return navDiv;
	}

	createOptionButton(option, stepConfig) {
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

		// Handle option selection
		button.addEventListener("click", () => {
			this.stepData[stepConfig.fieldname] = option.value || option.label;

			if (option.action) {
				option.action();
			}

			// Auto-advance to next step for option selections
			if (this.currentStep < this.steps.length - 1) {
				setTimeout(() => this.nextStep(), 300);
			} else {
				setTimeout(() => this.finish(), 300);
			}
		});

		return button;
	}

	applyButtonStyles(button, option) {
		if (option.classes) button.classList.add(option.classes);
	}

	createContainer() {
		const container = document.createElement("div");
		container.className = "container multioptions-select";

		const innerContainer = document.createElement("div");
		innerContainer.className =
			"d-flex flex-column justify-content-center align-items-center multioptions-select-container";

		container.appendChild(innerContainer);
		return container;
	}

	nextStep() {
		// Collect form data if current step is a form
		const currentStepConfig = this.getCurrentStepConfig();
		if (currentStepConfig.type === "form") {
			this.collectFormData();
		}

		// Validate current step
		if (this.validateCurrentStep()) {
			if (this.currentStep < this.steps.length - 1) {
				this.currentStep++;
				this.renderCurrentStep();
			}
		}
	}

	previousStep() {
		if (this.currentStep > 0) {
			this.currentStep--;
			this.renderCurrentStep();
		}
	}

	collectFormData() {
		const formInputs = this.content.querySelectorAll("[data-fieldname]");
		formInputs.forEach((input) => {
			const fieldname = input.dataset.fieldname;
			this.stepData[fieldname] = input.value;
		});
	}

	validateCurrentStep() {
		const stepConfig = this.getCurrentStepConfig();

		if (stepConfig.type === "form") {
			this.collectFormData();

			// Check required fields
			const requiredFields = stepConfig.fields.filter((field) => field.reqd);
			for (let field of requiredFields) {
				if (!this.stepData[field.fieldname]) {
					frappe.msgprint(`Le champ "${field.label}" est requis.`);
					return false;
				}
			}
		}

		return true;
	}

	finish() {
		if (this.validateCurrentStep()) {
			this.dialog.hide();

			if (this.onComplete) {
				this.onComplete(this.stepData);
			}
		}
	}

	createDialog() {
		this.dialog = new frappe.ui.Dialog({
			title: this.dialog_title || __("Assistant"),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "content",
				},
			],
			size: this.size || "large",
			onhide: () => {
				this.dialog.is_visible = false;
			},
		});

		this.dialog.get_field("content").wrapper.appendChild(this.content);
		this.dialog.show();
	}
};
