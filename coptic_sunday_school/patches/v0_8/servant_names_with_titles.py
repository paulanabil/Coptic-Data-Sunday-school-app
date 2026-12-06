"""A priest's name is shown with his title everywhere (asked for on 2026-11-20): each servant gets his name as shown
(display_name), then every row that copies a servant's name takes it again."""


def execute():
	import frappe

	from coptic_sunday_school.sol_import import fill_display_names, refetch_all

	frappe.reload_doc("people", "doctype", "sunday_school_servant")
	fill_display_names()
	refetch_all(["Sunday School Meeting", "Meeting Servant Attendance", "Lesson Leader Rotation Servant", "Lesson Leader Excuse Ask",
				 "Follow-up Assignment", "Follow-up Review", "Servant Assignment", "Servant Join Request"])
