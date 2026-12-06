"""Reminders (asked for on 2026-11-11): the servant is told when he is assigned to lead a meeting, then every day at 9 pm
until the day before: "remember you lead the next meeting", with buttons in the sheet the notification opens (lesson
prepared, visual aid prepared, remind me after 2 days, don't remind me again). What he already did drops out of the
buttons; once both are done he is told only once, at 9 pm the day before. Each tick can be undone.

The servant leading the next meeting ticks what he has prepared (asked for on 2026-11-11): the lesson (تم التحضير) and
the visual aid (تم تحضير وسيلة الايضاح, with what it is). Each tick tells the class's supervisors and its service's."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, now_datetime, today

from coptic_sunday_school import features
from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex
from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation import lesson_leader_rotation as rota

DOCTYPE = "Lesson Preparation"


def supervisors(klass, besides=()):
	"""The users who supervise this class, and the service it belongs to."""
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	users = set(ex._supervisors(klass))
	if service:
		users |= set(frappe.get_all("Servant Assignment", {"service": service, "scope_type": "Service", "is_active": 1,
														   "assignment_role": "Service Supervisor", "user": ["is", "set"]},
									pluck="user", ignore_permissions=True))
	return sorted(users - {ex._user_of(s) for s in besides})


def get_prep(klass, turn=None):
	"""For the Lesson leaders table: this meeting's preparation, and whether the user (its leader) may tick."""
	turn = turn or rota.next_turn(klass)
	if not turn or not features.on(klass, "prep"):
		return None
	me = ex._servant_of(frappe.session.user)
	row = frappe.db.get_value(DOCTYPE, {"class": klass, "meeting_date": turn["day"], "servant": turn["leader"]},
							  ["prepared", "aid_prepared", "aid"], as_dict=True) or {}
	return {"leader": turn["leader"], "date": str(turn["day"]), "can_tick": bool(me and me == turn["leader"]),
			"prepared": cint(row.get("prepared")), "aid_prepared": cint(row.get("aid_prepared")), "aid": row.get("aid") or ""}


@frappe.whitelist(methods=["POST"])
def set_prepared(klass, what, aid=None):
	"""`what`: "lesson" (prepared) or "aid" (the visual aid, `aid` says what it is). Only the leader of the next meeting."""
	frappe.get_doc("Sunday School Class", klass).check_permission("read")
	turn = rota.next_turn(klass)
	me = ex._servant_of(frappe.session.user)
	if not me or not turn or turn["leader"] != me:
		frappe.throw(_("Only the servant leading the next meeting can say this."))
	if what not in ("lesson", "aid"):
		frappe.throw(_("Invalid"))
	if not features.on(klass, "prep"):
		frappe.throw(_("Preparation is switched off for this class."))
	aid = " ".join((aid or "").split())
	if what == "aid" and not aid:
		frappe.throw(_("Write what the visual aid is."))
	name = frappe.db.get_value(DOCTYPE, {"class": klass, "meeting_date": turn["day"], "servant": me})
	doc = frappe.get_doc(DOCTYPE, name) if name else frappe.get_doc({"doctype": DOCTYPE, "class": klass, "meeting_date": turn["day"],
																   "servant": me})
	day = str(turn["day"])
	if what == "lesson":
		if doc.prepared:
			return get_prep(klass, turn)
		doc.prepared, doc.prepared_at = 1, now_datetime()
		title, text, args = "Lesson prepared", "{0} finished preparing the lesson for the meeting on {1}.", (ex._name_of(me), day)
	else:
		if doc.aid_prepared:
			return get_prep(klass, turn)
		doc.aid_prepared, doc.aid, doc.aid_at = 1, aid, now_datetime()
		title, text, args = "Visual aid prepared", "{0} prepared the visual aid for the meeting on {1}: {2}", (ex._name_of(me), day, aid)
	doc.save(ignore_permissions=True)
	if features.opt(klass, "prep", "tell_supervisors"):
		for u in supervisors(klass, besides=[me]):
			ex._tell(u, ex._in(u, title), ex._in(u, text, *args), doc.name, ref_doctype=DOCTYPE)
	return get_prep(klass, turn)


def _doc_for(klass, day, servant):
	name = frappe.db.get_value(DOCTYPE, {"class": klass, "meeting_date": day, "servant": servant})
	return frappe.get_doc(DOCTYPE, name) if name else frappe.get_doc(
		{"doctype": DOCTYPE, "class": klass, "meeting_date": day, "servant": servant}).insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def unset_prepared(klass, what):
	"""He takes a tick back (the supervisors are not told again)."""
	frappe.get_doc("Sunday School Class", klass).check_permission("read")
	turn = rota.next_turn(klass)
	me = ex._servant_of(frappe.session.user)
	if not me or not turn or turn["leader"] != me or what not in ("lesson", "aid"):
		frappe.throw(_("Only the servant leading the next meeting can say this."))
	doc = _doc_for(klass, turn["day"], me)
	if what == "lesson":
		doc.prepared, doc.prepared_at = 0, None
	else:
		doc.aid_prepared, doc.aid, doc.aid_at = 0, "", None
	doc.save(ignore_permissions=True)
	return get_prep(klass, turn)


# ---- reminders ----

def _left(doc):
	return "both" if doc.prepared and doc.aid_prepared else "aid" if doc.prepared else "lesson" if doc.aid_prepared else "none"


def _remind_text(doc, day):
	left = _left(doc)
	if left == "both":
		return ("Reminder", "I know that you know that you lead the next meeting on {0}, and that you already prepared the lesson "
				"and the visual aid. This is just a reminder.")
	return ("Remember the next meeting", {
		"none": "Remember that you lead the next meeting on {0}. The lesson and the visual aid are not prepared yet.",
		"aid": "Remember that you lead the next meeting on {0}. The lesson is prepared; the visual aid is left.",
		"lesson": "Remember that you lead the next meeting on {0}. The visual aid is prepared; the lesson is left.",
	}[left])


def _send(doc, title, text, day):
	user = ex._user_of(doc.servant)
	if user:
		ex._tell(user, ex._in(user, title), ex._in(user, text, day), doc.name, ref_doctype=DOCTYPE)


def remind():
	"""Scheduler, every five minutes: the new leader is told at once; the 9 pm reminders go once a day."""
	now, day0 = now_datetime(), getdate(today())
	for klass in frappe.get_all("Sunday School Class", pluck="name", ignore_permissions=True):
		try:
			if not features.on(klass, "reminders"):
				continue
			turn = rota.next_turn(klass)
			if not turn or getdate(turn["day"]) <= day0 or not ex._user_of(turn["leader"]):
				continue
			day = str(getdate(turn["day"]))
			doc = _doc_for(klass, day, turn["leader"])
			if not doc.assigned_notified:
				doc.assigned_notified = 1
				doc.save(ignore_permissions=True)
				if features.opt(klass, "reminders", "on_assign"):
					_send(doc, "You lead the next meeting", "You will lead the meeting on {0}. Remember to prepare the lesson and "
					  "the visual aid.", day)
			elif now.hour == cint(features.opt(klass, "reminders", "hour")) and not doc.stop_reminders and (not doc.last_reminded or getdate(doc.last_reminded) != day0) \
					and not (doc.snooze_until and day0 < getdate(doc.snooze_until)) \
					and (features.opt(klass, "reminders", "daily") or (getdate(day) - day0).days == 1) \
					and (_left(doc) != "both" or (getdate(day) - day0).days == 1):
				doc.last_reminded = day0
				doc.save(ignore_permissions=True)
				_send(doc, *_remind_text(doc, day), day)
			if not frappe.flags.in_test:  # a commit would keep a test's fixtures
				frappe.db.commit()
		except Exception:
			if frappe.flags.in_test:
				raise
			frappe.db.rollback()
			frappe.log_error(title="Lesson preparation reminder")


@frappe.whitelist()
def get_reminder(name):
	"""What the reminder's sheet shows: the meeting, what is done, and whether it is his to act on."""
	doc = frappe.get_doc(DOCTYPE, name)
	me = ex._servant_of(frappe.session.user)
	mine = bool(me and me == doc.servant)
	turn = rota.next_turn(doc.get("class"))
	live = bool(mine and turn and turn["leader"] == me and str(getdate(turn["day"])) == str(getdate(doc.meeting_date))
				and getdate(doc.meeting_date) > getdate(today()))
	return {"class": doc.get("class"), "date": str(getdate(doc.meeting_date)), "mine": mine, "live": live,
			"prepared": cint(doc.prepared), "aid_prepared": cint(doc.aid_prepared), "aid": doc.aid or "",
			"stopped": cint(doc.stop_reminders), "snooze_until": str(doc.snooze_until or "")}


def _mine(name):
	doc = frappe.get_doc(DOCTYPE, name)
	if not doc.servant or ex._servant_of(frappe.session.user) != doc.servant:
		frappe.throw(_("This reminder isn't yours."), frappe.PermissionError)
	return doc


@frappe.whitelist(methods=["POST"])
def snooze(name):
	"""Remind me after 2 days."""
	doc = _mine(name)
	doc.snooze_until = add_days(today(), 2)
	doc.save(ignore_permissions=True)
	return get_reminder(name)


@frappe.whitelist(methods=["POST"])
def stop_reminders(name):
	"""Don't remind me again."""
	doc = _mine(name)
	doc.stop_reminders = 1
	doc.save(ignore_permissions=True)
	return get_reminder(name)
