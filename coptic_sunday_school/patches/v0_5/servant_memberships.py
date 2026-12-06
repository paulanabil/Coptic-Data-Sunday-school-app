import frappe

from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to


def execute():
	"""Church → service → class (2026-10-23): a servant now belongs to a church, then a service, before a class
	there. Give every current class / service assignment the memberships above it, from its start date."""
	frappe.reload_doc("people", "doctype", "servant_assignment")
	rows = frappe.get_all("Servant Assignment", {"status": ["in", ("Active", "Scheduled")], "scope_type": ["in", ("Class", "Service")]},
						  ["servant", "scope_type", "service", "church", "start_date"], order_by="start_date asc")
	for r in rows:
		need = [("Church Servant", "Church", r.church)]
		if r.scope_type == "Class":
			need.append(("Service Servant", "Service", r.service))
		for role, level, node in need:
			if node and not belongs_to(r.servant, level, node, r.start_date):
				a = frappe.get_doc({"doctype": "Servant Assignment", "servant": r.servant, "assignment_role": role,
									"scope_name": node, "start_date": r.start_date})
				a.flags.ignore_permissions = True
				a.insert()
