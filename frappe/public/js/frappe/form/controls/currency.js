frappe.ui.form.ControlCurrency = class ControlCurrency extends frappe.ui.form.ControlFloat {
	get_precision() {
		// always round based on field precision or currency's precision
		// this method is also called in this.parse()
		if (typeof this.df.precision == "number" || this.df.precision) {
			return this.df.precision;
		}

		// @dokos: a Currency Precision of 0 is honoured, and an unset one falls back to
		// Float Precision before the number format, like frappe.utils.data.fmt_money.
		// Resolved on every call (never cached in df) so a currency change applies.
		const sysdefaults = frappe.boot?.sysdefaults || {};
		for (const precision of [sysdefaults.currency_precision, sysdefaults.float_precision]) {
			if (precision !== null && precision !== undefined && precision !== "") {
				return cint(precision); // @dokos
			}
		}
		return get_number_format_info(this.get_number_format()).precision;
	}

	get_number_format() {
		const currency = frappe.meta.get_field_currency(this.df, this.get_doc());
		return get_number_format(currency);
	}
};
