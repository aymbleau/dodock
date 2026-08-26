### List of Hooks

#### Application Name and Details

1. `app_name` - slugified name e.g. "frappe"
1. `app_title` - full title name e.g. "Frappe"
1. `app_publisher`
1. `app_description`
1. `app_version`

#### Install

1. `before_install` - method
1. `after_install` - method


#### Javascript / CSS Builds

1. `app_include_js` - include in "app"
1. `app_include_css` - assets/frappe/css/splash.css

1. `web_include_js` - assets/js/frappe-web.min.js
1. `web_include_css` - assets/css/frappe-web.css

#### Desktop

1. `get_desktop_icons` - method to get list of desktop icons
1. `awesomebar_search` - method(txt) returning extra Awesome Bar results (`label`, `description`, `route`, `index`). `route` may be a desk route list, an in-app path (`/desk/...`), or an `http(s)://` URL.

#### Notifications

1. `notification_config` - method to get notification configuration

#### Permissions

1. `permission_query_conditions:[doctype]` - method to return additional query conditions at time of report / list etc.
1. `has_permission:[doctype]` - method to call permissions to check at individual level

<!-- @dokos -->

#### Mailing lists

1. `email_group_candidate_refiners` - list of dotted paths to functions adjusting resolver candidates. Each function receives `(candidates, context)` where `context` holds `email_group` and `references`, and returns the updated candidate list (or `None` to keep it unchanged).
1. `email_group_contact_discovery` - dict mapping a DocType to a dotted path. The function receives `(doctype, name)` and returns a list of Contact names. It takes precedence over the standard Dynamic Link and configured-field discovery.
