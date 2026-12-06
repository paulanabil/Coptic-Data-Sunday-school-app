import frappe


def execute():
	"""The servant's single class field became Church / Service / Class lists (2026-10-23), read from his
	assignments: fill them for everyone. The profile class always had its Class Servant assignment."""
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import sync_places

	for servant in frappe.get_all("Sunday School Servant", pluck="name"):
		sync_places(servant)
