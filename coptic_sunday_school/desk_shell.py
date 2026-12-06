"""The desk as an app (asked for on 2026-11-03): no sidebar, a bottom bar with the three pages and Me
(public/js/ss_shell.js), and everyone but a System Manager kept inside Sunday School.

boot_session tells the page what is Sunday School's: its pages, its doctypes (forms, lists, reports of them) and its
query reports, plus Data Import (the student lists are imported there). The data itself is guarded on the server as
always (permissions.py); this only keeps the screens inside the app."""

import hashlib
import os
import re
from functools import lru_cache

import frappe

from coptic_sunday_school.audit import MODULES

TABS = ("my-class", "church-structure", "people", "me")
ALSO = ("Data Import",)  # Frappe's own doctypes that belong to the app's work


def boot_session(bootinfo):
	user = frappe.session.user
	if user == "Guest":
		return
	bootinfo.ss_shell = {
		"tabs": [t for t in TABS if t != "church-structure" or sees_churches(user)],
		"free": "System Manager" in frappe.get_roles(user),  # may leave Sunday School (Frappe's own screens)
		"pages": frappe.get_all("Page", {"module": ["in", list(MODULES)]}, pluck="name", ignore_permissions=True),
		"doctypes": frappe.get_all("DocType", {"module": ["in", list(MODULES)]}, pluck="name", ignore_permissions=True) + list(ALSO),
		"reports": frappe.get_all("Report", {"module": ["in", list(MODULES)]}, pluck="name", ignore_permissions=True),
		"servant": frappe.db.get_value("Sunday School Servant", {"user": user}),
		"code": page_code(),
		"unread": frappe.db.count("SS Notification", {"user": user, "read": 0}),  # the bell's number (push.py)
	}
	from coptic_sunday_school.person import student_rules

	bootinfo.ss_student_rules = student_rules()  # what a student's form asks for (Sunday School Settings)



@lru_cache(maxsize=1)
def page_code():
	"""A stamp of the app's pages' code. Frappe keeps a page's code in the browser (localStorage) until the site's cache
	is cleared, which a deploy doesn't do, so a changed page kept running its old code (2026-11-05); the page drops
	those copies when this stamp changes (ss_shell.js)."""
	h = hashlib.md5()
	root = os.path.dirname(__file__)
	for folder, dirs, files in sorted(os.walk(root)):
		dirs.sort()
		if os.sep + "page" + os.sep not in folder + os.sep:
			continue
		for f in sorted(files):
			if f.endswith((".js", ".json", ".css", ".html")):
				with open(os.path.join(folder, f), "rb") as fh:
					h.update(f.encode() + fh.read())
	return h.hexdigest()[:12]


def sees_churches(user):
	"""The Churches tab is a service supervisor's and above (asked for on 2026-11-04), who sees there what is his; a
	class's servant still opens a church or a class from its link."""
	from coptic_sunday_school.permissions import ROLE_RANK, get_assignments, is_admin

	if is_admin(user):
		return True
	return any(ROLE_RANK.get(a.assignment_role, 0) >= ROLE_RANK["Service Supervisor"] for a in get_assignments(user))


DESK = re.compile(r"^/(desk|app)(/|$)")
FRONT = re.compile(r"^/(desk|app|apps)/?$")  # the desk's own first screen and the Apps screen


def keep_out_of_desk():
	"""hooks before_request: a student (a Website User) sent to a desk screen goes to his own page instead of Frappe's
	"Not permitted" (2026-11-04: the phone app opened the last desk screen of a servant who had used it before); and a
	signing in, whom Frappe sends to /desk, goes straight into Coptic Data, not to the screen of apps, whoever he is
	(2026-11-04). Only Me → All apps opens that screen (?all=1), for a System Manager's way to Frappe's own screens."""
	request = frappe.request
	if not request or request.method != "GET" or not (DESK.match(request.path) or FRONT.match(request.path)):
		return
	user = frappe.session.user
	if user in ("", "Guest", None):
		return
	from werkzeug.exceptions import HTTPException
	from werkzeug.utils import redirect

	if frappe.get_cached_value("User", user, "user_type") != "Website User":
		args = getattr(request, "args", None) or {}
		if FRONT.match(request.path) and not (request.path.startswith("/apps") and args.get("all")):
			raise HTTPException(response=redirect("/desk/" + TABS[0]))
		return
	from frappe.website.utils import get_home_page

	raise HTTPException(response=redirect("/" + (get_home_page() or "me").lstrip("/")))
