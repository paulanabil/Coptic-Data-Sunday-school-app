import frappe


def execute():
	"""No correction requests (2026-11-02): attendance can't change once the meeting is over. The menu link and the
	approve_attendance_correction rule go; the sidebar is edited as it is now, so changes made from the desk stay.
	The requests themselves are left alone."""
	frappe.db.delete("SS Capability Rule", {"capability": "approve_attendance_correction"})
	if frappe.db.exists("Sidebar", "Sunday School"):
		sb = frappe.get_doc("Sidebar", "Sunday School")
		keep = [i for i in sb.items if i.link_to != "Attendance Correction Request"]
		if len(keep) != len(sb.items):
			sb.set("items", keep)
			for idx, i in enumerate(sb.items, 1):
				i.idx = idx
			sb.flags.ignore_permissions = True
			sb.save()
	from coptic_sunday_school.permissions import clear_scope_cache

	clear_scope_cache()
