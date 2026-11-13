import "./controls.bundle.js";
import "./frappe/model/create_new.js";
import "./dialog.bundle.js";
import "./lib/moment.js";
import "./frappe/ui/keyboard.js";
import "./frappe/utils/datetime.js";
import "./frappe/web_form/webform_script.js";
import "./bootstrap-4-web.bundle.js";
import "./frappe/request.js";

// @dokos: web-form uploads and table controls need the globals normally provided by the desk bundle.
window.SetVueGlobals = (app) => {
	app.config.globalProperties.__ = window.__;
	app.config.globalProperties.frappe = window.frappe;
};

import Sortable from "sortablejs";

window.Sortable = Sortable;
