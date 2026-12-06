"""Moving a student is now just editing the class on the profile (decision 2026-10-22), so the Student
Transfer / Student Promotion documents go. Their effect is already in the enrollments, which stay as history."""

import frappe

GONE = ("Student Transfer", "Student Promotion", "Student Promotion Item")


def execute():
	frappe.db.delete("SS Capability Rule", {"capability": ["in", ["approve_transfer", "promote_students"]]})
	for doctype in GONE:
		if frappe.db.exists("DocType", doctype):
			frappe.db.delete(doctype)
			frappe.delete_doc("DocType", doctype, force=True, ignore_permissions=True)
