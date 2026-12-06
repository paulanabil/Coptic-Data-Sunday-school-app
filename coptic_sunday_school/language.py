"""Each user's language (asked for on 2026-11-03): Arabic unless he picks English. His first sign-in asks him once,
with Arabic chosen already: a dialog on the desk (public/js/ss_ui.js), a sheet on the student's page."""

import frappe
from frappe import _

CHOSEN = "ss_language_chosen"
LANGUAGES = {"ar": "العربيه", "en": "English"}
DEFAULT = "ar"


def ensure_language():
	"""The flag on User (after_migrate)."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_field

	create_custom_field("User", {
		"fieldname": CHOSEN, "fieldtype": "Check", "label": "Chose the language", "insert_after": "language",
		"read_only": 1, "no_copy": 1, "description": "Set when he picks his language on his first sign-in.",
	})


def arabic_for_everyone():
	"""Once (patches/v0_6/arabic_by_default): Arabic is the site's language (a new user's and the sign-in page's),
	and every user is in Arabic until he chooses on his next sign-in."""
	ensure_language()
	frappe.db.set_single_value("System Settings", "language", DEFAULT)
	frappe.db.sql("""update `tabUser` set language=%s where name not in ('Administrator', 'Guest')""", DEFAULT)
	frappe.clear_cache()


def must_choose(user=None):
	user = user or frappe.session.user
	if user in ("Administrator", "Guest"):
		return False
	return not frappe.db.get_value("User", user, CHOSEN)


def boot_session(bootinfo):
	bootinfo.ss_choose_language = must_choose()


def new_user(doc, method=None):
	"""A new user starts in Arabic (asked on his first sign-in)."""
	if not doc.get("language"):
		doc.language = DEFAULT


def on_user_validate(doc, method=None):
	"""Changing his own language in My Settings is choosing it too."""
	if not doc.is_new() and doc.name == frappe.session.user and doc.has_value_changed("language"):
		doc.set(CHOSEN, 1)


@frappe.whitelist(methods=["POST"])
def choose_language(language):
	if language not in LANGUAGES:
		frappe.throw(_("Invalid language"))
	if frappe.session.user == "Guest":
		frappe.throw(_("Please sign in"), frappe.PermissionError)
	frappe.db.set_value("User", frappe.session.user, {"language": language, CHOSEN: 1})
	frappe.clear_cache(user=frappe.session.user)
	return language
