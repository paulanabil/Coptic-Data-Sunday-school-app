import json
import re

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school.arabic import normalize


class TestDesk(IntegrationTestCase):
	def test_sidebar_links_exist_and_labels_normalised(self):
		sb = frappe.get_doc("Sidebar", "Sunday School")
		self.assertEqual(sb.title, normalize(sb.title))
		links = [i for i in sb.items if i.type == "Link"]
		self.assertGreater(len(links), 25)
		for i in sb.items:  # English, and in Arabic spelled the way the church writes (ه, ى)
			ar = frappe._(i.label, lang="ar")
			self.assertNotEqual(ar, i.label, f"{i.label} has no Arabic")
			self.assertEqual(ar, normalize(ar), ar)
		for i in links:
			self.assertTrue(frappe.db.exists(i.link_type, i.link_to), f"{i.label} → {i.link_type} {i.link_to}")

	def test_every_label_has_its_arabic_and_english(self):
		"""Each user sees the app in his own language (2026-11-03): every label of our DocTypes, reports, pages and
		cards has an Arabic translation, and the Arabic values kept in data (the clergy titles) have English ones."""
		missing = set()
		for doctype in frappe.get_all("DocType", {"module": ["in", frappe.get_module_list("coptic_sunday_school")]}, pluck="name"):
			meta = frappe.get_meta(doctype)
			for text in [doctype] + [df.label for df in meta.fields if df.label] + [o for df in meta.fields if df.fieldtype == "Select"
																					 for o in (df.options or "").split("\n") if o.strip()]:
				if text.isascii() and not re.fullmatch(r"[a-z0-9_]+", text) and frappe._(text, lang="ar") == text:  # not icon names
					missing.add(text)
		for doctype, field in (("Report", "name"), ("Page", "title"), ("Number Card", "label")):
			for text in frappe.get_all(doctype, {"module": ["in", frappe.get_module_list("coptic_sunday_school")]}, pluck=field):
				if frappe._(text, lang="ar") == text:
					missing.add(text)
		self.assertFalse(missing, sorted(missing))
		self.assertEqual(frappe._("My Class", lang="ar"), "فصلى")
		self.assertEqual(frappe._("القس", lang="en"), "Rev.")

	def test_everyone_starts_in_arabic_and_picks_on_first_sign_in(self):
		from coptic_sunday_school.language import CHOSEN, choose_language, must_choose

		self.assertEqual(frappe.db.get_single_value("System Settings", "language"), "ar")
		u = frappe.get_doc({"doctype": "User", "email": "ss-test-lang@example.com", "first_name": "ss-test-lang",
							"send_welcome_email": 0}).insert(ignore_permissions=True)
		try:
			self.assertEqual(u.language, "ar")
			self.assertTrue(must_choose(u.name))
			frappe.set_user(u.name)
			try:
				choose_language("en")
			finally:
				frappe.set_user("Administrator")
			self.assertEqual(frappe.db.get_value("User", u.name, ["language", CHOSEN]), ("en", 1))
			self.assertFalse(must_choose(u.name))
		finally:
			frappe.delete_doc("User", u.name, force=True, ignore_permissions=True)

	def test_the_sidebar_shows_only_the_three_pages(self):
		shown = [(i.link_to, i.child) for i in frappe.get_doc("Sidebar", "Sunday School").items if not i.hidden]
		self.assertEqual(shown, [("my-class", 0), ("church-structure", 0), ("people", 0)])

	def test_workspace_cards_and_shortcuts_resolve(self):
		ws = frappe.get_doc("Workspace", "Sunday School")
		blocks = json.loads(ws.content)
		cards = [b["data"]["number_card_name"] for b in blocks if b["type"] == "number_card"]
		self.assertEqual(len(cards), 6)
		for name in cards:
			card = frappe.get_doc("Number Card", name)
			self.assertEqual(card.label, normalize(card.label))
		short = {s.label for s in ws.shortcuts}
		for b in blocks:
			if b["type"] == "shortcut":
				self.assertIn(b["data"]["shortcut_name"], short)


class TestDeskHome(IntegrationTestCase):
	def test_every_app_page_opens_in_the_sunday_school_sidebar(self):
		from frappe.boot import build_entity_module_map, get_module_sidebars

		frappe.set_user("Administrator")
		owned = build_entity_module_map(get_module_sidebars())
		ours = frappe.get_all("DocType", {"module": ["in", ["Church Structure", "People", "Attendance", "Points",
															"Follow-up", "Communication", "Administration"]],
										  "istable": 0}, pluck="name")
		listed = {i.link_to for i in frappe.get_doc("Sidebar", "Sunday School").items if i.type == "Link"}
		reports = frappe.get_all("Report", {"module": ["in", ["Attendance", "People"]], "is_standard": "Yes"}, pluck="name")
		self.assertTrue(set(reports) <= listed, set(reports) - listed)  # every report is in the sidebar (hidden)
		# only the three pages show (2026-11-02), so only they claim the sidebar; a form or list no shown row
		# names keeps the sidebar on screen (Frappe's sidebar.js)
		for dt in ours + reports + ["my-class", "church-structure", "people"]:
			self.assertIn(owned.get(dt), (None, "Sunday School"), dt)
		self.assertEqual(owned.get("my-class"), "Sunday School")

	def test_login_lands_in_the_app_and_new_users_get_the_home(self):
		self.assertEqual(frappe.db.get_single_value("System Settings", "default_app"), "coptic_sunday_school")
		u = frappe.get_doc({"doctype": "User", "email": "ss-desk-home@example.com", "first_name": "Home",
							"send_welcome_email": 0}).insert(ignore_permissions=True)
		self.assertEqual(u.default_workspace, "Sunday School")
		# a student's login (a Website User) gets no desk home: it would land him on "Not permitted"
		w = frappe.get_doc({"doctype": "User", "email": "ss-desk-home-student@example.com", "first_name": "Student",
							"user_type": "Website User", "send_welcome_email": 0}).insert(ignore_permissions=True)
		self.assertFalse(w.default_workspace)
		frappe.db.set_value("User", w.name, "default_workspace", "Sunday School")
		from unittest.mock import patch

		from coptic_sunday_school.install import ensure_desk_home
		with patch("frappe.db.commit"):  # the test's users stay inside its transaction
			ensure_desk_home()  # and the ones that have it lose it on migrate
		self.assertFalse(frappe.db.get_value("User", w.name, "default_workspace"))
		# and signing in sends him to his own page, not to the app's desk route
		from frappe.apps import get_default_path

		frappe.set_user(w.name)
		try:
			self.assertNotIn("/desk", get_default_path() or "")
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(next(a["route"] for a in frappe.get_hooks("add_to_apps_screen") if a["name"] == "coptic_sunday_school"), "/desk/my-class")  # a servant's: فصلى

	def test_the_desk_is_the_app_and_only_a_system_manager_leaves_it(self):
		from coptic_sunday_school import desk_shell
		from coptic_sunday_school.tests.test_scope_permissions import _user

		boot = frappe._dict()
		frappe.set_user(_user("shell-servant", roles=("SS Servant",)))
		try:
			desk_shell.boot_session(boot)
		finally:
			frappe.set_user("Administrator")
		s = boot.ss_shell
		self.assertFalse(s["free"])
		self.assertTrue({"my-class", "church-structure", "people", "me"} <= set(s["pages"]))  # the bar's four tabs
		self.assertIn("Sunday School Student", s["doctypes"])
		self.assertNotIn("User", s["doctypes"])  # Frappe's own screens are not his
		self.assertEqual(s["tabs"], ["my-class", "people", "me"])  # Churches: a service supervisor's and above
		self.assertEqual(frappe.db.get_value("Page", "me", "module"), "Administration")
		desk_shell.boot_session(boot)
		self.assertTrue(boot.ss_shell["free"])  # Administrator: everything
		self.assertIn("church-structure", boot.ss_shell["tabs"])

	def test_a_student_sent_to_the_desk_goes_to_his_own_page(self):
		"""The phone app opened the last desk screen of a servant who used it before: a student got "Not permitted"
		(2026-11-04). Now he is sent to his home page; a servant stays."""
		from types import SimpleNamespace
		from unittest.mock import patch

		from werkzeug.exceptions import HTTPException

		from coptic_sunday_school.desk_shell import keep_out_of_desk
		from coptic_sunday_school.tests.test_scope_permissions import _user

		student = frappe.get_doc({"doctype": "User", "email": "ss-desk-out-student@example.com", "first_name": "Student",
								  "user_type": "Website User", "send_welcome_email": 0}).insert(ignore_permissions=True)
		student.add_roles("SS Student")
		servant = _user("desk-out-servant", roles=("SS Servant",))

		def visit(user, path, method="GET", args=None):
			frappe.set_user(user)
			try:
				with patch.object(frappe.local, "request", SimpleNamespace(path=path, method=method, args=args or {}), create=True):
					keep_out_of_desk()
				return None
			except HTTPException as e:
				return e.response.headers["Location"]
			finally:
				frappe.set_user("Administrator")

		self.assertEqual(visit(student.name, "/desk/my-class"), "/student")
		self.assertEqual(visit(student.name, "/app"), "/student")
		self.assertIsNone(visit(student.name, "/student"))
		self.assertIsNone(visit(student.name, "/desk/my-class", "POST"))
		self.assertIsNone(visit(servant, "/desk/my-class"))
		self.assertIsNone(visit("Guest", "/desk/my-class"))  # Frappe sends him to sign in, then on
		# anyone signed in on the web lands in Coptic Data, not on the screen of apps (2026-11-04)
		for path in ("/desk", "/desk/", "/app", "/apps"):
			self.assertEqual(visit(servant, path), "/desk/my-class")
			self.assertEqual(visit("Administrator", path), "/desk/my-class")
		self.assertIsNone(visit("Administrator", "/apps", args={"all": "1"}))  # Me → All apps
		self.assertEqual(visit(student.name, "/apps"), "/student")

	def test_the_offline_copy_is_served_from_the_root(self):
		from coptic_sunday_school.offline import ServiceWorker

		sw = ServiceWorker(path="/sw.js")
		self.assertTrue(sw.can_render())
		self.assertFalse(ServiceWorker(path="/student").can_render())
		r = sw.render()
		self.assertEqual(r.headers["Service-Worker-Allowed"], "/")
		self.assertIn("application/javascript", r.headers["Content-Type"])
		self.assertIn("OfflineError", r.get_data(as_text=True))  # a change offline asks for the network
