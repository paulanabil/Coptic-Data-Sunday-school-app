import frappe

from coptic_sunday_school.people.doctype.student_enrollment.student_enrollment import belongs_to


def execute():
	"""Church → service → class (2026-10-23), like servants: a student now joins a church, then a service in it,
	then a class there. Existing enrollments are classes; give each current one the church and service above
	it, from the earliest current class start there."""
	frappe.reload_doc("people", "doctype", "student_enrollment")
	frappe.db.sql("update `tabStudent Enrollment` set level = 'Class' where ifnull(level, '') = ''")
	rows = frappe.get_all("Student Enrollment", {"status": "Active", "level": "Class"},
						  ["student", "service", "church", "start_date"], order_by="start_date asc, creation asc")
	for r in rows:
		for level, node in (("Church", r.church), ("Service", r.service)):
			if node and not belongs_to(r.student, level, node, r.start_date):
				e = frappe.get_doc({"doctype": "Student Enrollment", "student": r.student, "level": level,
									frappe.scrub(level): node, "status": "Active", "start_date": r.start_date})
				e.flags.ignore_permissions = True
				e.insert()
