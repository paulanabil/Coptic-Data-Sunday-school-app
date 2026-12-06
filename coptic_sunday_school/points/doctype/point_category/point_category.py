# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.arabic import normalize


class PointCategory(Document):
	"""Per-service list of reasons for points; who may edit it is manage_point_categories (WRITE_CAPABILITY)."""

	def validate(self):
		same = [c for c in frappe.get_all("Point Category", {"service": self.service, "name": ["!=", self.name]},
										   pluck="category_name") if normalize(c) == normalize(self.category_name)]
		if same:
			frappe.throw(_("This service already has a point category called {0}.").format(same[0]))
		if not self.is_new() and self.has_value_changed("service") and frappe.db.exists("Points Transaction", {"category": self.name}):
			frappe.throw(_("This category is already used; make a new one for the other service."))
