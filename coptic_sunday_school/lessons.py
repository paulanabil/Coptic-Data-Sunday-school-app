"""The class page's Lessons tab (the Sons of Light "lesson" screen): each meeting has a lesson from a منهج (curriculum), with
its picture, memory verse, main points, PDF and the Google Drive / YouTube links the class uses. A lesson shows up when its
meeting date comes near (LEAD_DAYS before it); a class supervisor chooses a curriculum and its lessons are laid out over the
class's coming meeting dates, for him and the class servants alike."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, today

from coptic_sunday_school.permissions import ROLE_RANK, best_rank, is_admin

LEAD_DAYS = 6  # a lesson appears this many days before its meeting
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MAX_LESSONS = 200


def _class(klass):
	doc = frappe.get_doc("Sunday School Class", klass)
	doc.check_permission("read")
	return doc


def _can_manage(klass):
	return bool(is_admin() or best_rank(class_name=klass) >= ROLE_RANK["Class Supervisor"])


def _links(rows):
	return [{"title": r.title, "url": r.url, "type": r.link_type} for r in rows or []]


@frappe.whitelist()
def get_lessons(klass):
	"""The class's lessons: those whose meeting is within LEAD_DAYS (and all past ones), newest first; a manager also
	sees the later ones, marked as scheduled."""
	_class(klass)
	manage = _can_manage(klass)
	limit = getdate(add_days(today(), LEAD_DAYS))
	rows = frappe.get_all("Class Lesson", {"class": klass}, ["name", "lesson", "lesson_date", "start_time", "is_cancelled"],
						  order_by="lesson_date desc", limit=MAX_LESSONS, ignore_permissions=True)
	out = []
	for r in rows:
		later = getdate(r.lesson_date) > limit
		if later and not manage:
			continue
		lesson = frappe.get_doc("Lesson", r.lesson)
		cl = frappe.get_doc("Class Lesson", r.name)
		own = _links(cl.links)
		seen = {x["url"] for x in own}
		out.append({
			"name": r.name, "date": str(r.lesson_date), "time": str(r.start_time or ""), "cancelled": cint(r.is_cancelled),
			"scheduled": later, "today": str(r.lesson_date) == today(),
			"replaced": frappe.db.get_value("Lesson", cl.substituted_from, "title") if cl.substituted_from else None,
			"title": lesson.title, "curriculum": lesson.curriculum, "sub_curriculum": lesson.sub_curriculum,
			"citation": lesson.citation, "verse": lesson.verse, "main_points": lesson.main_points,
			"photo": lesson.photo, "pdf": lesson.pdf_drive_url or "",  # our own Drive copy only, never the Sons of Light link
			"links": own + [x for x in _links(lesson.links) if x["url"] not in seen],
		})
	return {"can_manage": manage, "lessons": out}


def _norm(text):
	"""Arabic letters that are written both ways (ي/ى, أ/إ/ا, ة/ه) and the Sons of Light kashida, so grade names match."""
	t = (text or "").replace("ـ", "")
	for a, b in (("ى", "ي"), ("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه")):
		t = t.replace(a, b)
	return " ".join(t.split())


@frappe.whitelist()
def get_curricula(klass):
	"""The منهج choices for this class's grade only: the sub-curricula named like the grade, plus any the class already
	uses. Falls back to every one when none matches (a grade with no منهج of its own)."""
	_class(klass)
	if not _can_manage(klass):
		frappe.throw(_("Only a class supervisor or above can choose the curriculum."), frappe.PermissionError)
	rows = frappe.db.sql(
		"""select curriculum, sub_curriculum, count(*) as lessons from `tabLesson`
		   where ifnull(curriculum, '') != '' and ifnull(sub_curriculum, '') != '' group by curriculum, sub_curriculum
		   order by curriculum, sub_curriculum""", as_dict=True)
	grade = frappe.db.get_value("Sunday School Class", klass, "grade")
	names = frappe.db.get_value("Grade", grade, ["grade_name_ar", "grade_name_en"], as_dict=True) if grade else None
	wanted = {_norm(n) for n in (names.values() if names else []) if n}
	used = set(frappe.db.sql_list(
		"""select distinct l.sub_curriculum from `tabClass Lesson` c join `tabLesson` l on l.name = c.lesson where c.class = %s""", klass))
	def fits(sub):
		n = _norm(sub)
		return any(n == w or w.startswith(n + " ") or n.startswith(w + " ") for w in wanted)  # "…الاعدادي بنين" fits "…الاعدادي"
	mine = [r for r in rows if fits(r.sub_curriculum) or r.sub_curriculum in used]
	return {"grade": (names and (names.grade_name_ar or names.grade_name_en)) or None, "matched": bool(mine), "options": mine or rows}


def _meeting_dates(klass, start, count):
	"""`count` dates from `start` on the class's service meeting weekdays (else every 7 days from start)."""
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	days = []
	if service:
		days = [r.weekday for r in frappe.get_doc("Sunday School Service", service).get("meeting_days") or []]
	wanted = sorted({WEEKDAYS.index(d) for d in days if d in WEEKDAYS}) or [getdate(start).weekday()]
	out, d = [], getdate(start)
	while len(out) < count:
		if d.weekday() in wanted:
			out.append(d)
		d = getdate(add_days(d, 1))
	return out


@frappe.whitelist()
def assign_curriculum(klass, curriculum, sub_curriculum, start_date=None):
	"""A class supervisor's choice: lay the sub-curriculum's lessons (in their order) over the class's meetings from
	`start_date` (default today). Replaces the class's lessons from that date on; earlier ones stay as history."""
	_class(klass)
	if not _can_manage(klass):
		frappe.throw(_("Only a class supervisor or above can choose the curriculum."), frappe.PermissionError)
	lessons = frappe.get_all("Lesson", {"curriculum": curriculum, "sub_curriculum": sub_curriculum}, ["name", "sequence"],
							 order_by="sequence asc, name asc", limit=MAX_LESSONS)
	if not lessons:
		frappe.throw(_("This curriculum has no lessons."))
	start = getdate(start_date or today())
	for name in frappe.get_all("Class Lesson", {"class": klass, "lesson_date": [">=", start]}, pluck="name"):
		frappe.delete_doc("Class Lesson", name, force=True, ignore_permissions=True)
	for lesson, day in zip(lessons, _meeting_dates(klass, start, len(lessons))):
		frappe.get_doc({"doctype": "Class Lesson", "class": klass, "lesson": lesson.name, "lesson_date": day}).insert(ignore_permissions=True)
	return {"lessons": len(lessons), "from": str(start)}


def _rank(lesson):
	"""Where a lesson stands in its curriculum's grade list (0 = first): the same rank in another curriculum is the same week."""
	names = frappe.get_all("Lesson", {"curriculum": lesson.curriculum, "sub_curriculum": lesson.sub_curriculum},
						   pluck="name", order_by="sequence asc, name asc", limit=MAX_LESSONS)
	return names.index(lesson.name) if lesson.name in names else 0


@frappe.whitelist()
def get_swap_options(klass, class_lesson):
	"""Other lessons for this class's grade that fit the same day as `class_lesson`: the lesson at the same place in each
	other curriculum made for the grade. Where the grade has no other curriculum, the grade's unused lessons nearby."""
	_class(klass)
	if not _can_manage(klass):
		frappe.throw(_("Only a class supervisor or above can change a lesson."), frappe.PermissionError)
	cl = frappe.get_doc("Class Lesson", class_lesson)
	if cl.get("class") != klass:
		frappe.throw(_("This lesson is not in this class."), frappe.PermissionError)
	cur = frappe.get_doc("Lesson", cl.lesson)
	rank = _rank(cur)
	options = get_curricula(klass)["options"]
	out = []
	for o in options:
		if o["curriculum"] == cur.curriculum and o["sub_curriculum"] == cur.sub_curriculum:
			continue
		names = frappe.get_all("Lesson", {"curriculum": o["curriculum"], "sub_curriculum": o["sub_curriculum"]}, pluck="name",
							   order_by="sequence asc, name asc", limit=MAX_LESSONS)
		if names:
			out.append(names[min(rank, len(names) - 1)])
	same_curriculum = not out
	if same_curriculum:  # no other curriculum for this grade yet: the neighbours in this one that are not on the class's plan
		planned = set(frappe.get_all("Class Lesson", {"class": klass}, pluck="lesson"))
		names = frappe.get_all("Lesson", {"curriculum": cur.curriculum, "sub_curriculum": cur.sub_curriculum}, pluck="name",
							   order_by="sequence asc, name asc", limit=MAX_LESSONS)
		out = [n for n in names[max(rank - 3, 0):rank + 4] if n != cur.name and n not in planned]
	return {"current": cur.title, "same_curriculum": same_curriculum, "options": [
		{"lesson": n, **frappe.db.get_value("Lesson", n, ["title", "curriculum", "sub_curriculum", "citation"], as_dict=True)} for n in out]}


@frappe.whitelist()
def swap_lesson(klass, class_lesson, lesson):
	"""Replace this meeting's lesson with another (only this meeting): the replaced lesson is kept on the record so the
	tab can show "replaced X by Y"."""
	_class(klass)
	if not _can_manage(klass):
		frappe.throw(_("Only a class supervisor or above can change a lesson."), frappe.PermissionError)
	cl = frappe.get_doc("Class Lesson", class_lesson)
	if cl.get("class") != klass:
		frappe.throw(_("This lesson is not in this class."), frappe.PermissionError)
	if lesson == cl.lesson:
		frappe.throw(_("This is already the lesson."))
	if not frappe.db.exists("Lesson", lesson):
		frappe.throw(_("Lesson not found."))
	original = cl.substituted_from or cl.lesson  # replacing twice still shows the lesson that was first planned
	cl.lesson = lesson
	cl.substituted_from = original
	cl.substituted_by = frappe.session.user
	cl.substituted_on = frappe.utils.now()
	cl.set("links", [])  # the old lesson's selected links no longer apply; the new lesson's own links show
	cl.flags.ignore_permissions = True
	cl.save()
	return {"lesson": frappe.db.get_value("Lesson", lesson, "title"), "replaced": frappe.db.get_value("Lesson", original, "title")}


# ---- the Google Drive copy of the lesson PDFs (a Google Apps Script in our own Drive account does the copying) ----

def _drive_token_ok(token):
	import hmac
	want = frappe.conf.get("lessons_drive_token")
	if not want or not token or not hmac.compare_digest(str(token), str(want)):
		frappe.throw(_("Not allowed"), frappe.PermissionError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def drive_pending(token, limit=40):
	"""For the Apps Script: lessons that have a Sons of Light PDF and no Drive copy yet. Public lesson data only."""
	_drive_token_ok(token)
	rows = frappe.db.sql(
		"""select name, curriculum, sub_curriculum, title, pdf_url from `tabLesson`
		   where ifnull(pdf_url, '') != '' and ifnull(pdf_drive_url, '') = '' order by name limit %s""", (min(cint(limit) or 40, 100),), as_dict=True)
	left = frappe.db.sql("""select count(*) from `tabLesson` where ifnull(pdf_url, '') != '' and ifnull(pdf_drive_url, '') = ''""")[0][0]
	return {"lessons": rows, "left": left}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def drive_save(token, items):
	"""For the Apps Script: [{name, url}] — the Drive link of each copied PDF. Only drive.google.com links are kept."""
	_drive_token_ok(token)
	saved = 0
	for it in frappe.parse_json(items) or []:
		url = (it.get("url") or "").strip()
		if url.startswith("https://drive.google.com/") and frappe.db.exists("Lesson", it.get("name")):
			frappe.db.set_value("Lesson", it["name"], "pdf_drive_url", url, update_modified=False)
			saved += 1
	frappe.db.commit()
	return {"saved": saved}
