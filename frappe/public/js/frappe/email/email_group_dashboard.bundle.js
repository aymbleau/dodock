import { createApp, reactive } from "vue";
import MemberDashboard from "./email_group_dashboard/MemberDashboard.vue";
import SyncDashboard from "./email_group_dashboard/SyncDashboard.vue";
import SourcesTable from "./email_group_dashboard/SourcesTable.vue";
import { setupEmailGroupDashboard } from "./email_group_dashboard/dashboard.js";
// @dokos
import { formatFilterSnapshot } from "./email_group_dashboard/filter_format.mjs";

frappe.provide("frappe.email_group_dashboard");

// @dokos
frappe.email_group_dashboard.formatFilterSnapshot = formatFilterSnapshot;

frappe.email_group_dashboard.mount = (container, props) => {
	const app = createApp(MemberDashboard, props);
	app.config.globalProperties.__ = window.__;
	app.config.globalProperties.frappe = window.frappe;
	app.mount(container);
	return app;
};

// @dokos
frappe.email_group_dashboard.mountSync = (container, actions, canWrite) => {
	const state = reactive({
		active: false,
		starting: false,
		activity: "",
		canWrite,
		failures: "",
		loading: true,
		error: "",
		sources: [],
		runs: [],
	});
	const app = createApp(SyncDashboard, {
		state,
		onRefresh: actions.refresh,
		onRun: actions.run,
		onViewLog: actions.viewLog,
		onRetryLog: actions.retryLog,
		onCancelLog: actions.cancelLog,
	});
	app.config.globalProperties.__ = window.__;
	app.config.globalProperties.frappe = window.frappe;
	app.mount(container);
	return { app, state };
};

// @dokos
frappe.email_group_dashboard.mountSources = (container, props) => {
	const app = createApp(SourcesTable, props);
	app.config.globalProperties.__ = window.__;
	app.config.globalProperties.frappe = window.frappe;
	app.mount(container);
	return app;
};

frappe.email_group_dashboard.setup = setupEmailGroupDashboard;
