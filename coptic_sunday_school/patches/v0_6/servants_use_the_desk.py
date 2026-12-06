import frappe


def execute():
	"""Servants work in the desk now (the My class hub on their phones, 2026-10-26): their role gets desk access and
	their logins become System Users. Re-saving each login lets Frappe set the user type from its roles."""
	from coptic_sunday_school.install import ensure_roles

	ensure_roles()  # after_migrate runs after the patches; the logins below need the role's desk access already
	users = frappe.get_all("Has Role", {"role": ["in", ("SS Servant", "SS Administrator")], "parenttype": "User"},
						   pluck="parent", distinct=True)
	for name in frappe.get_all("User", {"name": ["in", users or [""]], "user_type": "Website User"}, pluck="name"):
		user = frappe.get_doc("User", name)
		user.flags.ignore_permissions = True
		user.save()
