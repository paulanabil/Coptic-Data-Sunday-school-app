"""Past attendance from a church's sheet (asked for on 2026-11-10): a class's Numbers/Excel sheet with a column per
meeting date and a cell per student: a time ("15:24") = he came at that time (Present, with that arrival time),
"X" = Absent, empty = nothing recorded for him that day (not in the class yet). Dates after `until` are left alone.

Not a web method: run by hand on the server, first as a dry run (nothing written, reports who could not be matched):

	run(class_name, dates, rows, dry_run=True)

`dates` = ["2026-09-25", ...] and `rows` = [[student name, cell, cell, ...], ...] (one cell per date).
Students are matched inside the class by their name (Arabic-normalised, then the nearest unique name). A meeting
that already exists for that class, date and time is left as it is. The meetings are submitted, so attendance
points are given for them as for any other meeting; the lesson-leader rotation is not touched."""

import re
from difflib import SequenceMatcher

import frappe
from frappe.utils import getdate, today

from coptic_sunday_school.arabic import normalize

START = "15:15:00"


def _key(text):
	return " ".join(normalize(str(text or "")).split()).casefold()


def _match(name, people):
	"""people: {key: student}. The same name, else the one clearly nearest name (≥ 0.88, and 0.04 ahead of the next)."""
	k = _key(name)
	if k in people:
		return people[k]
	scored = sorted(((SequenceMatcher(None, k, other).ratio(), other) for other in people), reverse=True)
	if scored and scored[0][0] >= 0.88 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.04):
		return people[scored[0][1]]
	return None


def _cell(value):
	"""("Present", "15:24:00") / ("Absent", None) / None for an empty cell; raises on anything else."""
	text = str(value or "").strip()
	if not text or text.lower() == "none":
		return None
	if text.upper() == "X":
		return "Absent", None
	m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", text)
	if not m:
		raise ValueError(f"unknown cell {text!r}")
	return "Present", f"{int(m[1]):02d}:{m[2]}:00"


def run(class_name, dates, rows, dry_run=True, until=None):
	from coptic_sunday_school.attendance.doctype.sunday_school_meeting import sunday_school_meeting as meeting_module

	frappe.set_user("Administrator")
	until = getdate(until or today())
	enrolled = frappe.get_all("Student Enrollment", {"class": class_name, "status": "Active"}, ["student", "student_name"],
							  ignore_permissions=True)
	people = {_key(e.student_name): e for e in enrolled}
	report = {"class": class_name, "unmatched": [], "meetings": [], "skipped_existing": [], "future_dates": []}
	matched = {}
	for row in rows:
		e = _match(row[0], people)
		if e:
			matched[row[0]] = e
		else:
			report["unmatched"].append(row[0])
	plan = []
	for i, date in enumerate(dates):
		if getdate(date) > until:
			report["future_dates"].append(date)
			continue
		marks = []
		for row in rows:
			cell = _cell(row[1 + i])
			if cell and row[0] in matched:
				marks.append((matched[row[0]], *cell))
		if not marks:
			continue
		if frappe.db.exists("Sunday School Meeting", {"class": class_name, "meeting_date": date, "start_time": START}):
			report["skipped_existing"].append(date)
			continue
		plan.append((date, marks))
		report["meetings"].append({"date": date, "present": sum(1 for m in marks if m[1] == "Present"),
								   "absent": sum(1 for m in marks if m[1] == "Absent")})
	if dry_run:
		return report
	real_leader = meeting_module.next_lesson_leader
	meeting_module.next_lesson_leader = lambda klass: None  # the rotation is not advanced by past meetings
	frappe.flags.in_import = True
	try:
		for date, marks in plan:
			frappe.get_doc({
				"doctype": "Sunday School Meeting", "class": class_name, "meeting_date": date, "start_time": START,
				"meeting_type": "Regular", "status": "Submitted",
				"students": [{"student": e.student, "student_name": e.student_name, "status": status,
							  "arrival_time": arrival} for e, status, arrival in marks],
			}).insert(ignore_permissions=True)
		frappe.db.commit()
	finally:
		meeting_module.next_lesson_leader = real_leader
		frappe.flags.in_import = False
	return report
