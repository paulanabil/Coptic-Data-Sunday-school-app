import frappe
from frappe import _
from frappe.utils import add_days, getdate

from coptic_sunday_school.permissions import SCOPE_DOCTYPE

WEEKDAY_INDEX = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
CHAIN = ("class", "service", "church", "governorate", "diocese")


def resolve_scope(scope_type, scope_name):
	"""Fill class/service/church/governorate/diocese for any org node, so records can be filtered by level."""
	out = dict.fromkeys(CHAIN)
	if not scope_type or not scope_name:
		return out
	doctype = SCOPE_DOCTYPE[scope_type]
	if not frappe.db.exists(doctype, scope_name):
		frappe.throw(_("{0} {1} does not exist").format(_(scope_type), scope_name))
	if scope_type == "Class":
		out.update(frappe.db.get_value(doctype, scope_name, ["service", "church", "governorate", "diocese"], as_dict=True))
		out["class"] = scope_name
	elif scope_type == "Service":
		out.update(frappe.db.get_value(doctype, scope_name, ["church", "governorate", "diocese"], as_dict=True))
		out["service"] = scope_name
	elif scope_type == "Church":
		out.update(frappe.db.get_value(doctype, scope_name, ["governorate", "diocese"], as_dict=True))
		out["church"] = scope_name
	elif scope_type == "Governorate":
		out["diocese"] = frappe.db.get_value(doctype, scope_name, "diocese")
		out["governorate"] = scope_name
	else:
		out["diocese"] = scope_name
	return out


def settings():
	return frappe.get_cached_doc("Sunday School Settings")


def week_start(date=None):
	date = getdate(date)
	start = WEEKDAY_INDEX[settings().week_start_day or "Saturday"]
	return add_days(date, -((date.weekday() - start) % 7))


def period_start(when, klass=None):
	"""The follow-up period a moment falls in, by the day it began. A new period begins as each meeting of the
	class's service ends (its Meeting Days): followed up after Friday's meeting is done until the next one ends.
	A service with no Meeting Days: the week (from the settings' week start day)."""
	from datetime import timedelta

	from frappe.utils import get_datetime

	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import _meeting_days, _span

	moment = get_datetime(when)
	ended = []
	for d in (_meeting_days(klass) if klass else []):
		day = moment.date() - timedelta(days=(moment.weekday() - WEEKDAY_INDEX[d.weekday]) % 7)
		while _span(day, d)[1] > moment:
			day -= timedelta(weeks=1)
		ended.append((_span(day, d)[1], day))
	return max(ended)[1] if ended else week_start(moment)


def active_enrollment(student, class_name):
	return frappe.db.get_value("Student Enrollment", {"student": student, "class": class_name, "status": "Active"}, "name")


def ensure_role(user, role):
	if user and not frappe.db.exists("Has Role", {"parent": user, "role": role, "parenttype": "User"}):
		u = frappe.get_doc("User", user)
		u.flags.ignore_permissions = True
		u.add_roles(role)


def attendance_timeline(child_doctype, field, name):
	"""{unix day: 1} for each submitted meeting in the last year that `name` attended (Present or Late);
	the profile's Connections heatmap."""
	rows = frappe.db.sql(f"""
		select unix_timestamp(m.meeting_date), count(*)
		from `tab{child_doctype}` a join `tabSunday School Meeting` m on m.name = a.parent
		where a.parenttype = 'Sunday School Meeting' and a.`{field}` = %s and a.status in ('Present', 'Late')
			and m.status = 'Submitted' and m.meeting_date > date_sub(curdate(), interval 1 year)
		group by m.meeting_date""", name)
	return dict(rows)


def meeting_activity(child_doctype, field, name, services):
	"""The Activity block: one entry per scheduled meeting day of the last year (the weekdays in his services'
	Meeting Days, up to today), [date, state]: 1 attended (Present or Late), 0 recorded but absent / excused,
	None nothing recorded. Days he has a record for count even when the schedule has since changed."""
	from datetime import timedelta

	from frappe.utils import getdate, today

	rows = frappe.db.sql(f"""
		select m.meeting_date, max(a.status in ('Present', 'Late'))
		from `tab{child_doctype}` a join `tabSunday School Meeting` m on m.name = a.parent
		where a.parenttype = 'Sunday School Meeting' and a.`{field}` = %s and m.status = 'Submitted'
			and m.meeting_date > date_sub(curdate(), interval 1 year)
		group by m.meeting_date""", name)
	state = {getdate(d): int(v or 0) for d, v in rows}
	weekdays = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
	days = {weekdays[r.weekday] for r in frappe.get_all(
		"Service Meeting Day", {"parent": ["in", list(services) or [""]], "parenttype": "Sunday School Service"},
		["weekday"], ignore_permissions=True) if r.weekday in weekdays}
	end = getdate(today())
	day = end - timedelta(days=365)
	out = set(state)
	while day <= end:
		if day.weekday() in days:
			out.add(day)
		day += timedelta(days=1)
	return [[str(d), state.get(d)] for d in sorted(out)]


def attendance_rate(child_doctype, field, name, weeks=12):
	"""(attended, recorded) over the last `weeks` of submitted meetings."""
	row = frappe.db.sql(f"""
		select sum(a.status in ('Present', 'Late')), count(*)
		from `tab{child_doctype}` a join `tabSunday School Meeting` m on m.name = a.parent
		where a.parenttype = 'Sunday School Meeting' and a.`{field}` = %s and m.status = 'Submitted'
			and m.meeting_date > date_sub(curdate(), interval %s week)""", (name, weeks))[0]
	return int(row[0] or 0), int(row[1] or 0)


def write_place_lists(doctype, name, places, now):
	"""Rewrite a profile's read-only Church / Service / Class lists (`places`: (fieldname, child doctype, link)
	triples) to `now` ({fieldname: [values]}), without saving the profile. Unchanged lists are left alone."""
	for fn, dt, link in places:
		have = frappe.get_all(dt, {"parent": name, "parenttype": doctype, "parentfield": fn}, pluck=link, order_by="idx asc")
		if have == now[fn]:
			continue
		frappe.db.delete(dt, {"parent": name, "parenttype": doctype, "parentfield": fn})
		for i, value in enumerate(now[fn], 1):
			frappe.get_doc({"doctype": dt, "parent": name, "parenttype": doctype, "parentfield": fn, "idx": i,
							link: value}).db_insert()


def places_from(rows, places):
	"""{fieldname: [distinct values in order]} from rows that have church / service / class."""
	out = {fn: [] for fn, _dt, _link in places}
	for r in rows:
		for fn, _dt, link in places:
			if r.get(link) and r.get(link) not in out[fn]:
				out[fn].append(r.get(link))
	return out
