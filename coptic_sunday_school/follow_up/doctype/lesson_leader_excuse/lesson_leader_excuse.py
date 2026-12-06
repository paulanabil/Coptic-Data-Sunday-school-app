# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

"""A servant who can't lead the next meeting says so with Excuse (asked for on 2026-11-11). The class supervisor is told,
and the next servants in turn are asked, each in the app's bell with Accept / Refuse (and a phone notification):

  * more than two days before the meeting: one servant at a time, the next one an hour after the last was asked (or at
    once if he refused); whoever is asked stays able to accept until the meeting;
  * from two days before (a Wednesday for a Friday meeting): everyone not asked yet is asked at once;
  * the first to accept leads: he goes first in the class's turn order and the one who excused is second; everyone else
    asked is told who took it; the supervisor is told every step (the excuse, each refusal, who took it).
If everyone refuses, or the meeting begins with no taker, the supervisor is told and the order stays as it was."""

from datetime import datetime, time, timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, get_datetime, getdate, now_datetime, today

from coptic_sunday_school import features
from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation import lesson_leader_rotation as rota

DOCTYPE = "Lesson Leader Excuse"
PAUSE = timedelta(hours=1)  # how long one asked servant has before the next is asked too
ALL_AT_ONCE_DAYS = 2  # from this many days before the meeting, everyone is asked at once


class LessonLeaderExcuse(Document):
	pass


# ---- words, in each one's own language ----

def _in(user, text, *args):
	"""`text` translated for `user` (Arabic unless he chose English), with {0}… filled."""
	lang = (frappe.db.get_value("User", user, "language") or "ar") if user else "ar"
	old = frappe.local.lang
	frappe.local.lang = lang
	try:
		return _(text).format(*args)
	finally:
		frappe.local.lang = old


def _servant_of(user):
	return frappe.db.get_value("Sunday School Servant", {"user": user}, "name") if user else None


def _user_of(servant):
	return frappe.db.get_value("Sunday School Servant", servant, "user")


def _name_of(servant):
	return frappe.db.get_value("Sunday School Servant", servant, "display_name") or servant


def _supervisors(klass, besides=()):
	users = set(frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1, "assignment_role": "Class Supervisor",
													  "user": ["is", "set"]}, pluck="user", ignore_permissions=True))
	return sorted(users - {_user_of(s) for s in besides})


def _tell(user, title, body, excuse, ref_doctype=None):
	"""A notification in his bell (with Accept / Refuse if he is asked: the sheet reads the excuse) and on his phones."""
	from coptic_sunday_school import push

	if not user:
		return
	frappe.get_doc({"doctype": "SS Notification", "user": user, "title": title, "body": body,
					"ref_doctype": ref_doctype or DOCTYPE, "ref_name": excuse}).insert(ignore_permissions=True)
	_realtime(user, title, body, excuse, "prep" if ref_doctype else "excuse")


def _realtime(user, title, body, excuse, kind="excuse"):
	from coptic_sunday_school import push

	push._commit()
	n = push.unread_of(user)
	frappe.publish_realtime("ss_notification", {"unread": n}, user=user)
	if not frappe.flags.in_test:
		frappe.enqueue("coptic_sunday_school.push.send_to_user", enqueue_after_commit=True, queue="short", user=user,
					   title=title, body=body, badge=n, data={"announcement": f"{kind}:{excuse}"})


def _tell_supervisors(doc, title, text, *args):
	if not features.opt(doc.get("class"), "excuse", "tell_supervisors"):
		return
	for u in _supervisors(doc.get("class"), besides=[doc.excused_servant]):
		_tell(u, _in(u, title), _in(u, text, *args), doc.name)


def _day(doc):
	return str(getdate(doc.meeting_date))


# ---- asking ----

def open_excuse(klass, day=None):
	filters = {"class": klass, "status": "Asking"}
	if day:
		filters["meeting_date"] = day
	name = frappe.db.get_value(DOCTYPE, filters, "name")
	return frappe.get_doc(DOCTYPE, name) if name else None


def _starts(doc):
	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import _clock

	return datetime.combine(getdate(doc.meeting_date), _clock(doc.start_time) or time(0))


def _ask(doc, ask):
	ask.state, ask.asked_at = "Asked", now_datetime()
	user = _user_of(ask.servant)
	_tell(user, _in(user, "Can you lead the next meeting?"),
		  _in(user, "{0} can't lead the meeting on {1}. We suggest you lead it. Accept or refuse here.",
			  _name_of(doc.excused_servant), _day(doc)), doc.name)


def advance(name):
	"""Ask whoever is next, if it's time (called when an excuse is made, after a refusal, and every five minutes)."""
	doc = frappe.get_doc(DOCTYPE, name)
	if doc.status != "Asking":
		return
	now = now_datetime()
	waiting = [a for a in doc.asks if a.state == "Waiting"]
	asked = [a for a in doc.asks if a.state == "Asked"]
	if now >= _starts(doc) or (not waiting and not asked):
		doc.status = "Nobody"
		for a in asked:
			a.state = "Closed"
			_change_note(a.servant, doc, "The meeting on {0} began with nobody taking the lead.", _day(doc))
		doc.save(ignore_permissions=True)
		_tell_supervisors(doc, "Nobody to lead the meeting",
						  "No servant could lead the meeting on {0} after {1} couldn't. Please choose who leads it.",
						  _day(doc), _name_of(doc.excused_servant))
		return
	at_once = cint(features.opt(doc.get("class"), "excuse", "all_at_once_days"))
	if at_once and (getdate(doc.meeting_date) - getdate(today())).days <= at_once:
		for a in waiting:
			_ask(doc, a)
	elif waiting:
		last = max((a for a in doc.asks if a.asked_at), key=lambda a: get_datetime(a.asked_at), default=None)
		if last is None or last.state != "Asked" or now >= get_datetime(last.asked_at) + timedelta(hours=cint(features.opt(doc.get("class"), "excuse", "pause_hours"))):
			_ask(doc, waiting[0])
	doc.save(ignore_permissions=True)


def tick():
	"""Scheduler, every five minutes."""
	for name in frappe.get_all(DOCTYPE, {"status": "Asking"}, pluck="name", ignore_permissions=True):
		try:
			advance(name)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title="Lesson leader excuse")


def _change_note(servant, doc, text, *args):
	"""His request's notification, now saying what happened instead (no longer a question)."""
	user = _user_of(servant)
	for n in frappe.get_all("SS Notification", {"user": user, "ref_doctype": DOCTYPE, "ref_name": doc.name}, pluck="name",
							ignore_permissions=True):
		frappe.db.set_value("SS Notification", n, {"title": _in(user, "Lesson leader"), "body": _in(user, text, *args)})


# ---- what the app calls ----

@frappe.whitelist(methods=["POST"])
def excuse(klass):
	"""The servant whose turn it is to lead the next meeting says he can't (until the day before it)."""
	frappe.get_doc("Sunday School Class", klass).check_permission("read")
	if not features.on(klass, "excuse"):
		frappe.throw(_("Excusing is switched off for this class."))
	me = _servant_of(frappe.session.user)
	turn = rota.next_turn(klass)
	if not me or not turn or me not in turn["group"]:  # any of the servants leading it (a split class has several)
		frappe.throw(_("It isn't your turn to lead the next meeting."))
	if (turn["day"] - getdate(today())).days < cint(features.opt(klass, "excuse", "cutoff_days")):
		frappe.throw(_("It is too late to excuse: tell the class supervisor."))
	if open_excuse(klass, turn["day"]):
		frappe.throw(_("You already excused: the next servants are being asked."))
	# not those already leading it with him (a split class): they are not asked to take what they already have
	others = [s for s in turn["order"] if s not in turn["group"] and _user_of(s)]
	if not others:
		frappe.throw(_("There is no other servant to ask."))
	doc = frappe.get_doc({"doctype": DOCTYPE, "class": klass, "meeting_date": turn["day"], "start_time": turn["start"],
						  "excused_servant": me, "prior_order": frappe.as_json(turn["order"]),
						  "asks": [{"servant": s} for s in others]}).insert(ignore_permissions=True)
	_tell_supervisors(doc, "Lesson leader excuse", "{0} can't lead the meeting on {1}. The next servants are being asked.",
					  _name_of(me), _day(doc))
	advance(doc.name)
	return get_state(klass)


@frappe.whitelist(methods=["POST"])
def respond(name, accept):
	"""An asked servant accepts (the first to do so leads) or refuses."""
	me = _servant_of(frappe.session.user)
	frappe.db.sql("select name from `tabLesson Leader Excuse` where name=%s for update", name)  # two accepting at once: one waits
	doc = frappe.get_doc(DOCTYPE, name)
	ask = next((a for a in doc.asks if a.servant == me), None) if me else None
	if not ask:
		frappe.throw(_("This request isn't yours."), frappe.PermissionError)
	if doc.status == "Taken":
		frappe.throw(_("{0} already took the lead of this meeting.").format(_name_of(doc.taken_by)))
	if doc.status != "Asking" or ask.state != "Asked":
		frappe.throw(_("This request is closed."))
	if cint(accept):
		_take(doc, ask)
	else:
		ask.state = "Refused"
		doc.save(ignore_permissions=True)
		_change_note(me, doc, "You refused to lead the meeting on {0}.", _day(doc))
		_tell_supervisors(doc, "Refused to lead", "{0} can't lead the meeting on {1}.", _name_of(me), _day(doc))
		advance(doc.name)
	return get_excuse(name)


@frappe.whitelist(methods=["POST"])
def undo(klass):
	"""The servant who excused changes his mind (until the day before): he leads again, whoever took it is told."""
	frappe.get_doc("Sunday School Class", klass).check_permission("read")
	me = _servant_of(frappe.session.user)
	doc = _undoable(klass, me)
	if not doc:
		frappe.throw(_("There is nothing to undo."))
	frappe.db.sql("select name from `tabLesson Leader Excuse` where name=%s for update", doc.name)
	doc.reload()
	if doc.status not in ("Asking", "Taken"):
		frappe.throw(_("There is nothing to undo."))
	taker, was = doc.taken_by, doc.status
	doc.status, doc.taken_by = "Undone", None
	for a in doc.asks:
		if a.state in ("Asked", "Accepted"):
			a.state = "Closed"
	doc.save(ignore_permissions=True)
	if was == "Taken":
		prior = [s for s in (frappe.parse_json(doc.prior_order) if doc.prior_order else []) if s]
		order = rota._order(klass)
		if prior:
			back = [s for s in prior if s in order] + [s for s in order if s not in prior]
		else:
			back = [me, taker] + [s for s in order if s not in (me, taker)]
		rota.save_order(klass, back)
		for m in frappe.get_all("Sunday School Meeting", {"class": klass, "meeting_date": doc.meeting_date, "lesson_leader": taker},
								pluck="name", ignore_permissions=True):
			frappe.db.set_value("Sunday School Meeting", m, "lesson_leader", me)
	who, day = _name_of(me), _day(doc)
	for a in doc.asks:  # everyone who was asked: he leads again (the question in their bell becomes this)
		if a.state == "Waiting":
			continue
		user = _user_of(a.servant)
		text = "{1} took the lead again of the meeting on {0}."
		_change_note(a.servant, doc, text, day, who)
		_realtime(user, _in(user, "Lesson leader"), _in(user, text, day, who), doc.name)
	_tell_supervisors(doc, "Lesson leader", "{0} took the lead again of the meeting on {1}.", who, day)
	return get_state(klass)


def _undoable(klass, me):
	"""His excuse for the next meeting, still open or taken, while the meeting is after today."""
	turn = rota.next_turn(klass)
	if not me or not turn or turn["day"] <= getdate(today()):
		return None
	name = frappe.db.get_value(DOCTYPE, {"class": klass, "meeting_date": turn["day"], "excused_servant": me,
										 "status": ["in", ["Asking", "Taken"]]}, "name")
	return frappe.get_doc(DOCTYPE, name) if name else None


def _take(doc, ask):
	klass, taker, gone = doc.get("class"), ask.servant, doc.excused_servant
	ask.state, doc.status, doc.taken_by = "Accepted", "Taken", taker
	for a in doc.asks:
		if a.state == "Asked":
			a.state = "Closed"
	doc.save(ignore_permissions=True)
	# the taker leads in his place, who excused leads in the next turn, the rest as they were (a class not split has one
	# servant per turn: the taker first, who excused second)
	order = rota._order(klass)
	cols = rota.leader_columns(klass)
	group = [taker if s == gone else s for s in order[:cols]]
	rota.save_order(klass, group + [gone] + [s for s in order[cols:] if s != taker])
	for m in frappe.get_all("Sunday School Meeting", {"class": klass, "meeting_date": doc.meeting_date, "lesson_leader": gone},
							pluck="name", ignore_permissions=True):
		frappe.db.set_value("Sunday School Meeting", m, "lesson_leader", taker)
	by, day = _name_of(taker), _day(doc)
	for a in doc.asks:  # everyone asked: it's taken
		if a.state in ("Accepted", "Closed"):
			user = _user_of(a.servant)
			text = "You will lead the meeting on {0}." if a.servant == taker else "{1} took the lead of the meeting on {0}."
			_change_note(a.servant, doc, text, day, by)
			_realtime(user, _in(user, "Lesson leader"), _in(user, text, day, by), doc.name)
	guy = _user_of(gone)
	if guy:
		_tell(guy, _in(guy, "Lesson leader"), _in(guy, "{0} will lead the meeting on {1} instead of you.", by, day), doc.name)
	_tell_supervisors(doc, "Lesson leader", "{0} will lead the meeting on {1}, instead of {2}.", by, day, _name_of(gone))


def _lines(doc):
	return [{"servant": a.servant, "full_name": _name_of(a.servant), "state": a.state} for a in doc.asks]


@frappe.whitelist()
def get_excuse(name):
	"""One request as its notification's sheet shows it."""
	doc = frappe.get_doc(DOCTYPE, name)
	me = _servant_of(frappe.session.user)
	mine = next((a for a in doc.asks if a.servant == me), None) if me else None
	if not mine and me != doc.excused_servant and frappe.session.user not in _supervisors(doc.get("class")):
		frappe.throw(_("This request isn't yours."), frappe.PermissionError)
	return {"name": doc.name, "status": doc.status, "date": _day(doc), "excused": _name_of(doc.excused_servant),
			"taken_by": _name_of(doc.taken_by) if doc.taken_by else None, "asks": _lines(doc),
			"can_respond": bool(doc.status == "Asking" and mine and mine.state == "Asked"), "class": doc.get("class")}


def get_state(klass):
	"""For the Lesson leaders table: whether the user may excuse, and the open request."""
	me = _servant_of(frappe.session.user)
	turn = rota.next_turn(klass)
	open_ = open_excuse(klass, turn["day"]) if turn else None
	can = bool(me and turn and features.on(klass, "excuse") and me in turn["group"]
			   and (turn["day"] - getdate(today())).days >= cint(features.opt(klass, "excuse", "cutoff_days")) and not open_
			   and any(s not in turn["group"] and _user_of(s) for s in turn["order"]))
	mine = _undoable(klass, me)
	return {"can_excuse": can, "me": me, "can_undo": bool(mine), "undo_servant": me if mine else None, "next_date": str(turn["day"]) if turn else None,
			"open": {"name": open_.name, "excused": _name_of(open_.excused_servant), "asks": _lines(open_)} if open_ else None}
