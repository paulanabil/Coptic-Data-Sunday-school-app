"""Points ledger helpers. A student's balance is always the sum of their transactions; each entry belongs to
the class it was earned in, so his points in each class can be shown apart."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate

from coptic_sunday_school.utils import week_start

ATTENDED = ("Present", "Late")


def balance(student, class_name=None, for_update=False):
	"""His points in `class_name` (without it: in all his classes together)."""
	lock = " for update" if for_update else ""
	if for_update:
		# serialise concurrent awards for the same student so balance_before/after stay exact
		frappe.db.sql("select name from `tabSunday School Student` where name=%s for update", student)
	where, args = ("student=%s and `class`=%s", (student, class_name)) if class_name else ("student=%s", (student,))
	return frappe.db.sql(f"select coalesce(sum(points), 0) from `tabPoints Transaction` where {where}{lock}", args)[0][0]


def class_balances(student):
	"""{class: his points there} for every class he has points in."""
	return {k: int(v) for k, v in frappe.db.sql(
		"select `class`, coalesce(sum(points), 0) from `tabPoints Transaction` where student=%s group by `class`", student)}


def class_balance(class_name, for_update=False):
	"""A class's own score: the sum of its Class Points (separate from its students' points)."""
	if for_update:
		frappe.db.sql("select name from `tabSunday School Class` where name=%s for update", class_name)
	return frappe.db.sql("select coalesce(sum(points), 0) from `tabClass Points` where `class`=%s", class_name)[0][0]


@frappe.whitelist()
def get_class_points(class_name):
	frappe.get_doc("Sunday School Class", class_name).check_permission("read")
	return int(class_balance(class_name))


def weekly_manual_total(student, class_name, date):
	start = week_start(date)
	return frappe.db.sql(
		"""select coalesce(sum(points), 0) from `tabPoints Transaction`
		where student=%s and `class`=%s and points > 0 and source in ('Manual', 'Group Award')
		and transaction_date between %s and %s""",
		(student, class_name, start, add_days(start, 6)),
	)[0][0]


def weekly_class_total(class_name, date):
	"""Points given to all the students of the class (by hand or as a group) in the week of `date`."""
	start = week_start(date)
	return frappe.db.sql(
		"""select coalesce(sum(points), 0) from `tabPoints Transaction`
		where `class`=%s and points > 0 and source in ('Manual', 'Group Award')
		and transaction_date between %s and %s""",
		(class_name, start, add_days(start, 6)),
	)[0][0]


def award(student, class_name, points, *, source="Manual", category=None, reason=None, date=None,
		  reference=None, reverses=None, ignore_permissions=False):
	doc = frappe.get_doc({
		"doctype": "Points Transaction",
		"student": student,
		"class": class_name,
		"points": points,
		"source": source,
		"category": category,
		"reason": reason,
		"transaction_date": date or frappe.utils.today(),
		"reference_doctype": reference and reference.doctype,
		"reference_name": reference and reference.name,
		"reverses": reverses,
	})
	doc.flags.ignore_permissions = ignore_permissions
	return doc.insert()


def apply_attendance_points(meeting):
	"""Per class rules, both at once: points for each attended meeting, and a bonus each time he completes N meetings in a
	row. Idempotent: a meeting never awards the same student twice."""
	cls = frappe.get_cached_doc("Sunday School Class", meeting.get("class"))
	from coptic_sunday_school import features

	per, streak, bonus = cls.points_per_attendance or 0, cls.streak_length or 0, cls.streak_bonus_points or 0
	if not features.on(cls.name, "points") or not (per or (streak and bonus)):
		return
	for row in meeting.students:
		if row.status not in ATTENDED:
			continue
		if frappe.db.exists("Points Transaction", {"source": "Attendance", "reference_doctype": meeting.doctype,
												   "reference_name": meeting.name, "student": row.student, "reversed_by": ["is", "not set"]}):
			continue
		if per:
			award(row.student, cls.name, per, source="Attendance", date=meeting.meeting_date,
				  reference=meeting, reason=_("Attendance"), ignore_permissions=True)
		if streak and bonus and _streak(row.student, cls.name, meeting.meeting_date) % streak == 0:
			award(row.student, cls.name, bonus, source="Attendance", date=meeting.meeting_date,
				  reference=meeting, reason=_("{0} meetings in a row").format(streak), ignore_permissions=True)


def revoke_attendance_points(meeting):
	"""A corrected meeting takes back the attendance points of anyone no longer marked as attended (a reversal
	row, so the history shows it)."""
	attended = {r.student for r in meeting.students if r.status in ATTENDED}
	for pt in frappe.get_all("Points Transaction", {"source": "Attendance", "reference_doctype": meeting.doctype,
													"reference_name": meeting.name, "reversed_by": ["is", "not set"]},
							 ["name", "student", "class", "points"]):
		if pt.student not in attended:
			award(pt.student, pt["class"], -pt.points, source="Correction", date=frappe.utils.today(), reference=meeting,
				  reason=_("Attendance corrected"), reverses=pt.name, ignore_permissions=True)


def _streak(student, class_name, up_to):
	rows = frappe.db.sql(
		"""select a.status from `tabSunday School Meeting` m
		join `tabMeeting Student Attendance` a on a.parent = m.name and a.student = %s
		where m.`class` = %s and m.status = 'Submitted' and m.meeting_date <= %s
		order by m.meeting_date desc, m.start_time desc limit 200""",
		(student, class_name, getdate(up_to)),
	)
	n = 0
	for (status,) in rows:
		if status not in ATTENDED:
			break
		n += 1
	return n
