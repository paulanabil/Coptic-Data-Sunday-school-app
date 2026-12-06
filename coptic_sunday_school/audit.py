"""Tamper-resistant audit trail for everything that happens in the Sunday School app.

Wired in hooks.py as doc_events on "*"; only our modules plus account/permission doctypes are logged.
SS Audit Log rows can't be edited or deleted through the app (see its controller).
"""

import json

import frappe
from frappe.utils import now_datetime

MODULES = {
	"Church Structure", "People", "Attendance", "Points", "Follow-up", "Communication", "Administration",
}
ACCOUNT_DOCTYPES = {"User", "Has Role", "User Permission", "Role", "Custom DocPerm", "DocShare"}
SKIP = {"SS Audit Log"}
IGNORED_FIELDS = {"modified", "modified_by", "creation", "owner", "idx", "lft", "rgt", "_user_tags", "_comments",
				  "_assign", "_liked_by", "_seen", "last_login", "last_active", "last_ip", "login_after",
				  "login_before", "api_secret", "new_password", "reset_password_key", "last_reset_password_key_generated_on"}


def _tracked(doc):
	if doc.doctype in SKIP or frappe.flags.in_install or frappe.flags.in_migrate:
		return False
	if doc.doctype in ACCOUNT_DOCTYPES:
		return True
	return getattr(doc.meta, "module", None) in MODULES


def _church_of(doc):
	for field in ("church", "to_church", "from_church"):
		if doc.get(field):
			return doc.get(field)
	churches = doc.get("churches")  # a student's / servant's list: the first one
	return churches[0].church if churches else None


def _diff(doc):
	before = doc.get_doc_before_save()
	if not before:
		return None
	changes = {}
	for df in doc.meta.fields:
		fn = df.fieldname
		if fn in IGNORED_FIELDS or df.fieldtype in ("Section Break", "Column Break", "Tab Break", "HTML"):
			continue
		if df.fieldtype in ("Table", "Table MultiSelect"):
			old = [r.as_dict(no_default_fields=True) for r in before.get(fn) or []]
			new = [r.as_dict(no_default_fields=True) for r in doc.get(fn) or []]
			if json.dumps(old, default=str, sort_keys=True) != json.dumps(new, default=str, sort_keys=True):
				changes[fn] = {"old": old, "new": new}
			continue
		if df.fieldtype == "Password":
			if doc.get(fn) != before.get(fn):
				changes[fn] = "changed"
			continue
		if doc.get(fn) != before.get(fn):
			changes[fn] = {"old": before.get(fn), "new": doc.get(fn)}
	return changes


def write(action, doc=None, *, ref_doctype=None, ref_name=None, summary=None, changes=None, church=None):
	"""Insert one audit row. Never raises into the caller's transaction."""
	try:
		frappe.get_doc({
			"doctype": "SS Audit Log",
			"timestamp": now_datetime(),
			"user": frappe.session.user,
			"action": action,
			"ref_doctype": ref_doctype or (doc and doc.doctype),
			"ref_name": ref_name or (doc and str(doc.name)),
			"church": church or (doc and _church_of(doc)),
			"ip_address": getattr(frappe.local, "request_ip", None),
			"summary": summary,
			"changes": json.dumps(changes, default=str, ensure_ascii=False, indent=1) if changes else None,
		}).insert(ignore_permissions=True, ignore_links=True)
	except Exception:
		frappe.log_error("SS audit write failed")


def on_insert(doc, method=None):
	if _tracked(doc):
		write("Create", doc, changes=doc.as_dict(no_default_fields=True, convert_dates_to_str=True)
			  if doc.doctype not in ACCOUNT_DOCTYPES else None)


def on_update(doc, method=None):
	if not _tracked(doc) or doc.flags.in_insert:
		return
	changes = _diff(doc)
	if changes == {}:
		return
	action = "Permission Change" if doc.doctype in ACCOUNT_DOCTYPES or "roles" in (changes or {}) else "Update"
	write(action, doc, changes=changes)


def on_submit(doc, method=None):
	if _tracked(doc):
		write("Submit", doc)


def on_cancel(doc, method=None):
	if _tracked(doc):
		write("Cancel", doc)


def on_trash(doc, method=None):
	if _tracked(doc):
		write("Delete", doc, summary=f"Deleted {doc.doctype} {doc.name}",
			  changes=doc.as_dict(no_default_fields=True, convert_dates_to_str=True))


def on_login(login_manager=None):
	write("Login", ref_doctype="User", ref_name=frappe.session.user)


def log_view(doc, summary=None):
	"""Call from APIs that expose sensitive student data (requirement: audit access to sensitive records)."""
	write("View", doc, summary=summary)
