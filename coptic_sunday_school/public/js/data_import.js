// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// A student sheet often holds students already here (the same list imported again). Before the import starts,
// they are listed with what the sheet would change on each; the ticked ones are updated, all of them are skipped
// (Frappe's Skipped Rows), and the import adds only the new students (data_import.existing_students).
const DI = "coptic_sunday_school.data_import.";

frappe.ui.form.on("Data Import", {
	// Frappe's own begin_import (the first handler) runs once the existing students are settled
	begin_import(frm) {
		const begin = frappe.ui.form.handlers["Data Import"].begin_import[0];
		if (frm.doc.reference_doctype !== "Sunday School Student" || frm.doc.import_type !== "Insert New Records") {
			return begin(frm);
		}
		frappe
			.call({ method: DI + "existing_students", args: { data_import: frm.doc.name }, freeze: true,
				freeze_message: __("Looking for students already here…") })
			.then(({ message: list }) => (list && list.length ? review_existing(frm, list, begin) : begin(frm)));
	},
});

function review_existing(frm, list, begin) {
	const esc = frappe.utils.escape_html;
	const link = (e) => `<a href="/desk/sunday-school-student/${encodeURIComponent(e.student)}" target="_blank"
		rel="noopener">${esc(e.full_name)}</a> <span class="text-muted small">${esc(e.student)}</span>`;
	const changed = list.filter((e) => e.changes.length);
	const same = list.length - changed.length;
	const rows = changed.map((e) => `<tr>
		<td style="width:1%">${e.can_update ? `<input type="checkbox" class="ss-approve" data-rows="${esc(JSON.stringify(e.rows))}">` : ""}</td>
		<td style="white-space:nowrap">${link(e)}<div class="text-muted small">${__("Row {0}", [e.rows.join(", ")])}${
			e.sheet_name !== e.full_name ? ` · ${esc(e.sheet_name)}` : ""}</div></td>
		<td>${e.changes.map((c) => `<div><b>${esc(c.label)}</b>: <span class="text-muted">${esc(c.old) || __("(empty)")}</span>
			→ <bdi>${esc(c.new)}</bdi></div>`).join("")}${e.can_update ? "" : `<div class="text-muted small">${__("You can't edit this student.")}</div>`}</td>
	</tr>`).join("");
	const d = new frappe.ui.Dialog({
		title: __("{0} students in this sheet are already here", [list.length]),
		size: "extra-large",
		fields: [{ fieldname: "list", fieldtype: "HTML" }],
		primary_action_label: __("Update ticked and import the rest"),
		primary_action() {
			const approved = d.$wrapper.find(".ss-approve:checked").map((_, el) => $(el).data("rows")).get().flat();
			d.hide();
			frappe
				.call({ method: DI + "apply_existing_students", args: { data_import: frm.doc.name, approved },
					freeze: true, freeze_message: __("Updating students…") })
				.then(({ message: r }) => {
					if (r.failed.length) {
						frappe.msgprint({ title: __("Not updated"), indicator: "orange",
							message: r.failed.map((f) => `<p><b>${esc(f.student)}</b>: ${esc(f.error)}</p>`).join("") });
					}
					frappe.show_alert({ message: __("{0} students updated; {1} rows skipped", [r.updated.length, r.skipped]),
						indicator: "green" });
					frm.reload_doc().then(() => begin(frm));
				});
		},
		secondary_action_label: __("Cancel"),
		secondary_action: () => d.hide(),
	});
	d.fields_dict.list.$wrapper.html(`
		<p>${__("These rows are not imported again. Tick the students whose profile should take the sheet's values; the others stay as they are.")}</p>
		${same ? `<p class="text-muted">${__("{0} of them match their profile already: nothing to change.", [same])}</p>` : ""}
		${changed.length ? `<label style="margin-bottom:8px"><input type="checkbox" class="ss-approve-all"> ${__("Tick all")}</label>
		<div style="max-height:60vh;overflow:auto"><table class="table table-bordered table-sm">
			<thead><tr><th></th><th>${__("Student")}</th><th>${__("Changes from the sheet")}</th></tr></thead>
			<tbody>${rows}</tbody></table></div>` : ""}`);
	d.$wrapper.find(".ss-approve-all").on("change", (e) => d.$wrapper.find(".ss-approve").prop("checked", e.currentTarget.checked));
	d.show();
}
