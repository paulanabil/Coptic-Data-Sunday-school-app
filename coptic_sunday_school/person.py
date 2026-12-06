"""What a student's and a servant's profile must have (asked for on 2026-10-26).

The name is kept in four parts, the first three required; the full name (shown everywhere) is made from them.
A profile given only a full name (an older import sheet, an older call) has it split into the parts.
The gender and the address are required, and so is an e-mail, the login, unless "Has no e-mail" is ticked: then the profile has
no login. An e-mail must look like name@domain.com."""

import re

import frappe
from frappe import _

from coptic_sunday_school.arabic import normalize

PARTS = ("first_name", "second_name", "third_name", "fourth_name")
REQUIRED = PARTS[:3]
# the first word of a two-word name: "عبد المسيح", "ابو سيفين", "ام النور"
JOINS = {"عبد", "ابو", "ام"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


# a priest's or bishop's title is part of how his name is shown, everywhere (asked for on 2026-11-20); Mr / Mrs are not
CLERGY = ("الاب", "القمص", "القس", "الاسقف")


def with_title(title, full_name):
	"""The name as shown: a clergy title before it (only once, if the name already starts with it)."""
	name = (full_name or "").strip()
	if title in CLERGY and name and not name.startswith(title):
		return f"{title} {name}"
	return name


def split_name(full_name):
	"""Four parts of a full name: compound first words kept together, anything past the fourth joins it."""
	words, parts = (full_name or "").split(), []
	i = 0
	while i < len(words):
		if normalize(words[i]) in JOINS and i + 1 < len(words):
			parts.append(f"{words[i]} {words[i + 1]}")
			i += 2
		else:
			parts.append(words[i])
			i += 1
	if len(parts) > 4:
		parts = parts[:3] + [" ".join(parts[3:])]
	return parts + [""] * (4 - len(parts))


def set_person_name(doc):
	"""Profile validate(), first: the parts tidied and the full name made from them (or the parts from it)."""
	for f in PARTS:
		doc.set(f, " ".join((doc.get(f) or "").split()) or None)
	if any(doc.get(f) for f in PARTS):
		doc.full_name = " ".join(doc.get(f) for f in PARTS if doc.get(f))
	elif doc.full_name:
		for f, v in zip(PARTS, split_name(doc.full_name)):
			doc.set(f, v or None)
		doc.full_name = " ".join(doc.full_name.split())


def check_person(doc):
	"""Profile validate(): the three names, the gender, the address and the e-mail (or "Has no e-mail")."""
	if doc.no_email:
		doc.email = None
	else:
		doc.email = (doc.email or "").strip().lower() or None
	if doc.flags.ignore_mandatory:
		return
	labels = {f: _(doc.meta.get_label(f)) for f in (*REQUIRED, "gender", "address", "email")}
	missing = [labels[f] for f in (*REQUIRED, "gender") if not doc.get(f)]
	if not (doc.address or "").strip():
		missing.append(labels["address"])
	if not doc.no_email and not doc.email:
		missing.append(labels["email"])
	if missing:
		frappe.throw(_("{0}: {1} required. Tick \"Has no e-mail\" for one without an e-mail.").format(
			doc.full_name or _("New profile"), ", ".join(missing)) if not doc.email and not doc.no_email else
			_("{0}: {1} required.").format(doc.full_name or _("New profile"), ", ".join(missing)), frappe.MandatoryError)
	if doc.email and not EMAIL.match(doc.email):
		frappe.throw(_("{0} isn't an e-mail address: write it as name@domain.com.").format(doc.email))


# ---- a student's profile as Sons of Light's Add Student form takes it (asked for on 2026-11-23) ----

PLACES = ("country", "state", "city", "area")  # each one a row of the one before it
PARENTS = ("father", "mother", "parent")
MIN_ADDRESS = 15  # Sons of Light: "Address must not be less than 15 characters"
# what a person typing in a form saves: the desk / app form and the class sheets (hub.add_student / save_student)
FORM_SAVES = {"frappe.desk.form.save.savedocs", "frappe.client.save", "frappe.client.insert"}


# what a student's form asks for, for the whole system (Sunday School Settings → "Adding a student", asked for on
# 2026-11-23): each on until unticked
RULES = {"student_sol_form": 1, "student_min_address": MIN_ADDRESS, "student_need_mobile": 1, "student_search_first": 1}


def student_rules():
	"""{sol_form, min_address, need_mobile, search_first} as Sunday School Settings has them (a value never saved: on)."""
	saved = dict(frappe.db.sql("""select field, value from `tabSingles` where doctype = 'Sunday School Settings'
		and field in %s""", [tuple(RULES)]))  # a Check never saved reads 0 through the document: on is its default
	return frappe._dict({k[len("student_"):]: d if saved.get(k) in (None, "") else frappe.utils.cint(saved[k])
						 for k, d in RULES.items()})


def resolve_places(doc):
	"""Places written as names (a church's sheet, an older call), each set to its list row under the one above (read
	from Sons of Light when its list isn't here yet), before the links are checked. A name that matches nothing keeps
	its words in Landmark and is left empty, so the row is still saved and nothing is lost."""
	from coptic_sunday_school.sol_places import LEVELS, _row

	lost, done = [], {}
	c = doc.get("country")
	if c and not frappe.db.exists("Country", c):
		doc.country = frappe.db.get_value("Country", {"country_name": normalize(c)}) or \
			frappe.db.get_value("Country", {"country_name": c})
		if not doc.country:
			lost.append(c)
	for field, doctype in (("state", "Governorate"), ("city", "City"), ("area", "Area")):
		v = doc.get(field)
		if not v or frappe.db.exists(doctype, v):
			continue
		title, up = LEVELS[doctype][:2]
		name = _row(doctype, v, {up: doc.get({"Governorate": "country", "City": "state", "Area": "city"}[doctype])}, done)
		if not name:  # no level above chosen: the one row of that name anywhere
			rows = frappe.get_all(doctype, {title: normalize(v)}, pluck="name", limit=2)
			name = rows[0] if len(rows) == 1 else None
		doc.set(field, name)
		if not name:
			lost.append(v)
	if lost:
		doc.location_hints = " - ".join(x for x in [doc.get("location_hints"), *lost] if x)


def fill_places(doc):
	"""The place chain from its lowest choice: an area gives its city, state and country, and so on up, so the four
	always agree (as Sons of Light's lists, each filtered by the one above)."""
	if doc.get("area") and frappe.db.exists("Area", doc.area):
		a = frappe.db.get_value("Area", doc.area, ["city", "state", "country"], as_dict=True)
		doc.update({k: a[k] or doc.get(k) for k in ("city", "state", "country")})
	elif doc.get("city") and frappe.db.exists("City", doc.city):
		c = frappe.db.get_value("City", doc.city, ["state", "country"], as_dict=True)
		doc.update({k: c[k] or doc.get(k) for k in ("state", "country")})
	elif doc.get("state") and frappe.db.exists("Governorate", doc.state):
		doc.country = frappe.db.get_value("Governorate", doc.state, "country") or doc.country
	if doc.get("school_grade") and not doc.get("educational_system"):
		doc.educational_system = frappe.db.get_value("Grade", doc.school_grade, "grade_system")


def typed_in_form(doc):
	"""Saved by someone filling the form (not the Sons of Light sync, an import or the app's own work)."""
	if doc.flags.ignore_mandatory or frappe.flags.in_import or frappe.flags.sol_pulling or frappe.flags.in_install:
		return False
	return bool(doc.flags.sol_form or (frappe.local.form_dict or {}).get("cmd") in FORM_SAVES)


def check_sol_form(doc):
	"""A student added from a form must have all Sons of Light's Add Student form asks for (each rule can be turned
	off for the whole system in Sunday School Settings): birth date, educational
	system and grade, country / state / city / area, an address of 15 letters or more, at least one mobile (his or a
	parent's) and the name of every parent given. A later edit is checked only where it changes (his older profile
	may lack the new fields: a change of his notes doesn't ask for them), and none of those can be emptied.
	Not for the sync or imports."""
	fill_places(doc)
	if not typed_in_form(doc):
		return
	new = doc.is_new() or not doc.get_doc_before_save()
	touched = (lambda f: True) if new else doc.has_value_changed
	label = lambda f: _(doc.meta.get_label(f))  # noqa: E731
	rules = student_rules()
	groups = (("date_of_birth",), ("educational_system", "school_grade"), PLACES) if rules.sol_form else ()
	missing = [label(f) for g in groups if any(touched(f) for f in g) for f in g if not doc.get(f)]
	missing += [_("{0} name").format(_(p.title())) for p in PARENTS if rules.sol_form
				and any(touched(f"{p}_{f}") for f in ("name", "mobile", "email"))
				and (doc.get(f"{p}_mobile") or doc.get(f"{p}_email")) and not (doc.get(f"{p}_name") or "").strip()]
	if missing:
		frappe.throw(_("{0}: {1} required.").format(doc.full_name or _("New profile"), ", ".join(missing)), frappe.MandatoryError)
	if touched("address") and len((doc.address or "").strip()) < rules.min_address:
		frappe.throw(_("Address must not be less than {0} characters").format(rules.min_address), frappe.MandatoryError)
	mobiles = [f"{p}mobile" for p in ("", "father_", "mother_", "parent_")]
	if rules.need_mobile and any(touched(f) for f in mobiles) and not any(doc.get(f) for f in mobiles):
		frappe.throw(_("Please enter at least one mobile number: his, or a parent's."), frappe.MandatoryError)
