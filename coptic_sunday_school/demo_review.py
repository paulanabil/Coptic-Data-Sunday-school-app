"""The demo church App Review signs in to (asked for on 2026-11-08, after Apple's request for demo accounts).

Not a web method: run by hand on the server, as many times as needed (it only adds what is missing and sets fresh passwords):

	bench --site your-site.example.com execute coptic_sunday_school.demo_review.seed

It makes a demo diocese / governorate / church / service (meeting on Fridays) with two classes and a few made-up students,
one servant who is the Class Supervisor of the first class, and one student with a login. Both logins have a password
that is printed once, on the terminal that ran it, for App Store Connect's Notes. Nothing here belongs to a real church."""

import secrets

import frappe

LOGINS = {"servant": "review.servant@example.com", "student": "review.student@example.com"}
STUDENTS = ["Mina Demo Student", "Marina Demo Student", "George Demo Student", "Mariam Demo Student", "Peter Demo Student"]


def _make(doctype, title_field, title, **fields):
	name = frappe.db.get_value(doctype, {title_field: title})
	return name or frappe.get_doc({"doctype": doctype, title_field: title, **fields}).insert(ignore_permissions=True).name


def _person(doctype, full_name, **fields):
	"""A profile (its login comes with it when it has an e-mail)."""
	name = frappe.db.get_value(doctype, {"full_name": full_name})
	if name:
		return name
	doc = frappe.get_doc({"doctype": doctype, "full_name": full_name, "gender": fields.pop("gender", "Male"),
						  "address": "Demo address", **fields})
	doc.flags.confirmed_not_duplicate = True
	return doc.insert(ignore_permissions=True).name


def _password(user):
	from frappe.utils.password import update_password

	password = f"Demo-{secrets.token_urlsafe(9)}-7"
	update_password(user, password)
	frappe.db.set_value("User", user, "ss_must_set_password", 0)  # reviewers can't receive the first-sign-in code
	return password


def seed():
	from coptic_sunday_school.hub import place_servant

	frappe.set_user("Administrator")
	diocese = _make("Diocese", "diocese_name", "Demo Diocese")
	governorate = _make("Governorate", "governorate_name", "Demo Governorate", diocese=diocese)
	church = _make("Church", "church_name", "Demo Church", governorate=governorate)
	service = _make("Sunday School Service", "service_name", "Demo Sunday School", church=church,
					meeting_days=[{"weekday": "Friday", "start_time": "18:00:00", "end_time": "19:30:00"}])
	class_a = _make("Sunday School Class", "class_name", "Demo Class A", service=service, grade="Primary 1")
	_make("Sunday School Class", "class_name", "Demo Class B", service=service, grade="Primary 2")
	for i, full_name in enumerate(STUDENTS):
		extra = {"user": None, "email": LOGINS["student"]} if i == 0 else {"no_email": 1}
		_person("Sunday School Student", full_name, classes=[{"class": class_a}], **extra)
	servant = _person("Sunday School Servant", "Demo Servant Supervisor", email=LOGINS["servant"])
	place_servant(servant, "Class Supervisor", class_a, class_a)
	out = {role: (login, _password(login)) for role, login in LOGINS.items()}
	frappe.db.commit()
	for role, (login, password) in out.items():
		print(f"DEMO {role}: login {login}  password {password}")
