# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime, now_datetime

from coptic_sunday_school.permissions import ROLE_RANK, best_rank, check_capability, has_capability, is_admin

ATTENDED = ("Present", "Late")


class SundaySchoolMeeting(Document):
	def onload(self):
		klass = self.get("class")
		self.set_onload("can_assign_leader", bool(klass) and has_capability("assign_lesson_leader", class_name=klass))
		self.set_onload("locked", self.is_over())

	def before_insert(self):
		if not self.lesson_leader:
			self.lesson_leader = next_lesson_leader(self.get("class"))
			self.flags.leader_from_rotation = bool(self.lesson_leader)

	def validate(self):
		check_capability("record_attendance", class_name=self.get("class"))
		self.check_servant_attendance()
		self.check_status()
		self.check_unique()
		self.check_attendees()
		self.check_lesson_leader()
		self.check_locked()
		if self.status == "Submitted" and not self.submitted_on:
			self.submitted_on = now_datetime()
			self.submitted_by = frappe.session.user

	def after_insert(self):
		if self.flags.leader_from_rotation:
			advance_rotation(self.get("class"), self.lesson_leader)

	def on_update(self):
		if self.status == "Submitted" and not self.flags.attendance_points_done:
			from coptic_sunday_school.ledger import apply_attendance_points, revoke_attendance_points

			revoke_attendance_points(self)
			apply_attendance_points(self)
			from coptic_sunday_school.follow_up.absence_alert import check

			check(self)

	def on_trash(self):
		if self.status == "Submitted":
			check_capability("delete_records", class_name=self.get("class"))

	def check_status(self):
		before = self.get_doc_before_save()
		if before and before.status == "Submitted" and self.status != "Submitted":
			frappe.throw(_("Submitted attendance can't go back to draft."))
		if before and before.get("class") != self.get("class") and before.status == "Submitted":
			frappe.throw(_("The class of a submitted meeting can't be changed."))
		if self.status == "Submitted" and not self.students:
			frappe.throw(_("Add the students (Load students) before submitting the attendance."))

	def check_unique(self):
		if frappe.db.exists("Sunday School Meeting", {
			"class": self.get("class"), "meeting_date": self.meeting_date, "start_time": self.start_time,
			"name": ["!=", self.name],
		}):
			frappe.throw(_("This class already has a meeting at that date and time."))

	def check_attendees(self):
		before = self.get_doc_before_save()
		had = {r.student for r in before.students} if before else set()
		seen = set()
		for row in self.students:
			if row.student in seen:
				frappe.throw(_("Row {0}: {1} is listed twice").format(row.idx, row.student_name))
			seen.add(row.student)
			if row.student in had:  # taken while he was in the class: a move since then leaves the record as it was
				continue
			if not frappe.db.exists("Student Enrollment", {"student": row.student, "class": self.get("class"), "status": "Active"}):
				frappe.throw(_("Row {0}: {1} is not enrolled in this class").format(row.idx, row.student_name or row.student))
			if row.student not in had and frappe.db.get_value("Sunday School Student", row.student, "status") != "Active":
				frappe.throw(_("Row {0}: {1} is marked inactive").format(row.idx, row.student_name or row.student))
		seen.clear()
		for row in self.servants:
			if row.servant in seen:
				frappe.throw(_("Servant row {0}: {1} is listed twice").format(row.idx, row.servant_name))
			seen.add(row.servant)

	def check_lesson_leader(self):
		"""Only the class supervisor (or above) picks the lesson leader; the rotation picks it for new meetings."""
		before = self.get_doc_before_save()
		if not self.flags.leader_from_rotation and (self.lesson_leader or None) != (before and before.lesson_leader or None):
			check_capability("assign_lesson_leader", class_name=self.get("class"))

	def check_servant_attendance(self):
		"""The servants' own attendance is a Service Supervisor's (2026-10-27): a Class Servant or Supervisor can
		record the students only. Any change to the servant rows needs record_servant_attendance."""
		before = self.get_doc_before_save()
		if _rows(self.servants, "servant") != (_rows(before.servants, "servant") if before else []):
			check_capability("record_servant_attendance", class_name=self.get("class"))

	def is_over(self):
		"""Has this meeting ended (its meeting day's end time, or the end of its date if it isn't on the schedule)?"""
		from coptic_sunday_school.attendance.page.take_attendance import take_attendance as page

		when = self.get("class") and self.meeting_date and page._window(self.get("class"), self.meeting_date, self.start_time)
		end = when[1] if when else get_datetime(f"{self.meeting_date} 23:59:59")
		return page._now() > end  # the page's clock, so both agree on when it ends

	def check_locked(self):
		"""Attendance can't be changed once the meeting is over (2026-11-02: no correction requests). Only the
		Administrator account (system fixes), imports of past attendance and a service supervisor or above over the class
		(2026-11-04: he does anything in his service) get past this."""
		if frappe.session.user == "Administrator" or frappe.flags.in_import or not self.is_over():
			return
		if is_admin() or best_rank(class_name=self.get("class")) >= ROLE_RANK["Service Supervisor"]:
			return
		before = self.get_doc_before_save()
		was = (_rows(before.students), _rows(before.servants, "servant")) if before else ([], [])
		if was != (_rows(self.students), _rows(self.servants, "servant")):
			frappe.throw(_("This meeting is over: its attendance can't be changed."), frappe.PermissionError)

	@frappe.whitelist()
	def load_class_students(self):
		"""Fill the student table with every active student of the class (status Present by default)."""
		check_capability("record_attendance", class_name=self.get("class"))
		have = {r.student for r in self.students}
		enrolled = frappe.get_all("Student Enrollment", {"class": self.get("class"), "status": "Active"},
								  ["student", "student_name"], order_by="student_name asc", ignore_permissions=True)
		inactive = set(frappe.get_all("Sunday School Student", {"name": ["in", [e.student for e in enrolled] or [""]],
																 "status": ["!=", "Active"]}, pluck="name"))
		for e in enrolled:
			if e.student not in have and e.student not in inactive:
				self.append("students", {"student": e.student, "student_name": e.student_name, "status": "Present"})

	@frappe.whitelist()
	def load_class_servants(self):
		"""Fill the servant table with the class's active servants (status Present by default)."""
		check_capability("record_attendance", class_name=self.get("class"))
		check_capability("record_servant_attendance", class_name=self.get("class"))
		klass = self.get("class")
		names = set(frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1}, pluck="servant", ignore_permissions=True))
		have = {r.servant for r in self.servants}
		for s in frappe.get_all("Sunday School Servant", {"name": ["in", list(names) or [""]], "status": "Active"},
								["name", "full_name", "display_name"], order_by="full_name asc", ignore_permissions=True):
			if s.name not in have:
				self.append("servants", {"servant": s.name, "servant_name": s.display_name or s.full_name, "status": "Present"})

	@frappe.whitelist()
	def submit_attendance(self):
		if self.status == "Submitted":
			frappe.throw(_("Already submitted."))
		self.status = "Submitted"
		self.save()


def next_lesson_leader(klass):
	"""The class's rotation: the servant whose turn it is, skipping inactive ones (no rotation: picked by hand)."""
	if not klass or not frappe.db.exists("Lesson Leader Rotation", klass):
		return None
	rot = frappe.get_doc("Lesson Leader Rotation", klass)
	n = len(rot.servants)
	for i in range(n):
		servant = rot.servants[((rot.next_index or 0) + i) % n].servant
		if frappe.db.get_value("Sunday School Servant", servant, "status") == "Active":
			return servant
	return None


def advance_rotation(klass, leader):
	"""The turn passes to the servant after `leader`."""
	rot = frappe.get_doc("Lesson Leader Rotation", klass)
	order = [r.servant for r in rot.servants]
	if leader in order:
		from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation import leader_columns

		cols = leader_columns(klass)  # the whole group that led has had its turn
		nxt = (order.index(leader) // cols + 1) * cols
		frappe.db.set_value("Lesson Leader Rotation", klass, "next_index", nxt % len(order),
							update_modified=False)


def _rows(rows, key="student"):
	return sorted((r.get(key), r.status, r.reason or "") for r in rows)
