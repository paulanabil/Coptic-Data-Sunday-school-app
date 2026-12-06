// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.ui.form.on("Lesson Leader Rotation", {
	refresh(frm) {
		const wrapper = frm.fields_dict.upcoming_html.$wrapper;
		if (frm.is_new()) return wrapper.empty();
		frm.call("upcoming").then(({ message }) => {
			const list = message.map((r, i) => `<li>${i ? "" : "<b>"}${frappe.utils.escape_html(r.servant_name || r.servant)}${i ? "" : "</b>"}</li>`).join("");
			wrapper.html(
				(list ? `<ol>${list}</ol>` : `<p class="text-muted">${__("Add the servants in the order they take turns.")}</p>`)
			);
		});
	},
});
