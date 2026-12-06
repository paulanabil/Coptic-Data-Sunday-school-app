import frappe
from frappe import _

from coptic_sunday_school.language import LANGUAGES

no_cache = 1


def get_context(context):
	"""My account (/me): ours comes before Frappe's own (2026-11-03): a student sees his page,
	his language, his password and Logout, nothing of the desk; others keep Edit Profile, the apps and the desk."""
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/me"
		raise frappe.Redirect
	from coptic_sunday_school.accounts import chosen_kind, linked_profiles, my_profiles
	from coptic_sunday_school.permissions import servant_of, student_of

	user = frappe.get_doc("User", frappe.session.user)
	context.current_user = user
	context.is_servant = bool(frappe.db.exists("SS Servant", {"user": frappe.session.user}))
	# a login that is a servant and a student (merged, 2026-11-10) is the profile picked: as a student, his own
	# bottom bar and nothing of the desk
	student = student_of()
	context.is_student = bool(student) and (chosen_kind() == "student" or user.user_type == "Website User")
	context.desk = user.user_type == "System User" and not context.is_student
	context.profiles = my_profiles() if len(linked_profiles(user.name)) > 1 else []
	# the photo and name of the profile in use (a student's, else a servant's), else the login's own
	profile = None
	servant = None if context.is_student else servant_of()
	for doctype, name, image in (("Sunday School Student", student if context.is_student else None, "student_image"),
								 ("Sunday School Servant", servant, "servant_image")):
		if name and frappe.get_meta(doctype).has_field(image):
			profile = frappe.db.get_value(doctype, name, ["full_name", image], as_dict=True)
			if profile:
				profile.photo = profile.get(image)
				break
	context.full_name = (profile and profile.full_name) or user.full_name
	context.photo = (profile and profile.photo) or user.user_image
	context.language = (user.language or frappe.db.get_single_value("System Settings", "language") or "ar")[:2]
	context.languages = LANGUAGES
	context.title = _("My Account")
	context.show_sidebar = False
	context.no_breadcrumbs = 1
	return context
