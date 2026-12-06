# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.utils import active_enrollment


class StudentAchievement(Document):
	"""A badge given to a student; who may give it is the award_points capability (permissions.WRITE_CAPABILITY)."""

	def validate(self):
		if self.is_new():
			self.awarded_by = frappe.session.user
		elif self.get_doc_before_save().student != self.student:
			frappe.throw(_("Give the achievement to the other student as a new record."))
		if self.is_new() and not active_enrollment(self.student, self.get("class")):
			frappe.throw(_("{0} is not an active student of this class.").format(self.student_name or self.student))
		a = frappe.db.get_value("Achievement", self.achievement, ["is_active", "service"], as_dict=True)
		if self.has_value_changed("achievement") and not a.is_active:
			frappe.throw(_("That achievement is no longer active."))
		if a.service and a.service != frappe.db.get_value("Sunday School Class", self.get("class"), "service"):
			frappe.throw(_("That achievement belongs to another service."))
