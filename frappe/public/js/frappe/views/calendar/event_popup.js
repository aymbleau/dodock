import "./event_popup.html";

const HIDDEN_FIELDS = ["subject", "starts_on", "ends_on", "all_day"];
// Calendar View Status colors that are not Espresso badge themes
const BADGE_THEMES = { darkgray: "gray", darkgrey: "gray", grey: "gray", orange: "amber" };

/**
 * The popover shown when an event is clicked in the calendar or the planning view.
 *
 * A doctype can add sections of cards to it with `get_event_popup_sections(doc, info)` in
 * its `frappe.views.calendar[doctype]` settings. It returns (a promise of)
 * `[{ label, cards: [entry, ...] }]`, where each entry is the input of
 * `frappe.ui.document_timeline.render_card`.
 */
export class EventPopupManager {
	/**
	 * @typedef {import('@fullcalendar/core').EventApi} EventApi
	 *
	 * @typedef {EventApi & { el: HTMLElement }} EventApiWithElement
	 *
	 * @typedef {object} EventPopupOptions
	 * @property {string} doctype
	 * @property {string} container
	 * @property {string} [status_field] Field shown as a badge next to the time.
	 * @property {object} [status_colors] Status value → color, as in a Calendar View.
	 * @property {function} [on_open] Called with the event info when its popover opens.
	 */

	constructor(/** @type {EventPopupOptions} */ options) {
		const requiredOptions = ["doctype", "container"];
		for (const option of requiredOptions) {
			if (!options[option]) {
				console.error(`Calendar View: EventPopupManager: Option '${option}' is required`);
			}
		}
		this.options = options;
	}

	async setup() {
		await frappe.model.with_doctype(this.options.doctype);
		this.meta = frappe.get_meta(this.options.doctype);
	}

	addEventPopup(/** @type {EventApiWithElement} */ info) {
		const main = info.el.querySelector(".fc-event-main");
		if (!main) {
			// In a compact view, don't bother
			return;
		}

		info.el.ariaLabel = __("Click to view details");
		info.el.href = frappe.utils.get_form_link(this.options.doctype, info.event.id);
		info.el.position = "relative";
		main.append(this.makeEditIcon());

		// Registered before the popover's own click listener, so it can keep it from toggling
		info.el.addEventListener("click", (event) => this.onEventClick(event, info));
		info.el.addEventListener("dblclick", () => {
			info.el._evpPopover?.close();
			this.openForm(info);
		});

		info.el._evpPopover = new frappe.ui.Popover({
			trigger: info.el,
			content: () => this.buildEventPopup(info),
			side: "right",
			align: "start",
			css_class: "evp",
			on_open: (popover) => this.onOpen(info, popover),
		});
	}

	removeEventPopup(/** @type {EventApiWithElement} */ info) {
		info.el._evpPopover?.destroy();
		info.el._evpPopover = null;
	}

	/** @private */
	onEventClick(event, info) {
		const plain_click =
			event.button === 0 &&
			!(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);

		if (plain_click && !event.target.closest("[data-action=edit]")) {
			// FullCalendar's eventClick would open the form instead
			event.stopPropagation();
			return;
		}

		// Modifier clicks follow the link natively: keep the popover closed
		event.stopImmediatePropagation();
		if (event.target.closest("[data-action=edit]")) {
			event.preventDefault();
			this.openForm(info);
		}
	}

	/** @private */
	onOpen(info, popover) {
		this.options.on_open?.(info);
		this.populateAsync(info, popover.panel).then(() => popover.onreposition?.());
	}

	/** @private */
	openForm(info) {
		frappe.set_route("Form", this.options.doctype, info.event.id);
	}

	/** @private */
	buildEventPopup(/** @type {EventApiWithElement} */ info) {
		const body = document.createElement("div");
		body.innerHTML = frappe.render_template("event_popup", {});
		const qs = (key) => body.querySelector(`[data-key='${key}']`);

		qs("toolbar").append(...this.makeToolbar(info));

		// @dokos: outlined events (color style "Border") have a transparent background
		qs("swatch").style.backgroundColor =
			info.event.backgroundColor === "transparent"
				? info.event.borderColor
				: info.event.backgroundColor;
		qs("subject").textContent = info.event.title || "";
		qs("timestamp").textContent = this.formatTimestamp(info.event);

		if (strip_html(info.event.extendedProps.description).trim()) {
			qs("description").innerHTML = info.event.extendedProps.description;
			qs("description").hidden = false;
		}

		return body.firstElementChild;
	}

	/** @private */
	makeToolbar(info) {
		const close = frappe.ui.button({
			icon: "x",
			title: __("Close"),
			variant: "ghost",
			onclick: () => info.el._evpPopover?.close(),
		});
		const edit = frappe.ui.button({
			icon: "pencil",
			title: __("Edit"),
			variant: "ghost",
			onclick: () => {
				info.el._evpPopover?.close();
				this.openForm(info);
			},
		});
		const toolbar = [edit, close];

		if (frappe.perm.has_perm(this.options.doctype, 0, "delete")) {
			const remove = frappe.ui.button({
				icon: "trash",
				title: __("Delete"),
				variant: "ghost",
				onclick: () => {
					info.el._evpPopover?.close();
					frappe.model.delete_doc(this.options.doctype, info.event.id, () =>
						info.event.remove()
					);
				},
			});
			toolbar.splice(1, 0, remove);
		}
		return toolbar.map(($button) => $button.get(0));
	}

	/** @private */
	formatTimestamp(event) {
		const options = { dateStyle: "medium" };
		if (!event.allDay) {
			options.timeStyle = "short";
		}
		const formatter = new Intl.DateTimeFormat(frappe.boot.lang, options);
		return formatter.formatRange(event.start, event.end || event.start);
	}

	/** @private */
	async populateAsync(info, panel) {
		const doc = await frappe.model.with_doc(this.options.doctype, info.event.id);
		if (!doc || !panel?.isConnected) return;

		const qs = (key) => panel.querySelector(`[data-key='${key}']`);
		this.populateStatus(qs("status"), doc);
		this.populateFields(qs("fields"), doc);
		this.populateLinks(qs("links"), doc);
		await this.populateSections(qs("sections"), doc, info);
	}

	/** @private */
	populateStatus(element, doc) {
		const value = doc[this.options.status_field];
		if (!value) return;

		const color = this.options.status_colors?.[value] || "gray";
		element.innerHTML = frappe.ui.badge.html({
			label: __(value),
			theme: BADGE_THEMES[color] || color,
		});
	}

	/** @private */
	populateFields(element, doc) {
		const items = this.getFields()
			.filter((df) => !frappe.utils.is_empty(doc[df.fieldname]))
			.map((df) => {
				const value = frappe.format(doc[df.fieldname], df, { inline: true }, doc);
				return `<div class="evp-field">
					<dt>${frappe.utils.escape_html(__(df.label, null, df.parent))}</dt>
					<dd>${value}</dd>
				</div>`;
			});

		if (items.length) {
			element.innerHTML = items.join("");
			element.hidden = false;
		}
	}

	/** @private */
	getFields() {
		return this.meta.fields.filter(
			(df) =>
				(df.in_list_view || df.bold) &&
				!HIDDEN_FIELDS.includes(df.fieldname) &&
				df.fieldname !== this.options.status_field &&
				frappe.model.is_value_type(df)
		);
	}

	/** @private */
	populateLinks(element, doc) {
		if (!doc.links?.length) return;

		const list = element.querySelector("ul");
		for (const row of doc.links) {
			const anchor = document.createElement("a");
			anchor.href = frappe.utils.get_form_link(row.link_doctype, row.reference_docname);
			anchor.textContent = row.reference_docname;
			anchor.title = __("{0}: {1}", [__(row.link_doctype), row.reference_docname]);

			const item = document.createElement("li");
			item.append(anchor);
			list.append(item);
		}
		element.hidden = false;
	}

	/** @private */
	async populateSections(element, doc, info) {
		const settings = frappe.views.calendar?.[this.options.doctype];
		if (!settings?.get_event_popup_sections) return;

		const sections = (await settings.get_event_popup_sections(doc, info)) || [];
		element.innerHTML = sections
			.filter((section) => section.cards?.length)
			.map((section) => this.renderSection(section))
			.join("");
	}

	/** @private */
	renderSection(section) {
		const cards = section.cards
			.map((entry) => frappe.ui.document_timeline.render_card(entry, { show_avatar: true }))
			.join("");
		return `<section class="evp-section">
			<div class="evp-section-head">
				<span>${frappe.utils.escape_html(section.label)}</span>
				<span class="evp-section-count">${section.cards.length}</span>
			</div>
			<div class="evp-cards">${cards}</div>
		</section>`;
	}

	/** @private */
	makeEditIcon() {
		const editBtn = document.createElement("div");
		editBtn.dataset.action = "edit";
		editBtn.ariaHidden = "true";
		editBtn.classList.add("btn-reset");
		editBtn.style.position = "absolute";
		editBtn.style.bottom = "1px";
		editBtn.style.right = "4px";
		editBtn.style.setProperty("--icon-stroke", "currentColor");
		editBtn.innerHTML = frappe.utils.icon("es-line-edit-alt", "sm");
		return editBtn;
	}
}
