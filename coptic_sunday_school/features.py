"""Class and service settings (asked for on 2026-11-12): every feature that is not global is a plugin a supervisor can switch
off for his class, or for all the classes of his service, with its own few options.

  * the registry below says what exists (its group, default, what it needs, its options);
  * a `Feature Setting` row is one change: for a class, or for a service (the default of its classes);
  * a class with no row of its own follows its service, a service with none follows the registry's default;
  * switched off, a feature disappears (its tab, button or notification) but nothing is deleted.

Code asks `on(klass, key)` and `opt(klass, key, option)`. The points options live on the class itself (the fields the Structure
page edits) so there is one place for each value.

Whenever a new option is added to the app, ask the owner whether it belongs here (his standing rule, 2026-11-12)."""

import frappe
from frappe import _
from frappe.utils import cint

DOCTYPE = "Feature Setting"


def _switch(key, label, default=1, hint=None):
	return {"key": key, "type": "switch", "label": label, "default": default, "hint": hint}


def _choice(key, label, choices, default, hint=None, field=None, service_only=False):
	"""`service_only`: set on the service's settings only (a class's settings don't show it)."""
	return {"key": key, "type": "choice", "label": label, "choices": choices, "default": default, "hint": hint, "field": field,
			"service_only": service_only}


def _servants(key, label, hint=None, service_only=False):
	"""Servants of the class's service, chosen by name (none chosen: the default rule applies)."""
	return {"key": key, "type": "servants", "label": label, "default": [], "hint": hint, "service_only": service_only}


def _number(key, label, default=0, hint=None, field=None, show=None):
	"""`show`: "option=value", shown only while that other option has that value."""
	return {"key": key, "type": "number", "label": label, "default": default, "hint": hint, "field": field, "show": show}


# `field`: the value is a field of the Sunday School Class itself (the points rules), read and written there.
FEATURES = [
	{"key": "followup", "group": "Follow-up", "label": "Follow-up tab",
	 "hint": "The tab where servants record calls and visits to students who missed meetings. Off: the tab is hidden.", "default": 1},
	{"key": "servant_followup", "group": "Follow-up", "label": "Each servant follows up specific students",
	 "hint": "On: a supervisor gives each servant his own students, and the Follow-up tab opens on \"My follow-up\". "
			 "Off: nobody has his own students; every servant follows up the whole class.", "default": 1},

	{"key": "rota", "group": "Lesson leader", "label": "Lesson leader rota",
	 "hint": "On: the servants take turns leading the lesson, in a set order with dates. "
			 "Off: no order or dates are kept, and the excuse, preparation and reminders below are off too.", "default": 1},
	{"key": "split_leaders", "group": "Lesson leader", "label": "Split the lesson leaders",
	 "hint": "On: the class's students are split, so 2 to 4 servants lead each meeting together, and the Lesson leaders table shows a column for each. "
			 "Off: one servant leads each meeting.", "default": 0, "needs": "rota", "options": [
		 _choice("columns", "Lesson leaders per meeting", [[2, "2"], [3, "3"], [4, "4"]], 2,
				 "How many servants lead the same meeting together (one column each in the table)."),
	 ]},
	{"key": "opening_rota", "group": "Lesson leader", "label": "Opening lesson rota",
	 "hint": "On: a tab inside the Lesson rota shows the opening lesson turns, in a set order with dates. "
			 "Off: the tab is hidden.", "default": 1, "needs": "rota", "options": [
		 _choice("scope", "The opening rota belongs to", [["service", "The whole service (all its servants, the same tab in every class)"],
														  ["class", "Each class (only its own servants)"]], "service",
				 "Chosen by the service admin. For the whole service, the two settings below are the service's. For each class, "
				 "each class's own settings below are used.", service_only=True),
		 _servants("editors", "Servants who can change the order",
				   "The service admin (or the class admin, when the rota belongs to each class) can always change it. These servants can too."),
		 _choice("per_turn", "Servants opening together each time", [[1, "1 (not split)"], [2, "2"], [3, "3"], [4, "4"]], 1,
				 "Up to 4 servants take each turn together; the table shows them as one group."),
	 ]},
	{"key": "excuse", "group": "Lesson leader", "label": "Excuse button",
	 "hint": "On: the servant whose turn it is can press Excuse, and the next servants are asked to take over. Off: there is no Excuse button.",
	 "default": 1, "needs": "rota", "options": [
		 _choice("cutoff_days", "Last day to excuse", [[1, "The day before"], [2, "Two days before"], [3, "Three days before"]], 1,
				 "How long before the meeting he can still excuse himself"),
		 _choice("pause_hours", "Wait before asking the next servant", [[0, "Ask at once"], [1, "1 hour"], [3, "3 hours"], [12, "12 hours"]], 1,
				 "The servants are asked one at a time. This is how long to wait for an answer before the next one is asked too."),
		 _choice("all_at_once_days", "Ask all the servants together from", [[0, "Never"], [1, "1 day before"], [2, "2 days before"], [3, "3 days before"]], 2,
				 "Close to the meeting there is no time to wait, so from this day everyone is asked at the same time."),
		 _switch("tell_supervisors", "Tell the supervisors at each step", 1,
				 "The class and service supervisors are notified when someone excuses, refuses, or takes the lesson."),
	 ]},
	{"key": "prep", "group": "Lesson leader", "label": "Preparation ticks",
	 "hint": "On: the servant leading the next meeting sees two buttons, \"Lesson prepared\" and \"Visual aid prepared\". Off: no buttons.",
	 "default": 1, "needs": "rota", "options": [
		 _switch("tell_supervisors", "Tell the supervisors when he ticks", 1, "The class and service supervisors are notified each time he ticks one.")]},
	{"key": "reminders", "group": "Lesson leader", "label": "Reminders to the leader",
	 "hint": "On: the servant is notified when he is given a meeting to lead, then reminded each evening until the meeting. Off: he gets no notifications.",
	 "default": 1, "needs": "rota", "options": [
		 _switch("on_assign", "Tell him as soon as he is assigned", 1, "A notification the moment he becomes the next leader."),
		 _switch("daily", "Remind him every day", 1, "Off: he is reminded only on the day before the meeting."),
		 _choice("hour", "Time of the reminder", [[18, "6 pm"], [19, "7 pm"], [20, "8 pm"], [21, "9 pm"], [22, "10 pm"]], 21,
				 "Sent once a day at this time. A servant who prepared everything is reminded only on the day before."),
	 ]},

	{"key": "birthday", "group": "Follow-up", "label": "Student birthdays",
	 "hint": "On: the servants of the class are notified the day before a student's birthday. Off: no notifications.",
	 "default": 1, "options": [
		 _choice("hour", "Time of the notification", [[9, "9 am"], [12, "12 pm"], [18, "6 pm"], [20, "8 pm"]], 18,
				 "Sent once, at this time on the day before the birthday."),
	 ]},

	{"key": "attendance", "group": "Attendance", "label": "Attendance tab",
	 "hint": "Taking the students' attendance at each meeting. Off: the tab is hidden.", "default": 1},
	{"key": "absence_alert", "group": "Attendance", "label": "Alert about students who keep missing",
	 "hint": "On: a notification is sent when a student misses several meetings in a row. Off: no alerts.",
	 "default": 0, "needs": "attendance", "options": [
		 _choice("after", "After how many missed meetings in a row", [[2, "2"], [3, "3"], [4, "4"], [5, "5"]], 3,
				 "For example 3: the alert is sent when a student misses his 3rd meeting in a row."),
		 _choice("who", "Who is told", [["assigned", "The servant who follows him up"], ["all", "All the servants of the class"]], "assigned",
				 "The class supervisors are always told. \"The servant who follows him up\" needs students given to servants (see Follow-up)."),
	 ]},

	{"key": "face_attendance", "group": "Attendance", "label": "Attendance from a photo",
	 "hint": "On: the attendance board has a Photo button. A photo of the class is read for faces, each is matched to a student, "
			 "and the servant confirms before saving. Only numbers describing each confirmed face are kept, never the photo. "
			 "Off: no Photo button.", "default": 0, "needs": "attendance"},

	{"key": "points", "group": "Points", "label": "Points tab",
	 "hint": "Giving points to the students. Off: the tab is hidden and no points can be given.", "default": 1, "options": [
		_number("weekly_points_limit", "Most points the class can give in a week", 0,
				"The total for all the students together. For example 50: once 50 points have been given in a week, no more can be given until the next week. 0 = no limit.",
				field="weekly_points_limit"),
		_switch("allow_minus", "Allow taking points away", 1,
				"On: servants can remove points from a student (for example for bad behaviour). Off: points can only be given, never taken away."),
		_number("points_per_attendance", "Points for each meeting a student attends", 0,
				"Given automatically when the attendance is submitted. For example 2. 0 = none.", field="points_per_attendance"),
		_number("streak_length", "Meetings in a row to earn a bonus", 0,
				"For example 4: a student who attends 4 meetings in a row, without missing one, earns the bonus. 0 = no bonus.", field="streak_length"),
		_number("streak_bonus_points", "Bonus points for those meetings in a row", 0,
				"Given each time a student completes the number of meetings above. It works together with the points for each meeting.",
				field="streak_bonus_points"),
	]},
	{"key": "class_points", "group": "Points", "label": "Class points",
	 "hint": "A separate score for the class as a whole (for example a prize for the class), apart from the students' points. Off: it is hidden in this class.",
	 "default": 1},
	{"key": "gifts", "group": "Points", "label": "Gifts tab",
	 "hint": "Gifts the students get with their points in this class: servants list them, students ask for them. Off: the tab is hidden for the servants and the students.",
	 "default": 1, "options": [
		_servants("handlers", "Who can add gifts, hand them over, refuse or take them back",
				  "Only these servants can add or change the gifts (one list for the whole service), mark a gift delivered, refuse it or take it back (the points go back to the student). None chosen: every servant who can give points."),
	]},

	{"key": "badges", "group": "Points", "label": "Badges tab",
	 "hint": "Badges the servants make and give to students (one list for the whole service; each badge once per student). The students see theirs on their page. Off: the tab is hidden for the servants and the students.",
	 "default": 1},

	{"key": "news", "group": "Communication", "label": "Announcements tab",
	 "hint": "Sending announcements to the servants and students of the class. Off: the tab is hidden.", "default": 1},
	{"key": "approvals", "group": "Communication", "label": "Approval list",
	 "hint": "Servants that other services ask for, waiting for approval. Off: the tab is hidden.", "default": 1},
]
BY_KEY = {f["key"]: f for f in FEATURES}
GROUPS = ["Follow-up", "Lesson leader", "Attendance", "Points", "Communication"]

# starter bundles: what each switches on (the rest off)
PRESETS = {
	"simple": {"attendance", "points", "news"},
	"standard": {"attendance", "points", "class_points", "gifts", "badges", "news", "followup", "servant_followup", "birthday", "approvals", "rota", "excuse", "prep"},
	"full": set(BY_KEY),
}


def _rows(klass):
	"""The settings that apply to this class: its service's, then its own over them: {key: {"on": 0|1, "options": {}}}."""
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	out = {}
	for level, name in (("Service", service), ("Class", klass)):
		if not name:
			continue
		for r in frappe.get_all(DOCTYPE, {"level": level, "scope": name}, ["feature", "enabled", "options"], ignore_permissions=True):
			prior = out.get(r.feature, {"on": None, "options": {}})
			prior["on"] = cint(r.enabled)
			prior["options"] = {**prior["options"], **(frappe.parse_json(r.options) if r.options else {})}
			out[r.feature] = prior
	return out


def _cache():
	if not hasattr(frappe.local, "ss_features"):
		frappe.local.ss_features = {}
	return frappe.local.ss_features


def forget():
	frappe.local.ss_features = {}


def effective(klass):
	"""{key: {"on": bool, "options": {...}}} for a class, a switch off if what it needs is off."""
	cache = _cache()
	if klass in cache:
		return cache[klass]
	rows = _rows(klass) if klass else {}
	out = {}
	for f in FEATURES:
		r = rows.get(f["key"], {})
		on = bool(f["default"] if r.get("on") is None else r["on"])
		out[f["key"]] = {"on": on, "options": r.get("options", {})}
	for f in FEATURES:  # one that needs another is off with it
		if f.get("needs") and not out[f["needs"]]["on"]:
			out[f["key"]]["on"] = False
	cache[klass] = out
	return out


def on(klass, key):
	"""Whether the class uses this feature."""
	return effective(klass)[key]["on"] if klass and key in BY_KEY else True


def opt(klass, key, name):
	"""An option's value for the class (its own, its service's, else the default; a points rule is on the class)."""
	spec = next(o for o in BY_KEY[key].get("options", []) if o["key"] == name)
	if spec.get("field") and klass:
		v = frappe.db.get_value("Sunday School Class", klass, spec["field"])
		return v if v not in (None, "") else spec["default"]
	if not klass:
		return spec["default"]
	v = effective(klass)[key]["options"].get(name)
	return spec["default"] if v is None else v


def for_service(service):
	return {k: v["on"] for k, v in _service_effective(service).items()}


def for_page(klass):
	"""The switches the pages need to hide what is off."""
	return {k: v["on"] for k, v in effective(klass).items()}


# ---- who may change them ----

def _can_change(level, name):
	from coptic_sunday_school.permissions import has_capability

	if level == "Class":
		return has_capability("assign_lesson_leader", class_name=name)
	return has_capability("assign_lesson_leader", service=name)


def gear_allowed(**node):
	"""The gear on a tab (to its class settings) shows for a Service Supervisor and above, over that class or service."""
	from coptic_sunday_school.permissions import ROLE_RANK, best_rank, is_admin

	return is_admin() or best_rank(**node) >= ROLE_RANK["Service Supervisor"]


def can_change(level, name):
	return _can_change(level, name)


def _check(level, name):
	if level not in ("Class", "Service") or not frappe.db.exists("Sunday School " + level, name):
		frappe.throw(_("Invalid"))
	if not _can_change(level, name):
		frappe.throw(_("You may not change these settings."), frappe.PermissionError)


# ---- what the settings tab calls ----

def _own(level, name):
	return {r.feature: r for r in frappe.get_all(DOCTYPE, {"level": level, "scope": name}, ["name", "feature", "enabled", "options"],
												ignore_permissions=True)}


@frappe.whitelist()
def get_settings(level, name):
	"""The tab: each group's features with their switch and options, as this class (or service) has them now. A service's
	settings are the same as a class's (2026-11-20): what a service sets is its classes' default."""
	_check(level, name)
	own = _own(level, name)
	if level == "Class":
		eff = effective(name)
		service = frappe.db.get_value("Sunday School Class", name, "service")
		inherited = _rows_of_service(service)
		pending = {r.feature: r for r in frappe.get_all(REQUEST, {"class": name, "status": "Pending"}, ["*"], ignore_permissions=True)}
	else:
		eff = _service_effective(name)
		inherited, pending = {}, {}
	groups = []
	for g in GROUPS:
		items = []
		for f in FEATURES:
			if f["group"] != g:
				continue
			e = eff[f["key"]]
			needs_off = bool(f.get("needs") and not eff[f["needs"]]["on"])
			opts = []
			for o in f.get("options", []):
				if level == "Class" and o.get("service_only"):
					continue  # one rota for the whole service: its options are the service's
				v = opt(name, f["key"], o["key"]) if level == "Class" else (e["options"].get(o["key"]) if e["options"].get(o["key"]) is not None else o["default"])
				choices = _servant_choices(level, name, own_class=f["key"] == "opening_rota" and level == "Class" and _opening_per_class(name)) if o["type"] == "servants" else [[c[0], _(c[1])] for c in o.get("choices", [])]
				opts.append({"key": o["key"], "type": o["type"], "label": _(o["label"]), "hint": _(o["hint"]) if o.get("hint") else None,
							 "value": v, "show": o.get("show"), "choices": choices})
			p = pending.get(f["key"])
			items.append({"key": f["key"], "label": _(f["label"]), "hint": _(f["hint"]) if f.get("hint") else None,
						  "on": e["on"] and not needs_off, "needs": f.get("needs"), "needs_off": needs_off,
						  "own": f["key"] in own, "from_service": level == "Class" and f["key"] in inherited and f["key"] not in own,
						  "pending": _describe(p.feature, p.enabled, p.options, level, name) if p else None,
						  "options": opts})
		groups.append({"key": g, "label": _(g), "items": items})
	out = {"level": level, "name": name, "groups": groups,
		   # a class supervisor's change to what the service set waits for the service supervisor (2026-11-20)
		   "needs_approval": level == "Class" and not _can_change("Service", _service_of(level, name))}
	if level == "Service":
		out["requests"] = _requests_of(name)
	return out


# ---- a class's change to what its service set: asked first (2026-11-20) ----

REQUEST = "Setting Change Request"


def _describe(key, enabled, options, level, name):
	"""What is asked for, in words: "On", "Off", "Label: value"."""
	f = BY_KEY.get(key) or {}
	spec = {o["key"]: o for o in f.get("options", [])}
	parts = []
	if enabled not in (None, ""):
		parts.append(_("On") if cint(enabled) else _("Off"))
	opts = frappe.parse_json(options) if isinstance(options, str) and options else (options or {})
	for k, v in opts.items():
		o = spec.get(k)
		if not o:
			continue
		if o["type"] == "switch":
			val = _("On") if cint(v) else _("Off")
		elif o["type"] == "servants":
			names = dict(_servant_choices(level, name))
			val = "، ".join(names.get(x, x) for x in v) or _("Every servant who can give points.")
		elif o["type"] == "number":
			val = str(v)
		else:
			val = next((_(c[1]) for c in o.get("choices", []) if str(c[0]) == str(v)), str(v))
		parts.append(f"{_(o['label'])}: {val}")
	return " · ".join(parts)


def _set_by_service(klass, key, enabled, plain, fields):
	"""Whether this change touches what the class's service set: its switch for the feature, or one of its options."""
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	row = _own("Service", service).get(key) if service else None
	if not row:
		return False
	set_opts = frappe.parse_json(row.options) if row.options else {}
	return enabled is not None or any(k in set_opts for k in {**plain, **fields})


def _ask(klass, key, enabled, options):
	"""The change waits for the service supervisors, who are told."""
	from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse.lesson_leader_excuse import _in

	service = frappe.db.get_value("Sunday School Class", klass, "service")
	for old in frappe.get_all(REQUEST, {"class": klass, "feature": key, "status": "Pending"}, pluck="name", ignore_permissions=True):
		frappe.db.set_value(REQUEST, old, "status", "Withdrawn")  # the newest one replaces it
	req = frappe.get_doc({"doctype": REQUEST, "class": klass, "service": service, "feature": key,
						  "enabled": None if enabled is None else cint(enabled), "options": frappe.as_json(options) if options else None,
						  "requested_by": frappe.session.user})
	req.insert(ignore_permissions=True)
	who = frappe.db.get_value("Sunday School Servant", {"user": frappe.session.user}, "display_name") or frappe.session.user
	title = frappe.db.get_value("Sunday School Class", klass, "class_name")
	for u in _service_supervisors(service):
		if u == frappe.session.user:
			continue
		_tell(u, _in(u, "Class settings: approval asked"),
			  _in(u, "{0} asks to change \"{1}\" in {2}. Open the service settings to approve or refuse.", who, _in(u, BY_KEY[key]["label"]), title),
			  req.name, ref_doctype=REQUEST)
	return req.name


def _tell(user, title, body, req, ref_doctype=None):
	"""In his bell and on his phones; a tap opens the settings it is about (ss_shell.js open_about)."""
	from coptic_sunday_school import push

	frappe.get_doc({"doctype": "SS Notification", "user": user, "title": title, "body": body,
					"ref_doctype": REQUEST, "ref_name": req}).insert(ignore_permissions=True)
	push._commit()
	n = push.unread_of(user)
	frappe.publish_realtime("ss_notification", {"unread": n}, user=user)
	if not frappe.flags.in_test:
		frappe.enqueue("coptic_sunday_school.push.send_to_user", enqueue_after_commit=True, queue="short", user=user,
					   title=title, body=body, badge=n, data={"announcement": f"note:{REQUEST}|{req}"})


def _service_supervisors(service):
	return sorted(set(frappe.get_all("Servant Assignment", {"service": service, "is_active": 1, "scope_type": "Service",
															 "assignment_role": "Service Supervisor", "user": ["is", "set"]},
									 pluck="user", ignore_permissions=True)))


def _requests_of(service):
	classes = dict(frappe.get_all("Sunday School Class", {"service": service}, ["name", "class_name"], as_list=True, ignore_permissions=True))
	out = []
	for r in frappe.get_all(REQUEST, {"service": service, "status": "Pending"}, ["*"], order_by="creation asc", ignore_permissions=True):
		out.append({"name": r.name, "class": r.get("class"), "class_title": classes.get(r.get("class")), "feature": _(BY_KEY[r.feature]["label"]),
					"change": _describe(r.feature, r.enabled, r.options, "Class", r.get("class")),
					"by": frappe.db.get_value("Sunday School Servant", {"user": r.requested_by}, "display_name") or r.requested_by,
					"on": str(r.creation)})
	return out


@frappe.whitelist(methods=["POST"])
def decide_request(name, approve):
	"""The service supervisor approves (the class's change is made) or refuses; whoever asked is told."""
	from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse.lesson_leader_excuse import _in

	req = frappe.get_doc(REQUEST, name)
	_check("Service", req.service)
	if req.status != "Pending":
		frappe.throw(_("This request was already answered."))
	ok = cint(approve)
	if ok:
		plain, fields = _clean("Class", req.get("class"), req.feature, frappe.parse_json(req.options) if req.options else {})
		_apply("Class", req.get("class"), req.feature, req.enabled, plain, fields)
	req.db_set({"status": "Approved" if ok else "Refused", "decided_by": frappe.session.user, "decided_on": frappe.utils.now_datetime()})
	u, title = req.requested_by, frappe.db.get_value("Sunday School Class", req.get("class"), "class_name")
	if u:
		_tell(u, _in(u, "Class settings"), _in(u, ("The change to \"{0}\" in {1} was approved." if ok else "The change to \"{0}\" in {1} was refused."),
											   _in(u, BY_KEY[req.feature]["label"]), title), req.name, ref_doctype=REQUEST)
	forget()
	return get_settings("Service", req.service)


@frappe.whitelist()
def where_is_request(name):
	"""A notification about a request opens the right settings: the service's (to answer) or the class's (who asked)."""
	r = frappe.db.get_value(REQUEST, name, ["class", "service", "requested_by"], as_dict=True)
	if not r:
		return None
	return r["class"] if r.requested_by == frappe.session.user else r.service


def _service_of(level, name):
	return name if level == "Service" else frappe.db.get_value("Sunday School Class", name, "service")


def _opening_per_class(klass):
	"""Whether the service made the opening rota one per class."""
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	return bool(service) and _service_effective(service)["opening_rota"]["options"].get("scope") == "class"


def _servant_choices(level, name, own_class=False):
	"""[[servant, full name]] of everyone serving in the service now (in it or in one of its classes); `own_class`: only
	the servants of that class."""
	service = _service_of(level, name)
	where = {"class": name, "is_active": 1} if own_class and level == "Class" else {"service": service, "is_active": 1}
	rows = frappe.get_all("Servant Assignment", where, ["servant", "servant_name"],
						  order_by="servant_name asc", ignore_permissions=True) if service else []
	return list({r.servant: [r.servant, r.servant_name or r.servant] for r in rows}.values())


def _rows_of_service(service):
	return _own("Service", service) if service else {}


def _service_effective(service):
	rows = {}
	for k, r in _own("Service", service).items():
		rows[k] = {"on": cint(r.enabled), "options": frappe.parse_json(r.options) if r.options else {}}
	out = {f["key"]: {"on": bool(f["default"] if rows.get(f["key"], {}).get("on") is None else rows[f["key"]]["on"]),
					  "options": rows.get(f["key"], {}).get("options", {})} for f in FEATURES}
	for f in FEATURES:
		if f.get("needs") and not out[f["needs"]]["on"]:
			out[f["key"]]["on"] = False
	return out


def _upsert(level, name, key, enabled, options):
	row = frappe.db.get_value(DOCTYPE, {"level": level, "scope": name, "feature": key}, "name")
	doc = frappe.get_doc(DOCTYPE, row) if row else frappe.get_doc({"doctype": DOCTYPE, "level": level, "scope": name, "feature": key,
																   "enabled": BY_KEY[key]["default"]})
	if enabled is not None:
		doc.enabled = cint(enabled)
	if options:
		doc.options = frappe.as_json({**(frappe.parse_json(doc.options) if doc.options else {}), **options})
	doc.flags.ignore_permissions = True
	doc.save() if row else doc.insert()


def _clean(level, name, key, options):
	"""The options as given, checked and typed: (plain ones, ones kept on the class itself)."""
	spec = {o["key"]: o for o in BY_KEY[key].get("options", [])}
	plain, fields = {}, {}
	for k, v in (options or {}).items():
		o = spec.get(k)
		if not o:
			frappe.throw(_("Invalid"))
		if o["type"] == "number":
			v = max(0, cint(v))
		elif o["type"] == "switch":
			v = cint(v)
		elif o["type"] == "servants":
			v = frappe.parse_json(v) if isinstance(v, str) else (v or [])
			ok = {c[0] for c in _servant_choices(level, name)}
			if not isinstance(v, list) or any(x not in ok for x in v):
				frappe.throw(_("Invalid"))
		else:
			allowed = [c[0] for c in o["choices"]]
			v = next((c for c in allowed if str(c) == str(v)), None)
			if v is None:
				frappe.throw(_("Invalid"))
		(fields if o.get("field") else plain)[k] = v
	return plain, fields


def _apply(level, name, key, enabled, plain, fields):
	spec = {o["key"]: o for o in BY_KEY[key].get("options", [])}
	if fields and level == "Class":
		frappe.db.set_value("Sunday School Class", name, {spec[k]["field"]: v for k, v in fields.items()})
		frappe.clear_document_cache("Sunday School Class", name)
	elif fields:
		# a service's points rule: its classes' value, except where a class set its own
		for c in frappe.get_all("Sunday School Class", {"service": name}, pluck="name", ignore_permissions=True):
			row = _own("Class", c).get(key)
			mine = frappe.parse_json(row.options) if row and row.options else {}
			vals = {spec[k]["field"]: v for k, v in fields.items() if k not in mine}
			if vals:
				frappe.db.set_value("Sunday School Class", c, vals)
				frappe.clear_document_cache("Sunday School Class", c)
	# the rules on the class are noted in its row too, so its service's later change leaves them
	kept = {**plain, **fields}
	if enabled is not None or kept:
		_upsert(level, name, key, enabled, kept)
	forget()


@frappe.whitelist(methods=["POST"])
def save_setting(level, name, key, enabled=None, options=None):
	"""One feature's switch and/or options (a class's own copy is made the first time it differs from its service). A
	class supervisor's change to what the service set is asked of the service supervisor first (2026-11-20)."""
	_check(level, name)
	if key not in BY_KEY:
		frappe.throw(_("Invalid"))
	options = frappe.parse_json(options) if options else {}
	plain, fields = _clean(level, name, key, options)
	if level == "Class" and not _can_change("Service", _service_of(level, name)) and _set_by_service(name, key, enabled, plain, fields):
		_ask(name, key, enabled, {**plain, **fields})
		out = get_settings(level, name)
		out["asked"] = 1
		return out
	_apply(level, name, key, enabled, plain, fields)
	return get_settings(level, name)


@frappe.whitelist(methods=["POST"])
def reset_setting(level, name, key):
	"""A class goes back to following its service for this feature."""
	_check(level, name)
	for r in frappe.get_all(DOCTYPE, {"level": level, "scope": name, "feature": key}, pluck="name", ignore_permissions=True):
		frappe.delete_doc(DOCTYPE, r, ignore_permissions=True, force=True)
	forget()
	return get_settings(level, name)


@frappe.whitelist(methods=["POST"])
def apply_preset(level, name, preset):
	"""A starter bundle: the features in it on, the others off."""
	_check(level, name)
	if preset not in PRESETS:
		frappe.throw(_("Invalid"))
	asks = level == "Class" and not _can_change("Service", _service_of(level, name))
	asked = 0
	for f in FEATURES:
		want = 1 if f["key"] in PRESETS[preset] else 0
		if asks and _set_by_service(name, f["key"], want, {}, {}):
			if effective(name)[f["key"]]["on"] != bool(want):
				_ask(name, f["key"], want, {})
				asked = 1
			continue
		_upsert(level, name, f["key"], want, None)
	forget()
	out = get_settings(level, name)
	out["asked"] = asked
	return out
