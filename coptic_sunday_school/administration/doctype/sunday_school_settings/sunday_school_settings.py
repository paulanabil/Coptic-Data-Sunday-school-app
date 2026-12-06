# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class SundaySchoolSettings(Document):
	def validate(self):
		# A saved bot token can load blank (stored without its "*****" stand-in), and Frappe deletes a blank Password
		# field's value on save: saving any other setting then lost the token (2026-11-12). Blank keeps it.
		from frappe.utils.password import get_decrypted_password

		if not self.get("telegram_bot_token") and get_decrypted_password(
				self.doctype, self.name, "telegram_bot_token", raise_exception=False):
			self.flags.ignore_save_passwords = ["telegram_bot_token"]

	def on_update(self):
		# a new bot token connects the bot to this site (telegram.py)
		if self.has_value_changed("telegram_bot_token") or self.has_value_changed("telegram_bot_username"):
			from coptic_sunday_school.telegram import connect

			try:
				connect()
			except Exception:
				# Telegram not answering: the token is still saved, and the site connects the bot within the hour
				# (telegram.keep_connected)
				frappe.log_error(title="Telegram bot not connected")
				frappe.msgprint(frappe._("Telegram didn't answer. The token is saved, and the bot will be connected "
					"automatically within an hour."), indicator="orange", alert=True)
