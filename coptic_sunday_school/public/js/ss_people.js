// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// People in the easy screens: a student's or servant's sheet (contact buttons, photo, every class he is in with
// Move / End / Add, his details), adding a student or servant to a class (finding one who already exists first),
// and the class picker. Shared by the My class hub, the Structure page and the People page (hub.py).
(() => {
	const HUB = "coptic_sunday_school.hub.";
	const STU = "coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student.";
	const SRV = "coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant.";
	const STUDENT = "Sunday School Student", SERVANT = "Sunday School Servant";
	const esc = (s) => ss.esc(s);
	const saved = (msg) => frappe.show_alert({ message: msg || __("Saved"), indicator: "green" });
	const GENDER = [{ value: "Male", label: __("Male") }, { value: "Female", label: __("Female") }];

	// Call and WhatsApp buttons, the number in each ("2 numbers" when there are several: ss.contact_click
	// then asks which one). An Egyptian 01… number gets its +20 for WhatsApp.
	const phone_parts = (number) => {
		const tel = number.replace(/[^\d+]/g, "");
		return { tel, wa: tel.replace(/^\+/, "").replace(/^0(1\d{9})$/, "201$1") };
	};
	ss.phone_parts = phone_parts;
	ss.phone_buttons = (phones) => {
		const list = [];
		for (const p of (phones || []).filter((x) => x.number)) {  // one card a number: two roles with the same number share it
			const same = list.find((x) => phone_parts(x.number).tel === phone_parts(p.number).tel);
			if (same) same.label += ` · ${p.label}`;
			else list.push({ ...p });
		}
		if (!list.length) return `<span class="ss-note">${__("No phone numbers.")}</span>`;
		const btn = (i, how, icon, label) => `<button type="button" class="ss-ibtn ss-contact ${how}" data-i="${i}" data-how="${how}" aria-label="${esc(label)}">${icon}</button>`;
		return `<div class="ss-phones">${list.map((p, i) => `<div class="ss-phone">
			<div class="ss-phone-label">${esc(p.label)}</div>
			<div class="ss-phone-row"><button type="button" class="ss-phone-num" data-i="${i}" dir="ltr" aria-label="${esc(__("Copy"))}">${esc(p.number)}</button>
			<div class="ss-phone-btns">${btn(i, "call", ss.icons.call, __("Call"))}${btn(i, "wa", ss.icons.wa, __("WhatsApp"))}</div></div></div>`).join("")}</div>`;
	};
	// a click on one of those buttons: the one number, or a choice of which contact
	// `after(p)`, when given, runs once the chat or the dialer has been opened (the Follow-up tab's note row)
	ss.contact_click = (phones, how, after) => {
		const list = (phones || []).filter((p) => p.number);
		const go = (p) => {
			const { tel, wa } = phone_parts(p.number);
			if (how === "wa") window.open(`https://wa.me/${wa}`, "_blank", "noopener");
			else window.location.href = `tel:${tel}`;
			if (after) after(p);
		};
		if (list.length <= 1) return list[0] && go(list[0]);
		const d = new frappe.ui.Dialog({ title: how === "wa" ? __("WhatsApp whom?") : __("Call whom?"),
			fields: [{ fieldtype: "HTML", fieldname: "list" }] });
		d.fields_dict.list.$wrapper.html(`<div class="ss-rows">${list.map((p, i) => `<div class="ss-row" data-i="${i}" style="cursor:pointer">
			<div><b>${esc(p.label)}</b><div class="ss-note" dir="ltr">${esc(p.number)}</div></div></div>`).join("")}</div>`)
			.on("click", ".ss-row", (e) => { d.hide(); go(list[+$(e.currentTarget).attr("data-i")]); });
		d.show();
	};

	// the classes the user can open (hub.get_classes), once per page load
	ss.classes = () => (ss._classes = ss._classes || ss.call(HUB + "get_classes"));

	// a sheet listing the classes by church and service, the user's own marked "Your class" (not listed again on their
	// own: each showed twice, 2026-11-05); pick one → cb(class)
	ss.pick_class = (title, cb, exclude) => ss.classes().then((all) => {
		const list = all.filter((c) => c.name !== exclude);
		const group = (c) => [c.church_title, c.service_title].filter(Boolean).join(" · ");
		const row = (c) => ss.row({ key: c.name, title: `${esc(c.title)}${c.mine ? ` <span class="ss-badge ss-mine">${__("Your class")}</span>` : ""}`, sub: esc(group(c)) });
		let html = "";
		const groups = {};
		for (const c of list) (groups[group(c)] = groups[group(c)] || []).push(c);
		for (const [g, rows] of Object.entries(groups)) html += `<div class="ss-section-title">${esc(g)}</div><div class="ss-rows">${rows.map(row).join("")}</div>`;
		const d = ss.sheet({ title, html: html || ss.empty(__("No classes.")) });
		d.$wrapper.on("click", ".ss-row[data-key]", (e) => {
			d.hide();
			cb(list.find((c) => c.name === $(e.currentTarget).attr("data-key")));
		});
	});

	// a search box with results under it: type a name or a mobile, tap a row → on_pick(row)
	ss.finder = ($parent, { placeholder, search, button, on_pick }) => {
		const $el = $(`<div style="margin-bottom:14px">
			<input class="form-control" type="search" placeholder="${esc(placeholder)}" style="min-height:40px;font-size:16px">
			<div class="ss-rows ss-found" style="margin-top:8px;display:none"></div></div>`).appendTo($parent);
		let timer, last;
		const $found = $el.find(".ss-found");
		$el.find("input").on("input", (e) => {
			clearTimeout(timer);
			const txt = e.target.value.trim();
			timer = setTimeout(() => {
				last = txt;
				if (txt.length < 2) return $found.hide().html("");
				search(txt).then((rows) => {
					if (txt !== last) return;
					$found.show().html(rows.map((r) => ss.row({
						key: r.name, image: r.image, name: r.full_name, title: ss.link(r.doctype, r.name, r.full_name, true),
						sub: esc([r.mobile, ...(r.classes || []).map((c) => c.title), r.note].filter(Boolean).join(" · ")),
						end: `<md-filled-button type="button" class="sm">${esc(r.button || button)}</md-filled-button>`,
					})).join("") || ss.empty(__("No one found.")));
					$found.data("rows", rows);
				});
			}, 300);
		});
		ss.guard_links($found).on("click", ".ss-row[data-key]", (e) => {
			const row = ($found.data("rows") || []).find((r) => r.name === $(e.currentTarget).attr("data-key"));
			row && on_pick(row);
		});
		return $el;
	};

	// Choose a photo, then the square crop opens at once (drag to place it, slide to zoom); it is uploaded as a 512 px
	// JPEG and resolves to its file_url (asked 2026-11-11; the stock uploader refused files in the app)
	ss.pick_photo = ({ doctype, name, field }) => new Promise((resolve) => {
		const input = Object.assign(document.createElement("input"), { type: "file", accept: "image/*" });
		input.onchange = () => {
			const file = input.files && input.files[0];
			if (!file) return resolve(null);
			const img = new Image();
			img.onerror = () => { frappe.msgprint(__("This file is not a picture.")); resolve(null); };
			img.onload = () => {
				const V = Math.min(300, innerWidth - 64), dpr = Math.min(devicePixelRatio || 1, 2);
				const base = V / Math.min(img.naturalWidth, img.naturalHeight);  // the picture just covers the square
				let zoom = 1, x = 0, y = 0;  // x, y: where the picture's top-left is, in square pixels
				const clamp = () => {
					const w = img.naturalWidth * base * zoom, h = img.naturalHeight * base * zoom;
					x = Math.min(0, Math.max(V - w, x));
					y = Math.min(0, Math.max(V - h, y));
				};
				x = (V - img.naturalWidth * base) / 2;
				y = (V - img.naturalHeight * base) / 2;
				const paint = (cv, size) => {
					const k = size / V, c = cv.getContext("2d");
					c.fillStyle = "#fff";
					c.fillRect(0, 0, size, size);
					c.drawImage(img, x * k, y * k, img.naturalWidth * base * zoom * k, img.naturalHeight * base * zoom * k);
				};
				let sent = false;
				const d = ss.sheet({
					title: __("Fit the photo"),
					html: `<div style="display:flex;flex-direction:column;align-items:center;gap:14px">
						<div style="width:${V}px;height:${V}px;border-radius:50%;overflow:hidden;box-shadow:0 0 0 3px var(--ss-soft,#e6f5ec)">
							<canvas class="ss-crop" width="${V * dpr}" height="${V * dpr}" style="width:${V}px;height:${V}px;touch-action:none;cursor:grab"></canvas></div>
						<input type="range" class="ss-crop-zoom" min="1" max="4" step="0.01" value="1" style="width:${V}px" aria-label="${__("Zoom")}">
						<p class="ss-note" style="margin:0">${__("Drag to move the picture, slide to zoom.")}</p></div>`,
					primary_label: __("Use photo"),
					primary: (v, sd) => {
						const out = document.createElement("canvas");
						out.width = out.height = 512;
						paint(out, 512);
						const btn = sd.get_primary_btn();
						btn.prop("disabled", true);
						out.toBlob((blob) => {
							const fd = new FormData();
							fd.append("file", blob, "photo.jpg");
							for (const [k, val] of Object.entries({ is_private: 0, folder: "Home/Attachments", doctype, docname: name, fieldname: field })) fd.append(k, val);
							fetch("/api/method/upload_file", { method: "POST", body: fd, headers: { "X-Frappe-CSRF-Token": frappe.csrf_token }, credentials: "same-origin" })
								.then((r) => r.json().then((j) => ({ ok: r.ok, j })))
								.then(({ ok, j }) => {
									if (!ok || !j.message) throw new Error(j._server_messages || j.exception || "upload");
									sent = true;
									sd.hide();
									resolve(j.message.file_url);
								})
								.catch(() => { btn.prop("disabled", false); frappe.msgprint(__("The photo could not be uploaded. Try again.")); });
						}, "image/jpeg", 0.88);
					},
				});
				d.$wrapper.on("hidden.bs.modal", () => !sent && resolve(null));
				const cv = d.$wrapper.find(".ss-crop")[0], $z = d.$wrapper.find(".ss-crop-zoom");
				const draw = () => { clamp(); paint(cv, V * dpr); };
				let from = null;
				cv.addEventListener("pointerdown", (e) => { from = { px: e.clientX, py: e.clientY, x, y }; cv.setPointerCapture(e.pointerId); });
				cv.addEventListener("pointermove", (e) => { if (!from) return; x = from.x + e.clientX - from.px; y = from.y + e.clientY - from.py; draw(); });
				for (const t of ["pointerup", "pointercancel"]) cv.addEventListener(t, () => (from = null));
				$z.on("input", () => {  // zoom round the middle of the square
					const z = +$z.val(), r = z / zoom;
					x = V / 2 - (V / 2 - x) * r;
					y = V / 2 - (V / 2 - y) * r;
					zoom = z;
					draw();
				});
				draw();
			};
			img.src = URL.createObjectURL(file);
		};
		input.click();
	});

	const photo_block = (d, { doctype, name, title, image, field, ro, phones, save }) => {
		const draw = (img) => d.fields_dict.photo.$wrapper.html(`<div style="display:flex;align-items:center;gap:12px;margin-bottom:10px">
			${ss.avatar(img, title, 72)}
			<div>${ro ? "" : `<md-filled-tonal-button type="button" class="ss-photo sm">${img ? __("Change or remove photo") : __("Change photo")}</md-filled-tonal-button><br>`}
			${ss.link(doctype, name, __("Full profile"), true, true)}</div></div>${ss.phone_buttons(phones)}`);
		draw(image);
		// a tap on the number copies it
		d.fields_dict.photo.$wrapper.on("click", ".ss-phone-num", (e) => {
			const seen = [];
			for (const p of (phones || []).filter((x) => x.number)) if (!seen.some((x) => phone_parts(x.number).tel === phone_parts(p.number).tel)) seen.push(p);
			const number = seen[+$(e.currentTarget).attr("data-i")].number;
			const done = () => frappe.show_alert({ message: __("The number {0} was copied to the clipboard", [number]), indicator: "green" });
			const old = () => { const t = Object.assign(document.createElement("textarea"), { value: number }); document.body.appendChild(t); t.select(); try { document.execCommand("copy"); done(); } catch (x) { /* nothing more to try */ } t.remove(); };
			navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(number).then(done, old) : old();
		});
		d.fields_dict.photo.$wrapper.on("click", ".ss-contact", (e) => {
			const list = (phones || []).filter((p) => p.number), seen = [];
			for (const p of list) if (!seen.some((x) => phone_parts(x.number).tel === phone_parts(p.number).tel)) seen.push(p);
			ss.contact_click([seen[+$(e.currentTarget).attr("data-i")]], $(e.currentTarget).attr("data-how"));
		});
		let now = image;
		const upload = () => ss.pick_photo({ doctype, name, field }).then((url) => url && save({ [field]: url }).then(() => draw((now = url))));
		// with a photo already: change it or remove it (asked 2026-11-11); without: straight to choosing one
		d.fields_dict.photo.$wrapper.on("click", ".ss-photo", () => {
			if (!now) return upload();
			const c = ss.sheet({
				title: __("Photo"),
				html: `<div class="ss-confirm"><button type="button" class="btn btn-lg btn-block ss-confirm-yes">${esc(__("Change photo"))}</button>
					<button type="button" class="btn btn-lg btn-block btn-danger ss-photo-del">${esc(__("Remove photo"))}</button>
					<button type="button" class="btn btn-lg btn-block btn-default ss-confirm-no">${esc(__("Cancel"))}</button></div>`,
			});
			c.$wrapper.find(".ss-confirm-no").on("click", () => c.hide());
			c.$wrapper.find(".ss-confirm-yes").on("click", () => { c.hide(); upload(); });
			c.$wrapper.find(".ss-photo-del").on("click", (e) => save({ [field]: "" }).then(() => { c.hide(); draw((now = "")); saved(__("Photo removed")); }));
		});
	};

	const class_options = (exclude) => ss.classes().then((all) => all.filter((c) => !exclude.includes(c.name)).map((c) => ({
		value: c.name, label: [c.title, c.service_title, c.church_title].filter(Boolean).join(" · "),
	})));

	// the four names (the first three required) and how he is reached: the address, and the e-mail, his login,
	// or "Has no e-mail" for a profile with no login (person.py). f(fieldname, fieldtype, label, extra) → df
	const name_fields = (f) => [
		f("first_name", "Data", __("First name"), { reqd: 1 }),
		f("second_name", "Data", __("Second name"), { reqd: 1 }),
		f("third_name", "Data", __("Third name"), { reqd: 1 }),
		f("fourth_name", "Data", __("Fourth name")),
	];
	const contact_fields = (f) => [
		f("address", "Small Text", __("Address"), { reqd: 1 }),
		f("email", "Data", __("E-mail"), { options: "Email", depends_on: "eval:!doc.no_email", mandatory_depends_on: "eval:!doc.no_email",
			description: __("His login: the password is sent here") }),
		f("no_email", "Check", __("Has no e-mail"), { description: __("Signs in with his mobile, if he has one") }),
	];
	const plain = (fieldname, fieldtype, label, extra) => ({ fieldname, fieldtype, label, ...extra });
	// the four names side by side, in one row (ss_ui.css)
	const name_row = (d) => $(["first_name", "second_name", "third_name", "fourth_name"].map((k) => d.fields_dict[k].$wrapper[0]))
		.wrapAll('<div class="ss-name-row"></div>');
	const joined = (v) => ["first_name", "second_name", "third_name", "fourth_name"].map((k) => (v[k] || "").trim()).filter(Boolean).join(" ");

	// Save in a sheet: "Are you sure?" listing each change (old → new); yes → on_yes(only the changed values)
	const confirm_changes = (fields, before, v, on_yes, on_none) => {
		if (+v.no_email) v.email = null;
		const shown = (df, x) => df.fieldtype === "Check" ? (+x ? __("Yes") : __("No"))
			: x == null || x === "" ? "—" : df.fieldtype === "Date" ? ss.date(x)
			: df.fieldtype === "Chips" || df.fieldtype === "Select" ? __(x)
			: df.fieldtype === "Link" ? frappe.utils.get_link_title(df.options, x) || x : x;
		const same = (df, a, b) => df.fieldtype === "Check" ? !!+a === !!+b : String(a ?? "").trim() === String(b ?? "").trim();
		const changed = {}, rows = [];
		for (const df of fields) {
			if (!df.fieldname || ["HTML", "Section Break"].includes(df.fieldtype) || df.read_only) continue;
			const k = df.fieldname;
			if (same(df, before[k], v[k])) continue;
			changed[k] = v[k] === "" || v[k] === undefined ? null : v[k];
			rows.push({ key: k, html: `<b>${esc(df.label)}</b>: ${esc(shown(df, before[k]))} → ${esc(shown(df, v[k]))}` });
		}
		if (!rows.length) return on_none();
		// only the ticked changes are saved
		ask_changes(rows).then((keys) => {
			if (!keys) return;
			for (const k of Object.keys(changed)) if (!keys.includes(k)) delete changed[k];
			Object.keys(changed).length ? on_yes(changed) : on_none();
		});
	};
	// rows: [{key, html}], one ticked checkbox each → the keys still ticked on Yes, null on No / close
	const ask_changes = (rows) => new Promise((resolve) => {
		let answer = null;
		const d = new frappe.ui.Dialog({
			title: __("Confirm"),
			fields: [{ fieldtype: "HTML", fieldname: "list" }],
			primary_action_label: __("Yes"),
			primary_action: () => {
				answer = d.$wrapper.find(".ss-change:checked").map((_, el) => el.value).get();
				d.hide();
			},
			secondary_action_label: __("No"),
			secondary_action: () => d.hide(),
		});
		d.fields_dict.list.$wrapper.html(`<p>${__("Are you sure you want to make these changes?")}</p>
			${rows.map((r) => `<label style="display:flex;align-items:flex-start;gap:8px;margin:6px 0;font-weight:normal">
				<input type="checkbox" class="ss-change" value="${esc(r.key)}" checked style="margin-top:3px"><span>${r.html}</span></label>`).join("")}`);
		d.$wrapper.on("hidden.bs.modal", () => resolve(answer));
		d.show();
	});

	// the desk forms too: the full name follows the four names, the e-mail is required unless "Has no e-mail", and
	// Save first asks "Are you sure?" with what changed since the form was opened (a new profile is not asked)
	const PARTS = ["first_name", "second_name", "third_name", "fourth_name"];
	const form_events = {
		refresh(frm) {
			frm.toggle_reqd(["first_name", "second_name", "third_name", "gender", "address"], true);
			frm.toggle_reqd("email", !frm.doc.no_email);
			if (!frm.is_dirty()) frm.ss_before = { ...frm.doc };
		},
		gender(frm) {
			// a servant's title follows the gender until one is chosen
			if (frm.fields_dict.title && !frm.doc.title && frm.doc.gender) frm.set_value("title", frm.doc.gender === "Female" ? "Mrs" : "Mr");
		},
		no_email(frm) {
			frm.toggle_reqd("email", !frm.doc.no_email);
			if (frm.doc.no_email && frm.doc.email) frm.set_value("email", "");
		},
		validate(frm) {
			const before = frm.ss_before;
			if (frm.is_new() || !before) return;
			const shown = (df, x) => df.fieldtype === "Check" ? (+x ? __("Yes") : __("No"))
				: x == null || x === "" ? "—" : df.fieldtype === "Date" ? frappe.datetime.str_to_user(x) : df.fieldtype === "Select" ? __(x) : x;
			const changed = frm.meta.fields.filter((df) => frappe.model.is_value_type(df.fieldtype) && !df.hidden && !df.read_only
				&& df.fieldname !== "full_name" && (df.fieldtype === "Check" ? !!+before[df.fieldname] !== !!+frm.doc[df.fieldname]
					: String(before[df.fieldname] ?? "") !== String(frm.doc[df.fieldname] ?? "")));
			if (!changed.length) return;
			const rows = changed.map((df) => ({ key: df.fieldname,
				html: `<b>${esc(__(df.label))}</b>: ${esc(String(shown(df, before[df.fieldname])))} → ${esc(String(shown(df, frm.doc[df.fieldname])))}` }));
			return ask_changes(rows).then((keys) => {
				if (!keys) { frappe.validated = false; return; }
				// an unticked change goes back to what it was before saving
				for (const df of changed) if (!keys.includes(df.fieldname)) frm.doc[df.fieldname] = before[df.fieldname];
				frm.refresh_fields();
			});
		},
	};
	for (const k of PARTS) form_events[k] = (frm) => frm.set_value("full_name", PARTS.map((p) => (frm.doc[p] || "").trim()).filter(Boolean).join(" "));

	// the Contact tab as ERPNext's Address & Contact: an Address card and a Contact card, each empty ("+ New …") or
	// showing its values with Edit. The same fields, edited in a sheet; their own sections are only hidden on screen
	// (not df.hidden), so the required checks still name them
	const FAMILY = ["father", "mother", "parent"].map((who) => ({ who, fields: [`${who}_name`, `${who}_mobile`, `${who}_email`] }));
	// Sons of Light's place lists (2026-11-23): each lists the rows of the one above, so a new choice empties those below
	const PLACE_CHAIN = ["country", "state", "city", "area"];
	// what a student's form asks for, for the whole system (Sunday School Settings → Adding a student; person.student_rules)
	const RULES = () => ({ sol_form: 1, min_address: 15, need_mobile: 1, search_first: 1, ...((frappe.boot || {}).ss_student_rules || {}) });
	const place_changed = (k) => function () {
		const d = this.layout || this.frm;  // the dialog (or form) the field is in
		if (!d || d._filling) return;
		for (const below of PLACE_CHAIN.slice(PLACE_CHAIN.indexOf(k) + 1)) {
			if (d.fields_dict && d.fields_dict[below] && d.get_value(below)) d.set_value(below, "");
		}
	};
	// a link field's name to show (Sons of Light's place / grade names, not our codes)
	const link_title = (c, k) => {
		const v = c.doc[k];
		if (!v) return "";
		const df = c.df(k);
		return (c.doc._titles || {})[k] || (df && df.fieldtype === "Link" && frappe.utils.get_link_title(df.options, v)) || v;
	};
	const map_link = (lat, lng) => `📍 <a href="https://maps.google.com/?q=${encodeURIComponent(`${lat},${lng}`)}" target="_blank" rel="noopener">${__("Location on the map")}</a>`;
	// "Add User Location": this device's location into Latitude / Longitude
	const LOCATION_FIELD = { fieldname: "location", fieldtype: "HTML" };
	const location_button = (d) => {
		const f = d.fields_dict.location;
		if (!f || !d.fields_dict.latitude) return;
		const draw = () => {
			const lat = d.get_value("latitude"), lng = d.get_value("longitude");
			f.$wrapper.html(`<div style="display:flex;gap:10px;align-items:center;margin:4px 0 10px">
				<md-filled-tonal-button type="button" class="sm ss-locate">📍 ${__("Add User Location")}</md-filled-tonal-button>
				${+lat && +lng ? map_link(lat, lng) : ""}</div>`);
		};
		draw();
		f.$wrapper.on("click", ".ss-locate", () => {
			if (!navigator.geolocation) return frappe.msgprint(__("This device can't give its location."));
			navigator.geolocation.getCurrentPosition((p) => {
				d.set_value("latitude", +p.coords.latitude.toFixed(6));
				d.set_value("longitude", +p.coords.longitude.toFixed(6));
				setTimeout(draw, 50);
			}, () => frappe.msgprint(__("The location could not be read. Allow location for this site and try again.")), { enableHighAccuracy: true, timeout: 15000 });
		});
	};
	const CARDS = [
		{ key: "contact", title: __("Contact"), icon: "user", add: __("New Contact"), none: __("No contact added yet"),
			fields: ["mobile", "land_line", "email", "no_email", "user_name", "facebook", ...FAMILY.flatMap((p) => p.fields)],
			// the sheet: his own, then his family a column each (father, mother, parent), then the rest
			layout: ["mobile", "land_line", "|", "email", "no_email", "user_name", "|", "facebook",
				"-" + __("Family"), "father_name", "father_mobile", "father_email", "|", "mother_name", "mother_mobile",
				"mother_email", "|", "parent_name", "parent_mobile", "parent_email"] },
		// a student's as Sons of Light's form (2026-11-23): its lists, each under the one above, then the address lines
		{ key: "address", title: __("Address"), icon: "map-pin", add: __("New Address"), none: __("No address added yet"),
			fields: ["country", "state", "city", "area", "address", "address_line_2", "postal_code", "location_hints", "latitude", "longitude"],
			layout: ["country", "state", "city", "area", "|", "address", "address_line_2", "postal_code", "location_hints",
				"-" + __("Location"), "latitude", "|", "longitude"] },
		// Church life, More, and his siblings and marriage, beside Contact (2026-11-02)
		{ key: "other", title: __("Other information"), icon: "info", add: __("Add information"), none: __("No other information yet"),
			fields: ["church_membership_id", "deacon", "confession_father", "followup_servant", "other_churches", "other_services",
				"school_or_college", "hobbies", "qr_code", "notes", "siblings", "spouse_name", "marriage_date"],
			layout: ["-" + __("Church life"), "church_membership_id", "deacon", "confession_father", "|", "followup_servant",
				"other_churches", "other_services", "-" + __("More"), "school_or_college", "hobbies", "|", "qr_code", "notes",
				"-" + __("Family"), "siblings", "|", "spouse_name", "|", "marriage_date"] },
	];
	const ICONS = {
		"map-pin": '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
		user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/>',
		info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><circle cx="12" cy="7.5" r=".6" fill="currentColor"/>',
	};
	const svg = (name) => `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6"
		stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
	// The cards read a person through `c`: {doc, df(fieldname), access(fieldname) → "Write" | "Read" | "None"}: the form's
	// (form_cards) or a sheet's (sheet_cards: the fields hub._profile sent, the ones in `editable` changeable)
	const form_cards = (frm) => ({ doc: frm.doc, df: (k) => frm.fields_dict[k] && frm.fields_dict[k].df,
		access: (k) => frappe.perm.get_field_display_status(frm.fields_dict[k].df, frm.doc, frm.perm) });
	const sheet_cards = (doctype, s) => ({ doc: s, df: (k) => frappe.meta.get_docfield(doctype, k),
		access: (k) => (!(k in s) ? "None" : (s.editable || []).includes(k) ? "Write" : "Read") });
	const card_fields = (c, card) => card.fields.filter((k) => c.df(k) && !c.df(k).hidden && c.access(k) !== "None");
	const CARD_FIELDS = CARDS.flatMap((card) => card.fields);
	const card_lines = (c, card) => {
		const d = c.doc, lines = [];
		const label = (k) => esc(__(c.df(k) ? c.df(k).label : k));
		if (card.key === "address") {
			const t = (k) => link_title(c, k);
			if (d.address) lines.push(esc(d.address).replace(/\n/g, "<br>"));
			if (d.address_line_2) lines.push(esc(d.address_line_2));
			const place = [t("area"), t("city"), t("state")].filter(Boolean).join("، ");
			if (place) lines.push(esc(place));
			if (d.country) lines.push(esc(__(t("country"))));
			if (d.postal_code) lines.push(`<span class="text-muted">${label("postal_code")}:</span> ${esc(d.postal_code)}`);
			if (d.location_hints) lines.push(`<span class="text-muted">${label("location_hints")}:</span> ${esc(d.location_hints)}`);
			if (+d.latitude && +d.longitude) lines.push(map_link(d.latitude, d.longitude));
		} else if (card.key === "other") {
			// each one he has, "label: value" (the QR code is the app's, not for reading)
			for (const k of card_fields(c, card)) {
				if (!d[k] || k === "qr_code") continue;
				const value = c.df(k).fieldtype === "Date" ? frappe.datetime.str_to_user(d[k]) : d[k];
				lines.push(`<span class="text-muted">${label(k)}:</span> ${esc(String(value)).replace(/\n/g, "<br>")}`);
			}
		} else {
			if (d.mobile) lines.push(`📞 <a href="tel:${esc(d.mobile.replace(/[^\d+]/g, ""))}">${esc(d.mobile)}</a>`);
			if (d.land_line) lines.push(`☎️ <a href="tel:${esc(d.land_line.replace(/[^\d+]/g, ""))}">${esc(d.land_line)}</a>`);
			if (d.email) lines.push(`✉️ <a href="mailto:${esc(d.email)}">${esc(d.email)}</a>`);
			else if (+d.no_email) lines.push(`<span class="text-muted">${label("no_email")}</span>${d.user_name ? ` · ${esc(d.user_name)}` : ""}`);
			if (d.facebook) lines.push(`<a href="${esc(d.facebook)}" target="_blank" rel="noopener">${__("Facebook")}</a>`);
			// a line per parent: his name, then his number and e-mail
			for (const { fields: [name, mobile, email] } of FAMILY.filter((p) => p.fields.some((k) => d[k] && c.access(k) !== "None"))) {
				const reach = [d[mobile] && `📞 <a href="tel:${esc(d[mobile].replace(/[^\d+]/g, ""))}">${esc(d[mobile])}</a>`,
					d[email] && `✉️ <a href="mailto:${esc(d[email])}">${esc(d[email])}</a>`].filter(Boolean).join(" · ");
				lines.push(`<span class="text-muted">${label(name)}:</span> ${esc(d[name] || "")}${reach ? `<div class="ss-cc-sub">${reach}</div>` : ""}`);
			}
		}
		return lines;
	};
	// the card's fields in a sheet; done(values of the changeable ones)
	const edit_card = (c, card, done) => {
		const keys = card_fields(c, card);
		let breaks = 0;
		// "|" a column break, "-Label" a section break
		const fields = (card.layout || keys).filter((k) => k === "|" || k[0] === "-" || keys.includes(k)).map((k) => {
			if (k === "|") return { fieldname: `cb_${++breaks}`, fieldtype: "Column Break" };
			if (k[0] === "-") return { fieldname: `sb_${++breaks}`, fieldtype: "Section Break", label: k.slice(1) };
			const df = c.df(k);
			if (df.fieldtype === "Link" && c.doc[k]) frappe.utils.add_link_title(df.options, c.doc[k], link_title(c, k));
			return { fieldname: k, fieldtype: df.fieldtype, label: __(df.label), options: df.options, description: df.description && __(df.description),
				reqd: df.reqd, depends_on: df.depends_on, read_only: c.access(k) === "Read" ? 1 : 0, mandatory_depends_on: k === "email" ? "eval:!doc.no_email" : df.mandatory_depends_on,
				link_filters: df.link_filters, default: c.doc[k], change: PLACE_CHAIN.includes(k) ? place_changed(k) : undefined };
		});
		if (keys.includes("latitude")) fields.splice(fields.findIndex((f) => f.fieldname === "latitude"), 0, LOCATION_FIELD);
		// merged: the account signs in with what joined them only; a contact added here is the profile's, not a way to sign in
		const sh = c.doc.shared_login;
		if (sh && keys.some((k) => k === "email" || k === "mobile")) {
			fields.unshift({ fieldname: "shared_note", fieldtype: "HTML", options: `<div class="ss-note warn" style="margin:0 0 8px">${
				__("This account is shared with {0}. It signs in with the {1} only: an e-mail / mobile added here is saved on the profile but is not used to sign in.",
					[frappe.utils.escape_html(sh.others.join("، ")), sh.by === "mobile" ? __("mobile") : __("e-mail")])}</div>` });
		}
		const d = new frappe.ui.Dialog({
			title: card.title, fields, size: card.layout ? "large" : undefined,
			primary_action_label: __("Save"),
			primary_action(v) {
				if (+v.no_email) v.email = "";
				if (card.key === "address" && v.address && v.address.trim().length < RULES().min_address) {
					return frappe.msgprint(__("Address must not be less than {0} characters", [RULES().min_address]));
				}
				d.hide();
				done(Object.fromEntries(keys.filter((k) => c.access(k) === "Write")
					.map((k) => [k, v[k] ?? (c.df(k).fieldtype === "Check" ? 0 : "")])), fields);
			},
		});
		d.show();
		location_button(d);
	};
	// Address, Contact and Other information side by side, each empty ("+ Add …") or its values with Edit
	const cards_html = (c, can) => CARDS.map((card, i) => {
		if (!card_fields(c, card).length) return "";
		const lines = card_lines(c, card);
		if (!lines.length) return `<div class="ss-cc-empty">
			<div class="ss-cc-icon">${svg(card.icon)}</div>
			<div class="ss-cc-none">${card.none}</div>
			${can ? `<md-filled-tonal-button type="button" class="sm" data-card="${i}">+ ${card.add}</md-filled-tonal-button>` : ""}</div>`;
		return `<div class="ss-cc-card">
			<div class="ss-cc-head"><span class="ss-cc-icon sm">${svg(card.icon)}</span><b>${card.title}</b>
				${can ? `<md-filled-tonal-button type="button" class="sm" data-card="${i}">${__("Edit")}</md-filled-tonal-button>` : ""}</div>
			${lines.map((l) => `<div>${l}</div>`).join("")}</div>`;
	}).join("");
	const render_cards = (frm) => {
		const anchor = frm.fields_dict.address || frm.fields_dict.mobile;
		if (!anchor) return;
		const c = form_cards(frm);
		const sections = [...new Set(CARDS.flatMap((card) => card_fields(c, card))
			.map((k) => frm.fields_dict[k].$wrapper.closest(".form-section")[0]).filter(Boolean))];
		if (!sections.length) return;
		$(sections).hide();
		let $box = $(sections[0]).parent().children(".ss-contact-cards");
		if (!$box.length) $box = $('<div class="ss-contact-cards"></div>').insertBefore(sections[0]);
		$box.html(cards_html(c, frm.has_perm("write") && !frm.doc.docstatus));
		// on the form the values go into the form (one after another, so each field's own change events run), saved with it
		$box.find("[data-card]").on("click", (e) => edit_card(c, CARDS[+e.currentTarget.dataset.card], (v) =>
			Object.entries(v).reduce((p, [k, val]) => p.then(() =>
				(String(val) === String(frm.doc[k] ?? (frm.fields_dict[k].df.fieldtype === "Check" ? 0 : "")) ? null : frm.set_value(k, val))),
			Promise.resolve()).then(() => render_cards(frm))));
	};
	// in a sheet: the cards in its "cards" field; a card's changes are saved at once (after "Are you sure?")
	const sheet_cards_field = (d, doctype, s, save) => {
		const c = sheet_cards(doctype, s);
		const draw = () => {
			const $w = d.fields_dict.cards.$wrapper.html(`<div class="ss-contact-cards in-sheet">${cards_html(c, s.can_write)}</div>`);
			$w.find("[data-card]").on("click", (e) => edit_card(c, CARDS[+e.currentTarget.dataset.card], (v, dfs) =>
				confirm_changes(dfs.filter((df) => df.fieldname in v), s, v,
					(changed) => save(changed).then(() => { Object.assign(s, changed); draw(); saved(); }), () => {})));
		};
		draw();
	};
	const refresh = form_events.refresh;
	form_events.refresh = (frm) => { refresh(frm); render_cards(frm); };
	for (const k of CARDS.flatMap((c) => c.fields)) {
		const own = form_events[k];
		form_events[k] = (frm) => { own && own(frm); render_cards(frm); };
	}
	for (const doctype of [STUDENT, SERVANT]) frappe.ui.form.on(doctype, form_events);

	// points for one student in one class: chips by what the user may do, or another amount (today, with no reason asked: 2026-11-03)
	const signed = (n) => (n > 0 ? `+${n}` : `${n}`);
	ss.points_sheet = ({ klass, class_title, student, name, award, deduct, done }) => {
		const amounts = [
			...(award ? [1, 2, 3, 5, 10].map((n) => ({ value: n, label: signed(n), cls: "plus" })) : []),
			...(deduct ? [-1, -2, -5].map((n) => ({ value: n, label: signed(n), cls: "minus" })) : []),
		];
		ss.sheet({
			title: __("Points for {0}", [name]),
			fields: [
				{ fieldname: "info", fieldtype: "HTML", options: `<p class="ss-note">${__("In {0}", [esc(class_title)])}</p>` },
				{ fieldname: "amount", fieldtype: "Chips", label: __("Points"), options: amounts },
				{ fieldname: "other", fieldtype: "Int", label: __("Or another amount"), description: deduct ? __("Use a minus sign to deduct") : "" },
			],
			primary_label: __("Save"),
			primary: (v, d) => {
				const points = v.other || v.amount;
				if (!points) return frappe.msgprint(__("Choose how many points."));
				ss.call(HUB + "give_points", { klass, students: [student], points }, { btn: d.get_primary_btn() })
					.then(() => { d.hide(); saved(__("{0} points for {1}", [signed(points), name])); done && done(); });
			},
		});
	};

	// a change saved offline waits on the device and is sent once online (ss_sw.js QUEUED, ss_offline.js)
	const QUEUED_MSG = () => __("Saved on this device: it is sent when you're online");
	ss.saved_msg = (m, msg) => (m && m.ss_queued ? QUEUED_MSG() : msg);

	// Every student's and servant's sheet in a class, read once in a while while online, so that each opens offline
	// too (the service worker keeps what is read). (asked for on 2026-11-03)
	ss.keep_class_offline = (klass) => {
		if (!klass || !navigator.onLine || !(navigator.serviceWorker && navigator.serviceWorker.controller)) return;
		if (Date.now() - (ss.store("offline:" + klass) || 0) < 30 * 60 * 1000) return;
		ss.store("offline:" + klass, Date.now());
		const read = (method, args) => fetch(`/api/method/${method}`, { method: "POST", credentials: "same-origin", body: JSON.stringify(args),
			headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token } })
			.then((r) => r.json()).then((r) => r.message).catch(() => null);
		const doctype = (dt) => fetch(`/api/method/frappe.desk.form.load.getdoctype?doctype=${encodeURIComponent(dt)}&with_parent=1`,
			{ credentials: "same-origin", headers: { Accept: "application/json" } }).catch(() => null);
		const student = (name) => Promise.all([read(HUB + "get_student", { student: name, klass }), read(STU + "get_enrollments", { name }),
			read(STU + "get_profile_summary", { name }), read(STU + "get_activity", { name }), read(STU + "get_followup_activity", { name }),
			read(HUB + "get_profile_more", { doctype: STUDENT, name })]);
		const servant = (name) => Promise.all([read(HUB + "get_servant", { servant: name }), read(SRV + "get_profile_summary", { name }),
			read(SRV + "get_activity", { name }), read(HUB + "get_profile_more", { doctype: SERVANT, name })]);
		Promise.all([read(HUB + "get_students", { klass }), read(HUB + "get_servants", { klass }), doctype(STUDENT), doctype(SERVANT)])
			.then(async ([students, servants]) => {
				// a few at a time, so the screens in use are not kept waiting
				const jobs = [...(students || []).map((s) => () => student(s.student)), ...((servants || {}).servants || []).map((s) => () => servant(s.servant))];
				const next = async () => { while (jobs.length && navigator.onLine) await jobs.shift()(); };
				await Promise.all([next(), next(), next()]);
			});
	};

	// ---- a student ----
	// a tapped person's sheet needs two calls: the screen shows it is loading meanwhile
	const busy = (p) => {
		frappe.dom.freeze();
		return p.finally(() => frappe.dom.unfreeze());
	};

	// ---- a sheet has everything its form has ----
	// The form's own fields in its order and sections (Customize Form's hiding, labels and order included), each
	// section folding; `special(df, ro)` gives a field its sheet form (the names in a row, gender as chips…). A field
	// the user may not read isn't sent (hub._profile), one he may not change is read only. (2026-11-02)
	const LAYOUT_ONLY = ["Column Break", "HTML", "Table", "Table MultiSelect", "Attach Image", "Attach", "Button", "Heading", "Image", "Fold"];
	const form_fields = (doctype, s, special = {}) => {
		const out = [];
		let tab = "", section = null, rows = [];
		const flush = () => {
			// "Main" has no heading and doesn't fold: it is simply his details (asked 2026-11-11)
			const label = section || tab, main = label === __("Main");
			if (rows.length) out.push({ fieldtype: "Section Break", label: main ? "" : label, collapsible: out.length && !main ? 1 : 0 }, ...rows);
			rows = [];
		};
		for (const df of frappe.get_meta(doctype).fields) {
			if (df.fieldtype === "Tab Break" || df.fieldtype === "Section Break") {
				flush();
				if (df.fieldtype === "Tab Break") tab = __(df.label || "");
				section = df.fieldtype === "Section Break" && df.label ? __(df.label) : null;
				continue;
			}
			if (df.hidden || !(df.fieldname in s) || LAYOUT_ONLY.includes(df.fieldtype) || df.fieldname === "full_name"
				|| df.fieldname === "user"  // his login account: not shown in the sheet (asked 2026-11-11)
				|| CARD_FIELDS.includes(df.fieldname)) continue;  // those are in the Address / Contact / Other information cards
			const ro = !(s.editable || []).includes(df.fieldname);
			const base = { fieldname: df.fieldname, fieldtype: df.fieldtype, label: __(df.label), options: df.options, default: s[df.fieldname],
				read_only: ro ? 1 : 0, reqd: ro ? 0 : df.reqd, depends_on: df.depends_on, mandatory_depends_on: ro ? undefined : df.mandatory_depends_on,
				description: df.description ? __(df.description) : undefined, link_filters: df.link_filters };
			if (df.fieldtype === "Link" && s[df.fieldname]) frappe.utils.add_link_title(df.options, s[df.fieldname], (s._titles || {})[df.fieldname] || s[df.fieldname]);
			if (df.fieldtype === "Select") base.options = (df.options || "").split("\n").map((o) => ({ value: o, label: o ? __(o) : "" }));
			rows.push(special[df.fieldname] ? special[df.fieldname](base, ro) : base);
		}
		flush();
		return out;
	};
	// what both sheets do the same with a field
	const person_special = (s) => ({
		first_name: (df) => ({ ...df, reqd: df.read_only ? 0 : 1 }),
		second_name: (df) => ({ ...df, reqd: df.read_only ? 0 : 1 }),
		third_name: (df) => ({ ...df, reqd: df.read_only ? 0 : 1 }),
		gender: (df, ro) => (ro ? { ...df, fieldtype: "Data", options: undefined, default: s.gender ? __(s.gender) : "" }
			: { fieldname: "gender", fieldtype: "Chips", label: df.label, reqd: 1, default: s.gender, options: GENDER }),
		mobile: (df) => ({ ...df, description: __("He can also sign in with it") }),
		email: (df) => ({ ...df, depends_on: "eval:!doc.no_email", mandatory_depends_on: df.read_only ? undefined : "eval:!doc.no_email",
			description: __("His login: the password is sent here") }),
		no_email: (df) => ({ ...df, description: __("Signs in with his mobile, if he has one") }),
		address: (df) => ({ ...df, reqd: df.read_only ? 0 : 1 }),
		user: (df) => ({ ...df, fieldtype: "Data", options: undefined }),
		// a new educational system: its grade is chosen again (Sons of Light's grade list is the system's)
		educational_system: (df) => ({ ...df, change() { const d = this.layout; d && !d._filling && d.get_value("school_grade") && d.set_value("school_grade", ""); } }),
	});
	// the sheet's own blocks: stats and competitions under his places; the Connections and the Activity log at the end
	const BLOCKS_TOP = [{ fieldname: "stats", fieldtype: "HTML" }];
	// the sheet opens on his meetings (and follow-ups) over the last year, then his details, then the rest (asked 2026-11-11)
	const BLOCKS_HEAT = [{ fieldname: "heatmaps", fieldtype: "HTML" }];
	const BLOCKS_CARDS = [{ fieldtype: "Section Break" }, { fieldname: "cards", fieldtype: "HTML" }];
	const BLOCKS_END = [
		{ fieldtype: "Section Break", label: __("Connections"), collapsible: 1 },
		{ fieldname: "connections", fieldtype: "HTML" },
		{ fieldtype: "Section Break", label: __("Activity"), collapsible: 1 },
		{ fieldname: "history", fieldtype: "HTML" },
	];
	// the form's block fields (ss_ui.js: show_activity, show_competitions) drawn into the sheet
	const sheet_frm = (doctype, name, wrappers) => ({ doctype, doc: { name }, dashboard: {}, layout: { wrapper: $() },
		fields_dict: Object.fromEntries(Object.entries(wrappers).map(([k, $w]) => [k, { $wrapper: $w }])) });
	const stat_chip = (label, cls, href) => href
		? `<a class="ss-stat-chip ${cls || ""}" href="${href}">${label}</a>` : `<span class="ss-stat-chip ${cls || ""}">${label}</span>`;
	const draw_more = (d, doctype, name, api, stats) => {
		const $top = d.fields_dict.stats.$wrapper.html(`<div class="ss-stat-chips">${stats.join("")}</div><div class="ss-sheet-comp"></div>`);
		const $h = d.fields_dict.heatmaps.$wrapper.html(`<div class="ss-sheet-activity"></div>
			${doctype === STUDENT ? `<div class="ss-sheet-activity ss-sheet-followups"></div>` : ""}`);
		const $c = d.fields_dict.connections.$wrapper.html(`<div class="ss-sheet-links"></div>`);
		const frm = sheet_frm(doctype, name, { activity_html: $h.find(".ss-sheet-activity").first(),
			followups_html: $h.find(".ss-sheet-followups"), competitions_html: $top.find(".ss-sheet-comp") });
		// the latest months in view, once the collapsed section opens and the heatmap has a width
		const to_end = ($w) => $w.find(".ss-heatmap-scroll").each((i, el) => {
			const ro = new ResizeObserver(() => {
				if (!el.clientWidth) return;
				el.scrollLeft = getComputedStyle(el).direction === "rtl" ? -el.scrollWidth : el.scrollWidth;
				ro.disconnect();
			});
			ro.observe(el);
		});
		ss.call(api + "get_activity", { name }).then((m) => {
			ss.show_activity(frm, m, __("Meetings over the last year, on his service's meeting days"));
			to_end($h.find(".ss-sheet-activity").first());
		});
		if (doctype === STUDENT) ss.call(api + "get_followup_activity", { name }).then((m) => {
			ss.show_activity(frm, m, __("Follow-ups by the servants over the last year, one square per follow-up period"),
				{ yes: __("Followed up"), no: __("Not followed up"), none: __("Not in a class, or the period is still running") }, "followups_html");
			to_end($h.find(".ss-sheet-followups"));
		});
		ss.show_competitions(frm);
		ss.call(HUB + "get_profile_more", { doctype, name }).then((m) => {
			$c.find(".ss-sheet-links").html(m.connections.map((g) => `<details class="ss-conn"${g.count && g.count <= 5 ? " open" : ""}>
				<summary><b>${esc(g.label)}</b> <span class="ss-badge">${g.count}</span></summary>
				${g.rows.length ? `<div class="ss-rows">${g.rows.map((r) => ss.row({ static: true,
					title: ss.link(r.doctype, r.name, r.title), sub: esc([r.sub, r.date && ss.date(r.date)].filter(Boolean).join(" · ")),
					end: r.badge ? `<span class="ss-badge">${esc(r.badge)}</span>` : "" })).join("")}</div>
					${g.count > g.rows.length ? `<p class="ss-note">${__("The latest {0} of {1}", [g.rows.length, g.count])}</p>` : ""}`
					: `<p class="ss-note">${__("None")}</p>`}</details>`).join(""));
			d.fields_dict.history.$wrapper.html(m.history.length ? `<div class="ss-rows">${m.history.map((h) => ss.row({ static: true,
				title: `<span style="font-weight:normal">${h.content}</span>`, sub: esc(`${ss.ago(h.creation)} · ${ss.moment(h.creation).format("D MMM YYYY, h:mm a")}`) })).join("")}</div>`
				: `<p class="ss-note">${__("Nothing yet")}</p>`);
		});
	};
	// how an enrollment or assignment ended, and why (as on the form); it stays in the Activity
	const end_sheet = (title, statuses, note, call) => ss.sheet({
		title,
		fields: [
			{ fieldname: "status", fieldtype: "Chips", label: __("Ended as"), reqd: 1, default: statuses[0][0],
			  options: statuses.map(([value, label]) => ({ value, label })) },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
			{ fieldname: "note", fieldtype: "HTML", options: `<p class="ss-note">${esc(note)}</p>` },
		],
		primary_label: __("End"),
		primary: (v, sd) => call(v, sd),
	});
	const LEVEL_DOCTYPE = { Church: "Church", Service: "Sunday School Service", Class: "Sunday School Class" };
	// the sheet's last block: Delete account, for whoever may (delete_account.py). Every place of his is the user's:
	// the profile, his login and all about him go. He is also elsewhere: a warning, and he only leaves the user's places.
	const DELETE_BLOCK = [{ fieldtype: "Section Break" }, { fieldname: "delete_account", fieldtype: "HTML" }];
	const delete_block = (d, doctype, s, done) => {
		const o = s.delete || {};
		if (!o.mode) return;
		const list = (titles) => titles.map((t) => `<b>${esc(t)}</b>`).join("، ");
		const remove = o.mode === "remove";
		d.fields_dict.delete_account.$wrapper.html(`<button type="button" class="btn btn-danger btn-sm ss-delete-account">${__("Delete account")}</button>
			<p class="ss-note${remove ? " warn" : ""}">${remove
				? __("He is also in {0}, which isn't yours: he is only removed from {1}, and his account stays.", [list(o.elsewhere), list(o.here)])
				: __("Deletes his profile, his login, his enrollments and assignments, attendance, follow-ups and points. It can't be undone.")}</p>`)
			.on("click", ".ss-delete-account", (e) => frappe.confirm(remove
				? __("{0} is also in {1}, which isn't yours. So he is only removed from {2}: his time there ends now, and his account stays. Remove him?",
					[`<b>${esc(s.full_name)}</b>`, list(o.elsewhere), list(o.here)])
				: __("Delete {0}'s account for good? His login, enrollments, attendance, follow-ups and points go with it.", [`<b>${esc(s.full_name)}</b>`]),
				() => ss.call("coptic_sunday_school.delete_account.delete_account", { doctype, name: s.name }, { btn: $(e.currentTarget) })
					.then((r) => { d.hide(); saved(r.mode === "remove" ? __("{0} was removed from {1}", [s.full_name, o.here.join("، ")])
						: __("{0}'s account was deleted", [s.full_name])); done(); })));
	};

	ss.student_sheet = (student, { klass, done } = {}) => {
		done = done || (() => {});
		busy(Promise.all([ss.call(HUB + "get_student", { student, klass }), ss.call(STU + "get_enrollments", { name: student }),
			ss.call(STU + "get_profile_summary", { name: student }), frappe.model.with_doctype(STUDENT)])).then(([s, e, sum]) => {
			const ro = !s.can_write;
			// a new e-mail / mobile that signs someone else in: merge him into that login (asked first), or nothing is saved
			// his e-mail / mobile changed: merged into the login that already has it, or taken off the login he shares
			// (each asked first); "no" saves nothing and leaves the sheet open
			const save = (values, merge, btn, split) => ss.call(HUB + "save_student",
				{ student, values, merge_into_login: merge ? 1 : 0, split_login: split || 0 }, { btn })
				.then((m) => m && m.contact_conflict
					? ss.merge_prompt(s.full_name, values.email !== undefined ? values.email : s.email, m.contact_conflict)
						.then((ok) => (ok ? save(values, true, btn, split) : new Promise(() => {})))
					: m && m.login_split
						? ss.split_prompt(s.full_name, m.login_split).then((ok) => (ok ? save(values, merge, btn, ok) : new Promise(() => {})))
						: m);
			const fields = [
				{ fieldname: "photo", fieldtype: "HTML" },
				...BLOCKS_HEAT,
				...form_fields(STUDENT, s, person_special(s)),
				...BLOCKS_CARDS,
				{ fieldname: "places", fieldtype: "HTML" },
				...BLOCKS_TOP,
				...BLOCKS_END,
				...DELETE_BLOCK,
			];
			const d = ss.sheet({
				title: s.full_name,
				fields,
				primary_label: ro ? undefined : __("Save"),
				primary: ro ? undefined : (v, d) => confirm_changes(fields, s, v,
					(changed) => save(changed, false, d.get_primary_btn()).then((m) => { d.hide(); saved(ss.saved_msg(m)); done(); }), () => d.hide()),
			});
			if (["first_name", "second_name", "third_name", "fourth_name"].every((k) => d.fields_dict[k])) name_row(d);
			sheet_cards_field(d, STUDENT, s, (v) => save(v).then((m) => { if (m && m.ss_queued) saved(QUEUED_MSG()); done(); }));
			delete_block(d, STUDENT, s, done);
			draw_more(d, STUDENT, student, STU, [
				// his points in each class (current ones, then the ones he left), his class's points, his attendance
				...sum.points.map((p) => stat_chip(__(p.current ? "Points in {0}: {1}" : "Points in {0} (earlier): {1}", [esc(p.class_title), p.points]),
					p.current && p.points > 0 ? "blue" : "", `/desk/class-report/${encodeURIComponent(p.class)}/points`)),
				...(sum.class_points !== null ? [stat_chip(__("Class points: {0}", [sum.class_points]), sum.class_points > 0 ? "blue" : "",
					`/desk/class-report/${encodeURIComponent(sum.class)}/class-points`)] : []),
				...(sum.recorded ? [stat_chip(__("Attendance (12 weeks): {0}/{1}", [sum.attended, sum.recorded]),
					sum.attended / sum.recorded >= 0.75 ? "green" : "orange")] : []),
			]);
			photo_block(d, { doctype: STUDENT, name: s.name, title: s.full_name, image: s.student_image, field: "student_image", ro,
				save: (v) => save(v).then(done),
				phones: [["mobile", __("Mobile")], ["father_mobile", s.father_name || __("Father")],
					["mother_mobile", s.mother_name || __("Mother")], ["parent_mobile", s.parent_name || __("Guardian")]]
					.map(([k, label]) => ({ label, number: s[k] })) });
			const draw = (e) => {
				const now = e.enrollments.filter((r) => r.status === "Active" && r.level === "Class");
				const above = e.enrollments.filter((r) => r.status === "Active" && r.level !== "Class");
				// his church and service memberships, as on the form's Enrollments tab: Move to another, End
				const place = (r) => ss.row({
					key: r.name, static: true,
					title: `${r.level === "Church" ? ss.link("Church", r.church, r.church_title) : ss.link("Sunday School Service", r.service, r.service_title)}
						<span class="ss-badge">${__(r.level)}</span>`,
					sub: esc([r.level === "Service" ? r.church_title : "", __("since {0}", [ss.date(r.start_date)])].filter(Boolean).join(" · ")),
					end: `${r.can_move ? `<md-filled-tonal-button type="button" class="ss-move sm" data-e="${esc(r.name)}">${__("Move")}</md-filled-tonal-button>` : ""}
						${r.can_end ? `<md-filled-tonal-button type="button" class="ss-end sm" data-e="${esc(r.name)}">${__("End")}</md-filled-tonal-button>` : ""}`,
				});
				const row = (r, active) => ss.row({
					key: r.name, static: true,
					title: `${ss.link("Sunday School Class", r.class, r.class_title)}${r.class === klass ? ` <span class="ss-badge blue">${__("this class")}</span>` : ""}`,
					sub: esc([r.service_title, r.church_title, active ? __("since {0}", [ss.date(r.start_date)])
						: `${__(r.status)} ${ss.date(r.end_date)}`, r.points != null ? __("{0} pts", [r.points]) : ""].filter(Boolean).join(" · ")),
					end: active ? `${r.can_award || r.can_deduct ? `<md-filled-button type="button" class="ss-points sm" data-e="${esc(r.name)}">⭐ ${__("Give points")}</md-filled-button>` : ""}
						${r.can_move ? `<md-filled-tonal-button type="button" class="ss-move sm" data-e="${esc(r.name)}">${__("Move")}</md-filled-tonal-button>` : ""}
						${r.can_end ? `<md-filled-tonal-button type="button" class="ss-end sm" data-e="${esc(r.name)}">${__("End")}</md-filled-tonal-button>` : ""}` : "",
				});
				d.fields_dict.places.$wrapper.html(`<p class="ss-note">${__("Followed up by")}: ${s.followups.length ? s.followups.map((x) => (s.can_open_servants ? ss.link("Sunday School Servant", x.servant, x.full_name, true) : esc(x.full_name))
						+ (s.followups.length > 1 ? ` (${esc(x.class_title)})` : "")).join(" · ") : __("nobody yet")}</p>
					<div class="ss-section-title">${__("Classes")}
						${e.can_add ? `<md-filled-tonal-button type="button" class="ss-join sm">+ ${__("Add to a class")}</md-filled-tonal-button>` : ""}</div>
					<div class="ss-rows">${now.map((r) => row(r, true)).join("") || ss.empty(__("In no class now."))}</div>
					<div class="ss-section-title">${__("Churches and services")}
						${e.can_add ? `<md-filled-tonal-button type="button" class="ss-add-e sm">+ ${__("Add enrollment")}</md-filled-tonal-button>` : ""}</div>
					<div class="ss-rows">${above.map(place).join("") || ss.empty(__("In no church yet."))}</div>
`);  // the ended ones are in the profile's Activity
				d.enrollments = e.enrollments;
				d.e = e;
			};
			draw(e);
			const reload = () => ss.call(STU + "get_enrollments", { name: student }).then(draw).then(done);
			const $places = ss.guard_links(d.fields_dict.places.$wrapper);
			$places.on("click", ".ss-points", (ev) => {
				const r = d.enrollments.find((x) => x.name === $(ev.currentTarget).attr("data-e"));
				ss.points_sheet({ klass: r.class, class_title: r.class_title, student, name: s.full_name,
					award: r.can_award, deduct: r.can_deduct, done: reload });
			});
			$places.on("click", ".ss-move", (ev) => {
				const r = d.enrollments.find((x) => x.name === $(ev.currentTarget).attr("data-e"));
				if (r.level !== "Class") {  // out of a church / service into another from today (the form's move_place)
					return ss.sheet({
						title: __("Move {0} out of {1}", [s.full_name, r.level === "Church" ? r.church_title : r.service_title]),
						fields: [
							{ fieldname: "node", fieldtype: "Link", options: LEVEL_DOCTYPE[r.level], label: __("To"), reqd: 1,
							  get_query: () => ({ filters: { name: ["!=", r.level === "Church" ? r.church : r.service] } }),
							  description: r.level === "Church" ? __("His services and classes in this church end too.") : __("His class in this service ends too.") },
							{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
						],
						primary_label: __("Move"),
						primary: (v, sd) => ss.call(STU + "move_place", { enrollment: r.name, ...v }, { btn: sd.get_primary_btn() })
							.then(() => { sd.hide(); saved(__("Moved")); reload(); }),
					});
				}
				class_options([r.class]).then((options) => ss.sheet({
					title: __("Move {0}", [s.full_name]),
					fields: [
						{ fieldname: "info", fieldtype: "HTML", options: `<p class="ss-note">${__("From {0}. His points and history stay with that class.", [esc(r.class_title)])}</p>` },
						{ fieldname: "new_class", fieldtype: "Select", label: __("To class"), options, reqd: 1 },
						{ fieldname: "date", fieldtype: "Date", label: __("From"), default: frappe.datetime.get_today(), reqd: 1 },
						{ fieldname: "reason", fieldtype: "Small Text", label: __("Why") },
					],
					primary_label: __("Move"),
					primary: (v, sd) => ss.call(STU + "move_enrollment", { enrollment: r.name, new_class: v.new_class, date: v.date, reason: v.reason },
						{ btn: sd.get_primary_btn() }).then(() => { sd.hide(); saved(__("Moved")); reload(); }),
				}));
			});
			$places.on("click", ".ss-end", (ev) => {
				const r = d.enrollments.find((x) => x.name === $(ev.currentTarget).attr("data-e"));
				ss.sheet({
					title: __("{0} leaves {1}", [s.full_name, { Class: r.class_title, Service: r.service_title, Church: r.church_title }[r.level]]),
					fields: [
						{ fieldname: "status", fieldtype: "Chips", label: __("Why"), reqd: 1, default: "Completed", options: [
							{ value: "Completed", label: __("Finished the class") }, { value: "Transferred", label: __("Moved to another church") },
							{ value: "Withdrawn", label: __("Stopped coming") }] },
						{ fieldname: "reason", fieldtype: "Small Text", label: __("Notes") },
						{ fieldname: "note", fieldtype: "HTML", options: `<p class="ss-note">${esc([__("It ends now (last day: yesterday). One that started today is removed as a correction."),
							{ Church: __("His services and classes in this church end too."), Service: __("His class in this service ends too.") }[r.level]].filter(Boolean).join(" "))}</p>` },
					],
					primary_label: __("End"),
					primary: (v, sd) => ss.call(STU + "end_enrollment", { enrollment: r.name, ...v }, { btn: sd.get_primary_btn() })
						.then(() => { sd.hide(); saved(__("Ended")); reload(); }),
				});
			});
			// church → service → class, as the form's Add enrollment: a service only in one of his churches, a class only
			// in one of his services that has none of his classes yet (the server checks the same)
			$places.on("click", ".ss-add-e", () => {
				const m = d.e;
				const busy_s = m.enrollments.filter((r) => r.status === "Active" && r.level === "Class").map((r) => r.service);
				const free = m.in_services.filter((x) => !busy_s.includes(x));
				const in_ = (list) => (list.length ? list : [""]);
				const hint = (l) => ((l === "Class" && !free.length) || (l === "Service" && !m.in_churches.length)
					? `<p class="ss-note warn">${l === "Class" ? (m.in_services.length ? __("He already has a class in each of his services: use Move there, or add another service first.")
						: __("He isn't in any service yet: add the service first.")) : __("He isn't in any church yet: add the church first.")}</p>` : "");
				const sd = ss.sheet({
					title: __("Add enrollment for {0}", [s.full_name]),
					fields: [
						{ fieldname: "level", fieldtype: "Chips", label: __("Level"), reqd: 1, default: "Church",
						  options: ["Church", "Service", "Class"].map((l) => ({ value: l, label: __(l) })),
						  change: (l, sd) => {
							sd.set_df_property("node", "options", LEVEL_DOCTYPE[l]);
							sd.set_df_property("node", "label", __(l));
							sd.set_value("node", "");
							sd.fields_dict.hint.$wrapper.html(hint(l));
						  } },
						{ fieldname: "node", fieldtype: "Link", label: __("Church"), reqd: 1, options: "Church",
						  get_query: () => ({
							Class: { filters: { is_active: 1, service: ["in", in_(free)] } },
							Service: { filters: { church: ["in", in_(m.in_churches)] } },
							Church: { filters: { name: ["not in", in_(m.in_churches)] } },
						  }[sd.chips.level.get() || "Church"]) },
						{ fieldname: "hint", fieldtype: "HTML" },
						{ fieldname: "start_date", fieldtype: "Date", label: __("From"), reqd: 1, default: frappe.datetime.get_today() },
					],
					primary_label: __("Enroll"),
					primary: (v, sd) => ss.call(STU + "add_enrollment", { name: student, level: v.level, node: v.node, start_date: v.start_date },
						{ btn: sd.get_primary_btn() }).then(() => { sd.hide(); saved(__("Enrolled")); reload(); }),
				});
			});
			$places.on("click", ".ss-join", () => {
				const inside = d.enrollments.filter((r) => r.status === "Active" && r.level === "Class").map((r) => r.class);
				ss.pick_class(__("Add {0} to a class", [s.full_name]), (c) => ss.call(HUB + "enroll_student", { klass: c.name, student }, { freeze: true })
					.then(() => { saved(__("Added to {0}", [c.title])); reload(); }), inside.length === 1 ? inside[0] : null);
			});
		});
	};

	// Date of birth (to create a new person only): three boxes, day, month, year. A day starting 4-9 or a month starting
	// 2-9 is complete and moves on by itself; a single digit becomes 05 when you leave the box; Arabic digits are
	// understood. The sheet keeps YYYY-MM-DD (as the recorded person's), or nothing when it isn't a real date.
	const DOB_FIELD = { fieldname: "date_of_birth", fieldtype: "HTML", label: __("Date of birth") };
	const dob_input = (d, fieldname = "date_of_birth") => {
		const f = d.fields_dict[fieldname];
		const box = (k, ph, max, label) => `<input class="form-control dob-${k}" inputmode="numeric" autocomplete="off" maxlength="${max}"
			placeholder="${ph}" aria-label="${label}" dir="ltr" style="width:${k === "y" ? 96 : 68}px;text-align:center;font-size:16px;min-height:40px">`;
		f.$wrapper.html(`<div class="form-group"><div class="control-label">${__("Date of birth")}</div>
			<div class="ss-dob" style="display:flex;gap:8px;align-items:center">${box("d", __("DD"), 2, __("Day"))}<span>-</span>${box("m", __("MM"), 2, __("Month"))}<span>-</span>${box("y", __("YYYY"), 4, __("Year"))}</div></div>`);
		const $d = f.$wrapper.find(".dob-d"), $m = f.$wrapper.find(".dob-m"), $y = f.$wrapper.find(".dob-y");
		const ascii = (t) => t.replace(/[\u0660-\u0669]/g, (c) => c.charCodeAt(0) - 0x660).replace(/[\u06f0-\u06f9]/g, (c) => c.charCodeAt(0) - 0x6f0).replace(/\D/g, "");
		const year4 = (y) => {
			if (y.length !== 2) return y;
			const now = new Date().getFullYear(), c = now - (now % 100);
			return String(c + +y > now ? c - 100 + +y : c + +y);
		};
		const iso = () => {
			const [dd, m] = [ascii($d.val()), ascii($m.val())];
			const y = year4(ascii($y.val()));
			if (!dd || !m || y.length !== 4) return "";
			const dt = new Date(+y, +m - 1, +dd);
			if (dt.getFullYear() !== +y || dt.getMonth() !== +m - 1 || dt.getDate() !== +dd || +y < 1900 || dt > new Date()) return "";
			return `${y}-${String(+m).padStart(2, "0")}-${String(+dd).padStart(2, "0")}`;
		};
		f.get_value = iso;  // what the sheet saves
		const pad = ($b) => { const v = ascii($b.val()); if (v.length === 1) $b.val("0" + v); };
		const check = () => {
			const any = ascii($d.val()) || ascii($m.val()) || ascii($y.val());
			const full = ascii($d.val()) && ascii($m.val()) && ascii($y.val()).length >= 2;
			const bad = any && (!full || !iso());
			f.$wrapper.find(".ss-dob input").css("border-color", bad && full ? "#ba1a1a" : "");
			return !bad;
		};
		const step = ($b, $next, whole) => $b.on("input", () => {
			const v = ascii($b.val());
			$b.val(v);
			if ($next && (v.length === 2 || (v.length === 1 && +v >= whole))) { pad($b); $next.trigger("focus").trigger("select"); }
			check();
		});
		step($d, $m, 4);
		step($m, $y, 2);
		$y.on("input", () => { $y.val(ascii($y.val())); check(); });
		$d.on("blur", () => { pad($d); check(); });
		$m.on("blur", () => { pad($m); check(); });
		$y.on("blur", () => {
			const v = ascii($y.val());
			if (v.length === 2) $y.val(year4(v));
			if (!check()) frappe.show_alert({ message: __("Not a real date. Check the day, month and year."), indicator: "orange" });
		});
		for (const [$b, $prev] of [[$m, $d], [$y, $m]]) $b.on("keydown", (e) => { if (e.key === "Backspace" && !$b.val()) $prev.trigger("focus"); });
	};

	// Pressing Add on a new person: if the server finds him already in the system (name close, and his birth date or one of his
	// phones exact), he is shown at the top with his photo and Add; "Create new anyway" makes the new one regardless.
	const show_existing = (d, found, join) => {
		d.confirmed = true;  // pressing Add again (or "No, create a new one") makes the new one
		const p = ss.sheet({
			title: found.length > 1 ? __("These people are already in the system") : __("This person is already in the system"),
			html: `<p style="font-size:15px;margin:0 0 12px">${__("Is this him? Tap Add him to put him in this class instead of creating a duplicate.")}</p>
				<div class="ss-rows">${found.map((x) => ss.row({ key: x.name, image: x.image, name: x.full_name,
					title: `<b style="font-size:17px">${esc(x.full_name)}</b>`,
					end: `<md-filled-button type="button" class="sm">${__("Add him")}</md-filled-button>` })).join("")}</div>
				<div style="margin-top:18px;text-align:center"><md-text-button type="button" class="ss-anyway">${__("No, create a new one")}</md-text-button></div>`,
		});
		p.$wrapper.on("click", ".ss-row[data-key]", (e) => {
			const x = found.find((y) => y.name === $(e.currentTarget).attr("data-key"));
			if (!x) return;
			p.hide();
			join(x.name, x.full_name);
		});
		p.$wrapper.on("click", ".ss-anyway", () => {
			p.hide();
			d.get_primary_btn().trigger("click");
		});
	};

	// his e-mail / mobile already signs someone in (accounts.check_contact's answer `m`; asked for on 2026-11-10):
	// resolves true to merge him into that login (one e-mail and password for both profiles), false to change it
	ss.merge_prompt = (name, email, m) => new Promise((resolve) => {
		const esc = frappe.utils.escape_html;
		// only his masked name (Paula N**** S****) and what matched: nothing of where he serves or studies
		const rows = m.conflicts.map((c) => ss.row({ static: true, image: null, name: c.name || "?",
			title: `<bdi>${esc(c.name || __("An existing account"))}</bdi>`,
			sub: __("Same {0}", [c.by.map((b) => (b === "email" ? __("e-mail") : __("mobile"))).join(" + ")]) })).join("");
		const by_email = m.conflicts.some((c) => c.by.includes("email"));
		const p = (text, style = "") => `<p class="ss-note" style="font-size:15px;margin:0 2px 14px;${style}">${text}</p>`;
		const body = p(__("{0}'s e-mail / mobile already signs in:", [`<b>${esc(name || "")}</b>`]))
			+ `<div class="ss-merge-who">${rows}</div>`;
		let answer = false;
		const d = ss.sheet({
			title: m.can_merge ? __("Merge into one account?") : __("E-mail / mobile already in use"),
			html: `<div class="ss-confirm">${body}${m.can_merge
				? p((by_email
					? __("If you merge, the e-mail {0} and its current password will be used for both profiles.", [`<b dir="ltr">${esc(email)}</b>`])
					: __("If you merge, that login's e-mail and current password will be used for both profiles.")) + " "
					+ __("When signing in, the user chooses which profile to open, and can switch between them at the top.") + " "
					+ __("The owner of that login is told about the merge."))
					+ `<button type="button" class="btn btn-lg btn-block ss-confirm-yes">${esc(__("Merge into one account"))}</button>
					<button type="button" class="btn btn-lg btn-block btn-default ss-confirm-no">${esc(__("Change the e-mail / mobile"))}</button>`
				: p(m.shares ? __("{0} shares a login with others, so an e-mail / mobile that already signs in to another account can't be used for him. Change it.", [`<b>${esc(name || "")}</b>`])
					: __("They belong to more than one login, so he can't be merged. Change his e-mail or mobile."))
					+ `<button type="button" class="btn btn-lg btn-block ss-confirm-yes">${esc(__("Change the e-mail / mobile"))}</button>`}</div>`,
		});
		d.$wrapper.find(".ss-confirm-yes").on("click", () => { answer = m.can_merge; d.hide(); });
		d.$wrapper.find(".ss-confirm-no").on("click", () => d.hide());
		d.$wrapper.on("hidden.bs.modal", () => resolve(answer));
	});

	// he shares one login with others (merged) and his e-mail / mobile was changed to a new one (accounts.login_split's
	// `info`; asked for on 2026-11-10): saving takes him off it, to a login of his own with the new details
	ss.split_prompt = (name, info) => new Promise((resolve) => {
		const esc = frappe.utils.escape_html;
		const word = (b) => (b === "email" ? __("e-mail") : __("mobile"));
		const changed = info.by.map(word).join(" + ");
		const kept = ["email", "mobile"].filter((b) => !info.by.includes(b)).map(word).join(" + ");  // what still matches the shared login
		const p = (t) => `<p class="ss-note" style="font-size:15px;margin:0 2px 14px">${t}</p>`;
		const keep_text = () => __("{0} stays on the shared login and signs in with its {1} only. The new {2} is saved on his profile, but it is not used to sign in.", [esc(name), kept, changed]);
		const split_text = () => __("The accounts will no longer be merged: {0} will sign in with the new {1}, and choose a password for it with a code. The others keep the current login.", [esc(name), changed]);
		let answer = 0;
		const d = ss.sheet({
			title: __("Separate from the shared account?"),
			html: `<div class="ss-confirm">${p(__("{0} shares one login with {1}.", [`<b>${esc(name)}</b>`, esc(info.others.join("، "))]))}
				${kept ? `<label class="ss-keep" style="display:flex;gap:10px;align-items:flex-start;margin:0 2px 12px;font-size:15px;cursor:pointer">
					<input type="checkbox" class="ss-keep-merged" checked style="width:20px;height:20px;margin:2px 0 0;flex:none">
					<span>${__("Keep on the shared account")}</span></label>` : ""}
				<div class="ss-keep-note">${p(kept ? keep_text() : split_text())}</div>
				<button type="button" class="btn btn-lg btn-block ss-confirm-yes">${esc(__("Save"))}</button>
				<button type="button" class="btn btn-lg btn-block btn-default ss-confirm-no">${esc(__("Cancel"))}</button></div>`,
		});
		const $w = d.$wrapper;
		$w.find(".ss-keep-merged").on("change", (e) => $w.find(".ss-keep-note").html(p(e.currentTarget.checked ? keep_text() : split_text())));
		$w.find(".ss-confirm-yes").on("click", () => { answer = kept && $w.find(".ss-keep-merged").prop("checked") ? 2 : 1; d.hide(); });
		$w.find(".ss-confirm-no").on("click", () => d.hide());
		$w.on("hidden.bs.modal", () => resolve(answer));
	});

	// A new student in a class, as Sons of Light's Add Student (asked for on 2026-11-23: "the same fields, choosable
	// options and behaviour"): first a search by his name and birth date, or his national ID; whoever is found joins
	// the class; "Nothing found, add new" opens the form with what was searched for.
	ss.add_student_sheet = (klass, title, done) => {
		if (!RULES().search_first) return new_student_form(klass, title, done, {});
		const join = (sd, student, name) => ss.call(HUB + "enroll_student", { klass, student }, { freeze: true })
			.then(() => { sd.hide(); saved(__("{0} added to {1}", [name, title])); done(); });
		const d = ss.sheet({
			title: __("Add Student"),
			fields: [
				{ fieldname: "search_by", fieldtype: "Select", label: __("Search by"), default: "Personal Info",
				  options: [{ value: "Personal Info", label: __("Personal Info") }, { value: "National ID", label: __("National ID") }] },
				{ fieldname: "full_name", fieldtype: "Data", label: __("Name"), depends_on: "eval:doc.search_by!='National ID'" },
				{ ...DOB_FIELD, depends_on: "eval:doc.search_by!='National ID'" },
				{ fieldname: "national_id", fieldtype: "Data", label: __("National ID"), depends_on: "eval:doc.search_by=='National ID'" },
				{ fieldname: "found", fieldtype: "HTML" },
			],
			primary_label: __("Search"),
			primary: (v, sd) => {
				const by_id = v.search_by === "National ID";
				if (by_id ? !(v.national_id || "").trim() : !(v.full_name || "").trim() || !v.date_of_birth) {
					return frappe.msgprint(by_id ? __("Enter the national ID.") : __("Enter the name and the date of birth."));
				}
				ss.call(HUB + "search_students", { klass, ...(by_id ? { national_id: v.national_id } : { full_name: v.full_name, date_of_birth: v.date_of_birth }) },
					{ btn: sd.get_primary_btn() }).then((found) => {
					const $f = sd.fields_dict.found.$wrapper.html(`${found.length ? `<p class="ss-note" style="font-size:15px;margin:12px 0 8px">${
						__("Is this him? Tap Add him to put him in this class instead of creating a duplicate.")}</p>
						<div class="ss-rows">${found.map((x) => ss.row({ key: x.name, image: x.image, name: x.full_name,
							title: `<b style="font-size:17px">${esc(x.full_name)}</b>`,
							end: `<md-filled-button type="button" class="sm">${__("Add him")}</md-filled-button>` })).join("")}</div>` : ""}
						<button type="button" class="btn btn-lg btn-block ss-add-new" style="margin-top:14px">${
							esc(found.length ? __("Not him: add new") : __("Nothing Found, Add New"))}</button>`);
					$f.off("click").on("click", ".ss-row[data-key]", (e) => {
						const x = found.find((y) => y.name === $(e.currentTarget).attr("data-key"));
						x && join(sd, x.name, x.full_name);
					}).on("click", ".ss-add-new", () => {
						sd.hide();
						new_student_form(klass, title, done, by_id ? { national_id: v.national_id.trim() }
							: { ...split_name(v.full_name), date_of_birth: v.date_of_birth });
					});
				});
			},
		});
		dob_input(d);
		return d;
	};

	// the four parts of a typed name, compound first words kept together (as person.split_name)
	const split_name = (full) => {
		const words = (full || "").trim().split(/\s+/).filter(Boolean), parts = [];
		for (let i = 0; i < words.length; i++) {
			if (["عبد", "ابو", "أبو", "ام", "أم"].includes(words[i]) && i + 1 < words.length) parts.push(`${words[i]} ${words[++i]}`);
			else parts.push(words[i]);
		}
		const p = parts.length > 4 ? [...parts.slice(0, 3), parts.slice(3).join(" ")] : parts;
		return { first_name: p[0] || "", second_name: p[1] || "", third_name: p[2] || "", fourth_name: p[3] || "" };
	};

	// Sons of Light's "Extra Info": each one added from a list, only those chosen are on the form
	const EXTRA_INFO = ["deacon", "confession_father", "other_services", "spouse_name", "school_or_college", "hobbies",
		"marriage_date", "notes", "other_churches", "followup_servant", "siblings", "facebook"];
	const PARENT_KINDS = [["father", __("Father")], ["mother", __("Mother")], ["parent", __("Parent")]];

	// the form itself, in Sons of Light's order; `start`: what the search step already has
	const new_student_form = (klass, title, done, start) => busy(Promise.all([frappe.model.with_doctype(STUDENT),
		ss.call(HUB + "new_student_defaults", { klass })])).then(([, defaults]) => {
		const meta = (k) => frappe.meta.get_docfield(STUDENT, k) || {};
		const lbl = (k, fallback) => __(meta(k).label || fallback || k);
		const f = (fieldname, fieldtype, label, extra) => ({ fieldname, fieldtype, label, ...extra });
		const rules = { ...RULES(), ...(defaults.rules || {}) };
		const link_df = (k, label, extra) => f(k, "Link", label, { options: meta(k).options, link_filters: meta(k).link_filters, reqd: rules.sol_form ? 1 : 0,
			change: PLACE_CHAIN.includes(k) ? place_changed(k) : undefined, ...extra });
		let photo = "";
		const fields = [
			{ fieldname: "photo", fieldtype: "HTML" },
			...name_fields(f).map((df) => ({ ...df, label: { first_name: __("First"), second_name: __("Middle 1"),
				third_name: __("Middle 2"), fourth_name: __("Last") }[df.fieldname] })),
			f("national_id", "Data", __("National ID")),
			{ fieldname: "gender", fieldtype: "Chips", label: __("Gender"), reqd: 1, options: GENDER },
			f("mobile", "Data", __("Mobile Number"), { options: "Phone", description: __("He can also sign in with it") }),
			f("land_line", "Data", __("Phone Number"), { options: "Phone" }),
			f("email", "Data", __("E-mail"), { options: "Email", depends_on: "eval:!doc.no_email", mandatory_depends_on: "eval:!doc.no_email" }),
			f("no_email", "Check", __("Don't have email"), { description: __("In case the user has no email press here") }),
			f("user_name", "Data", __("User Name"), { depends_on: "eval:doc.no_email" }),
			DOB_FIELD,
			link_df("educational_system", __("Educational system"), {
				change() { const sd = this.layout; sd && !sd._filling && sd.get_value("school_grade") && sd.set_value("school_grade", ""); } }),
			link_df("school_grade", __("Grade /Academic Year")),
			link_df("country", __("Country")),
			link_df("state", __("State")),
			link_df("city", __("City")),
			link_df("area", __("Area")),
			f("address", "Small Text", __("Address (Example:9th Oxford Street)"), { reqd: 1 }),
			f("address_line_2", "Data", __("Address 2 (Example: Second Floor, Apartment 5)")),
			f("postal_code", "Data", __("Zip/Postal Code")),
			f("location_hints", "Data", __("Landmark")),
			LOCATION_FIELD,
			f("latitude", "Float", __("Latitude"), { hidden: 1, precision: 7 }),
			f("longitude", "Float", __("Longitude"), { hidden: 1, precision: 7 }),
			f("sb_parents", "Section Break", __("Parent Information")),
			f("add_parent", "HTML"),
			...PARENT_KINDS.flatMap(([who, label]) => [
				f(`show_${who}`, "Check", "", { hidden: 1 }),
				f(`sb_${who}`, "Section Break", label, { depends_on: `eval:doc.show_${who}` }),
				f(`${who}_name`, "Data", __("Name"), { mandatory_depends_on: `eval:doc.show_${who}` }),
				f(`${who}_mobile`, "Data", __("Parent Mobile Number"), { options: "Phone" }),
				f(`${who}_email`, "Data", __("E-mail"), { options: "Email" }),
			]),
			f("sb_extra", "Section Break", __("Extra Info")),
			f("add_extra", "HTML"),
			...EXTRA_INFO.flatMap((k) => [f(`show_${k}`, "Check", "", { hidden: 1 }),
				f(k, meta(k).fieldtype || "Data", lbl(k), { depends_on: `eval:doc.show_${k}` })]),
		];
		const d = ss.sheet({
			title: __("Add a student to {0}", [title]),
			fields,
			primary_label: __("Add"),
			primary: (v, sd) => check_new(v) && no_login_ok(v).then((ok) => ok && add(v, sd, false)),
		});
		name_row(d);
		dob_input(d);
		location_button(d);
		// what is filled already: the search, the church's place and the class's usual grade (Sons of Light fills these)
		d._filling = true;
		for (const [k, t] of Object.entries(defaults.titles || {})) frappe.utils.add_link_title(meta(k).options, defaults.values[k], t);
		const preset = { ...defaults.values, ...start };
		Promise.all(Object.entries(preset).filter(([k]) => d.fields_dict[k] && k !== "date_of_birth").map(([k, val]) => d.set_value(k, val)))
			.then(() => { d._filling = false; });
		if (start.date_of_birth) {
			const [y, m, dd] = start.date_of_birth.split("-");
			d.fields_dict.date_of_birth.$wrapper.find(".dob-d").val(dd).end().find(".dob-m").val(m).end().find(".dob-y").val(y);
		}
		// his photo (before he exists: uploaded on its own, put on him when he is added)
		const draw_photo = () => d.fields_dict.photo.$wrapper.html(`<div style="display:flex;flex-direction:column;align-items:center;gap:8px;margin-bottom:10px">
			${ss.avatar(photo, "", 88)}<md-text-button type="button" class="ss-add-photo">${photo ? __("Change photo") : __("Add Photo")}</md-text-button></div>`);
		draw_photo();
		d.fields_dict.photo.$wrapper.on("click", ".ss-add-photo", () => ss.pick_photo({ doctype: "", name: "", field: "" })
			.then((url) => { if (url) { photo = url; draw_photo(); } }));
		// "+" Parent: Father, Mother or Parent; "+" Extra Info: any of the twelve
		const plus = (label) => `<md-filled-tonal-button type="button" class="sm ss-plus">+ ${esc(label)}</md-filled-tonal-button>`;
		d.fields_dict.add_parent.$wrapper.html(plus(__("Add parent"))).on("click", ".ss-plus", () => {
			const left = PARENT_KINDS.filter(([who]) => !d.get_value(`show_${who}`));
			if (!left.length) return;
			const c = ss.sheet({ title: __("Choose Parent:"), html: `<div class="ss-confirm">${left.map(([who, label]) =>
				`<button type="button" class="btn btn-lg btn-block btn-default" data-who="${who}">${esc(label)}</button>`).join("")}</div>` });
			c.$wrapper.on("click", "[data-who]", (e) => { d.set_value(`show_${e.currentTarget.dataset.who}`, 1); c.hide(); });
		});
		d.fields_dict.add_extra.$wrapper.html(plus(__("Extra Info"))).on("click", ".ss-plus", () => {
			const c = ss.sheet({
				title: __("Extra Info"),
				fields: [{ fieldname: "pick", fieldtype: "Chips", label: __("Extra Info"), multi: 1,
					default: EXTRA_INFO.filter((k) => d.get_value(`show_${k}`)), options: EXTRA_INFO.map((k) => ({ value: k, label: lbl(k) })) }],
				primary_label: __("Add"),
				primary: (pv, cs) => { for (const k of EXTRA_INFO) d.set_value(`show_${k}`, (pv.pick || []).includes(k) ? 1 : 0); cs.hide(); },
			});
		});
		// Sons of Light's checks, with its words, before anything is sent (the server checks them again)
		const check_new = (v) => {
			const need = [];
			if (rules.sol_form && !v.date_of_birth) need.push(__("Date of birth"));
			if (rules.sol_form) for (const k of ["educational_system", "school_grade", ...PLACE_CHAIN]) if (!v[k]) need.push(d.fields_dict[k].df.label);
			if (need.length) { frappe.msgprint(__("Required: {0}", [need.join("، ")])); return false; }
			if ((v.address || "").trim().length < rules.min_address) { frappe.msgprint(__("Address must not be less than {0} characters", [rules.min_address])); return false; }
			if (rules.need_mobile && !["mobile", "father_mobile", "mother_mobile", "parent_mobile"].some((k) => (v[k] || "").trim())) {
				frappe.msgprint(__("Please enter at least one mobile number.")); return false;
			}
			return true;
		};
		// no e-mail and no mobile: he can't sign in (Sons of Light says so too, then adds him)
		const no_login_ok = (v) => (+v.no_email && !(v.mobile || "").trim()
			? ss.confirm({ title: __("Invalid Email Address"), message: __("This user won't be able to login to the app"), yes: __("Ok") })
			: Promise.resolve(true));
		const add = (v, sd, merge) => {
			const rest = {};
			for (const k of ["national_id", "land_line", "user_name", "educational_system", "school_grade", ...PLACE_CHAIN, "address_line_2",
				"postal_code", "location_hints", "latitude", "longitude",
				...PARENT_KINDS.flatMap(([who]) => (+v[`show_${who}`] ? [`${who}_name`, `${who}_mobile`, `${who}_email`] : [])),
				...EXTRA_INFO.filter((k) => +v[`show_${k}`])]) {
				if (v[k] !== undefined && v[k] !== "") rest[k] = v[k];
			}
			if (photo) rest.student_image = photo;
			return ss.call(HUB + "add_student", { klass, first_name: v.first_name, second_name: v.second_name, third_name: v.third_name,
				fourth_name: v.fourth_name, gender: v.gender, date_of_birth: v.date_of_birth, mobile: v.mobile, email: +v.no_email ? null : v.email,
				no_email: +v.no_email ? 1 : 0, address: v.address, father_mobile: +v.show_father ? v.father_mobile : null,
				mother_mobile: +v.show_mother ? v.mother_mobile : null, values: rest, confirmed: sd.confirmed || merge ? 1 : 0,
				merge_into_login: merge ? 1 : 0 }, { btn: sd.get_primary_btn() })
				.then((r) => {
					if (r.duplicates) return show_existing(sd, r.duplicates, (student, name) => join(sd, student, name));
					if (r.contact_conflict) {
						const name = [v.first_name, v.second_name, v.third_name, v.fourth_name].filter(Boolean).join(" ");
						return ss.merge_prompt(name, v.email, r.contact_conflict).then((ok) => ok
							? add(v, sd, true)
							: sd.fields_dict.email && sd.fields_dict.email.$input && sd.fields_dict.email.$input.focus());
					}
					sd.hide();
					saved(__("Student added"));
					done();
				});
		};
		const join = (sd, student, name) => ss.call(HUB + "enroll_student", { klass, student }, { freeze: true })
			.then(() => { sd.hide(); saved(__("{0} added to {1}", [name, title])); done(); });
		return d;
	});

	// ---- a servant ----
	ss.servant_sheet = (servant, { klass, roles, can_end, done } = {}) => {
		done = done || (() => {});
		busy(Promise.all([ss.call(HUB + "get_servant", { servant }), ss.call(SRV + "get_profile_summary", { name: servant }),
			frappe.model.with_doctype(SERVANT)])).then(([s, p]) => {
			const ro = !s.can_write;
			const save = (values, btn, split, merge) => ss.call(HUB + "save_servant", { servant, values, merge_into_login: merge ? 1 : 0, split_login: split || 0 }, { btn })
				.then((m) => (m && m.contact_conflict  // a contact that signs someone in: merged into a student's login (asked first), or changed
					? ss.merge_prompt(s.full_name, values.email !== undefined ? values.email : s.email, m.contact_conflict)
						.then((ok) => (ok ? save(values, btn, split, true) : new Promise(() => {})))
					: m && m.login_split  // taken off a login he shares: asked first
					? ss.split_prompt(s.full_name, m.login_split).then((ok) => (ok ? save(values, btn, ok, merge) : new Promise(() => {})))
					: m));
			let fields;
			const here = klass ? p.assignments.filter((a) => a.class === klass && a.scope_type === "Class" && ["Active", "Scheduled"].includes(a.status)) : [];
			const role_here = (here.find((a) => a.assignment_role === "Class Supervisor") || here[0] || {}).assignment_role;
			const d = ss.sheet({
				title: s.display_name || s.full_name,  // a priest with his title
				fields: (fields = [
					{ fieldname: "photo", fieldtype: "HTML" },
					...BLOCKS_HEAT,
					// another servant's e-mail is for those who manage servants (the server doesn't send it to others)
					...form_fields(SERVANT, s, { ...person_special(s),
						status: (df) => ({ ...df, description: __("Inactive ends all his assignments.") }) }),
					...BLOCKS_CARDS,
					...(klass && here.length && (roles || []).length > 1 && p.assignments.some((a) => here.includes(a) && a.can_set_role) ? [{ fieldname: "role", fieldtype: "Chips", label: __("His role in this class"),
						default: role_here, options: roles.map((r) => ({ value: r, label: __(r) })),
						change: (v, sd) => v && v !== role_here && ss.call(HUB + "set_servant_role", { klass, servant, role: v }, { freeze: true })
							.then(() => { saved(); done(); sd.hide(); }) }] : []),
					{ fieldname: "places", fieldtype: "HTML" },
					...BLOCKS_TOP,
					...BLOCKS_END,
					...DELETE_BLOCK,
				]),
				primary_label: ro ? undefined : __("Save"),
				primary: ro ? undefined : (v, d) => confirm_changes(fields.filter((df) => df.fieldname !== "role"), s, v,
					(changed) => save(changed, d.get_primary_btn()).then(() => { d.hide(); saved(); done(); }), () => d.hide()),
				secondary_label: klass && here.length && can_end ? __("Remove from this class") : undefined,
				secondary: klass && here.length && can_end ? (v, d) => frappe.confirm(__("Remove {0} from this class? His time here stays in the history.", [esc(s.full_name)]),
					() => ss.call(HUB + "end_class_servant", { klass, servant }, { freeze: true }).then(() => { d.hide(); saved(__("Removed")); done(); })) : undefined,
			});
			if (["first_name", "second_name", "third_name", "fourth_name"].every((k) => d.fields_dict[k])) name_row(d);
			const stats = (p) => [
				stat_chip(__("Active assignments: {0}", [p.assignments.filter((a) => a.status === "Active" && !a.is_membership).length]), "blue"),
				...(p.recorded ? [stat_chip(__("Attendance (12 weeks): {0}/{1}", [p.attended, p.recorded]), p.attended / p.recorded >= 0.75 ? "green" : "orange")] : []),
			];
			sheet_cards_field(d, SERVANT, s, (v) => save(v).then(done));
			delete_block(d, SERVANT, s, done);
			draw_more(d, SERVANT, servant, SRV, stats(p));
			photo_block(d, { doctype: SERVANT, name: s.name, title: s.full_name, image: s.servant_image, field: "servant_image", ro,
				save: (v) => save(v).then(done), phones: [{ label: __("Mobile"), number: s.mobile }] });
			const draw = (p) => {
				const now = p.assignments.filter((a) => ["Active", "Scheduled"].includes(a.status) && !a.is_membership);  // church / service membership is not a role: it comes with a class or a role, so it is not listed
				const mine = [...now.filter((a) => a.status === "Active" && a.granted !== false).reduce((m, a) => m.set(a.assignment_role, [...(m.get(a.assignment_role) || []), a.scope_title]), new Map())];
				const row = (a, active) => ss.row({
					key: a.name, static: true,
					title: `${esc(__(a.assignment_role))}${a.granted === false ? ` <span class="ss-badge orange">${__("Not granted")}</span>` : ""} · ${a.scope_doctype ? ss.link(a.scope_doctype, a.scope_name, a.scope_title) : esc(a.scope_title)}`,
					sub: esc([a.scope_type === "Class" ? a.service_title : a.scope_type === "Service" ? a.church_title : "",
						active ? (a.status === "Scheduled" ? __("from {0}", [ss.date(a.start_date)]) : __("since {0}", [ss.date(a.start_date)]))
							: `${__(a.status)} ${ss.date(a.end_date)}`].filter(Boolean).join(" · ")),
					end: active && a.can_end ? `${a.can_set_role && a.scope_type === "Class" ? `<md-filled-tonal-button type="button" class="ss-role sm" data-a="${esc(a.name)}">${__("Role")}</md-filled-tonal-button> ` : ""}${a.can_move ? `<md-filled-tonal-button type="button" class="ss-move-a sm" data-a="${esc(a.name)}">${__("Move")}</md-filled-tonal-button> ` : ""}<md-filled-tonal-button type="button" class="ss-end sm" data-a="${esc(a.name)}">${__("End")}</md-filled-tonal-button>` : "",
				});
				// his login's roles, as on the form (edited on the User, by administrators)
				const login = p.user ? `<div class="ss-section-title">${__("Login & roles")}</div>
					<p>${(p.roles || []).map((r) => `<span class="indicator-pill ${r.startsWith("SS ") ? "blue" : "gray"}" style="margin:2px">${esc(__(r))}</span>`).join("")
						|| `<span class="ss-note">${__("Roles are visible to administrators only.")}</span>`}</p>
					${window.ss_free && ss_free() ? `<p class="ss-note">${__("Roles and permissions are managed on the user:")} ${ss.link("User", p.user, `${p.user} → ${__("Roles & Permissions")}`, true, true)}</p>` : ""}` : "";
				d.fields_dict.places.$wrapper.html(`${mine.length ? `<p style="margin:4px 0"><b>${__("His roles")}:</b> ${mine.map(([role, places]) => `<span class="indicator-pill green" style="margin:2px">${esc(__(role))}: ${places.map(esc).join("، ")}</span>`).join("")}</p>` : ""}<div class="ss-section-title">${__("Where he serves")}
						${p.can_assign ? `<md-filled-tonal-button type="button" class="ss-join sm">+ ${__("Add to a class")}</md-filled-tonal-button>
							<md-filled-tonal-button type="button" class="ss-assign sm">+ ${__("Add assignment")}</md-filled-tonal-button>` : ""}</div>
					<div class="ss-rows">${now.map((a) => row(a, true)).join("") || ss.empty(__("He serves nowhere now."))}</div>${login}`);
				d.assignments = p.assignments;
				d.p = p;
			};
			draw(p);
			const reload = () => ss.call(SRV + "get_profile_summary", { name: servant })
				.then((p) => { draw(p); d.fields_dict.stats.$wrapper.find(".ss-stat-chips").html(stats(p).join("")); }).then(done);
			const $places = ss.guard_links(d.fields_dict.places.$wrapper);
			$places.on("click", ".ss-end", (ev) => {
				const a = d.assignments.find((x) => x.name === $(ev.currentTarget).attr("data-a"));
				end_sheet(__("End {0} as {1} in {2}", [s.full_name, __(a.assignment_role), a.scope_title]),
					[["Completed", __("Completed")], ["Moved", __("Moved")], ["Withdrawn", __("Withdrawn")]],
					__("It ends now. Ending a church or service ends what he has inside it too."),
					(v, sd) => ss.call(SRV + "end_assignment", { name: a.name, status: v.status, reason: v.reason }, { btn: sd.get_primary_btn() })
						.then(() => { sd.hide(); saved(__("Ended")); reload(); }));
			});
			// any role he may be given, anywhere (the form's Add assignment): church → service → class, a service only in
			// one of his churches, a class only in one of his services (ServantAssignment.check_parent checks the same)
			$places.on("click", ".ss-assign", () => {
				const m = d.p, role_scope = m.role_scope, all = Object.keys(role_scope);
				const LABEL = { "Sunday School Class": "Class", "Sunday School Service": "Service", Church: "Church", Governorate: "Governorate", Diocese: "Diocese" };
				const in_ = (list) => (list.length ? list : [""]);
				const hint = () => "";  // his church and service come with the role
				const target = (sd) => role_scope[sd.get_value("assignment_role")];
				const sd = ss.sheet({
					title: __("Add assignment for {0}", [s.full_name]),
					fields: [
						{ fieldname: "assignment_role", fieldtype: "Select", label: __("Role"), reqd: 1, default: all[0],
						  options: all.map((r) => ({ value: r, label: __(r) })),
						  onchange: () => {
							const t = target(sd);
							sd.set_df_property("scope_name", "options", t);
							sd.set_df_property("scope_name", "label", __(LABEL[t] || t));
							sd.set_value("scope_name", "");
							sd.fields_dict.hint.$wrapper.html(hint(t));
						  } },
						{ fieldname: "scope_name", fieldtype: "Link", label: __(LABEL[role_scope[all[0]]] || "Where"), reqd: 1, options: role_scope[all[0]],
						  get_query: () => ({ "Sunday School Class": { filters: { is_active: 1 } } }[target(sd)] || {}) },
						{ fieldname: "hint", fieldtype: "HTML", options: hint(role_scope[all[0]]) },
						{ fieldname: "start_date", fieldtype: "Date", label: __("From"), reqd: 1, default: frappe.datetime.get_today() },
						{ fieldname: "end_date", fieldtype: "Date", label: __("To") },
					],
					primary_label: __("Assign"),
					primary: (v, sd) => ss.call(SRV + "add_assignment", { servant, ...v }, { btn: sd.get_primary_btn() })
						.then(() => { sd.hide(); saved(__("Assigned")); reload(); }),
				});
			});
			// the same role somewhere else from today (a class from the class list); this one ends as Moved
			$places.on("click", ".ss-move-a", (ev) => {
				const a = d.assignments.find((x) => x.name === $(ev.currentTarget).attr("data-a"));
				const move = (to, sd) => ss.call(SRV + "move_assignment", { name: a.name, scope_name: to },
					sd ? { btn: sd.get_primary_btn() } : { freeze: true }).then(() => { sd && sd.hide(); saved(__("Moved")); reload(); });
				if (a.scope_type === "Class") {
					return ss.pick_class(__("Move {0} from {1} to…", [s.full_name, a.scope_title]), (c) =>
						frappe.confirm(__("Move {0} to {1} as {2}?", [esc(s.full_name), esc(c.title), esc(__(a.assignment_role))]), () => move(c.name)), a.scope_name);
				}
				ss.sheet({
					title: __("Move {0} from {1}", [s.full_name, a.scope_title]),
					fields: [{ fieldname: "to", fieldtype: "Link", options: a.scope_doctype, label: __("To"), reqd: 1,
						get_query: () => ({ filters: { name: ["!=", a.scope_name] } }),
						description: a.assignment_role.endsWith("Servant") && a.scope_type !== "Class"
							? __("What he has inside {0} ends too.", [a.scope_title]) : __("He stays {0} there, from today.", [__(a.assignment_role)]) }],
					primary_label: __("Move"),
					primary: (v, sd) => move(v.to, sd),
				});
			});
			// his role in one class: Class Servant ↔ Class Supervisor (the new one starts today, the other ends)
			$places.on("click", ".ss-role", (ev) => {
				const a = d.assignments.find((x) => x.name === $(ev.currentTarget).attr("data-a"));
				const choices = { Class: ["Class Servant", "Class Supervisor"] }[a.scope_type];
				const label = { Class: __("His role in this class"), Service: __("His role in this service"), Church: __("His role in this church") }[a.scope_type];
				ss.sheet({
					title: __("{0} in {1}", [s.full_name, a.scope_title]),
					fields: [{ fieldname: "role", fieldtype: "Chips", label, reqd: 1, default: a.assignment_role,
						options: choices.map((r) => ({ value: r, label: __(r) })) }],
					primary_label: __("Save"),
					primary: (v, sd) => v.role === a.assignment_role ? sd.hide()
						: (a.scope_type === "Class"
							? ss.call(HUB + "set_servant_role", { klass: a.class, servant, role: v.role }, { btn: sd.get_primary_btn() })
							: ss.call("coptic_sunday_school.structure.set_level_role", { level: a.scope_type, node: a.scope_name, servant, role: v.role }, { btn: sd.get_primary_btn() }))
							.then(() => { sd.hide(); saved(); reload(); }),
				});
			});
			$places.on("click", ".ss-join", () => ss.pick_class(__("Add {0} to a class", [s.full_name]), (c) => ss.sheet({
				title: __("{0} in {1}", [s.full_name, c.title]),
				fields: [{ fieldname: "role", fieldtype: "Chips", label: __("As"), reqd: 1, default: "Class Servant",
					options: [{ value: "Class Servant", label: __("Class Servant") }, { value: "Class Supervisor", label: __("Class Supervisor") }] }],
				primary_label: __("Add"),
				primary: (v, sd) => ss.call(HUB + "add_class_servant", { klass: c.name, role: v.role, servant }, { btn: sd.get_primary_btn() })
					.then((r) => { sd.hide(); r.pending ? waiting(r) : saved(__("Added to {0}", [c.title])); reload(); }),
			})));
		});
	};

	// he serves in another service: its supervisor must say yes first (join_requests.py)
	const waiting = (r) => frappe.msgprint({ title: __("Waiting for approval"), indicator: "orange",
		message: __("He already serves in {0}. Its supervisor was asked, and he is added once they approve.", [r.services.map(ss.esc).join(", ")]) });

	// a servant joins a class: one already in the system (found by name or mobile), or a new one
	ss.add_servant_sheet = (klass, title, { roles, can_create, done, level = "Class" }) => {
		// `klass` is the class, or the service / church when `level` says so (a church or service supervisor adding from People)
		const add = (args, btn) => ss.call(HUB + (level === "Class" ? "add_class_servant" : "add_servant_at"),
			level === "Class" ? { klass, role: d.chips.role.get() || roles[0], ...args } : { node: klass, role: d.chips.role.get() || roles[0], ...args },
			{ btn, freeze: !btn });
		const finish = (name, r) => { d.hide(); r && r.pending ? waiting(r) : saved(__("{0} added to {1}", [name, title])); done(); };
		const d = ss.sheet({
			title: __("Add a servant to {0}", [title]),
			fields: [
				{ fieldname: "dupes", fieldtype: "HTML" },
				{ fieldname: "role", fieldtype: "Chips", label: __("As"), reqd: 1, default: roles[0], options: roles.map((r) => ({ value: r, label: __(r) })) },
				...name_fields(plain),
				{ fieldname: "gender", fieldtype: "Chips", label: __("Gender"), reqd: 1, options: GENDER },
				DOB_FIELD,
				{ fieldname: "mobile", fieldtype: "Data", options: "Phone", label: __("Mobile"), description: __("He can also sign in with it") },
				...contact_fields(plain),
			],
			primary_label: can_create ? __("Add new servant") : __("Find and add servant"),
			primary: (v, d) => add({ first_name: v.first_name, second_name: v.second_name, third_name: v.third_name,
				fourth_name: v.fourth_name, gender: v.gender, date_of_birth: v.date_of_birth, mobile: v.mobile, address: v.address, email: v.no_email ? null : v.email,
				no_email: v.no_email ? 1 : 0, confirmed: d.confirmed ? 1 : 0 }, d.get_primary_btn()).then((r) => {
				if (!r.duplicates) return finish(joined(v));
				show_existing(d, r.duplicates, (name, full_name) => add({ servant: name }).then((r) => finish(full_name, r)));
			}),
		});
		name_row(d);
		dob_input(d);
		return d;
	};
	// People page, + on Servants: the role first (only those below his own), then where: a class, service, church, governorate
	// or diocese he may give it in. Church and service membership come with the role.
	ss.add_servant_anywhere = (done) => ss.call(HUB + "get_servant_places").then((m) => {
		if (!m.roles.length) return frappe.msgprint(__("You can't add servants here."));
		const by = Object.fromEntries(m.roles.map((r) => [r.role, r]));
		const options = (role) => by[role].places.map((x) => ({ value: x.name, label: [x.title, x.parent].filter(Boolean).join(" · ") }));
		const first = m.roles[0].role;
		ss.sheet({
			title: __("Add a servant"),
			fields: [
				{ fieldname: "role", fieldtype: "Chips", label: __("As"), reqd: 1, default: first,
				  options: m.roles.map((r) => ({ value: r.role, label: __(r.role) })),
				  change: (role, sd) => { sd.set_df_property("node", "label", __(by[role].level)); sd.set_df_property("node", "options", options(role)); sd.set_value("node", options(role)[0].value); } },
				{ fieldname: "node", fieldtype: "Select", label: __(by[first].level), reqd: 1, options: options(first), default: options(first)[0].value },
			],
			primary_label: __("Next"),
			primary: (v, sd) => {
				const { role, node } = v;
				const title = (options(role).find((o) => o.value === node) || {}).label || node;
				sd.hide();
				ss.add_servant_sheet(node, title, { roles: [role], can_create: m.can_create, done, level: by[role].level });
			},
		});
	});
})();
