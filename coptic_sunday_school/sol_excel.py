"""One-off: fill person fields the Sons of Light Excel export has and the API import did not.
Only EMPTY fields are filled (never overwrites); written with db.set_value so no login/User hooks fire."""
import json
import re

import frappe

COUNTRY = {"جمهورية مصر العربية": "Egypt"}
TITLES = {"Mr", "Mrs", "الاب", "القمص", "القس", "الاسقف"}


def _n(s):
	s = re.sub(r"[\u064b-\u0652\u0640]", "", s or "")
	s = s.translate(str.maketrans("أإآٱىةؤئ", "اااايهوي"))
	return re.sub(r"\s+", " ", s.strip())


def apply(path="/tmp/excel_extras.json", dry_run=True):
	data = json.load(open(path))
	res = {}
	for dt, entries in data.items():
		meta = frappe.get_meta(dt)
		by_key, by_name = {}, {}
		for r in frappe.get_all(dt, fields=["name", "full_name", "date_of_birth"], limit=0):
			by_key[(_n(r.full_name), str(r.date_of_birth or ""))] = r.name
			by_name.setdefault(_n(r.full_name), []).append(r.name)
		c = {"entries": len(entries), "matched": 0, "unmatched": 0, "fields_filled": 0, "records_touched": 0}
		unmatched = []
		for e in entries:
			name = by_key.get((_n(e["name"]), e["dob"]))
			if not name and len(by_name.get(_n(e["name"]), [])) == 1:
				name = by_name[_n(e["name"])][0]
			if not name:
				c["unmatched"] += 1
				if len(unmatched) < 10:
					unmatched.append(e["name"])
				continue
			c["matched"] += 1
			cur = frappe.db.get_value(dt, name, list(e["vals"]), as_dict=True) or {}
			upd = {}
			for fn, v in e["vals"].items():
				if not meta.has_field(fn) or cur.get(fn):
					continue
				if fn == "country":
					v = COUNTRY.get(v, v)
					if not frappe.db.exists("Country", v):
						continue
				if fn == "title" and v not in TITLES:
					continue
				upd[fn] = v
			if upd:
				c["records_touched"] += 1
				c["fields_filled"] += len(upd)
				if not dry_run:
					frappe.db.set_value(dt, name, upd, update_modified=False)
		c["unmatched_sample"] = unmatched
		res[dt] = c
	if not dry_run:
		frappe.db.commit()
	return res
