import frappe

from coptic_sunday_school.accounts import clean_mobile


def execute():
	"""Numbers saved before clean_phones: every phone field, an Egyptian mobile as +20… (accounts.clean_mobile)."""
	fields = frappe.get_all("DocField", {"fieldtype": "Data", "options": "Phone"}, ["parent", "fieldname"]) \
		+ frappe.get_all("Custom Field", {"fieldtype": "Data", "options": "Phone"}, ["dt as parent", "fieldname"])
	for f in fields:
		if frappe.get_meta(f.parent).issingle or not frappe.db.has_column(f.parent, f.fieldname):
			continue
		for name, value in frappe.get_all(f.parent, {f.fieldname: ["is", "set"]}, ["name", f.fieldname], as_list=True):
			new = clean_mobile(value)
			if new != value and not (f.parent == "User" and frappe.db.exists("User", {f.fieldname: new})):
				frappe.db.set_value(f.parent, name, f.fieldname, new, update_modified=False)
