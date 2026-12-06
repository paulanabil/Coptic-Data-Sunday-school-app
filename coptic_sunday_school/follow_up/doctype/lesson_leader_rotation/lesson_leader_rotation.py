# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe

from coptic_sunday_school import features
from frappe import _
from frappe.utils import cint
from frappe.model.document import Document


class LessonLeaderRotation(Document):
	"""The order class servants take turns leading the lesson, set on the class's Lesson leaders table.
	New meetings take the next servant (sunday_school_meeting.next_lesson_leader); assign_lesson_leader edits it."""

	def validate(self):
		klass = self.get("class")
		servants = set(frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1}, pluck="servant", ignore_permissions=True))
		seen = set()
		for row in self.servants:
			if row.servant in seen:
				frappe.throw(_("Row {0}: {1} is listed twice").format(row.idx, row.servant_name))
			seen.add(row.servant)
			if row.servant not in servants:
				frappe.throw(_("Row {0}: {1} doesn't serve in this class").format(row.idx, row.servant_name or row.servant))
		if not self.servants or (self.next_index or 0) >= len(self.servants):
			self.next_index = 0

	@frappe.whitelist()
	def upcoming(self, count=None):
		"""Who leads the next meetings, in turn (inactive servants are skipped); one round unless `count` is given."""
		active = set(frappe.get_all("Sunday School Servant", {"name": ["in", [r.servant for r in self.servants] or [""]],
																"status": "Active"}, pluck="name"))
		start = self.next_index or 0
		order = [r for r in self.servants[start:] + self.servants[:start] if r.servant in active]
		count = min(int(count or len(order)), 52)
		return [{"servant": r.servant, "servant_name": r.servant_name} for r in (order * count)[:count]] if order else []


# ---- the class's "Lesson leaders" table (Follow-up & lesson leader tab) ----

ROUNDS = 2  # how many turns ahead the table shows


def prep_state(klass):
	from coptic_sunday_school.follow_up.lesson_prep import get_prep

	return get_prep(klass)


def excuse_state(klass):
	from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse.lesson_leader_excuse import get_state

	return get_state(klass)


def _class_servants(klass):
	"""The class's active servants (serving in it now), oldest assignment first."""
	names = frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1, "scope_type": "Class"}, pluck="servant",
						   order_by="start_date asc, creation asc", ignore_permissions=True)
	active = set(frappe.get_all("Sunday School Servant", {"name": ["in", names or [""]], "status": "Active"}, pluck="name",
								ignore_permissions=True))
	return [n for n in dict.fromkeys(names) if n in active]


def _order(klass):
	"""Turn order, the next leader first: the rotation's servants still serving here, then any newcomers."""
	serving = _class_servants(klass)
	rot = frappe.db.exists("Lesson Leader Rotation", klass) and frappe.get_doc("Lesson Leader Rotation", klass)
	order = []
	if rot and rot.servants:
		start = (rot.next_index or 0) % len(rot.servants)
		order = [r.servant for r in rot.servants[start:] + rot.servants[:start] if r.servant in serving]
	return list(dict.fromkeys(order + serving))


def _upcoming_meetings(klass, count):
	"""The class's next `count` meetings from its service's Meeting Days (today's while it hasn't ended)."""
	from datetime import timedelta

	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import (
		WEEKDAY_INDEX, _meeting_days, _now, _span, _time)

	days, now, out = _meeting_days(klass), _now(), []
	if not days:
		return []
	for week in range(count + 1):
		for d in days:
			day = now.date() + timedelta(days=(WEEKDAY_INDEX[d.weekday] - now.weekday()) % 7 + 7 * week)
			if _span(day, d)[1] >= now:
				out.append((day, _time(d.start_time)))
	return sorted(set(out))[:count]


def leader_columns(klass):
	"""How many servants lead each meeting together: 1 unless the class turned on "Split the lesson leaders" (off by default)."""
	if not klass or not features.on(klass, "split_leaders"):
		return 1
	return max(2, min(cint(features.opt(klass, "split_leaders", "columns")), 4))


def _class_students(klass):
	"""The class's active students (enrolled now), by name."""
	names = frappe.get_all("Student Enrollment", {"class": klass, "status": "Active"}, pluck="student", ignore_permissions=True)
	return frappe.get_all("Sunday School Student", {"name": ["in", names or [""]], "status": "Active"},
						  ["name", "full_name", "student_image"], order_by="full_name asc", ignore_permissions=True)


def _followups(klass):
	"""{student: servant} for the class's active follow-up assignments."""
	return dict(frappe.get_all("Follow-up Assignment", {"class": klass, "is_active": 1}, ["student", "servant"],
							   as_list=True, ignore_permissions=True))


def next_turn(klass):
	"""The next meeting and who leads it: {day, start, leader, order}, or None (no servants, or no meeting days)."""
	order = _order(klass)
	meetings = _upcoming_meetings(klass, 1)
	if not order or not meetings:
		return None
	day, start = meetings[0]
	made = frappe.db.get_value("Sunday School Meeting", {"class": klass, "meeting_date": day,
														 "start_time": start or ["is", "not set"]}, "lesson_leader")
	leader = made if made in order else order[0]
	cols = leader_columns(klass)  # a split class: the whole group of `cols` lead this meeting together
	g = order.index(leader) // cols
	return {"day": day, "start": start, "leader": leader, "order": order, "group": order[g * cols:(g + 1) * cols]}


def save_order(klass, order):
	"""The turn order (the first leads the next meeting), as the Lesson leaders table saves it."""
	rot = frappe.get_doc("Lesson Leader Rotation", klass) if frappe.db.exists("Lesson Leader Rotation", klass) else \
		frappe.get_doc({"doctype": "Lesson Leader Rotation", "class": klass})
	rot.set("servants", [{"servant": s} for s in dict.fromkeys(order)])
	rot.next_index = 0
	rot.flags.ignore_permissions = True
	rot.save()


@frappe.whitelist()
def get_lesson_leaders(klass):
	"""The table: each servant in turn order with his photo, the upcoming meetings he leads, and the students he
	follows up. A meeting already made with a leader keeps him, and the turns go on after him."""
	from coptic_sunday_school.permissions import has_capability

	frappe.get_doc("Sunday School Class", klass).check_permission("read")
	order = _order(klass)
	info = {s.name: s for s in frappe.get_all("Sunday School Servant", {"name": ["in", order or [""]]},
											  ["name", "full_name", "servant_image"], ignore_permissions=True)}
	dates, meetings = {s: [] for s in order}, {s: {} for s in order}
	cols = leader_columns(klass)
	groups = -(-len(order) // cols) if order else 0  # servants lead in groups of `cols`; a group leads one meeting
	turn = 0
	for day, start in _upcoming_meetings(klass, ROUNDS * groups) if order else []:
		made = frappe.db.get_value("Sunday School Meeting", {"class": klass, "meeting_date": day,
															 "start_time": start or ["is", "not set"]}, ["name", "lesson_leader"], as_dict=True)
		g = order.index(made.lesson_leader) // cols if made and made.lesson_leader in dates else turn % groups
		turn = g + 1
		for leader in order[g * cols:(g + 1) * cols]:
			dates[leader].append(str(day))
			if made:
				meetings[leader][str(day)] = made.name
	followups = _followups(klass)
	return {
		"columns": cols,
		"servants": [{"servant": s, "full_name": info[s].full_name, "image": info[s].servant_image, "dates": dates[s],
					  "meetings": meetings[s],
					  "students": [st for st, sv in followups.items() if sv == s]} for s in order],
		"students": [{"student": st.name, "full_name": st.full_name, "image": st.student_image,
					  "servant": followups.get(st.name)} for st in _class_students(klass)],
		"has_schedule": bool(_upcoming_meetings(klass, 1)),
		"can_order": has_capability("assign_lesson_leader", class_name=klass),
		"can_followup": has_capability("assign_followup", class_name=klass) and features.on(klass, "servant_followup"),
		"excuse": excuse_state(klass),
		"prep": prep_state(klass),
	}


@frappe.whitelist()
def save_class_servants(klass, order=None, followups=None):
	"""Save the table: `order` (servants, the first leads the next meeting) and/or `followups`
	({servant: [students]}: who follows up whom; a student left unticked has no follow-up servant)."""
	from coptic_sunday_school.permissions import check_capability

	serving = set(_class_servants(klass))
	if order is not None:
		check_capability("assign_lesson_leader", class_name=klass)
		order = [s for s in frappe.parse_json(order) or [] if s in serving]
		rot = frappe.get_doc("Lesson Leader Rotation", klass) if frappe.db.exists("Lesson Leader Rotation", klass) else \
			frappe.get_doc({"doctype": "Lesson Leader Rotation", "class": klass})
		rot.set("servants", [{"servant": s} for s in dict.fromkeys(order)])
		rot.next_index = 0
		rot.flags.ignore_permissions = True  # checked above
		rot.save()
	if followups is not None:
		check_capability("assign_followup", class_name=klass)
		want = {}
		for servant, students in (frappe.parse_json(followups) or {}).items():
			if servant in serving:
				for st in students or []:
					want.setdefault(st, servant)  # ticked by two: the first keeps him
		students = {s.name for s in _class_students(klass)}
		for name, student, servant in frappe.get_all("Follow-up Assignment", {"class": klass, "is_active": 1},
													 ["name", "student", "servant"], as_list=True, ignore_permissions=True):
			if want.get(student) != servant:  # unticked, or moved to another servant: this one ends today
				frappe.db.set_value("Follow-up Assignment", name, {"is_active": 0, "end_date": frappe.utils.today()})
		now = _followups(klass)
		for student, servant in want.items():
			if student in students and now.get(student) != servant:
				frappe.get_doc({"doctype": "Follow-up Assignment", "class": klass, "student": student,
								"servant": servant}).insert()
	return get_lesson_leaders(klass)
