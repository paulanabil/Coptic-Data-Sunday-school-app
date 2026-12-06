import frappe


def execute():
	"""Who may do what moves out of the table in Sunday School Settings into Frappe's Role Permission Manager (asked for on
	2026-11-07): each capability is a permission type on Sunday School Settings and each level role's row is filled from the
	old rules, then the table (SS Capability Rule) goes."""
	from coptic_sunday_school.capabilities import ensure_capabilities

	ensure_capabilities()
	if frappe.db.exists("DocType", "SS Capability Rule"):
		frappe.delete_doc("DocType", "SS Capability Rule", force=True, ignore_missing=True)
	frappe.clear_cache()
