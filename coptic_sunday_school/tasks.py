import frappe
from frappe.utils import today

from coptic_sunday_school.permissions import clear_scope_cache


def refresh_assignment_status():
	"""Assignments start/end by date; flip is_active so scopes follow the calendar."""
	d = today()
	frappe.db.sql(
		# same rule as servant_assignment.assignment_status
		"""update `tabServant Assignment` set
			is_active = (start_date <= %(d)s and (end_date is null or end_date >= %(d)s)),
			status = case
				when start_date > %(d)s then 'Scheduled'
				when end_date is null or end_date >= %(d)s then 'Active'
				when status in ('Completed', 'Moved', 'Withdrawn') then status
				else 'Completed' end""",
		{"d": d},
	)
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import sync_places

	for servant in frappe.get_all("Servant Assignment", distinct=True, pluck="servant"):
		sync_places(servant)  # what started or ended today shows on the profile
	frappe.db.commit()
	clear_scope_cache()
