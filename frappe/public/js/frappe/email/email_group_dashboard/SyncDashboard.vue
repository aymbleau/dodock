<template>
	<div class="email-group-dashboard__sync">
		<!-- Synchronization controls and current status -->
		<div class="email-group-dashboard__sync-tools">
			<button
				type="button"
				class="es-button"
				data-variant="solid"
				:disabled="state.active || state.starting || !state.canWrite"
				@click="emit('run')"
			>
				<span v-html="runIcon"></span>
				{{ __("Synchronize Now") }}
			</button>
			<button type="button" class="es-button" data-variant="outline" @click="emit('refresh')">
				<span v-html="refreshIcon"></span>
				{{ __("Refresh") }}
			</button>
			<span class="text-muted" role="status">{{ state.activity }}</span>
		</div>
		<div class="text-muted">{{ state.failures }}</div>

		<!-- Configured sources and their latest synchronization result -->
		<div class="email-group-dashboard__table-wrap">
			<table class="table email-group-dashboard__table">
				<thead>
					<tr>
						<th>{{ __("Source") }}</th>
						<th>{{ __("Status") }}</th>
						<th>{{ __("Last Run") }}</th>
						<th>{{ __("Summary / Error") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-if="!state.sources.length">
						<td colspan="4" class="text-muted text-center">
							{{ __("No synchronization sources") }}
						</td>
					</tr>
					<tr v-for="source in state.sources" :key="source.name">
						<td>{{ __(source.source_doctype) }}</td>
						<td>{{ __(source.last_sync_status || "Never Synced") }}</td>
						<td>{{ formatDateTime(source.last_sync_at) }}</td>
						<td>{{ [source.last_sync_summary, readableError(source.last_sync_error)].filter(Boolean).join(" · ") || "—" }}</td>
					</tr>
				</tbody>
			</table>
		</div>

		<!-- Recent synchronization runs and their available actions -->
		<h4>{{ __("Recent Synchronizations") }}</h4>
		<div class="email-group-dashboard__table-wrap">
			<table class="table email-group-dashboard__table">
				<thead>
					<tr>
						<th>{{ __("Date") }}</th>
						<th>{{ __("Trigger") }}</th>
						<th>{{ __("Status") }}</th>
						<th>{{ __("Entries") }}</th>
						<th>{{ __("Exits") }}</th>
						<th>{{ __("Exclusions") }}</th>
						<th>{{ __("Errors") }}</th>
						<th>{{ __("Actions") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-if="state.loading">
						<td colspan="8" class="text-muted text-center">{{ __("Loading…") }}</td>
					</tr>
					<tr v-else-if="state.error">
						<td colspan="8" class="text-danger text-center">{{ state.error }}</td>
					</tr>
					<tr v-else-if="!state.runs.length">
						<td colspan="8" class="text-muted text-center">
							{{ __("No synchronization runs yet") }}
						</td>
					</tr>
					<template v-else>
						<tr v-for="run in state.runs" :key="run.name">
							<td>{{ formatDateTime(run.started_at) }}</td>
							<td>{{ __(run.trigger) }}</td>
							<td>{{ __(run.status) }}</td>
							<td>{{ run.entries || 0 }}</td>
							<td>{{ run.exits || 0 }}</td>
							<td>{{ run.exclusions || 0 }}</td>
							<td>{{ run.errors || 0 }}</td>
							<td>
								<button type="button" class="es-button" data-variant="ghost" data-size="sm" @click="emit('view-log', run.name)">
									{{ __("View Log", null, "Email Group") }}
								</button>
								<button
									v-if="state.canWrite && ['Failed', 'Interrupted', 'Cancelled'].includes(run.status)"
									type="button"
									class="es-button"
									data-variant="ghost"
									data-size="sm"
									@click="emit('retry-log', run.name)"
								>
									{{ __("Retry") }}
								</button>
								<button
									v-if="run.can_cancel"
									type="button"
									class="es-button"
									data-variant="ghost"
									data-size="sm"
									@click="emit('cancel-log', run.name)"
								>
									{{ __("Cancel") }}
								</button>
							</td>
						</tr>
					</template>
				</tbody>
			</table>
		</div>
	</div>
</template>

<script setup>
defineProps({ state: { type: Object, required: true } });
const emit = defineEmits(["refresh", "run", "view-log", "retry-log", "cancel-log"]);
const formatDateTime = (value) => value ? window.frappe.datetime.str_to_user(value) : window.__("—");
const readableError = (value) => value?.includes("Traceback (most recent call last)")
	? window.__("Synchronization failed. See the error log for technical details.")
	: value;
const runIcon = window.frappe.utils.icon("refresh-cw");
const refreshIcon = window.frappe.utils.icon("rotate-cw");
</script>
