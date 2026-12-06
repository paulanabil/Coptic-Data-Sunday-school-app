# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.permissions import ROLE_SCOPE, check_capability
from coptic_sunday_school.utils import active_enrollment


class FollowupAssignment(Document):
	def validate(self):
		check_capability("assign_followup", class_name=self.get("class"))
		if not active_enrollment(self.student, self.get("class")):
			frappe.throw(_("{0} is not an active student of this class.").format(self.student_name or self.student))
		serves_here = frappe.db.exists("Servant Assignment", {
			"servant": self.servant, "is_active": 1, "class": self.get("class"),
			"assignment_role": ["in", [r for r, lvl in ROLE_SCOPE.items() if lvl == "Class"]],
		})
		if not serves_here:
			frappe.throw(_("{0} doesn't serve in this class.").format(self.servant_name or self.servant))
		if self.is_active and frappe.db.exists("Follow-up Assignment", {
			"class": self.get("class"), "student": self.student, "is_active": 1, "name": ["!=", self.name],
		}):
			frappe.throw(_("{0} already has an active follow-up servant in this class.").format(self.student_name))
