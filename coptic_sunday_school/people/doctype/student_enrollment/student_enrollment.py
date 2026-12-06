# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today

from coptic_sunday_school.utils import resolve_scope

# like a servant's assignments: a student joins a church, then a service in it, then a class in that
LEVELS = ("Church", "Service", "Class")
PARENT_LEVEL = {"Class": "Service", "Service": "Church"}
ENDED = ("Completed", "Promoted", "Transferred", "Withdrawn")


class StudentEnrollment(Document):
	def validate(self):
		self.level = self.level or "Class"
		node = self.node()
		if not node:
			frappe.throw(_("Choose the {0}.").format(_(self.level).lower()), frappe.MandatoryError)
		chain = resolve_scope(self.level, node)
		self.update({k: chain.get(k) for k in ("class", "service", "church", "governorate", "diocese")})
		self.grade = frappe.db.get_value("Sunday School Class", node, "grade") if self.level == "Class" else None
		if self.status == "Active":
			self.check_clash()
		elif not self.end_date:
			self.end_date = today()
		if self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("End date can't be before start date"))
		self.check_parent()

	def node(self):
		return {"Class": self.get("class"), "Service": self.service, "Church": self.church}[self.level or "Class"]

	def check_clash(self):
		"""One active class per service (many services / churches are fine); a church or service only once."""
		same = {"service": self.service} if self.level == "Class" else {self.level.lower(): self.node()}
		clash = frappe.db.get_value("Student Enrollment", {"student": self.student, "status": "Active", "level": self.level,
														   "name": ["!=", self.name], **same}, ["class"], as_dict=True)
		if not clash:
			return
		if self.level == "Class":
			frappe.throw(_("{0} is already in {1} in this service: use Move on that class instead.").format(
				self.student_name, frappe.db.get_value("Sunday School Class", clash["class"], "class_name") or clash["class"]))
		frappe.throw(_("{0} is already in this {1}.").format(self.student_name, _(self.level).lower()))

	def check_parent(self):
		"""Church → service → class: a class is given inside a service he is in, a service inside a church."""
		need = PARENT_LEVEL.get(self.level)
		before = self.get_doc_before_save()
		if not need or self.status != "Active" or (before and before.node() == self.node()
												   and before.start_date == self.start_date):
			return
		node = self.service if need == "Service" else self.church
		if not belongs_to(self.student, need, node, self.start_date):
			title = frappe.db.get_value("Sunday School Service" if need == "Service" else "Church", node,
										"service_name" if need == "Service" else "church_name")
			frappe.throw(_("Add {0} to the {1} {2} first.").format(self.student_name or self.student, _(need).lower(),
																   title or node))

	def on_update(self):
		self.sync_places()

	def on_trash(self):
		if not self.flags.correction:
			frappe.throw(_("Enrollments are history; end them instead of deleting."))

	def after_delete(self):
		self.sync_places()

	def sync_places(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import sync_places

		sync_places(self.student)  # the profile's Church / Service / Class lists


def belongs_to(student, level, node, on=None):
	"""Is the student in this church / service (an active membership that started by `on`)?"""
	return bool(frappe.db.exists("Student Enrollment", {
		"student": student, "level": level, level.lower(): node, "status": "Active",
		"start_date": ["<=", getdate(on or today())]}))
