// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.ui.form.on("Sons Of Light Sync Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Test Connection"), () => {
			frm.call("test_connection").then(({ message }) => {
				frappe.msgprint({ message: message, title: __("Test Connection"), indicator: "green" });
				frm.reload_doc();
			});
		});
		frm.add_custom_button(__("Preview Sync"), () => {
			frm.call("preview_sync").then(({ message }) => {
				frappe.msgprint({ message: `<pre>${frappe.utils.escape_html(message)}</pre>`, title: __("Preview Sync"), indicator: "green" });
				frm.reload_doc();
			});
		});
	},
});
