// Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License. See license.txt

import "./section.js";

frappe.ui.form.Dashboard = class FormDashboard {
	constructor(parent, frm) {
		this.parent = parent;
		this.frm = frm;
		this.setup_dashboard_sections();
	}

	setup_dashboard_sections() {
		this.progress_area = this.make_section({
			css_class: "progress-area",
			hidden: 1,
			collapsible: 1,
			is_dashboard_section: 1,
		});

		this.heatmap_area = this.make_section({
			label: __("Activity"),
			css_class: "form-heatmap",
			hidden: 1,
			collapsible: 1,
			is_dashboard_section: 1,
			body_html: `
				<div id="heatmap-${frappe.model.scrub(this.frm.doctype)}" class="heatmap"></div>
				<div class="text-muted small heatmap-message hidden"></div>
			`,
			fieldname: "form_dashboard_heatmap",
		});

		this.chart_area = this.make_section({
			label: __("Graph"),
			css_class: "form-graph",
			hidden: 1,
			collapsible: 1,
			is_dashboard_section: 1,
			fieldname: "form_dashboard_chart",
		});

		this.stats_area_row = $(`<div class="row"></div>`);
		this.stats_area = this.make_section({
			label: __("Stats"),
			css_class: "form-stats",
			hidden: 1,
			collapsible: 1,
			is_dashboard_section: 1,
			body_html: this.stats_area_row,
			fieldname: "form_dashboard_stats",
		});

		this.transactions_area = $(`<div class="transactions"></div>`);

		this.links_area = this.make_section({
			label: __("Connections"),
			css_class: "form-links",
			hidden: 1,
			collapsible: 1,
			is_dashboard_section: 1,
			body_html: this.transactions_area,
			fieldname: "form_dashboard_links",
		});
	}

	make_section(df) {
		return new frappe.ui.form.Section(this.parent, df);
	}

	reset() {
		// clear progress
		this.progress_area.body.empty();
		this.progress_area.hide();

		// clear heatmap
		this.heatmap_area.hide();

		// clear chart
		this.chart_area.hide();

		// clear links
		// @dokos: reset connection-card-stats visibility
		this.links_area.body
			.find(".count, .open-notification, .connection-stat-open, .connection-card-stats")
			.addClass("hidden");
		this.links_area.hide();

		// clear stats
		this.stats_area_row.empty();
		this.stats_area.hide();

		// clear custom
		this.parent.find(".custom").remove();
		// this.hide();
	}

	add_section(body_html, label = null, css_class = "custom", hidden = false) {
		let options = {
			label,
			css_class,
			hidden,
			body_html,
			make_card: true,
			collapsible: 1,
			is_dashboard_section: 1,
		};
		return new frappe.ui.form.Section(this.parent, options).body;
	}

	add_progress(title, percent, message) {
		let progress_chart = this.make_progress_chart(title);

		if (!$.isArray(percent)) {
			percent = this.format_percent(title, percent);
		}

		let progress = $('<div class="progress"></div>').appendTo(progress_chart);

		$.each(percent, function (i, opts) {
			$(
				`<div class="progress-bar ${opts.progress_class}" style="width: ${opts.width}" title="${opts.title}"></div>`
			).appendTo(progress);
		});

		if (!message) message = "";
		$(`<p class="progress-message text-muted small">${message}</p>`).appendTo(progress_chart);

		this.show();

		return progress_chart;
	}

	show_progress(title, percent, message) {
		this._progress_map = this._progress_map || {};
		let progress_chart = this._progress_map[title];
		// create a new progress chart if it doesnt exist
		// or the previous one got detached from the DOM
		if (!progress_chart || progress_chart.parent().length == 0) {
			progress_chart = this.add_progress(title, percent, message);
			this._progress_map[title] = progress_chart;
		}

		if (!$.isArray(percent)) {
			percent = this.format_percent(title, percent);
		}
		progress_chart.find(".progress-bar").each((i, progress_bar) => {
			const { progress_class, width } = percent[i];
			$(progress_bar)
				.css("width", width)
				.removeClass("progress-bar-danger progress-bar-success")
				.addClass(progress_class);
		});

		if (!message) message = "";
		progress_chart.find(".progress-message").text(message);
	}

	hide_progress(title) {
		if (title) {
			this._progress_map[title].remove();
			delete this._progress_map[title];
		} else {
			this._progress_map = {};
			this.progress_area.hide();
		}
	}

	format_percent(title, percent) {
		const percentage = cint(percent);
		const width = percentage < 0 ? 100 : percentage;
		const progress_class = percentage < 0 ? "progress-bar-danger" : "progress-bar-success";

		return [
			{
				title: title,
				width: width + "%",
				progress_class: progress_class,
			},
		];
	}

	make_progress_chart(title) {
		this.progress_area.show();
		return $('<div class="progress-chart" title="' + (title || "") + '"></div>').appendTo(
			this.progress_area.body
		);
	}

	refresh() {
		this.reset();
		if (this.frm.doc.__islocal || !frappe.boot.desk_settings.dashboard) {
			return;
		}

		if (!this.data) {
			this.init_data();
		}

		let show = false;

		if (
			this.data &&
			((this.data.transactions || []).length || (this.data.reports || []).length)
		) {
			if (this.data.docstatus && this.frm.doc.docstatus !== this.data.docstatus) {
				// limited docstatus
				return;
			}
			this.render_links();
			show = true;
		}

		this._fetched_counts = false;
		// @dokos: the form object is reused across documents of the same doctype, so
		// only reuse cached counts when they belong to the current document —
		// otherwise the previous document's connections leak onto this one.
		if (this.frm.dashboard_data && this.frm.dashboard_data_docname === this.frm.docname) {
			this.update_badges(this.frm.dashboard_data.count);
			if (this.frm.dashboard_data.timeline_data) {
				this.update_heatmap(this.frm.dashboard_data.timeline_data);
			}
			this._fetched_counts = true;
		}

		if (this.data.heatmap) {
			this.render_heatmap();
			show = true;
		}

		if (this.data.graph) {
			this.setup_graph();
			// show = true;
		}

		if (show) {
			this.show();
		}
	}

	after_refresh() {
		// show / hide new buttons (if allowed)
		this.links_area.body.find(".btn-new").each((i, el) => {
			if (this.frm.can_create($(el).attr("data-doctype"))) {
				$(el).removeClass("hidden");
			}
		});
		this.observe_link_render();
	}

	observe_link_render() {
		let me = this;
		let element = this.links_area.wrapper[0];

		new IntersectionObserver((entries, observer) => {
			entries.forEach((entry) => {
				if (entry.intersectionRatio > 0) {
					me.set_open_count();
					observer.disconnect(); // only required for first load.
				}
			});
		}).observe(element);
	}

	init_data() {
		this.data = this.frm.meta.__dashboard || {};
		if (!this.data.transactions) this.data.transactions = [];
		if (!this.data.internal_links) this.data.internal_links = {};
		if (!this.data.internal_and_external_links) this.data.internal_and_external_links = {};
		this.filter_permissions();
	}

	add_transactions(opts) {
		// add additional data on dashboard
		let group_added = [];

		if (!Array.isArray(opts)) opts = [opts];

		if (!this.data) {
			this.init_data();
		}

		if (this.data && (this.data.transactions || []).length) {
			// check if label already exists, add items to it
			this.data.transactions.map((group) => {
				opts.map((d) => {
					if (d.label == group.label) {
						group_added.push(d.label);
						group.items.push(...d.items);

						if (d.fieldnames) {
							if (!group.fieldnames) {
								group.fieldnames = {};
							}
							Object.assign(group.fieldnames, d.fieldnames);
						}
					}
				});
			});

			// if label not already present, add new label and items under it
			opts.map((d) => {
				if (!group_added.includes(d.label)) {
					this.data.transactions.push(d);
				}
			});

			this.filter_permissions();
		}
	}

	filter_permissions() {
		// filter out transactions for which the user
		// does not have permission
		let transactions = [];
		(this.data.transactions || []).forEach(function (group) {
			let items = [];
			group.items.forEach(function (doctype) {
				if (frappe.model.can_read(doctype)) {
					items.push(doctype);
				}
			});

			// only add this group, if there is at-least
			// one item with permission
			if (items.length) {
				group.items = items;
				transactions.push(group);
			}
		});
		this.data.transactions = transactions;
	}

	render_links() {
		let me = this;
		this.links_area.show();
		this.links_area.body.find(".btn-new").addClass("hidden");
		if (this.data_rendered) {
			return;
		}

		this.data.frm = this.frm;

		let transactions_area_body = this.transactions_area;

		$(frappe.render_template("form_links", this.data)).appendTo(transactions_area_body);

		this.render_report_links();

		// bind links
		// @dokos: use .connection-card as the link container (replaces .document-link)
		transactions_area_body.find(".badge-link").on("click", function () {
			me.open_document_list($(this).closest(".connection-card"));
		});

		// bind open notifications
		// @dokos: use closest .connection-card instead of .parent()
		transactions_area_body.find(".open-notification").on("click", function () {
			me.open_document_list($(this).closest(".connection-card"), true);
		});

		// bind new
		transactions_area_body.find(".btn-new").on("click", function () {
			const doctype = $(this).attr("data-doctype");
			const fieldname = $(this).attr("data-fieldname");
			me.frm.make_new(doctype, fieldname);
		});

		this.data_rendered = true;
	}

	render_report_links() {
		let parent = this.transactions_area;
		if (this.data.reports && this.data.reports.length) {
			$(frappe.render_template("report_links", this.data)).appendTo(parent);
			// bind reports
			parent.find(".report-link").on("click", (e) => {
				this.open_report($(e.target).parent());
			});
		}
	}

	open_report($link) {
		let report = $link.attr("data-report");

		let fieldname = this.data.non_standard_fieldnames
			? this.data.non_standard_fieldnames[report] || this.data.fieldname
			: this.data.fieldname;

		frappe.provide("frappe.route_options");
		frappe.route_options[fieldname] = this.frm.doc.name;
		frappe.set_route("query-report", report);
	}

	open_document_list($link, show_open) {
		// @dokos: don't use set_route if href is set
		if ($link.find(".badge-link").attr("href")) {
			return (window.location = $link.find(".badge-link").attr("href"));
		}

		// show document list with filters
		let doctype = $link.attr("data-doctype"),
			names = $link.attr("data-names") || [];

		const fieldname = this.get_document_link_fieldname($link);

		if (names.length) {
			frappe.route_options = { name: ["in", names] };
		} else if (
			this.internal_links_found &&
			this.internal_links_found.find((d) => d.doctype === doctype)
		) {
			return false;
		} else if (fieldname) {
			frappe.route_options = this.get_document_filter(doctype, fieldname);
			if (show_open && frappe.ui.notifications) {
				frappe.ui.notifications.show_open_count_list(doctype);
				return;
			}
		}

		frappe.set_route("List", doctype, "List");
	}

	get_document_link_fieldname($link) {
		return (
			$link.find(".document-link-badge").attr("data-fieldname") ||
			(this.data.non_standard_fieldnames &&
				this.data.non_standard_fieldnames[$link.attr("data-doctype")]) ||
			this.data.fieldname
		);
	}

	get_document_filter(doctype, fieldname) {
		// return the default filter for the given document
		// like {"customer": frm.doc.name}
		const filter = {};

		if (
			this.data.dynamic_links &&
			this.data.dynamic_links[fieldname] &&
			this.data.dynamic_links[fieldname][doctype]
		) {
			let dynamic_fieldname = this.data.dynamic_links[fieldname][doctype][1];
			filter[dynamic_fieldname] = this.data.dynamic_links[fieldname][doctype][0];
		} else if (this.data.dynamic_links && this.data.dynamic_links[fieldname]) {
			let dynamic_fieldname = this.data.dynamic_links[fieldname][1];
			filter[dynamic_fieldname] = this.data.dynamic_links[fieldname][0];
		}

		filter[fieldname] = this.frm.doc.name;
		return filter;
	}

	set_open_count() {
		if (
			!this.data ||
			!this.data.transactions ||
			!this.data.fieldname ||
			this.frm.is_new() ||
			this._fetched_counts
		) {
			return;
		}

		// list all items from the transaction list
		let items = [],
			me = this,
			requested_docname = this.frm.docname; // @dokos

		this.data.transactions.forEach(function (group) {
			group.items.forEach(function (item) {
				items.push(item);
			});
		});

		let method = this.data.method || "frappe.desk.notifications.get_open_count";
		frappe.call({
			type: "GET",
			method: method,
			args: {
				doctype: this.frm.doctype,
				name: requested_docname,
				items: items,
			},
			callback: function (r) {
				// @dokos: discard the response if the user navigated to another
				// document while this request was in flight.
				if (me.frm.docname !== requested_docname) {
					return;
				}

				// @dokos: a timed-out count comes back flagged and empty. Don't cache it as a
				// successful load, so the next refresh fetches the counts again.
				if (!r.message || r.message.error || Array.isArray(r.message.count)) {
					me._fetched_counts = false;
					return;
				}

				if (r.message.timeline_data) {
					me.update_heatmap(r.message.timeline_data);
				}

				me.update_badges(r.message.count);

				me.frm.dashboard_data = r.message;
				me.frm.dashboard_data_docname = requested_docname; // @dokos
				me._fetched_counts = true;
				me.frm.trigger("dashboard_update");
			},
			error: function () {
				// @dokos: a failed request must not stop the next refresh from retrying
				me._fetched_counts = false;
			},
		});
	}

	update_badges(count) {
		let me = this;

		this.internal_links_found = count.internal_links_found;

		$.each(count.internal_links_found, function (i, d) {
			me.frm.dashboard.set_badge_count_for_internal_link(
				d.doctype,
				d.open_count,
				d.count,
				d.names
			);
		});

		$.each(count.external_links_found, function (i, d) {
			me.frm.dashboard.set_badge_count_for_external_link(
				d.doctype,
				d.open_count,
				d.count,
				d.docname,
				d, // @dokos: pass full data for summary fields
				d.names,
				d.fieldname
			);
		});
	}

	set_badge_count_for_external_link(
		doctype,
		open_count,
		count,
		docname,
		extra,
		names,
		fieldname
	) {
		// @dokos: Immediately click if only one document; pass extra summary data.
		// @dokos: `names` is only sent when several child tables share the link fieldname
		// (upstream #42377); otherwise the server sends `docname` for the single match.
		this.set_badge_count_for_internal_link(
			doctype,
			open_count,
			count,
			names && names.length ? names : docname ? [docname] : null,
			extra, // @dokos
			fieldname
		);
	}

	set_badge_count_for_internal_link(doctype, open_count, count, names, extra, fieldname) {
		// @dokos: selector updated from .document-link to .connection-card
		let $link = $(this.transactions_area)
			.find('.connection-card[data-doctype="' + doctype + '"]')
			.filter(
				(i, link) => !fieldname || this.get_document_link_fieldname($(link)) === fieldname
			);
		const $a = $link.find(".badge-link");

		this.set_badge_count_common(open_count, count, $link);

		// Clean-up previous attributes
		$link.attr("data-names", "");
		$a.removeAttr("disabled href data-name data-doctype");

		// @dokos: Immediately click if only one document
		if (Array.isArray(names) && names.length == 1) {
			$a.attr({
				href: frappe.utils.get_form_link(doctype, names[0]),
				"data-name": names[0],
				"data-doctype": doctype,
			});
		} else if (Array.isArray(names) && names.length) {
			$link.attr("data-names", names.join(","));
		} else {
			$a.attr("disabled", true);
		}

		// @dokos: update financial summary when available
		if (extra) {
			this.update_connection_summary($link, extra);
		}
	}

	set_badge_count_common(open_count, count, $link) {
		if (count > 0 || open_count > 0) {
			$link.find(".connection-card-stats").removeClass("hidden");
		}

		if (open_count > 0) {
			$link.find(".connection-stat-open").removeClass("hidden");
		}

		$link
			.find(".open-notification")
			.toggleClass("hidden", !open_count && !count)
			.addClass(open_count > 0 ? "orange" : "")
			.html(cint(open_count) > 99 ? "99+" : cint(open_count) || "—");

		$link
			.find(".count")
			.toggleClass("hidden", !count)
			.text(cint(count) > 99 ? "99+" : cint(count) || "—")
			.attr(
				"title",
				count != "?"
					? __("Count of linked documents")
					: __("Accurate count can not be fetched, click here to view all documents")
			);
	}

	// @dokos: display financial summary amounts on connection cards
	update_connection_summary($link, data) {
		const format_val = (value, fieldtype) => {
			return frappe.format(
				value || 0,
				{
					fieldtype: fieldtype || "Float",
					precision: 2,
				},
				{
					only_value: true,
				}
			);
		};

		if (data.total_sum !== undefined) {
			$link
				.find(".summary-total-value")
				.text(format_val(data.total_sum, data.total_sum_fieldtype));
			$link.find(".summary-total").removeClass("hidden");
		}

		if (data.open_sum !== undefined) {
			$link
				.find(".summary-open-value")
				.text(format_val(data.open_sum, data.open_sum_fieldtype));
			$link.find(".summary-open").removeClass("hidden");
			// also reveal the open column when there is a configured open sum
			$link.find(".connection-stat-open").removeClass("hidden");
		}
	}

	update_heatmap(data) {
		if (this.heatmap) {
			this.heatmap.update({ dataPoints: data });
		}
	}

	// heatmap
	render_heatmap() {
		this.heatmap?.destroy();
		this.heatmap = frappe.ui.chart(this.heatmap_area.body.find(".heatmap"), {
			type: "heatmap",
			start: new Date(moment().subtract(1, "year").toDate()),
			count_label: "interactions",
			discreteDomains: 1,
			radius: 3,
			data: {},
		});

		// center the heatmap
		this.heatmap_area.show();
		this.heatmap_area.body.find("svg").css({ margin: "auto" });

		// message
		let heatmap_message = this.heatmap_area.body.find(".heatmap-message");
		if (this.data.heatmap_message) {
			heatmap_message.removeClass("hidden").html(this.data.heatmap_message);
		} else {
			heatmap_message.addClass("hidden");
		}
	}

	add_indicator(label, color) {
		this.show();
		this.stats_area.show();

		// set colspan
		let indicators = this.stats_area_row.find(".indicator-column");
		let n_indicators = indicators.length + 1;
		let colspan;
		if (n_indicators > 4) {
			colspan = 3;
		} else {
			colspan = 12 / n_indicators;
		}

		// reset classes in existing indicators
		if (indicators.length) {
			indicators
				.removeClass()
				.addClass("col-sm-" + colspan)
				.addClass("indicator-column");
		}

		return $(
			'<div class="col-sm-' +
				colspan +
				' indicator-column"><span class="indicator ' +
				color +
				'">' +
				label +
				"</span></div>"
		).appendTo(this.stats_area_row);
	}

	// graphs
	setup_graph() {
		let me = this;
		let method = this.data.graph_method;
		let args = {
			doctype: this.frm.doctype,
			docname: this.frm.doc.name,
		};
		$.extend(args, this.data.graph_method_args);

		frappe.call({
			type: "GET",
			method: method,
			args: args,

			callback: function (r) {
				if (r.message) {
					me.render_graph(r.message);
					me.show();
				} else {
					me.hide();
				}
			},
		});
	}

	render_graph(args) {
		// @dokos(function)
		if (!Object.keys(args).length) {
			return;
		}

		this.chart_area.show();
		this.chart_area.body.empty();
		args = Object.assign(
			{
				type: args.type || "line",
				colors: args.colors || ["green"],
				truncateLegends: 1,
				axisOptions: {
					shortenYAxisNumbers: 1,
					numberFormatter: frappe.utils.format_chart_axis_number,
				},
				tooltipOptions: {},
			},
			args
		);
		this.show();

		this.chart?.destroy();
		// The body, so collapsing the section hides the chart. frappe-charts empties its target, so
		// a classic chart keeps drawing over the whole section as before.
		const target = frappe.ui.chart.is_classic(args)
			? this.chart_area.wrapper
			: this.chart_area.body;
		this.chart = frappe.ui.chart(target, args);
	}

	show() {
		this.toggle_visibility(true);
	}

	hide() {
		this.toggle_visibility(false);
	}

	toggle_visibility(show) {
		this.parent.toggleClass("visible-section", show);
		this.parent.toggleClass("empty-section", !show);
	}

	// TODO: Review! code related to headline should be the part of layout/form
	set_headline(html, color, permanent = false) {
		return this.frm.layout.show_message(html, color, permanent);
	}

	clear_headline() {
		this.frm.layout.show_message();
	}

	add_comment(text, alert_class, permanent) {
		this.set_headline_alert(text, alert_class, permanent);
		if (!permanent) {
			setTimeout(() => {
				this.clear_headline();
			}, 10000);
		}
	}

	clear_comment() {
		this.clear_headline();
	}

	set_headline_alert(text, color, permanent = false) {
		if (text) {
			return this.set_headline(`<div>${text}</div>`, color, permanent);
		} else {
			this.clear_headline();
		}
	}
};
