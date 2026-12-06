// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// The app's easy screens, shared by every form tab and page (the My class hub, Take Attendance, the class's
// Lesson leaders tab…): record links, photos, chips, photo cards, rows, bottom sheets, and the two big pieces
// (attendance board, lesson leaders table). Each screen keeps its edits locally and saves through one
// whitelisted method that writes the real records. Styles: public/css/ss_ui.css.
(() => {
	if (window.ss) return;
	const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));

	// Frappe keeps moment in English for the whole desk; our dates speak the user's language (2026-11-03): an
	// Arabic user's moments carry month and day names in Arabic, without changing Frappe's own global locale
	const AR_DATES = "ar-ss";
	if (!moment.locales().includes(AR_DATES)) {
		const was = moment.locale();
		moment.defineLocale(AR_DATES, {
			months: "يناير_فبراير_مارس_ابريل_مايو_يونيو_يوليو_اغسطس_سبتمبر_اكتوبر_نوفمبر_ديسمبر".split("_"),
			monthsShort: "يناير_فبراير_مارس_ابريل_مايو_يونيو_يوليو_اغسطس_سبتمبر_اكتوبر_نوفمبر_ديسمبر".split("_"),
			weekdays: "الاحد_الاثنين_الثلاثاء_الاربعاء_الخميس_الجمعه_السبت".split("_"),
			weekdaysShort: "احد_اثنين_ثلاثاء_اربعاء_خميس_جمعه_سبت".split("_"),
			weekdaysMin: "ح_ن_ث_ر_خ_ج_س".split("_"),
			meridiemParse: /ص|م/,
			isPM: (input) => input === "م",
			meridiem: (hour) => (hour < 12 ? "ص" : "م"),
			relativeTime: { future: "بعد %s", past: "منذ %s", s: "ثوان", ss: "%d ثانيه", m: "دقيقه", mm: "%d دقائق", h: "ساعه",
				hh: "%d ساعات", d: "يوم", dd: "%d ايام", w: "اسبوع", ww: "%d اسابيع", M: "شهر", MM: "%d اشهر", y: "سنه", yy: "%d سنوات" },
		});
		moment.locale(was);  // defineLocale makes itself the global one
	}
	const localized = (...args) => {
		const m = moment(...args);
		return String(frappe.boot?.lang || "").startsWith("ar") ? m.locale(AR_DATES) : m;
	};

	// ss.morph: the same nodes kept where they are alike (an element's attributes updated in place), others swapped
	const morph_children = (to, from) => {
		const a = [...to.childNodes], b = [...from.childNodes];
		if (a.length !== b.length) return to.replaceChildren(...b);
		a.forEach((x, i) => morph_node(x, b[i]));
	};
	const morph_node = (x, y) => {
		if (x.nodeType !== y.nodeType || x.nodeName !== y.nodeName) return x.replaceWith(y);
		if (x.nodeType !== 1) {
			if (x.nodeValue !== y.nodeValue) x.nodeValue = y.nodeValue;
			return;
		}
		if (x.outerHTML === y.outerHTML) return;
		for (const { name } of [...x.attributes]) if (!y.hasAttribute(name)) x.removeAttribute(name);
		for (const { name, value } of [...y.attributes]) if (x.getAttribute(name) !== value) x.setAttribute(name, value);
		if (x.innerHTML !== y.innerHTML) morph_children(x, y);
	};

	const ss = (window.ss = {
		esc,
		moment: localized,

		// a record's name as a link (every record shown in the system links to its page: open_in_pages below takes
		// it to the app's own page); new_tab where the screen holds unsaved edits; form: the desk form itself
		link(doctype, name, text, new_tab, form) {
			return name
				? `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}"${new_tab ? ' target="_blank" rel="noopener"' : ""}${form ? " data-form" : ""}>${esc(text || name)}</a>`
				: esc(text || "");
		},

		avatar(image, name, size = 44) {
			const s = `width:${size}px;height:${size}px`;
			return image
				? `<img class="ss-avatar" src="${esc(image)}" alt="" loading="lazy" style="${s}" data-name="${esc(name || "?")}">`
				: `<div class="ss-avatar ss-initials h${[...(name || "?")].reduce((a, c) => a + c.charCodeAt(0), 0) % 5}" style="${s};font-size:${Math.round(size * 0.38)}px">${esc(frappe.get_abbr(name || "?"))}</div>`;
		},

		// opts.btn shows it is working at once (a spinner, not pressable) until the answer, so a slow phone network never
		// looks like a tap that missed (asked for on 2026-11-10)
		call(method, args, opts = {}) {
			const $b = opts.btn && $(opts.btn);
			$b && $b.addClass("ss-busy").attr("aria-busy", "true");
			const done = () => $b && $b.removeClass("ss-busy").removeAttr("aria-busy");
			return frappe.call({ method, args, freeze: opts.freeze, btn: opts.btn })
				.then((r) => { done(); return r.message; }, (e) => { done(); throw e; });
		},

		// per-browser conveniences (last class, last tab); never required
		store(key, value) {
			try {
				if (value === undefined) return JSON.parse(localStorage.getItem("ss:" + key));
				localStorage.setItem("ss:" + key, JSON.stringify(value));
			} catch (e) {
				return null;
			}
		},

		date(d) {
			return d ? frappe.datetime.str_to_user(String(d).slice(0, 10)) : "";
		},
		ago(d) {
			return d ? ss.moment(d).fromNow() : "";
		},

		// a name inside a tappable card/row opens the record without also tapping the card. Stopped here, the tap never
		// reached Frappe's handler for links, so the browser loaded the whole desk again for it (the lag opening a
		// church from a class, 2026-11-05): an app address is opened here instead, as Frappe would
		guard_links($el) {
			$el.on("click", "a", (e) => {
				e.stopPropagation();
				ss.follow(e);
			});
			return $el;
		},

		// open a link to a desk address inside the app (as Frappe's own handler for links does), not by loading the page
		follow(e) {
			const a = e.currentTarget;
			if (e.isDefaultPrevented() || e.button || e.ctrlKey || e.metaKey || e.shiftKey || a.target === "_blank" || a.hasAttribute("download")
				|| a.hostname !== location.hostname || !frappe.router || !frappe.router.is_app_route(a.pathname)) return;
			e.preventDefault();
			if (a.search) frappe.route_options = Object.fromEntries(new URLSearchParams(a.search));
			if (a.hash) frappe.route_hash = a.hash;
			frappe.set_route(a.pathname);
		},

		card({ key, image, name, title, sub, on, badge, attrs }) {
			return `<div class="ss-card ${on ? "on" : ""}" data-key="${esc(key)}"${attrs ? " " + attrs : ""}>
				${ss.avatar(image, name, 64)}
				<div class="ss-card-name">${title}</div>
				${sub ? `<div class="ss-card-sub">${sub}</div>` : ""}
				${badge ? `<div style="margin-top:4px">${badge}</div>` : ""}
			</div>`;
		},

		row({ key, image, name, title, sub, end, lead, static: still, size = 44 }) {
			return `<div class="ss-row ${still ? "static" : ""}" ${key != null ? `data-key="${esc(key)}"` : ""}>
				${lead || ""}${image !== undefined || name ? ss.avatar(image, name, size) : ""}
				<div class="ss-row-main"><div class="ss-row-title">${title}</div>${sub ? `<div class="ss-row-sub">${sub}</div>` : ""}</div>
				${end ? `<div class="ss-row-end">${end}</div>` : ""}
			</div>`;
		},

		empty(text) {
			return `<div class="ss-empty">${esc(text)}</div>`;
		},

		// on a header that opens a choice (the class head): says it is tappable (asked for on 2026-11-04)
		switch_pill(label) {
			return `<span class="ss-switch">${esc(label || __("Change class"))}<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></span>`;
		},

		// $el.html(html), changing only what differs: a tap that ticks a card leaves the others (and every photo)
		// as they are, so nothing on screen blinks (asked 2026-11-03)
		morph($el, html) {
			const el = $el[0] || $el;
			if (!el) return $el;
			const next = document.createElement(el.tagName === "TBODY" ? "table" : "div");
			next.innerHTML = html;
			morph_children(el, next);
			return $el;
		},

		// A bottom sheet on phones (a normal dialog on wider screens), built on frappe.ui.Dialog so Link / Date
		// fields work as everywhere. Extra field type "Chips": {fieldname, fieldtype: "Chips", label, options,
		// default, multi, reqd, change(value, sheet)}. primary(values, sheet) gets the chips' values too.
		sheet(opts) {
			const chip_dfs = {};
			const fields = (opts.fields || []).map((df) => {
				if (df.fieldtype !== "Chips") return df;
				chip_dfs[df.fieldname] = df;
				return { fieldname: df.fieldname, fieldtype: "HTML", depends_on: df.depends_on };
			});
			const values = () => {
				const v = d.get_values();
				if (!v) return null;
				for (const [k, c] of Object.entries(d.chips)) {
					const val = c.get();
					if (chip_dfs[k].reqd && (val == null || val === "" || (Array.isArray(val) && !val.length))) {
						frappe.msgprint(__("Choose {0}", [chip_dfs[k].label]));
						return null;
					}
					v[k] = val;
				}
				return v;
			};
			const d = new frappe.ui.Dialog({
				title: opts.title,
				size: opts.size,
				fields: fields.length ? fields : [{ fieldname: "_body", fieldtype: "HTML" }],
				primary_action_label: opts.primary_label,
				primary_action: opts.primary ? () => { const v = values(); v && opts.primary(v, d); } : undefined,
				secondary_action_label: opts.secondary_label,
				secondary_action: opts.secondary ? () => { const v = values(); v && opts.secondary(v, d); } : undefined,
			});
			d.$wrapper.addClass("ss-sheet");
			d.chips = {};
			for (const [k, df] of Object.entries(chip_dfs)) {
				d.chips[k] = new ss.Chips({ parent: d.fields_dict[k].$wrapper, label: df.label, options: df.options,
					value: df.default, multi: df.multi, on_change: df.change && ((v) => df.change(v, d)) });
			}
			if (opts.html) d.fields_dict[opts.html_field || "_body"].$wrapper.html(opts.html);
			d.$wrapper.on("hidden.bs.modal", () => setTimeout(() => d.$wrapper.remove(), 300));
			d.show();
			return d;
		},
	});

	// the profiles of a login that has several (servant, student 1, student 2…; 2026-11-10): a strip of its own colour
	// above the class header, the one in use filled, a tap opens another (accounts.set_profile). The page puts a slot
	// now; ss_shell.js fills every slot once it knows the profiles (ss.profiles)
	const dock_html = () => {
		const profiles = ss.profiles || [];
		if (profiles.length < 2) return "";
		return `<div class="ss-dock" role="tablist" aria-label="${esc(__("Accounts"))}">${profiles.map((p) => `
			<button type="button" class="ss-dock-chip${p.active ? " on" : ""}" role="tab" aria-selected="${p.active}" data-profile="${esc(p.name)}">
				${ss.avatar(p.image, p.full_name, 26)}<span>${esc((p.full_name || "").split(" ")[0])}</span>
				<small>${esc(p.kind === "servant" ? __("Servant") : __("Student"))}</small></button>`).join("")}</div>`;
	};
	ss.profile_dock = () => `<div class="ss-dock-slot">${dock_html()}</div>`;
	ss.fill_profile_docks = () => $(".ss-dock-slot").html(dock_html());
	$(document).on("click", ".ss-dock-chip:not(.on)", (e) => {
		const $b = $(e.currentTarget).addClass("ss-busy-soft");
		frappe.call({ method: "coptic_sunday_school.accounts.set_profile", args: { name: $b.data("profile") }, type: "POST" })
			.then((r) => location.replace(r.message.home), () => $b.removeClass("ss-busy-soft"));
	});

	// A question as the app asks it (asked for on 2026-11-04, in place of Frappe's own Yes / No box): a bottom sheet with
	// its message, the action as a full-width button (red when it undoes or ends something), and Cancel under it.
	// Resolves true for the action, false otherwise.
	ss.confirm = ({ title, message, yes, no, danger }) => new Promise((resolve) => {
		let answer = false;
		const d = ss.sheet({ title, html: `<div class="ss-confirm">
			${message ? `<p class="ss-note" style="font-size:15px;margin:0 2px 16px">${esc(message)}</p>` : ""}
			<button type="button" class="btn btn-lg btn-block ss-confirm-yes${danger ? " danger" : ""}">${esc(yes || __("Yes"))}</button>
			<button type="button" class="btn btn-lg btn-block btn-default ss-confirm-no">${esc(no || __("Cancel"))}</button></div>` });
		d.$wrapper.find(".ss-confirm-yes").on("click", () => { answer = true; d.hide(); });
		d.$wrapper.find(".ss-confirm-no").on("click", () => d.hide());
		d.$wrapper.on("hidden.bs.modal", () => resolve(answer));
	});

	// icons shared by the easy screens (Material Symbols paths, drawn inline: no font to load)
	ss.icons = {
		wa: `<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor"><path d="M17.47 14.38c-.3-.15-1.76-.87-2.03-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.94 1.16-.17.2-.35.22-.64.07-.3-.15-1.26-.46-2.39-1.47-.88-.79-1.48-1.76-1.65-2.06-.17-.3-.02-.46.13-.6.13-.14.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.03-.52-.07-.15-.67-1.61-.92-2.21-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.79.37-.27.3-1.04 1.02-1.04 2.48 0 1.46 1.07 2.88 1.21 3.07.15.2 2.1 3.2 5.08 4.49.71.3 1.26.49 1.69.63.71.23 1.36.2 1.87.12.57-.09 1.76-.72 2-1.41.25-.7.25-1.29.17-1.41-.07-.12-.27-.2-.57-.35M12.05 21.78a9.87 9.87 0 0 1-5.03-1.38l-.36-.21-3.74.98 1-3.65-.24-.37a9.86 9.86 0 0 1-1.51-5.26c0-5.45 4.44-9.88 9.89-9.88 2.64 0 5.12 1.03 6.99 2.9a9.82 9.82 0 0 1 2.89 6.99c0 5.45-4.44 9.88-9.89 9.88m8.41-18.3A11.82 11.82 0 0 0 12.05 0C5.5 0 .16 5.34.16 11.89c0 2.1.55 4.14 1.59 5.95L.06 24l6.3-1.65a11.88 11.88 0 0 0 5.69 1.45h.01c6.55 0 11.89-5.34 11.89-11.89 0-3.18-1.24-6.17-3.48-8.41"/></svg>`,
		call: `<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor"><path d="M6.62 10.79a15.05 15.05 0 0 0 6.59 6.59l2.2-2.2a1 1 0 0 1 1.02-.24c1.12.37 2.33.57 3.57.57a1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1.02z"/></svg>`,
		more: `<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></svg>`,
		plus: `<svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor"><path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6z"/></svg>`,
	};
	// an announcement, read in a sheet where it is linked (a widget, a list) instead of its desk form
	ss.announcement_sheet = (name) => frappe.db.get_doc("Sunday School Announcement", name).then((a) => ss.sheet({
		title: a.title,
		html: `<div class="ss-note">${ss.esc(__(a.scope_type || ""))}${a.publish_on ? ` · ${ss.date(a.publish_on)}` : ""}</div>
			<div style="white-space:pre-wrap">${ss.esc(a.body || "")}</div>
			${a.attachment ? `<p><a href="${ss.esc(a.attachment)}" target="_blank" rel="noopener">${__("Attachment")}</a></p>` : ""}`,
	}));
	// a servant's request to lead the next meeting instead of one who excused (lesson_leader_excuse.py), opened from his
	// notification: what happened, who was asked, and Accept / Refuse while it is his to answer
	const EXCUSE = "coptic_sunday_school.follow_up.doctype.lesson_leader_excuse.lesson_leader_excuse.";
	const PREPARE = "coptic_sunday_school.follow_up.lesson_prep.";
	// the visual aid: a small box to say what it is, then the supervisors are told
	ss.prep_aid = (klass, done) => ss.sheet({
		title: __("Visual aid prepared"),
		fields: [{ fieldname: "aid", fieldtype: "Small Text", label: __("What is the visual aid?"), reqd: 1 }],
		primary_label: __("Save"),
		primary: (v, d) => ss.call(PREPARE + "set_prepared", { klass, what: "aid", aid: v.aid }, { btn: d.get_primary_btn() }).then(() => {
			d.hide();
			frappe.show_alert({ message: __("The supervisors were told."), indicator: "green" });
			done && done();
		}),
	});
	// a lesson leader's reminder (lesson_prep.remind): what is left to do, with a button for each
	ss.prep_sheet = (name) => ss.call(PREPARE + "get_reminder", { name }).then((x) => {
		if (!x.mine) return frappe.set_route("my-class", x["class"], "rota");  // a supervisor's note: the class's Lesson Rota
		const day = ss.date(x.date), both = x.prepared && x.aid_prepared;
		const btn = (cls, color, text) => `<md-filled-button type="button" class="${cls}" style="width:100%;margin-top:8px;--md-filled-button-container-color:${color};--md-filled-button-label-text-color:#fff">${text}</md-filled-button>`;
		const done = (t) => `<div class="ss-prep-done" style="display:block;margin-top:8px">✓ ${t}</div>`;
		const d = ss.sheet({
			title: both ? __("Reminder") : __("Remember the next meeting"),
			html: `<p style="font-size:16px;margin:0 0 8px">${esc(both
				? __("I know that you know that you lead the next meeting on {0}, and that you already prepared the lesson and the visual aid. This is just a reminder.", [day])
				: __("Remember that you lead the meeting on {0}.", [day]))}</p>
				${x.prepared ? done(__("Lesson prepared")) : x.live ? btn("ss-r-lesson", "#1a5fb4", __("Lesson prepared")) : ""}
				${x.aid_prepared ? done(__("Visual aid prepared") + (x.aid ? ": " + esc(x.aid) : "")) : x.live ? btn("ss-r-aid", "#b35a00", __("Visual aid prepared")) : ""}
				${x.live && !both ? btn("ss-r-snooze", "#5c5c5c", __("Remind me after 2 days")) + btn("ss-r-stop", "#8a1c1c", __("Don't remind me again")) : ""}`,
		});
		const run = (method, args, msg) => ss.call(PREPARE + method, args, { freeze: true }).then(() => {
			d.hide(); if (msg) frappe.show_alert({ message: msg, indicator: "green" });
		});
		const w = d.$wrapper;
		w.find(".ss-r-lesson").on("click", () => run("set_prepared", { klass: x["class"], what: "lesson" }, __("The supervisors were told.")));
		w.find(".ss-r-aid").on("click", () => { d.hide(); ss.prep_aid(x["class"]); });
		w.find(".ss-r-snooze").on("click", () => run("snooze", { name }, __("You will be reminded on {0}.", [ss.date(frappe.datetime.add_days(frappe.datetime.get_today(), 2))])));
		w.find(".ss-r-stop").on("click", () => run("stop_reminders", { name }, __("You will not be reminded again.")));
		return d;
	});
	ss.excuse_sheet = (name) => ss.call(EXCUSE + "get_excuse", { name }).then((x) => {
		const day = ss.date(x.date), STATE = { Waiting: __("Not asked yet"), Asked: __("Asked"), Accepted: __("Accepted"), Refused: __("Refused"), Closed: __("Closed") };
		const headline = x.status === "Taken" ? __("{0} will lead the meeting on {1}.", [x.taken_by, day])
			: x.status === "Nobody" ? __("Nobody could lead the meeting on {0}. The class supervisor will choose.", [day])
			: __("{0} can't lead the meeting on {1}.", [x.excused, day]);
		return ss.sheet({
			title: __("Lesson leader"),
			html: `<p style="font-size:16px;margin:0 0 12px">${esc(headline)}</p>
				${x.can_respond ? `<p class="ss-note">${__("We suggest you lead it. The first to accept leads.")}</p>` : ""}
				<div class="ss-rows">${x.asks.map((a) => ss.row({ static: true, title: esc(a.full_name),
					end: `<span class="ss-badge ${a.state === "Accepted" ? "green" : a.state === "Asked" ? "blue" : ""}">${STATE[a.state] || a.state}</span>` })).join("")}</div>`,
			primary_label: x.can_respond ? __("Accept: I will lead") : undefined,
			primary: x.can_respond ? (v, dlg) => ss.call(EXCUSE + "respond", { name, accept: 1 }, { btn: dlg.get_primary_btn() })
				.then(() => { dlg.hide(); frappe.show_alert({ message: __("You will lead the meeting on {0}.", [day]), indicator: "green" }); }) : undefined,
			secondary_label: x.can_respond ? __("Refuse") : undefined,
			secondary: x.can_respond ? (v, dlg) => ss.call(EXCUSE + "respond", { name, accept: 0 })
				.then(() => { dlg.hide(); frappe.show_alert({ message: __("Refused"), indicator: "orange" }); }) : undefined,
		});
	});
	// a person's phone, as a round tonal icon button that dials
	ss.tel_button = (mobile) => mobile
		? `<a class="ss-ibtn ss-tel" href="tel:${esc(String(mobile).replace(/[^\d+]/g, ""))}" aria-label="${__("Call")}">${ss.icons.call}</a>` : "";
	// Every record link, on any desk page, opens where the app shows that record instead of the desk form: a
	// student or servant his sheet (as on the People page), a church or service the Structure page, a class My class,
	// a meeting or a class's follow-ups / points its class report (hub.page_route). A link marked data-form (the
	// sheet's "Full profile"), a new-tab click, or a record no page shows still opens the form. (2026-11-02)
	const SHEET = { "sunday-school-student": () => ss.student_sheet, "sunday-school-servant": () => ss.servant_sheet,
		"sunday-school-announcement": () => ss.announcement_sheet };
	const PAGE = { "church": (name) => ["church-structure", name], "sunday-school-class": (name) => ["my-class", name] };
	const LOOKUP = { "sunday-school-service": "Sunday School Service", "sunday-school-meeting": "Sunday School Meeting",
		"follow-up-review": "Follow-up Review", "points-transaction": "Points Transaction", "class-points": "Class Points",
		"class-competition": "Class Competition", "governorate": "Governorate", "grade": "Grade", "ss-academic-year": "SS Academic Year" };
	// records the Structure page shows in a sheet, not a page of their own (asked for on 2026-11-05: none of the app's
	// links may lead to a stock Frappe screen): opened there, in place when that page is already on show
	const ON_STRUCTURE = new Set(["Class Competition", "Governorate", "Grade", "SS Academic Year"]);
	const open_on_structure = (route, doctype, name) => {
		const here = frappe.get_route(), tree = frappe.pages["church-structure"] && frappe.pages["church-structure"].tree;
		if (tree && here[0] === "church-structure" && (doctype !== "Class Competition" || here.join("/") === route.join("/")))
			return tree.open_record(doctype, name);
		ss.open_next = `${doctype}|${name}`;  // not route_options: Frappe writes those into the address, and Back opened it again
		go_to(route);
	};
	const go_to = (route, new_tab) => {
		if (new_tab) return window.open("/desk/" + route.map(encodeURIComponent).join("/"), "_blank", "noopener");
		frappe.ui.hide_open_dialog && frappe.ui.hide_open_dialog();
		frappe.set_route(...route);
	};
	document.addEventListener("click", (e) => {
		if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
		const a = e.target.closest && e.target.closest("a[href]");
		if (!a || a.hasAttribute("data-form") || !window.frappe || !frappe.set_route) return;
		const url = new URL(a.getAttribute("href"), location.href);
		if (url.origin !== location.origin || url.search) return;
		const parts = url.pathname.split("/").filter(Boolean).map(decodeURIComponent);  // desk[/workspace]/<slug>/<name>
		if (parts[0] !== "desk" || parts.length < 3 || parts.length > 4) return;
		const [slug, name] = parts.slice(-2);
		if (!(slug in SHEET || slug in PAGE || slug in LOOKUP) || name === "new" || name.startsWith("new-")) return;
		const new_tab = a.target === "_blank";
		e.preventDefault();
		e.stopPropagation();
		if (slug in SHEET) return SHEET[slug]()(name, {});
		if (slug in PAGE) return go_to(PAGE[slug](name), new_tab);
		ss.call("coptic_sunday_school.hub.page_route", { doctype: LOOKUP[slug], name })
			.then((route) => (!route ? frappe.set_route("Form", LOOKUP[slug], name)
				: ON_STRUCTURE.has(LOOKUP[slug]) && !new_tab ? open_on_structure(route, LOOKUP[slug], name) : go_to(route, new_tab)));
	}, true);

	// where a link or a tab took the user (asked for on 2026-11-04): what is now on show slides in from the side it lies
	// on (ahead: the reading direction's end; back: its start)
	let swipe_in_until = 0;  // a tab a swipe brought in: it comes in with the finger, not by slide_in
	// the bottom bar's tabs change at once, as an iPhone's tab bar does: sliding each in, fading up from a fifth, showed
	// every tab arriving smeared and half drawn (the user's recording, 2026-11-05)
	let still_until = 0;
	ss.no_slide = () => { still_until = Date.now() + 1500; };
	ss.slide_in = ($el, ahead = true) => {
		const el = $el && $el[0];
		if (!el || window.ss_lite || Date.now() < swipe_in_until || Date.now() < still_until) return;  // a swipe brings it in itself; lite mode (ss_lite.js) has pages arrive without sliding
		el.classList.remove("ss-in-ahead", "ss-in-back");
		void el.offsetWidth;  // to play again
		el.classList.add(ahead ? "ss-in-ahead" : "ss-in-back");
		el.addEventListener("animationend", () => el.classList.remove("ss-in-ahead", "ss-in-back"), { once: true });
	};
	// another page (not another tab of the same one): ahead, or back when the browser's or the app's Back took it there
	let went_back = false, shown = null;
	window.addEventListener("popstate", () => { went_back = true; });
	$(document).on("page-change", () => {
		const route = frappe.get_route(), key = route[0] === "my-class" ? `my-class/${route[1]}` : frappe.get_route_str();
		const page = frappe.container && frappe.container.page;
		if (shown !== null && key !== shown && page) ss.slide_in($(page).find(".page-body").first().length ? $(page).find(".page-body").first() : $(page), !went_back);
		shown = key;
		// the pages gone through, for the swipe back to show the one it goes back to
		if (page && went_back) {
			while (trail.length && trail[trail.length - 1] !== page) trail.pop();
			if (!trail.length) trail.push(page);
		} else if (page && trail[trail.length - 1] !== page) trail.push(page);
		if (trail.length > 30) trail.shift();
		went_back = false;
	});

	// The phone app's swipe back (asked for on 2026-11-17, as an iPhone app and a WeChat mini program): from the
	// phone's back edge (the app says which, by the phone's language, and whether there is a page to go back to:
	// site_view.dart), this page follows the finger and the page it goes back to shows underneath, coming in from a
	// little behind. On the first page the app's own swipe closes الخدمات instead (mini_app.dart).
	const trail = [];
	const scrolls = new WeakMap();  // where each page was scrolled to when it was left
	let scroll_paused;
	window.addEventListener("scroll", () => {  // once the scrolling pauses: reading scrollY at every event laid the page out again and again
		clearTimeout(scroll_paused);
		scroll_paused = setTimeout(() => {
			const p = frappe.container && frappe.container.page;
			if (p && !back) scrolls.set(p, window.scrollY);
		}, 120);
	}, { passive: true });
	let back = null;
	const EDGE = 24;
	const back_style = (el, css) => {
		if (!el) return;
		if (el._ss_css === undefined) el._ss_css = el.style.cssText;
		Object.assign(el.style, css);
	};
	// as it was, but shown or not as the desk now has it
	const back_unstyle = (el, keep_display) => {
		if (!el || el._ss_css === undefined) return;
		const display = el.style.display;
		el.style.cssText = el._ss_css;
		delete el._ss_css;
		if (keep_display) el.style.display = display;
	};
	const back_paint = (b, f, ease) => {
		const w = window.innerWidth;
		const t = ease ? "transform .22s ease-out, opacity .22s ease-out" : "none";
		for (const el of [b.page, b.under, b.dim]) if (el) el.style.transition = t;
		b.page.style.transform = `translate3d(${b.sign * f * w}px,0,0)`;
		if (b.under) b.under.style.transform = `translate3d(${-b.sign * (1 - f) * 0.3 * w}px,0,0)`;
		b.dim.style.opacity = String(1 - f);
	};
	const back_setup = (b) => {
		const page = frappe.container && frappe.container.page;
		if (!page) return false;
		const top = page.getBoundingClientRect().top + window.scrollY;
		const i = trail.lastIndexOf(page);
		const under = i > 0 && trail[i - 1] !== page && trail[i - 1].isConnected ? trail[i - 1] : null;
		b.page = page;
		b.under = under;
		b.under_scroll = under ? scrolls.get(under) || 0 : 0;
		back_style(page, { position: "relative", zIndex: "3", background: "var(--bg-color)", boxShadow: "0 0 24px rgba(0,0,0,.22)", willChange: "transform" });
		if (under) {
			back_style(under, { display: "block", position: "fixed", left: "0", right: "0", top: `${top - b.under_scroll}px`,
				zIndex: "1", pointerEvents: "none", willChange: "transform" });
		}
		// the shade over the page underneath (or, with none to show, the page's own colour), lifting as it comes
		b.dim = document.createElement("div");
		b.dim.style.cssText = `position:fixed;inset:0;z-index:2;pointer-events:none;background:${under ? "rgba(0,0,0,.12)" : "var(--bg-color)"}`;
		page.parentElement.insertBefore(b.dim, page);
		back_paint(b, 0);
		return true;
	};
	const back_clear = (b) => {
		const now = frappe.container && frappe.container.page;
		back_unstyle(b.page, true);
		if (b.under) {
			back_unstyle(b.under, true);
			if (b.under !== now) b.under.style.display = "none";
		}
		if (b.dim) b.dim.remove();
	};
	document.addEventListener("touchstart", (e) => {
		back = null;
		const sign = window.ss_back_sign;
		if (!window.ss_can_back || !sign || e.touches.length !== 1) return;
		const t = e.touches[0];
		if (sign > 0 ? t.clientX > EDGE : t.clientX < window.innerWidth - EDGE) return;
		back = { x: t.clientX, y: t.clientY, sign, dir: null, f: 0, v: 0, at: Date.now(), last: t.clientX };
	}, { passive: true, capture: true });
	document.addEventListener("touchmove", (e) => {
		const b = back;
		if (!b || b.done) return;
		const t = e.touches[0];
		const dx = (t.clientX - b.x) * b.sign, dy = t.clientY - b.y;
		if (!b.dir) {
			if (Math.abs(dx) < 6 && Math.abs(dy) < 6) return;
			if (dx <= Math.abs(dy)) { back = null; return; }
			b.dir = "x";
			b.sheet = document.querySelector(".modal.show");
			if (!b.sheet && !back_setup(b)) { back = null; return; }
		}
		e.preventDefault();
		e.stopPropagation();
		const now = Date.now();
		b.v = ((t.clientX - b.last) * b.sign) / Math.max(1, now - b.at);
		b.at = now;
		b.last = t.clientX;
		b.f = Math.max(0, Math.min(1, dx / window.innerWidth));
		if (b.sheet) {  // an open sheet goes first, sideways with the finger
			const dlg = b.sheet.querySelector(".modal-dialog");
			if (dlg) { dlg.style.transition = "none"; dlg.style.transform = `translateX(${b.sign * b.f * window.innerWidth}px)`; }
		} else back_paint(b, b.f);
	}, { passive: false, capture: true });
	const back_end = () => {
		const b = back;
		back = null;
		if (!b || b.dir !== "x" || b.done) return;
		b.done = true;
		const go = b.f > 0.33 || b.v > 0.6;
		if (b.sheet) {
			const dlg = b.sheet.querySelector(".modal-dialog");
			const reset = () => { if (dlg) { dlg.style.transform = ""; dlg.style.transition = ""; } };
			if (dlg) { dlg.style.transition = "transform .2s ease-out"; dlg.style.transform = go ? `translateX(${b.sign * window.innerWidth}px)` : ""; }
			if (go) { $(b.sheet).one("hidden.bs.modal", reset); setTimeout(() => (b.sheet.ss_close ? b.sheet.ss_close() : $(b.sheet).modal("hide")), 180); }
			else setTimeout(reset, 220);
			return;
		}
		back_paint(b, go ? 1 : 0, true);
		setTimeout(() => {
			if (!go) return back_clear(b);
			// gone: the desk shows the page underneath where it already is, without scrolling it to the top or sliding it in
			let cleared = false;
			const done = () => {
				if (cleared) return;
				cleared = true;
				back_clear(b);
				if (b.under) delete b.under.disable_scroll_to_top;
				if (b.under && frappe.container.page === b.under) window.scrollTo(0, b.under_scroll);
			};
			if (b.under) { b.under.disable_scroll_to_top = true; ss.no_slide(); }
			$(document).one("page-change", () => setTimeout(done, 0));
			setTimeout(done, 900);
			history.back();
		}, 230);
	};
	document.addEventListener("touchend", back_end, { passive: true, capture: true });
	document.addEventListener("touchcancel", back_end, { passive: true, capture: true });
	// a page's tabs follow a swipe (asked for on 2026-11-04): a quick sideways swipe on a page with tabs (My class,
	// People, a form's) opens the tab lying on the side the content came from, as pages turn on a phone. Not from a
	// screen edge (the app's swipe back), a sheet, something that scrolls sideways itself, a field, or Home's widgets
	// while they are being arranged
	const tab_bar = () => {
		const md = [...document.querySelectorAll("md-tabs.ss-tabs")].find((t) => t.offsetParent && t.querySelector("md-primary-tab"));
		if (md) return { tabs: [...md.querySelectorAll("md-primary-tab")].filter((t) => t.offsetParent), on: (t) => t.active || t.hasAttribute("active") };
		const form = [...document.querySelectorAll(".form-tabs-list")].find((t) => t.offsetParent);
		if (form) return { tabs: [...form.querySelectorAll(".nav-link")].filter((t) => t.offsetParent), on: (t) => t.classList.contains("active") };
		return null;
	};
	const sideways_scroller = (el) => {
		for (let e = el; e && e !== document.body; e = e.parentElement) {
			if (e.scrollWidth > e.clientWidth + 2 && /auto|scroll/.test(getComputedStyle(e).overflowX)) return true;
		}
		return false;
	};
	// what the tabs show: what follows the tab bar (My class's panes; People's search and list), moved with the finger
	const swiped_parts = (bar) => {
		const md = bar.tabs[0] && bar.tabs[0].closest("md-tabs");
		if (!md) return [];
		const out = [];
		for (let e = md.nextElementSibling; e; e = e.nextElementSibling) {
			if (e.offsetParent && getComputedStyle(e).position !== "fixed") out.push(e);
		}
		return out;
	};
	// a tab bar whose tabs all fit (a service's) still moves under the finger as a class's longer one scrolls
	// (asked for on 2026-11-05, with a recording): it gives a little, held back the further it goes, and springs
	// back when let go, as the end of a list does on an iPhone. It does not turn the tab.
	let pull = null;
	document.addEventListener("touchstart", (e) => {
		pull = null;
		const md = e.touches.length === 1 && e.target.closest && e.target.closest("md-tabs");
		const sc = md && md.shadowRoot && md.shadowRoot.querySelector(".tabs");
		if (!sc || sc.scrollWidth > sc.clientWidth + 1) return;  // longer than the screen: it scrolls by itself
		pull = { sc, x: e.touches[0].clientX, y: e.touches[0].clientY, dir: null };
	}, { passive: true });
	document.addEventListener("touchmove", (e) => {
		const p = pull;
		if (!p || e.touches.length !== 1) return;
		const dx = e.touches[0].clientX - p.x, dy = e.touches[0].clientY - p.y;
		if (!p.dir) {
			if (!dx && !dy) return;
			if (Math.abs(dx) <= Math.abs(dy)) { pull = null; return; }
			p.dir = "x";
			p.sc.style.transition = "none";
			p.sc.style.willChange = "transform";
		}
		e.preventDefault();
		const w = p.sc.clientWidth || 1, give = (w / 3) * (1 - 1 / (Math.abs(dx) / w * 1.2 + 1));
		p.sc.style.transform = `translate3d(${Math.sign(dx) * give}px, 0, 0)`;
	}, { passive: false });
	const let_go = () => {
		const p = pull;
		pull = null;
		if (!p || p.dir !== "x") return;
		p.sc.style.transition = "transform .45s cubic-bezier(.2, .9, .25, 1)";
		p.sc.style.transform = "";
		setTimeout(() => { p.sc.style.transition = ""; p.sc.style.willChange = ""; }, 470);
	};
	document.addEventListener("touchend", let_go, { passive: true });
	document.addEventListener("touchcancel", let_go, { passive: true });

	let swipe = null;
	// moved on the graphics chip (translate3d): no layout, no repaint, frame by frame
	const move_parts = (parts, x, how = "none") => parts.forEach((e) => {
		e.style.transition = how;
		e.style.transform = x ? `translate3d(${x}px, 0, 0)` : "";
	});
	const lift = (els, on) => els.forEach((e) => { e.style.willChange = on ? "transform" : ""; e.style.backfaceVisibility = on ? "hidden" : ""; });
	document.addEventListener("touchstart", (e) => {
		swipe = null;
		if (e.touches.length !== 1) return;
		const t = e.touches[0], el = e.target;
		if (t.clientX < 28 || t.clientX > window.innerWidth - 28) return;  // a screen edge: the app's own swipe
		if (el.closest && el.closest(".modal, .ss-sheet, .ss-compose, input, textarea, select, [contenteditable], md-slider, .ssr-pieces.editing, .ssr-resize, md-tabs, .form-tabs-list, .leaflet-container")) return;
		if (sideways_scroller(el)) return;
		swipe = { x: t.clientX, y: t.clientY, at: Date.now(), dir: null };
	}, { passive: true });
	// the tab coming in, beside the one on show (a page that offers it: My class's ss_pager), on the side the finger
	// leaves open; sign: the way the finger goes (+1 right, -1 left)
	const unpeek = (s, keep) => {
		if (!s.peek) return;
		const el = s.peek.el;
		for (const k of ["position", "top", "left", "right", "transform", "transition", "willChange", "backfaceVisibility"]) el.style[k] = "";
		if (!keep) el.style.display = "none";
		s.peek = null;
	};
	const peek_side = (s, sign) => {
		if (s.peek && s.peek.sign === sign) return s.peek;
		unpeek(s);
		const next = s.row[s.i + (sign < 0 ? 1 : -1)];
		const el = next && s.pager && s.pager.peek(next);
		if (!el || !el.parentElement) return null;
		// level with what shows under the tabs now (the page may be scrolled into the tab on show)
		const top = Math.max(0, s.md.getBoundingClientRect().bottom - el.parentElement.getBoundingClientRect().top);
		Object.assign(el.style, { display: "block", position: "absolute", top: `${top}px`, left: "0", right: "0" });
		s.peek = { el, sign };
		return s.peek;
	};
	const page_w = () => document.documentElement.clientWidth || window.innerWidth;
	const place = (s, x, how = "none") => {
		move_parts(s.parts, x, how);
		if (s.peek) move_parts([s.peek.el], x - s.peek.sign * page_w(), how);
	};
	// the finger moving: sideways (then the page does not scroll, and what the tabs show follows it) or not (then it
	// is a scroll, left alone)
	document.addEventListener("touchmove", (e) => {
		const s = swipe;
		if (!s || e.touches.length !== 1) return;
		const t = e.touches[0], dx = t.clientX - s.x, dy = t.clientY - s.y;
		if (!s.dir) {
			// decided on the first move, before the page starts scrolling (once it has, on an iPhone, it cannot be
			// stopped and the whole page would move with the finger): more sideways than up or down is a swipe
			if (!dx && !dy) return;
			if (Math.abs(dx) <= Math.abs(dy)) { swipe = null; return; }
			const bar = tab_bar();
			if (!bar || bar.tabs.length < 2) { swipe = null; return; }
			const row = bar.tabs.slice().sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
			const md = bar.tabs[0].closest("md-tabs"), pager = md && md.ss_pager;
			const now = pager && pager.current();
			Object.assign(s, { dir: "x", row, i: row.findIndex(bar.on), md, pager: now ? pager : null, parts: now ? [now] : swiped_parts(bar) });
			lift(s.parts, true);
		}
		e.preventDefault();
		s.dx = dx;
		s.last = { x: t.clientX, at: Date.now(), v: s.last ? (t.clientX - s.last.x) / Math.max(1, Date.now() - s.last.at) : 0 };
		if (s.frame) return;  // drawn once a frame, however many moves the finger sends
		s.frame = requestAnimationFrame(() => {
			s.frame = null;
			if (swipe !== s) return;
			const x = s.dx, sign = x < 0 ? -1 : 1, next = s.row[s.i + (sign < 0 ? 1 : -1)];
			if (s.pager && x) { const was = s.peek; peek_side(s, sign); if (s.peek && s.peek !== was) lift([s.peek.el], true); }
			place(s, next ? x : x / 4);  // no tab that way: it gives a little, and comes back
		});
	}, { passive: false });
	const swipe_end = () => {
		const s = swipe;
		swipe = null;
		if (!s || s.dir !== "x") return;
		const dx = s.dx || 0, w = page_w(), sign = dx < 0 ? -1 : 1, next = s.row[s.i + (sign < 0 ? 1 : -1)];
		const fast = s.last && Math.abs(s.last.v) > 0.35 && Math.sign(s.last.v) === sign;
		if (s.frame) cancelAnimationFrame(s.frame);
		const done = () => lift(s.parts.concat(s.peek ? [s.peek.el] : []), false);
		const ease = (ms) => `transform ${ms}ms cubic-bezier(.2, .8, .2, 1)`;
		if (!next || s.i < 0 || (Math.abs(dx) < w * 0.25 && !fast)) {  // not far or fast enough: back to its place
			place(s, 0, ease(220));
			return setTimeout(() => { done(); move_parts(s.parts, 0); unpeek(s); }, 240);
		}
		if (s.peek) {  // both move on together, then the tab coming in is the tab on show, where it already is
			const ms = Math.round(Math.max(140, Math.min(280, (w - Math.abs(dx)) / Math.max(1, Math.abs((s.last && s.last.v) || 0) * 1.5))));
			place(s, sign * w, ease(ms));
			return setTimeout(() => {
				swipe_in_until = Date.now() + 500;
				done();
				move_parts(s.parts, 0);
				unpeek(s, true);
				next.click();
			}, ms + 10);
		}
		// gone the way the finger went, and the next tab comes in from the other side
		move_parts(s.parts, sign * w, "transform .16s ease-in");
		setTimeout(() => {
			swipe_in_until = Date.now() + 500;
			next.click();
			s.parts = s.parts.filter((e) => e.isConnected).length ? s.parts : swiped_parts(tab_bar() || { tabs: [] });
			move_parts(s.parts, -sign * w);
			// it comes in once the photos it shows on screen are ready (a phone may let go of a hidden tab's), so
			// none of them blinks in after it; a quarter second at most
			const imgs = s.parts.flatMap((p) => [...p.querySelectorAll("img")])
				.filter((i) => i.offsetParent && i.getBoundingClientRect().top < window.innerHeight * 1.5);
			Promise.race([Promise.all(imgs.map((i) => (i.decode ? i.decode().catch(() => null) : null))), new Promise((r) => setTimeout(r, 250))])
				.then(() => {
					move_parts(s.parts, 0, ease(260));
					setTimeout(() => { move_parts(s.parts, 0); done(); }, 280);
				});
		}, 160);
	};
	document.addEventListener("touchend", swipe_end, { passive: true });
	document.addEventListener("touchcancel", swipe_end, { passive: true });

	// mark the tab (of a row of md-primary-tab) that `pred($tab)` picks, and bring it into view
	ss.activate_tab = ($tabs, pred) => {
		const bar = $tabs[0];
		if (bar && bar.shadowRoot && !bar._ss_bar) {  // no scrollbar under the tabs (the list scrolls by swipe)
			bar._ss_bar = true;
			const sheet = new CSSStyleSheet();
			sheet.replaceSync(".tabs{scrollbar-width:none}.tabs::-webkit-scrollbar{display:none}");
			bar.shadowRoot.adoptedStyleSheets = [...bar.shadowRoot.adoptedStyleSheets, sheet];
		}
		const tabs = $tabs.find(".ss-tab").get();
		const i = tabs.findIndex((el) => pred($(el)));
		if (i < 0) return;
		// on the tab itself too: tabs just put in (a class's bar turned a service's) are not yet the bar's own, so
		// activeTabIndex alone was lost and no tab showed as on (nor could a swipe turn it), seen on 2026-11-05
		tabs.forEach((el, j) => { el.active = j === i; });
		$tabs.prop("activeTabIndex", i);
		center_tab(bar, tabs[i]);
	};

	// the chosen tab slides to the middle of its bar (asked for on 2026-11-28), not just into view at an edge;
	// by the rects, so it works the same in Arabic (RTL scrollLeft differs between browsers)
	const center_tab = (bar, tab, smooth = true) => {
		const sc = bar && bar.shadowRoot && bar.shadowRoot.querySelector(".tabs");
		if (!sc || !tab) return;
		const a = sc.getBoundingClientRect(), b = tab.getBoundingClientRect();
		const by = (b.left + b.width / 2) - (a.left + a.width / 2);
		if (Math.abs(by) > 1) sc.scrollBy({ left: by, behavior: smooth ? "smooth" : "auto" });
	};
	// after md-tabs' own "nearest" scroll on a tap, so ours wins
	document.addEventListener("change", (e) => {
		const bar = e.target;
		if (!bar || bar.tagName !== "MD-TABS") return;
		setTimeout(() => center_tab(bar, bar.activeTab), 60);
	}, true);

	// A row of tappable choices. options: ["A", …] or [{value, label, cls}]; multi gives an array.
	ss.Chips = class {
		constructor({ parent, label, options, value, multi, on_change }) {
			this.multi = multi;
			this.on_change = on_change;
			this.options = (options || []).map((o) => (typeof o === "object" ? o : { value: o, label: __(o) }));
			this.value = multi ? [...(value || [])] : value ?? null;
			this.$el = $(`<div>${label ? `<div class="ss-chips-label">${esc(label)}</div>` : ""}<div class="ss-chips"></div></div>`).appendTo(parent);
			this.$el.on("click", ".ss-chip", (e) => {
				const v = this.options[$(e.currentTarget).data("i")].value;
				if (this.multi) this.value = this.value.includes(v) ? this.value.filter((x) => x !== v) : [...this.value, v];
				else this.value = this.value === v ? null : v;
				this.render();
				this.on_change && this.on_change(this.value);
			});
			this.render();
		}
		render() {
			const on = (v) => (this.multi ? this.value.includes(v) : this.value === v);
			const $chips = ss.morph(this.$el.find(".ss-chips"), this.options.map((o, i) =>
				`<md-filter-chip class="ss-chip ${o.cls || ""}" data-i="${i}" label="${esc(o.label)}" ${on(o.value) ? "selected" : ""}></md-filter-chip>`).join(""));
			$chips.find(".ss-chip").each((i, el) => { el.selected = on(this.options[i].value); });  // the chip's own tap flips it too
		}
		get() {
			return this.value;
		}
		set(v) {
			this.value = v;
			this.render();
		}
	};

	// ---------------------------------------------------------------------------------------------------------
	// Attendance board: the class's meeting (from its service's Meeting Days), tick who came, Save. Hold a card
	// to mark him late or excused (with why). After the meeting it can't be changed. Used by the
	// My class hub and the Take Attendance page (take_attendance.py writes the Sunday School Meeting).
	const TA = "coptic_sunday_school.attendance.page.take_attendance.take_attendance.";
	const FA = "coptic_sunday_school.face_attendance.";
	const ATTENDED = ["Present", "Late"];
	const STATUSES = [{ value: "Present", label: __("Present"), cls: "plus" }, { value: "Late", label: __("Late") },
		{ value: "Absent", label: __("Absent"), cls: "minus" }, { value: "Excused", label: __("Excused") }];

	// a photo as a base64 JPEG no larger than 2560 px on its long side, turned upright (a phone's photo can be huge, and
	// a HEIC one the server could not read)
	const shrink_photo = async (file) => {
		let bmp;
		try {
			bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
		} catch (e) {
			bmp = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = URL.createObjectURL(file); });
		}
		const w = bmp.width || bmp.naturalWidth, h = bmp.height || bmp.naturalHeight, k = Math.min(1, 2560 / Math.max(w, h));
		const c = document.createElement("canvas");
		c.width = Math.round(w * k);
		c.height = Math.round(h * k);
		c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
		const blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", 0.86));
		return new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = no; r.readAsDataURL(blob); });
	};

	ss.Attendance = class {
		constructor({ parent, klass }) {
			this.$el = $(`<div class="ss-attendance">
				<select class="form-control ss-meeting" style="min-height:44px;font-size:16px;margin-bottom:10px"></select>
				<div class="ss-kind"></div>
				<div class="ss-note ss-status"></div>
				<div class="ss-grid"></div>
				<div class="ss-bar hidden">
					<span class="ss-bar-text"></span>
					<md-filled-tonal-button type="button" class="ss-photo sm" style="display:none">${__("Photo")}</md-filled-tonal-button>
					<md-filled-tonal-button type="button" class="ss-all sm">${__("All")}</md-filled-tonal-button>
					<md-filled-tonal-button type="button" class="ss-none sm">${__("Clear")}</md-filled-tonal-button>
					<md-filled-button type="button" class="ss-save sm">${__("Save")}</md-filled-button>
				</div>
				<div class="ss-meeting-info"></div>
				<input type="file" accept="image/*" class="ss-photo-file" hidden>
			</div>`).appendTo(parent);
			this.kind = new ss.Chips({ parent: this.$el.find(".ss-kind"), value: "Students",
				options: [{ value: "Students", label: __("Students") }, { value: "Servants", label: __("Servants") }],
				on_change: (v) => { if (!v) this.kind.set("Students"); this.reload(); } });
			this.$grid = ss.guard_links(this.$el.find(".ss-grid"));
			this.$grid.on("click", ".ss-card", (e) => {
				if (this.held) return (this.held = false);  // the end of a hold, not a tap
				this.toggle($(e.currentTarget).attr("data-key"));
			});
			// hold (half a second) → the mark sheet; Safari on iPhone has no long-press event of its own
			this.$grid.on("pointerdown", ".ss-card", (e) => {
				clearTimeout(this.hold);
				const key = $(e.currentTarget).attr("data-key");
				this.hold = setTimeout(() => { this.held = true; this.mark(key); }, 500);
			});
			this.$grid.on("pointerup pointerleave pointercancel", ".ss-card", () => clearTimeout(this.hold));
			this.$grid.on("contextmenu", ".ss-card", (e) => e.preventDefault());
			this.$el.find(".ss-meeting").on("change", () => this.reload());
			this.$el.find(".ss-all").on("click", () => this.set_all(true));
			this.$el.find(".ss-none").on("click", () => this.set_all(false));
			this.$el.find(".ss-save").on("click", () => this.save());
			this.$el.find(".ss-photo").on("click", () => { const f = this.$el.find(".ss-photo-file").val("")[0]; f && f.click(); });  // the phone's own picker, from the tap itself
			this.$el.find(".ss-photo-file").on("change", (e) => e.target.files[0] && this.photo(e.target.files[0]));
			this.$el.on("click", ".ss-details", () => this.details());
			this.set_class(klass);
		}

		set_class(klass) {
			this.klass = klass;
			this.clear();
			this.$el.find(".ss-meeting").html("").toggle(!!klass);
			this.$el.find(".ss-kind").hide();  // Students / Servants: shown when he may take the servants' attendance too
			this.kind.set("Students");
			if (klass) this.load_dates();
		}

		// the class's meetings in date order (past, now, upcoming); `keep` stays selected, else the one on now, then today's, then the latest
		load_dates(keep) {
			const klass = this.klass;
			ss.call(TA + "get_meeting_dates", { klass }).then((m) => {
				if (klass !== this.klass) return;
				// the servants' own attendance is a Service Supervisor's (record_servant_attendance)
				this.$el.find(".ss-kind").toggle(!!m.can_servants);
				const hm = (t) => (t ? ss.moment(t, "HH:mm:ss").format("h:mm A") : "");
				const today = frappe.datetime.get_today();
				const state = (d) => d.state === "open" ? "● " + __("now") : d.state !== "later" ? "" : d.date === today ? __("later today") : __("upcoming");
				const $sel = this.$el.find(".ss-meeting");
				if (!m.has_schedule) {
					$sel.hide();
					return this.$el.find(".ss-status").html(`<span class="ss-note warn">${__("This service has no meeting days yet. Add them in the service (Meeting days) to take attendance.")}</span>`);
				}
				$sel.html(m.dates.map((d) => `<option value="${esc(`${d.date}|${d.start_time || ""}`)}">${esc([
					__(d.weekday), frappe.datetime.str_to_user(d.date), [hm(d.start_time), hm(d.end_time)].filter(Boolean).join("–"),
					state(d), d.meeting ? (d.status === "Submitted" ? "✓ " + __("taken") : __("draft")) : "",
				].filter(Boolean).join(" · "))}</option>`).join(""));
				// oldest at the top, upcoming at the bottom: the one on now, else today's, else the latest one past
				const now = m.dates.find((d) => d.state === "open") || m.dates.find((d) => d.date === today)
					|| [...m.dates].reverse().find((d) => d.state === "closed") || m.dates[0];
				$sel.val(keep || `${now.date}|${now.start_time || ""}`);
				if (!keep) this.reload();
			});
		}

		args() {
			const v = this.$el.find(".ss-meeting").val();
			if (!this.klass || !v) return null;
			const [date, start_time] = v.split("|");
			return { klass: this.klass, date, start_time: start_time || null, kind: this.kind.get() || "Students" };
		}

		reload() {
			const args = this.args();
			if (!args) return this.clear();
			ss.call(TA + "load", args).then((m) => JSON.stringify(args) === JSON.stringify(this.args()) && this.show(m));
		}

		show(m) {
			this.m = m;
			this.people = m.people;
			this.ticked = new Set(m.people.filter((p) => p.attended).map((p) => p.name));
			this.marks = {};
			this.faces = [];  // photo reviews waiting for Save: [{token, assign: {face id: student}}]
			this.dirty = false;
			const kind = this.kind.get() === "Servants" ? __("servants") : __("students");
			let status = m.taken
				? ss.link("Sunday School Meeting", m.meeting, __("Attendance taken")) + (m.submitted_on ? ` (${frappe.datetime.str_to_user(m.submitted_on)})` : "") + ". " + __("Change it and Save again.")
				: __("Not taken yet: tick who came, then Save.");
			status += " " + __("Hold a card for late or excused.");
			this.locked = !m.open && !m.past_edit;
			if (m.past_edit) {  // over, but a service admin may still change it: a warning, not a block
				status = `<span class="ss-note warn">${__("Warning: this meeting ended on {0}. You can change its attendance because you are a service admin.",
					[ss.moment(m.ends).format("dddd D MMM, h:mm A")])}</span> ` + status;
			}
			if (this.locked) {
				const at = (t) => ss.moment(t).format("dddd D MMM, h:mm A");
				status = `<span class="ss-note warn">${m.before
					? __("Attendance opens when the meeting starts: {0}.", [at(m.starts)])
					: __("This meeting has ended ({0} to {1}): attendance can only be taken during the meeting.", [at(m.starts), ss.moment(m.ends).format("h:mm A")])}</span>`
					+ (m.taken ? " " + ss.link("Sunday School Meeting", m.meeting, __("Open the meeting")) : "");
			}
			this.$el.find(".ss-status").html(m.people.length ? status : __("No active {0} in this class.", [kind]));
			this.$el.find(".ss-meeting-info").html(m.meeting
				? `<div class="ss-section-title">${__("Lesson")}<md-filled-tonal-button type="button" class="ss-details sm">${__("Edit")}</md-filled-tonal-button></div>
					<div class="ss-rows">${ss.row({ static: true, title: esc(m.lesson_topic || __("No topic yet")),
					sub: m.lesson_leader ? __("Led by {0}", [ss.link("Sunday School Servant", m.lesson_leader, m.lesson_leader_name, true)]) : __("No lesson leader") })}</div>`
				: "");
			this.render();
		}

		render() {
			ss.morph(this.$grid.toggleClass("locked", !!this.locked), (this.people || []).map((p) => ss.card({
				key: p.name, image: p.image, name: p.full_name, on: this.ticked.has(p.name),
				title: esc(p.full_name),  // plain: a tap on the name ticks the card, it doesn't open his page (asked 2026-11-01)
				sub: ((st) => (st && !["Present", "Absent"].includes(st) ? `<span class="ss-badge orange">${esc(__(st))}</span>` : ""))(
					(this.marks[p.name] || {}).status || p.status),
			})).join(""));
			const n = (this.people || []).length;
			const $bar = this.$el.find(".ss-bar").toggleClass("hidden", !n);
			$bar.find(".ss-all, .ss-none, .ss-save").toggle(!this.locked);
			$bar.find(".ss-photo").toggle(!!(this.m && this.m.face_attendance) && !this.locked);
			$bar.find(".ss-save").toggleClass("dirty", !!this.dirty);
			$bar.find(".ss-bar-text").html(__("{0} of {1}", [this.ticked.size, n])
				+ (this.dirty ? `<span class="ss-dirty" title="${__("Not saved")}"></span>` : ""));
		}

		toggle(name) {
			if (this.locked) return;
			this.ticked.has(name) ? this.ticked.delete(name) : this.ticked.add(name);
			this.dirty = true;
			this.render();
		}

		set_all(on) {
			if (this.locked) return;
			this.ticked = new Set(on ? this.people.map((p) => p.name) : []);
			this.dirty = true;
			this.render();
		}

		clear() {
			this.m = null;
			this.locked = false;
			this.marks = {};
			this.dirty = false;
			this.people = [];
			this.ticked = new Set();
			this.$el.find(".ss-status, .ss-meeting-info").html("");
			this.render();
		}

		save(confirmed) {
			const args = this.args();
			if (!args) return;
			if (this.m && this.m.past_edit && !confirmed) {
				return frappe.confirm(__("This meeting is over. Change its attendance anyway?"), () => this.save(true));
			}
			ss.call(TA + "save", { ...args, attended: [...this.ticked], marks: this.marks, faces: this.faces || [] }, { freeze: true }).then((m) => {
				this.show(m);
				frappe.show_alert({ message: __("Attendance saved"), indicator: "green" });
				this.load_dates(this.$el.find(".ss-meeting").val());  // shows it as taken
			});
		}

		// Attendance from a photo: the photo is sent to the server (shrunk here first), which finds the faces and
		// suggests who each is; the servant confirms, which only ticks the cards: Save writes the attendance.
		// The photo is never kept, only numbers describing each confirmed face.
		async photo(file) {
			const args = this.args();
			if (!args || this.locked) return;
			let data;
			try {
				data = await shrink_photo(file);
			} catch (e) {
				return frappe.msgprint(__("This photo can't be read. Choose a JPEG or PNG photo."));
			}
			ss.call(FA + "recognize", { klass: args.klass, date: args.date, start_time: args.start_time, photo: data }, { freeze: true, })
				.then((res) => res && this.review(res));
		}

		review(res) {
			const by_name = (a, b) => a.full_name.localeCompare(b.full_name);
			const people = [...this.people].sort(by_name);
			const rank = { confident: 0, unsure: 1, unknown: 2 };
			const faces = [...res.faces].sort((a, b) => rank[a.state] - rank[b.state] || a.id - b.id);
			if (!faces.length) return frappe.msgprint(__("No faces were found in this photo."));
			const n = (st) => faces.filter((f) => f.state === st).length;
			const pick = {};  // face id → a student, "_no" (not a student) or ""
			faces.forEach((f) => (pick[f.id] = f.state === "confident" ? f.suggestions[0].student : ""));
			const html = `<div class="ss-faces">
				<div class="ss-note">${__("{0} faces: {1} sure, {2} to check, {3} unknown.", [faces.length, n("confident"), n("unsure"), n("unknown")])}</div>
				${faces.map((f) => `<div class="ss-face ${f.state}" data-id="${f.id}">
					<img class="ss-face-crop" src="data:image/jpeg;base64,${f.crop}" alt="">
					<div class="ss-face-who">
						<select class="form-control ss-face-pick"></select>
						<div class="ss-face-sug">${f.suggestions.map((s) => `<button type="button" class="btn btn-xs btn-default ss-face-sg" data-s="${esc(s.student)}">${esc(s.name)}</button>`).join("")}</div>
					</div>
					<div class="ss-face-av"></div>
				</div>`).join("")}</div>`;
			const d = ss.sheet({
				title: __("Who is in the photo?"), html, primary_label: __("Tick them"),
				primary: (v, dlg) => {
					const assign = {};
					Object.entries(pick).forEach(([id, s]) => s && s !== "_no" && (assign[id] = s));
					Object.values(assign).forEach((s) => this.ticked.add(s));
					if (Object.keys(assign).length) {
						(this.faces = this.faces || []).push({ token: res.token, assign });
						this.dirty = true;
						this.render();
					}
					dlg.hide();
					frappe.show_alert({ message: __("{0} students ticked. Press Save to keep them.", [Object.keys(assign).length]), indicator: "green" });
				},
			});
			const draw = () => {
				const used = new Set(Object.values(pick).filter((s) => s && s !== "_no"));
				d.$wrapper.find(".ss-face").each((_, el) => {
					const id = $(el).data("id");
					const opts = [`<option value="">${esc(__("Who is this?"))}</option>`, `<option value="_no">${esc(__("Not a student"))}</option>`]
						.concat(people.filter((p) => !used.has(p.name) || p.name === pick[id])
							.map((p) => `<option value="${esc(p.name)}">${esc(p.full_name)}</option>`));
					$(el).find(".ss-face-pick").html(opts.join("")).val(pick[id]);
					const p = this.people.find((x) => x.name === pick[id]);
					$(el).find(".ss-face-av").html(p ? ss.avatar(p.image, p.full_name, 44) : "");
					$(el).find(".ss-face-sg").each((__i, b) => $(b).toggle(!used.has($(b).data("s")) || pick[id] === $(b).data("s")));
				});
			};
			d.$wrapper.on("change", ".ss-face-pick", (e) => { pick[$(e.target).closest(".ss-face").data("id")] = e.target.value; draw(); });
			d.$wrapper.on("click", ".ss-face-sg", (e) => { pick[$(e.target).closest(".ss-face").data("id")] = $(e.target).data("s"); draw(); });
			draw();
		}

		// came, late, absent or excused, and why (a doctor's note, a trip…)
		mark(name) {
			if (this.locked) return;
			const p = this.people.find((x) => x.name === name);
			const now = this.marks[name] || { status: p.status || (this.ticked.has(name) ? "Present" : "Absent"), reason: p.reason };
			ss.sheet({
				title: p.full_name,
				fields: [
					{ fieldname: "status", fieldtype: "Chips", label: __("Attendance"), reqd: 1, default: now.status, options: STATUSES },
					{ fieldname: "reason", fieldtype: "Data", label: __("Why"), default: now.reason },
				],
				primary_label: __("Save"),
				...(this.m.face_attendance && this.kind.get() !== "Servants" ? {
					secondary_label: __("Forget his face"),
					secondary: (v, d) => frappe.confirm(__("Forget what the system knows of {0}'s face? It learns it again from the next photos.", [p.full_name]), () =>
						ss.call(FA + "forget", { klass: this.klass, student: name }).then(() => { d.hide(); frappe.show_alert({ message: __("Forgotten"), indicator: "green" }); })),
				} : {}),
				primary: (v, d) => {
					this.marks[name] = { status: v.status, reason: v.reason };
					ATTENDED.includes(v.status) ? this.ticked.add(name) : this.ticked.delete(name);
					this.dirty = true;
					d.hide();
					this.render();
				},
			});
		}

		// the meeting's lesson: topic, who leads it, remarks
		details() {
			const m = this.m;
			ss.sheet({
				title: __("Lesson"),
				fields: [
					{ fieldname: "lesson_topic", fieldtype: "Data", label: __("Lesson topic"), default: m.lesson_topic },
					{ fieldname: "lesson_leader", fieldtype: "Link", options: "Sunday School Servant", label: __("Lesson leader"),
					  default: m.lesson_leader, read_only: !m.can_assign_leader,
					  get_query: () => ({ query: "coptic_sunday_school.queries.servants_of_class", filters: { class: this.klass } }) },
					{ fieldname: "remarks", fieldtype: "Small Text", label: __("Remarks"), default: m.remarks },
				],
				primary_label: __("Save"),
				primary: (v, d) => ss.call("coptic_sunday_school.hub.save_meeting", { meeting: m.meeting, ...v,
					lesson_leader: m.can_assign_leader ? v.lesson_leader || "" : undefined }, { btn: d.get_primary_btn() })
					.then(() => { d.hide(); frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.reload(); }),
			});
		}
	};

	// ---------------------------------------------------------------------------------------------------------
	// Lesson leaders and follow-up: the class's servants in turn order (the first leads the next meeting) with
	// the upcoming meetings each one leads, from the service's Meeting Days, and the students each one follows
	// up. Drag rows to change the order, tick students for each servant, then Save. Class form tab + hub tab.
	const ROTATION = "coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation.";

	ss.LessonLeaders = class {
		constructor({ parent, klass }) {
			this.$el = $(`<div class="ss-leaders"></div>`).appendTo(parent);
			this.klass = klass;
			this.open = {};  // servants whose follow-up students are showing
			this.load();
		}

		load() {
			ss.call(ROTATION + "get_lesson_leaders", { klass: this.klass }).then((m) => m && this.take(m));
		}

		take(m) {
			this.m = m;
			this.order = m.servants.map((s) => s.servant);
			this.followups = Object.fromEntries(m.servants.map((s) => [s.servant, [...s.students]]));
			this.order_changed = this.followups_changed = false;
			this.render();
		}

		render() {
			const m = this.m;
			const by = Object.fromEntries(m.servants.map((s) => [s.servant, s]));
			const students = Object.fromEntries(m.students.map((s) => [s.student, s]));
			const day = (d) => ss.moment(d).format("ddd D MMM");
			const cols = m.columns || 1;
			const rows = this.order.map((name, i) => {
				const s = by[name];
				// the dates follow the saved order; after a drag they show again once saved
				const dates = this.order_changed ? `<span class="ss-note">${__("Save to see the new dates")}</span>`
					: s.dates.length ? s.dates.slice(0, 1).map((d, j) => {  // only the next meeting he leads
						const pill = `<span class="indicator-pill ${i < cols && j === 0 ? "green" : "gray"}">${day(d)}</span>`;
						return s.meetings[d] ? `<a href="/desk/sunday-school-meeting/${encodeURIComponent(s.meetings[d])}">${pill}</a>` : pill;
					}).join("") : "—";
				const n = this.followups[name].length;
				const count = n === 1 ? __("1 student") : __("{0} students", [n]);
					const excuse = m.excuse && m.excuse.can_excuse && m.excuse.me === name
						? `<md-filled-button type="button" class="ss-excuse sm" style="--md-filled-button-container-color:#ba1a1a;--md-filled-button-label-text-color:#fff">${__("Excuse")}</md-filled-button> ` : "";
					// the leader of the next meeting ticks what he prepared; the others only read it
					const undo = m.excuse && m.excuse.can_undo && m.excuse.undo_servant === name
						? `<md-filled-button type="button" class="ss-undo-excuse sm" style="--md-filled-button-container-color:#5c5c5c;--md-filled-button-label-text-color:#fff">${__("Undo")}</md-filled-button>` : "";
					const pr = m.prep && m.prep.leader === name ? m.prep : null;
					const undo_btn = (what) => `<md-filled-tonal-button type="button" class="ss-prep-undo sm" data-what="${what}">${__("Undo")}</md-filled-tonal-button>`;
					const done = (t, what) => `<span class="ss-prep-done">✓ ${t}</span>${pr.can_tick ? undo_btn(what) : ""}`;
					const prep = !pr || !(pr.can_tick || pr.prepared || pr.aid_prepared) ? "" : `<div class="ss-prep-box">${pr.can_tick
						? (pr.prepared ? done(__("Lesson prepared"), "lesson") : `<md-filled-button type="button" class="ss-prep-lesson sm" style="--md-filled-button-container-color:#1a5fb4;--md-filled-button-label-text-color:#fff">${__("Lesson prepared")}</md-filled-button>`)
						+ (pr.aid_prepared ? done(__("Visual aid prepared") + (pr.aid ? ": " + esc(pr.aid) : ""), "aid") : `<md-filled-button type="button" class="ss-prep-aid sm" style="--md-filled-button-container-color:#b35a00;--md-filled-button-label-text-color:#fff">${__("Visual aid prepared")}</md-filled-button>`)
						: (pr.prepared ? done(__("Lesson prepared")) : "") + (pr.aid_prepared ? done(__("Visual aid prepared") + (pr.aid ? ": " + esc(pr.aid) : "")) : "")}</div>`;
					return ss.row({
						key: name, static: true, image: s.image, name: s.full_name,
					lead: `<span class="ss-handle">${m.can_order && this.order.length > 1 ? frappe.utils.icon("drag", "sm") : Math.floor(i / cols) + 1}</span>`,
					title: `${i ? "" : "<b>"}${ss.link("Sunday School Servant", name, s.full_name)}${i ? "" : "</b>"}`,
						sub: `<div class="ss-pills">${dates}</div>`,
						end: `<div class="ss-row-btns">${excuse}${undo}${m.can_followup ? `<md-filled-button type="button" class="ss-follow sm" style="--md-filled-button-container-color:#00677d;--md-filled-button-label-text-color:#fff">${n ? count : __("Choose students")}</md-filled-button>`
							: `<span class="ss-note">${n ? count : "—"}</span>`}</div>`,
					}) + prep + (!m.can_followup && n ? `<div class="ss-note ss-fu-list" data-for="${ss.esc(name)}" style="padding:0 16px 8px 56px;${this.open[name] ? "" : "display:none"}">${this.followups[name].map((st) => {
					const x = students[st] || {};
					return ss.link("Sunday School Student", st, x.full_name || st);
				}).join(" · ")}</div>` : "");
			}).join("");
			const dirty = this.order_changed || this.followups_changed;
				const ask = m.excuse && m.excuse.open;
				const STATE = { Waiting: __("not asked yet"), Asked: __("asked"), Accepted: __("accepted"), Refused: __("refused"), Closed: __("closed") };
				this.$el.html(`${m.has_schedule ? "" : `<p class="ss-note warn">${__("The service has no meeting days yet, so no dates are shown.")}</p>`}
					${ask ? `<div class="ss-excuse-note"><b>${__("{0} excused from the next meeting.", [esc(ask.excused)])}</b><br>
						${ask.asks.map((a) => `${esc(a.full_name)}: ${STATE[a.state] || a.state}`).join(" · ")}</div>` : ""}
				<div class="ss-rows">${rows || ss.empty(__("No servants serve in this class yet."))}</div>
				<p class="ss-note">${m.can_order && this.order.length > 1
					? __("Drag a row to change the order. The first servant leads the next meeting, then each in turn.")
					: __("The first servant leads the next meeting, then each in turn.")}</p>
				<div class="ss-bar ${dirty ? "" : "hidden"}">
					<span class="ss-bar-text"><span class="ss-note warn">${__("Not saved")}</span></span>
					<md-filled-tonal-button type="button" class="ss-undo sm">${__("Discard")}</md-filled-tonal-button>
					<md-filled-button type="button" class="ss-save sm">${__("Save")}</md-filled-button>
				</div>`);
			// servants who lead the same meeting are one joined card in their own color (a different color for each group)
			if (cols > 1) {
				const COLORS = [[26, 127, 75], [0, 103, 125], [179, 90, 0], [120, 70, 160]];
				const rowsEl = this.$el.find(".ss-row[data-key]");
				rowsEl.each((i, r) => {
					const g = Math.floor(i / cols), [R, G, B] = COLORS[g % COLORS.length];
					const first = i % cols === 0, last = i % cols === cols - 1 || i === rowsEl.length - 1;
					$(r).css({
						"border-inline-start": `6px solid rgb(${R},${G},${B})`,
						background: `rgba(${R},${G},${B},.14)`,
						"border-radius": `${first ? 14 : 0}px ${first ? 14 : 0}px ${last ? 14 : 0}px ${last ? 14 : 0}px`,
						"border-bottom": last ? "" : `1px dashed rgba(${R},${G},${B},.45)`,
						"margin-top": first && i ? "12px" : "0",
					});
				});
			}
			// tapping a servant's row shows (or hides) the students he follows up, when they can't be edited here
			if (!m.can_followup) this.$el.find(".ss-row[data-key]").css("cursor", "pointer").on("click", (e) => {
				if ($(e.target).closest("a, button, .ss-handle").length) return;
				const key = $(e.currentTarget).attr("data-key");
				this.open[key] = !this.open[key];
				this.$el.find(".ss-fu-list").filter((i, x) => $(x).attr("data-for") === key).toggle(!!this.open[key]);
			});
				this.$el.find(".ss-excuse").on("click", () => ss.confirm({
					title: __("Excuse from leading the next meeting?"),
					message: __("The class supervisor is told, and the next servants are asked in turn to lead it instead of you."),
					yes: __("Excuse"), danger: true,
				}).then((ok) => ok && ss.call(EXCUSE + "excuse", { klass: this.klass }, { freeze: true }).then(() => {
					frappe.show_alert({ message: __("The next servants are being asked."), indicator: "orange" });
					this.load();
				})));
				this.$el.find(".ss-undo-excuse").on("click", () => ss.confirm({
						title: __("Take the lead again?"),
						message: __("You will lead the next meeting again, and the servants who were asked are told."),
						yes: __("Undo"),
					}).then((ok) => ok && ss.call(EXCUSE + "undo", { klass: this.klass }, { freeze: true }).then(() => {
						frappe.show_alert({ message: __("You lead the next meeting again."), indicator: "green" });
						this.load();
					})));
					const PREP = "coptic_sunday_school.follow_up.lesson_prep.set_prepared";
				this.$el.find(".ss-prep-lesson").on("click", (e) => ss.call(PREP, { klass: this.klass, what: "lesson" }, { btn: $(e.currentTarget) }).then(() => {
					frappe.show_alert({ message: __("The supervisors were told."), indicator: "green" });
					this.load();
				}));
				this.$el.find(".ss-prep-aid").on("click", () => ss.prep_aid(this.klass, () => this.load()));
					this.$el.find(".ss-prep-undo").on("click", (e) => ss.call(PREP.replace("set_prepared", "unset_prepared"),
						{ klass: this.klass, what: $(e.currentTarget).attr("data-what") }, { btn: $(e.currentTarget) }).then(() => this.load()));
					this.$el.find(".ss-follow").on("click", (e) => this.pick($(e.currentTarget).closest(".ss-row").attr("data-key")));
			this.$el.find(".ss-save").on("click", () => this.save());
			this.$el.find(".ss-undo").on("click", () => this.load());
			if (!m.can_order || this.order.length < 2) return;
			new Sortable(this.$el.find(".ss-rows")[0], {
				handle: ".ss-handle",
				draggable: ".ss-row",
				animation: 150,
				onEnd: (e) => {
					if (e.oldIndex === e.newIndex) return;
					this.order = this.$el.find(".ss-row").map((i, r) => $(r).attr("data-key")).get();
					this.order_changed = true;
					this.render();
				},
			});
		}

		// tick the students this servant follows up; one taken by another servant moves to him on Save
		pick(servant) {
			const m = this.m;
			const names = Object.fromEntries(m.servants.map((s) => [s.servant, s.full_name]));
			const owner = {};
			for (const [sv, list] of Object.entries(this.followups)) for (const s of list) owner[s] = sv;
			const items = m.students.map((s) => {
				const other = owner[s.student] && owner[s.student] !== servant ? owner[s.student] : null;
				return `<label class="ss-row" style="margin:0">
					<input type="checkbox" value="${esc(s.student)}" ${owner[s.student] === servant ? "checked" : ""} style="width:20px;height:20px;margin:0">
					${ss.avatar(s.image, s.full_name, 36)}
					<span class="ss-row-main">${ss.link("Sunday School Student", s.student, s.full_name, true)}
						${other ? `<div class="ss-row-sub">${__("with {0}", [ss.link("Sunday School Servant", other, names[other], true)])}</div>` : ""}</span>
				</label>`;
			}).join("");
			const d = ss.sheet({
				title: __("Students {0} follows up", [names[servant]]),
				html: items ? `<p class="ss-note">${__("Ticking a student who is with another servant moves him here.")}</p><div class="ss-rows">${items}</div>`
					: ss.empty(__("No active students in this class.")),
				primary_label: __("Save"),
				primary: () => {
					const ticked = d.$wrapper.find("input[type=checkbox]:checked").map((i, x) => x.value).get();
					for (const sv of Object.keys(this.followups)) {
						this.followups[sv] = sv === servant ? ticked : this.followups[sv].filter((s) => !ticked.includes(s));
					}
					d.hide();
					// saved at once (asked for on 2026-12-05): the outer Save is only for the order the servants lead in
					const pending = this.order_changed ? [...this.order] : null;
					ss.call(ROTATION + "save_class_servants", { klass: this.klass, followups: this.followups }, { freeze: true }).then((m) => {
						frappe.show_alert({ message: __("Saved"), indicator: "green" });
						this.take(m);
						if (pending) { this.order = pending; this.order_changed = true; this.render(); }
					});
				},
			});
			// a name opens the student (in a new tab, so the ticks here stay) without ticking him
			ss.guard_links(d.$wrapper);
		}

		save() {
			const args = { klass: this.klass };
			if (this.order_changed) args.order = this.order;
			if (this.followups_changed) args.followups = this.followups;
			ss.call(ROTATION + "save_class_servants", args, { freeze: true }).then((m) => {
				frappe.show_alert({ message: __("Saved"), indicator: "green" });
				this.take(m);
			});
		}
	};

	// ---------------------------------------------------------------------------------------------------------
	// Connections tab, Stats: the indicators stacked on the left, a box per competition on the right with its
	// standings, this record in blue. Only the latest call draws (a quick revisit can start two).
	// A form whose Activity and Stats are fields (the Student's: gen_doctypes.dashboard_blocks) draws them there, so
	// Customize Form can move or hide each; Frappe's own links follow them when they share its tab, as before.
	const block = (frm, fieldname) => frm.fields_dict[fieldname] && frm.fields_dict[fieldname].$wrapper;
	// Frappe's links go into the links field; without one, after Activity and Stats when they share its tab
	const links_after_blocks = (frm) => {
		const $dash = frm.layout.wrapper.find(".form-dashboard").first();
		const $links = block(frm, "links_html");
		if ($links) {
			if (!$dash.parent().is($links)) $links.append($dash);
			return;
		}
		const tab = $dash.closest(".tab-pane")[0];
		const mine = ["sb_activity", "sb_stats"].map((k) => frm.fields_dict[k] && $(frm.fields_dict[k].wrapper))
			.filter(($s) => $s && $s.closest(".tab-pane")[0] === tab);
		if (tab && mine.length) $dash.insertAfter(mine[mine.length - 1]);
	};
	// the Activity: one square per scheduled meeting day of the last year (his service's Meeting Days), by month;
	// data: [[date, 1 attended | 0 absent | null nothing recorded]]. On a form without an Activity field it
	// goes into the form's dashboard (the Servant's).
	// `labels` ({yes, no, none, empty}) names the states for other heatmaps (the follow-ups); a third entry per day
	// lists who did it, for the tooltip
	ss.show_activity = (frm, data, message, labels, field) => {
		const t = Object.assign({ yes: __("Attended"), no: __("Absent"), none: __("Nothing recorded"),
			empty: __("The service has no meeting days yet.") }, labels);
		let $w = block(frm, field || "activity_html");
		if ($w) links_after_blocks(frm);
		else {
			frm._activity_section && frm._activity_section.remove();
			frm._activity_section = $w = $(`<div class="ss-activity-section"></div>`).appendTo(frm.dashboard.wrapper || frm.dashboard.parent);
		}
		const months = [];
		for (const [day, state, who] of data || []) {
			const m = moment(day);
			let g = months[months.length - 1];
			if (!g || g.key !== m.format("YYYY-MM")) months.push((g = { key: m.format("YYYY-MM"), label: m.format("MMM"), days: [] }));
			g.days.push(`<span class="ss-act-day ${state === 1 ? "yes" : state === 0 ? "no" : ""}" title="${m.format("ddd D MMM YYYY")} · ${
				frappe.utils.escape_html(state === 1 ? t.yes : state === 0 ? t.no : t.none)}${
				who && who.length ? " · " + frappe.utils.escape_html(who.join(", ")) : ""}"></span>`);
		}
		$w.html(`<div class="text-muted small heatmap-message">${frappe.utils.escape_html(message || "")}</div>
			<div class="ss-heatmap-scroll"><div class="ss-act-days">${months.map((g) =>
			`<div class="ss-month"><div class="ss-month-name">${g.label}</div><div class="ss-month-days">${g.days.join("")}</div></div>`).join("")
			|| `<p class="ss-note">${t.empty}</p>`}</div></div>`);
	};
	// the indicators, one under another; each {label (html), color, open}
	ss.show_stats = (frm, stats) => {
		const $w = block(frm, "stats_html");
		if (!$w) {
			for (const s of stats) {
				const $i = frm.dashboard.add_indicator(s.label, s.color);
				if (s.open) $i.css("cursor", "pointer").on("click", s.open);
			}
			return;
		}
		links_after_blocks(frm);
		$w.html(stats.map((s) => `<div class="ss-stat"><span class="indicator ${s.color}"${s.open ? ' style="cursor:pointer"' : ""}>${s.label}</span></div>`).join(""));
		$w.find(".ss-stat").each((i, el) => stats[i].open && $(el).find(".indicator").on("click", stats[i].open));
	};

	ss.show_competitions = (frm) => {
		const call = (frm._competitions_call = (frm._competitions_call || 0) + 1);
		const $field = block(frm, "competitions_html");
		if ($field) $field.empty();
		const clear = () => frm.dashboard.stats_area_row && frm.dashboard.stats_area_row.parent().find(".ss-competitions").remove();
		clear();
		frappe.call("coptic_sunday_school.communication.doctype.class_competition.class_competition.get_competitions",
			{ doctype: frm.doctype, name: frm.doc.name }).then(({ message: list }) => {
			if (call !== frm._competitions_call || !list || !list.length) return;
			const unit = { "Attendance rate": "%", "Follow-up completion": "%" };
			const color = { Active: "green", Upcoming: "blue", Completed: "gray" };
			const boxes = list.map((c) => {
				const rows = c.rows.map((r) => `<div style="display:flex;gap:6px;padding:3px 6px;border-radius:6px;${r.mine
					? "background:var(--blue-50, var(--bg-blue));color:var(--blue-600, var(--text-on-blue));font-weight:600" : ""}">
					<span style="min-width:1.6em">${r.rank}</span>
					<bdi style="flex:1">${ss.link(r.doctype, r.name, r.title)}</bdi>
					<span>${r.score}${unit[c.metric] || ""}</span></div>`).join("");
				return `<div style="width:260px;max-width:100%"><div style="border:1px solid var(--border-color);border-radius:8px;padding:10px;height:100%">
					<div style="display:flex;justify-content:space-between;gap:6px;align-items:center;margin-bottom:2px">
						<b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${ss.link("Class Competition", c.name, c.title)}</b>
						<span class="indicator-pill ${color[c.status] || "gray"}">${__(c.status)}</span></div>
					<div class="text-muted small" style="margin-bottom:6px">${__(c.metric)}${c.kind === "Servant" ? " · " + __("servants") : ""} · ${frappe.datetime.str_to_user(c.end_date)}</div>
					${rows || `<span class="text-muted small">${__("No standings yet")}</span>`}
				</div></div>`;
			}).join("");
			if ($field) {
				$field.html(`<div class="ss-competitions" style="display:flex;gap:12px;flex-wrap:wrap;justify-content:flex-end">${boxes}</div>`);
				return;
			}
			const row = frm.dashboard.stats_area_row;
			frm.dashboard.stats_area.show();
			clear();
			if (!row.parent().hasClass("ss-stats")) {
				// once per form: indicators (they keep arriving in `row`) on the left, one under another; boxes on the right
				row.wrap(`<div class="ss-stats" style="display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap"></div>`);
				row.css({ flex: "1 1 280px", margin: 0 }).addClass("ss-stack");
				if (!$("#ss-stack-style").length) {
					$("head").append(`<style id="ss-stack-style">.ss-stack > [class*="col-"] { flex: 0 0 100%; max-width: 100%; margin-bottom: 6px; }</style>`);
				}
			}
			row.after(`<div class="ss-competitions" style="display:flex;gap:12px;flex-wrap:wrap;justify-content:flex-end">${boxes}</div>`);
		});
	};
	// a photo opens large on top of whatever is open (a list, a card, a sheet); tap or Esc closes it. Caught before
	// the row or card under it, so the photo doesn't also open the record.
	const close_photo = () => $(".ss-lightbox").remove();
	document.addEventListener("click", (e) => {
		const img = e.target;
		if (!(img.tagName === "IMG" && img.classList.contains("ss-avatar"))) return;
		e.preventDefault();
		e.stopPropagation();
		close_photo();
		$(`<div class="ss-lightbox" role="dialog" aria-label="${ss.esc(img.dataset.name || "")}"><img src="${ss.esc(img.currentSrc || img.src)}" alt=""></div>`)
			.on("click", close_photo).appendTo(document.body);
	}, true);
	document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $(".ss-lightbox").length) { close_photo(); e.stopPropagation(); } }, true);
	// a photo that fails to load shows the initials instead
	document.addEventListener("error", (e) => {
		const img = e.target;
		if (img.tagName === "IMG" && img.classList.contains("ss-avatar")) {
			img.outerHTML = ss.avatar(null, img.dataset.name, parseInt(img.style.width) || 44);
		}
	}, true);

	// Adding through Frappe's raw form is the SS Administrator's; everyone else adds through the easy screens.
	// frappe.new_doc is behind the list's "+ Add", a Link's "Create a new …" and the Connections' "+"; a typed
	// …/new URL is caught when the form loads. Editing an existing record in its form stays open to all.
	const EASY_NEW = {
		"Sunday School Student": "students", "Points Transaction": "points",
		"Class Points": "points", "Follow-up Review": "followup", "Sunday School Announcement": "news",
		"Sunday School Meeting": "attendance", "Meeting Student Attendance": "attendance",
		"Meeting Servant Attendance": "attendance", "Church": "structure", "Sunday School Service": "structure",
		"Sunday School Class": "structure",
		"SS Academic Year": "structure", "Governorate": "structure", "Diocese": "structure", "Grade": "structure",
		"Class Competition": "structure", "Sunday School Servant": "leaders", "Servant Assignment": "leaders",
		"Lesson Leader Rotation": "rota", "Student Enrollment": "students", "Student Enrollment Tool": "students",
		"Follow-up Assignment": "followup",
	};
	ss.raw_forms = () => frappe.user.has_role(["SS Administrator", "System Manager", "Administrator"]);
	ss.easy_new = (doctype, opts = {}) => {
		const tab = EASY_NEW[doctype];
		const klass = (opts.values || {}).class || ss.store("class") || "-";
		const route = tab === "structure" ? ["church-structure"] : ["my-class", klass, tab];
		frappe.route_options = null;
		// from a Link on a form with unsaved edits: the easy screen opens in a new tab
		if (!opts.replace && frappe.get_route()[0] === "Form" && window.cur_frm && cur_frm.is_dirty()) {
			return window.open(`/desk/${route.map(encodeURIComponent).join("/")}?ss_new=${encodeURIComponent(doctype)}`);
		}
		ss._new = doctype;
		if (location.hash) history.replaceState(history.state, "", location.pathname + location.search);  // the form's #tab
		frappe.set_route(...route);
	};
	// the record the user set out to add, taken once by the screen that adds it
	ss.take_new = () => {
		const url = new URLSearchParams(location.search).get("ss_new");
		const doctype = ss._new || url;
		ss._new = null;
		if (url) history.replaceState(history.state, "", location.pathname);
		return doctype;
	};
	const new_doc = frappe.new_doc;
	frappe.new_doc = function (doctype, opts, ...rest) {
		if (!EASY_NEW[doctype] || ss.raw_forms()) return new_doc.call(this, doctype, opts, ...rest);
		ss.easy_new(doctype, { values: { ...(frappe.route_options || {}), ...(opts || {}) } });
		return Promise.resolve();
	};
	// ---- forgiving search (the same rules as fuzzy.py): every typed word matches a word of the text loosely ----
	const AR = [[/[\u064B-\u0670\u0640]/g, ""], [/[أإآٱ]/g, "ا"], [/ة/g, "ه"], [/ي(?![\u0620-\u064A])/g, "ى"]];
	const norm = (t) => AR.reduce((x, [re, to]) => x.replace(re, to), String(t || ""))
		.replace(/[٠-٩]/g, (d) => "٠١٢٣٤٥٦٧٨٩".indexOf(d)).toLowerCase();
	const words = (t) => norm(t).split(/[^\p{L}\p{N}@.+]+/u).filter(Boolean);
	const subsequence = (q, t) => { let i = 0; for (const c of t) if (c === q[i]) i++; return i === q.length; };
	const distance = (a, b, cap) => {
		if (Math.abs(a.length - b.length) > cap) return cap + 1;
		let prev = [...Array(b.length + 1).keys()];
		for (let i = 1; i <= a.length; i++) {
			const cur = [i];
			for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] !== b[j - 1]));
			if (Math.min(...cur) > cap) return cap + 1;
			prev = cur;
		}
		return prev[b.length];
	};
	const word_score = (q, t) => {
		if (q === t) return 1;
		if (t.startsWith(q)) return 0.9;
		if (t.includes(q)) return q.length > 1 ? 0.8 : 0;
		if (q.length < 2) return 0;
		if (q.length >= 0.6 * t.length && t.slice(0, 2).includes(q[0]) && subsequence(q, t)) return 0.65;
		if (q.length >= 3) {
			const cap = q.length <= 4 ? 1 : 2;
			if (distance(q, t, cap) <= cap || (t.length > q.length && distance(q, t.slice(0, q.length), 1) <= 1)) return 0.5;
		}
		return 0;
	};
	// 0 when `text` doesn't match `query`, else how well (up to 1); an empty query matches everything
	ss.fuzzy = (query, text) => {
		const qs = words(query);
		if (!qs.length) return 1;
		const ts = words(text), flat = norm(text);
		let total = 0;
		for (const q of qs) {
			let best = Math.max(0, ...ts.map((t) => word_score(q, t)));
			if (!best && /^\d{3,}$/.test(q) && flat.includes(q)) best = 0.8;
			if (!best) return 0;
			total += best;
		}
		return total / qs.length;
	};
	// rows whose text matches, best first
	ss.fuzzy_filter = (query, rows, text) => {
		if (!words(query).length) return rows;
		return rows.map((r) => [ss.fuzzy(query, text(r)), r]).filter(([s]) => s).sort((a, b) => b[0] - a[0]).map(([, r]) => r);
	};

	// the desk's list views: a "like" search on a record's name or search fields is fuzzy for our doctypes; the
	// names matching (fuzzy.search, which keeps permissions) replace it, best first
	const patch_lists = () => {
		const Base = frappe.views && frappe.views.BaseList;
		if (!Base || Base.prototype._ss_fuzzy) return;
		Base.prototype._ss_fuzzy = true;
		const searched = (list) => {
			const meta = frappe.get_meta(list.doctype) || {};
			const fields = ["name", meta.title_field, ...(meta.search_fields || "").split(",").map((f) => f.trim())].filter(Boolean);
			return (list.filter_area ? list.filter_area.get() : []).filter((f) => f[0] === list.doctype && f[2] === "like"
				&& fields.includes(f[1]) && String(f[3] || "").replace(/%/g, "").trim());
		};
		const get_filters = Base.prototype.get_filters_for_args;
		Base.prototype.get_filters_for_args = function () {
			const filters = get_filters.call(this);
			const f = this._ss_found;
			if (!f || !f.names || !Array.isArray(filters)) return filters;
			return [...filters.filter((x) => !(x[0] === this.doctype && x[2] === "like" && f.fields.includes(x[1]))),
				[this.doctype, "name", "in", f.names.length ? f.names : [""]]];
		};
		const refresh = Base.prototype.refresh;
		Base.prototype.refresh = function (...args) {
			const likes = searched(this);
			const txt = likes.map((f) => String(f[3]).replace(/%/g, " ")).join(" ").trim();
			if (!txt) { this._ss_found = null; return refresh.apply(this, args); }
			if (this._ss_found && this._ss_found.txt === txt) return refresh.apply(this, args);
			return frappe.xcall("coptic_sunday_school.fuzzy.search", { doctype: this.doctype, txt }).then((names) => {
				this._ss_found = names ? { txt, names, fields: likes.map((f) => f[1]) } : null;
				return refresh.apply(this, args);
			});
		};
	};
	patch_lists();
	$(document).on("page-change", patch_lists);

	// فصلى is the app's main page (2026-11-02): the Sunday School workspace (the app's tile, the sidebar's title, a
	// user's default workspace) opens it instead
	const to_my_class = () => {
		const r = frappe.get_route();
		if (r[0] === "Workspaces" && r[1] === "Sunday School") {
			frappe.route_flags.replace_route = true;
			frappe.set_route("my-class");
		}
	};
	frappe.router && frappe.router.on && frappe.router.on("change", to_my_class);
	$(document).on("page-change", to_my_class);

	// The sidebar shows only the three pages (2026-11-02), so it no longer claims the app's forms and lists, and
	// Frappe would open one reached by its URL in its module's own sidebar (People, Attendance…): every shell of
	// this app is the Sunday School one instead.
	const HOME_SHELL = "Sunday School";
	const patch_sidebar = () => {
		const sb = frappe.app && frappe.app.sidebar;
		if (!sb || sb._ss_shell || !frappe.boot.module_sidebars || !frappe.boot.module_sidebars[HOME_SHELL]) return;
		const ours = (shell) => shell && shell !== HOME_SHELL && (frappe.boot.module_sidebars[shell] || {}).app === "coptic_sunday_school";
		const shell_for_route = sb.shell_for_route.bind(sb);
		sb.shell_for_route = (route) => {
			const shell = shell_for_route(route);
			return ours(shell) ? HOME_SHELL : shell;
		};
		sb._ss_shell = true;
		if (ours(sb.current_module)) sb.set_workspace_sidebar();
	};
	$(document).on("page-change", patch_sidebar);
	frappe.after_ajax && frappe.after_ajax(patch_sidebar);

	// a user picks his language on his first sign-in, Arabic already chosen (language.py); written in both
	// languages since he hasn't chosen yet
	const choose_language = () => {
		if (!frappe.boot?.ss_choose_language || ss._language_asked) return;
		ss._language_asked = true;
		let lang = "ar";
		const d = new frappe.ui.Dialog({
			title: "اختر اللغه · Choose your language",
			fields: [{ fieldtype: "HTML", fieldname: "langs" }],
			primary_action_label: "متابعه · Continue",
			primary_action() {
				d.get_primary_btn().prop("disabled", true);
				frappe.call({ method: "coptic_sunday_school.language.choose_language", args: { language: lang }, type: "POST",
					callback: () => location.reload(), error: () => d.get_primary_btn().prop("disabled", false) });
			},
		});
		const $langs = $(`<div class="ss-langs">${[["ar", "العربيه"], ["en", "English"]].map(([k, label]) =>
			`<button type="button" class="ss-lang${k === lang ? " on" : ""}" data-lang="${k}" lang="${k}">${label}</button>`).join("")}</div>`);
		$langs.on("click", ".ss-lang", (e) => {
			lang = e.currentTarget.dataset.lang;
			$langs.find(".ss-lang").removeClass("on");
			$(e.currentTarget).addClass("on");
		});
		d.fields_dict.langs.$wrapper.append($langs);
		d.no_cancel();
		d.show();
	};
	frappe.after_ajax && frappe.after_ajax(choose_language);

	// (the form code loads later than this file, so its global event rather than frappe.ui.form.on)
	$(document).on("form-refresh", (e, frm) => {
		if (EASY_NEW[frm.doctype] && frm.is_new() && !frm.doc.amended_from && !ss.raw_forms()) {
			ss.easy_new(frm.doctype, { replace: true, values: frm.doc });
		}
	});
})();

// Pull to refresh in the phone app (ss_offline.js): the screen on show loads its data again in place, without reloading
// the page (asked for on 2026-11-03: no blinking). Each of our pages has refresh(); Frappe's form, list and report have
// their own. False: a screen that cannot, which is then loaded again whole.
ss.refresh_page = () => {
	const w = frappe.container && frappe.container.page;
	const own = w && (w.hub || w.people || w.tree || w.report || w.me);
	if (own && own.refresh) return own.refresh(), true;
	const [view] = frappe.get_route();
	if (view === "Form" && window.cur_frm) return cur_frm.is_new() || cur_frm.is_dirty() || cur_frm.reload_doc(), true;
	if (view === "List" && window.cur_list) return cur_list.refresh(), true;
	if (view === "query-report" && frappe.query_report) return frappe.query_report.refresh(), true;
	return false;
};
// once what was asked of the server has come back (at least `min` ms, at most 10 s)
ss.idle = (min = 400) => new Promise((ok) => {
	const start = Date.now();
	const tick = () => ((!window.jQuery || !jQuery.active) && Date.now() - start >= min) || Date.now() - start > 10000 ? ok() : setTimeout(tick, 60);
	setTimeout(tick, 60);
});

// A sheet pulled down closes, as a phone's own sheets do: by its top, or by its content once that is scrolled to the
// top. Our sheets on any phone, and in the phone app every dialog (they are all sheets there: ss_offline.js). One that
// may not be closed (Frappe's static dialogs, no ×) springs back. (asked for on 2026-11-03)
(() => {
	let drag = null;
	const sheet_of = (el) => {
		const m = el.closest && el.closest(".modal.show");
		if (!m || !window.matchMedia("(max-width: 767px)").matches) return null;
		return m.classList.contains("ss-sheet") || document.documentElement.classList.contains("ss-in-app") ? m : null;
	};
	// something between the finger and the sheet that is scrolled down, or scrolls sideways: it scrolls, not the sheet
	const scrolled_between = (el, m) => {
		for (; el && el !== m; el = el.parentElement) if (el.scrollTop > 0) return true;
		return false;
	};
	// the new announcement (my_class.js announce_sheet) is a sheet of its own, not a dialog, and closes the same way
	// (asked for on 2026-11-05); a field being typed in scrolls its own text instead
	const compose_of = (el) => {
		const c = el.closest && el.closest(".ss-compose");
		return c && c.ss_close ? c : null;
	};
	document.addEventListener("touchstart", (e) => {
		drag = null;
		if (e.touches.length !== 1) return;
		const t = e.touches[0];
		const c = compose_of(e.target);
		if (c) {
			const field = e.target.closest("input, textarea, select");
			if (field && field === document.activeElement) return;
			drag = { m: c, dialog: c, compose: true, x: t.clientX, y: t.clientY, at: Date.now(), dy: 0, on: false, target: e.target };
			return;
		}
		const m = sheet_of(e.target);
		if (!m || e.target.closest("input, textarea, select, [contenteditable], .ss-heatmap-scroll, .awesomplete")) return;
		drag = { m, dialog: m.querySelector(".modal-dialog"), x: t.clientX, y: t.clientY, at: Date.now(), dy: 0, on: false, target: e.target };
	}, { passive: true });
	document.addEventListener("touchmove", (e) => {
		if (!drag) return;
		const t = e.touches[0];
		const dx = t.clientX - drag.x, dy = t.clientY - drag.y;
		if (!drag.on) {
			if (Math.abs(dx) < 6 && Math.abs(dy) < 6) return;
			if (dy < 0 || Math.abs(dx) > dy || scrolled_between(drag.target, drag.m)) return (drag = null);
			drag.on = true;
			drag.y = t.clientY;
			drag.dialog.style.transition = "none";
		}
		drag.dy = Math.max(0, t.clientY - drag.y);
		drag.dialog.style.transform = `translateY(${drag.dy}px)`;
		if (e.cancelable) e.preventDefault();
	}, { passive: false });
	const end = () => {
		const d = drag;
		drag = null;
		if (!d || !d.on) return;
		const { m, dialog, dy } = d;
		if (d.compose) {
			const flicked = dy > 30 && dy / Math.max(1, Date.now() - d.at) > 0.5;
			dialog.style.transition = "transform .2s ease-out";
			if (flicked || dy > 140) {
				dialog.style.transform = "translateY(100vh)";
				setTimeout(() => m.ss_close(), 180);
			} else {
				dialog.style.transform = "";
				setTimeout(() => (dialog.style.transition = ""), 220);
			}
			return;
		}
		const closable = m.classList.contains("ss-sheet") || $(m).find(".btn-modal-close").is(":visible");
		const flicked = dy > 30 && dy / Math.max(1, Date.now() - d.at) > 0.5;
		dialog.style.transition = "transform .2s ease-out";
		const clear = () => { dialog.style.transform = ""; dialog.style.transition = ""; };
		if (closable && (flicked || dy > Math.min(140, dialog.offsetHeight / 3))) {
			dialog.style.transform = "translateY(100%)";
			$(m).one("hidden.bs.modal", clear);
			setTimeout(() => $(m).modal("hide"), 180);
		} else {
			dialog.style.transform = "";
			setTimeout(clear, 220);
		}
	};
	document.addEventListener("touchend", end);
	document.addEventListener("touchcancel", end);
})();
