# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.ledger import class_balance
from coptic_sunday_school.permissions import check_capability

LINK_ONLY = {"reversed_by", "modified", "modified_by", "_user_tags", "_comments", "_assign", "_liked_by", "_seen"}


class ClassPoints(Document):
	"""The class's own score (a team score, separate from its students' points). Immutable ledger row:
	corrections are new rows (`reverse`), never edits."""

	def validate(self):
		if not self.is_new():
			before = self.get_doc_before_save()
			if {f for f in self.as_dict() if f not in LINK_ONLY and self.get(f) != before.get(f)}:
				frappe.throw(_("Class points can't be edited. Reverse the entry and add a new one."), frappe.PermissionError)
			return
		if not self.points:
			frappe.throw(_("Points can't be zero."))
		from coptic_sunday_school import features

		if not self.reverses and not features.on(self.get("class"), "class_points"):
			frappe.throw(_("Class points are switched off for this class."))
		if not self.flags.ignore_permissions:
			check_capability("manage_class_points", class_name=self.get("class"))  # the class's own score: a service supervisor's
		if self.category and frappe.db.get_value("Point Category", self.category, "service") != self.service:
			frappe.throw(_("That point category belongs to another service."))

	def before_insert(self):
		self.awarded_by = frappe.session.user
		self.balance_after = class_balance(self.get("class"), for_update=True) + self.points

	def after_insert(self):
		if self.reverses:
			frappe.db.set_value("Class Points", self.reverses, "reversed_by", self.name, update_modified=False)

	def on_trash(self):
		check_capability("delete_records", class_name=self.get("class"))

	@frappe.whitelist()
	def reverse(self, reason=None):
		if self.reversed_by:
			frappe.throw(_("Already reversed by {0}").format(self.reversed_by))
		if self.reverses:
			frappe.throw(_("A reversal can't be reversed; add a new entry instead."))
		check_capability("manage_class_points", class_name=self.get("class"))
		doc = frappe.get_doc({
			"doctype": "Class Points", "class": self.get("class"), "points": -self.points, "category": self.category,
			"reason": reason or _("Reversal of {0}").format(self.name), "reverses": self.name,
		})
		doc.flags.ignore_permissions = True  # capability checked above
		return doc.insert().name
