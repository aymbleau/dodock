// @dokos
export function formatFilterSnapshot(snapshot, defaultDoctype, translate, getField, options = {}) {
	const operators = {
		"=": "is equal to",
		"!=": "is not equal to",
		">": "is greater than",
		"<": "is less than",
		">=": "is greater than or equal to",
		"<=": "is less than or equal to",
		in: "is in",
		"not in": "is not in",
		like: "matches",
		"not like": "does not match",
		between: "is between",
		is: "is",
	};

	// @dokos
	try {
		const filters = typeof snapshot === "string" ? JSON.parse(snapshot) : snapshot;
		let conditions;
		if (Array.isArray(filters)) {
			conditions = filters.map((item) => {
				if (!Array.isArray(item) || ![3, 4].includes(item.length)) throw new Error();
				return item.length === 4 ? item : [defaultDoctype, ...item];
			});
		} else if (filters && typeof filters === "object") {
			conditions = Object.entries(filters).map(([field, criterion]) => {
				if (Array.isArray(criterion) && criterion.length !== 2) throw new Error();
				return [defaultDoctype, field, ...(Array.isArray(criterion) ? criterion : ["=", criterion])];
			});
		} else {
			throw new Error();
		}
		return conditions.map(([doctype, field, operator, value]) => {
			if (typeof field !== "string" || typeof operator !== "string") throw new Error();
			const definition = getField(doctype, field);
			if (options.humanizeLike && typeof value === "string" && !value.includes("_")) {
				const pattern = value.match(/^%([^%]+)%$/);
				if (pattern && ["like", "not like"].includes(operator.toLowerCase())) {
					operator = operator.toLowerCase() === "like" ? "contains" : "does not contain";
					value = pattern[1];
				}
			}
			const formatValue = (item) => {
				if (item === null) return translate("Empty");
				if (typeof item === "object") return JSON.stringify(item);
				const text = String(item);
				return definition?.fieldtype === "Select" ? translate(text) : text;
			};
			return [
				doctype && !options.omitDoctype ? translate(doctype) : "",
				translate(definition?.label || field),
				operators[operator.toLowerCase()]
					? translate(operators[operator.toLowerCase()])
					: options.humanizeLike && ["contains", "does not contain"].includes(operator)
						? translate(operator)
						: operator,
				Array.isArray(value) ? value.map(formatValue).join(", ") : formatValue(value),
			].filter(Boolean).join(options.separator ?? " · ");
		});
	} catch {
		return null;
	}
}
