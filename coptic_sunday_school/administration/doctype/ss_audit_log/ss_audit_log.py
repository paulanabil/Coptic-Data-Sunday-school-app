# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SSAuditLog(Document):
	"""Append-only. Even users who may delete business records can't touch this."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Audit log entries can't be changed."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("Audit log entries can't be deleted."), frappe.PermissionError)
