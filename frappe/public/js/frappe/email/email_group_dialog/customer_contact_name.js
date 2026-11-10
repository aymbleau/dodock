// @dokos
export default function customer_contact_name(customer) {
	const first_name = (customer?.first_name || "").trim();
	const last_name = (customer?.last_name || "").trim();
	if (first_name || last_name) return { first_name, last_name };
	if (customer?.customer_type !== "Individual") return { first_name: "", last_name: "" };

	const names = (customer.customer_name || "").trim().split(/\s+/).filter(Boolean);
	if (names.length < 2) return { first_name: names[0] || "", last_name: "" };
	return { first_name: names.slice(0, -1).join(" "), last_name: names[names.length - 1] };
}
