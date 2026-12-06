import frappe


def execute():
	"""Before Servant Assignment.check_overlap, the same role in the same place could be added twice.
	Keep the earliest of each overlapping group (it already covers the later one) and remove the rest."""
	groups = frappe.db.sql("""select servant, assignment_role, scope_name from `tabServant Assignment`
		where status in ('Active', 'Scheduled') group by servant, assignment_role, scope_name having count(*) > 1""",
		as_dict=True)
	for g in groups:
		rows = frappe.get_all("Servant Assignment", {**g, "status": ["in", ("Active", "Scheduled")]},
							  ["name", "start_date"], order_by="start_date asc, creation asc")
		for r in rows[1:]:
			frappe.delete_doc("Servant Assignment", r.name, ignore_permissions=True, force=True)
