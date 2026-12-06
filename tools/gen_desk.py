#!/usr/bin/env python3
"""Desk navigation for the Sunday School app: Workspace (home), Sidebar (menu) and Number Cards.

Run from the repo root:  python3 server/tools/gen_desk.py
Labels are written already Arabic-normalised (see arabic.py); tests/test_desk.py checks that.
Files land in the Administration module and sync on `bench migrate` like DocTypes.
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "coptic_sunday_school" / "coptic_sunday_school"
MODULE = "Administration"
MOD_DIR = APP / "administration"
NAME = "Sunday School"
TITLE = "مدارس الاحد"
CREATED = "2026-10-21 14:00:00.000000"

# (group, group emoji, [(label, doctype, emoji)]) — grouped the way a servant / supervisor works through the week
SECTIONS = [
	(None, None, [
		("الرئيسيه", ("Workspace", NAME), "🏠"),
	]),
	("اليوميات", "📅", [
		("الاجتماعات والحضور", "Sunday School Meeting", "✅"),
		("النقاط", "Points Transaction", "⭐"),
		("نقاط الفصول", "Class Points", "🌟"),
		("الافتقاد", "Follow-up Review", "📞"),
		("الاعلانات", "Sunday School Announcement", "📢"),
	]),
	("التقارير", "📊", [
		("كشف الحضور الشهرى", ("Report", "Monthly Attendance Sheet"), "🗓️"),
		("الغائبين", ("Report", "Absent Students"), "🚫"),
		("ملخص حضور الفصول", ("Report", "Class Attendance Summary"), "📈"),
		("بيانات التواصل", ("Report", "Student Contact Details"), "☎️"),
	]),
	("المخدومين والخدام", "👥", [
		("المخدومين", "Sunday School Student", "🧒"),
		("الخدام", "Sunday School Servant", "🙋"),
		("نقل فصل كامل", "Student Enrollment Tool", "🔼"),
		("تكليفات الخدام", "Servant Assignment", "🎖️"),
		("توزيع الافتقاد", "Follow-up Assignment", "🗂️"),
		("ترتيب شرح الدروس", "Lesson Leader Rotation", "📖"),
	]),
	("المسابقات", "🏆", [
		("مسابقات الفصول", "Class Competition", "🏁"),
	]),
	("الهيكل", "⛪", [
		("الفصول", "Sunday School Class", "🏫"),
		("الخدمات", "Sunday School Service", "📚"),
		("الكنائس", "Church", "⛪"),
		("المحافظات", "Governorate", "🗺️"),
		("الايبارشيات", "Diocese", "✝️"),
		("المراحل الدراسيه", "Grade", "🎓"),
		("السنوات الدراسيه", "SS Academic Year", "🗓️"),
	]),
	("الاداره", "⚙️", [
		("الاعدادات", "Sunday School Settings", "⚙️"),
		("سجل التغييرات", "SS Audit Log", "📜"),
		("المستخدمين", "User", "👤"),
	]),
]

THIS_WEEK = "this week"
NUMBER_CARDS = [
	# (name, label, doctype, function, based_on, filters)
	("SS Active Students", "المخدومين", "Sunday School Student", "Count", "", [["Sunday School Student", "status", "=", "Active", False]]),
	("SS Active Servants", "الخدام", "Sunday School Servant", "Count", "", [["Sunday School Servant", "status", "=", "Active", False]]),
	("SS Active Classes", "الفصول", "Sunday School Class", "Count", "", [["Sunday School Class", "is_active", "=", 1, False]]),
	("SS Meetings This Week", "اجتماعات الاسبوع", "Sunday School Meeting", "Count", "",
	 [["Sunday School Meeting", "meeting_date", "Timespan", THIS_WEEK, False]]),
	("SS Follow-ups This Week", "افتقاد الاسبوع", "Follow-up Review", "Count", "",
	 [["Follow-up Review", "review_date", "Timespan", THIS_WEEK, False]]),
	("SS Points This Week", "نقاط الاسبوع", "Points Transaction", "Sum", "points",
	 [["Points Transaction", "transaction_date", "Timespan", THIS_WEEK, False]]),
]

SHORTCUTS = [
	# (label, doctype, color) — the things done every week
	("تسجيل الحضور", "Sunday School Meeting", "Blue"),
	("اضافه نقاط", "Points Transaction", "Yellow"),
	("الافتقاد", "Follow-up Review", "Green"),
	("المخدومين", "Sunday School Student", "Purple"),
	("الاعلانات", "Sunday School Announcement", "Orange"),
	("الفصول", "Sunday School Class", "Cyan"),
]


def scrub(name):
	return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def write(path, doc):
	"""Same rule as gen_doctypes: bump `modified` only when content changed, always forward."""
	path.parent.mkdir(parents=True, exist_ok=True)
	(path.parent / "__init__.py").touch()
	doc.setdefault("modified", CREATED)
	if path.exists():
		old = json.loads(path.read_text())
		same = {k: v for k, v in old.items() if k != "modified"} == {k: v for k, v in doc.items() if k != "modified"}
		if same:
			doc["modified"] = old["modified"]
		else:
			prev = datetime.strptime(old["modified"][:26], "%Y-%m-%d %H:%M:%S.%f")
			doc["modified"] = max(datetime.now(), prev + timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S.%f")
	path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


def sidebar():
	items = []
	for section, section_icon, links in SECTIONS:
		if section:
			# indent 0: v16 hides icons of items nested under an *indented* section (sidebar_item.js);
			# un-indented sections still group and collapse
			items.append({"type": "Section Break", "label": section, "indent": 0, "collapsible": 1,
						  "keep_closed": 0, "child": 0, "hidden": 0, "icon": section_icon})
		for label, target, icon in links:
			link_type, link_to = target if isinstance(target, tuple) else ("DocType", target)
			items.append({"type": "Link", "label": label, "link_type": link_type, "link_to": link_to, "icon": icon,
						  "child": 1 if section else 0, "indent": 0, "collapsible": 1, "keep_closed": 0,
						  "hidden": 0, "open_in_new_tab": 0, "show_arrow": 0, "added": 0,
						  # claim the page: opening it keeps this sidebar instead of the module's own
						  "is_default_module": 1 if link_type in ("DocType", "Report") else 0})
	return {
		"app": "coptic_sunday_school", "creation": CREATED, "docstatus": 0, "doctype": "Sidebar",
		"header_icon": "⛪", "idx": 0, "items": items, "modified_by": "Administrator", "module": MODULE,
		# v16: a sidebar's title is its name and its desk URL (/desk/sunday-school), so it stays English
		"name": NAME, "owner": "Administrator", "standard": 1, "title": NAME,
	}


def number_card(name, label, doctype, function, based_on, filters):
	return {
		"aggregate_function_based_on": based_on, "creation": CREATED, "docstatus": 0, "doctype": "Number Card",
		"document_type": doctype, "dynamic_filters_json": "[]", "filters_json": json.dumps(filters, ensure_ascii=False),
		"function": function, "idx": 0, "is_public": 1, "is_standard": 1, "label": label,
		"modified_by": "Administrator", "module": MODULE, "name": name, "owner": "Administrator",
		"parent_document_type": "", "report_function": "Sum", "show_full_number": 1,
		"show_percentage_stats": 0, "stats_time_interval": "Weekly", "type": "Document Type",
	}


def workspace():
	blocks = [{"id": "hdr_cards", "type": "header", "data": {"text": f'<span class="h4"><b>{TITLE}</b></span>', "col": 12}}]
	blocks += [{"id": f"nc_{i}", "type": "number_card", "data": {"number_card_name": n[0], "col": 4}}
			   for i, n in enumerate(NUMBER_CARDS)]
	blocks.append({"id": "hdr_short", "type": "header", "data": {"text": '<span class="h4"><b>اختصارات</b></span>', "col": 12}})
	blocks += [{"id": f"sc_{i}", "type": "shortcut", "data": {"shortcut_name": s[0], "col": 4}} for i, s in enumerate(SHORTCUTS)]
	return {
		"charts": [], "content": json.dumps(blocks, ensure_ascii=False), "creation": CREATED, "custom_blocks": [],
		"docstatus": 0, "doctype": "Workspace", "for_user": "", "hide_custom": 0, "icon": "church", "idx": 0,
		"is_hidden": 0, "label": NAME, "links": [], "modified_by": "Administrator", "module": MODULE, "name": NAME,
		"number_cards": [{"label": n[1], "number_card_name": n[0]} for n in NUMBER_CARDS],
		"owner": "Administrator", "parent_page": "", "public": 1, "quick_lists": [], "restrict_to_domain": "",
		"roles": [], "sequence_id": 1.0,
		"shortcuts": [{"type": "DocType", "link_to": dt, "label": label, "color": color, "doc_view": "List",
					   "format": "", "stats_filter": "", "url": ""} for label, dt, color in SHORTCUTS],
		"standard": 1, "title": TITLE, "type": "Workspace",
	}


def main():
	write(MOD_DIR / "workspace" / scrub(NAME) / f"{scrub(NAME)}.json", workspace())
	write(MOD_DIR / "sidebar" / scrub(NAME) / f"{scrub(NAME)}.json", sidebar())
	for spec in NUMBER_CARDS:
		write(MOD_DIR / "number_card" / scrub(spec[0]) / f"{scrub(spec[0])}.json", number_card(*spec))
	(MOD_DIR / "workspace" / "__init__.py").touch()
	(MOD_DIR / "sidebar" / "__init__.py").touch()
	(MOD_DIR / "number_card" / "__init__.py").touch()
	n = sum(len(links) for _, _, links in SECTIONS)
	print(f"workspace + sidebar ({n} links in {len(SECTIONS) - 1} groups) + {len(NUMBER_CARDS)} number cards")


if __name__ == "__main__":
	main()
