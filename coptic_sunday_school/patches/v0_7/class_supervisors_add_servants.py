import frappe

ROLES = ("Class Servant", "Class Supervisor", "Service Supervisor", "Church Admin", "Governorate Supervisor", "Diocese Admin")


def execute():
	"""A Class Supervisor adds servants to his class (asked for on 2026-11-07): create_servant_account was Service
	Supervisor; one set to something else since is left as it is. And a servant who only holds a church / service
	membership (no role) is made a Class Servant in the first class of his service (else of his church): church and
	service servant are memberships, never roles."""
	for row in frappe.get_all("SS Capability Rule", {"parent": "Sunday School Settings", "capability": "create_servant_account",
													 "minimum_role": "Service Supervisor"}, pluck="name"):
		frappe.db.set_value("SS Capability Rule", row, "minimum_role", "Class Supervisor")
	frappe.clear_cache(doctype="Sunday School Settings")

	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _assign

	with_role = set(frappe.get_all("Servant Assignment", {"status": ["in", ("Active", "Scheduled")], "assignment_role": ["in", ROLES]},
								   pluck="servant", distinct=True))
	for servant in frappe.get_all("Sunday School Servant", {"status": "Active"}, pluck="name"):
		if servant in with_role:
			continue
		member = frappe.get_all("Servant Assignment", {"servant": servant, "status": ["in", ("Active", "Scheduled")]},
								["service", "church"], limit=1)
		if not member:
			continue
		where = {"service": member[0].service} if member[0].service else {"church": member[0].church}
		klass = frappe.get_all("Sunday School Class", {**where, "is_active": 1}, pluck="name", order_by="sequence asc, name asc", limit=1)
		if klass:
			_assign(servant, "Class Servant", klass[0], True, for_class=klass[0])
