import frappe


def execute():
	"""A service supervisor runs his service: its classes and meeting days, deleting there (2026-11-04). Settings left
	at the old default move with it; one chosen otherwise stays."""
	for capability in ("manage_structure", "delete_records"):
		frappe.db.set_value("SS Capability Rule", {"parent": "Sunday School Settings", "capability": capability,
												   "minimum_role": "Church Admin"}, "minimum_role", "Service Supervisor")
