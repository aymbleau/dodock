// @dokos
export function build_copy_address_preview(emails, separator, translate) {
	const preview = emails.slice(0, 8).join(`${separator} `);
	const remainder = emails.length - 8;
	return `${preview}${remainder > 0 ? `${separator} … ${translate("and {0} others", [remainder])}` : ""}` ||
		translate("No eligible addresses");
}

// @dokos
export function build_copy_address_csv(emails, translate) {
	return [[translate("Email")], ...emails.map((email) => [email])];
}
