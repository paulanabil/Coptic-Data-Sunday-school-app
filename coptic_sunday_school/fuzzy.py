"""Forgiving search (asked for on 2026-10-26): every word typed has to match a word of the record, but loosely.

	"بلا بيل يواقي"  → بولا نبيل صبرى يواقيم   (letters left out, a word's start or middle)
	"نبل صبرى واقيم" → بولا نبيل صبرى يواقيم
	"بولص"           → بولس                     (one letter wrong)

A word matches when it is the record's word, its start, inside it, its letters in order with a few left out,
or one or two letters off. Both sides are Arabic-normalised first (arabic.normalize), so أ/ا, ة/ه, final ى/ي
and Arabic digits never matter.

Fast enough to run on every key press: each doctype's words are kept in memory per worker and rebuilt only when
the doctype's row count or latest change moves (one cheap query per search). Results are names; the caller
still reads them through frappe.get_list, so permissions apply as usual."""

import re

import frappe

from coptic_sunday_school.arabic import normalize

_WORD = re.compile(r"[^\w@.+]+", re.UNICODE)
_INDEX = {}  # (site, doctype) → (stamp, [(name, words, text)])
LIMIT = 200


def words(text):
	return [w for w in _WORD.split(normalize(str(text or "")).casefold()) if w]


def _subsequence(q, t):
	it = iter(t)
	return all(c in it for c in q)


def _distance(a, b, cap):
	"""Edit distance, given up once it is over `cap`."""
	if abs(len(a) - len(b)) > cap:
		return cap + 1
	prev = list(range(len(b) + 1))
	for i, ca in enumerate(a, 1):
		cur = [i] + [0] * len(b)
		for j, cb in enumerate(b, 1):
			cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
		if min(cur) > cap:
			return cap + 1
		prev = cur
	return prev[-1]


def word_score(q, t):
	if q == t:
		return 1.0
	if t.startswith(q):
		return 0.9
	if q in t:
		return 0.8 if len(q) > 1 else 0
	if len(q) < 2:
		return 0
	if len(q) >= 0.6 * len(t) and q[0] in t[:2] and _subsequence(q, t):
		return 0.65
	if len(q) >= 3:
		cap = 1 if len(q) <= 4 else 2
		if _distance(q, t, cap) <= cap or (len(t) > len(q) and _distance(q, t[:len(q)], 1) <= 1):
			return 0.5
	return 0


def score(query_words, record_words, text=""):
	"""How well a record matches (0: not at all). Every typed word must match one of its words; a run of digits
	may match inside any field (a mobile number)."""
	total = 0.0
	for q in query_words:
		best = max((word_score(q, t) for t in record_words), default=0)
		if not best and q.isdigit() and len(q) >= 3 and q in text:
			best = 0.8
		if not best:
			return 0
		total += best
	return total / len(query_words)


def _fields(doctype):
	meta = frappe.get_meta(doctype)
	fields = ["name"]
	for f in [meta.title_field, *(meta.search_fields or "").split(",")]:
		f = (f or "").strip()
		if f and f not in fields and meta.has_field(f):
			fields.append(f)
	return fields


def _index(doctype):
	key = (frappe.local.site, doctype)
	stamp = frappe.db.sql(f"select count(*), max(modified) from `tab{doctype}`")[0]
	cached = _INDEX.get(key)
	if cached and cached[0] == stamp:
		return cached[1]
	rows = []
	for row in frappe.get_all(doctype, fields=_fields(doctype), limit_page_length=0, as_list=True,
							  ignore_permissions=True):
		text = " ".join(normalize(str(v)).casefold() for v in row if v)
		rows.append((row[0], words(text), text))
	_INDEX[key] = (stamp, rows)
	return rows


def names(doctype, txt, limit=LIMIT):
	"""The best-matching names of `doctype` for `txt`, best first (None when `txt` has no words: no filter)."""
	query = words(txt)
	if not query:
		return None
	found = []
	for name, ws, text in _index(doctype):
		s = score(query, ws, text)
		if s:
			found.append((s, name))
	found.sort(key=lambda x: -x[0])
	return [n for _s, n in (found[:limit] if limit else found)]


def is_ours(doctype):
	from coptic_sunday_school.audit import MODULES

	try:
		meta = frappe.get_meta(doctype)
	except frappe.DoesNotExistError:
		return False
	return meta.module in MODULES and not meta.istable and not meta.issingle


@frappe.whitelist()
def search(doctype, txt, limit=LIMIT):
	"""For the desk's list views (public/js/ss_ui.js): the names matching `txt` that the user may read; None for
	other apps' doctypes, which keep Frappe's own search."""
	if not is_ours(doctype):
		return None
	found = names(doctype, txt, int(limit))
	if found is None:
		return None
	readable = set(frappe.get_list(doctype, {"name": ["in", found or [""]]}, pluck="name", limit=0))
	return [n for n in found if n in readable]


def order(rows, found, key="name"):
	"""`rows` (dicts) in `found`'s order."""
	rank = {n: i for i, n in enumerate(found)}
	return sorted(rows, key=lambda r: rank.get(r[key] if isinstance(r, dict) else r[0], len(rank)))
