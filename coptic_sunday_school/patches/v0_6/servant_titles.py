import frappe


def execute():
	"""The servant's title is a choice now (2026-10-28): Mr, Mrs, الاب, القمص, القس, الاسقف. A servant with none gets
	Mr or Mrs from the gender; a title that is not in the list (free text before) is cleared first."""
	allowed = ("Mr", "Mrs", "الاب", "القمص", "القس", "الاسقف")
	for name, title, gender in frappe.get_all("Sunday School Servant", fields=["name", "title", "gender"], as_list=True):
		new = title if title in allowed else ("Mrs" if gender == "Female" else "Mr" if gender else None)
		if new != title:
			frappe.db.set_value("Sunday School Servant", name, "title", new, update_modified=False)
