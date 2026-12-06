# Sunday School app image = pinned Frappe base + coptic_sunday_school. Build it with docker build -f Containerfile .
ARG BASE=frappe/erpnext:v16
FROM ${BASE}

USER frappe
WORKDIR /home/frappe/frappe-bench
COPY --chown=frappe:0 . apps/coptic_sunday_school
# last step: the app's static css/js at /assets/coptic_sunday_school (sites/assets links to assets/; the running
# containers are read-only, so the link is made here). Frappe's build version is assets.json's mtime: touched on
# every build so browsers drop their cached ?ver= scripts and desk page scripts after a deploy.
# HTTP/2 for Apple's notification service (push.py): httpx with h2, kept to the versions Frappe allows
RUN env/bin/python -m pip install --no-cache-dir "h2>=4.1,<5" "httpx>=0.27,<0.29"
# attendance from a photo (face_attendance.py): OpenCV (CPU only) and its two small face models, checked by hash;
# the running containers are read-only, so the models are fetched here, not at run time
RUN env/bin/python -m pip install --no-cache-dir "opencv-python-headless==5.1.0.95" \
	&& mkdir -p /home/frappe/models \
	&& env/bin/python apps/coptic_sunday_school/fetch_face_models.py /home/frappe/models
RUN env/bin/python -m pip install --no-cache-dir --no-deps -e apps/coptic_sunday_school \
	&& find apps/coptic_sunday_school -name "__pycache__" -prune -exec rm -rf {} + \
	&& chmod -R g=u apps/coptic_sunday_school \
	&& ln -sfn /home/frappe/frappe-bench/apps/coptic_sunday_school/coptic_sunday_school/public assets/coptic_sunday_school \
	&& touch assets/assets.json assets/assets-rtl.json
