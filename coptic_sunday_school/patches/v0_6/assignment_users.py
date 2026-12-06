import frappe


def execute():
	"""Every servant's assignments carry his login (2026-10-28). A login made after the assignments (the logins patch,
	a servant who got an e-mail later) never reached them, so he saw no class and no tool."""
	from coptic_sunday_school.accounts import link_assignments

	for name, user in frappe.get_all("Sunday School Servant", {"user": ["is", "set"]}, ["name", "user"], as_list=True):
		link_assignments(name, user)
