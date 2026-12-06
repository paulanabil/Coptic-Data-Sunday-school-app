"""The face models, run in their own short-lived process (face_attendance.py starts it for each photo).

OpenCV and the models take about 400 MB while loaded and up to 600 MB on a big photo; inside the web workers that would
be paid three times and kept forever. Here it is paid once, for a second or two, and given back. Nothing frappe-related
is imported, so it starts quickly: the photo comes in on stdin and the answer (a JSON list of the faces' numbers and
small crops) goes out on stdout. The photo is never written anywhere."""

import base64
import io
import json
import os
import sys

MODEL_DIR = os.environ.get("FACE_MODEL_DIR", "/home/frappe/models")
MAX_SIDE = 2560  # longest side of the photo that is looked at
DETECT_SIDE = 1280  # the detector's input: longest side
MAX_FACES = 80
CROP = 96  # the face crops sent back for review, in pixels
_models = {}


def load_models():
	if not _models:
		import cv2
		cv2.setNumThreads(2)  # the server is shared: never take all the cores
		_models["cv2"] = cv2
		_models["detector"] = cv2.FaceDetectorYN.create(os.path.join(MODEL_DIR, "yunet.onnx"), "", (320, 320), 0.7, 0.3, 500)
		_models["recognizer"] = cv2.FaceRecognizerSF.create(os.path.join(MODEL_DIR, "sface.onnx"), "")
	return _models


def read_photo(data):
	"""JPEG/PNG bytes → BGR array, turned upright by its EXIF tag, longest side at most MAX_SIDE. ValueError if unreadable."""
	import numpy as np
	from PIL import Image, ImageOps
	try:
		img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
	except Exception as e:
		raise ValueError("unreadable photo") from e
	if max(img.size) > MAX_SIDE:
		img.thumbnail((MAX_SIDE, MAX_SIDE))
	return np.asarray(img)[:, :, ::-1].copy()


def _detect(bgr):
	"""Face rows (x, y, w, h, 5 landmarks, score) in the photo's own pixels. The detector works on a copy no larger than
	DETECT_SIDE (a big input takes a lot of memory) and at three sizes, because it misses faces that are very large or
	very small for its input; the same face found twice is kept once."""
	import numpy as np
	m = load_models()
	cv2 = m["cv2"]
	h, w = bgr.shape[:2]
	base = min(1.0, DETECT_SIDE / max(h, w))
	rows = []
	for factor in (1.0, 0.5, 0.25):
		k = base * factor
		if max(h, w) * k < 160:
			continue
		small = cv2.resize(bgr, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else bgr
		m["detector"].setInputSize((small.shape[1], small.shape[0]))
		_, found = m["detector"].detect(small)
		for f in (found if found is not None else []):
			f = np.array(f, dtype="float32")
			f[:14] /= k
			rows.append(f)
	rows.sort(key=lambda f: -f[14])
	kept = []
	for f in rows:  # best score first; drop a box that mostly covers one already kept
		if all(_overlap(f, g) < 0.4 for g in kept):
			kept.append(f)
	return kept


def _overlap(a, b):
	ix = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
	iy = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
	inter = ix * iy
	return inter / (a[2] * a[3] + b[2] * b[3] - inter or 1)


def find_faces(bgr):
	"""[(box, embedding, jpeg crop)] for every face found, left to right."""
	m = load_models()
	cv2 = m["cv2"]
	h, w = bgr.shape[:2]
	found = sorted(_detect(bgr)[:MAX_FACES], key=lambda f: f[0])
	out = []
	for f in found:
		emb = m["recognizer"].feature(m["recognizer"].alignCrop(bgr, f)).flatten()
		x, y, bw, bh = (int(v) for v in f[:4])
		pad = int(max(bw, bh) * 0.25)
		x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(w, x + bw + pad), min(h, y + bh + pad)
		if x1 <= x0 or y1 <= y0:
			continue
		crop = cv2.resize(bgr[y0:y1, x0:x1], (CROP, CROP), interpolation=cv2.INTER_AREA)
		ok, jpg = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
		out.append(((x, y, bw, bh), emb, jpg.tobytes() if ok else b""))
	return out




def main():
	try:
		faces = find_faces(read_photo(sys.stdin.buffer.read()))
	except ValueError:
		sys.exit(2)
	json.dump([{"emb": base64.b64encode(e.astype("float32").tobytes()).decode(), "crop": base64.b64encode(c).decode()}
			   for _box, e, c in faces], sys.stdout)


if __name__ == "__main__":
	main()
