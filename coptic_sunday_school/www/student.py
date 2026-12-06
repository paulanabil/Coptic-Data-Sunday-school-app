import frappe
from frappe import _

from coptic_sunday_school.language import must_choose
from coptic_sunday_school.student_page import page_data

no_cache = 1


def get_context(context):
	"""The student's own page (student_page.py). Signed out: sign in first; a servant: his desk home, فصلى."""
	from coptic_sunday_school.accounts import chosen_kind, linked_profiles, must_choose_profile, my_profiles

	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/student"
		raise frappe.Redirect
	if must_choose_profile() or chosen_kind() == "servant":  # several profiles: the one picked opens (2026-11-10)
		frappe.local.flags.redirect_location = "/choose-profile" if must_choose_profile() else "/desk/my-class"
		raise frappe.Redirect
	data = page_data(klass=frappe.form_dict.get("class"))  # the class chosen from the header
	if not data:
		frappe.local.flags.redirect_location = "/desk/my-class" if frappe.session.data.user_type == "System User" else "/me"
		raise frappe.Redirect
	context.update(data)
	context.profiles = my_profiles() if len(linked_profiles(frappe.session.user)) > 1 else []
	context.choose_language = must_choose()
	context.title = data["student"].full_name or _("My page")
	context.no_breadcrumbs = 1
	context.show_sidebar = 0
	return context
