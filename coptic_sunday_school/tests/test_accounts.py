"""A student / servant profile with an e-mail is a login (one ticked "Has no e-mail" has none): made with the
profile, signed in by e-mail or mobile, any password
until the first one is chosen, and profiles from before get theirs (accounts.py). Imports: test_import_mapping."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.auth import LoginManager
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import accounts, mobile
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, build_scope_fixtures


def has_password(user):
	return accounts._has_password(user)


class TestAccounts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.local.request = None
		frappe.local.form_dict = frappe._dict()
		frappe.set_user("Administrator")

	def student(self, name, **kw):
		return _ins({"doctype": "Sunday School Student", "full_name": f"{P}{name}", "classes": [{"class": self.t.c1}], **kw},
					confirmed_not_duplicate=True)

	def servant(self, name, **kw):
		return _ins({"doctype": "Sunday School Servant", "full_name": f"{P}{name}", **kw})

	def web_login(self, usr, pwd):
		"""Frappe's web sign-in up to the password check: before_login hooks, then LoginManager.authenticate."""
		frappe.set_user("Guest")
		frappe.local.request_ip = "127.0.0.1"
		frappe.local.form_dict = frappe._dict(usr=usr, pwd=pwd)
		accounts.before_login()
		manager = LoginManager.__new__(LoginManager)
		manager.user = None
		with patch.object(frappe.db, "commit"):  # a failed sign-in commits its log entry (LoginManager.fail)
			manager.authenticate()
		return manager.user

	def phone_login(self, usr, pwd):
		frappe.set_user("Guest")
		frappe.local.request_ip = "127.0.0.1"
		manager = LoginManager.__new__(LoginManager)
		manager.user = None
		frappe.local.login_manager = manager
		frappe.local.request = frappe._dict(headers={}, path="/api/method/coptic_sunday_school.mobile.login")
		with patch.object(frappe.db, "commit"):
			return mobile.login.__wrapped__(usr, pwd, device_name="Test phone", platform="ios")

	def as_phone(self, token, method):
		frappe.set_user("Guest")
		frappe.local.form_dict = frappe._dict()
		frappe.local.request = frappe._dict(headers={mobile.DEVICE_HEADER: token},
											path=f"/api/method/coptic_sunday_school.mobile.{method}")
		mobile.authenticate()

	# ---- made with the profile ----

	def test_new_profiles_are_logins(self):
		s = self.student("Login Student", email=f"{P}Login.Student@Example.com", mobile="٠١٢ ٣٤٥-٦٧٨٩٠")
		u = frappe.get_doc("User", s.user)
		self.assertEqual((u.name, u.mobile_no, u.enabled), (f"{P}login.student@example.com".lower(), "+201234567890", 1))
		self.assertIn("SS Student", frappe.get_roles(u.name))
		self.assertEqual(u.get(accounts.LOGIN_FLAG), 1)
		self.assertFalse(has_password(u.name))  # no password until the first sign-in chooses one

		sv = self.servant("Mobile Servant", email=f"{P}mobile.servant@example.com", mobile="+20 111 222 3334")
		u = frappe.get_doc("User", sv.user)
		self.assertEqual((u.name, u.mobile_no), (f"{P}mobile.servant@example.com", "+201112223334"))
		self.assertIn("SS Servant", frappe.get_roles(u.name))

	def test_no_email_signs_in_with_the_mobile(self):
		before = frappe.db.count("User")
		with self.assertRaises(frappe.MandatoryError):  # an e-mail, or "Has no e-mail" ticked
			frappe.get_doc({"doctype": "Sunday School Student", "full_name": f"{P}Nobody At All", "address": "Here", "gender": "Male",
							"mobile": "01000000999", "classes": [{"class": self.t.c1}]}).insert(ignore_permissions=True)
		sv = self.servant("Nobody", no_email=1)  # neither e-mail nor mobile: no login
		self.assertEqual((sv.user, frappe.db.count("User")), (None, before))
		# "Has no e-mail" with a mobile: a mobile login (2026-11-18), which signs in by that mobile
		s = self.student("Mobile Only", no_email=1, email="ignored@example.com", mobile="0100 000 0999")
		self.assertEqual((s.email, s.user), (None, "201000000999@mobile.invalid"))
		u = frappe.get_doc("User", s.user)
		self.assertEqual((u.mobile_no, u.get(accounts.LOGIN_FLAG)), ("+201000000999", 1))
		self.assertIn("SS Student", frappe.get_roles(u.name))
		self.assertEqual(accounts.find_user("01000000999"), s.user)
		ms = self.servant("Mobile Servant Only", no_email=1, mobile="01000000998")
		self.assertEqual(ms.user, "201000000998@mobile.invalid")
		self.assertIn("SS Servant", frappe.get_roles(ms.user))
		# his brother on the same phone: saved, with no login of his own (never stops the save)
		b = self.student("Mobile Brother", no_email=1, mobile="01000000999")
		self.assertIsNone(b.user)
		self.assertEqual(frappe.db.count("User", {"mobile_no": "+201000000999"}), 1)
		# or merged into that login when asked
		m = self.student("Mobile Merged", no_email=1, mobile="01000000999", merge_into_login=1)
		self.assertEqual(m.user, s.user)
		# an older one without a login gets it on his next save
		frappe.db.set_value("Sunday School Servant", sv.name, "mobile", "01000000997")
		doc = frappe.get_doc("Sunday School Servant", sv.name)
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.user, "201000000997@mobile.invalid")

	def test_email_and_mobile_stay_unique(self):
		first = self.student("First", email=f"{P}first@example.com", mobile="01000000101")
		# a brother with his own e-mail on the same phone: asked to change it or merge (2026-11-10)
		with self.assertRaises(accounts.ContactConflict):
			self.student("Brother", email=f"{P}brother@example.com", mobile="01000000101")
		with self.assertRaises(accounts.ContactConflict):
			self.student("Same Mail", email=f"{P}FIRST@example.com")
		# servants never share one, whoever has it
		with self.assertRaises(accounts.LoginTakenError):
			self.servant("Other", email=f"{P}FIRST@example.com")
		with self.assertRaises(accounts.LoginTakenError):
			self.servant("Other Mobile", email=f"{P}other.mobile@example.com", mobile="0100 000 0101")
		self.assertEqual(frappe.db.count("User", {"mobile_no": "+201000000101"}), 1)
		self.assertEqual(frappe.db.get_value("Sunday School Student", first.name, "user"), first.user)

	def test_check_contact_shows_little_and_offers_merge(self):
		first = self.student("Check First", email=f"{P}check.first@example.com", mobile="01000000111")
		r = accounts.check_contact("Sunday School Student", email=f"{P}CHECK.first@example.com", mobile="01000000999")
		self.assertTrue(r["can_merge"] and not r["blocked"])
		self.assertEqual(r["conflicts"][0]["name"], f"{P}Check F**** F****")  # first name whole, the rest masked
		self.assertEqual(set(r["conflicts"][0]), {"name", "by"})  # nothing of where he is
		self.assertEqual(r["conflicts"][0]["by"], ["email"])
		servant_on_student = accounts.check_contact("Sunday School Servant", mobile="0100 000 0111")
		self.assertFalse(servant_on_student["blocked"])  # a servant takes a student's contact (priority), and is told
		self.assertTrue(servant_on_student["notice"])
		two = accounts.check_contact("Sunday School Student", email=f"{P}check.first@example.com", mobile="01000000111")
		self.assertTrue(two["can_merge"])  # both belong to the same login
		self.assertFalse(accounts.check_contact("Sunday School Student", email=f"{P}free@example.com")["conflicts"])
		self.assertEqual(first.user, frappe.db.get_value("Sunday School Student", first.name, "user"))

	def test_a_new_student_can_be_merged_into_a_servants_login(self):
		sv = self.servant("Offer Servant", email=f"{P}offer.servant@example.com", mobile="01000000141")
		r = accounts.check_contact("Sunday School Student", email=f"{P}offer.servant@example.com")
		self.assertTrue(r["can_merge"] and not r["blocked"] and r["conflicts"])
		self.assertFalse(r["notice"])  # merging is offered: no "no login of his own" warning
		st = self.student("Offer Kid", email=f"{P}offer.servant@example.com", merge_into_login=1)
		self.assertEqual(st.user, sv.user)
		self.assertIn("SS Student", frappe.get_roles(sv.user))  # the login opens the student's pages too

	def test_a_servant_and_his_student_profile_are_one_at_a_time(self):
		from coptic_sunday_school.permissions import servant_of, student_of

		sv = self.servant("Both Ways", email=f"{P}both.ways@example.com", mobile="01000000131")
		st = self.student("Both Ways Kid", email=f"{P}both.ways@example.com", merge_into_login=1)
		self.assertEqual(st.user, sv.user)
		frappe.local.request = frappe._dict(headers={}, cookies={})
		accounts.forget_profile(user=sv.user)
		self.assertEqual((servant_of(sv.user), student_of(sv.user)), (sv.name, None))  # nothing picked: the servant only
		frappe.local.request = frappe._dict(headers={"X-SS-Profile": st.name}, cookies={})
		self.assertEqual((servant_of(sv.user), student_of(sv.user)), (None, st.name))  # the student picked: him only
		frappe.local.request = frappe._dict(headers={"X-SS-Profile": sv.name}, cookies={})
		self.assertEqual((servant_of(sv.user), student_of(sv.user)), (sv.name, None))

	def test_merged_student_shares_the_login_and_it_asks_who(self):
		first = self.student("Merge First", email=f"{P}merge.first@example.com", mobile="01000000121")
		before = frappe.db.count("User")
		second = self.student("Merge Second", email=f"{P}merge.first@example.com", merge_into_login=1)
		self.assertEqual((second.user, frappe.db.count("User")), (first.user, before))
		self.assertEqual(second.merge_into_login, 0)
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": first.user, "document_name": second.name}))
		frappe.set_user(first.user)
		profiles = accounts.my_profiles()
		self.assertEqual({p["name"] for p in profiles}, {first.name, second.name})
		self.assertEqual(sum(p["active"] for p in profiles), 1)
		from coptic_sunday_school.permissions import student_of

		self.assertIn(student_of(first.user), {first.name, second.name})
		frappe.local.request = frappe._dict(headers={}, cookies={})
		self.assertTrue(accounts.must_choose_profile())  # none picked in this visit: the "which account?" page first
		frappe.local.request = frappe._dict(headers={"X-SS-Profile": second.name}, cookies={})
		self.assertFalse(accounts.must_choose_profile())
		self.assertEqual((accounts.chosen_kind(), accounts.profile_home(second.name)), ("student", "/student"))
		self.assertEqual(student_of(first.user), second.name)
		self.assertEqual([p["name"] for p in accounts.my_profiles() if p["active"]], [second.name])
		# two different logins can't both be merged into
		other = self.student("Merge Other", email=f"{P}merge.other@example.com", mobile="01000000122")
		with self.assertRaises(accounts.ContactConflict):
			self.student("Merge Two Owners", email=f"{P}merge.other@example.com", mobile="01000000121", merge_into_login=1)
		self.assertTrue(other.user)

	def test_student_who_serves_keeps_one_login(self):
		s = self.student("Both", email=f"{P}both@example.com")
		sv = self.servant("Both", email=f"{P}both@example.com")
		self.assertEqual(sv.user, s.user)
		self.assertTrue({"SS Student", "SS Servant"} <= set(frappe.get_roles(s.user)))
		frappe.delete_doc("Sunday School Servant", sv.name, ignore_permissions=True)  # the student keeps the login
		self.assertTrue(frappe.db.get_value("User", s.user, "enabled"))
		self.assertNotIn("SS Servant", frappe.get_roles(s.user))

	def test_deleted_profile_takes_its_login(self):
		s = self.servant("Gone", email=f"{P}gone@example.com")  # (a student's enrollments keep him from being deleted)
		user = s.user
		frappe.delete_doc("Sunday School Servant", s.name, ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("User", user, "enabled"))  # deleted, or disabled where still referenced

	def test_edited_contact_becomes_the_login(self):
		sv = self.servant("Edited", mobile="01000000201")
		sv.reload()
		sv.mobile, sv.email = "01000000202", f"{P}edited@example.com"
		sv.flags.ignore_permissions = True
		sv.save()
		self.assertEqual(sv.user, f"{P}edited@example.com".lower())
		self.assertEqual(frappe.db.get_value("User", sv.user, "mobile_no"), "+201000000202")
		self.assertEqual(frappe.db.get_value("Sunday School Servant", sv.name, "user"), sv.user)

	# ---- sign-in ----

	def first_sign_in(self, user, password="New-Pass-123"):
		"""The first sign-in: a code to the login's e-mail chooses the password (password_reset.py)."""
		from coptic_sunday_school import password_reset

		frappe.set_user("Guest")
		frappe.local.login_manager = MagicMock()
		frappe.local.request = None  # as a test, outside a request: no rate limit carried over from earlier runs
		with patch.object(password_reset.secrets, "randbelow", return_value=246810), patch.object(frappe, "sendmail") as mail:
			password_reset.send_code(user)
		self.assertEqual(mail.call_args.kwargs["recipients"], [frappe.db.get_value("User", user, "email")])
		password_reset.reset_with_code("246810", password, login=user)
		frappe.set_user("Administrator")

	def test_first_sign_in_is_a_code_by_email_then_only_the_new_password(self):
		s = self.student("Signs In", email=f"{P}signs.in@example.com", mobile="01000000301")
		# no password opens a new login: the web tells it to get its code (ss_web.js takes it there), the phone refuses
		for wrong in ("anything", ""):
			with self.assertRaises(accounts.FirstSignInError):
				self.web_login(f"{P}Signs.In@example.com", wrong)
		with self.assertRaises(frappe.AuthenticationError):
			self.phone_login("01000000301", "")
		self.assertTrue(frappe.db.get_value("User", s.user, accounts.LOGIN_FLAG))

		self.assertTrue(accounts.is_first_sign_in("01000000301"))  # the sign-in page, no password typed

		self.first_sign_in(f"{P}signs.in@example.com")
		self.assertFalse(frappe.db.get_value("User", s.user, accounts.LOGIN_FLAG))
		self.assertFalse(accounts.is_first_sign_in("01000000301"))
		self.assertFalse(accounts.is_first_sign_in("nobody-ss-test@example.com"))

		# now only the new password works, by e-mail or mobile; a wrong one is just wrong
		for wrong in ("anything", ""):
			with self.assertRaises(frappe.AuthenticationError) as raised:
				self.web_login("01000000301", wrong)
			self.assertNotIsInstance(raised.exception, accounts.FirstSignInError)
		self.assertEqual(self.web_login("01000000301", "New-Pass-123"), s.user)
		self.assertEqual(self.web_login(f"{P}signs.in@example.com", "New-Pass-123"), s.user)
		self.assertEqual(self.phone_login(f"{P}signs.in@example.com", "New-Pass-123")["user"], s.user)

	def test_a_phone_session_from_before_can_only_choose_its_password(self):
		"""A phone signed in under the old rule (any password) still has to choose one before anything else."""
		s = self.student("Old Phone", email=f"{P}old.phone@example.com", mobile="01000000302")
		from frappe.utils.password import update_password

		update_password(s.user, "Temp-Pass-123")  # as the old rule did, then signed in
		out = self.phone_login("01000000302", "Temp-Pass-123")
		self.assertTrue(out["must_set_password"])
		with self.assertRaises(accounts.PasswordNotSetError):
			self.as_phone(out["token"], "home")
		self.as_phone(out["token"], "set_first_password")
		with self.assertRaises(frappe.ValidationError):
			mobile.set_first_password("short")
		self.assertNotIn("must_set_password", mobile.set_first_password("New-Pass-123"))
		self.assertFalse(frappe.db.get_value("User", s.user, accounts.LOGIN_FLAG))
		self.as_phone(out["token"], "home")  # the same phone goes on
		self.assertEqual(frappe.session.user, s.user)

	def test_mobile_signs_in_with_or_without_the_country_key(self):
		s = self.student("Country Key", email=f"{P}country.key@example.com", mobile="+201000000781")
		for typed in ("01000000781", "0100 000 0781", "201000000781", "00201000000781", "1000000781", "+201000000781"):
			self.assertEqual(accounts.find_user(typed), s.user, typed)
		self.first_sign_in(s.user)
		self.assertEqual(self.web_login("01000000781", "New-Pass-123"), s.user)  # the web sign-in
		self.assertEqual(self.phone_login("01000000781", "New-Pass-123")["user"], s.user)  # and the phone's
		self.assertIsNone(accounts.find_user("01000000789"))  # another number is still nobody
		local = self.student("Local Form", email=f"{P}local.form@example.com", mobile="01000000782")
		self.assertEqual(accounts.find_user("+201000000782"), local.user)  # typed without the key, found with it

	def test_every_mobile_is_saved_with_the_country_key(self):
		s = self.student("Saved Key", email=f"{P}saved.key@example.com", mobile="0100 000 0783",
						 father_mobile="+01000000784", mother_mobile="٠١٠٠٠٠٠٠٧٨٥")
		self.assertEqual((s.mobile, s.father_mobile, s.mother_mobile), ("+201000000783", "+201000000784", "+201000000785"))
		self.assertEqual(frappe.db.get_value("User", s.user, "mobile_no"), "+201000000783")
		self.assertEqual(accounts.find_user("01000000783"), s.user)  # and signs in as typed
		self.assertEqual(accounts.clean_mobile("+44 7700 900123"), "+447700900123")  # another country's stays as it is
		self.assertEqual(accounts.clean_mobile("0223456789"), "0223456789")  # and so does a landline
		for typed in ("0201000000783", "+2001000000783", "\u200e01000000783", "\u00a001000000783", "0100\u200b0000783"):
			self.assertEqual(accounts.clean_mobile(typed), "+201000000783", typed)  # slips and invisible marks from a phone

	def test_web_session_is_sent_to_choose_its_password(self):
		from werkzeug.exceptions import HTTPException

		s = self.student("Web First", mobile="01000000401")  # a session from before (any password then)
		frappe.set_user(s.user)
		frappe.local.form_dict = frappe._dict()
		frappe.local.request = frappe._dict(path="/desk", method="GET", args={})
		with patch.object(frappe.db, "commit"), self.assertRaises(HTTPException) as page:
			accounts.guard_web()
		location = page.exception.response.headers["Location"]
		self.assertIn("/update-password?key=", location)
		frappe.local.request = frappe._dict(path="/api/method/frappe.client.get_list", method="POST", args={})
		with self.assertRaises(accounts.PasswordNotSetError):
			accounts.guard_web()
		for path in ("/api/method/login", "/api/method/frappe.core.doctype.user.user.update_password", "/assets/frappe/x.js"):
			frappe.local.request = frappe._dict(path=path, method="POST", args={})
			accounts.guard_web()  # allowed
		# the update-password page's own calls: a POST to "/" with the method in cmd
		frappe.local.request = frappe._dict(path="/", method="POST", args={})
		for cmd in ("frappe.core.doctype.user.user.update_password", "frappe.core.doctype.user.user.test_password_strength"):
			frappe.local.form_dict = frappe._dict(cmd=cmd)
			accounts.guard_web()  # allowed
		frappe.local.form_dict = frappe._dict(cmd="frappe.client.get_list")
		with self.assertRaises(accounts.PasswordNotSetError):
			accounts.guard_web()
		frappe.local.form_dict = frappe._dict()
		# its Confirm button works when the browser fills the passwords in (no key pressed)
		self.assertIn("/assets/coptic_sunday_school/js/ss_web.js", " ".join(frappe.get_hooks("web_include_js")))
		# Frappe's update-password page (by its key) chooses it: the guard lets go
		frappe.set_user("Administrator")
		frappe.get_doc("User", s.user).validate_reset_password()
		frappe.set_user(s.user)
		frappe.local.request = frappe._dict(path="/desk", method="GET", args={})
		accounts.guard_web()

	def test_password_set_by_an_administrator_ends_the_first_sign_in(self):
		s = self.servant("Admin Set", email=f"{P}admin.set@example.com")
		u = frappe.get_doc("User", s.user)
		u.new_password = "Admin-Typed-1"
		u.save(ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("User", s.user, accounts.LOGIN_FLAG))
		with self.assertRaises(frappe.AuthenticationError):
			self.web_login(s.user, "anything")

	# ---- profiles from before ----

	def test_backfill_gives_older_profiles_logins(self):
		with_contact = self.student("Old One", mobile="01000000501")
		without = self.servant("Old Two", email=f"{P}old.two@example.com")
		taken = self.student("Old Three", email=f"{P}old.three@example.com")
		old_user = without.user
		for doc in (with_contact, without, taken):  # as made before profiles were logins
			frappe.db.set_value(doc.doctype, doc.name, "user", None)
			frappe.delete_doc("User", doc.user, ignore_permissions=True, force=True)
		frappe.db.set_value("Sunday School Servant", without.name, "email", None)
		self.student("Owner", email=f"{P}old.three@example.com")  # someone else signs in with it now
		linked_no_password = self.t.students[2][1]  # a fixture login that never had a password

		out = accounts.backfill_logins()
		user = frappe.db.get_value("Sunday School Student", with_contact.name, "user")
		self.assertEqual(frappe.db.get_value("User", user, ["mobile_no", accounts.LOGIN_FLAG]), ("+201000000501", 1))
		self.assertIn("SS Student", frappe.get_roles(user))
		self.assertIn({"doctype": "Sunday School Student", "name": with_contact.name, "user": user}, out.created)
		skipped = {s["name"]: s["reason"] for s in out.skipped}
		self.assertIn("needs an e-mail", skipped[without.name])
		self.assertIn("already the login", skipped[taken.name])
		self.assertFalse(frappe.db.exists("User", old_user))
		if not has_password(linked_no_password):
			self.assertIn(linked_no_password, out.first_sign_in)
			self.assertTrue(frappe.db.get_value("User", linked_no_password, accounts.LOGIN_FLAG))
		self.assertEqual(accounts.backfill_logins().created, [])  # runs again safely

		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):
			accounts.backfill_logins()
