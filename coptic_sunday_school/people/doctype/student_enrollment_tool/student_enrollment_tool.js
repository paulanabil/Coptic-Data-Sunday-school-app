// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Like Education's Program Enrollment Tool: pick a class, get its students, move the ticked ones.
frappe.ui.form.on("Student Enrollment Tool", {
	setup(frm) {
		frm.set_query("from_class", () => ({ filters: { is_active: 1 } }));
		frm.set_query("to_class", () => ({ filters: { is_active: 1, name: ["!=", frm.doc.from_class || ""] } }));
	},

	refresh(frm) {
		frm.disable_save();
		frm.page.clear_primary_action();
		frm.add_custom_button(__("Get Students"), () => {
			if (!frm.doc.from_class) return frappe.msgprint(__("Pick the class first."));
			frm.call("get_students").then(() => frm.refresh());  // redraw, so "Move students" appears
		});
		if ((frm.doc.students || []).length) {
			frm.page.set_primary_action(__("Move students"), () => {
				const n = frm.doc.students.filter((r) => r.move).length;
				frappe.confirm(__("Move {0} students to {1}?", [n, frm.doc.to_class]), () =>
					frm.call("enroll_students").then(({ message }) => {
						frappe.show_alert({ message: __("{0} students moved", [message]), indicator: "green" });
						frm.refresh();
					})
				);
			});
		}
	},

	from_class(frm) {
		frm.clear_table("students");
		frm.refresh();
		if (!frm.doc.from_class) return;
		frappe
			.call("coptic_sunday_school.people.doctype.student_enrollment_tool.student_enrollment_tool.suggest_next_class", {
				from_class: frm.doc.from_class,
			})
			.then(({ message }) => message && frm.set_value("to_class", message));
	},
});
