"""Class setting "Student birthdays" (features.py), on unless a class turns it off: the evening before a student's
birthday the class's servants are told that it is tomorrow (asked for on 2026-12-05). Run every five minutes by the
scheduler; a notification already sent is never sent again, so a missed run is made up at the next one."""

import frappe
from frappe.utils import add_days, cint, getdate, now_datetime, today

from coptic_sunday_school import features
from coptic_sunday_school.follow_up import visit_plan
from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex

TITLE = "Birthday tomorrow"
TEXT = "{0}'s birthday is tomorrow."


def _same(a, b):
	fold = str.maketrans({"ة": "ه", "ى": "ي", "أ": "ا", "إ": "ا", "آ": "ا"})
	return (a or "").translate(fold) == (b or "").translate(fold)


def students_with_birthday(klass, day):
	"""The class's students whose birthday falls on `day` (month and day; a 29 February is kept for 1 March in other years)."""
	day = getdate(day)
	rows = frappe.db.sql(
		"""select distinct s.name, s.full_name, s.date_of_birth from `tabSunday School Student` s
		join `tabStudent Enrollment` e on e.student = s.name and e.`class` = %s and e.status = 'Active'
		where s.date_of_birth is not null""", (klass,), as_dict=True)
	out = []
	for r in rows:
		b = getdate(r.date_of_birth)
		leap_day = (b.month, b.day) == (2, 29) and not (day.year % 4 == 0 and (day.year % 100 or day.year % 400 == 0))
		if (b.month, b.day) == (day.month, day.day) or (leap_day and (day.month, day.day) == (3, 1)):
			out.append(r)
	return out


def remind():
	"""Tell each class's servants about tomorrow's birthdays (from the class's hour of the evening before)."""
	now = now_datetime()
	tomorrow = add_days(today(), 1)
	for klass in frappe.get_all("Sunday School Class", pluck="name", ignore_permissions=True):
		try:
			if not features.on(klass, "birthday") or now.hour < cint(features.opt(klass, "birthday", "hour")):
				continue
			users = visit_plan._users(visit_plan.class_servants(klass))
			for s in students_with_birthday(klass, tomorrow):
				name = s.full_name or s.name
				for u in users:
					body = ex._in(u, TEXT, name)
					# once per student: one sent since yesterday (the run is every five minutes)
					seen = frappe.get_all("SS Notification", filters=[["user", "=", u], ["ref_doctype", "=", "Sunday School Student"],
																	["ref_name", "=", s.name], ["creation", ">=", f"{add_days(today(), -1)} 00:00:00"]],
										  pluck="body", ignore_permissions=True)
					if any(_same(b, body) for b in seen):  # the saved text is spelled a little differently (ة becomes ه)
						continue
					title = ex._in(u, TITLE)
					frappe.get_doc({"doctype": "SS Notification", "user": u, "title": title, "body": body,
									"ref_doctype": "Sunday School Student", "ref_name": s.name}).insert(ignore_permissions=True)
					ex._realtime(u, title, body, f"Sunday School Student|{s.name}", "note")
			if not frappe.flags.in_test:
				frappe.db.commit()
		except Exception:
			if frappe.flags.in_test:
				raise
			frappe.db.rollback()
			frappe.log_error(title="Student birthday reminder")
