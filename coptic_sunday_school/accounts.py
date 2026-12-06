"""A student or servant profile with an e-mail is a login (User), made with the profile; one ticked "Has no
e-mail" signs in with his mobile when he has one (since 2026-11-18; from 2026-10-26 it had none), and with neither
has no login (person.py).

Login name. The profile's e-mail, which also receives the password; its mobile signs in too (web and phone app).
Each belongs to one user only: a profile whose e-mail is already someone else's login isn't saved, so an import
reports that row and goes on, and a mobile already someone else's is left off this login. The one exception is
the same person: a student who also serves (same name, same e-mail or mobile) keeps one login for both profiles,
and an existing account with the profile's e-mail is linked rather than duplicated.
A mobile login is named by a placeholder e-mail (<mobile>@mobile.invalid) that nobody receives.

First sign-in. A new login has no password yet (User.ss_must_set_password). Since 2026-11-03 no password opens
it: the first sign-in is a code sent to the login's e-mail (password_reset.py, "First time here?" on the sign-in
page), which chooses the password. A mobile-only login has no e-mail for the code: an administrator sets its
password. Sessions that began under the old rule (any password) still can do nothing but choose it (web: Frappe's
update-password page; phone: mobile.set_first_password).

Profiles made before this (no login): backfill_logins(), run once by a patch and again by an administrator."""

import re

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import strip_html, today
from frappe.utils.messages import clear_last_message

from coptic_sunday_school.arabic import normalize

LOGIN_FLAG = "ss_must_set_password"
MOBILE_DOMAIN = "mobile.invalid"
MIN_PASSWORD = 8
ROLE = {"Sunday School Student": "SS Student", "Sunday School Servant": "SS Servant"}

# what an account that still has to choose its password may open on the web
FIRST_LOGIN_PATHS = (
	"/assets/", "/files/", "/update-password", "/login", "/logout", "/website_script.js",
	"/api/method/login", "/api/method/logout",
	"/api/method/frappe.core.doctype.user.user.update_password",
	"/api/method/frappe.core.doctype.user.user.test_password_strength",
)
# the same calls as the web pages make them: a POST to "/" naming the method in cmd
FIRST_LOGIN_CMDS = ("login", "logout",
	"frappe.core.doctype.user.user.update_password", "frappe.core.doctype.user.user.test_password_strength")


class MissingLoginError(frappe.ValidationError):
	pass


class LoginTakenError(frappe.ValidationError):
	pass


class ContactConflict(LoginTakenError):
	"""A new student's e-mail / mobile is already a login's (asked for on 2026-11-10): change it, or merge him into that
	login (his student form's merge_into_login, which check_contact offers)."""


class PasswordNotSetError(frappe.PermissionError):
	pass


class FirstSignInError(frappe.AuthenticationError):
	"""A login that never had a password: the sign-in page sends it to its code (ss_web.js)."""


def clean_email(value):
	return (value or "").strip().lower() or None


def _egyptian_local(mobile):
	"""The ten digits of an Egyptian mobile (1006131346) however it is written, else None."""
	digits = (mobile or "").lstrip("+")
	if digits.startswith("00"):
		digits = digits[2:]
	elif digits.startswith("0") and digits[1:3] == "20" and len(digits) == 13:
		digits = digits[1:]  # 0201000000000: a zero typed before the country key
	if digits.startswith("20") and len(digits) == 12:
		digits = digits[2:]
	elif digits.startswith("200") and len(digits) == 13:
		digits = digits[3:]  # +2001000000000: the trunk zero kept after the country key
	elif digits.startswith("0") and len(digits) == 11:
		digits = digits[1:]
	return digits if digits.isdigit() and digits.startswith("1") and len(digits) == 10 else None


def clean_mobile(value):
	"""As stored: Arabic digits as Latin ones, no spaces, dashes, dots or brackets, and an Egyptian mobile always with
	its country key (+201000000000), however it was typed (01000000000, 201000000000, +01000000000…)."""
	mobile = re.sub(r"[\s\-().\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\u00a0]", "", normalize(value or "")) or None
	local = _egyptian_local(mobile)
	return "+20" + local if local else mobile


def mobile_forms(mobile):
	"""The ways one Egyptian mobile is written: as stored (+201000000001) and as people type it, without the country
	key (01000000001, 1000000001) or with it but no plus (201000000001, 00201000000001)."""
	mobile = clean_mobile(mobile)
	if not mobile:
		return []
	local = _egyptian_local(mobile)
	if not local:
		return [mobile]
	return list(dict.fromkeys([mobile, "0" + local, "20" + local, local]))


def clean_phones(doc, method=None):
	"""doc_events '*' before_validate: every phone field (Data, options Phone) of any record is saved as clean_mobile
	writes it, so a number always shows as +201000000000 (signing in still takes 01000000000: find_user)."""
	for df in doc.meta.get("fields", {"fieldtype": "Data", "options": "Phone"}):
		value = doc.get(df.fieldname)
		if isinstance(value, str) and value:
			new = clean_mobile(value)
			if new != value:
				doc.set(df.fieldname, new)


def placeholder_email(mobile):
	return f"{mobile.lstrip('+')}@{MOBILE_DOMAIN}"


def find_user(login):
	"""The user who signs in as `login`: an e-mail (or user ID), or a mobile written any way mobile_forms reads
	(with or without the country key)."""
	login = (login or "").strip()
	if not login:
		return None
	if "@" in login:
		email = clean_email(login)
		return frappe.db.get_value("User", email) or frappe.db.get_value("User", {"email": email})
	forms = mobile_forms(login)
	return forms and frappe.db.get_value("User", {"mobile_no": ["in", forms]})


def linked_profiles(user):
	return [(dt, name) for dt in ROLE for name in frappe.get_all(dt, {"user": user}, pluck="name", ignore_permissions=True)]


@frappe.whitelist()
def my_profiles():
	"""The profiles the signed-in login can open (servant, student 1, student 2…) for the "which profile?" step and
	the dock at the top: [{kind, name, full_name, image, place, active}], the servant first. The profile in use is the
	one chosen (permissions.chosen_profile), else a servant, else the oldest student."""
	from coptic_sunday_school.permissions import chosen_profile

	user = frappe.session.user
	profiles = []
	for dt, name in sorted(linked_profiles(user), key=lambda p: p[0] != "Sunday School Servant"):
		kind = "servant" if dt == "Sunday School Servant" else "student"
		full_name, image = frappe.db.get_value(dt, name, ["display_name" if kind == "servant" else "full_name", f"{kind}_image"])
		profiles.append({"kind": kind, "name": name, "full_name": full_name, "image": image, "place": _place(dt, name)})
	chosen = chosen_profile()
	active = next((p for p in profiles if p["name"] == chosen), profiles[0] if profiles else None)
	for p in profiles:
		p["active"] = p is active
	return profiles


def _choice_key(user=None):
	return f"ss_profile_choice|{user or frappe.session.user}"


@frappe.whitelist(methods=["POST"])
def set_profile(name):
	"""Remember the profile picked (asked for on 2026-11-10), until the next sign-in or the next time the app is opened
	(forget_profile), when he is asked again. Returns where that profile opens."""
	if name not in [p["name"] for p in my_profiles()]:
		frappe.throw(_("That profile isn't yours."), frappe.PermissionError)
	frappe.cache.set_value(_choice_key(), name)
	frappe.db.set_value("User", frappe.session.user, LAST_PROFILE, name, update_modified=False)
	return {"active": name, "home": profile_home(name)}


PROFILE_PREF = "ss_profile_pref"   # on User: "ask" (default) | "last" | "servant": which profile opens at sign-in (2026-11-19)
LAST_PROFILE = "ss_last_profile"   # on User: the profile he picked last


def ensure_profile_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_field

	for name, label in ((PROFILE_PREF, "Profile at sign-in"), (LAST_PROFILE, "Last profile")):
		create_custom_field("User", {"fieldname": name, "fieldtype": "Data", "label": label, "insert_after": "mobile_no",
									 "read_only": 1, "hidden": 1, "no_copy": 1})


@frappe.whitelist()
def get_profile_pref():
	"""What this login does when it has several profiles at sign-in: ask each time, open the last used, or the servant's first."""
	pref = frappe.db.get_value("User", frappe.session.user, PROFILE_PREF) if frappe.session.user != "Guest" else None
	return {"pref": pref if pref in ("last", "servant") else "ask", "several": len(linked_profiles(frappe.session.user)) > 1}


@frappe.whitelist(methods=["POST"])
def set_profile_pref(pref):
	if pref not in ("ask", "last", "servant"):
		frappe.throw(_("Not a choice"))
	frappe.db.set_value("User", frappe.session.user, PROFILE_PREF, pref, update_modified=False)
	return get_profile_pref()



@frappe.whitelist()
def profile_state():
	"""For the desk on each load (not its start-up data, which Frappe keeps cached): his profiles when he has several,
	whether he must pick one first, and the kind of the one picked."""
	several = len(linked_profiles(frappe.session.user)) > 1
	return {"profiles": my_profiles() if several else [], "must_choose": must_choose_profile(), "chosen_kind": chosen_kind()}


def profile_home(name):
	"""Where a profile opens: a student his own page, a servant My class."""
	return "/student" if frappe.db.exists("Sunday School Student", name) else "/desk/my-class"


def must_choose_profile(user=None):
	"""A login with more than one profile that hasn't picked one in this visit."""
	from coptic_sunday_school.permissions import chosen_profile

	user = user or frappe.session.user
	if user == "Guest":
		return False
	names = [n for _dt, n in linked_profiles(user)]
	return len(names) > 1 and chosen_profile() not in names


def chosen_kind(user=None):
	"""'student' / 'servant': the kind of the profile picked in this visit (None when none was)."""
	from coptic_sunday_school.permissions import chosen_profile

	chosen = chosen_profile()
	for dt, n in linked_profiles(user or frappe.session.user):
		if n == chosen:
			return "student" if dt == "Sunday School Student" else "servant"
	return None


def forget_profile(login_manager=None, user=None):
	"""A new sign-in (on_session_creation) or the app opened again (mobile.boot opened=1): asked again which profile."""
	frappe.cache.delete_value(_choice_key(user))
	user = user or frappe.session.user
	pref = user and user != "Guest" and frappe.db.get_value("User", user, PROFILE_PREF)
	if pref not in ("last", "servant"):
		return  # "ask" (the default): asked every time
	mine = linked_profiles(user)
	if len(mine) < 2:
		return
	names = [n for _dt, n in mine]
	pick = None
	if pref == "last":
		last = frappe.db.get_value("User", user, LAST_PROFILE)
		pick = last if last in names else None
	else:  # a servant's profile first when he has one (a student's is still one tap away at the top)
		pick = next((n for dt, n in mine if dt == "Sunday School Servant"), None)
	if pick:
		frappe.cache.set_value(_choice_key(user), pick)


def _same_name(a, b):
	return normalize((a or "").strip()) == normalize((b or "").strip())


def _same_person(doc, email, mobile):
	"""An existing login that is this profile's person: his other profile (same name), or his account by e-mail."""
	for login in (email, mobile):
		user = login and find_user(login)
		if not user or user in frappe.STANDARD_USERS:
			continue
		profiles = linked_profiles(user)
		if any(dt == doc.doctype for dt, _name in profiles):
			continue
		if profiles:
			if all(_same_name(frappe.db.get_value(dt, name, "full_name"), doc.full_name) for dt, name in profiles):
				return user
		elif login == email and frappe.db.get_value("User", user, "enabled"):
			return user


def masked_name(dt, name):
	"""Someone else's name as a prompt may show it (asked for on 2026-11-10): the first name whole, the next two only by
	their first letter (Paula N**** S****); nothing else of him (no code, church, class or role)."""
	row = frappe.db.get_value(dt, name, ["first_name", "second_name", "third_name", "full_name"], as_dict=True) or {}
	parts = [row.get("first_name"), row.get("second_name"), row.get("third_name")]
	if not parts[0]:
		parts = ((row.get("full_name") or "").split() + [None, None, None])[:3]
	first, *rest = [(p or "").strip() for p in parts]
	return " ".join([first or "?", *(f"{p[0]}****" for p in rest if p)])


def _owner(user):
	profiles = linked_profiles(user)
	if not profiles:
		return _("another account")
	return ", ".join(dict.fromkeys(masked_name(dt, name) for dt, name in profiles))


def _place(dt, name):
	"""Where a profile is, for the minimal 'who has this' line: its class names (student) or places (servant)."""
	if dt == "Sunday School Student":
		rows = frappe.get_all("Student Enrollment", {"student": name, "status": "Active"}, ["level", "class", "service", "church"],
							  ignore_permissions=True)
		return ", ".join(dict.fromkeys(filter(None, (
			frappe.db.get_value("Sunday School Class", r["class"], "class_name") if r["class"] else
			frappe.db.get_value("Sunday School Service", r.service, "service_name") if r.service else r.church for r in rows))))
	rows = frappe.get_all("Servant Assignment", {"servant": name, "is_active": 1}, ["scope_doctype", "scope_name"],
						  ignore_permissions=True)
	return ", ".join(sorted({_title(r.scope_doctype, r.scope_name) for r in rows if r.scope_name}))


def _title(doctype, name):
	"""A place's name as people know it (Church / Service / Class title), else its code."""
	field = doctype and frappe.get_meta(doctype).title_field
	return (field and frappe.db.get_value(doctype, name, field)) or name


def contact_owners(email, mobile, own_user=None):
	"""The other logins that already sign in with this e-mail or mobile: {user: ["email" | "mobile"]}."""
	out = {}
	for by, login in (("email", clean_email(email)), ("mobile", clean_mobile(mobile))):
		user = login and (find_user(login) or (by == "mobile" and find_user(placeholder_email(login))))
		if user and user != own_user and user not in frappe.STANDARD_USERS:
			out.setdefault(user, []).append(by)
	return out


@frappe.whitelist()
def check_contact(doctype, email=None, mobile=None, name=None):
	"""Before saving a new student / servant: who already signs in with this e-mail or mobile. Only a masked name is
	returned (the servant adding him may not see that profile at all): {"conflicts": [{name, by}], "can_merge": bool,
	"blocked": bool}.
	A student can be merged into the one login (not into two); so can a servant, into a student's login (one whose owner
	chooses the servant's profile or the student's at sign-in), but never into a servant's (2026-11-19)."""
	if doctype not in ROLE:
		frappe.throw(_("Not a person"))
	own = name and frappe.db.get_value(doctype, name, "user")
	conflicts = []
	owners = contact_owners(email, mobile, own)
	for user, by in owners.items():
		names = list(dict.fromkeys(masked_name(dt, profile) for dt, profile in linked_profiles(user))) or [None]
		conflicts += [{"name": n, "by": by} for n in names]  # by: ["email", "mobile"]
	kinds = {dt for u in owners for dt, _n in linked_profiles(u)}
	notice = None
	if doctype == "Sunday School Student" and "Sunday School Servant" in kinds and len(owners) > 1:
		notice = _("This e-mail / mobile is a servant's login. Signing in with it opens the servant's account, and this student "
				   "will have no login of his own. To avoid this, enter a father's or mother's mobile instead.")
	elif doctype == "Sunday School Servant" and "Sunday School Student" in kinds:
		notice = _("This e-mail / mobile is a student's login. The servant has the priority: it becomes the servant's login "
				   "and the student will have no login of his own. To avoid this, the student can use a father's or mother's mobile.")
	shares = bool(conflicts and name and _shared_with(doctype, name, own))
	return {"conflicts": conflicts, "notice": notice, "shares": shares,
			"blocked": bool(conflicts) and doctype == "Sunday School Servant" and "Sunday School Servant" in kinds,
			"can_merge": bool(conflicts) and not shares and len(owners) == 1 and (doctype == "Sunday School Student" or "Sunday School Servant" not in kinds),
			"split": None if conflicts else login_split(doctype, name, email, mobile)}


def _shared_with(doctype, name, user):
	return [(dt, n) for dt, n in linked_profiles(user) if (dt, n) != (doctype, name)] if user else []


def login_split(doctype, name, email, mobile):
	"""A profile on a login it shares with others (merged) whose e-mail / mobile is changed to one nobody uses (asked
	for on 2026-11-10): it leaves that login for one of its own with the new details; the others keep the old one.
	{"others": [masked names], "by": ["email" | "mobile"]}, or None when nothing would be split."""
	if not name or not frappe.db.exists(doctype, name):
		return None
	saved = frappe.db.get_value(doctype, name, ["user", "email", "mobile"], as_dict=True)
	others = _shared_with(doctype, name, saved.user)
	if not others:
		return None
	by = [k for k, new, old in (("email", clean_email(email), clean_email(saved.email)),
								 ("mobile", clean_mobile(mobile), clean_mobile(saved.mobile))) if new and new != old]
	if not by or contact_owners(email, mobile, saved.user):
		return None
	return {"others": list(dict.fromkeys(masked_name(dt, n) for dt, n in others)), "by": by}


def _merge_notice(doc, user):
	"""The login he is merged into is told (the phone app shows it: mobile.boot notices)."""
	subject = _("{0}'s student profile was merged into your login. You choose which profile to open when you sign in.").format(
		doc.full_name)
	frappe.get_doc({"doctype": "Notification Log", "for_user": user, "type": "Alert", "subject": subject,
					"document_type": doc.doctype, "document_name": doc.name}).insert(ignore_permissions=True)
	frappe.msgprint(_("{0} was merged into the existing login of {1}: same password, a profile to choose at sign-in.").format(
		doc.full_name, _owner(user)), indicator="blue", alert=True)


def login_for(doc):
	"""The user `doc` (a student / servant profile without one) signs in as, made if needed.
	Throws MissingLoginError / LoginTakenError when it can have none. One ticked "Has no e-mail" signs in with his
	mobile (asked for on 2026-11-18): a mobile login, named by the placeholder e-mail."""
	email, mobile = clean_email(doc.email), clean_mobile(doc.mobile)
	if doc.get("no_email"):
		email = None
		if not mobile:
			frappe.throw(_("{0} needs a mobile to sign in with.").format(doc.full_name), MissingLoginError)
	elif not email:
		frappe.throw(_("{0} needs an e-mail to sign in with.").format(doc.full_name), MissingLoginError)
	if user := _same_person(doc, email, mobile):
		return user
	if owners := contact_owners(email, mobile):
		who = "; ".join(f"{_owner(u)} ({' + '.join(by)}: {', '.join(c for c in (clean_email(doc.email), clean_mobile(doc.mobile)) if c)})" for u, by in owners.items())
		if doc.doctype == "Sunday School Servant" and any(dt == "Sunday School Servant" for u in owners for dt, _n in linked_profiles(u)):
			# a servant never shares a login with another servant; with a student he may (2026-11-19)
			frappe.throw(_("{0}: the e-mail / mobile is already the login of {1}. A servant needs a contact of his own.")
						 .format(doc.full_name, who), LoginTakenError)
		if not (doc.get("merge_into_login") and len(owners) == 1):
			frappe.throw(_("{0}: the e-mail / mobile is already the login of {1}. Change it, or merge him into that login.")
						 .format(doc.full_name, who), ContactConflict)
		user = next(iter(owners))
		doc.flags.merged_into = user
		return user
	user = frappe.new_doc("User")  # with User's defaults (enabled…), which a plain insert skips during imports
	user.update({
		"email": email or placeholder_email(mobile), "first_name": doc.full_name,
		"mobile_no": mobile, "send_welcome_email": 0, "user_type": "Website User", LOGIN_FLAG: 1,
		"roles": [{"role": ROLE[doc.doctype]}],
	})
	user.flags.no_welcome_mail = True
	user.flags.ignore_permissions = True
	return user.insert().name


def ensure_login(doc):
	"""Profile validate(): a new profile with an e-mail gets its login (or isn't saved); an older one without a login
	gets one when it can, and otherwise still saves (backfill_logins lists it). "Has no e-mail" with a mobile: a mobile
	login when nobody else signs in with that mobile, else none, and the profile still saves (a brother's or a parent's
	phone is common). No e-mail and no mobile: no login. An edited student whose e-mail / mobile signs someone else in
	moves to that login when merge_into_login is ticked."""
	if doc.get("merge_into_login") and not doc.is_new():
		return _merge_existing(doc)
	if not doc.is_new() and not doc.flags.keep_shared_login and login_split(doc.doctype, doc.name, doc.email, doc.mobile):
		if doc.flags.confirm_split:  # the profile sheet asked, and he said yes (hub._contact_questions)
			return _split_login(doc)
		# saved any other way (the desk form, an import): nobody is asked, so nobody is taken off a login he shares; the new
		# contact stays on his profile (2026-11-19)
		doc.flags.keep_shared_login = 1
		frappe.msgprint(_("{0} shares a login with others, so the new e-mail / mobile was saved on the profile only. To give him a login of his own, change it from his profile in the app and confirm.").format(doc.full_name),
						indicator="orange", alert=True)
		return
	if doc.user or not (clean_mobile(doc.mobile) if doc.get("no_email") else clean_email(doc.email)):
		return
	if doc.get("no_email"):
		return _mobile_login(doc)
	if doc.is_new():
		doc.user = login_for(doc)
		if doc.flags.merged_into:
			_merge_notice(doc, doc.user)
		if doc.get("merge_into_login"):
			doc.merge_into_login = 0
		return
	try:
		doc.user = login_for(doc)
	except (MissingLoginError, LoginTakenError):
		clear_last_message()


def _mobile_login(doc):
	"""A "Has no e-mail" profile with a mobile (asked for on 2026-11-18): a login by that mobile, or the student merged
	into the login that already has it when merge_into_login is ticked. A mobile already someone else's leaves him
	without a login, with a notice, and never stops the save."""
	try:
		doc.user = login_for(doc)
	except (MissingLoginError, LoginTakenError):
		clear_last_message()
		owner = find_user(clean_mobile(doc.mobile)) or find_user(placeholder_email(clean_mobile(doc.mobile)))
		frappe.msgprint(_("{0} is already the login of {1}, so {2} has no login of his own.").format(
			clean_mobile(doc.mobile), _owner(owner) if owner else _("another account"), doc.full_name),
			indicator="orange", alert=True)
		return
	if doc.flags.merged_into:
		_merge_notice(doc, doc.user)
	if doc.get("merge_into_login"):
		doc.merge_into_login = 0


def _merge_existing(doc):
	"""A saved student merged into the one other login that signs in with his new e-mail / mobile (asked for on
	2026-11-10): that login's e-mail and password are his from now on; his own login, left with no profile, is disabled
	(sync_login)."""
	doc.merge_into_login = 0
	owners = contact_owners(clean_email(doc.email), clean_mobile(doc.mobile), doc.user)
	if len(owners) != 1 or (doc.doctype == "Sunday School Servant"
							and any(dt == "Sunday School Servant" for dt, _n in linked_profiles(next(iter(owners))))):
		frappe.throw(_("{0} can only be merged into one other login.").format(doc.full_name), ContactConflict)
	target = next(iter(owners))
	doc.flags.merged_from, doc.user, doc.flags.merged_into = doc.user, target, target
	_merge_notice(doc, target)


def _split_login(doc):
	"""He leaves the login he shares (login_split): a login of his own with the new e-mail, else the new mobile (a
	mobile login); he chooses its password with a code, as any new login. The shared one stays the others'."""
	email, mobile = clean_email(doc.email), clean_mobile(doc.mobile)
	saved_email = clean_email(frappe.db.get_value(doc.doctype, doc.name, "email"))
	login = email if email and email != saved_email else (mobile and placeholder_email(mobile))
	if not login:
		return
	user = frappe.new_doc("User")
	user.update({"email": login, "first_name": doc.full_name, "mobile_no": mobile, "send_welcome_email": 0,
				 "user_type": "Website User", LOGIN_FLAG: 1, "roles": [{"role": ROLE[doc.doctype]}]})
	user.flags.no_welcome_mail = user.flags.ignore_permissions = True
	doc.flags.split_from, doc.user = doc.user, user.insert().name
	frappe.msgprint(_("{0} now has a login of his own; the others keep the shared one.").format(doc.full_name),
					indicator="blue", alert=True)


def _retire_login(user, doctype):
	"""The login a profile left (merged into another, or split off): without that profile's role when no profile of
	that kind still uses it, and disabled when it signs in to nothing now."""
	if not user or user in frappe.STANDARD_USERS or not frappe.db.exists("User", user):
		return
	u = frappe.get_doc("User", user)
	u.flags.ignore_permissions = u.flags.ss_from_profile = True
	left = linked_profiles(user)
	if not left:
		u.enabled = 0
		u.save()
	elif not any(dt == doctype for dt, _n in left):
		u.remove_roles(ROLE[doctype])


def link_assignments(servant, user):
	"""A servant's assignments carry his login (Servant Assignment.user: what scope and permissions read). It is copied
	when an assignment is made, so a login that came later (this) has to reach the ones he already has."""
	if not user or not frappe.db.exists("Servant Assignment", {"servant": servant, "user": ["!=", user]}) \
			and not frappe.db.exists("Servant Assignment", {"servant": servant, "user": ["is", "not set"]}):
		return
	frappe.db.sql("update `tabServant Assignment` set user=%s where servant=%s and ifnull(user, '')!=%s", (user, servant, user))
	from coptic_sunday_school.permissions import clear_scope_cache

	clear_scope_cache()


def sync_login(doc):
	"""Profile on_update: an edited e-mail / mobile becomes the login's, when nobody else signs in with it. Not when he was kept
	on the login he shares (hub.save_student, 2026-11-19): the new contact is his profile's only, the login stays as it is."""
	if doc.flags.keep_shared_login:
		return
	if doc.flags.merged_into or doc.flags.split_from:  # moved to another login: the one he left is tidied, not changed
		return _retire_login(doc.flags.merged_from or doc.flags.split_from, doc.doctype) if not doc.flags.in_insert else None
	before = doc.get_doc_before_save()
	if not before or not doc.user or doc.user in frappe.STANDARD_USERS:
		return
	user = frappe.get_doc("User", doc.user)
	user.flags.ignore_permissions = user.flags.ss_from_profile = True  # (on_user_update: not back again)
	changed = False
	mobile, old_mobile = clean_mobile(doc.mobile), clean_mobile(before.mobile)
	# "Has no e-mail" with a mobile signs in by that mobile (2026-11-19): a login that came before the box was ticked gets it too
	# a login several profiles share (merged by an e-mail) is signed in to by the contact that joined them only: a mobile (or an e-mail)
	# added to one profile stays on that profile and never becomes the shared login's (2026-11-19): nobody can enter one set of
	# details, then another, and sign in to both accounts
	shared = bool(_shared_with(doc.doctype, doc.name, user.name))
	if shared and (mobile != old_mobile or clean_email(doc.email) != clean_email(before.email)):
		frappe.msgprint(_("{0}'s login is shared with others, so the new e-mail / mobile is saved on the profile only and is not used to sign in.").format(doc.full_name),
						indicator="blue", alert=True)
	if not shared and ((mobile != old_mobile and user.mobile_no in (None, "", old_mobile)) or (doc.get("no_email") and mobile and not user.mobile_no)):
		owner = mobile and find_user(mobile)
		if owner and owner != user.name:
			frappe.msgprint(_("{0} is already the login of {1}, so it isn't {2}'s login.").format(
				mobile, _owner(owner), doc.full_name), indicator="orange", alert=True)
		elif mobile or not user.name.endswith("@" + MOBILE_DOMAIN):  # never leave a mobile-only login without its mobile
			user.mobile_no, changed = mobile, True
	if doc.full_name and user.full_name != doc.full_name:  # his name on the login is his profile's
		user.first_name, user.middle_name, user.last_name, changed = doc.full_name, None, None, True
	if changed:
		user.save()
	email, old_email = clean_email(doc.email), clean_email(before.email)
	if not shared and email and email != old_email and user.name in (old_email, *(old_mobile and [placeholder_email(old_mobile)] or [])):
		owner = find_user(email)
		if owner and owner != user.name:
			frappe.msgprint(_("{0} is already the login of {1}, so it isn't {2}'s login.").format(
				email, _owner(owner), doc.full_name), indicator="orange", alert=True)
		elif not owner:
			from frappe.model.rename_doc import rename_doc  # (frappe.rename_doc doesn't take ignore_permissions)

			rename_doc("User", user.name, email, ignore_permissions=True, show_alert=False)
			doc.user = email


def give_profile_role(doc, method=None):
	"""Profile on_update: the login it is linked to holds the profile's role, but only once, when the link is made (after
	that the role is Frappe's to give and take: the User page, permissions.student_of / servant_of)."""
	if doc.user and doc.user not in frappe.STANDARD_USERS and (doc.flags.in_insert or doc.has_value_changed("user")) \
			and frappe.db.exists("User", doc.user):
		from coptic_sunday_school.utils import ensure_role

		ensure_role(doc.user, ROLE[doc.doctype])


def drop_login(doc):
	"""Profile after_delete: the login goes with it (delete_account.py), unless it still signs in to his other
	profile, which keeps it without this profile's role."""
	user = doc.user
	if not user or user in frappe.STANDARD_USERS or not frappe.db.exists("User", user) \
			or frappe.flags.get("ss_deleting_user") == user:  # the login is what is being deleted (delete_account)
		return
	u = frappe.get_doc("User", user)
	u.flags.ignore_permissions = True
	if linked_profiles(user):
		u.remove_roles(ROLE[doc.doctype])
		return
	# one account: the login goes too; what he did for others (audit log, points he gave…) keeps his name
	frappe.delete_doc("User", user, ignore_permissions=True, force=True)


# ---------- first sign-in ----------

def must_set_password(user):
	return bool(user) and user not in frappe.STANDARD_USERS and frappe.get_meta("User").has_field(LOGIN_FLAG) \
		and bool(frappe.db.get_value("User", user, LOGIN_FLAG))


def before_login(login_manager=None):
	"""hooks before_login (web): sign-in by e-mail or mobile. A login with no password yet is told so (asked for on
	2026-11-03), and the sign-in page takes it to its code by e-mail or Telegram (www/reset-password)."""
	user = find_user(frappe.form_dict.get("usr"))
	if not user:
		return  # a user name, or nobody: Frappe answers as usual
	if must_set_password(user):
		frappe.throw(_("This is your first sign-in: get a code by e-mail or Telegram to choose your password."),
					 FirstSignInError, title=_("First sign-in"))
	frappe.form_dict.usr = user


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=15 * 60)
def is_first_sign_in(login):
	"""The sign-in page, its password left empty: a login that never had one goes to its code (ss_web.js)."""
	return must_set_password(find_user(login))


def guard_web():
	"""hooks before_request: a web session that still has to choose its password goes to the update-password page
	(with a fresh reset key) and every other call is refused. The phone is guarded in mobile.authenticate."""
	user = frappe.session.user
	if user in ("", "Guest", None) or not must_set_password(user):
		return
	request = frappe.request
	if frappe.form_dict.get("cmd") in FIRST_LOGIN_CMDS or (
			request.path.startswith(FIRST_LOGIN_PATHS) and not (request.path == "/update-password" and not request.args.get("key"))):
		return
	if request.path.startswith("/api/") or request.method != "GET":
		raise PasswordNotSetError(_("Choose your new password first."))
	from werkzeug.exceptions import HTTPException
	from werkzeug.utils import redirect

	link = frappe.get_doc("User", user)._reset_password(password_expired=True)
	frappe.db.commit()  # the key has to outlive this request, which ends in a redirect (rolled back)
	raise HTTPException(response=redirect(link))


def password_is_set(user):
	frappe.db.set_value("User", user, {LOGIN_FLAG: 0, "last_password_reset_date": today()})


def on_password_reset(doc, method=None):
	"""User.validate_reset_password: the web's update-password page (first sign-in or forgotten password) set it."""
	if doc.get(LOGIN_FLAG):
		password_is_set(doc.name)


def on_user_update(doc, method=None):
	"""User on_update: an administrator typed a new password for this login; and the login and its profile are one
	account, so a name or mobile changed on the login (desk, /me) is his profile's too (sync_login: the other way)."""
	if doc.get(LOGIN_FLAG) and getattr(doc, "_User__new_password", None):
		password_is_set(doc.name)
	if doc.flags.ss_from_profile or not any(doc.has_value_changed(f) for f in ("first_name", "middle_name", "last_name", "mobile_no")):
		return
	from coptic_sunday_school.person import PARTS, split_name

	for dt, name in linked_profiles(doc.name):
		values = {"mobile": clean_mobile(doc.mobile_no)} if doc.has_value_changed("mobile_no") else {}
		full = " ".join((doc.full_name or "").split())
		if full and full != frappe.db.get_value(dt, name, "full_name"):
			values.update({"full_name": full, **{f: v or None for f, v in zip(PARTS, split_name(full))}})
		if values:
			frappe.db.set_value(dt, name, values)


def on_user_rename(doc, method=None, old=None, new=None, merge=False):
	"""User after_rename: a login's e-mail is its name, and his profile's e-mail (sync_login renames the other way)."""
	if new and not new.endswith("@" + MOBILE_DOMAIN):
		for dt, name in linked_profiles(new):
			frappe.db.set_value(dt, name, "email", new)


def set_first_password(new_password):
	"""The password of the signed-in login that has none yet (mobile.set_first_password): from now on only it works."""
	from frappe.core.doctype.user.user import handle_password_test_fail, test_password_strength
	from frappe.utils.password import update_password

	user = frappe.session.user
	if not must_set_password(user):
		frappe.throw(_("Your password is already set."), frappe.PermissionError)
	if len(new_password or "") < MIN_PASSWORD:
		frappe.throw(_("The password needs at least {0} characters.").format(MIN_PASSWORD))
	if len(new_password) > 512:
		frappe.throw(_("Password size exceeded the maximum allowed size."))
	feedback = (test_password_strength(new_password) or {}).get("feedback")
	if feedback and not feedback.get("password_policy_validation_passed", False):
		handle_password_test_fail(feedback)
	update_password(user, new_password)
	password_is_set(user)


# ---------- profiles from before ----------

def _has_password(user):
	return bool(frappe.db.sql("select 1 from `__Auth` where doctype='User' and name=%s and fieldname='password'", user))


@frappe.whitelist(methods=["POST"])
def backfill_logins():
	"""A login for every profile that has none yet (administrators; also run once by a patch), and the first
	sign-in for linked logins that never got a password. Returns what was done and the profiles left without one."""
	from coptic_sunday_school.permissions import is_admin
	from coptic_sunday_school.utils import ensure_role

	if frappe.session.user != "Administrator" and not is_admin():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	out = frappe._dict(created=[], first_sign_in=[], skipped=[])
	for dt, role in ROLE.items():
		for name in frappe.get_all(dt, {"user": ["is", "not set"]}, pluck="name", order_by="creation asc"):
			doc = frappe.get_doc(dt, name)
			if doc.no_email and not clean_mobile(doc.mobile):  # neither: no login, nothing to list
				continue
			frappe.db.savepoint("ss_backfill")
			in_import, frappe.flags.in_import = frappe.flags.in_import, True  # a bulk run, as Data Import: no 60-users-an-hour throttle
			try:
				user = login_for(doc)
			except (MissingLoginError, LoginTakenError) as e:
				frappe.db.rollback(save_point="ss_backfill")
				out.skipped.append({"doctype": dt, "name": name, "full_name": doc.full_name, "reason": strip_html(str(e))})
				continue
			finally:
				frappe.flags.in_import = in_import
			doc.db_set("user", user, update_modified=False)
			if dt == "Sunday School Servant":
				link_assignments(name, user)
			ensure_role(user, role)
			out.created.append({"doctype": dt, "name": name, "user": user})
		for user in frappe.get_all(dt, {"user": ["is", "set"]}, pluck="user"):
			if user in frappe.STANDARD_USERS or user in out.first_sign_in or _has_password(user) \
					or frappe.db.get_value("User", user, LOGIN_FLAG):
				continue
			frappe.db.set_value("User", user, LOGIN_FLAG, 1)
			out.first_sign_in.append(user)
	frappe.clear_messages()
	return out
