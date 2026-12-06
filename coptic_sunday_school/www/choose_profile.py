import frappe
from frappe import _

no_cache = 1


def get_context(context):
	"""Which profile? (asked for on 2026-11-10): a login with more than one profile (a servant and a student merged
	into it, or brothers) picks one at every sign-in and each time the app is opened (accounts.set_profile)."""
	from coptic_sunday_school.accounts import my_profiles

	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/choose-profile"
		raise frappe.Redirect
	profiles = my_profiles()
	if len(profiles) < 2:  # nothing to choose: his only profile's home
		frappe.local.flags.redirect_location = "/student" if profiles and profiles[0]["kind"] == "student" else "/desk/my-class"
		raise frappe.Redirect
	for p in profiles:
		p["initials"] = "".join(w[0] for w in (p["full_name"] or "?").split()[:2])
	context.profiles = profiles
	context.title = _("Which account do you want to enter?")
	context.no_breadcrumbs = 1
	context.show_sidebar = 0
	return context
