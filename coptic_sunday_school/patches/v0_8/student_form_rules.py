"""Sunday School Settings → "Adding a student" (2026-11-23): each rule saved as on, so saving the settings for something
else never turns one off unseen."""

import frappe

from coptic_sunday_school.person import RULES


def execute():
	for field, default in RULES.items():
		if not frappe.db.sql("select 1 from `tabSingles` where doctype = 'Sunday School Settings' and field = %s", field):
			frappe.db.set_single_value("Sunday School Settings", field, default)
	frappe.clear_document_cache("Sunday School Settings", "Sunday School Settings")
