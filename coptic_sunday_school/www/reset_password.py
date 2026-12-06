import frappe
from frappe import _

from coptic_sunday_school.password_reset import code_email, masked
from coptic_sunday_school.telegram import bot_link

no_cache = 1


def get_context(context):
	"""Change a password (password_reset.py): signed in, with the current one or a code to his e-mail; signed out,
	with a code to the e-mail he gives."""
	guest = frappe.session.user == "Guest"
	email = None if guest else code_email(frappe.session.user)
	telegram = bot_link()
	if telegram and not guest and not frappe.db.get_value("User", frappe.session.user, "mobile_no"):
		telegram = None  # Telegram codes go to the account's mobile
	context.guest = guest
	context.by_email = guest or bool(email)
	context.telegram = telegram
	context.can_code = context.by_email or bool(telegram)
	context.sent_to = masked(email) if email else ""
	context.first = guest and bool(frappe.form_dict.get("first"))  # sent here by a first sign-in (ss_web.js)
	context.login = (frappe.form_dict.get("login") or "")[:140] if guest else ""
	context.title = _("Choose your password") if context.first else _("Reset Password")
	context.show_sidebar = False
	context.no_breadcrumbs = 1
	return context
