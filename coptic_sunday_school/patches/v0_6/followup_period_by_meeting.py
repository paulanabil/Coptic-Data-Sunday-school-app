import frappe

from coptic_sunday_school.utils import period_start


def execute():
	"""A follow-up period now begins as each meeting of the class's service ends, not on the week's first day."""
	for r in frappe.get_all("Follow-up Review", fields=["name", "review_date", "class", "period_start"]):
		period = period_start(r.review_date, r.get("class"))
		if str(period) != str(r.period_start):
			frappe.db.set_value("Follow-up Review", r.name, "period_start", period, update_modified=False)
