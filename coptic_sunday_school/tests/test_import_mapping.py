"""Every column of the church's Excel template must land in a profile field (students and servants),
using Frappe's own Data Import code, exactly as the import page runs it."""

import io

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school.arabic import normalize

STUDENT_HEADERS = {
	# Excel header (as the church writes it) → fieldname
	"Name": "full_name", "Gender": "gender", "Mobile": "mobile", "E-mail": "email",
	"Church Membership ID": "church_membership_id", "Date of Birth": "date_of_birth",
	"Grade /Academic Year": "grade", "Sunday School Class": "class", "Address": "address", "Area": "area", "City": "city", "State": "state",
	"Country": "country", "Father Name": "father_name", "Father Mobile": "father_mobile",
	"Father E-mail": "father_email", "Mother Name": "mother_name", "Mother Mobile": "mother_mobile",
	"Mother E-mail": "mother_email", "Parent Name": "parent_name", "Parent Mobile": "parent_mobile",
	"Parent E-mail": "parent_email", "شماس": "deacon", "تاريخ الزواج": "marriage_date",
	"أب الاعتراف": "confession_father", "ملاحظات": "notes", "خدمات أخرى": "other_services",
	"كنائس أخرى": "other_churches", "الزوج أو الزوجة": "spouse_name", "خادم الافتقاد": "followup_servant",
	"مدرسة/كلية": "school_or_college", "إخوة و أخوات": "siblings", "هوايات": "hobbies", "Facebook": "facebook",
	"QR Code": "qr_code", "Student Image": "student_image",
}
# what the church writes → what the profile stores (titles and aliases resolved by the import)
STORED = {"gender": "Male", "country": "Egypt", "grade": "Primary 6"}
# the church's servants sheet ("Servants 3.xlsx"): the students' template with "Class" for the grade and the
# photo column still titled "Student Image"; Gender and Grade aren't in it but have fields too
SERVANT_HEADERS = {
	**{h: fn for h, fn in STUDENT_HEADERS.items() if h not in ("Sunday School Class", "QR Code", "Student Image")},
	"Church": "church", "Service": "service", "Class": "class", "Student Image": "servant_image",
	"Title": "title",  # a servant's (Father, Deacon); students have none since 2026-10-26
}
PLACE_COLUMNS = ("church", "service", "class")  # each fills one row of the servant's Church / Service / Class list

SAMPLE = {
	"title": "Mr", "full_name": "Import Test Student", "gender": "m", "mobile": "+201000001111",
	"email": "import.test@example.com", "church_membership_id": "M-123", "date_of_birth": "2014-05-02",
	"grade": "الصف السادس الابتدائى", "class": "فصل اختبار الاستيراد", "address": "1 Test St", "area": "Import Test Area", "city": "Import Test City", "state": "Import Test Gov",
	"country": "جمهورية مصر العربية", "father_name": "Father", "father_mobile": "+201000002222", "father_email": "f@example.com",
	"mother_name": "Mother", "mother_mobile": "+201000003333", "mother_email": "m@example.com",
	"parent_name": "Parent", "parent_mobile": "+201000004444", "parent_email": "p@example.com", "deacon": "ابصالتس",
	"marriage_date": "2020-01-01", "confession_father": "ابونا", "notes": "note", "other_services": "كورال",
	"other_churches": "مارجرجس", "spouse_name": "-", "followup_servant": "مينا", "school_or_college": "مدرسه",
	"siblings": "بيتر", "hobbies": "كوره", "facebook": "https://facebook.com/x",
	"church": "Import Test Church", "service": "Import Test Service",
	"qr_code": "IMPORT-TEST-QR-TOKEN", "student_image": "/files/sunday-school-logo-import-test.png",
	"servant_image": "/files/sunday-school-logo-import-test.png",
}


# the login test's sheet: name → (mobile, e-mail, no e-mail); a profile with an e-mail signs in with it (accounts.py)
LOGIN_ROWS = {
	"Login Kid A": ("01000009001", "login.kid.a@example.com", 0),
	"Login Kid B": ("01000009002", None, 0),  # no e-mail and not ticked "No E-mail": the row fails
	"Login Kid C": (None, "LOGIN.KID.A@example.com", 0),  # A's e-mail: fails
	"Login Kid D": ("01000009001", "login.kid.d@example.com", 0),  # A's mobile: fails (merge or change it, 2026-11-10)
	"Login Kid E": ("0100 000 9005", None, 1),  # "No E-mail": a profile with no login
}
LOGIN_USERS = ["login.kid.a@example.com"]
# the same list imported twice: Again Kid A is here already, Again Kid B is new (data_import.existing_students)
AGAIN_ROWS = {"Again Kid A": ("01000009101", "again.kid.a@example.com"), "Again Kid B": ("01000009102", "again.kid.b@example.com")}


def _xlsx(headers, values, raw=False):
	import openpyxl

	wb = openpyxl.Workbook()
	ws = wb.active
	ws.append(list(headers) if raw else [normalize(h) for h in headers])
	for row in values if values and isinstance(values[0], list) else [values]:
		ws.append(row)
	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue()


def _importer(doctype, content, name, raw=False):
	from frappe.core.doctype.data_import.importer import Importer

	f = frappe.get_doc({"doctype": "File", "file_name": name, "is_private": 1, "content": content}).insert(
		ignore_permissions=True)
	di = frappe.get_doc({"doctype": "Data Import", "reference_doctype": doctype,
						 "import_type": "Insert New Records", "import_file": f.file_url})
	di.insert(ignore_permissions=True)
	return Importer(doctype, data_import=di)


class TestImportMapping(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")

		# the importer commits, so rows from an earlier run are still there: reuse fixtures, drop old imports
		def ins(d):
			key = {k: v for k, v in d.items() if k != "doctype"}
			return frappe.db.get_value(d["doctype"], key) or frappe.get_doc(d).insert(ignore_permissions=True).name

		old = frappe.get_all("Sunday School Student", {"full_name": ["in", (SAMPLE["full_name"], *LOGIN_ROWS, *AGAIN_ROWS)]}, pluck="name")
		frappe.db.delete("Student Enrollment", {"student": ["in", old or [""]]})
		frappe.db.delete("Sunday School Student", {"name": ["in", old or [""]]})
		old_sv = frappe.get_all("Sunday School Servant", {"full_name": SAMPLE["full_name"]}, pluck="name")
		frappe.db.delete("Servant Assignment", {"servant": ["in", old_sv or [""]]})
		frappe.db.delete("Sunday School Servant", {"name": ["in", old_sv or [""]]})
		for user in frappe.get_all("User", {"name": ["in", LOGIN_USERS + [e for _m, e in AGAIN_ROWS.values()]]}, pluck="name"):  # logins of earlier runs' rows
			frappe.delete_doc("User", user, ignore_permissions=True, force=True)
		frappe.db.commit()

		dio = ins({"doctype": "Diocese", "diocese_name": "Import Test Diocese"})
		gov = ins({"doctype": "Governorate", "governorate_name": "Import Test Gov", "diocese": dio})
		church = ins({"doctype": "Church", "church_name": "Import Test Church", "governorate": gov})
		# a student's places are rows of the lists (2026-11-23): the sheet's names map to these
		city = ins({"doctype": "City", "city_name": "Import Test City", "state": gov})
		cls.places = {"state": gov, "city": city, "area": ins({"doctype": "Area", "area_name": "Import Test Area", "city": city, "state": gov})}
		cls.service = ins({"doctype": "Sunday School Service", "service_name": "Import Test Service", "church": church})
		cls.church = church
		cls.klass = ins({"doctype": "Sunday School Class", "class_name": SAMPLE["class"], "service": cls.service,
						 "grade": "Primary 6"})

	def stored(self, fn):
		if fn == "country":  # Sons of Light's own Egypt, named as the sheet writes it, once its list is here (sol_places)
			return frappe.db.get_value("Country", {"country_name": normalize(SAMPLE["country"])}) or "Egypt"
		return {**STORED, "class": self.klass}.get(fn) or normalize(SAMPLE[fn])

	def _check(self, doctype, headers):
		values = [SAMPLE[headers[h]] for h in headers]
		imp = _importer(doctype, _xlsx(list(headers), values), f"map-test-{frappe.scrub(doctype)}.xlsx")
		cols = [c for c in imp.import_file.columns if c.header_title]
		skipped = [c.header_title for c in cols if c.skip_import or not c.df]
		self.assertEqual(skipped, [], f"{doctype}: columns with no field")
		mapped = {c.header_title: c.df.fieldname for c in cols}
		self.assertEqual(mapped, {normalize(h): fn for h, fn in headers.items()})
		return imp

	def test_every_student_column_maps_and_imports(self):
		imp = self._check("Sunday School Student", STUDENT_HEADERS)
		imp.import_data()
		name = frappe.db.get_value("Sunday School Student", {"qr_code": "IMPORT-TEST-QR-TOKEN"})
		self.assertTrue(name, "row was not imported")
		doc = frappe.get_doc("Sunday School Student", name)
		for fn in STUDENT_HEADERS.values():
			if fn not in ("class", "state", "city", "area"):
				self.assertEqual(str(doc.get(fn)), self.stored(fn), fn)
		# a student's places are Sons of Light's lists (2026-11-23): the sheet's names find their rows
		self.assertEqual({fn: doc.get(fn) for fn in self.places}, self.places)
		# the class column fills his Class list; its service and church follow, and the enrollment is opened
		self.assertEqual(([r.get("class") for r in doc.classes], [r.service for r in doc.services], [r.church for r in doc.churches]),
						 ([self.klass], [self.service], [self.church]))
		self.assertTrue(frappe.db.exists("Student Enrollment", {"student": name, "class": self.klass, "status": "Active"}))

	def test_every_servant_column_maps_and_imports(self):
		imp = self._check("Sunday School Servant", SERVANT_HEADERS)
		imp.import_data()
		name = frappe.db.get_value("Sunday School Servant", {"church_membership_id": "M-123"})
		self.assertTrue(name, "row was not imported")
		doc = frappe.get_doc("Sunday School Servant", name)
		for fn in SERVANT_HEADERS.values():
			if fn not in PLACE_COLUMNS:
				self.assertEqual(str(doc.get(fn)), self.stored(fn), fn)
		# church, service and class (written by name) become his first assignments, church → service → class
		self.assertEqual(([r.church for r in doc.churches], [r.service for r in doc.services], [r.get("class") for r in doc.classes]),
						 ([self.church], [self.service], [self.klass]))
		for role, place in (("Church Servant", self.church), ("Service Servant", self.service), ("Class Servant", self.klass)):
			self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": name, "assignment_role": role,
																	"scope_name": place, "is_active": 1}), role)

	def test_import_makes_a_login_for_every_row_it_saves(self):
		headers = ["Name", "Gender", "Grade /Academic Year", "Sunday School Class", "Address", "Mobile", "E-mail", "No E-mail"]
		rows = [[name, "Male", SAMPLE["grade"], SAMPLE["class"], "Here", m, e, ne] for name, (m, e, ne) in LOGIN_ROWS.items()]
		imp = _importer("Sunday School Student", _xlsx(headers, rows), "login-test.xlsx")
		imp.import_data()
		saved = dict(frappe.get_all("Sunday School Student", {"full_name": ["in", list(LOGIN_ROWS)]}, ["full_name", "user"],
									as_list=True))
		self.assertEqual(saved, {"Login Kid A": "login.kid.a@example.com", "Login Kid E": None})
		self.assertEqual(frappe.db.get_value("User", "login.kid.a@example.com", "mobile_no"), "+201000009001")
		for user in filter(None, saved.values()):
			self.assertEqual(frappe.db.get_value("User", user, ["ss_must_set_password", "enabled"]), (1, 1))
			self.assertIn("SS Student", frappe.get_roles(user))
		# the two rows that can't sign in are reported, and nothing of theirs is left
		failed = [frappe.parse_json(log.messages or "[]") for log in frappe.get_all(
			"Data Import Log", {"data_import": imp.data_import.name, "success": 0}, ["messages"], order_by="log_index asc")]
		texts = [" ".join(frappe.parse_json(m).get("message", "") for m in msgs) for msgs in failed]
		self.assertEqual(len(texts), 3, texts)
		# the messages are in the site's language (Arabic since 2026-11-03)
		self.assertIn(frappe._("Has no e-mail"), texts[0])
		self.assertIn("Login K**** A****", texts[1])  # whose login: masked
		self.assertIn("login.kid.a@example.com", texts[1])
		self.assertIn("Login K**** A****", texts[2])  # D: A's mobile is taken
		self.assertFalse(frappe.db.exists("User", {"first_name": ["in", ("Login Kid B", "Login Kid C")]}))

	def test_students_already_here_are_reviewed_then_skipped(self):
		from coptic_sunday_school.data_import import _similar, apply_existing_students, existing_students

		headers = ["Name", "Gender", "Grade /Academic Year", "Sunday School Class", "Address", "Mobile", "E-mail"]
		row = lambda name, address: [name, "Male", SAMPLE["grade"], SAMPLE["class"], address, *AGAIN_ROWS[name]]  # noqa: E731
		_importer("Sunday School Student", _xlsx(headers, [row("Again Kid A", "Old St")]), "again-1.xlsx").import_data()
		kid = frappe.db.get_value("Sunday School Student", {"full_name": "Again Kid A"})
		self.assertTrue(kid)
		# the same list again, his address changed, and a new kid
		imp = _importer("Sunday School Student", _xlsx(headers, [row("Again Kid A", "New St"), row("Again Kid B", "B St")]),
						"again-2.xlsx")
		found = existing_students(imp.data_import.name)
		self.assertEqual([(e["student"], e["rows"]) for e in found], [(kid, [2])])
		self.assertEqual([(c["fieldname"], c["old"], c["new"]) for c in found[0]["changes"]], [("address", "Old St", "New St")])
		out = apply_existing_students(imp.data_import.name, [2])
		self.assertEqual((out["updated"], out["failed"]), ([kid], []))
		self.assertEqual(frappe.db.get_value("Sunday School Student", kid, "address"), "New St")
		imp.data_import.reload()
		imp.import_data()
		# his row is skipped, not failed; only the new kid is added, and nobody twice
		self.assertFalse(frappe.db.exists("Data Import Log", {"data_import": imp.data_import.name, "success": 0}))
		self.assertEqual(frappe.db.count("Sunday School Student", {"full_name": ["in", list(AGAIN_ROWS)]}), 2)
		# a spelling slip is the same person; a brother (another first name) is not
		self.assertTrue(_similar("بارثينيا بهاء سند", "بارثينبا بهاء سند"))
		self.assertTrue(_similar("ابانوب بولا السيد بب", "ابانوب بولا السيد الشعشاعى"))
		self.assertFalse(_similar("مينا كمال فهمى", "مريم كمال فهمى"))

	def test_raw_church_headers_map_after_normalisation(self):
		"""The church's own template (أب الاعتراف, خدمات أخرى…) maps fully once the import is saved."""
		values = [SAMPLE[STUDENT_HEADERS[h]] for h in STUDENT_HEADERS]
		values[list(STUDENT_HEADERS).index("QR Code")] = "IMPORT-TEST-QR-RAW"
		content = _xlsx(list(STUDENT_HEADERS), values, raw=True)
		f = frappe.get_doc({"doctype": "File", "file_name": "raw-headers.xlsx", "is_private": 1,
							"content": content}).insert(ignore_permissions=True)
		di = frappe.get_doc({"doctype": "Data Import", "reference_doctype": "Sunday School Student",
							 "import_type": "Insert New Records", "import_file": f.file_url}).insert(ignore_permissions=True)
		from frappe.core.doctype.data_import.importer import Importer

		cols = [c for c in Importer("Sunday School Student", data_import=di).import_file.columns if c.header_title]
		self.assertEqual([c.header_title for c in cols if c.skip_import or not c.df], [])
		self.assertEqual({c.header_title: c.df.fieldname for c in cols}, STUDENT_HEADERS)
		# the preview the import page calls shows the same
		from coptic_sunday_school.data_import import get_preview_from_template

		preview = get_preview_from_template(di.name)
		shown = [c for c in preview["columns"] if c.get("header_title") and c["header_title"] != "Sr. No"]
		self.assertTrue(all(not c.get("skip_import") for c in shown), [c["header_title"] for c in shown if c.get("skip_import")])


def _unsized_with_photo(headers, rows, photo_col):
	"""An .xlsx like the church's: no sheet size (ragged rows in read-only mode) and a pasted photo."""
	import re
	import zipfile

	import openpyxl
	from openpyxl.drawing.image import Image
	from PIL import Image as PILImage

	wb = openpyxl.Workbook()
	ws = wb.active
	ws.append(headers)
	for r in rows:
		ws.append(r)
	png = io.BytesIO()
	PILImage.new("RGB", (8, 8), "red").save(png, "PNG")
	png.seek(0)
	ws.add_image(Image(png), f"{openpyxl.utils.get_column_letter(photo_col + 1)}2")
	buf = io.BytesIO()
	wb.save(buf)
	src, out = zipfile.ZipFile(buf), io.BytesIO()
	with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
		for item in src.infolist():
			data = src.read(item.filename)
			if item.filename.startswith("xl/worksheets/sheet"):
				data = re.sub(rb"<dimension[^>]*/>", b"", data)
			z.writestr(item, data)
	return out.getvalue()


class TestImportRepair(TestImportMapping):
	def test_unsized_sheet_with_photo_and_no_class_column_imports(self):
		import openpyxl

		headers = ["Name", "Gender", "Grade /Academic Year", "E-mail", "Address", "Student Image"]  # the empty photo cell last: a ragged row
		content = _unsized_with_photo(headers, [["Repair Kid Test", "Male", "الصف السادس الابتدائى", "repair.kid@example.com", "Here", None]], 5)
		ro = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
		self.assertGreater(len({len(r) for r in ro.active.iter_rows()}), 1, "fixture should be ragged")

		frappe.db.delete("Sunday School Student", {"full_name": "Repair Kid Test"})
		imp = _importer("Sunday School Student", content, "repair-test.xlsx")
		self.assertEqual(imp.import_file.get_all_warnings() and [w for w in imp.import_file.get_all_warnings()
																 if "fewer cells" in w.get("message", "")], [])
		from unittest.mock import patch

		# no class column: the one Primary 6 class the importer can see is used, so any other one on the site is
		# set aside meanwhile; nothing is committed and it all rolls back
		with patch.object(frappe.db, "commit"):
			try:
				frappe.db.set_value("Sunday School Class", {"grade": "Primary 6", "name": ["!=", self.klass]}, "is_active", 0)
				imp.import_data()
				doc = frappe.get_doc("Sunday School Student", {"full_name": "Repair Kid Test"})
				self.assertTrue(doc.student_image.startswith("/private/files/import-photo-"), doc.student_image)
				self.assertEqual(([r.get("class") for r in doc.classes], [r.service for r in doc.services],
								  [r.church for r in doc.churches]), ([self.klass], [self.service], [self.church]))
			finally:
				frappe.db.rollback()

	def test_start_reads_pictures_a_stale_upload_still_holds(self):
		from unittest.mock import patch

		import openpyxl

		from coptic_sunday_school.data_import import form_start_import

		frappe.set_user("Administrator")
		content = _unsized_with_photo(["Name", "Student Image"], [["Stale Servant", None]], 1)
		imp = _importer("Sunday School Servant", content, "stale-test.xlsx")
		path = frappe.get_doc("File", {"file_url": imp.data_import.import_file}).get_full_path()
		with open(path, "wb") as out:
			out.write(content)  # as if uploaded before photo columns were read for servants
		with patch("frappe.core.doctype.data_import.data_import.form_start_import", return_value=True) as start:
			self.assertTrue(form_start_import(imp.data_import.name))
		start.assert_called_once()
		cell = openpyxl.load_workbook(path).active.cell(row=2, column=2).value
		self.assertTrue((cell or "").startswith("/private/files/import-photo-"), cell)
