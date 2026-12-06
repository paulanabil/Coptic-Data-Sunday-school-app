# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.permissions import check_capability


class StudentEnrollmentTool(Document):
	"""Education's Program Enrollment Tool for a Sunday School class: move a class's students into
	another class at once (the yearly promotion). Each move is the same as Enrollments → Move on the profile."""

	@frappe.whitelist()
	def get_students(self):
		check_capability("change_student_class", class_name=self.from_class)
		enrolled = frappe.get_all("Student Enrollment", {"class": self.from_class, "status": "Active"}, pluck="student")
		students = frappe.get_list("Sunday School Student", {"name": ["in", enrolled or [""]], "status": "Active"},
								   ["name", "full_name"], order_by="full_name asc", limit=0)
		self.set("students", [{"student": s.name, "student_name": s.full_name, "move": 1} for s in students])

	@frappe.whitelist()
	def enroll_students(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import move_enrollment

		if self.from_class == self.to_class:
			frappe.throw(_("Pick a different class to move to."))
		for klass in (self.from_class, self.to_class):
			check_capability("change_student_class", class_name=klass)
		chosen = [r.student for r in self.students if r.move]
		if not chosen:
			frappe.throw(_("No students ticked."))
		reason = _("Moved with the class {0}").format(frappe.db.get_value("Sunday School Class", self.from_class, "class_name"))
		for student in chosen:  # all or nothing: one failure rolls the whole move back
			e = frappe.db.get_value("Student Enrollment", {"student": student, "class": self.from_class, "status": "Active"})
			if not e:
				frappe.throw(_("{0} is no longer in the class; get the students again.").format(student))
			move_enrollment(e, self.to_class, self.enrollment_date, reason)
		self.set("students", [])
		return len(chosen)


@frappe.whitelist()
def suggest_next_class(from_class):
	"""The next grade's active class in the same service, when there is exactly one."""
	c = frappe.db.get_value("Sunday School Class", from_class, ["service", "sequence"], as_dict=True)
	if not c:
		return None
	later = frappe.get_list("Sunday School Class", {"service": c.service, "is_active": 1, "sequence": [">", c.sequence or 0]},
							["name", "sequence"], order_by="sequence asc", limit=0)
	nxt = [x.name for x in later if x.sequence == later[0].sequence] if later else []
	return nxt[0] if len(nxt) == 1 else None
