import frappe


def execute():
	"""Profiles made before every profile was a login get theirs; the ones that can't are listed in the output."""
	from coptic_sunday_school.accounts import backfill_logins
	from coptic_sunday_school.install import ensure_accounts

	ensure_accounts()  # patches run before after_migrate
	out = backfill_logins()
	print(f"logins: {len(out.created)} made, {len(out.first_sign_in)} set to choose a password on first sign-in, "
		  f"{len(out.skipped)} profiles left without one")
	for s in out.skipped:
		print(f"  {s['name']} ({s['full_name']}): {s['reason']}")
	frappe.db.commit()
