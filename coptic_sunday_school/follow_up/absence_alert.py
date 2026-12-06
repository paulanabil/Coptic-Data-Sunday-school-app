"""Class setting "Tell the follow-up servant about repeated absence" (features.py): when a submitted meeting makes a student's
absences in a row reach the class's number, his follow-up servants and the class supervisors are told, once."""

import frappe
from frappe import _
from frappe.utils import getdate

from coptic_sunday_school import features

ATTENDED = ("Present", "Late")


def _missed_in_a_row(student, klass, up_to):
	rows = frappe.db.sql(
		"""select a.status from `tabSunday School Meeting` m
		join `tabMeeting Student Attendance` a on a.parent = m.name and a.student = %s
		where m.`class` = %s and m.status = 'Submitted' and m.meeting_date <= %s
		order by m.meeting_date desc, m.start_time desc limit 30""", (student, klass, getdate(up_to)))
	n = 0
	for (status,) in rows:
		if status in ATTENDED:
			break
		n += 1
	return n


def check(meeting):
	klass = meeting.get("class")
	if not features.on(klass, "absence_alert"):
		return
	after = int(features.opt(klass, "absence_alert", "after"))
	from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex

	for row in meeting.students:
		if row.status in ATTENDED or _missed_in_a_row(row.student, klass, meeting.meeting_date) != after:
			continue
		if features.opt(klass, "absence_alert", "who") == "all":  # every servant of the class
			servants = frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1, "scope_type": "Class"}, pluck="servant",
									  ignore_permissions=True)
		else:  # the servant who follows him up
			servants = frappe.get_all("Follow-up Assignment", {"class": klass, "student": row.student, "is_active": 1}, pluck="servant",
									  ignore_permissions=True)
		users = {ex._user_of(s) for s in servants} | set(ex._supervisors(klass))
		name = frappe.db.get_value("Sunday School Student", row.student, "full_name") or row.student
		for u in filter(None, users):
			body = ex._in(u, "{0} has missed {1} meetings in a row, the last on {2}.", name, after, str(getdate(meeting.meeting_date)))
			if frappe.db.exists("SS Notification", {"user": u, "ref_doctype": "Sunday School Student", "ref_name": row.student,
													"body": body}):
				continue
			frappe.get_doc({"doctype": "SS Notification", "user": u, "title": ex._in(u, "Repeated absence"), "body": body,
							"ref_doctype": "Sunday School Student", "ref_name": row.student}).insert(ignore_permissions=True)
