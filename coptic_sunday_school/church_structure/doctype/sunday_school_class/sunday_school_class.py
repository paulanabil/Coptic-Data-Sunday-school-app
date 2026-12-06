# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SundaySchoolClass(Document):
	"""A class = one church's service + one common grade."""

	def validate(self):
		seq = frappe.db.get_value("Grade", self.grade, "sequence")
		if seq is None:
			frappe.throw(_("Unknown grade {0}").format(self.grade))
		self.sequence = seq  # order always comes from the grade; users can't type it
