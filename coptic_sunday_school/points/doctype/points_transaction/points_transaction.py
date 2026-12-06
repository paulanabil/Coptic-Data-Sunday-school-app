# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.permissions import check_capability
from coptic_sunday_school.ledger import balance, weekly_class_total
from coptic_sunday_school.utils import active_enrollment

LINK_ONLY = {"reversed_by", "modified", "modified_by"}


class PointsTransaction(Document):
	"""Immutable ledger row. Corrections are new rows (`reverse`), never edits."""

	def validate(self):
		if not self.is_new():
			before = self.get_doc_before_save()
			changed = {f for f in self.as_dict() if f not in LINK_ONLY and self.get(f) != before.get(f)}
			if changed - {"_user_tags", "_comments", "_assign", "_liked_by", "_seen"}:
				frappe.throw(_("Points can't be edited. Reverse the entry and add a new one."), frappe.PermissionError)
			return
		if not self.points:
			frappe.throw(_("Points can't be zero."))
		if self.source not in ("Import", "Correction") and not active_enrollment(self.student, self.get("class")):
			frappe.throw(_("{0} is not an active student of this class.").format(self.student_name or self.student))
		if not self.flags.ignore_permissions:
			cap = "reverse_points" if self.source == "Correction" else ("award_points" if self.points > 0 else "deduct_points")
			check_capability(cap, class_name=self.get("class"))
		if self.category and frappe.db.get_value("Point Category", self.category, "service") != \
				frappe.db.get_value("Sunday School Class", self.get("class"), "service"):
			frappe.throw(_("That point category belongs to another service."))
		self.check_class_settings()
		self.check_weekly_limit()

	def check_class_settings(self):
		"""The class's own settings (features.py): points switched off, or taking points away not allowed."""
		if self.source not in ("Manual", "Group Award"):
			return
		from coptic_sunday_school import features

		klass = self.get("class")
		if not features.on(klass, "points"):
			frappe.throw(_("Points are switched off for this class."))
		if self.points < 0 and not features.opt(klass, "points", "allow_minus"):
			frappe.throw(_("Taking points away is switched off for this class."))

	def check_weekly_limit(self):
		if self.source not in ("Manual", "Group Award") or self.points <= 0:
			return
		limit = frappe.db.get_value("Sunday School Class", self.get("class"), "weekly_points_limit") or 0
		given = weekly_class_total(self.get("class"), self.transaction_date)
		if limit and given + self.points > limit:
			frappe.throw(_("This class can give {0} points a week; {1} have been given, so {2} more would go over it.")
						 .format(limit, int(given), self.points))

	def before_insert(self):
		self.awarded_by = frappe.session.user
		self.balance_before = balance(self.student, for_update=True)
		self.balance_after = self.balance_before + self.points

	def after_insert(self):
		if self.reverses:
			frappe.db.set_value("Points Transaction", self.reverses, "reversed_by", self.name, update_modified=False)

	def on_trash(self):
		check_capability("delete_records", class_name=self.get("class"))

	@frappe.whitelist()
	def reverse(self, reason=None):
		if self.reversed_by:
			frappe.throw(_("Already reversed by {0}").format(self.reversed_by))
		if self.reverses:
			frappe.throw(_("A reversal can't be reversed; add a new entry instead."))
		check_capability("reverse_points", class_name=self.get("class"))
		doc = frappe.get_doc({
			"doctype": "Points Transaction", "student": self.student, "class": self.get("class"),
			"points": -self.points, "source": "Correction", "category": self.category,
			"reason": reason or _("Reversal of {0}").format(self.name), "reverses": self.name,
			"reference_doctype": self.reference_doctype, "reference_name": self.reference_name,
		})
		doc.flags.ignore_permissions = True  # capability checked above
		return doc.insert().name
