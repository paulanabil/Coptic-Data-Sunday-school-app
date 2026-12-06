"""A student / servant counts only while his login holds SS Student / SS Servant (permissions._profile_of): give the role
to every login already linked to a profile, so no one is shut out by the change."""

import frappe


def execute():
	from coptic_sunday_school.accounts import ROLE
	from coptic_sunday_school.utils import ensure_role

	for doctype, role in ROLE.items():
		for user in frappe.get_all(doctype, {"user": ["is", "set"]}, pluck="user"):
			if user not in frappe.STANDARD_USERS and frappe.db.exists("User", user):
				ensure_role(user, role)
