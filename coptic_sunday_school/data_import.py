"""Data Import: match the church's Excel headers to fields after Arabic normalisation.

Frappe matches a header to a field by exact text, so "أب الاعتراف" in a church template would not
find the field labelled "اب الاعتراف". For our DocTypes, any column Frappe left unmatched is mapped
(via the import's own column_to_field_map) when its normalised header equals a normalised label or
fieldname. Applied when the import is saved and when the preview is built, so the page shows it.

Cell values work the same way: Frappe lists every Link/Select value it can't find (a grade written as
"الصف السادس الابتدائى", Gender "m", Country "مصر") as a value mapping to fill by hand. Ours are filled
when the normalised value equals one record's name or title (e.g. Grade's Arabic name), or a known alias.

The .xlsx itself is repaired first (see repair_xlsx): a sheet saved without its size makes Frappe read
ragged rows and block the import, and pictures pasted into the photo column become the photo field.
"""

import io
import json

import frappe
from frappe import _
from frappe.utils import strip_html

from coptic_sunday_school.arabic import normalize
from coptic_sunday_school.audit import MODULES

DONT_IMPORT = "Don't Import"
# the name in four columns (person.py), in Arabic too; a sheet with one name column has it split into four
NAME_HEADERS = {
	"الاسم الاول": "first_name", "الاسم الثانى": "second_name",
	"الاسم الثالث": "third_name", "الاسم الرابع": "fourth_name",
	"الاسم": "full_name", "الاسم بالكامل": "full_name", "الاسم الكامل": "full_name", "Full Name": "full_name",
	"العنوان": "address", "البريد الالكترونى": "email", "الايميل": "email",
	"بدون بريد الكترونى": "no_email", "بدون ايميل": "no_email", "No E-mail": "no_email",
}
# the servants' sheet is a copy of the students' one, so its photo column keeps the student header
HEADER_ALIASES = {
	"Sunday School Student": NAME_HEADERS,
	"Sunday School Servant": {**NAME_HEADERS, "Student Image": "servant_image"},
}
ALIASES = {
	"Male": ("m", "male", "ذكر", "ولد"),
	"Female": ("f", "female", "انثى", "بنت"),
	"Egypt": ("مصر", "جمهوريه مصر العربيه", "eg", "egy"),
}


def _key(text):
	return " ".join(normalize(str(text or "")).split()).casefold()


def _is_ours(doctype):
	return bool(doctype) and frappe.get_meta(doctype).module in MODULES


def apply_normalized_mapping(di):
	"""Fill unmatched columns of Data Import `di` in memory. Returns True when something was mapped."""
	if not (di.import_file and _is_ours(di.reference_doctype)):
		return False
	from frappe.core.doctype.data_import.importer import ImportFile

	opts = frappe.parse_json(di.template_options or "{}") or {}
	cmap = opts.setdefault("column_to_field_map", {})
	try:
		columns = ImportFile(di.reference_doctype, di.import_file, frappe._dict(column_to_field_map=frappe._dict()),
							 di.import_type, data_import_name=di.name).columns
	except Exception:
		return False  # unreadable file: let Frappe report it as usual

	lookup = {}
	for df in frappe.get_meta(di.reference_doctype).fields:
		if df.fieldtype in ("Section Break", "Column Break", "Tab Break", "HTML", "Button"):
			continue
		target = df.fieldname
		if df.fieldtype == "Table MultiSelect":
			# a servant's Church / Service / Class column fills one row of that list ("classes.class")
			child = next(c for c in frappe.get_meta(df.options).fields if c.fieldtype == "Link")
			target = f"{df.fieldname}.{child.fieldname}"
			lookup.setdefault(_key(child.label), target)
		lookup.setdefault(_key(df.fieldname), target)
		if df.label:
			lookup.setdefault(_key(df.label), target)
			lookup.setdefault(_key(_(df.label, lang="ar")), target)  # the church's sheets have Arabic headers
	for header, fieldname in HEADER_ALIASES.get(di.reference_doctype, {}).items():
		lookup.setdefault(_key(header), fieldname)

	changed = False
	for j, col in enumerate(columns):
		if not col.header_title or (col.df and not col.skip_import):
			continue
		if cmap.get(str(j)) not in (None, "", DONT_IMPORT):
			continue  # the user picked a field by hand
		fieldname = lookup.get(_key(col.header_title))
		if fieldname:
			cmap[str(j)] = fieldname
			changed = True
	if changed:
		di.template_options = json.dumps(opts, ensure_ascii=False)
	return changed


def _titles(doctype):
	"""{normalised name or title: name}; a title shared by two records is left out (ambiguous)."""
	meta = frappe.get_meta(doctype)
	fields = ["name"] + ([meta.title_field] if meta.title_field and meta.has_field(meta.title_field) else [])
	out, clash = {}, set()
	for row in frappe.get_all(doctype, fields=fields, limit_page_length=0):
		for v in {row.name, row.get(meta.title_field) if len(fields) > 1 else None} - {None}:
			k = _key(v)
			if out.get(k, row.name) != row.name:
				clash.add(k)
			out[k] = row.name
	return {k: v for k, v in out.items() if k not in clash}


def _resolve(row, cache):
	source = _key(row.source_value)
	if row.fieldtype == "Select":
		options = [o for o in (row.select_options or "").split("\n") if o]
		choices = {_key(o): o for o in options}
	elif row.fieldtype == "Link" and row.link_doctype and (_is_ours(row.link_doctype) or row.link_doctype == "Country"):
		if row.link_doctype not in cache:
			cache[row.link_doctype] = _titles(row.link_doctype)
		choices = cache[row.link_doctype]
	else:
		return None
	if source in choices:
		return choices[source]
	for target, aliases in ALIASES.items():
		if source in aliases and _key(target) in choices:
			return choices[_key(target)]
	return None


def fill_value_mappings(di):
	"""Fill empty targets of Data Import `di`'s value mappings in memory; returns the rows changed."""
	if not _is_ours(di.reference_doctype):
		return []
	cache, changed = {}, []
	for row in di.get("value_mappings") or []:
		if (row.target_value or "").strip():
			continue  # the user's choice wins
		target = _resolve(row, cache)
		if target:
			row.target_value = target
			changed.append(row)
	return changed


def _photo_columns(doctype, header):
	"""0-based columns whose header maps to an Attach Image field (Student Image, Servant Image)."""
	fields = {}
	for df in frappe.get_meta(doctype).fields:
		if df.fieldtype == "Attach Image":
			fields[_key(df.fieldname)] = fields[_key(df.label)] = df.fieldname
	for alias, fieldname in HEADER_ALIASES.get(doctype, {}).items():
		if fieldname in fields.values():
			fields[_key(alias)] = fieldname
	return [j for j, h in enumerate(header) if _key(h) in fields]


def repair_xlsx(di):
	"""Rewrite `di`'s .xlsx in place when needed; returns True when the file changed."""
	if not (di.import_file and di.import_file.lower().endswith(".xlsx") and _is_ours(di.reference_doctype)):
		return False
	import openpyxl

	f = frappe.get_doc("File", {"file_url": di.import_file})
	path = f.get_full_path()
	try:
		ro = openpyxl.load_workbook(path, read_only=True, data_only=True)
		ragged = len({len(r) for r in ro.active.iter_rows()}) > 1
		ro.close()
		wb = openpyxl.load_workbook(path)
	except Exception:
		return False  # unreadable: Frappe reports it as usual
	ws = wb.active
	header = [c.value for c in ws[1]]
	changed = ragged

	cols = _photo_columns(di.reference_doctype, header)
	for img in list(ws._images) if cols else []:
		start = getattr(img.anchor, "_from", None)
		if start is None:
			continue  # absolutely placed picture: no cell to belong to
		row, col = start.row, start.col  # 0-based
		cell = ws.cell(row=row + 1, column=col + 1)
		if row == 0 or col not in cols or cell.value:
			continue
		data = img._data()
		img.ref = io.BytesIO(data)  # _data() closes the buffer; saving reads it again
		ext = (getattr(img, "format", None) or "png").lower()
		photo = frappe.get_doc({"doctype": "File", "file_name": f"import-photo-{frappe.generate_hash(length=10)}.{ext}",
								"is_private": 1, "content": data}).insert(ignore_permissions=True)
		cell.value = photo.file_url
		changed = True

	if changed:
		buf = io.BytesIO()
		wb.save(buf)  # also writes the sheet's size, so every row reads full width
		with open(path, "wb") as out:
			out.write(buf.getvalue())
		from frappe.core.doctype.file.utils import get_content_hash

		f.db_set({"file_size": len(buf.getvalue()), "content_hash": get_content_hash(buf.getvalue())}, update_modified=False)
	return changed


def before_validate(doc, method=None):
	repair_xlsx(doc)  # before Frappe reads the file in validate()


def before_save(doc, method=None):
	if apply_normalized_mapping(doc) and doc.import_file:
		doc.sync_value_mappings_from_import()  # newly mapped columns bring their own values to check
	if fill_value_mappings(doc):
		doc.template_warnings = ""  # they were computed before the values were mapped


@frappe.whitelist()
def get_preview_from_template(data_import, import_file=None, google_sheets_url=None):
	di = frappe.get_doc("Data Import", data_import)
	di.check_permission("read")
	if import_file:
		di.import_file = import_file
	if di.has_permission("write"):
		repair_xlsx(di)
		# saved without touching `modified`, so the open form doesn't see a newer version
		if apply_normalized_mapping(di):
			di.db_set("template_options", di.template_options, update_modified=False)
		for row in fill_value_mappings(di):
			if not row.is_new():
				row.db_set("target_value", row.target_value, update_modified=False)
	return di.get_preview_from_template(import_file, google_sheets_url)


@frappe.whitelist()
def form_start_import(data_import):
	from frappe.core.doctype.data_import import data_import as core

	di = frappe.get_doc("Data Import", data_import)
	if di.has_permission("write"):
		repair_xlsx(di)
	return core.form_start_import(data_import)


# ---- a student sheet holding students already here: show what it would change, update only what's approved ----
# (public/js/data_import.js asks before Start; the rows are then Frappe's own Skipped Rows, not failed duplicates)

# not changed from a sheet: his class and grade move by enrollment (Move), the QR code is printed on his card
KEEP = {"name", "doctype", "classes", "grade", "qr_code", "first_name", "second_name", "third_name", "fourth_name"}


def _similar(a, b):
	"""One person's name spelled a little differently (a typo, one name more or less). A brother's name, with a
	first name of its own, is not."""
	from difflib import SequenceMatcher

	a, b = normalize(a or "").split(), normalize(b or "").split()
	ratio = lambda x, y: SequenceMatcher(None, x, y).ratio()  # noqa: E731
	return bool(a and b) and ratio(a[0], b[0]) >= 0.75 and ratio(" ".join(a[:3]), " ".join(b[:3])) >= 0.8


def _existing_student(doc):
	"""The one student already here that sheet row `doc` is: the duplicate check's match, or the student whose login
	is the row's e-mail / mobile, with nearly the same name. None when none, or several."""
	from coptic_sunday_school.accounts import find_user, linked_profiles
	from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import find_possible_duplicates

	found = {m.name for m in find_possible_duplicates(doc.full_name, doc.date_of_birth, doc.mobile,
													  doc.church_membership_id)}
	if not found:
		for login in (doc.email, doc.mobile):
			user = login and find_user(login)
			for dt, name in linked_profiles(user) if user else []:
				if dt == doc.doctype and _similar(doc.full_name, frappe.db.get_value(dt, name, "full_name")):
					found.add(name)
	return found.pop() if len(found) == 1 else None


def _sheet_rows(di):
	"""(row numbers, the row as a new profile would hold it) for the rows not imported or skipped yet."""
	from frappe.core.doctype.data_import.importer import Importer

	from coptic_sunday_school.accounts import clean_phones
	from coptic_sunday_school.arabic import normalize_doc
	from coptic_sunday_school.person import set_person_name

	done = {int(r.row_number) for r in di.skipped_rows}
	for log in frappe.get_all("Data Import Log", {"data_import": di.name, "success": 1}, pluck="row_indexes"):
		done.update(json.loads(log))
	mapped = {(m.fieldname, str(m.source_value)): m.target_value for m in di.get("value_mappings") or [] if m.target_value}
	for p in Importer(di.reference_doctype, data_import=di).import_file.get_payloads_for_import():
		rows = [r.row_number for r in p.rows]
		if done.intersection(rows):
			continue
		doc = frappe.new_doc(di.reference_doctype)
		for fn, value in p.doc.items():
			if not isinstance(value, list) and value not in (None, ""):
				doc.set(fn, mapped.get((fn, str(value)), value))
		normalize_doc(doc)
		clean_phones(doc)
		set_person_name(doc)
		yield p, rows, doc


def _changes(sheet, student):
	"""{fieldname: (now, from the sheet)} for what the sheet fills in or writes differently."""
	from frappe.utils import cstr

	out = {}
	for df in student.meta.fields:
		fn = df.fieldname
		if fn in KEEP or df.fieldtype in frappe.model.table_fields or sheet.get(fn) in (None, ""):
			continue
		new, old = frappe.utils.cast(df.fieldtype, sheet.get(fn)), student.get(fn)
		if cstr(new).split() != cstr(old).split():  # spacing alone is no change
			out[fn] = (cstr(old), cstr(new))
	return out


def _check_student_import(di):
	if di.reference_doctype != "Sunday School Student" or di.import_type != "Insert New Records":
		frappe.throw(_("Only for new Sunday School Student imports."))
	di.check_permission("write")


@frappe.whitelist()
def existing_students(data_import):
	"""The sheet's rows that are students already here, each with what it would change on that student."""
	di = frappe.get_doc("Data Import", data_import)
	if di.reference_doctype != "Sunday School Student" or di.import_type != "Insert New Records" or not di.import_file:
		return []
	_check_student_import(di)
	out = []
	for _p, rows, sheet in _sheet_rows(di):
		name = _existing_student(sheet)
		if not name:
			continue
		student = frappe.get_doc("Sunday School Student", name)
		changes = _changes(sheet, student)
		out.append({"rows": rows, "student": name, "full_name": student.full_name, "sheet_name": sheet.full_name,
					"can_update": bool(changes) and student.has_permission("write"),
					"changes": [{"fieldname": fn, "label": _(student.meta.get_label(fn)), "old": old, "new": new}
								for fn, (old, new) in changes.items()]})
	return out


@frappe.whitelist(methods=["POST"])
def apply_existing_students(data_import, approved=None):
	"""Write the approved rows' changes to their students, then mark every row of an existing student skipped, so
	the import only adds the new ones. `approved`: the sheet row numbers whose changes to write."""
	from coptic_sunday_school.person import PARTS, split_name

	di = frappe.get_doc("Data Import", data_import)
	_check_student_import(di)
	approved = {int(r) for r in frappe.parse_json(approved or "[]")}
	updated, failed = [], []
	for p, rows, sheet in list(_sheet_rows(di)):
		name = _existing_student(sheet)
		if not name:
			continue
		if approved.intersection(rows):
			student = frappe.get_doc("Sunday School Student", name)
			changes = _changes(sheet, student)
			if changes:
				frappe.db.savepoint("ss_existing")
				try:
					student.update({fn: new for fn, (_old, new) in changes.items()})
					if "full_name" in changes:  # the name is kept in four parts: write them from the new one
						student.update(dict(zip(PARTS, split_name(changes["full_name"][1]))))
					student.save()
					updated.append(name)
				except Exception as e:
					frappe.db.rollback(save_point="ss_existing")
					frappe.clear_last_message()
					failed.append({"student": name, "error": strip_html(str(e))})
		for r in p.rows:
			di.append("skipped_rows", {"row_number": r.row_number,
									   "row_data": json.dumps(list(r.data), default=str, ensure_ascii=False)})
	di.save()
	return {"updated": updated, "failed": failed, "skipped": len(di.skipped_rows)}
