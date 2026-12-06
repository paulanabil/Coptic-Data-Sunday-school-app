import frappe


def execute():
	"""Announcements became submittable: Published ones are submitted, Archived ones cancelled (the old status
	column stays in the table until it is dropped)."""
	if not frappe.db.has_column("Sunday School Announcement", "status"):
		return
	frappe.db.sql("""update `tabSunday School Announcement` set docstatus = case status when 'Published' then 1
		when 'Archived' then 2 else docstatus end where docstatus = 0""")
