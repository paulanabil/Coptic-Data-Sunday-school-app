// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

const ATTENDANCE = ["Present", "Absent", "Excused", "Late"];

frappe.ui.form.on("Sunday School Meeting", {
	refresh(frm) {
		const o = frm.doc.__onload || {};
		const submitted = frm.doc.status === "Submitted";
		// only the class supervisor (or above) picks the lesson leader
		frm.set_df_property("lesson_leader", "read_only", frm.is_new() ? 0 : !o.can_assign_leader);
		const locked = !frm.is_new() && o.locked;  // the meeting is over: its attendance can't change
		for (const table of ["students", "servants"]) frm.set_df_property(table, "read_only", locked);

		if (!submitted && frm.doc.class) {
			frm.add_custom_button(__("Load students"), () => frm.call("load_class_students").then(() => frm.dirty()), __("Fill"));
			frm.add_custom_button(__("Load servants"), () => frm.call("load_class_servants").then(() => frm.dirty()), __("Fill"));
		}
		if (!submitted && !frm.is_new()) {
			frm.page.set_primary_action(__("Submit attendance"), () =>
				frappe.confirm(__("Submit this attendance? Points are awarded. It can still be changed until the meeting ends."), () =>
					(frm.is_dirty() ? frm.save() : Promise.resolve()).then(() => frm.call("submit_attendance")).then(() => frm.reload_doc())
				)
			);
		}
		if (locked) frm.dashboard.set_headline(__("This meeting is over: its attendance can't be changed."));
	},
	class(frm) {
		frm.refresh();
	},
});
