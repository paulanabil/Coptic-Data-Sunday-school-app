# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, getdate, today

from coptic_sunday_school.utils import week_start

SERVANT_METRICS = ("Follow-up completion",)  # the servants of the competing classes compete, not the classes


class ClassCompetition(Document):
	"""Classes of one service compete on a metric over a period (or, on follow-up, their servants do);
	manage_competitions edits it (permissions.WRITE_CAPABILITY). The status follows the dates."""

	def validate(self):
		if getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("The end date is before the start date."))
		if not self.classes:
			# simplest start: every active class of the service takes part
			for klass in frappe.get_all("Sunday School Class", {"service": self.service, "is_active": 1}, pluck="name",
										order_by="sequence asc, class_name asc"):
				self.append("classes", {"class": klass})
		seen = set()
		for row in self.classes:
			if row.get("class") in seen:
				frappe.throw(_("Row {0}: {1} is listed twice").format(row.idx, row.class_name))
			seen.add(row.get("class"))
			if frappe.db.get_value("Sunday School Class", row.get("class"), "service") != self.service:
				frappe.throw(_("Row {0}: {1} is in another service; classes compete within one service.")
							 .format(row.idx, row.class_name or row.get("class")))
		if self.metric not in SERVANT_METRICS and len(self.classes) < 2:
			frappe.throw(_("A competition needs at least two classes."))
		if not self.classes:
			frappe.throw(_("Add the classes whose servants compete."))
		self.status = competition_status(self.start_date, self.end_date)

	@frappe.whitelist()
	def get_standings(self):
		"""{metric, kind, rows: [{doctype, name, title, score, detail, rank}]} best first. Classes compete, or on a
		servant metric the servants of those classes do."""
		self.check_permission("read")
		if self.metric in SERVANT_METRICS:
			kind, rows = "Servant", self._servant_followups()
		else:
			score = {"Points": self._points, "Attendance rate": self._attendance_rate}.get(
				self.metric, lambda row: flt(row.manual_score))
			kind, rows = "Class", [{"doctype": "Sunday School Class", "name": r.get("class"), "title": r.class_name,
									"score": round(score(r), 1), "detail": None} for r in self.classes]
		rows.sort(key=lambda r: -r["score"])
		for i, r in enumerate(rows):
			r["rank"] = rows[i - 1]["rank"] if i and rows[i - 1]["score"] == r["score"] else i + 1
		return {"metric": self.metric, "kind": kind, "rows": rows}

	def _points(self, row):
		"""The class's own points in the dates; an entry and its reversal both leave the score (the reversal may be
		dated later, after the competition)."""
		return flt(frappe.db.sql("""select coalesce(sum(points), 0) from `tabClass Points`
			where `class` = %s and transaction_date between %s and %s
			and ifnull(reversed_by, '') = '' and ifnull(reverses, '') = ''""",
								 (row.get("class"), self.start_date, self.end_date))[0][0])

	def _attendance_rate(self, row):
		attended, recorded = frappe.db.sql("""select coalesce(sum(a.status in ('Present', 'Late')), 0), count(*)
			from `tabMeeting Student Attendance` a join `tabSunday School Meeting` m on m.name = a.parent
			where a.parenttype = 'Sunday School Meeting' and m.`class` = %s and m.status = 'Submitted'
			and m.meeting_date between %s and %s""", (row.get("class"), self.start_date, self.end_date))[0]
		return 100.0 * flt(attended) / recorded if recorded else 0.0

	def _weeks(self):
		"""Follow-up weeks so far (one follow-up per student per week), and the last day counted."""
		end = min(getdate(self.end_date), getdate(today()))
		if end < getdate(self.start_date):
			return 0, end
		return date_diff(week_start(end), week_start(self.start_date)) // 7 + 1, end

	def _servant_followups(self):
		"""Each servant of the competing classes: follow-ups done ÷ due (his assigned students, once a week)."""
		classes = [r.get("class") for r in self.classes]
		weeks, end = self._weeks()
		servants = dict.fromkeys(frappe.get_all("Servant Assignment", {"class": ["in", classes], "is_active": 1,
																	   "scope_type": "Class"}, pluck="servant", ignore_permissions=True))
		names = dict(frappe.get_all("Sunday School Servant", {"name": ["in", list(servants) or [""]]}, ["name", "full_name"],
									as_list=True, ignore_permissions=True))
		rows = []
		for servant in servants:
			students = frappe.get_all("Follow-up Assignment", {"servant": servant, "class": ["in", classes], "is_active": 1},
									  pluck="student", ignore_permissions=True)
			due = len(students) * weeks
			done = frappe.db.sql("""select count(distinct student, period_start) from `tabFollow-up Review`
				where servant = %s and `class` in %s and student in %s and date(review_date) between %s and %s""",
								 (servant, classes, students or [""], self.start_date, end))[0][0] if due else 0
			rows.append({"doctype": "Sunday School Servant", "name": servant, "title": names.get(servant, servant),
						 "score": round(min(100.0, 100.0 * done / due), 1) if due else 0.0,
						 "detail": f"{done}/{due}" if due else _("No students to follow up")})
		return rows


def competition_status(start_date, end_date):
	day = getdate(today())
	return "Upcoming" if day < getdate(start_date) else "Completed" if day > getdate(end_date) else "Active"


def refresh_competition_status():
	"""Daily: competitions start and end with their dates."""
	for c in frappe.get_all("Class Competition", {"status": ["!=", "Completed"]}, ["name", "status", "start_date", "end_date"]):
		status = competition_status(c.start_date, c.end_date)
		if status != c.status:
			frappe.db.set_value("Class Competition", c.name, "status", status)


@frappe.whitelist()
def get_competitions(doctype, name):
	"""The competitions a class (or a student's current classes) takes part in, newest first, each with where that
	class stands: for the Connections tab of a class or a student."""
	frappe.get_doc(doctype, name).check_permission("read")
	if doctype == "Sunday School Student":
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import current_places

		classes = current_places(name)["classes"]
	elif doctype == "Sunday School Servant":
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import current_places

		classes = current_places(name)["classes"]
	elif doctype == "Sunday School Class":
		classes = [name]
	else:
		frappe.throw(_("Invalid document type"))
	found = frappe.get_all("Class Competition Class", {"parenttype": "Class Competition", "class": ["in", classes or [""]]},
						   ["parent", "class"], ignore_permissions=True)
	visible = set(frappe.get_list("Class Competition", {"name": ["in", list({f.parent for f in found}) or [""]]}, pluck="name"))
	out = []
	for f in found:
		if f.parent not in visible:
			continue
		c = frappe.get_doc("Class Competition", f.parent)
		standing = c.get_standings()
		if standing["kind"] == "Class":
			ours = {f["class"]}
		else:  # servants compete: those serving in this class are "ours"
			ours = set(frappe.get_all("Servant Assignment", {"class": f["class"], "is_active": 1, "scope_type": "Class"},
									  pluck="servant", ignore_permissions=True))
		for r in standing["rows"]:
			r["mine"] = r["name"] in ours
		row = next((r for r in standing["rows"] if r["mine"]), None) if standing["kind"] == "Class" else None
		out.append({"name": c.name, "title": c.title, "metric": c.metric, "status": c.status, "start_date": c.start_date,
					"end_date": c.end_date, "class": f["class"],
					"class_title": frappe.db.get_value("Sunday School Class", f["class"], "class_name"),
					"rank": row and row["rank"], "score": row and row["score"], "of": len(standing["rows"]),
					"kind": standing["kind"], "rows": standing["rows"]})
	out.sort(key=lambda r: str(r["end_date"]), reverse=True)
	out.sort(key=lambda r: r["status"] == "Completed")  # running and upcoming first
	return out
