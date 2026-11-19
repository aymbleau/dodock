// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

// @dokos
export function pageBounds(start, pageSize, total) {
	const lastStart = total ? Math.floor((total - 1) / pageSize) * pageSize : 0;
	const current = Math.min(Math.max(start, 0), lastStart);
	return {
		start: current,
		first: total ? current + 1 : 0,
		last: Math.min(current + pageSize, total),
		hasPrevious: current > 0,
		hasNext: current + pageSize < total,
	};
}
