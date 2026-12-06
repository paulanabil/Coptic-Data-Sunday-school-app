// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Take Attendance: pick church → service → class, then the class's attendance board (ss.Attendance in
// public/js/ss_ui.js, the same as the My class hub's Attendance tab): choose the meeting, tick who came, Save.
// Each Save writes the class's Sunday School Meeting for that date (take_attendance.py).
const TA = "coptic_sunday_school.attendance.page.take_attendance.take_attendance.";

frappe.pages["take-attendance"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Take Attendance"), single_column: true });
	new TakeAttendance(page);
};

class TakeAttendance {
	constructor(page) {
		this.page = page;
		this.places = { churches: [], services: [], classes: [] };
		this.make_fields();
		const $body = $(`<div class="ss-hub"></div>`).appendTo(page.body);
		this.board = new ss.Attendance({ parent: $body, klass: null });
		page.add_inner_button(__("My class"), () => frappe.set_route("my-class", this.fields.get_value("class") || ""));
		ss.call(TA + "get_places").then((message) => {
			this.places = message;
			this.fill("church", message.churches, () => this.on_church());
		});
	}

	make_fields() {
		const change = (fn) => () => fn();
		this.fields = new frappe.ui.FieldGroup({
			parent: this.page.body,
			fields: [
				{ fieldname: "church", fieldtype: "Select", label: __("Church"), change: change(() => this.on_church()) },
				{ fieldtype: "Column Break" },
				{ fieldname: "service", fieldtype: "Select", label: __("Service"), change: change(() => this.on_service()) },
				{ fieldtype: "Column Break" },
				{ fieldname: "class", fieldtype: "Select", label: __("Class"), change: change(() => this.on_class()) },
			],
		});
		this.fields.make();
	}

	// set a select's choices and value; its change handler runs even when the value stays the same
	choose(fieldname, options, value, then) {
		const f = this.fields.get_field(fieldname);
		f.df.options = options;
		f.refresh();
		if (this.fields.get_value(fieldname) === value) {
			f.set_input(value);
			return Promise.resolve(then());
		}
		return this.fields.set_value(fieldname, value);  // runs `then` through the field's change
	}

	// a level with one choice picks it; the next level follows
	fill(fieldname, options, then) {
		const all = [{ value: "", label: options.length ? __("Choose…") : __("None") }, ...options];
		this.choose(fieldname, all, options.length === 1 ? options[0].value : "", then);
	}

	on_church() {
		const church = this.fields.get_value("church");
		this.fill("service", this.places.services.filter((s) => s.church === church), () => this.on_service());
	}

	on_service() {
		const service = this.fields.get_value("service");
		this.fill("class", this.places.classes.filter((c) => c.service === service), () => this.on_class());
	}

	on_class() {
		const klass = this.fields.get_value("class") || null;
		if (klass !== this.board.klass) this.board.set_class(klass);
	}
}
