import frappe


def execute():
	"""Supervisors send announcements, each within his own (asked for on 2026-11-05): a Class Supervisor to his class, a
	Service Supervisor to his service or some of its classes, and so on up. The rule was Service Supervisor (2026-10-27)
	and is lowered to Class Supervisor; one set to something else since is left as it is."""
	for row in frappe.get_all("SS Capability Rule", {"parent": "Sunday School Settings", "capability": "publish_announcement",
													 "minimum_role": "Service Supervisor"}, pluck="name"):
		frappe.db.set_value("SS Capability Rule", row, "minimum_role", "Class Supervisor")
	frappe.clear_cache(doctype="Sunday School Settings")
