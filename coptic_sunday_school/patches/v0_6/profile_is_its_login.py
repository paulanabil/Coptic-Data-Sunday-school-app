import frappe

from coptic_sunday_school.accounts import clean_mobile


def execute():
	"""Profiles from before accounts.sync_login copied the name: each login now has its profile's name, and its mobile
	when no other login signs in with it (a profile and its login are one account, delete_account.py)."""
	for dt in ("Sunday School Student", "Sunday School Servant"):
		for p in frappe.get_all(dt, {"user": ["is", "set"]}, ["name", "user", "full_name", "mobile"]):
			u = frappe.db.get_value("User", p.user, ["full_name", "mobile_no"], as_dict=True)
			if not u or p.user in frappe.STANDARD_USERS:
				continue
			values = {}
			if p.full_name and u.full_name != p.full_name:
				values.update(first_name=p.full_name, middle_name=None, last_name=None, full_name=p.full_name)
			mobile = clean_mobile(p.mobile)
			if mobile and u.mobile_no != mobile and not frappe.db.exists("User", {"mobile_no": mobile, "name": ["!=", p.user]}):
				values["mobile_no"] = mobile
			if values:
				frappe.db.set_value("User", p.user, values, update_modified=False)
