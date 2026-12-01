// @dokos: the count beside a sidebar link, from the `sidebar_item_counts` hook
// (frappe/desk/sidebar_counts.py).

const EVENT = "sidebar_item_count_changed";
// A sidebar is rebuilt on each change of module: the counts it shows again are not asked again
// before this.
const MAX_AGE = 5 * 60 * 1000;
// Every open desk hears a change at once, so each asks after its own delay.
const REFRESH_DELAY = 2000;
const REFRESH_SPREAD = 8000;

frappe.ui.SidebarCounts = class SidebarCounts {
	constructor(sidebar) {
		this.sidebar = sidebar;
		this.counts = new Map(); // key -> { count, at }
		this.timers = new Map();
		frappe.realtime.on(EVENT, ({ link_type, link_to } = {}) =>
			this.expire(link_type, link_to)
		);
	}

	has_count(item) {
		return !!(
			item.type === "Link" &&
			frappe.boot.sidebar_counted_links?.[item.link_type]?.includes(item.link_to)
		);
	}

	key(link_type, link_to) {
		return `${link_type}/${link_to}`;
	}

	// The badge of an item just drawn, empty until its count is known.
	decorate(item, $wrapper) {
		if (!this.has_count(item)) return;
		const $badge = $(
			`<span class="sidebar-item-count es-badge hidden" data-size="sm" data-variant="subtle"></span>`
		)
			.attr("data-count-key", this.key(item.link_type, item.link_to))
			.attr("data-link-type", item.link_type)
			.attr("data-link-to", item.link_to);
		const $anchor = $wrapper.find(".item-anchor").first();
		$(`<span class="sidebar-item-suffix"></span>`)
			.append($badge)
			.insertAfter($anchor.find(".sidebar-item-label"));
		this.draw(this.key(item.link_type, item.link_to));
	}

	badges() {
		return this.sidebar.$items_container.find(".sidebar-item-count");
	}

	// Ask for the counts on screen that are missing or old.
	refresh() {
		const links = new Map();
		this.badges().each((_, badge) => {
			const { countKey, linkType, linkTo } = badge.dataset;
			const known = this.counts.get(countKey);
			if (!known || Date.now() - known.at > MAX_AGE) links.set(countKey, [linkType, linkTo]);
		});
		if (links.size) this.fetch(links);
	}

	fetch(links) {
		const asked_at = Date.now();
		// Asked for counts as known until the answer, or a sidebar redrawn meanwhile asks twice.
		for (const key of links.keys()) {
			this.counts.set(key, { ...this.counts.get(key), at: asked_at });
		}
		return frappe
			.xcall(
				"frappe.desk.sidebar_counts.get_counts",
				{ links: [...links.values()] },
				"POST",
				{ silent: true }
			)
			.then((rows) => {
				const found = new Map(
					rows.map((row) => [this.key(row.link_type, row.link_to), row.count])
				);
				for (const key of links.keys()) {
					// a count set or asked again since is newer than this answer
					if (this.counts.get(key)?.at === asked_at) {
						this.store(key, found.get(key) || 0, asked_at);
					}
				}
			})
			.catch(() => {}); // the count is a hint
	}

	// A page that knows its own count sets it, without a request.
	set(link_type, link_to, count) {
		this.store(this.key(link_type, link_to), cint(count), Date.now());
	}

	store(key, count, at) {
		this.counts.set(key, { count, at });
		this.draw(key);
	}

	expire(link_type, link_to) {
		const key = this.key(link_type, link_to);
		if (!this.counts.has(key) || this.timers.has(key)) return;
		const delay = REFRESH_DELAY + Math.random() * REFRESH_SPREAD;
		this.timers.set(
			key,
			setTimeout(() => {
				this.timers.delete(key);
				// kept on screen until the new one, and asked again at once if it is there
				const known = this.counts.get(key);
				if (known) this.counts.set(key, { ...known, at: 0 });
				this.refresh();
			}, delay)
		);
	}

	draw(key) {
		const count = this.counts.get(key)?.count || 0;
		this.badges()
			.filter((_, badge) => badge.dataset.countKey === key)
			.text(count > 99 ? "99+" : count)
			.toggleClass("hidden", !count);
	}
};
