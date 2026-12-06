"""Arabic normalisation (confirmed 2026-10-21). Applied to every text field of the app on save,
to existing data by patch, and to search input — so "أحمد" and "احمد" are the same everywhere.

	أ إ آ ٱ → ا
	ة → ه
	ي → ى        only at the end of a word (مينا stays مينا; مجدي → مجدى)
	tashkeel (ً ٌ ٍ َ ُ ِ ّ ْ …, superscript alef) removed
	tatweel ـ removed
	٠-٩ / ۰-۹ → 0-9
"""

import re

import frappe

_ALEF = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ـ": None})
_DIGITS = str.maketrans({**{chr(0x0660 + i): str(i) for i in range(10)}, **{chr(0x06F0 + i): str(i) for i in range(10)}})
_TASHKEEL = re.compile("[ً-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")
_FINAL_YEH = re.compile("ي(?![ؠ-يٮ-ۓۺ-ۿ])")  # ي not followed by another Arabic letter

TEXT_FIELDTYPES = {"Data", "Small Text", "Text", "Long Text", "Text Editor", "Markdown Editor", "HTML Editor", "Autocomplete"}
SKIP_DATA_OPTIONS = {"Email", "URL", "Name"}  # Phone keeps its digit conversion


def normalize(text):
	if not text or not isinstance(text, str):
		return text
	text = _TASHKEEL.sub("", text)  # first, so a vowel mark doesn't hide a final ي
	text = text.translate(_ALEF).translate(_DIGITS)
	return _FINAL_YEH.sub("ى", text)


def _text_fields(meta):
	for df in meta.fields:
		if df.fieldtype in TEXT_FIELDTYPES and not (df.fieldtype == "Data" and df.options in SKIP_DATA_OPTIONS):
			yield df.fieldname


def normalize_doc(doc, method=None):
	"""doc_events '*' before_validate: our modules only (plus their child rows)."""
	from coptic_sunday_school.audit import MODULES

	if getattr(doc.meta, "module", None) not in MODULES:
		return
	_normalize_fields(doc)
	for df in doc.meta.get_table_fields():
		for row in doc.get(df.fieldname) or []:
			_normalize_fields(row)


def _normalize_fields(doc):
	for fn in _text_fields(doc.meta):
		value = doc.get(fn)
		if isinstance(value, str):
			new = normalize(value)
			if new != value:
				doc.set(fn, new)


# ---- search input (Desk link fields / search box); wraps Frappe's own functions ----

@frappe.whitelist()
def search_link(*args, **kwargs):
	from frappe.desk.search import search_link as original

	from coptic_sunday_school.link_titles import describe

	args, kwargs = _normalize_txt(args, kwargs)
	doctype = kwargs.get("doctype") or args[0]
	# under each title: where it belongs, by name, instead of its code
	return describe(doctype, _fuzzy(original, args, kwargs, lambda r: r.get("value")))


@frappe.whitelist()
def search_widget(*args, **kwargs):
	from frappe.desk.search import search_widget as original

	args, kwargs = _normalize_txt(args, kwargs)
	return _fuzzy(original, args, kwargs, lambda r: r.get("name") if isinstance(r, dict) else r[0])


def _fuzzy(original, args, kwargs, name_of):
	"""Our doctypes are searched forgivingly (fuzzy.py): the matching names become a filter, the text is dropped,
	and Frappe's own search applies the filters and permissions; the results come back best match first."""
	from coptic_sunday_school import fuzzy

	names = ["doctype", "txt", "query", "filters" if original.__name__ == "search_link" else "searchfield"]
	call = dict(zip(names, args))
	call.update(kwargs)
	if call.get("query") or not call.get("txt") or not fuzzy.is_ours(call["doctype"]):
		return original(*args, **kwargs)
	found = fuzzy.names(call["doctype"], call["txt"])
	if not found:
		return []
	page = int(call.get("page_length") or 10)
	filters = call.get("filters") or {}
	if isinstance(filters, str):
		filters = frappe.parse_json(filters) or {}
	if isinstance(filters, dict):
		filters = {**filters, "name": ["in", found]}
	else:
		filters = [*filters, [call["doctype"], "name", "in", found]]
	rest = {k: v for k, v in call.items() if k not in ("doctype", "txt", "filters", "page_length", "query", "start")}
	results = original(call["doctype"], "", filters=filters, page_length=len(found), **rest)
	rank = {n: i for i, n in enumerate(found)}
	return sorted(results, key=lambda r: rank.get(name_of(r), len(rank)))[:page]


def _normalize_txt(args, kwargs):
	kwargs.pop("cmd", None)
	if "txt" in kwargs:
		kwargs["txt"] = normalize(kwargs["txt"])
	elif len(args) > 1:
		args = (args[0], normalize(args[1]), *args[2:])
	return args, kwargs
