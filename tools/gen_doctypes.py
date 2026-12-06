#!/usr/bin/env python3
"""Scaffold the coptic_sunday_school DocTypes from one compact spec.

Run once (or again after editing the spec) from the repo root:
    python3 server/tools/gen_doctypes.py
It rewrites each DocType's .json and creates missing controller/test stubs.
Controllers that already exist are never overwritten.
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "coptic_sunday_school"
STAMP = "2026-10-21 12:00:00.000000"

AUTHORITY_ROLES = "Class Servant\nClass Supervisor\nService Supervisor\nChurch Admin\nPriest\nGovernorate Supervisor\nDiocese Admin"
# the phone app's tool menu (coptic_sunday_school.mobile draws each icon / colour / screen)
TOOL_CATEGORIES = "Daily\nReports\nPeople\nCompetitions\nStructure\nAdministration\nAccount"
TOOL_SCREENS = "\nattendance\nfollow_up\nlesson_leaders\nannouncements\ncompetitions\nmy_profile\ndevices"
TOOL_ICONS = "\n".join([
	"apps", "home", "how_to_reg", "event", "event_available", "star", "stars", "groups", "person", "badge", "school",
	"class", "church", "account_tree", "map", "calendar_month", "campaign", "emoji_events", "military_tech",
	"workspace_premium", "label", "phone_in_talk", "record_voice_over", "assignment_ind", "edit_note", "fact_check",
	"bar_chart", "insights", "table_chart", "contact_phone", "person_off", "settings", "history", "manage_accounts",
	"devices", "add_circle", "swap_vert", "folder", "description", "notifications", "qr_code", "cross",
])
TOOL_COLORS = "Green\nTeal\nBlue\nIndigo\nPurple\nPink\nRed\nOrange\nAmber\nBrown\nGray"
ASSIGNMENT_ROLES = "Church Servant\nService Servant\n" + AUTHORITY_ROLES
SCOPE_TYPES = "Diocese\nGovernorate\nChurch\nService\nClass"
ATTENDANCE = "Present\nAbsent\nExcused\nLate"
WEEKDAYS = "Saturday\nSunday\nMonday\nTuesday\nWednesday\nThursday\nFriday"
CAPABILITIES = "\n".join([
	"create_servant_account", "create_student_account", "edit_student_profile",
	"record_attendance", "record_servant_attendance",
	"award_points", "deduct_points", "reverse_points", "manage_point_categories", "manage_class_points",
	"assign_followup", "view_followup_monitor", "assign_lesson_leader",
	"publish_announcement", "manage_competitions", "view_rankings",
	"change_student_class", "move_servants", "manage_structure",
	"view_reports", "export_contacts", "import_data", "delete_records",
	"manage_devices",
])


# ---------- field helpers ----------

def f(fieldname, fieldtype, label=None, options=None, **kw):
	d = {"fieldname": fieldname, "fieldtype": fieldtype}
	if label is None and fieldtype not in ("Column Break",):
		label = fieldname.replace("_", " ").title()
	if label:
		d["label"] = label
	if options is not None:
		d["options"] = options
	for k, v in kw.items():
		d[k] = (1 if v is True else 0) if isinstance(v, bool) else v
	return d


def sb(name, label=None, **kw):
	return f(name, "Section Break", label or "", **kw)


def tb(name, label, **kw):
	return f(name, "Tab Break", label, **kw)


def cb(name):
	return f(name, "Column Break")


def link(fieldname, doctype, label=None, **kw):
	return f(fieldname, "Link", label, doctype, **kw)


def fetched(fieldname, doctype, source, label=None, **kw):
	"""Read-only denormalised copy, used for scope filters and reports."""
	return link(fieldname, doctype, label, fetch_from=source, read_only=True, search_index=True, **kw)


def status(options, default, **kw):
	return f("status", "Select", "Status", options, default=default, in_list_view=True, in_standard_filter=True, **kw)


def sol_id(label="Sons of Light ID"):
	"""External id that pins this record to its Sons of Light row, so the sync matches 1:1 and never
	duplicates. Set by the sync only; Sons of Light stays the source of truth and is never written to."""
	return f("sol_id", "Data", label, unique=True, read_only=True, no_copy=True, search_index=True,
			 description="Set by the Sons of Light sync — do not edit")


def scope_chain(src, levels=("grade", "service", "church", "governorate", "diocese")):
	"""Copy the org chain (grade → diocese) from a linked Class/Service/etc."""
	dts = {
		"grade": "Grade", "service": "Sunday School Service", "church": "Church",
		"governorate": "Governorate", "diocese": "Diocese",
	}
	return [fetched(l, dts[l], f"{src}.{l}", in_standard_filter=(l in ("service", "church"))) for l in levels]


def person_name(after=()):
	"""The name in four parts, the first three required (people.set_person_name); the full name is made from them,
	or split into them when an import gives only the full name. `after`: sections between the names and the rest."""
	return [
		sb("sb_name", "Name"),  # the four in one row
		f("first_name", "Data", "First Name", in_global_search=True),
		cb("cb_name_1"),
		f("second_name", "Data", "Second Name"),
		cb("cb_name_2"),
		f("third_name", "Data", "Third Name"),
		cb("cb_name_3"),
		f("fourth_name", "Data", "Fourth Name"),
		*after,
		sb("sb_id"),
		# made from the four names (person.set_person_name): shown in lists, links and titles, never typed, so not
		# on the form, where it would repeat the names above
		f("full_name", "Data", "Name", hidden=1, in_list_view=True, in_global_search=True),
	]


def life_sections(extra_more=()):
	"""The church life and more of the church's people Excel (students and servants share one template), as
	collapsible sections of the Details tab (the family is in contact_tab). Labels are the headers, Arabic normalised, so Data Import maps them
	by itself; `extra_more` closes the "More" section."""
	return [
		sb("sb_church", "Church life", collapsible=1),
		f("church_membership_id", "Data", "Church Membership ID", search_index=True),
		f("deacon", "Data", "شماس", description="Deacon rank, or empty"),
		f("confession_father", "Data", "اب الاعتراف", permlevel=1),
		f("followup_servant", "Data", "خادم الافتقاد", description="As written in the church records; assignments do the actual follow-up"),
		cb("cb_church"),
		f("other_churches", "Small Text", "كنائس اخرى"),
		f("other_services", "Small Text", "خدمات اخرى"),
		sb("sb_more", "More", collapsible=1),
		f("school_or_college", "Data", "مدرسه/كليه"),
		f("hobbies", "Small Text", "هوايات"),
		cb("cb_more"),
		*extra_more,
		f("notes", "Small Text", "ملاحظات", permlevel=1),
	]


def dashboard_blocks():
	"""The Connections tab's Activity, Stats and links as fields (asked for on 2026-10-27), so Customize Form can move
	or hide each; public/js/ss_ui.js draws them and moves Frappe's links into theirs."""
	shown = "eval:!doc.__islocal"
	return [
		sb("sb_activity", "Activity", collapsible=1, collapsible_depends_on="eval:1", depends_on=shown),
		f("activity_html", "HTML", "Activity chart"),
		sb("sb_stats", "Stats", collapsible=1, collapsible_depends_on="eval:1", depends_on=shown),
		f("stats_html", "HTML", "Stats"),
		cb("cb_stats"),
		f("competitions_html", "HTML", "Competitions"),
		# Frappe's links to his records, moved into this field (no heading on the form, as before)
		sb("sb_links", depends_on=shown),
		f("links_html", "HTML", "Attendance, Points and Follow-up links"),
	]


def activity_block():
	"""Just the Activity (the Servant's Connections tab), as a field like the Student's."""
	return dashboard_blocks()[:2]


def chained(fieldname, doctype, label, parent=None, parent_field=None, **kw):
	"""A place / grade list as Sons of Light's form has it: each one lists only the rows of the one above it
	(link_filters, read by the desk, the sheets and the app alike)."""
	if parent:
		kw["link_filters"] = json.dumps([[doctype, parent_field or parent, "=", f"eval:doc.{parent}"]])
	return link(fieldname, doctype, label, **kw)


def sol_address():
	"""Where he lives, as on Sons of Light's Add Student form (2026-11-23): Country → State → City → Area chosen from
	its lists, then the address (15 letters at least), Address 2, the postal code, a landmark and his location."""
	return [
		sb("sb_address", "Address"),
		link("country", "Country", "Country", link_filters=json.dumps([["Country", "sol_id", "is", "set"]])),
		chained("state", "Governorate", "State", "country"),
		chained("city", "City", "City", "state"),
		chained("area", "Area", "Area", "city"),
		cb("cb_address_1"),
		f("address", "Small Text", "Address", description="At least 15 letters, as Sons of Light asks"),
		f("address_line_2", "Data", "Address 2"),
		f("postal_code", "Data", "Zip/Postal Code"),
		f("location_hints", "Data", "Landmark"),
		f("latitude", "Float", "Latitude", precision="7"),
		f("longitude", "Float", "Longitude", precision="7"),
	]


def contact_tab(sol=False):
	"""As ERPNext's Address & Contacts tab: how to reach him (the e-mail is his login) and his family, then where he
	lives. `sol`: the Sons of Light form's fields (a student's), with its phone number, user name and address."""
	return [
		tb("tab_contact", "Contact"),
		sb("sb_contact", "Contact Details"),
		f("mobile", "Data", "Mobile", "Phone", description="He can also sign in with it"),
		*([f("land_line", "Data", "Phone Number", "Phone")] if sol else []),
		cb("cb_contact"),
		f("email", "Data", "E-mail", "Email", depends_on="eval:!doc.no_email",
		  description="The login: the password is sent here. Without it there is no login"),
		f("no_email", "Check", "Has no e-mail", description="Signs in with his mobile, if he has one"),
		*([f("user_name", "Data", "User Name", depends_on="eval:doc.no_email",
			 description="Sons of Light's name for an account with no e-mail (made from his name when empty)")] if sol else []),
		cb("cb_contact_2"),
		f("facebook", "Data", "Facebook", "URL"),
		# his family is how he is reached too: in the Contact card (asked for on 2026-10-27), a column each
		sb("sb_family", "Family"),
		f("father_name", "Data", "Father Name"),
		f("father_mobile", "Data", "Father Mobile", "Phone"),
		f("father_email", "Data", "Father E-mail", "Email"),
		cb("cb_family_1"),
		f("mother_name", "Data", "Mother Name"),
		f("mother_mobile", "Data", "Mother Mobile", "Phone"),
		f("mother_email", "Data", "Mother E-mail", "Email"),
		cb("cb_family_2"),
		f("parent_name", "Data", "Parent Name"),
		f("parent_mobile", "Data", "Parent Mobile", "Phone"),
		f("parent_email", "Data", "Parent E-mail", "Email"),
		sb("sb_family_2"),
		f("siblings", "Small Text", "اخوه و اخوات"),
		cb("cb_family_3"),
		f("spouse_name", "Data", "الزوج او الزوجه"),
		cb("cb_family_4"),
		f("marriage_date", "Date", "تاريخ الزواج"),
		*(sol_address() if sol else [
			sb("sb_address", "Address"),
			f("address", "Small Text", "Address"),
			cb("cb_address_1"),
			f("area", "Data", "Area"),
			f("city", "Data", "City"),
			cb("cb_address_2"),
			f("state", "Data", "State"),
			link("country", "Country", "Country"),
		]),
	]


# ---------- permission presets ----------

FULL = dict(read=1, write=1, create=1, delete=1, report=1, export=1, print=1, email=1, share=1, **{"import": 1})


def perms(servant=None, student=None, admin_full=True, extra=None, submit_full=False):
	full = dict(FULL, submit=1, cancel=1, amend=1) if submit_full else FULL  # submittable: admins also submit/cancel/amend
	rows = [dict(role="System Manager", **full)]
	if admin_full:
		rows.append(dict(role="SS Administrator", **full))
	if servant:
		rows.append(dict(role="SS Servant", **servant))
	if student:
		rows.append(dict(role="SS Student", **student))
	rows.extend(extra or [])
	return rows


R = dict(read=1)
RW = dict(read=1, write=1, create=1, report=1, print=1)
RWS = dict(read=1, write=1, create=1, submit=1, cancel=1, report=1, print=1)


# ---------- the spec ----------
# module -> list of doctypes. Each doctype: name, fields, and options.

SPEC = {
	"Church Structure": [
		# --- Geographic tree (Sons of Light): Country → State → City → Area → Church. "Governorate" is the
		# state level and "Diocese" the eparchy; both are renamed to Sons of Light's terms in a later patch,
		# so these keep Sons of Light field names (state, country) already, and the rename only aligns the
		# doctype names to them. ---
		dict(name="Country", autoname="field:country_name", title_field="country_name", fields=[
			f("country_name", "Data", reqd=True, unique=True, in_list_view=True),
			sol_id(),
			f("is_active", "Check", default="1", in_list_view=True),
		], perms=perms(servant=R, student=R)),
		dict(name="Diocese", autoname="field:diocese_name", title_field="diocese_name", fields=[
			f("diocese_name", "Data", reqd=True, unique=True, in_list_view=True),
			f("bishop_name", "Data"),
			sol_id("Sons of Light eparchy ID"),
			f("is_active", "Check", default="1", in_list_view=True),
			f("description", "Small Text"),
		], perms=perms(servant=R, student=R)),
		dict(name="Governorate", autoname="format:GOV-{####}", title_field="governorate_name", fields=[
			f("governorate_name", "Data", reqd=True, in_list_view=True),
			link("diocese", "Diocese", reqd=True, in_list_view=True, in_standard_filter=True),
			link("country", "Country", in_standard_filter=True),
			sol_id("Sons of Light state ID"),
			f("is_active", "Check", default="1"),
		], perms=perms(servant=R, student=R)),
		dict(name="City", autoname="format:CITY-{#####}", title_field="city_name", fields=[
			f("city_name", "Data", reqd=True, in_list_view=True),
			link("state", "Governorate", reqd=True, in_list_view=True, in_standard_filter=True),
			fetched("country", "Country", "state.country"),
			sol_id(),
			f("is_active", "Check", default="1"),
		], perms=perms(servant=R, student=R)),
		dict(name="Area", autoname="format:AREA-{#####}", title_field="area_name", fields=[
			f("area_name", "Data", reqd=True, in_list_view=True),
			link("city", "City", reqd=True, in_list_view=True, in_standard_filter=True),
			fetched("state", "Governorate", "city.state"),
			fetched("country", "Country", "city.country"),
			sol_id(),
			f("is_active", "Check", default="1"),
		], perms=perms(servant=R, student=R)),
		dict(name="Church", autoname="format:CH-{####}", title_field="church_name", search_fields="church_code,city", fields=[
			f("church_name", "Data", reqd=True, in_list_view=True),
			f("church_code", "Data", unique=True, description="Short unique code, e.g. MALAK-MANS"),
			link("governorate", "Governorate", reqd=True, in_list_view=True, in_standard_filter=True),
			fetched("diocese", "Diocese", "governorate.diocese"),
			f("is_active", "Check", default="1"),
			sb("sb_geo", "Location"),
			link("area", "Area", in_standard_filter=True, description="Country → State → City → Area, filled from here"),
			fetched("city", "City", "area.city"),
			cb("cb_geo"),
			fetched("state", "Governorate", "area.state"),
			fetched("country", "Country", "area.country"),
			sb("sb_contact_ch", "Contact & status"),
			f("phone", "Data", options="Phone"),
			f("timezone", "Data", default="Africa/Cairo"),
			f("language", "Data", default="Arabic"),
			cb("cb_ch_2"),
			f("church_status", "Select", "Status", options="Active\nPending\nInactive", default="Active", in_standard_filter=True),
			f("users_limit", "Int", description="Max accounts, from Sons of Light"),
			sol_id(),
			sb("sb_more_ch", "More", collapsible=1),
			f("logo", "Attach Image"),
			f("address", "Small Text"),
		], image_field="logo", perms=perms(servant=R, student=R)),
		dict(name="Activity Type", autoname="field:type_name", title_field="type_name", fields=[
			f("type_name", "Data", reqd=True, unique=True, in_list_view=True, description="e.g. Sunday School"),
			sol_id(),
			f("is_active", "Check", default="1"),
		], perms=perms(servant=R, student=R)),
		dict(name="Sunday School Service", autoname="format:SVC-{#####}", title_field="service_name", fields=[
			f("service_name", "Data", reqd=True, in_list_view=True, description="e.g. Primary, Preparatory"),
			link("church", "Church", reqd=True, in_list_view=True, in_standard_filter=True),
			fetched("governorate", "Governorate", "church.governorate"),
			fetched("diocese", "Diocese", "church.diocese"),
			link("activity_type", "Activity Type", in_standard_filter=True),
			f("sequence", "Int", default="0"),
			f("is_active", "Check", default="1"),
			sol_id(),
			sb("sb_meetings", "Meeting days"),
			f("meeting_days", "Table", "Meeting Days", "Service Meeting Day"),
			f("description", "Small Text"),
		], perms=perms(servant=R, student=R)),
		dict(name="Service Meeting Day", istable=True, fields=[
			f("weekday", "Select", options=WEEKDAYS, reqd=True, in_list_view=True),
			f("start_time", "Time", in_list_view=True),
			f("end_time", "Time", in_list_view=True),
		]),
		dict(name="Grade System", autoname="field:system_name", title_field="system_name", fields=[
			f("system_name", "Data", reqd=True, unique=True, in_list_view=True, description="e.g. Egyptian Educational System"),
			sol_id(),
			f("is_active", "Check", default="1"),
		], perms=perms(servant=R, student=R)),
dict(name="Grade", autoname="field:grade_name_en", title_field="grade_name_ar", sort_field="sequence", sort_order="ASC",
			search_fields="grade_name_en,stage", fields=[
			f("sequence", "Int", reqd=True, unique=True, in_list_view=True, description="Fixed order; promotion follows it"),
			f("stage", "Data", reqd=True, in_list_view=True, in_standard_filter=True),
			f("grade_name_ar", "Data", "Grade (Arabic)", reqd=True, in_list_view=True),
			f("grade_name_en", "Data", "Grade (English)", reqd=True, unique=True, in_list_view=True),
			link("grade_system", "Grade System", in_standard_filter=True),
			sol_id(),
		], perms=[dict(role="System Manager", **FULL), dict(role="SS Administrator", read=1, report=1, export=1, print=1),
				  dict(role="SS Servant", read=1), dict(role="SS Student", read=1)]),
		dict(name="Sunday School Class", autoname="format:CLS-{#####}", title_field="class_name", search_fields="grade,service", sort_field="sequence", sort_order="ASC", fields=[
			f("class_name", "Data", reqd=True, in_list_view=True, description="e.g. الصف الأول – فصل أ"),
			link("service", "Sunday School Service", reqd=True, in_list_view=True, in_standard_filter=True),
			link("grade", "Grade", reqd=True, in_list_view=True, in_standard_filter=True),
			f("sequence", "Int", fetch_from="grade.sequence", read_only=True, description="Set by the system from the grade"),
			fetched("church", "Church", "service.church", in_standard_filter=True),
			fetched("governorate", "Governorate", "service.governorate"),
			fetched("diocese", "Diocese", "service.diocese"),
			link("academic_year", "SS Academic Year"),
			f("is_active", "Check", default="1"),
			sol_id(),
			tb("tab_points", "Points rules"),
			f("weekly_points_limit", "Int", default="0", description="Max manual points a student can get in this class per week. 0 = no limit."),
			f("points_per_attendance", "Int", default="0"),
			cb("cb_points"),
			f("streak_length", "Int", default="0"),
			f("streak_bonus_points", "Int", default="0"),
			tb("tab_followup", "Follow-up & lesson leader"),
			sb("sb_lesson_leaders", "Lesson leaders and follow-up"),
			f("lesson_leaders_html", "HTML", "Lesson leaders and follow-up"),
		], perms=perms(servant=R, student=R)),
		dict(name="SS Academic Year", autoname="field:year_name", title_field="year_name", fields=[
			f("year_name", "Data", reqd=True, unique=True, in_list_view=True, description="e.g. 2026-2027"),
			f("start_date", "Date", reqd=True, in_list_view=True),
			f("end_date", "Date", reqd=True, in_list_view=True),
			f("is_current", "Check", default="0", in_list_view=True),
		], perms=perms(servant=R, student=R)),
	],

	"People": [
		# Labels = the church's Excel headers (Arabic normalised), so Data Import maps every column by itself.
		dict(name="Sunday School Student", autoname="format:STU-{######}", title_field="full_name",
			search_fields="full_name,mobile,email,church_membership_id", image_field="student_image", fields=[
			# under his name, where he is: church, service and class, read only, with Edit opening the Enrollments tab
			# (asked for on 2026-10-27; sunday_school_student.js draws it)
			*person_name(after=[sb("sb_places", depends_on="eval:!doc.__islocal"),
								f("places_html", "HTML", "Church, Service and Class")]),
			f("gender", "Select", "Gender", "\nMale\nFemale", in_list_view=True, in_standard_filter=True),
			f("date_of_birth", "Date", "Date of Birth"),
			f("national_id", "Data", "National ID", search_index=True),
			cb("cb_id"),
			f("student_image", "Attach Image", "Student Image"),
			f("status", "Select", options="Active\nInactive", default="Active", in_list_view=True, in_standard_filter=True),
			f("inactive_since", "Date", depends_on="eval:doc.status=='Inactive'"),
			f("user", "Link", "Login account", "User", read_only=True, no_copy=True),
			sol_id(),
			sb("sb_class", "Sunday School"),
			# where he is enrolled now, the grade and the service and church above: kept from his active enrollments
			# (sunday_school_student.sync_places), so only a new profile (or an import) chooses the class here; after
			# that the Enrollments tab shows and changes them
			f("classes", "Table MultiSelect", "Sunday School Class", "Student Class", depends_on="eval:doc.__islocal",
			  mandatory_depends_on="eval:doc.__islocal", description="He is enrolled in it; later changes are made in the Enrollments tab"),
			link("grade", "Grade", "Grade /Academic Year", hidden=1, in_standard_filter=True, description="Filled from the class when empty"),
			# his school year, as on Sons of Light: the educational system, then a grade of it (2026-11-23)
			link("educational_system", "Grade System", "Educational system"),
			chained("school_grade", "Grade", "School grade", "educational_system", "grade_system", in_standard_filter=True),
			cb("cb_class"),
			f("services", "Table MultiSelect", "Sunday School Service", "Student Service", read_only=True, hidden=1),
			f("churches", "Table MultiSelect", "Church", "Student Church", read_only=True, hidden=1),
			*life_sections(extra_more=[
				f("qr_code", "Data", "QR Code", unique=True, no_copy=True,
				  description="Kept from the church's existing cards; generated only when empty"),
			]),
			*contact_tab(sol=True),
			tb("tab_enrollments", "Enrollments"),
			f("enrollments_html", "HTML", "Enrollments"),
		], connections=dashboard_blocks(), perms=perms(servant=dict(RW), student=R, extra=[
			dict(role="SS Servant", permlevel=1, read=1, write=1),
			dict(role="SS Administrator", permlevel=1, read=1, write=1),
			dict(role="System Manager", permlevel=1, read=1, write=1),
		])),
		dict(name="Sunday School Servant", autoname="format:SVT-{######}", title_field="full_name",
			connections=dashboard_blocks(),
			search_fields="full_name,mobile,email,church_membership_id", image_field="servant_image", fields=[
			*person_name(),
			f("title", "Select", "Title", "\nMr\nMrs\nالاب\nالقمص\nالقس\nالاسقف", description="Mr for a man, Mrs for a woman, until set"),
			f("gender", "Select", "Gender", "\nMale\nFemale", in_list_view=True),
			f("date_of_birth", "Date", "Date of Birth"),
			cb("cb_id"),
			f("servant_image", "Attach Image", "Servant Image"),
			f("status", "Select", options="Active\nInactive", default="Active", in_list_view=True, in_standard_filter=True),
			f("inactive_since", "Date", depends_on="eval:doc.status=='Inactive'"),
			f("user", "Link", "Login account", "User", unique=True, read_only=True, no_copy=True),
			sol_id(),
			*life_sections(extra_more=[link("grade", "Grade", "Grade /Academic Year")]),
			tb("tab_sunday_school", "Sunday School"),
			# where he serves now, kept from his assignments (sunday_school_servant.sync_places); an import fills
			# them once and they become his first assignments, church → service → class
			f("churches", "Table MultiSelect", "Church", "Servant Church", read_only=True,
			  description="From his assignments below"),
			cb("cb_places_1"),
			f("services", "Table MultiSelect", "Sunday School Service", "Servant Service", read_only=True),
			cb("cb_places_2"),
			f("classes", "Table MultiSelect", "Class", "Servant Class", read_only=True),
			sb("sb_assignments", "Assignments"),
			f("assignments_html", "HTML", "Assignments"),
			sb("sb_roles", "Login & roles"),
			f("roles_html", "HTML", "Roles"),
			*contact_tab(),
		], perms=perms(servant=R, extra=[
			dict(role="SS Servant", write=1),  # whose profile is checked in permissions.may_manage_servant: his own, or his servants
			dict(role="SS Administrator", permlevel=1, read=1, write=1),
			dict(role="System Manager", permlevel=1, read=1, write=1),
		])),
		*[dict(name=f"{who} {label}", istable=True, fields=[link(fn, dt, label, reqd=True, in_list_view=True)])
		  for who in ("Servant", "Student")
		  for fn, dt, label in (("church", "Church", "Church"), ("service", "Sunday School Service", "Service"),
								("class", "Sunday School Class", "Class"))],
		dict(name="Student Enrollment Tool", issingle=True, fields=[
			link("from_class", "Sunday School Class", "From class", reqd=True),
			f("enrollment_date", "Date", "Move on", reqd=True, default="Today"),
			cb("cb_1"),
			link("to_class", "Sunday School Class", "To class", reqd=True,
				 description="Suggested: the next grade's class in the same service"),
			sb("sb_students", "Students"),
			f("students", "Table", "Students", "Student Enrollment Tool Student",
			  description="Get Students fills this; untick anyone who stays"),
		], perms=[dict(role=r, read=1, write=1, create=1) for r in ("System Manager", "SS Administrator", "SS Servant")]),
		dict(name="Student Enrollment Tool Student", istable=True, fields=[
			f("move", "Check", "Move", default="1", in_list_view=True, columns=1),
			link("student", "Sunday School Student", reqd=True, in_list_view=True, read_only=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True, in_list_view=True),
		]),
		dict(name="Student Enrollment", autoname="format:ENR-{YYYY}-{######}", title_field="student_name", fields=[
			link("student", "Sunday School Student", reqd=True, in_list_view=True, search_index=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True, in_list_view=True),
			# like a servant: a student joins a church, then a service in it, then a class in that (student_enrollment.py)
			f("level", "Select", "Level", "Church\nService\nClass", reqd=True, default="Class", in_list_view=True,
			  in_standard_filter=True),
			link("class", "Sunday School Class", in_list_view=True, in_standard_filter=True, search_index=True,
				 depends_on="eval:doc.level=='Class'", mandatory_depends_on="eval:doc.level=='Class'"),
			link("service", "Sunday School Service", in_standard_filter=True, search_index=True,
				 read_only_depends_on="eval:doc.level!='Service'", mandatory_depends_on="eval:doc.level=='Service'"),
			link("church", "Church", in_standard_filter=True, search_index=True,
				 read_only_depends_on="eval:doc.level!='Church'", mandatory_depends_on="eval:doc.level=='Church'"),
			link("grade", "Grade", read_only=True, search_index=True),
			link("governorate", "Governorate", read_only=True, search_index=True),
			link("diocese", "Diocese", read_only=True, search_index=True),
			cb("cb_1"),
			link("academic_year", "SS Academic Year", fetch_from="class.academic_year", fetch_if_empty=True),
			f("start_date", "Date", reqd=True, default="Today"),
			f("end_date", "Date"),
			status("Active\nCompleted\nPromoted\nTransferred\nWithdrawn", "Active"),
			link("previous_enrollment", "Student Enrollment", read_only=True),
			f("end_reason", "Small Text"),
		], perms=perms(servant=dict(read=1), admin_full=False,
					   extra=[dict(role="SS Administrator", read=1, report=1, export=1)])),
		dict(name="Servant Assignment", autoname="format:ASG-{######}", title_field="servant_name", fields=[
			link("servant", "Sunday School Servant", reqd=True, in_list_view=True),
			f("servant_name", "Data", fetch_from="servant.full_name", read_only=True, in_list_view=True),
			f("user", "Link", "User", "User", fetch_from="servant.user", read_only=True, search_index=True),
			f("assignment_role", "Select", "Role", ASSIGNMENT_ROLES, reqd=True, in_list_view=True, in_standard_filter=True),
			f("scope_type", "Select", options=SCOPE_TYPES, read_only=True, in_list_view=True, description="Set from the role"),
			link("scope_doctype", "DocType", hidden=True, read_only=True),
			f("scope_name", "Data", "Scope", reqd=True, in_list_view=True, search_index=True,
			  description="Name of the Class / Service / Church / Governorate / Diocese (checked on save)"),
			cb("cb_1"),
			f("start_date", "Date", reqd=True, default="Today"),
			f("end_date", "Date", description="Last day of service"),
			status("Scheduled\nActive\nCompleted\nMoved\nWithdrawn", "Active", read_only=True, no_copy=True,
				   description="Scheduled / Active follow the dates; how it ended is set when it is ended"),
			f("end_reason", "Small Text", "Reason", no_copy=True),
			f("is_active", "Check", default="1", read_only=True, in_standard_filter=True, description="Computed from the dates"),
			sb("sb_scope", "Resolved scope (for filters)", collapsible=1),
			link("class", "Sunday School Class", read_only=True, search_index=True),
			link("service", "Sunday School Service", read_only=True, search_index=True),
			link("church", "Church", read_only=True, search_index=True),
			link("governorate", "Governorate", read_only=True, search_index=True),
			link("diocese", "Diocese", read_only=True, search_index=True),
		], perms=perms(servant=dict(R))),
	],

	"Attendance": [
		dict(name="Sunday School Meeting", autoname="format:MTG-{YYYY}-{######}", title_field="class", fields=[
			link("class", "Sunday School Class", reqd=True, in_list_view=True, in_standard_filter=True, search_index=True),
			f("meeting_date", "Date", reqd=True, default="Today", in_list_view=True, search_index=True),
			f("start_time", "Time"),
			f("meeting_type", "Select", options="Regular\nSpecial", default="Regular"),
			cb("cb_1"),
			link("lesson_leader", "Sunday School Servant"),
			f("lesson_leader_name", "Data", fetch_from="lesson_leader.full_name", read_only=True),
			f("lesson_topic", "Data"),
			status("Draft\nSubmitted", "Draft", read_only=True, no_copy=True),
			f("submitted_on", "Datetime", read_only=True, no_copy=True),
			link("submitted_by", "User", read_only=True, no_copy=True),
			sol_id(),
			sb("sb_scope", "Scope", collapsible=1),
			*scope_chain("class"),
			sb("sb_students", "Students"),
			f("students", "Table", "Student attendance", "Meeting Student Attendance"),
			sb("sb_servants", "Servants"),
			f("servants", "Table", "Servant attendance", "Meeting Servant Attendance"),
			f("remarks", "Small Text"),
		], perms=perms(servant=dict(RW))),
		dict(name="Meeting Student Attendance", istable=True, fields=[
			link("student", "Sunday School Student", reqd=True, in_list_view=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True, in_list_view=True),
			f("status", "Select", options=ATTENDANCE, default="Present", reqd=True, in_list_view=True),
			f("reason", "Data", in_list_view=True),
		]),
		dict(name="Meeting Servant Attendance", istable=True, fields=[
			link("servant", "Sunday School Servant", reqd=True, in_list_view=True),
			f("servant_name", "Data", fetch_from="servant.full_name", read_only=True, in_list_view=True),
			f("status", "Select", options=ATTENDANCE, default="Present", reqd=True, in_list_view=True),
			f("reason", "Data", in_list_view=True),
		]),
		dict(name="Lesson", autoname="format:LSN-{#####}", title_field="title", fields=[
			f("title", "Data", reqd=True, in_list_view=True, search_index=True),
			f("curriculum", "Data", in_list_view=True, in_standard_filter=True),
			f("sub_curriculum", "Data", in_list_view=True, in_standard_filter=True),
			f("sequence", "Int", "Order in curriculum"),
			cb("cb_1"),
			f("citation", "Data", "Bible reference"),
			f("verse", "Small Text", "Memory verse"),
			f("main_points", "Text", "Main points"),
			f("photo", "Data", "Photo link", options="URL"),
			f("pdf_url", "Data", "PDF link", options="URL"),
			f("pdf_drive_url", "Data", "PDF on Drive", options="URL", description="Our own copy on Google Drive; shown instead of the Sons of Light link"),
			sol_id(),
			sb("sb_links", "Materials"),
			f("links", "Table", "Links", "Lesson Link"),
		], perms=perms(servant=dict(R))),
		dict(name="Lesson Link", istable=True, fields=[
			f("title", "Data", in_list_view=True),
			f("url", "Data", "Link", options="URL", reqd=True, in_list_view=True),
			f("link_type", "Select", options="Google Drive\nYouTube\nImage\nOther", default="Other", in_list_view=True),
		]),
		dict(name="Class Lesson", autoname="format:CLS-{######}", title_field="lesson_title", fields=[
			link("class", "Sunday School Class", reqd=True, in_list_view=True, in_standard_filter=True, search_index=True),
			link("lesson", "Lesson", reqd=True, in_list_view=True),
			f("lesson_title", "Data", fetch_from="lesson.title", read_only=True),
			cb("cb_1"),
			f("lesson_date", "Date", reqd=True, in_list_view=True, search_index=True),
			f("start_time", "Time"),
			f("is_cancelled", "Check"),
			f("links", "Table", "Selected links for this class", "Lesson Link"),
			link("substituted_from", "Lesson", "Replaced lesson", read_only=True, no_copy=True, description="The lesson that was planned here before this one was chosen instead"),
			link("substituted_by", "User", "Replaced by", read_only=True, no_copy=True),
			f("substituted_on", "Datetime", "Replaced on", read_only=True, no_copy=True),
			sol_id(),
			sb("sb_scope", "Scope", collapsible=1),
			*scope_chain("class"),
		], perms=perms(servant=dict(R))),
	],

	"Points": [
		dict(name="Point Category", autoname="format:PCAT-{#####}", title_field="category_name", fields=[
			f("category_name", "Data", reqd=True, in_list_view=True),
			link("service", "Sunday School Service", reqd=True, in_list_view=True, in_standard_filter=True),
			fetched("church", "Church", "service.church"),
			f("default_points", "Int", default="0", in_list_view=True),
			f("is_active", "Check", default="1"),
			f("description", "Small Text"),
		], perms=perms(servant=dict(RW))),
		dict(name="Points Transaction", autoname="format:PTS-{YYYY}-{########}", title_field="student_name", in_create=False, fields=[
			link("student", "Sunday School Student", reqd=True, in_list_view=True, search_index=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True, in_list_view=True),
			link("class", "Sunday School Class", reqd=True, in_standard_filter=True, search_index=True),
			f("transaction_date", "Date", reqd=True, default="Today", in_list_view=True, search_index=True),
			f("points", "Int", reqd=True, in_list_view=True, description="Positive to add, negative to deduct"),
			link("category", "Point Category", hidden=1),  # categories are no longer used (2026-10-26)
			f("reason", "Small Text", description="Optional"),
			cb("cb_1"),
			f("source", "Select", options="Manual\nAttendance\nGroup Award\nCompetition\nCorrection\nImport", default="Manual", in_standard_filter=True),
			link("reference_doctype", "DocType", read_only=True),
			f("reference_name", "Dynamic Link", options="reference_doctype", read_only=True),
			link("reverses", "Points Transaction", read_only=True),
			link("reversed_by", "Points Transaction", read_only=True, no_copy=True),
			link("awarded_by", "User", read_only=True),
			f("balance_before", "Int", read_only=True),
			f("balance_after", "Int", read_only=True),
			sol_id(),
			sb("sb_scope", "Scope", collapsible=1),
			*scope_chain("class"),
		], perms=perms(servant=dict(read=1, create=1, report=1), student=R)),
		dict(name="Class Points", autoname="format:CPT-{YYYY}-{#####}", title_field="class_name", fields=[
			link("class", "Sunday School Class", reqd=True, in_list_view=True, in_standard_filter=True, search_index=True),
			f("class_name", "Data", fetch_from="class.class_name", read_only=True, in_list_view=True),
			f("transaction_date", "Date", reqd=True, default="Today", in_list_view=True, search_index=True),
			f("points", "Int", reqd=True, in_list_view=True, description="The class's own score: positive to add, negative to deduct"),
			link("category", "Point Category", hidden=1),
			f("reason", "Small Text", description="Optional"),
			cb("cb_1"),
			link("reverses", "Class Points", read_only=True),
			link("reversed_by", "Class Points", read_only=True, no_copy=True),
			link("awarded_by", "User", read_only=True, no_copy=True),
			f("balance_after", "Int", "Class total after", read_only=True, no_copy=True, in_list_view=True),
			sb("sb_scope", "Scope", collapsible=1),
			*scope_chain("class"),
		], perms=perms(servant=dict(read=1, create=1, report=1), student=R)),
		dict(name="Achievement", autoname="format:ACH-{#####}", title_field="achievement_name", fields=[
			f("achievement_name", "Data", reqd=True, in_list_view=True),
			link("service", "Sunday School Service", description="Empty = available everywhere"),
			f("icon", "Attach Image"),
			f("is_active", "Check", default="1"),
			f("description", "Small Text"),
			f("criteria", "Small Text"),
		], image_field="icon", perms=perms(servant=dict(R), student=R)),
		dict(name="Student Achievement", autoname="format:SACH-{YYYY}-{######}", title_field="student_name", fields=[
			link("student", "Sunday School Student", reqd=True, in_list_view=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True),
			link("achievement", "Achievement", reqd=True, in_list_view=True),
			link("class", "Sunday School Class", reqd=True),
			f("awarded_on", "Date", default="Today", reqd=True),
			link("awarded_by", "User", read_only=True),
			f("notes", "Small Text"),
			fetched("service", "Sunday School Service", "class.service"),
			fetched("church", "Church", "class.church"),
		], perms=perms(servant=dict(RW), student=R)),
	],

	"Follow-up": [
		dict(name="Follow-up Assignment", autoname="format:FUA-{######}", title_field="student_name", fields=[
			link("class", "Sunday School Class", reqd=True, in_list_view=True, in_standard_filter=True),
			link("student", "Sunday School Student", reqd=True, in_list_view=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True),
			link("servant", "Sunday School Servant", reqd=True, in_list_view=True, in_standard_filter=True),
			f("servant_name", "Data", fetch_from="servant.full_name", read_only=True),
			cb("cb_1"),
			f("start_date", "Date", default="Today"),
			f("end_date", "Date"),
			f("is_active", "Check", default="1"),
			fetched("service", "Sunday School Service", "class.service"),
			fetched("church", "Church", "class.church"),
			sol_id(),
		], perms=perms(servant=dict(RW))),
		dict(name="Follow-up Review", autoname="format:FUR-{YYYY}-{######}", title_field="student_name", fields=[
			link("student", "Sunday School Student", reqd=True, in_list_view=True, search_index=True),
			f("student_name", "Data", fetch_from="student.full_name", read_only=True, in_list_view=True),
			link("class", "Sunday School Class", reqd=True, in_standard_filter=True),
			link("servant", "Sunday School Servant", reqd=True, in_list_view=True, in_standard_filter=True),
			f("servant_name", "Data", fetch_from="servant.full_name", read_only=True),
			cb("cb_1"),
			f("review_date", "Datetime", reqd=True, default="now", in_list_view=True),
			f("contact_method", "Select", options="WhatsApp\nPhone Call\nIn Person\nOther", default="WhatsApp", in_list_view=True),
			f("reached", "Check", "Reached", default="1", description="Unticked: the servant tried but could not reach him"),
			f("period_start", "Date", read_only=True, search_index=True, description="Start of the follow-up period this review counts for"),
			sb("sb_review", "Review"),
			f("review_notes", "Text", reqd=True),
			sb("sb_scope", "Scope", collapsible=1),
			*scope_chain("class"),
			sol_id(),
		], perms=perms(servant=dict(RW))),
		dict(name="Lesson Leader Rotation", autoname="field:class", fields=[
			link("class", "Sunday School Class", reqd=True, unique=True, in_list_view=True),
			fetched("church", "Church", "class.church"),
			f("servants", "Table", "Rotation order", "Lesson Leader Rotation Servant"),
			f("next_index", "Int", default="0", hidden=True, no_copy=True),
			f("upcoming_html", "HTML", "Next lesson leaders"),
		], perms=perms(servant=dict(RW))),
		dict(name="Lesson Leader Rotation Servant", istable=True, fields=[
			link("servant", "Sunday School Servant", reqd=True, in_list_view=True),
			f("servant_name", "Data", fetch_from="servant.full_name", read_only=True, in_list_view=True),
		]),
	],

	"Communication": [
		dict(name="Sunday School Announcement", autoname="format:ANN-{YYYY}-{#####}", title_field="title", fields=[
			f("title", "Data", reqd=True, in_list_view=True),
			f("scope_type", "Select", options=SCOPE_TYPES, reqd=True, default="Class", in_list_view=True),
			link("scope_doctype", "DocType", hidden=True, read_only=True),
			f("scope_name", "Dynamic Link", "Audience", "scope_doctype", reqd=True, in_list_view=True, search_index=True,
			  description="Who sees it: pick the class, service, church… for the level above"),
			cb("cb_1"),
			f("publish_on", "Datetime", default="now"),
			f("expires_on", "Datetime"),
			f("send_push", "Check", "Send push notification", default="1"),
			link("published_by", "User", read_only=True, no_copy=True, description="Set on Submit"),
			link("amended_from", "Sunday School Announcement", "Amended From", read_only=True, no_copy=True, print_hide=True),
			sb("sb_body", ""),
			f("body", "Text Editor", reqd=True),
			f("attachment", "Attach"),
			sb("sb_scope", "Resolved scope", collapsible=1),
			link("class", "Sunday School Class", read_only=True, search_index=True),
			link("service", "Sunday School Service", read_only=True, search_index=True),
			link("church", "Church", read_only=True, search_index=True),
			link("governorate", "Governorate", read_only=True, search_index=True),
			link("diocese", "Diocese", read_only=True, search_index=True),
		], is_submittable=True, perms=perms(servant=dict(RWS, amend=1), student=R, submit_full=True)),
		dict(name="Class Competition", autoname="format:CMP-{YYYY}-{#####}", title_field="title", fields=[
			f("title", "Data", reqd=True, in_list_view=True),
			link("service", "Sunday School Service", reqd=True, in_list_view=True),
			fetched("church", "Church", "service.church"),
			f("metric", "Select", "Competes on", options="Points\nAttendance rate\nFollow-up completion\nManual score", default="Points", reqd=True,
			  description="Points: each class's Class Points in the dates. Attendance rate: its students' attendance. "
						  "Follow-up completion: the servants of these classes compete on following up their students. "
						  "Manual score: you enter each class's score."),
			cb("cb_1"),
			f("start_date", "Date", reqd=True, default="Today"),
			f("end_date", "Date", reqd=True),
			status("Upcoming\nActive\nCompleted", "Upcoming", read_only=True, description="Set from the dates"),
			f("show_to_students", "Check", default="1"),
			f("classes", "Table", "Competing classes", "Class Competition Class",
			  description="All the service's classes are filled in; remove any that don't take part"),
			f("description", "Small Text"),
			sb("sb_standings", "Standings", depends_on="eval:!doc.__islocal"),
			f("standings_html", "HTML"),
		], perms=perms(servant=dict(RW), student=R)),
		dict(name="Class Competition Class", istable=True, fields=[
			link("class", "Sunday School Class", reqd=True, in_list_view=True),
			f("class_name", "Data", fetch_from="class.class_name", read_only=True, in_list_view=True),
			f("manual_score", "Float", in_list_view=True, depends_on="eval:parent.metric=='Manual score'"),
		]),
	],

	"Administration": [
		dict(name="Sunday School Settings", issingle=True, fields=[
			f("week_start_day", "Select", options=WEEKDAYS, default="Saturday"),
			cb("cb_1"),
			sb("sb_students", "Adding a student", description="As Sons of Light's Add Student form, for the whole system. Untick a rule to stop asking for it."),
			f("student_sol_form", "Check", "Ask for all Sons of Light's form asks for", default="1",
			  description="Birth date, educational system and grade, country / state / city / area, and the name of each parent given"),
			f("student_need_mobile", "Check", "Ask for at least one mobile", default="1", description="His own or a parent's"),
			cb("cb_students"),
			f("student_min_address", "Int", "Shortest address (letters)", default="15", description="0: any length"),
			f("student_search_first", "Check", "Search before adding", default="1",
			  description="Look for him by his name and birth date, or his national ID, before the new student form"),
			sb("sb_caps", "Who can do what", description="Minimum assignment role needed, within that person's own scope"),
			f("capabilities", "Table", "Capabilities", "SS Capability Rule"),
			sb("sb_push", "iPhone push (Apple)", description="Enter these yourself — Claude does not fill in the key."),
			f("apns_key", "Attach", "APNs key (.p8 file)", description="Attach the AuthKey_XXXX.p8 file from your Apple Developer account"),
			f("apns_key_id", "Data", "APNs Key ID"),
			f("apns_team_id", "Data", "APNs Team ID"),
			sb("sb_telegram", "Telegram codes", description="The bot that sends sign-in / password codes (telegram.py). Enter these yourself — Claude does not fill in the token."),
			f("telegram_bot_username", "Data", "Bot username", description="e.g. CopticDataBot (without the @)"),
			f("telegram_bot_token", "Password", "Bot token", description="From @BotFather; saving connects the bot to this site"),
			f("apns_topic", "Data", "APNs topic", default="org.copticdata.copticData", description="The app's bundle ID (used when a device does not report its own)"),
		], perms=[dict(role="System Manager", read=1, write=1, create=1, print=1),
				  dict(role="SS Administrator", read=1, write=1, create=1, print=1),
				  dict(role="SS Servant", read=1)]),
		dict(name="Sons Of Light Sync Settings", issingle=True, fields=[
			f("enabled", "Check", description="Turn the Sons of Light sync on or off"),
			cb("cb_1"),
			f("base_url", "Data", "API base URL", description="e.g. https://api.copticsonsoflight.com"),
			sb("sb_auth", "Sons of Light account",
			   description="Your own Sons of Light login, scoped to your church. Enter these yourself here — "
						   "Claude does not fill this in."),
			f("username", "Data", "Username / email"),
			f("password", "Password"),
			cb("cb_auth"),
			f("church_id", "Data", "Church ID", description="The church entity this account is scoped to on Sons of Light"),
			f("client_id", "Data", "OAuth client ID", description="Only if the API rejects login without one (see Test Connection's error)"),
			f("client_secret", "Password", "OAuth client secret"),
			sb("sb_sync", "Sync"),
			f("service_name", "Data", "Service name", default="خدمه ابتدائى بنين",
			  description="Only this service's servants and students are synced"),
			f("sync_direction", "Select", options="Read only (Sons of Light → Coptic Data)\nTwo-way",
			  default="Read only (Sons of Light → Coptic Data)",
			  description="Read only never changes anything on Sons of Light. Two-way keeps both apps the same: an edit on "
						  "either side reaches the other, and when both changed the same thing the newer edit wins."),
			f("max_changes_per_run", "Int", "Max changes per run", default="50",
			  description="The sync refuses to create, update or delete more than this many Sons of Light records in one "
						  "run (the rest wait for the next run) — so a bug here, or bad data in Coptic Data, can't "
						  "bulk-change or bulk-delete their records."),
			link("deleted_class", "Sunday School Class", "Deleted accounts class",
				 description="Deleting a student or servant moves him to this class, in both apps, instead of deleting him; "
							 "deleting him again from this class deletes him for good. Empty: delete deletes."),
			cb("cb_sync"),
			f("last_sync", "Datetime", "Last sync run", read_only=True),
			f("last_sync_status", "Select", options="\nNever run\nOK\nFailed", read_only=True),
			f("last_sync_log", "Long Text", read_only=True),
		], perms=[dict(role="System Manager", read=1, write=1, create=1, print=1),
				  dict(role="SS Administrator", read=1, write=1, create=1, print=1)]),
		# what both apps last agreed on, per synced thing: the base of the three-way merge (sol_sync.py)
		dict(name="Sons Of Light Sync State", autoname="field:key", track_changes=False, fields=[
			f("key", "Data", reqd=True, unique=True, in_list_view=True, read_only=True),
			f("kind", "Select", options="Person\nClasses\nRoles\nAttendance\nPoints\nVisit", in_list_view=True,
			  in_standard_filter=True, read_only=True),
			f("scope", "Data", "Sons of Light class", search_index=True, read_only=True),
			link("ref_doctype", "DocType", "Document type", read_only=True),
			f("ref_name", "Dynamic Link", "Document", options="ref_doctype", read_only=True),
			cb("cb_1"),
			f("synced_at", "Datetime", "Last agreed", in_list_view=True, read_only=True),
			f("last_error", "Small Text", read_only=True),
			sb("sb_snap", "Snapshot", collapsible=1),
			f("snapshot", "Long Text", read_only=True),
		], perms=[dict(role="System Manager", read=1), dict(role="SS Administrator", read=1)]),
		dict(name="SS Capability Rule", istable=True, fields=[
			f("capability", "Select", options=CAPABILITIES, reqd=True, in_list_view=True),
			f("minimum_role", "Select", options=AUTHORITY_ROLES, reqd=True, in_list_view=True),
			f("enabled", "Check", default="1", in_list_view=True),
		]),
		dict(name="SS Audit Log", autoname="autoincrement", in_create=True, track_changes=False, sort_field="creation", fields=[
			f("timestamp", "Datetime", reqd=True, in_list_view=True, read_only=True),
			link("user", "User", in_list_view=True, in_standard_filter=True, read_only=True),
			f("action", "Select", options="Create\nUpdate\nDelete\nSubmit\nCancel\nView\nExport\nImport\nLogin\nPermission Change\nApproval\nRestore",
			  in_list_view=True, in_standard_filter=True, read_only=True),
			link("ref_doctype", "DocType", "Document type", in_list_view=True, in_standard_filter=True, read_only=True),
			f("ref_name", "Data", "Document", in_list_view=True, read_only=True, search_index=True),
			link("church", "Church", read_only=True, in_standard_filter=True),
			f("ip_address", "Data", read_only=True),
			f("summary", "Small Text", read_only=True),
			f("changes", "Code", options="JSON", read_only=True),
		], perms=[dict(role="System Manager", read=1, report=1, export=1),
				  dict(role="SS Administrator", read=1, report=1, export=1)]),
		# the phone app (Coptic Data → الخدمات): one row per signed-in phone, and the menu of tools it shows
		dict(name="SS Device", autoname="hash", title_field="device_name", sort_field="last_seen", in_create=True, fields=[
			link("user", "User", reqd=True, in_list_view=True, in_standard_filter=True, read_only=True, search_index=True),
			f("device_name", "Data", "Device", in_list_view=True, read_only=True),
			f("platform", "Data", in_list_view=True, read_only=True),
			f("app_version", "Data", read_only=True),
			cb("cb_1"),
			f("signed_in_on", "Datetime", read_only=True),
			f("last_seen", "Datetime", in_list_view=True, read_only=True),
			f("last_ip", "Data", "Last IP", read_only=True),
			f("revoked", "Check", in_list_view=True, in_standard_filter=True,
			  description="A revoked phone is signed out at its next request"),
			f("token_hash", "Data", hidden=True, read_only=True, unique=True, no_copy=True),
			# Apple's address of the phone for notifications (push.set_push): the address, its environment (sandbox from
			# Xcode, production from TestFlight / the App Store) and the app's bundle id (Apple's topic)
			f("push_token", "Data", hidden=True, read_only=True, no_copy=True),
			f("push_env", "Data", hidden=True, read_only=True, no_copy=True),
			f("push_topic", "Data", hidden=True, read_only=True, no_copy=True),
		], perms=[dict(role="System Manager", read=1, write=1, delete=1, report=1),
				  dict(role="SS Administrator", read=1, write=1, delete=1, report=1)]),
		dict(name="SS Mobile Tool", autoname="field:tool_key", title_field="label_ar", sort_field="sequence", sort_order="ASC",
			 search_fields="label,label_ar", fields=[
			f("label_ar", "Data", "Label (Arabic)", reqd=True, in_list_view=True),
			f("label", "Data", "Label (English)", reqd=True, in_list_view=True),
			f("category", "Select", options=TOOL_CATEGORIES, reqd=True, in_list_view=True, in_standard_filter=True),
			f("sequence", "Int", default="100", in_list_view=True, description="Order inside its group"),
			cb("cb_1"),
			f("tool_key", "Data", "Key", reqd=True, unique=True, description="Stable id the phones keep their home order by"),
			f("audience", "Select", options="Everyone\nServants\nStudents\nAdministrators", default="Everyone", in_list_view=True,
			  in_standard_filter=True),
			f("enabled", "Check", default="1", in_list_view=True),
			f("pinned", "Check", "On the home screen", description="Shown on the phone's home until the user arranges his own"),
			sb("sb_opens", "What it opens"),
			f("kind", "Select", options="List\nNew\nScreen\nReport", reqd=True, default="List",
			  description="List: the records of a document type. New: a new record form. Screen: a screen built into the app. "
						  "Report: a report with its filters"),
			link("ref_doctype", "DocType", "Document type", depends_on="eval:doc.kind=='List'||doc.kind=='New'"),
			f("screen", "Select", options=TOOL_SCREENS, depends_on="eval:doc.kind=='Screen'"),
			link("report", "Report", depends_on="eval:doc.kind=='Report'"),
			f("filters_json", "Code", "Filters", options="JSON",
			  description='List / New: fixed values, e.g. {"status": "Active"}. Report: its filter fields, e.g. '
						  '[{"fieldname": "class", "fieldtype": "Link", "options": "Sunday School Class"}] '
						  '(a date default may be "Today" or "Today-7")'),
			sb("sb_look", "Look"),
			f("icon", "Select", options=TOOL_ICONS, default="apps"),
			cb("cb_2"),
			f("color", "Select", options=TOOL_COLORS, default="Green"),
			sb("sb_about", ""),
			f("description", "Small Text"),
		], perms=[dict(role="System Manager", **FULL), dict(role="SS Administrator", **FULL)]),
	],
}


NO_IMPORT = {"SS Audit Log", "SS Device"}


# ---------- writers ----------

# ---------- Connections tab (Frappe's <doctype>_dashboard.py, as ERPNext's Customer / Education's Student) ----------
# fieldname: the field in the linked DocTypes (or in one of their child tables) that points here;
# other: DocTypes that use a different field. heatmap: attendance over the last year on the profile.

DASHBOARDS = {
	# the Student's heatmap is its Activity field (dashboard_blocks)
	"Sunday School Student": dict(fieldname="student", groups=[
		# his enrollments: the Enrollments tab
		("Attendance", ["Sunday School Meeting"]),
		("Points", ["Points Transaction"]),  # the class's points: indicator in this tab
		("Follow-up", ["Follow-up Assignment", "Follow-up Review"]),
	]),
	# the Servant's Activity is drawn on his meeting days (ss.show_activity), not Frappe's every-day heatmap
	"Sunday School Servant": dict(fieldname="servant", groups=[
		("Sunday School", ["Servant Assignment", "Lesson Leader Rotation"]),
		("Meetings", ["Sunday School Meeting"]),
		("Follow-up", ["Follow-up Assignment", "Follow-up Review"]),
	]),
	"Sunday School Class": dict(fieldname="class", groups=[
		("People", ["Sunday School Student", "Sunday School Servant", "Student Enrollment", "Servant Assignment"]),
		("Meetings", ["Sunday School Meeting", "Lesson Leader Rotation"]),
		("Points", ["Class Points", "Points Transaction", "Class Competition"]),
		("Follow-up", ["Follow-up Assignment", "Follow-up Review"]),
		("Communication", ["Sunday School Announcement"]),
	]),
	"Sunday School Service": dict(fieldname="service", groups=[
		("Structure", ["Sunday School Class"]),
		("People", ["Sunday School Student", "Sunday School Servant", "Student Enrollment", "Servant Assignment"]),
		("Points", ["Class Points", "Points Transaction", "Class Competition"]),
		("Activity", ["Sunday School Meeting"]),
		("Follow-up & communication", ["Follow-up Assignment", "Follow-up Review", "Sunday School Announcement"]),
	]),
	"Church": dict(fieldname="church", groups=[
		("Structure", ["Sunday School Service", "Sunday School Class"]),
		("People", ["Sunday School Student", "Sunday School Servant", "Servant Assignment"]),
		("Activity", ["Sunday School Meeting", "Sunday School Announcement"]),
	]),
	"Governorate": dict(fieldname="governorate", groups=[
		("Structure", ["Church", "Sunday School Service", "Sunday School Class"]),
		("People", ["Servant Assignment"]),
	]),
	"Diocese": dict(fieldname="diocese", groups=[
		("Structure", ["Governorate", "Church", "Sunday School Service", "Sunday School Class"]),
		("People", ["Servant Assignment"]),
	]),
	"Grade": dict(fieldname="grade", groups=[
		("Classes", ["Sunday School Class"]),
		("People", ["Sunday School Student", "Sunday School Servant", "Student Enrollment"]),
	]),
	"SS Academic Year": dict(fieldname="academic_year", groups=[
		("Classes", ["Sunday School Class", "Student Enrollment"]),
	]),
	"Point Category": dict(fieldname="category", groups=[("Points", ["Points Transaction", "Class Points"])]),
	"Achievement": dict(fieldname="achievement", groups=[("Awarded", ["Student Achievement"])]),
}

DASHBOARD = '''# Generated by server/tools/gen_doctypes.py (DASHBOARDS): the form's Connections tab.
from frappe import _


def get_data():
	return {data}
'''


def dashboard_source(spec):
	parts = [f'"fieldname": "{spec["fieldname"]}"']
	if spec.get("heatmap"):
		parts += ['"heatmap": True', f'"heatmap_message": _("{spec["heatmap"]}")']
	if spec.get("other"):
		parts.append(f'"non_standard_fieldnames": {json.dumps(spec["other"], ensure_ascii=False)}')
	groups = ",\n\t\t\t".join(f'{{"label": _("{label}"), "items": {json.dumps(items)}}}' for label, items in spec["groups"])
	parts.append(f'"transactions": [\n\t\t\t{groups},\n\t\t]')
	return "{\n\t\t" + ",\n\t\t".join(parts) + ",\n\t}"


def scrub(name):
	return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def camel(name):
	"""Frappe's own rule: drop spaces and hyphens, keep case."""
	return name.replace(" ", "").replace("-", "")


def naming_rule(autoname):
	if not autoname:
		return None
	if autoname.startswith("field:"):
		return "By fieldname"
	if autoname.startswith("format:"):
		return "Expression"
	return {"hash": "Random", "autoincrement": "Autoincrement"}.get(autoname)


def doctype_json(module, spec):
	fields = spec["fields"]
	has_tabs = spec["name"] in DASHBOARDS or any(x["fieldtype"] == "Tab Break" for x in fields)
	if has_tabs and fields[0]["fieldtype"] != "Tab Break":
		fields = [tb("tab_details", "Details"), *fields]
	if spec["name"] in DASHBOARDS:
		# as ERPNext's Customer: a last tab that Frappe fills with the linked records, counts and heatmap
		fields = [*fields, tb("tab_connections", "Connections", show_dashboard=1), *spec.get("connections", [])]
	d = {
		"actions": [],
		"creation": STAMP,
		"doctype": "DocType",
		"engine": "InnoDB",
		"field_order": [x["fieldname"] for x in fields],
		"fields": fields,
		"links": [],
		"modified": STAMP,
		"modified_by": "Administrator",
		"module": module,
		"name": spec["name"],
		"owner": "Administrator",
		"row_format": "Dynamic",
		"sort_field": spec.get("sort_field", "creation"),
		"sort_order": spec.get("sort_order", "DESC"),
		"states": [],
	}
	if spec.get("istable"):
		d.update(istable=1, editable_grid=1, permissions=[])
		return d
	d["permissions"] = spec.get("perms", perms())
	d["track_changes"] = 0 if spec.get("track_changes") is False else 1
	if not spec.get("issingle") and spec["name"] not in NO_IMPORT:
		d["allow_import"] = 1  # Excel/CSV via Data Import (admins only: `import` perm is on the admin rows)
	for key in ("autoname", "title_field", "search_fields", "image_field"):
		if spec.get(key):
			d[key] = spec[key]
	if spec.get("autoname"):
		d["naming_rule"] = naming_rule(spec["autoname"])
	if spec.get("title_field"):
		d["show_title_field_in_link"] = 1
	for key in ("issingle", "is_submittable", "in_create"):
		if spec.get(key):
			d[key] = 1
	return d


CONTROLLER = '''# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class {cls}(Document):
	pass
'''

TEST = '''# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.tests import IntegrationTestCase


class Test{cls}(IntegrationTestCase):
	pass
'''


def write_json(path, d):
	"""Keep `modified` unless the definition changed; Frappe only re-syncs when it moves forward."""
	if path.exists():
		old = json.loads(path.read_text())
		if {k: v for k, v in old.items() if k != "modified"} == {k: v for k, v in d.items() if k != "modified"}:
			d["modified"] = old["modified"]
		else:
			prev = datetime.strptime(old["modified"][:26].ljust(26, "0") if "." in old["modified"] else old["modified"] + ".000000",
									 "%Y-%m-%d %H:%M:%S.%f")
			d["modified"] = max(datetime.now(), prev + timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S.%f")
	path.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def main():
	(APP / "modules.txt").write_text("\n".join(SPEC) + "\n")
	count = 0
	for module, doctypes in SPEC.items():
		mdir = APP / scrub(module)
		(mdir / "doctype").mkdir(parents=True, exist_ok=True)
		(mdir / "__init__.py").touch()
		(mdir / "doctype" / "__init__.py").touch()
		for spec in doctypes:
			sname = scrub(spec["name"])
			ddir = mdir / "doctype" / sname
			ddir.mkdir(exist_ok=True)
			(ddir / "__init__.py").touch()
			write_json(ddir / f"{sname}.json", doctype_json(module, spec))
			dash = ddir / f"{sname}_dashboard.py"
			if spec["name"] in DASHBOARDS:
				dash.write_text(DASHBOARD.format(data=dashboard_source(DASHBOARDS[spec["name"]])))
			elif dash.exists():
				dash.unlink()
			ctrl = ddir / f"{sname}.py"
			if not ctrl.exists():
				ctrl.write_text(CONTROLLER.format(cls=camel(spec["name"])))
			if not spec.get("istable"):
				test = ddir / f"test_{sname}.py"
				if not test.exists():
					test.write_text(TEST.format(cls=camel(spec["name"])))
			count += 1
	print(f"{count} doctypes in {len(SPEC)} modules")


if __name__ == "__main__":
	main()
