frappe.views.list_overlay = class BaseListOverlay {
	/**
	 * @param {string} title - The title of the overlay.
	 * @param {object} parent - The parent wrapper for the overlay.
	 */
	constructor(opts) {
		Object.assign(this, opts);

		this.sidebar = this.build_sidebar();
		this.parent[0].appendChild(this.sidebar);
		this.showSidebar = false;
		this.open_width = "32rem";

		this.bind_close_button();
	}

	build_sidebar() {
		const wrapper = document.createElement("div");
		wrapper.classList.add(
			"list-overlay-sidebar",
			"position-fixed",
			"shadow-lg",
			"transition-all",
			"overflow-hidden",
			"d-flex",
			"flex-column"
		);
		wrapper.style.width = 0.0;
		wrapper.style.transition = "width 0.3s ease";
		wrapper.style.height = "calc(100vh - var(--navbar-height))";

		this.topSection = document.createElement("div");
		this.topSection.classList.add(
			"d-flex",
			"align-items-center",
			"justify-content-between",
			"p-3",
			"border-bottom"
		);

		this.titleSection = document.createElement("div");
		this.titleSection.classList.add("mb-0", "list-overlay-title");
		this.titleSection.innerText = this.title || "";

		this.closingButton = document.createElement("a");
		this.closingButton.classList.add("collapse-sidebar-overlay");

		this.closingIcon = document.createElement("svg");
		this.closingIcon.classList.add("icon");
		this.closingIcon.innerHTML = frappe.utils.icon("arrow-right-to-line");

		this.closingButton.appendChild(this.closingIcon);

		this.topSection.appendChild(this.titleSection);
		this.topSection.appendChild(this.closingButton);

		wrapper.appendChild(this.topSection);

		this.mainSection = document.createElement("div");
		this.mainSection.classList.add("list-overlay-body");

		wrapper.appendChild(this.mainSection);

		this.bottomSection = document.createElement("div");
		this.bottomSection.classList.add("list-overlay-footer");
		wrapper.appendChild(this.bottomSection);

		return wrapper;
	}

	open() {
		this.sidebar.style.width = this.open_width;
		this.showSidebar = true;
	}

	close() {
		this.sidebar.style.width = "0";
		this.showSidebar = false;
	}

	bind_close_button() {
		const collapseSidebarBtn = this.sidebar.getElementsByClassName(
			"collapse-sidebar-overlay"
		)[0];

		collapseSidebarBtn.addEventListener("click", () => {
			this.showSidebar = false;
			this.sidebar.style.width = "0";
		});
	}

	set_title(title) {
		this.titleSection.innerText = title;
		this.title = title;
	}
};
