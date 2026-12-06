# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.permissions import has_capability, is_admin, servant_of
from coptic_sunday_school.utils import active_enrollment, period_start


class FollowupReview(Document):
	"""افتقاد: one review = one completed follow-up for that student in the current period."""

	def validate(self):
		if self.is_new() and not self.servant:
			self.servant = servant_of()
		if not active_enrollment(self.student, self.get("class")):
			frappe.throw(_("{0} is not an active student of this class.").format(self.student_name or self.student))
		self.check_reviewer()
		self.period_start = period_start(self.review_date, self.get("class"))
		if not self.is_new() and self.get_doc_before_save().servant != self.servant:
			frappe.throw(_("The reviewing servant can't be changed."))

	def check_reviewer(self):
		if is_admin() or has_capability("assign_followup", class_name=self.get("class")):
			return  # supervisors may record on behalf of anyone in their scope
		# his own review, for any active student of the class: his follow-up list (set on the class's Lesson leaders
		# and follow-up table) is only where he starts; the rest of the class he may follow up on his own (2026-10-27)
		if self.servant != servant_of():
			frappe.throw(_("You can only submit your own follow-up reviews."), frappe.PermissionError)
