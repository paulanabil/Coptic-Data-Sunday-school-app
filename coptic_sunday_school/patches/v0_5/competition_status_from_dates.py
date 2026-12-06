import frappe


def execute():
	"""A competition's status now follows its dates (Upcoming → Active → Completed; no Draft step)."""
	from coptic_sunday_school.communication.doctype.class_competition.class_competition import competition_status

	for c in frappe.get_all("Class Competition", ["name", "start_date", "end_date"]):
		frappe.db.set_value("Class Competition", c.name, "status", competition_status(c.start_date, c.end_date),
							update_modified=False)
