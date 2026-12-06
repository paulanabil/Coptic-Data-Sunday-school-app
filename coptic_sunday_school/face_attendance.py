"""Attendance from a photo (asked for on 2026-12-05): the servant takes or picks a photo of the class, the server finds
the faces and suggests which student each one is; the servant confirms, then Save writes the attendance as always.

- Only for classes with "Face attendance" ticked (Sunday School Class), only for students, only during the meeting.
- The photo is never stored: it is read from the request into memory, the faces are cut out and turned into 128
  numbers each (an embedding), and the photo is dropped. The browser gets a small crop of each face to review.
- Embeddings wait in the cache (two hours) until Save; only then do the confirmed ones become "Student Face Sample"
  rows, kept to the latest SAMPLES_PER_STUDENT per student. Nothing a browser sends is ever stored as an embedding.
- A face is only compared with the students in that class now, so a few dozen candidates, not the whole church.
- The service worker (ss_sw.js) keeps every call whose method name starts with get/find/search/load/run/list: the
  calls here (recognize, forget) must never be named that way, or a photo would be kept on the phone.
- Models (OpenCV Zoo: YuNet detector, MIT; SFace recognizer, Apache-2.0) are baked into the image (Containerfile)."""

import base64
import binascii
import os
import secrets

import frappe
from frappe import _
from frappe.utils import nowdate

from coptic_sunday_school import features
from coptic_sunday_school.permissions import check_capability

SAMPLES_PER_STUDENT = 20
CACHE_SECONDS = 2 * 60 * 60
MAX_PHOTO_BYTES = 12 * 1024 * 1024
LOCK_FILE = "/tmp/ss_face.lock"

# SFace's cosine scores: the OpenCV documentation says 0.363 and above is the same person. These are stricter on
# purpose for the pre-ticked group, and are the numbers to tune once real class photos have been through it.
CONFIDENT = 0.46  # best student at least this ...
MARGIN = 0.08  # ... and this far ahead of the next student
UNSURE = 0.28  # below this a face is just "unknown"
SUGGESTIONS = 3
NEAR_DUPLICATE = 0.85  # a new sample this close to one the student already has adds nothing

MODEL_DIR = os.environ.get("FACE_MODEL_DIR", "/home/frappe/models")


# --------------------------------------------------------------------------------------------------------------
# matching: pure numpy, so it is tested with made-up vectors

def _unit(a):
	import numpy as np
	a = np.asarray(a, dtype="float32")
	n = np.linalg.norm(a, axis=-1, keepdims=True)
	return a / np.where(n == 0, 1, n)


def match_faces(embeddings, samples):
	"""Who each face probably is. `embeddings`: one vector per face; `samples`: {student: [vectors]}.
	Returns one dict per face: {"state": "confident" | "unsure" | "unknown", "suggestions": [(student, score)…]}.
	A student's score is his best sample. A student is "confident" for one face only: if two faces both pick him, the
	closer one keeps him and the other falls back to unsure."""
	import numpy as np
	faces = _unit(embeddings) if len(embeddings) else np.zeros((0, 128), dtype="float32")
	students = [s for s, v in samples.items() if len(v)]
	scores = np.zeros((len(faces), len(students)), dtype="float32")
	for j, s in enumerate(students):
		scores[:, j] = (faces @ _unit(samples[s]).T).max(axis=1)
	out = []
	for i in range(len(faces)):
		order = np.argsort(-scores[i])
		ranked = [(students[j], float(scores[i, j])) for j in order if scores[i, j] >= UNSURE][:SUGGESTIONS]
		out.append({"state": "unknown" if not ranked else "unsure", "suggestions": ranked})
	# confident: far enough ahead of the runner-up; one face per student, the best score wins
	claims = []
	for i, r in enumerate(out):
		s = r["suggestions"]
		if s and s[0][1] >= CONFIDENT and (len(s) < 2 or s[0][1] - s[1][1] >= MARGIN):
			claims.append((s[0][1], i, s[0][0]))
	taken = set()
	for score, i, student in sorted(claims, reverse=True):
		if student not in taken:
			taken.add(student)
			out[i]["state"] = "confident"
	return out


# --------------------------------------------------------------------------------------------------------------
# the models run in their own process (face_worker.py), one photo at a time on this machine

def find_faces(data):
	"""A photo's bytes → [(embedding, jpeg crop)], left to right. Raises a plain error for a photo that can't be read."""
	import fcntl
	import json
	import subprocess
	import sys

	import numpy as np
	with open(LOCK_FILE, "w") as lock:
		fcntl.flock(lock, fcntl.LOCK_EX)  # a second photo waits: two at once would take twice the memory
		try:
			run = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "face_worker.py")], input=data,
								 capture_output=True, timeout=90, env={**os.environ, "FACE_MODEL_DIR": MODEL_DIR})
		except subprocess.TimeoutExpired:
			frappe.throw(_("The photo took too long to read. Try a smaller photo."))
	if run.returncode == 2:
		frappe.throw(_("This photo can't be read. Choose a JPEG or PNG photo."))
	if run.returncode:
		frappe.log_error("face_worker failed", run.stderr.decode("utf-8", "replace")[-2000:])
		frappe.throw(_("Faces can't be read right now. Try again in a moment."))
	return [(np.frombuffer(base64.b64decode(f["emb"]), dtype="float32"), base64.b64decode(f["crop"]))
			for f in json.loads(run.stdout)]


# --------------------------------------------------------------------------------------------------------------
# samples

def _encode(emb):
	import numpy as np
	return base64.b64encode(np.asarray(emb, dtype="float32").tobytes()).decode()


def _decode(text):
	import numpy as np
	return np.frombuffer(base64.b64decode(text), dtype="float32")


def _samples(students):
	"""{student: [embeddings]} for the given students."""
	out = {}
	for r in frappe.get_all("Student Face Sample", {"student": ["in", list(students) or [""]]}, ["student", "embedding"],
							ignore_permissions=True, limit=0):
		out.setdefault(r.student, []).append(_decode(r.embedding))
	return out


def _cache_key(token):
	return f"ss_face:{frappe.session.user}:{token}"


def check_enabled(klass):
	check_capability("record_attendance", class_name=klass)
	if not enabled(klass):
		frappe.throw(_("Attendance from a photo isn't turned on for this class."))


def enabled(klass):
	"""Class and service settings → Attendance → "Attendance from a photo" (features.py)."""
	return bool(klass and features.on(klass, "face_attendance"))


# --------------------------------------------------------------------------------------------------------------
# the calls

@frappe.whitelist(methods=["POST"])
def recognize(klass, date, start_time=None, photo=None):
	"""A photo (base64 JPEG/PNG) of the class → its faces, each with the students it may be. Nothing is stored but the
	embeddings, in the cache until Save."""
	from coptic_sunday_school.attendance.page.take_attendance import take_attendance as ta
	check_enabled(klass)
	ta.check_meeting_time(klass, date, start_time)
	try:
		data = base64.b64decode((photo or "").split(",")[-1], validate=False)
	except (binascii.Error, ValueError):
		data = b""
	if not data:
		frappe.throw(_("No photo was sent."))
	if len(data) > MAX_PHOTO_BYTES:
		frappe.throw(_("This photo is too large."))
	faces = find_faces(data)
	del data

	roster = ta._roster("Students", klass)
	names = {r.name: r.full_name for r in frappe.get_all("Sunday School Student", {"name": ["in", list(roster) or [""]]},
														  ["name", "full_name"], ignore_permissions=True)}
	matches = match_faces([f[0] for f in faces], _samples(roster))
	token = secrets.token_hex(8)
	frappe.cache.set_value(_cache_key(token), {"klass": klass, "embeddings": [_encode(f[0]) for f in faces]},
						   expires_in_sec=CACHE_SECONDS)
	frappe.logger("face_attendance").info("class %s: %s faces, %s", klass, len(faces),
										  [(m["state"], round(m["suggestions"][0][1], 2) if m["suggestions"] else None) for m in matches])
	return {"token": token, "faces": [
		{"id": i, "crop": base64.b64encode(f[1]).decode(), "state": m["state"],
		 "suggestions": [{"student": s, "name": names.get(s), "score": round(sc, 2)} for s, sc in m["suggestions"]]}
		for i, (f, m) in enumerate(zip(faces, matches))]}


def commit(klass, photos):
	"""Called by take_attendance.save after the attendance is written. `photos`: [{token, assign: {face id: student}}]
	from the review. Each confirmed face becomes a sample of that student (unless he already has one just like it)."""
	from coptic_sunday_school.attendance.page.take_attendance import take_attendance as ta
	if not photos or not enabled(klass):
		return
	roster = ta._roster("Students", klass)
	have = _samples({s for p in photos for s in (p.get("assign") or {}).values() if s in roster})
	for p in photos:
		cached = frappe.cache.get_value(_cache_key(p.get("token") or ""))
		if not cached or cached["klass"] != klass:
			continue  # expired, or another class's photo
		for face_id, student in (p.get("assign") or {}).items():
			if student not in roster:
				continue
			try:
				emb = _decode(cached["embeddings"][int(face_id)])
			except (IndexError, ValueError, KeyError):
				continue
			mine = have.setdefault(student, [])
			if mine and float(max((_unit(emb) @ _unit(mine).T).flatten())) >= NEAR_DUPLICATE:
				continue
			frappe.get_doc({"doctype": "Student Face Sample", "student": student, "klass": klass,
							"recorded_on": nowdate(), "embedding": _encode(emb)}).insert(ignore_permissions=True)
			mine.append(emb)
		frappe.cache.delete_value(_cache_key(p.get("token") or ""))
	for student in {s for p in photos for s in (p.get("assign") or {}).values()}:
		_trim(student)


def _trim(student):
	"""Keep only his newest SAMPLES_PER_STUDENT samples."""
	rows = frappe.get_all("Student Face Sample", {"student": student}, "name", order_by="creation desc", limit=0,
						  ignore_permissions=True)
	for r in rows[SAMPLES_PER_STUDENT:]:
		frappe.delete_doc("Student Face Sample", r.name, ignore_permissions=True, force=True)


@frappe.whitelist(methods=["POST"])
def forget(klass, student):
	"""A student's face samples all go (a wrong sample keeps causing wrong matches; he can be learned again)."""
	from coptic_sunday_school.attendance.page.take_attendance import take_attendance as ta
	check_enabled(klass)
	if student not in ta._roster("Students", klass):
		frappe.throw(_("This student isn't in the class."), frappe.PermissionError)
	frappe.db.delete("Student Face Sample", {"student": student})
	return True
