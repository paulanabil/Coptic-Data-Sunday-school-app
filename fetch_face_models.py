"""Run once while the image is built (Containerfile): the two face models for face_attendance.py, from OpenCV Zoo
(YuNet detector: MIT; SFace recognizer: Apache-2.0), each checked against its known hash. The running containers are
read-only, so nothing is fetched at run time."""
import hashlib
import sys
import urllib.request

BASE = "https://github.com/opencv/opencv_zoo/raw/main/models/"
MODELS = (
	("yunet.onnx", "face_detection_yunet/face_detection_yunet_2023mar.onnx",
	 "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
	("sface.onnx", "face_recognition_sface/face_recognition_sface_2021dec.onnx",
	 "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
)

for name, path, sha in MODELS:
	data = urllib.request.urlopen(BASE + path, timeout=180).read()
	if hashlib.sha256(data).hexdigest() != sha:
		sys.exit(f"{name}: unexpected file, not saved")
	with open(f"{sys.argv[1]}/{name}", "wb") as f:
		f.write(data)
	print("saved", name, len(data))
