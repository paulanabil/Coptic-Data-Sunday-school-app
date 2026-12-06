// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.ui.form.on("Class Points", {
	refresh(frm) {
		if (frm.is_new()) return;
		// a fixed ledger row, like a student's points entry
		frm.disable_save();
		frm.set_read_only();
		if (!frm.doc.reversed_by && !frm.doc.reverses) {
			frm.add_custom_button(__("Reverse"), () =>
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
					({ reason }) => frm.call("reverse", { reason }).then(() => frm.reload_doc()),
					__("Take these points back from the class?"),
					__("Reverse")
				)
			);
		}
	},
});
