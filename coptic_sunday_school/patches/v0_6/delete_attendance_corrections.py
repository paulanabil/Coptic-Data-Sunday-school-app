import frappe


def execute():
	"""Correction requests are gone (2026-11-02, asked to delete the last one, ACR-2026-00951): the requests and
	the DocType itself, with the phone app's tile for them."""
	frappe.db.delete("SS Mobile Tool", {"ref_doctype": "Attendance Correction Request"})
	if frappe.db.exists("DocType", "Attendance Correction Request"):
		frappe.delete_doc("DocType", "Attendance Correction Request", force=True, ignore_permissions=True)
	frappe.db.sql_ddl("drop table if exists `tabAttendance Correction Request`")  # delete_doc leaves the table
