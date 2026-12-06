import frappe

APP_ROLES = {
	# Frappe-level roles. *Where* a servant may act comes from Servant Assignments, not from these.
	"SS Administrator": "Full Sunday School administration (platform level)",
	"SS Servant": "Any servant / supervisor; scope comes from Servant Assignments",
	"SS Student": "Student; sees only their own records",
	# the levels, ticked on the User page; the places come from User Permissions (frappe_grants.py)
	"Class Servant": "Serves in a class; the classes are the user's User Permissions on Sunday School Class",
	"Class Supervisor": "Supervises a class; the classes are the user's User Permissions on Sunday School Class",
	"Service Supervisor": "Supervises a service; the services are the user's User Permissions on Sunday School Service",
	"Church Admin": "Runs a church; the churches are the user's User Permissions on Church",
	"Priest": "A church's priest, with a church admin's power; the churches are the user's User Permissions on Church",
	"Governorate Supervisor": "Supervises a governorate; the governorates are the user's User Permissions on Governorate",
	"Diocese Admin": "Runs a diocese; the dioceses are the user's User Permissions on Diocese",
}

# Defaults from the requirements (Rounds 5-11, 8). All editable later in Sunday School Settings.
DEFAULT_CAPABILITIES = {
	"create_student_account": "Class Servant",
	"edit_student_profile": "Class Servant",
	"record_attendance": "Class Servant",
	"record_servant_attendance": "Service Supervisor",  # the servants' own attendance (2026-10-27)
	"award_points": "Class Servant",
	"deduct_points": "Class Servant",
	"publish_announcement": "Class Supervisor",  # supervisors send, each within his own (2026-11-05)
	"view_rankings": "Class Servant",
	"reverse_points": "Class Supervisor",
	"assign_followup": "Class Supervisor",
	"assign_lesson_leader": "Class Supervisor",
	"view_followup_monitor": "Class Supervisor",
	"view_reports": "Class Supervisor",
	"create_servant_account": "Class Supervisor",  # a class supervisor adds class servants to his class (2026-11-07); roles only below his own
	"manage_point_categories": "Service Supervisor",
	"manage_class_points": "Service Supervisor",  # the class's own score: adding and reversing (2026-10-28)
	"manage_competitions": "Service Supervisor",
	"change_student_class": "Service Supervisor",  # over both the old and the new class
	"move_servants": "Service Supervisor",  # add to / take out of a church or service, over where he serves now
	"manage_structure": "Service Supervisor",  # a service supervisor runs his service (2026-11-04)
	"export_contacts": "Church Admin",
	"import_data": "Church Admin",
	"delete_records": "Service Supervisor",
	"manage_devices": "Church Admin",
}


# Common grades for every church (confirmed 2026-10-21). sequence drives ordering and promotion.
# (sequence, stage, Arabic, English) — kept exactly as agreed.
GRADES = [
	(1, "حضانه", "المستوى الأول (KG1)", "KG1"),
	(2, "حضانه", "المستوى الثاني (KG2)", "KG2"),
	(3, "ابتدائي", "الصف الأول الابتدائي", "Primary 1"),
	(4, "ابتدائي", "الصف الثاني الابتدائي", "Primary 2"),
	(5, "ابتدائي", "الصف الثالث الابتدائي", "Primary 3"),
	(6, "ابتدائي", "الصف الرابع الابتدائي", "Primary 4"),
	(7, "ابتدائي", "الصف الخامس الابتدائي", "Primary 5"),
	(8, "ابتدائي", "الصف السادس الابتدائي", "Primary 6"),
	(9, "إعدادي", "الصف الأول الإعدادي", "Preparatory 1"),
	(10, "إعدادي", "الصف الثاني الإعدادي", "Preparatory 2"),
	(11, "إعدادي", "الصف الثالث الإعدادي", "Preparatory 3"),
	(12, "ثانوي", "الصف الأول الثانوي", "Secondary 1"),
	(13, "ثانوي", "الصف الثاني الثانوي", "Secondary 2"),
	(14, "ثانوي", "الصف الثالث الثانوي", "Secondary 3"),
	(15, "جامعة", "سنه اولى جامعه", "University Year 1"),
	(16, "جامعة", "سنه ثانيه جامعه", "University Year 2"),
	(17, "جامعة", "سنه ثالثه جامعه", "University Year 3"),
	(18, "جامعة", "سنه رابعه جامعه", "University Year 4"),
	(19, "جامعة", "سنه خامسه جامعه", "University Year 5"),
	(20, "جامعة", "سنه سادسه جامعه", "University Year 6"),
	(21, "جامعة", "سنه سابعه جامعه", "University Year 7"),
	(22, "خريج", "خريج", "Graduate"),
]


HOME_WORKSPACE = "Sunday School"


def after_install():
	from coptic_sunday_school.language import arabic_for_everyone
	from coptic_sunday_school.telegram import ensure_field as ensure_telegram_field

	ensure_accounts()
	arabic_for_everyone()
	ensure_telegram_field()
	from coptic_sunday_school.accounts import ensure_profile_fields

	ensure_profile_fields()
	ensure_roles()
	ensure_settings()
	ensure_grades()
	ensure_desk_home()
	ensure_mobile_tools()


def after_migrate():
	from coptic_sunday_school.language import ensure_language
	from coptic_sunday_school.telegram import ensure_field as ensure_telegram_field

	ensure_accounts()
	ensure_language()
	ensure_telegram_field()
	from coptic_sunday_school.accounts import ensure_profile_fields

	ensure_profile_fields()
	ensure_roles()
	ensure_settings(only_missing=True)
	ensure_grades()
	ensure_desk_home()
	ensure_mobile_tools()
	from coptic_sunday_school.frappe_grants import sync_everyone

	sync_everyone()  # every assignment's role and place are in Frappe (Frappe leads the permissions)


def ensure_accounts():
	"""Profiles sign in with their e-mail or mobile (accounts.py), and a new login's first sign-in sets its password."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_field

	from coptic_sunday_school.accounts import LOGIN_FLAG

	create_custom_field("User", {
		"fieldname": LOGIN_FLAG, "fieldtype": "Check", "label": "Must choose a password", "insert_after": "enabled",
		"read_only": 1, "no_copy": 1, "description": "The next sign-in accepts any password, then asks for a new one.",
	})
	frappe.db.set_single_value("System Settings", "allow_login_using_mobile_number", 1)
	frappe.db.commit()


def ensure_mobile_tools():
	"""The phone app's default menu (mobile.DEFAULT_TOOLS): missing ones only, so admins' edits stay."""
	from coptic_sunday_school.mobile import ensure_tools

	ensure_tools()
	frappe.db.commit()


def ensure_desk_home():
	"""Sunday School is the app login lands in and every desk user's home workspace
	(only filled where a user hasn't picked their own)."""
	if not frappe.db.exists("Workspace", HOME_WORKSPACE):
		return
	frappe.db.set_single_value("System Settings", "default_app", "coptic_sunday_school")
	frappe.db.sql(
		"""update `tabUser` set default_workspace=%s
		where user_type='System User' and name not in ('Administrator', 'Guest')
		and ifnull(default_workspace, '') = ''""",
		HOME_WORKSPACE,
	)
	# a student's login is a Website User: no desk, so a home workspace sends him to "Not permitted" after signing
	# in (2026-11-03); without one he lands on the website's own page
	frappe.db.sql("""update `tabUser` set default_workspace=null where user_type='Website User' and default_workspace=%s""",
				  HOME_WORKSPACE)
	frappe.clear_cache()
	frappe.db.commit()


def uses_the_desk():
	"""Who the app's tile (hooks.add_to_apps_screen) is for: everyone but Website Users (students sign in on the
	phone; on the web, Frappe sends them to their own account page)."""
	return frappe.get_cached_value("User", frappe.session.user, "user_type") != "Website User"


def default_workspace_for_new_user(doc, method=None):
	"""A new desk user's home is Sunday School; a Website User (a student) has no desk to go to."""
	if doc.get("user_type") == "Website User":
		return
	if not doc.get("default_workspace") and frappe.db.exists("Workspace", HOME_WORKSPACE):
		doc.default_workspace = HOME_WORKSPACE


def ensure_grades():
	"""Create missing grades; never touch ones that exist (System Managers may adjust them)."""
	for sequence, stage, ar, en in GRADES:
		if not frappe.db.exists("Grade", en):
			frappe.get_doc({"doctype": "Grade", "sequence": sequence, "stage": stage,
							"grade_name_ar": ar, "grade_name_en": en}).insert(ignore_permissions=True)
	frappe.db.commit()


# servants and administrators work in the desk (the My class hub, Take Attendance… on their phones' browsers), so
# their logins are System Users; students stay Website Users (Frappe derives user_type from the roles' desk access)
DESK_ROLES = {"SS Administrator", "SS Servant"}


def ensure_roles():
	for role, description in APP_ROLES.items():
		desk = int(role in DESK_ROLES)
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk, "description": description}).insert(
				ignore_permissions=True)
		else:
			frappe.db.set_value("Role", role, "desk_access", desk)


def ensure_settings(only_missing=False):
	"""The capabilities are Frappe permission types on Sunday School Settings (capabilities.py), made here."""
	from coptic_sunday_school.capabilities import ensure_capabilities

	ensure_capabilities()
	frappe.db.commit()

