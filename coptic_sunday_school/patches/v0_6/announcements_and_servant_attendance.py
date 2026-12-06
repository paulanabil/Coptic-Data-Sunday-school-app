import frappe

RANK = ["Class Servant", "Class Supervisor", "Service Supervisor", "Church Admin", "Governorate Supervisor", "Diocese Admin"]


def execute():
	"""Announcements and taking the servants' own attendance belong to Service Supervisors and above (2026-10-27).
	Announcements were a Class Servant's: the rule is raised to Service Supervisor unless it is already higher. The
	new servant-attendance rule is added after the migrate (install.ensure_settings) with the same minimum."""
	for row in frappe.get_all("SS Capability Rule", {"parent": "Sunday School Settings", "capability": "publish_announcement"},
							  ["name", "minimum_role"]):
		if RANK.index(row.minimum_role) < RANK.index("Service Supervisor"):
			frappe.db.set_value("SS Capability Rule", row.name, "minimum_role", "Service Supervisor")
