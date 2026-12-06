app_name = "coptic_sunday_school"
app_title = "Coptic Data Sunday school app"
app_publisher = "Paul Joachim"
app_description = "Coptic Orthodox Sunday School management"
app_email = "bolanabill@gmail.com"
app_license = "MIT"
required_apps = ["frappe"]

# the Coptic Data logo (patches/v0_5/coptic_data_brand.py puts it in Website Settings: navbar, favicon, login)
app_logo_url = "/assets/coptic_sunday_school/images/coptic-data-logo.png"

# the app's tile on the Apps screen; with System Settings default_app it is where login lands
# a student signs in to his own page (www/student.html): his login has no desk
role_home_page = {"SS Student": "student"}

add_to_apps_screen = [{
	"name": "coptic_sunday_school",
	"logo": app_logo_url,
	"title": "Coptic Data Sunday school app",
	"route": "/desk/my-class",  # فصلى is the app's main page (2026-11-02)
	# desk users only: a student (a Website User) signing in is sent to his own page, not to a desk he can't open
	"has_permission": "coptic_sunday_school.install.uses_the_desk",
}]

after_install = "coptic_sunday_school.install.after_install"
after_migrate = "coptic_sunday_school.install.after_migrate"

# pickers follow the form's class (public/js/class_filters.js keeps the same list)
CLASS_FILTERED = (
	"Class Competition", "Class Points", "Follow-up Assignment",
	"Follow-up Review", "Lesson Leader Rotation", "Points Transaction", "Student Achievement",
	"Sunday School Meeting", "Sunday School Servant", "Sunday School Student",
)
doctype_js = {dt: "public/js/class_filters.js" for dt in CLASS_FILTERED}
# a student sheet's students already here: approve their changes, import only the new ones (data_import.py)
doctype_js["Data Import"] = "public/js/data_import.js"

# ---- scope permissions (see permissions.py; tests/test_hooks.py checks this list matches RULES) ----
_scoped = (
	"Diocese", "Governorate", "Church", "Sunday School Service", "Sunday School Class",
	"Sunday School Student", "Sunday School Servant", "Servant Assignment", "Student Enrollment",
	"Sunday School Meeting",
	"Point Category", "Points Transaction", "Class Points", "Student Achievement",
	"Follow-up Assignment", "Follow-up Review", "Visit Plan", "Lesson Leader Rotation", "Sunday School Announcement",
	"Class Competition", "Gift Item", "Gift Request", "Badge", "Student Badge",
)
permission_query_conditions = {
	dt: "coptic_sunday_school.permissions.pqc_" + dt.lower().replace(" ", "_").replace("-", "_") for dt in _scoped
}
has_permission = {dt: "coptic_sunday_school.permissions.has_permission" for dt in _scoped}
has_permission["SS Academic Year"] = "coptic_sunday_school.permissions.has_year_permission"

# ---- audit trail + scope cache ----
_scope_cache = "coptic_sunday_school.permissions.clear_scope_cache"
doc_events = {
	# every published announcement notifies its audience: the bell and the phones (push.py)
	"Sunday School Announcement": {"on_submit": "coptic_sunday_school.push.on_submit"},
	# a profile linked to a login gives it the profile's Frappe role (SS Student / SS Servant), which is what lets the
	# profile count (permissions.student_of / servant_of): unticking the role on the User takes the access away
	"Sunday School Student": {"on_update": "coptic_sunday_school.accounts.give_profile_role"},
	"Sunday School Servant": {"on_update": "coptic_sunday_school.accounts.give_profile_role"},
	"*": {
		# Arabic normalisation: before_insert so names built from fields are normalised too
		"before_insert": "coptic_sunday_school.arabic.normalize_doc",
		"before_validate": ["coptic_sunday_school.arabic.normalize_doc",
							# every mobile saved as +20… (accounts.clean_mobile)
							"coptic_sunday_school.accounts.clean_phones"],
		"after_insert": "coptic_sunday_school.audit.on_insert",
		"on_update": "coptic_sunday_school.audit.on_update",
		"on_submit": "coptic_sunday_school.audit.on_submit",
		"on_cancel": "coptic_sunday_school.audit.on_cancel",
		"on_trash": "coptic_sunday_school.audit.on_trash",
	},
	"User": {"before_insert": ["coptic_sunday_school.install.default_workspace_for_new_user",
							   "coptic_sunday_school.language.new_user"],
			 "validate": "coptic_sunday_school.language.on_user_validate",
			 # a login that had to choose its password has one now (accounts.py)
			 "validate_reset_password": "coptic_sunday_school.accounts.on_password_reset",
			 "on_update": ["coptic_sunday_school.accounts.on_user_update", "coptic_sunday_school.frappe_grants.clear_grants_cache",
						   "coptic_sunday_school.frappe_grants.on_user_update"],
			 # one account: deleting a login deletes its student / servant profile (delete_account.py)
			 "on_trash": "coptic_sunday_school.delete_account.on_user_trash",
			 "after_rename": "coptic_sunday_school.accounts.on_user_rename"},
	"Data Import": {"before_validate": "coptic_sunday_school.data_import.before_validate",
					"before_save": "coptic_sunday_school.data_import.before_save"},
	**{dt: {"on_update": _scope_cache, "on_trash": _scope_cache} for dt in (
		"Sunday School Class", "Sunday School Service",
		"Church", "Governorate", "Diocese",
	)},
	# Frappe leads the permissions (frappe_grants.py): an assignment puts the role and the place in Frappe, and a role or place
	# changed on the User / User Permission pages changes the assignments
	"Servant Assignment": {"on_update": [_scope_cache, "coptic_sunday_school.frappe_grants.on_assignment"],
						   "on_trash": _scope_cache, "after_delete": "coptic_sunday_school.frappe_grants.on_assignment_gone"},
	"Custom DocPerm": {"on_update": "coptic_sunday_school.capabilities.clear_cache", "after_insert": "coptic_sunday_school.capabilities.clear_cache",
					   "on_trash": "coptic_sunday_school.capabilities.clear_cache"},
	"User Permission": {"after_insert": ["coptic_sunday_school.frappe_grants.clear_grants_cache",
										 "coptic_sunday_school.frappe_grants.on_user_permission"],
						"on_trash": ["coptic_sunday_school.frappe_grants.clear_grants_cache",
									 "coptic_sunday_school.frappe_grants.on_user_permission_trash"]},
}

# link menus: church in bold under each title; one Arabic font for the whole desk
# ss_ui: the easy screens' shared components (photo cards, chips, bottom sheets…), used by every tab and page;
# ss_people: a student's or servant's sheet and adding them to a class (hub, Structure and People pages)
# Each path carries ?v=<its content hash>: Frappe adds no version to these, so browsers kept the old file after a
# deploy (2026-10-27)
def _versioned(path):
	import hashlib
	import os

	file = os.path.join(os.path.dirname(__file__), "public", path.split("/assets/coptic_sunday_school/", 1)[1])
	try:
		with open(file, "rb") as f:
			return f"{path}?v={hashlib.md5(f.read()).hexdigest()[:10]}"
	except OSError:
		return path


app_include_js = [_versioned(p) for p in ("/assets/coptic_sunday_school/js/ss_lite.js",
										  "/assets/coptic_sunday_school/js/ss_digits.js",
										  "/assets/coptic_sunday_school/js/vendor/material-web.js",
											  "/assets/coptic_sunday_school/js/link_menus.js",
										  "/assets/coptic_sunday_school/js/ss_ui.js",
										  "/assets/coptic_sunday_school/js/ss_people.js",
										  "/assets/coptic_sunday_school/js/ss_report.js",
										  "/assets/coptic_sunday_school/js/ss_shell.js",
										  "/assets/coptic_sunday_school/js/ss_offline.js")]
app_include_css = [_versioned(p) for p in ("/assets/coptic_sunday_school/css/ss_lite.css",
										   "/assets/coptic_sunday_school/css/arabic.css",
										   "/assets/coptic_sunday_school/css/ss_ui.css",
										   "/assets/coptic_sunday_school/css/ss_theme.css",
										   "/assets/coptic_sunday_school/css/ss_report.css")]
web_include_css = [_versioned("/assets/coptic_sunday_school/css/ss_login.css"),
				   _versioned("/assets/coptic_sunday_school/css/ss_lite.css")]
web_include_js = [_versioned("/assets/coptic_sunday_school/js/ss_lite.js"),
				  _versioned("/assets/coptic_sunday_school/js/ss_digits.js"),
				  _versioned("/assets/coptic_sunday_school/js/ss_web.js"),
				  _versioned("/assets/coptic_sunday_school/js/ss_offline.js")]

# the site offline: /sw.js, the service worker that keeps a copy of what was read (offline.py)
page_renderer = ["coptic_sunday_school.offline.ServiceWorker"]

# search input is normalised the same way as stored text ("أحمد" finds "احمد")
override_whitelisted_methods = {
	"frappe.desk.search.search_link": "coptic_sunday_school.arabic.search_link",
	"frappe.desk.search.search_widget": "coptic_sunday_school.arabic.search_widget",
	# church Excel headers match fields after Arabic normalisation (أب الاعتراف → اب الاعتراف)
	"frappe.core.doctype.data_import.data_import.get_preview_from_template":
		"coptic_sunday_school.data_import.get_preview_from_template",
	# repair the .xlsx once more at Start: a file uploaded under older rules may still hold unread pictures
	"frappe.core.doctype.data_import.data_import.form_start_import":
		"coptic_sunday_school.data_import.form_start_import",
	# Forgot password on the sign-in page sends a code to the e-mail, not a link (password_reset.py)
	"frappe.core.doctype.user.user.reset_password": "coptic_sunday_school.password_reset.reset_password",
}

on_session_creation = ["coptic_sunday_school.audit.on_login", "coptic_sunday_school.accounts.forget_profile"]
# a user picks his language on his first sign-in (language.py)
boot_session = ["coptic_sunday_school.language.boot_session",
				# the desk as an app: a bottom bar, and only Sunday School for all but System Managers (desk_shell.py)
				"coptic_sunday_school.desk_shell.boot_session"]


# every student / servant profile is a login: sign-in by e-mail or mobile, any password until the first one is
# chosen, and nothing else until then (accounts.py; the phone's side is in mobile.login / authenticate)
before_login = ["coptic_sunday_school.accounts.before_login"]
before_request = ["coptic_sunday_school.accounts.guard_web", "coptic_sunday_school.desk_shell.keep_out_of_desk",
				  "coptic_sunday_school.demo.guard"]
on_logout = ["coptic_sunday_school.demo.on_logout"]  # demo.py: the frozen demo site notes that the demo account left

# the phone app signs each device in with its own token (mobile.py; SS Device rows can be revoked)
auth_hooks = ["coptic_sunday_school.mobile.authenticate"]

# Sons of Light two-way sync (sol_sync.py): a synced record saved or deleted here is sent there right after the commit
for _dt in ("Sunday School Student", "Sunday School Servant", "Student Enrollment", "Servant Assignment",
			"Sunday School Meeting", "Points Transaction", "Follow-up Review"):
	_ev = doc_events.setdefault(_dt, {})
	for _method in ("on_update", "on_trash"):
		_cur = _ev.get(_method) or []
		_ev[_method] = (_cur if isinstance(_cur, list) else [_cur]) + ["coptic_sunday_school.sol_sync.push_soon"]
for _dt in ("Sunday School Student", "Sunday School Servant"):  # deleted here: out of his classes there, records gone
	_cur = doc_events[_dt].get("on_trash")
	doc_events[_dt]["on_trash"] = (_cur if isinstance(_cur, list) else [_cur]) + ["coptic_sunday_school.sol_sync.person_deleted"]
del _dt, _ev, _method, _cur

scheduler_events = {
	# announcements published for later notify when their time comes (push.py)
	"cron": {"*/10 * * * *": ["coptic_sunday_school.sol_sync.scheduled"],  # both apps compared every 10 minutes
			 "*/5 * * * *": ["coptic_sunday_school.push.send_due",
					  "coptic_sunday_school.follow_up.doctype.lesson_leader_excuse.lesson_leader_excuse.tick",
					  "coptic_sunday_school.follow_up.lesson_prep.remind",
					  "coptic_sunday_school.follow_up.visit_plan.remind",
					  "coptic_sunday_school.follow_up.birthday.remind"]},
	"hourly": ["coptic_sunday_school.telegram.keep_connected"],  # the bot's webhook, if a save missed Telegram
	"daily": [
		"coptic_sunday_school.tasks.refresh_assignment_status",
		"coptic_sunday_school.sol_import.fill_names",
		"coptic_sunday_school.frappe_grants.sync_everyone",
		"coptic_sunday_school.communication.doctype.class_competition.class_competition.refresh_competition_status",
	],
	"weekly": ["coptic_sunday_school.sol_places.weekly"],  # Sons of Light's countries, states and grades, again
}

# the student form's place lists as Sons of Light's (sol_places): a state's cities and a city's areas are read from it
# the first time they are opened
standard_queries = {
	"Country": "coptic_sunday_school.sol_places.countries",
	"Governorate": "coptic_sunday_school.sol_places.states",
	"City": "coptic_sunday_school.sol_places.cities",
	"Area": "coptic_sunday_school.sol_places.areas",
}

# Users of this app never use Desk; the custom web + Flutter UI talk to whitelisted APIs.

del _scoped, _scope_cache

# ended assignments / enrollments show in the profile's Activity (timeline.py); the profile lists only current ones
additional_timeline_content = {
	"Sunday School Servant": ["coptic_sunday_school.timeline.servant_history"],
	"Sunday School Student": ["coptic_sunday_school.timeline.student_history"],
}
