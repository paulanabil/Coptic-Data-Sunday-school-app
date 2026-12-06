// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Link menus: the line under each title says where it belongs (link_titles.py); its church is in bold.
// Frappe escapes that line, so the server names the church in `bold` and it is wrapped here.
if (frappe.ui?.form?.ControlLink && !frappe._ss_link_menus) {
	frappe._ss_link_menus = true;
	const proto = frappe.ui.form.ControlLink.prototype;
	const setup = proto.setup_awesomeplete; // sic: Frappe's spelling
	proto.setup_awesomeplete = function () {
		const out = setup.apply(this, arguments);
		const ac = this.awesomplete;
		const item = ac?.item;
		if (item) ac.item = function () {
			const el = item.apply(this, arguments);
			const d = $(el).data("item.autocomplete") || {};
			const small = el.querySelector(".small");
			if (d.bold && small) {
				const text = small.textContent;
				const at = text.lastIndexOf(d.bold);
				if (at >= 0) {
					const esc = frappe.utils.escape_html;
					small.innerHTML = esc(text.slice(0, at)) + `<b>${esc(d.bold)}</b>` + esc(text.slice(at + d.bold.length));
				}
			}
			return el;
		};
		return out;
	};
}
