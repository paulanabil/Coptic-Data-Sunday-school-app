"""Sons of Light's own lists for a student's form (asked for on 2026-11-23: "the same fields and choosable options"):
Country → State → City → Area, and the educational systems with their grades.

Countries and grades are read whole, and the states of the countries in use (import_lists, once after a deploy and
then weekly). The rest are many, so a country's states, a state's cities and a city's areas are read the first time
someone opens that list, and again after a week (standard_queries in hooks: the desk, the class sheets and the app all search through
here). Rows keep Sons of Light's id in sol_id, so the sync sends and reads the same place. Without a connection the
lists show what is already here.
"""

import frappe
from frappe import _

from coptic_sunday_school.arabic import normalize as ar

FRESH = 7 * 24 * 3600  # a state's cities / a city's areas are read again after a week
LEVELS = {  # doctype: (title field, the field naming the level above, its doctype, Sons of Light list, its parameter)
	"Governorate": ("governorate_name", "country", "Country", "states", "country_id"),
	"City": ("city_name", "state", "Governorate", "cities", "state_id"),
	"Area": ("area_name", "city", "City", "areas", "city_id"),
}


def _ctx():
	from coptic_sunday_school import sons_of_light as sol
	from coptic_sunday_school.sol_import import _Ctx

	return _Ctx(sol._settings(), False)


def _set(doctype, sid, values, match=None):
	"""The row with this Sons of Light id (or, the first time, the one named `match` there), updated only where it
	differs; else a new one. Returns its name."""
	name = frappe.db.get_value(doctype, {"sol_id": str(sid)}, "name")
	if not name and match:
		name = frappe.db.get_value(doctype, {**match, "sol_id": ["is", "not set"]}, "name")
	if name:
		now = frappe.db.get_value(doctype, name, list(values) + ["sol_id"], as_dict=True)
		changed = {k: v for k, v in {**values, "sol_id": str(sid)}.items() if (now.get(k) or "") != (v or "")}
		if changed:
			frappe.db.set_value(doctype, name, changed, update_modified=False)
		return name
	doc = frappe.get_doc({"doctype": doctype, "sol_id": str(sid), **values})
	doc.flags.ignore_permissions = doc.flags.ignore_mandatory = doc.flags.ignore_links = True
	doc.insert(ignore_permissions=True)
	return doc.name


def import_countries(ctx=None):
	ctx = ctx or _ctx()
	out = {}
	for c in ctx.api("countries"):
		if not c.get("id") or not (c.get("name") or "").strip():
			continue  # "Unknown"
		title = ar(c["name"].strip())
		known = frappe.db.exists("Country", {"sol_id": str(c["id"])})
		try:
			out[c["id"]] = _set("Country", c["id"], {} if known else {"country_name": title}, match={"country_name": title})
		except frappe.DuplicateEntryError:
			frappe.clear_last_message()  # a second Sons of Light country of the same name: the first one stands
	return out


def _children(doctype, parent, ctx=None, force=False):
	"""The rows of `doctype` under `parent` (a record of the level above), read from Sons of Light unless read within
	the week. Returns how many it has, or None when Sons of Light couldn't be read."""
	title, up, up_dt, path, param = LEVELS[doctype]
	psid = frappe.db.get_value(up_dt, parent, "sol_id")
	if not psid:
		return None
	key = f"ss_places|{doctype}|{psid}"
	if not force and frappe.cache.get_value(key):
		return frappe.db.count(doctype, {up: parent})
	try:
		rows = (ctx or _ctx()).api(path, **{param: int(psid)})
	except Exception:
		frappe.log_error(title=f"Sons of Light {path} {psid}")
		return None
	chain = {up: parent}
	if doctype == "City":
		chain["country"] = frappe.db.get_value("Governorate", parent, "country")
	elif doctype == "Area":
		above = frappe.db.get_value("City", parent, ["state", "country"], as_dict=True) or {}
		chain.update(state=above.get("state"), country=above.get("country"))
	for r in rows or []:
		name = ar((r.get("name") or "").strip())
		if r.get("id") and name:
			_set(doctype, r["id"], {title: name, **chain}, match={title: name, up: parent})
	# "read this week" only once the rows are saved: a dry run or a failed request rolls them back and reads again
	frappe.db.after_commit.add(lambda: frappe.cache.set_value(key, 1, expires_in_sec=FRESH))
	return len(rows or [])


def ensure_states(country, **kw):
	return _children("Governorate", country, **kw)


def ensure_cities(state, **kw):
	return _children("City", state, **kw)


def ensure_areas(city, **kw):
	return _children("Area", city, **kw)


def import_grades(ctx=None):
	"""Every educational system and every grade of each (Sons of Light's get_grads lists one system at a time)."""
	ctx = ctx or _ctx()
	systems = {}
	for s in ctx.api("get_grads_systems"):
		name = s.get("translated_name") or (s.get("name") or {}).get("en") or (s.get("name") or {}).get("ar") or f"System {s['id']}"
		systems[s["id"]] = frappe.db.get_value("Grade System", {"sol_id": str(s["id"])}, "name") or \
			_set("Grade System", s["id"], {"system_name": name}, match={"system_name": name})
	for sid, system in systems.items():
		for g in ctx.api("get_grads", system_id=sid):
			if g.get("system_id") not in (None, sid):
				continue
			ar_title = g.get("title") or f"Grade {g['id']}"
			values = {"grade_name_ar": ar_title, "stage": ar_title, "sequence": 2000000 + g["id"], "grade_system": system}
			if not frappe.db.exists("Grade", {"sol_id": str(g["id"])}):
				values["grade_name_en"] = f"{g.get('translated_title') or ar_title} [{g['id']}]"
			_set("Grade", g["id"], values)
	return len(systems)


@frappe.whitelist()
def import_lists():
	"""Countries, the states of the countries in use and every educational system's grades from Sons of Light (weekly,
	and by hand after a deploy). Another country's states, a state's cities and a city's areas come when first opened."""
	frappe.only_for("System Manager")
	ctx = _ctx()
	countries = import_countries(ctx)
	states = 0  # the states of the countries in use (others when first opened: states are scopes too, keep them few)
	used = set(frappe.get_all("Governorate", {"country": ["is", "set"]}, pluck="country")) | {frappe.db.get_value("Country", {"sol_id": "1"})}
	for name in frappe.get_all("Country", {"sol_id": ["is", "set"], "name": ["in", list(used - {None})]}, pluck="name"):
		states += ensure_states(name, ctx=ctx, force=True) or 0
	grades = import_grades(ctx)
	frappe.db.commit()
	return {"countries": len(countries), "states": states, "grade_systems": grades}


def weekly():
	"""Scheduler: Sons of Light's lists, again (new countries, states and grades)."""
	from coptic_sunday_school import sons_of_light as sol

	try:
		settings = frappe.get_single(sol.SETTINGS)
		if not settings.enabled:
			return
		frappe.set_user("Administrator")
		import_lists()
	except Exception:
		frappe.log_error(title="Sons of Light lists")


# ---- the lists as searched (hooks.standard_queries): each one's rows under the level chosen above ----

def _parent(filters, field):
	"""The value the form gave for `field` in a link search's filters (a dict or a list of conditions)."""
	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	if isinstance(filters, dict):
		v = filters.get(field)
		return v[-1] if isinstance(v, (list, tuple)) else v
	for f in filters or []:
		if isinstance(f, (list, tuple)) and len(f) >= 3 and f[-3] == field:
			return f[-1]
	return None


def _search(doctype, txt, start, page_len, filters):
	title, up = LEVELS[doctype][:2] if doctype in LEVELS else ("country_name", None)
	where = {}
	if up:
		parent = _parent(filters, up)
		if parent:
			_children(doctype, parent)  # read from Sons of Light the first time it is opened (and weekly)
			where[up] = parent
	if _parent(filters, "sol_id"):  # the student's form lists Sons of Light's countries only
		where["sol_id"] = ["is", "set"]
	if txt:
		where[title] = ["like", f"%{ar(txt)}%"]
	rows = frappe.get_all(doctype, filters=where, fields=["name", title], order_by=f"{title} asc",
						  start=start, page_length=page_len)
	return [(r.name, r[title]) for r in rows]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def countries(doctype, txt, searchfield, start, page_len, filters):
	return _search("Country", txt, start, page_len, filters)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def states(doctype, txt, searchfield, start, page_len, filters):
	return _search("Governorate", txt, start, page_len, filters)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def cities(doctype, txt, searchfield, start, page_len, filters):
	return _search("City", txt, start, page_len, filters)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def areas(doctype, txt, searchfield, start, page_len, filters):
	return _search("Area", txt, start, page_len, filters)


# ---- students' places typed before the lists (text) → the rows of the lists ----

@frappe.whitelist()
def map_student_places(dry_run=1):
	"""Each student's country / state / city / area, typed as names before 2026-11-23, set to the list rows of those
	names (the lists read from Sons of Light as needed). What has no row keeps its words in Landmark, so nothing is
	lost. Returns the counts and the names that matched nothing."""
	frappe.only_for("System Manager")
	dry = frappe.utils.cint(dry_run)
	egypt = frappe.db.get_value("Country", {"sol_id": "1"}, "name")
	rows = frappe.db.sql("""select name, country, state, city, area, location_hints from `tabSunday School Student`""", as_dict=True)
	done, unmatched, counts = {}, {}, {"students": 0, "changed": 0, "kept_in_landmark": 0}
	for r in rows:
		counts["students"] += 1
		new = {}
		country = r.country
		if country and not frappe.db.get_value("Country", country, "sol_id"):
			country = egypt if ar(country) in (ar("Egypt"), ar("مصر")) or (r.state and egypt) else None
		if not country and (r.state or r.city or r.area):
			country = egypt
		new["country"] = country
		state = _row("Governorate", r.state, {"country": country}, done) if r.state else None
		new["state"] = state
		city = _row("City", r.city, {"state": state}, done) if r.city and state else None
		new["city"] = city
		area = _row("Area", r.area, {"city": city}, done) if r.area and city else None
		new["area"] = area
		lost = [v for k, v in (("state", r.state), ("city", r.city), ("area", r.area)) if v and not new[k]]
		if lost:
			counts["kept_in_landmark"] += 1
			for v in lost:
				unmatched[v] = unmatched.get(v, 0) + 1
			new["location_hints"] = " - ".join(x for x in [r.location_hints, *lost] if x)
		changed = {k: v for k, v in new.items() if (r.get(k) or None) != (v or None)}
		if changed:
			counts["changed"] += 1
			if not dry:
				frappe.db.set_value("Sunday School Student", r.name, changed, update_modified=False)
	if not dry:
		frappe.db.commit()
	return {**counts, "unmatched": unmatched}


def _row(doctype, text, above, done):
	"""The row of `doctype` named `text` under `above` (read from Sons of Light if its list isn't here yet), or None.
	A value that is already a row's name is kept."""
	if frappe.db.exists(doctype, text):
		return text
	title, up = LEVELS[doctype][:2]
	parent = above.get(up)
	if not parent:
		return None
	k = (doctype, parent)
	if k not in done:
		_children(doctype, parent)
		done[k] = {ar(t): n for n, t in frappe.get_all(doctype, {up: parent}, ["name", title], as_list=True)}
	return done[k].get(ar(text))
