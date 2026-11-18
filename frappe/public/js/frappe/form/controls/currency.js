frappe.ui.form.ControlCurrency = class ControlCurrency extends frappe.ui.form.ControlFloat {
	get_precision() {
		// always round based on field precision or currency's precision
		// this method is also called in this.parse()
		if (typeof this.df.precision == "number" || this.df.precision) {
			return this.df.precision;
		}

		// @dokos: an explicit Currency Precision of 0 wins, and an unset one falls back to
		// Float Precision before the currency's number format (origin 1028915550e). Upstream's
		// `currency_precision || number format` drops both. Not cached on this.df (upstream #43809).
		const sysdefaults = (frappe.boot && frappe.boot.sysdefaults) || {};
		for (const precision of [sysdefaults.currency_precision, sysdefaults.float_precision]) {
			if (precision !== null && precision !== undefined && precision !== "") {
				return cint(precision);
			}
		}

		return get_number_format_info(this.get_number_format()).precision;
	}

	get_number_format() {
		const currency = frappe.meta.get_field_currency(this.df, this.get_doc());
		return get_number_format(currency);
	}
};
