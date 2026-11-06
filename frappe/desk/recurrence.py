from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

from dateutil.rrule import rrulestr

import frappe
from frappe.model import data_fieldtypes
from frappe.utils.data import get_datetime

if TYPE_CHECKING:
	from frappe.desk.doctype.event.event import Event
	from frappe.desk.doctype.recurrence_group.recurrence_group import RecurrenceGroup
	from frappe.model.document import Document


#: Format of a recurrence instance id, as produced by ``RecurrenceEngine._generate_event``.
INSTANCE_ID_FORMAT = "%Y%m%d%H%M%S"


def parse_excluded_occurrences(value: str | None) -> frozenset[str]:
	"""Parse a stored ``excluded_occurrences`` value into a set of instance ids."""
	if not value:
		return frozenset()

	return frozenset(line.strip() for line in value.splitlines() if line.strip())


def format_excluded_occurrences(instance_ids) -> str:
	"""Serialize instance ids back into the stored newline-separated form."""
	return "\n".join(sorted(set(instance_ids)))


def add_excluded_occurrence(value: str | None, instance_id: str) -> str:
	"""Return ``value`` with ``instance_id`` added. Idempotent."""
	return format_excluded_occurrences({*parse_excluded_occurrences(value), instance_id})


def to_instance_id(value) -> str:
	"""Format a datetime as a recurrence instance id."""
	return get_datetime(value).strftime(INSTANCE_ID_FORMAT)  # type: ignore


def find_occurrence_id(
	event: dict,
	target,
	starts_on_field: str,
	ends_on_field: str,
	rrule_field: str,
	tolerance: timedelta = timedelta(hours=2),
) -> str | None:
	"""Return the instance id of the generated occurrence closest to ``target``.

	The engine walks the rule in naive local wall-clock while Google keeps wall-clock in
	the *series* timezone, so a raw conversion can land minutes or an hour off across a DST
	boundary. Snapping to the engine's own grid makes the id match by construction.
	Returns ``None`` when nothing lands within ``tolerance``.
	"""
	target_dt = get_datetime(target)
	if not target_dt:
		return None

	# `rrulestr` needs a real datetime for dtstart; a document read gives strings.
	event = {
		**event,
		starts_on_field: get_datetime(event.get(starts_on_field)),
		ends_on_field: get_datetime(event.get(ends_on_field)),
	}

	engine = RecurrenceEngine(
		target_dt - timedelta(days=2),
		target_dt + timedelta(days=2),
		starts_on_field,
		ends_on_field,
		rrule_field,
	)

	def distance(instance):
		return abs(get_datetime(instance[starts_on_field]) - target_dt)  # type: ignore

	closest = min(engine.generate_for_event(event), key=distance, default=None)
	if closest is not None and distance(closest) <= tolerance:
		return closest.get("instanceId")

	return None


def generate_recurrence_instances(
	event: dict,
	start: str | datetime,
	end: str | datetime,
	starts_on_field: str,
	ends_on_field: str,
	rrule_field: str,
	excluded_field: str | None = None,
):
	"""Receive a single event-like document and generates recurrence instances to display them. Instances that overlap the period will be returned.

	Args:
			event (dict): _description_
			start (str | datetime): Start of the period in which to generate the instances
			end (str | datetime): End of the period
			starts_on_field (str)
			ends_on_field (str)
			rrule_field (str)
			excluded_field (str | None): Optional field holding newline-separated instance ids
					(``%Y%m%d%H%M%S``) to skip, e.g. occurrences cancelled in Google Calendar.

	Yields:
			dict: The generated instances
	"""

	if not rrule_field:
		return

	try:
		gen = RecurrenceEngine(start, end, starts_on_field, ends_on_field, rrule_field, excluded_field)

		n_results = 0
		for instance in gen.generate_for_event(event):
			yield instance

			n_results += 1
			if n_results > 365:
				break
	except Exception:
		if frappe.conf.developer_mode:
			raise
		frappe.log_error()


class RecurrenceEngine:
	@dataclass
	class _FieldMap:
		start: str
		end: str
		rrule: str
		excluded: str | None = None

	DELETED = object()

	def __init__(
		self,
		start: str | datetime,
		end: str | datetime,
		starts_on_field: str,
		ends_on_field: str,
		rrule_field: str,
		excluded_field: str | None = None,
	) -> None:
		self.field_map = RecurrenceEngine._FieldMap(
			starts_on_field, ends_on_field, rrule_field, excluded_field
		)
		self._excluded: frozenset[str] = frozenset()

		period_start = get_datetime(start)
		assert period_start
		self.period_start = period_start

		period_end = get_datetime(end)
		assert period_end
		self.period_end = period_end

	def generate_for_event(self, event: dict):
		if not self.field_map.rrule or not event.get(self.field_map.rrule):
			return [event]

		self._excluded = (
			parse_excluded_occurrences(event.get(self.field_map.excluded))
			if self.field_map.excluded
			else frozenset()
		)

		event_start = get_datetime(event.get(self.field_map.start))
		event_end = get_datetime(event.get(self.field_map.end) or event.get(self.field_map.start))
		assert event_start
		assert event_end
		event_duration = event_end - event_start

		for r_start, r_end in self._iterate_rrule(
			event.get(self.field_map.rrule),  # type: ignore
			event.get(self.field_map.start),  # type: ignore
			event_duration,
		):
			instance = self._generate_event(event, r_start, r_end)
			if instance is not RecurrenceEngine.DELETED:
				yield instance

	def _iterate_rrule(self, rrule: str, dtstart: datetime, event_duration: timedelta):
		rrule_r = rrulestr(
			rrule,
			dtstart=dtstart,
			ignoretz=True,
			cache=False,
		)

		started = False
		for r_start in rrule_r:
			r_end = r_start + event_duration

			if r_start > self.period_end:
				break  # After the end of the range
			elif not started and r_end < self.period_start:
				continue  # Before the start of the range
			started = True

			yield r_start, r_end

	def _generate_event(
		self,
		base_event: dict,
		r_start: datetime,
		r_end: datetime,
	):
		ev = frappe._dict(base_event)  # Copy

		new_start: datetime = get_datetime(ev.get(self.field_map.start))  # type: ignore
		new_end: datetime = get_datetime(ev.get(self.field_map.end)) or new_start

		new_start = new_start.replace(year=r_start.year, month=r_start.month, day=r_start.day)
		new_end = new_end.replace(year=r_end.year, month=r_end.month, day=r_end.day)

		ev[self.field_map.start] = new_start
		ev[self.field_map.end] = new_end
		ev["instanceId"] = r_start.strftime("%Y%m%d%H%M%S")
		ev["groupId"] = base_event.get("name")

		if ev["instanceId"] in self._excluded:
			return RecurrenceEngine.DELETED

		return ev


@dataclass(frozen=True)
class RecurrenceFieldMap:
	start: str
	end: str
	rrule: str
	recurrence_group: str
	repeat_this_event: str

	def get_fields(self):
		return [self.start, self.end, self.rrule, self.recurrence_group, self.repeat_this_event]


DEFAULT_RECURRENCE_FIELD_MAP = RecurrenceFieldMap(
	start="starts_on",
	end="ends_on",
	rrule="rrule",
	recurrence_group="rrule_group",
	repeat_this_event="repeat_this_event",
)


def materialize_recurrence_in_document(
	doc: "Document",
	field_map: RecurrenceFieldMap = DEFAULT_RECURRENCE_FIELD_MAP,
):
	update_mode: Literal["one", "all", "next", ""] = doc.get("_recurrence_action") or ""  # type: ignore

	if update_mode not in ("one", "all", "next", "", None, False):
		frappe.throw("Update mode must be a value in: 'one', 'all', 'next', or empty.")

	if not update_mode:
		update_mode = "one"  # Updating outside of the form UI

	the_rrule: str | None = doc.get(field_map.rrule)  # type: ignore
	the_rgroup: str | None = doc.get(field_map.recurrence_group)  # type: ignore

	if the_rrule and update_mode == "one":
		update_mode = "next"

	if update_mode == "one":
		return -6  # Nothing special to do

	if doc.flags.is_recurrence_generated or not doc.name:
		return -7  # Avoid recursion when instantiating copies

	the_start = get_datetime(doc.get(field_map.start)) if doc.get(field_map.start) else None
	the_end = get_datetime(doc.get(field_map.end)) if doc.get(field_map.end) else None
	if not the_start or not the_end:
		return -3  # Both start and end are required

	if doc.is_new():
		# Don't allow new documents to have a Recurrence Group
		the_rgroup = ""

	if (
		the_rgroup
		and not the_rrule
		and (doc.has_value_changed("starts_on") or doc.has_value_changed("ends_on"))
	):
		the_rrule = frappe.db.get_value("Recurrence Group", the_rgroup, "rrule")  # type: ignore

	has_changed_rrule = bool(the_rrule and the_rgroup)

	# if the_rgroup:
	# 	return -1  # Already materialized

	def get_update_filters():
		if not the_rgroup or update_mode not in ("all", "next"):
			frappe.throw("invalid state")
		f = [
			["name", "!=", doc.name],
			["rrule_group", "=", the_rgroup],
		]
		if update_mode == "next":
			f.append(["starts_on", ">", the_start])
		return f

	if the_rgroup:
		if update_mode == "all" or update_mode == "next":
			if has_changed_rrule:
				# When changing the RRULE, remove all instances that the user has access to
				for name in frappe.get_all(doc.doctype, filters=get_update_filters(), pluck="name"):
					d = frappe.get_doc(doc.doctype, name)
					if d.has_permission("delete"):
						d.delete()
			else:
				updates = {}
				for df in doc.meta.fields:
					if df.fieldtype in data_fieldtypes:
						if df.no_copy or df.unique:
							continue
						if not doc.has_value_changed(df.fieldname):
							continue
						updates[df.fieldname] = doc.get(df.fieldname)
				for fieldname in field_map.get_fields():
					updates.pop(fieldname, None)
				for name in frappe.get_all(doc.doctype, filters=get_update_filters(), pluck="name"):
					d = frappe.get_doc(doc.doctype, name)
					if not d.has_permission("create"):
						continue
					d.update(updates)
					d.save()

	# Retrieve the existing Recurrence Group or create a new one
	rgroup: "RecurrenceGroup"
	if the_rgroup:
		rgroup = frappe.get_doc("Recurrence Group", the_rgroup)  # type: ignore
	else:
		rgroup = frappe.new_doc("Recurrence Group")  # type: ignore

	if the_rrule:
		# Register the RRULE initial definition / change
		rgroup.rrule = the_rrule  # type: ignore
	rgroup.save(ignore_permissions=True)
	assert rgroup.name

	if the_rrule and "UNTIL=" not in the_rrule and "COUNT=" not in the_rrule:
		return

	# Disable RRULE
	doc.db_set(
		{
			field_map.rrule: "",
			field_map.recurrence_group: rgroup.name,
			field_map.repeat_this_event: False,
		},
		update_modified=False,
		notify=True,
	)

	if the_rrule == "FREQ=DAILY;INTERVAL=1;COUNT=1":
		if the_rgroup:
			# Clear the Link to avoid integrity error
			doc.db_set(field_map.recurrence_group, "", update_modified=False)
			deleted = _delete_recurrence_group(the_rgroup)
			if not deleted:
				# Revert the change if the recurrence group is used elsewhere
				doc.db_set(field_map.recurrence_group, the_rgroup, update_modified=False)
		return

	if not the_rrule:
		return -2  # Nothing to materialize

	# Collect ALL the existing instances, to avoid generating them again
	existing_instances: dict[str, str] = {}
	if has_changed_rrule:
		for vals in frappe.get_all(
			doc.doctype,
			filters=[
				# ["name", "!=", doc.name],
				["rrule_group", "=", the_rgroup],
			],
			fields=["name", "starts_on"],
		):
			instance_id = get_datetime(vals.starts_on).strftime("%Y%m%d%H%M%S")
			existing_instances[instance_id] = vals.name

	gen = RecurrenceEngine(datetime.min, datetime.max, "start", "end", "rrule")
	evt = {
		"start": the_start,
		"end": the_end,
		"rrule": the_rrule,
	}
	for it in gen.generate_for_event(evt):
		it_start, it_end = it["start"], it["end"]
		if it_start == the_start and it_end == the_end:
			continue

		instance_id = it.get("instanceId")
		if instance_id and instance_id in existing_instances:
			continue  # Skip, it will be updated if needed
		else:
			copy = frappe.copy_doc(doc, ignore_no_copy=False)

		# new_name = str(doc.name).rsplit("-", maxsplit=1)[0]
		# new_name = f"{new_name[:100]}-{instance_id or frappe.generate_hash(length=8)}"
		# if frappe.db.exists(doc.doctype, new_name):
		# 	new_name += "-" + frappe.generate_hash(length=8)
		# copy.set_new_name(set_name=new_name)
		copy.set(field_map.start, it_start)
		copy.set(field_map.end, it_end)
		copy.set(field_map.rrule, "")
		copy.set(field_map.recurrence_group, rgroup.name)
		copy.set(field_map.repeat_this_event, False)
		copy.flags.is_recurrence_generated = True
		try:
			copy.insert()
		except frappe.DuplicateEntryError:
			frappe.clear_last_message()
			new_name = f"{(copy.name or '')[:130]}-{frappe.generate_hash(length=8)}"
			copy.insert(set_name=new_name)


def event_on_update(doc: "Event", method="", *args, **kwargs):
	field_map = RecurrenceFieldMap("starts_on", "ends_on", "rrule", "rrule_group", "repeat_this_event")

	if method == "on_trash":
		the_rgroup: str | None = doc.get(field_map.recurrence_group)  # type: ignore
		doc.db_set(field_map.recurrence_group, "", update_modified=False)
		if the_rgroup:
			_delete_recurrence_group(the_rgroup)
		return

	if doc.get("sync_with_google_calendar") and doc.get("google_calendar"):
		# @dokos: Google Calendar owns the recurrence of a synced event. Splitting it here
		# clears the master's RRULE and pushes every generated occurrence to Google as a new
		# event, so each pull of an updated series added one more copy of every occurrence.
		return

	materialize_recurrence_in_document(doc, field_map)


def _delete_recurrence_group(the_rgroup: str):
	try:
		rgroup = frappe.get_doc("Recurrence Group", the_rgroup)
		rgroup.delete(ignore_permissions=True)
		return True
	except frappe.LinkExistsError:
		frappe.clear_last_message()
		return False
	except frappe.DoesNotExistError:
		frappe.clear_last_message()
		return True
