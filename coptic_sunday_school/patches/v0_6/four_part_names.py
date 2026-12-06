import frappe

from coptic_sunday_school.person import PARTS, split_name


def execute():
	"""Names in four parts and the e-mail rule (2026-10-26), for the profiles made before: each full name split into
	the parts, and "Has no e-mail" ticked where there is none, so they still save. Written directly: nothing else
	about them changes."""
	for doctype in ("Sunday School Student", "Sunday School Servant"):
		for name, full_name, email in frappe.get_all(doctype, ["name", "full_name", "email"], as_list=True,
													  filters={"first_name": ["is", "not set"]}):
			values = dict(zip(PARTS, (p or None for p in split_name(full_name))))
			if not (email or "").strip():
				values["no_email"] = 1
			frappe.db.set_value(doctype, name, values, update_modified=False)
