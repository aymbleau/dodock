// @dokos
export function sourceSyncMessage(source, translate) {
	if (source.status === "Succeeded" && Number.isInteger(source.origins_removed)) {
		const message = source.origins_removed === 1
			? "Disabled source: {0} origin removed."
			: "Disabled source: {0} origins removed.";
		return translate(message, [source.origins_removed]);
	}
	if (source.summary) return source.summary;
	if (source.error && !source.error.includes("Traceback (most recent call last)")) return source.error;
	if (source.status === "Succeeded") return translate("Synchronization completed.");
	return translate("Synchronization failed. See the error log for technical details.");
}

// @dokos
export function syncLogMessage(log, details, translate) {
	if (details.configuration_error) return details.configuration_error;
	if (log.status === "Cancelled") return translate("Synchronization was cancelled.");
	if (log.status === "Interrupted") {
		if (log.error_details && !log.error_details.includes("Traceback (most recent call last)")) {
			return log.error_details;
		}
		return translate("Synchronization was interrupted before it completed.");
	}
	if (log.error_details) return translate("Synchronization failed. See the error log for technical details.");
	return "";
}
