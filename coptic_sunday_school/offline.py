"""The site offline (asked for on 2026-11-03): a service worker (public/js/ss_sw.js) keeps a copy of every page and
every answer it reads, and shows them when there is no network; a change made offline is not sent but asks for the
network. It serves the site in browsers and in the phone app, which shows the site (lib/khidma/site_view.dart).

A service worker must come from the site's root to look after all of it, and Frappe serves no .js from www/: this
renderer (hooks.page_renderer) answers /sw.js from the app's file."""

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response


class ServiceWorker(BaseRenderer):
	def can_render(self):
		return self.path == "sw.js"

	def render(self):
		with open(frappe.get_app_path("coptic_sunday_school", "public", "js", "ss_sw.js"), encoding="utf-8") as f:
			script = f.read()
		response = Response(script, mimetype="application/javascript")
		response.headers["Cache-Control"] = "no-cache"  # a new version is picked up on the next visit
		response.headers["Service-Worker-Allowed"] = "/"
		return response
