// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// The class report (class_report.py): My class's first tab, the class at a glance (the last meeting's students and
// servants, follow-up since that meeting, the attendance trend, who to reach, birthdays), and the report pages
// behind it (page class-report: /desk/class-report/<class>/<report>). Material 3 cards, rings and bars
// (public/js/vendor/material-web.js); styles in public/css/ss_report.css.
(() => {
	const API = "coptic_sunday_school.class_report.";
	const STUDENT = "Sunday School Student", SERVANT = "Sunday School Servant", MEETING = "Sunday School Meeting";
	const esc = (s) => ss.esc(s);
	const svg = (d, size = 22) => `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="currentColor" aria-hidden="true"><path d="${d}"/></svg>`;
	const I = {
		group: svg("M16 11c1.66 0 2.99-1.34 2.99-3S17.66 5 16 5s-3 1.34-3 3 1.34 3 3 3zm-8 0c1.66 0 2.99-1.34 2.99-3S9.66 5 8 5 5 6.34 5 8s1.34 3 3 3zm0 2c-2.33 0-7 1.17-7 3.5V19h14v-2.5c0-2.33-4.67-3.5-7-3.5zm8 0c-.29 0-.62.02-.97.05 1.16.84 1.97 1.97 1.97 3.45V19h6v-2.5c0-2.33-4.67-3.5-7-3.5z"),
		phone: svg("M6.62 10.79a15.05 15.05 0 0 0 6.59 6.59l2.2-2.2a1 1 0 0 1 1.02-.24c1.12.37 2.33.57 3.57.57a1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1.02z"),
		person: svg("M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"),
		event: svg("M17 12h-5v5h5v-5zM16 1v2H8V1H6v2H5c-1.11 0-1.99.9-1.99 2L3 19c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2h-1V1h-2zm3 18H5V8h14v11z"),
		cake: svg("M12 6c1.11 0 2-.9 2-2 0-.38-.1-.73-.29-1.03L12 0l-1.71 2.97c-.19.3-.29.65-.29 1.03 0 1.1.9 2 2 2zm6 3h-5V7h-2v2H6c-1.66 0-3 1.34-3 3v1.54c0 1.08.88 1.96 1.96 1.96.52 0 1.02-.2 1.38-.57l2.14-2.13 2.13 2.13c.74.74 2.03.74 2.77 0l2.14-2.13 2.13 2.13c.37.37.86.57 1.38.57 1.08 0 1.96-.88 1.96-1.96V12C21 10.34 19.66 9 18 9zm-1.4 6.99-1.07-1.07-1.08 1.07c-1.3 1.3-3.58 1.31-4.89 0l-1.07-1.07-1.09 1.07C6.75 16.64 5.88 17 4.96 17c-.73 0-1.4-.23-1.96-.61V21c0 .55.45 1 1 1h16c.55 0 1-.45 1-1v-4.61c-.56.38-1.23.61-1.96.61-.92 0-1.79-.36-2.44-1.01z"),
		warn: svg("M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"),
		star: svg("M12 17.27 18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z"),
		trend: svg("M3.5 18.49l6-6.01 4 4L22 6.92l-1.41-1.41-7.09 7.97-4-4L2 16.99z"),
		table: svg("M3 3v18h18V3H3zm8 16H5v-6h6v6zm0-8H5V5h6v6zm8 8h-6v-6h6v6zm0-8h-6V5h6v6z"),
		off: svg("M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zM4 12c0-4.42 3.58-8 8-8 1.85 0 3.55.63 4.9 1.69L5.69 16.9A7.902 7.902 0 0 1 4 12zm8 8c-1.85 0-3.55-.63-4.9-1.69L18.31 7.1A7.902 7.902 0 0 1 20 12c0 4.42-3.58 8-8 8z"),
		bars: svg("M5 9.2h3V19H5zM10.6 5h2.8v14h-2.8zm5.6 8H19v6h-2.8z"),
		history: svg("M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42A8.954 8.954 0 0 0 13 21a9 9 0 0 0 0-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z"),
		chev: svg("M8.59 16.59 13.17 12 8.59 7.41 10 6l6 6-6 6z", 20),
		back: svg("M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z"),
		wa: ss.icons.wa,
		plus: svg("M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"),
		bolt: svg("M7 2v11h3v9l7-12h-4l4-8z"),
		trophy: svg("M19 5h-2V3H7v2H5c-1.1 0-2 .9-2 2v1c0 2.55 1.92 4.63 4.39 4.94.63 1.5 1.98 2.63 3.61 2.96V19H7v2h10v-2h-4v-3.1c1.63-.33 2.98-1.46 3.61-2.96C19.08 12.63 21 10.55 21 8V7c0-1.1-.9-2-2-2zM5 8V7h2v3.82C5.84 10.4 5 9.3 5 8zm14 0c0 1.3-.84 2.4-2 2.82V7h2v1z"),
		news: svg("M18 11v2h4v-2h-4zm-2 6.61c.96.71 2.21 1.65 3.2 2.39.4-.53.8-1.07 1.2-1.6-.99-.74-2.24-1.68-3.2-2.4-.4.54-.8 1.08-1.2 1.61zM20.4 5.6c-.4-.53-.8-1.07-1.2-1.6-.99.74-2.24 1.68-3.2 2.4.4.53.8 1.07 1.2 1.6.96-.72 2.21-1.65 3.2-2.4zM4 9c-1.1 0-2 .9-2 2v2c0 1.1.9 2 2 2h1v4h2v-4h1l5 3V6L8 9H4zm11.5 3c0-1.33-.58-2.53-1.5-3.35v6.69c.92-.81 1.5-2.01 1.5-3.34z"),
	};
	const METHOD_ICON = { "WhatsApp": I.wa, "Phone Call": I.phone, "In Person": I.person };
	const REPORTS = [
		{ key: "followups", icon: I.phone, title: __("Follow-up visits"), sub: __("Every call and visit, who was reached and who wasn't"), featured: true },
		{ key: "attendance-sheet", icon: I.table, title: __("Monthly attendance sheet"), sub: __("Who came, meeting by meeting") },
		{ key: "absent", icon: I.off, title: __("Absent students"), sub: __("Who missed meetings, to reach them") },
		{ key: "meetings", icon: I.event, title: __("Meetings"), sub: __("Each meeting's attendance and lesson") },
		{ key: "points", icon: I.star, title: __("Students' points"), sub: __("Who has the most, and every point given") },
		{ key: "class-points", icon: I.trend, title: __("Class points"), sub: __("The class's points and its place in the service") },
		{ key: "classes", icon: I.bars, title: __("Classes' attendance"), sub: __("This service's classes side by side") },
		{ key: "contacts", icon: I.group, title: __("Contact details"), sub: __("Every number, to call or message") },
		{ key: "meeting", icon: I.event, title: __("Meeting"), hidden: true },  // one meeting: /class-report/<class>/meeting/<name>
	];

	const ratio = (a, b) => (b ? Math.max(0, Math.min(1, a / b)) : 0);
	const pct = (a, b) => Math.round(100 * ratio(a, b));
	const tone = (a, b) => (!b || a == null ? "" : ratio(a, b) >= 0.75 ? "good" : ratio(a, b) >= 0.5 ? "mid" : "low");
	const frac = (a, b) => `<span class="ssr-frac"><b class="${a == null ? "ssr-none" : ""}">${a == null ? "?" : a}</b><span>/${b}</span></span>`;
	const ring = (a, b, size = "") => `<div class="ssr-ring ${size}"><md-circular-progress value="${ratio(a, b)}"></md-circular-progress>
		<span>${a == null ? "—" : pct(a, b) + "%"}</span></div>`;
	const bar = (a, b) => `<md-linear-progress value="${ratio(a, b)}" class="ssr-bar ${tone(a, b)}"></md-linear-progress>`;
	const day = (d) => ss.moment(d).format("ddd D MMM");
	const page_url = (klass, report) => `/desk/class-report/${encodeURIComponent(klass)}/${report}`;
	const meeting_url = (klass, name) => `${page_url(klass, "meeting")}/${encodeURIComponent(name)}`;
	const section = (icon, title, extra = "") => `<div class="ssr-section">${icon}<span>${esc(title)}</span>${extra}</div>`;
	const person = (doctype, name, full_name, image, sub, end, size = 40) => ss.row({
		static: true, image: image || null, name: full_name, size,
		title: ss.link(doctype, name, full_name), sub, end,
	});
	const contact = (phones) => (phones || []).some((p) => p.number)
		? `<div class="ssr-contact" data-phones="${esc(JSON.stringify(phones))}">
			<button type="button" class="ss-ibtn wa" data-how="wa" aria-label="${__("WhatsApp")}">${I.wa}</button>
			<button type="button" class="ss-ibtn call" data-how="call" aria-label="${__("Call")}">${I.phone}</button></div>`
		: `<span class="ss-note">${__("No phone numbers.")}</span>`;
	// a long list shows its first few rows and a "Show all" button (wired in wire_contacts)
	const FEW = 5;
	const capped = (rows, cls = "") => `<div class="ss-rows ${cls} ${rows.length > FEW ? "ssr-capped" : ""}">${rows.join("")}</div>`
		+ (rows.length > FEW ? `<md-text-button class="ssr-all">${esc(__("Show all {0}", [rows.length]))}</md-text-button>` : "");
	// the call / WhatsApp buttons anywhere in $el
	const wire_contacts = ($el) => $el.on("click", ".ssr-contact .ss-ibtn", (e) => {
		e.preventDefault();
		e.stopPropagation();
		ss.contact_click(JSON.parse($(e.currentTarget).closest(".ssr-contact").attr("data-phones")), $(e.currentTarget).attr("data-how"));
	}).on("click", ".ssr-all", (e) => {
		$(e.currentTarget).prev(".ssr-capped").removeClass("ssr-capped");
		$(e.currentTarget).remove();
	});

	// Back (the page's arrow or the browser's) comes back where the page was scrolled. The desk's pages share one
	// scroller (.main-section) that is reset on every route, so each route's position is kept here and put back
	// once the page has drawn again, only when the route was reached by going back.
	const scroll_at = {};
	let went_back = false;
	const scroller = () => document.querySelector(".main-section") || document.scrollingElement;
	// by the address itself: it changes before the desk resets the scroller, so a reset never counts for the page left
	// (not while a page reached by going back is drawing: the desk's reset would overwrite its place)
	const remember = () => { if (!went_back) scroll_at[location.pathname] = scroller().scrollTop; };
	let settle;
	let watching = false;
	const watch_scroll = () => {
		if (watching) return;
		watching = true;
		window.addEventListener("popstate", () => {
			went_back = true;
			clearTimeout(settle);
			settle = setTimeout(() => { went_back = false; }, 4000);  // a page that never puts its place back
		});
		document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("a[href]")) remember(); }, true);
		// once the scrolling pauses, not at every scroll event: reading scrollTop there laid the page out again and again,
		// 0.4 s of a few swipes on an old phone (2026-11-18); a tap on a link records it at once (above)
		let paused;
		scroller().addEventListener("scroll", () => { clearTimeout(paused); paused = setTimeout(remember, 120); }, { passive: true });
	};
	const restore_scroll = () => {
		if (!went_back) return;
		went_back = false;
		const y = scroll_at[location.pathname];
		if (y) requestAnimationFrame(() => { scroller().scrollTop = y; });
	};

	const stat = ({ href, icon, label, a, b, sub, chips = "" }) => `
		<a class="ssr-stat-link" href="${href}"><md-elevated-card class="ssr-stat ${tone(a, b)}">
			<div class="ssr-stat-head">${icon}<span>${label}</span></div>
			<div class="ssr-stat-body"><div>${frac(a, b)}<div class="ssr-stat-sub">${sub}</div>${chips}</div>${ring(a, b)}</div>
			<md-ripple></md-ripple>
		</md-elevated-card></a>`;
	const chip = (text, cls = "") => `<span class="ssr-chip ${cls}">${text}</span>`;

	// ---- My class → Home: the class (or the service, the church) at a glance ----
	// Arranged as widgets are on an iPhone's home screen (asked for on 2026-11-04): Edit, or holding a piece, makes them
	// all rock; drag one to its new place, − takes it off, the shapes on it make it small, medium or large, and + shows
	// the widgets to add (those taken off and more: home_widgets.py) as they will look. Nothing is kept until Done;
	// Cancel leaves Home as it was. The arrangement is the user's own for each level, kept in this browser; the profile
	// changes to approve always stay on top.
	const WIDGETS_API = "coptic_sunday_school.home_widgets.get_widgets";
	const home = ($el, level, name, get, c) => {
		$el.html(`<div class="ssr"><div class="ssr-loading"><md-circular-progress indeterminate></md-circular-progress></div></div>`);
		wire_contacts($el);
		watch_scroll();
		const b = { $el, level, name, c, w: {}, editing: false };
		wire_board(b);
		// arranging ends, with nothing kept, once Home is left: another tab or page (Home no longer on show), the app or
		// الخدمات closed (ss_hidden: ss_offline.js)
		const leave = () => b.editing && b.leave();
		document.addEventListener("ss-hidden", leave);
		window.addEventListener("pagehide", leave);
		new IntersectionObserver((seen) => seen.forEach((e) => e.isIntersecting || leave())).observe($el[0]);
		// Home is asked again each time its tab is shown (so its numbers are fresh), and drawn again only when the answer is
		// not what is on show: drawing it all again was 1.5 s of an old phone at every switch back to it (2026-11-18)
		const refresh_widgets = () => {
			const keys = [...b.asked];
			if (!keys.length) return;
			ss.call(WIDGETS_API, { level, name, keys }).then((r) => {
				const old = {};
				keys.forEach((k) => { if (k in b.w) old[k] = b.w[k]; });
				if (JSON.stringify(r) === JSON.stringify(old) || b.editing) return;
				Object.assign(b.w, r);
				draw_board(b);
			});
		};
		const load = (again) => get(again).then((s) => {
			const sig = JSON.stringify(s);
			const same = again && b.sig === sig && !b.editing && $el.find(".ssr-board .ssr-piece").length;
			b.sig = sig;
			if (same) refresh_widgets();
			else {
				Object.assign(b, { s, w: {}, asked: new Set() });
				$el.find(".ssr").html(`<div class="ssr-changes"></div><div class="ssr-board"></div>`);
				draw_board(b);
			}
			restore_scroll();
			if (level === "Class") profile_changes($el.find(".ssr-changes"), c, () => load(true));
		});
		load();
		return () => load(true);
	};
	const summary = ($el, c) => home($el, "Class", c.name, () => ss.call(API + "get_summary", { klass: c.name }), c);

	// a piece's size (asked for on 2026-11-04: full control of it), "w.h" on Home's grid: w its width in columns (of 4 on a
	// wide screen; on a phone 1 is half the row and more all of it), h its height in rows of half a small square (2: a
	// square; 0: as tall as what is in it). What is in a piece of a set height is made as big as the piece holds (fit).
	// Its kind's size until the user changes it; squares: only squares (a student's widget)
	const KINDS = {
		stat: { size: "1.2" },  // a big number: half the row on a phone (the default since 2026-11-18)
		fact: { size: "1.2" },  // a small card
		report: { size: "2.0" },  // a report's link
		box: { size: "2.0", min_h: 2 },  // a few buttons
		profile: { size: "1.2", squares: true },  // one student
		list: { size: "4.0", min_h: 2, min_scale: 0.8 },  // its words kept readable: what does not fit fades out (more)
	};
	const MAX_H = 12;
	const dims = (z) => { const [w, h] = String(z).split(".").map(Number); return { w, h }; };
	// its shape, for what is drawn in it: s(mall) one column, a number or a name; m(edium) more, a list's first three
	// (when as tall as it); l(arge) the whole row
	const shape = (z) => { const { w } = dims(z); return w === 1 ? "s" : w === 4 ? "l" : "m"; };
	// the sizes to tap (the + sheet, and a square-only piece's)
	const presets = (p) => (p.squares ? [["1.2", __("Small")], ["2.4", __("Large")]]
		: [["1.2", __("Small")], [p.kind === "list" ? "2.0" : dims(p.size).w > 1 ? p.size : "2.2", __("Medium")], [p.kind === "list" ? "4.0" : "4.4", __("Large")]]);
	// pieces that did the same, made one with a choice (asked for on 2026-11-04); choose: the choice's name, its
	// choices and the first; req(choice): the key its data is asked for by (home_widgets.get_widgets), if any. The
	// choice shows on the piece and changes there, or while arranging (then kept on Done)
	const ABSENT = () => ({ key: "absent", icon: I.off, label: __("Absent from the last meetings"), desc: __("Those who missed each of the last meetings, to reach them"),
		choose: { label: __("How many meetings"), first: 2, choices: [1, 2, 3, 4, 5, 6].map((n) => ({ value: n, label: n === 1 ? __("The last meeting") : __("The last {0} meetings", [n]) })) },
		req: (n) => `absent:${n}` });
	const BIRTHDAYS = () => ({ key: "birthdays", icon: I.cake, label: __("Birthdays"), desc: __("The birthdays coming or just gone, to wish them"),
		choose: { label: __("When"), first: "next14", choices: [["next7", __("The next week")], ["next14", __("The next 2 weeks")], ["next30", __("The next month")],
			["prev7", __("The past week")], ["prev14", __("The past 2 weeks")], ["prev30", __("The past month")]].map(([value, label]) => ({ value, label })) },
		req: (when) => `birthdays:${when}` });
	const FOLLOW_UP = () => ({ key: "by_servant", icon: I.phone, label: __("Follow-up"), desc: __("Each servant's follow-up, or only the students given to you"),
		choose: { label: __("Show"), first: "all", choices: [{ value: "all", label: __("By servant") }, { value: "mine", label: __("Mine") }] },
		req: (who) => (who === "mine" ? "my_followups" : null) });
	// the user's own follow-up since the last meeting (2026-11-16): on a class's Home from the start, an extra elsewhere
	const MY_FOLLOWUP = (extra) => ({ key: "my_followup", icon: I.phone, label: __("My follow-up since the last meeting"),
		desc: __("How many students you followed up since the last meeting, and how many of those given to you"), server: true, size: "1.2", extra });
	// each piece: its key, icon, name, kind and (for the + sheet) what it shows; extra: not on Home until added; server:
	// its data comes from home_widgets.py. "student" is only in the + sheet: adding it asks which student, and puts
	// "student:<name>" on Home (as many students as one likes)
	const PIECES = (level) => [
		...(level === "Class" ? CLASS_PIECES() : PLACE_PIECES(level)),
		{ key: "quick", icon: I.bolt, label: __("Shortcuts"), desc: __("The tabs used most, one tap away"), kind: "box", extra: true },
		...(level === "Class" ? [] : [MY_FOLLOWUP(true)]),
		{ key: "not_followed", icon: I.phone, label: __("Still to follow up"), desc: __("The students no one has followed up since the last meeting, to call them"), extra: true, server: true },
		{ key: "new_students", icon: I.group, label: __("New students"), desc: __("The students who joined in the last 30 days"), extra: true, server: true },
		{ key: "month", icon: I.trend, label: __("This month"), desc: __("Attendance this month beside last month"), kind: "stat", extra: true, server: true },
		{ key: "top_students", icon: I.star, label: __("Most points"), desc: __("The students with the most points over the time you choose"), extra: true,
			choose: { label: __("Period"), first: 30, choices: RANGE_OPTIONS.map((o) => ({ value: +o.value, label: o.label })) }, req: (days) => `top_students:${days}` },
		{ key: "competitions", icon: I.trophy, label: __("Competitions"), desc: __("The running competitions and who leads them"), extra: true, server: true },
		{ key: "announcements", icon: I.news, label: __("Announcements"), desc: __("The latest announcements the students see"), extra: true, server: true },
		...(level === "Class" ? [{ key: "lesson_rota", icon: I.person, label: __("Next lessons"), desc: __("Who explains the next lessons"), extra: true, server: true }]
			: [{ key: "attention", icon: I.warn, label: __("Classes to look at"), desc: __("Classes with no recent meeting, little follow-up, students absent twice or no servants"), extra: true },
				{ key: "meetings_today", icon: I.event, label: __("Meeting today"), desc: __("The classes that meet today"), extra: true }]),
		{ key: "no_phone", icon: I.off, label: __("Students without a phone"), desc: __("Students with no number of their own or a parent's"), extra: true, server: true },
		{ key: "student", icon: I.person, label: __("Student"), desc: __("A student's photo, points and last meetings, and their numbers to call"), kind: "profile", extra: true },
	].map((p) => ({ kind: "list", ...KINDS[p.kind || "list"], ...p }));  // a piece's own least height or scale over its kind's
	const LAYOUT = (level) => (level === "Class" ? "report-layout:" : `home-layout:${level}:`) + frappe.session.user;
	// the order, the pieces taken off and the sizes chosen; one added to the app since: in its first place, or, if extra, off
	const fill = (level, saved) => {
		const all = PIECES(level), known = (k) => k.startsWith("student:") || all.some((p) => p.key === k);
		const order = (saved.order || []).filter(known), hidden = (saved.hidden || []).filter(known);
		all.forEach((p, i) => {
			if (order.includes(p.key)) return;
			if (p.extra) { order.push(p.key); hidden.push(p.key); } else order.splice(i, 0, p.key);
		});
		return { order, hidden, sizes: { ...saved.sizes }, choices: { ...saved.choices } };
	};
	const layout = (level) => fill(level, ss.store(LAYOUT(level)) || {});
	// while arranging, what is changed is a draft (b.draft), kept only on Done
	const arranged = (b) => (b.editing ? b.draft : layout(b.level));
	// key → its piece (a student's widget: as "student", with its own key)
	const pieces_of = (level) => {
		const all = Object.fromEntries(PIECES(level).map((p) => [p.key, p]));
		return (k) => all[k] || (k.startsWith("student:") ? { ...all.student, key: k, server: true } : null);
	};
	const size_of = (p, l) => {
		const OLD = { s: "1.2", m: dims(p.size).w > 1 ? p.size : "2.2", l: "4.0" };  // as kept before 2026-11-04
		const z = OLD[l.sizes[p.key]] || l.sizes[p.key];
		const ok = new RegExp(`^[1-4]\\.([0-9]|1[0-${MAX_H % 10}])$`).test(z || "");
		if (!ok || (p.squares && !presets(p).some(([x]) => x === z))) return p.size;
		const { w, h } = dims(z);
		return h && h < (p.min_h || 1) ? `${w}.${p.min_h}` : z;
	};
	const choice_of = (p, l) => (!p.choose ? undefined : p.choose.choices.some((c) => c.value === l.choices[p.key]) ? l.choices[p.key] : p.choose.first);
	// the key the piece's data is asked for by, null when it needs none from the server
	const req_of = (p, l) => (p.req ? p.req(choice_of(p, l)) : p.server ? p.key : null);

	// asks for the widgets' data by these keys (req_of) not asked for yet (each once); null when there are none
	const fetch_widgets = (b, keys) => {
		const want = [...new Set(keys.filter((k) => k && !b.asked.has(k)))];
		if (!want.length) return null;
		want.forEach((k) => b.asked.add(k));
		return ss.call(WIDGETS_API, { level: b.level, name: b.name, keys: want }).then((r) => { Object.assign(b.w, r); });
	};
	// (key, size, choice) → the piece's html, "" when it has nothing to show now. A piece with a choice is drawn by a
	// function of it, its choice beside its name (a button to change it)
	const renderer = (b) => {
		const base = b.level === "Class" ? render_summary(b.s, b.c) : place_pieces(b.s);
		const full = { ...base, ...extra_pieces(b, base) }, small = smalls(b), get = pieces_of(b.level);
		const at = (v, c) => (typeof v === "function" ? v(c) : v);
		return (k, z, c) => {
			if (k.startsWith("student:")) return student_card(b.w[k]) || "";
			const size = shape(z), html = (size === "s" && small[k] !== undefined ? at(small[k], c) : at(full[k], c)) || "";
			const p = get(k), now = p && p.choose && p.choose.choices.find((x) => x.value === c);
			return now && size !== "s" ? html.replace("</span>", `</span><button class="ssr-choose">${esc(now.label)} ▾</button>`) : html;  // after the section's name
		};
	};
	// a piece with nothing to show now, while arranging and in the + sheet
	const ghost = (p) => `<md-outlined-card class="ssr-ghost"><div class="ssr-fact">${p.icon}<div>
		<div class="ssr-fact-value">${esc(p.label)}</div><div class="ssr-fact-label">${esc(__("Nothing to show now"))}</div></div></div></md-outlined-card>`;
	// a size's picture: its box, as the piece would sit
	const sz = (z) => { const { w, h } = dims(z); return `<i class="ssr-sz" style="width:${4 + w * 4}px;height:${h ? 3 + h * 2.5 : 12}px"></i>`; };
	const sizer = (list, at, cls) => `<div class="${cls}">${list.map(([z, name]) => `<button data-size="${z}" class="${z === at ? "on" : ""}">${sz(z)}${esc(name)}</button>`).join("")}</div>`;
	// a piece: its size on the grid (--w, --h), what is in it in .ssr-fit (made to fit it: fit_all); while arranging, −, its
	// size handle (drag it, or tap it for the sizes) and ⚙ for its choice
	const piece = (p, z, html, editing) => {
		const { w, h } = dims(z);
		return `<div class="ssr-piece ${shape(z)} ${h ? "" : "fit"} ${h === 1 ? "short" : ""} ${p.kind}" data-piece="${esc(p.key)}" data-size="${z}" ${p.min_scale ? `data-least="${p.min_scale}"` : ""} style="--w:${w};--h:${h || 2}">${editing
			? `<button class="ssr-hide" aria-label="${esc(__("Remove"))}">−</button><button class="ssr-resize" aria-label="${esc(__("Size"))}" title="${esc(__("Size"))}"></button>${p.choose
				? `<button class="ssr-choose-corner ssr-choose" aria-label="${esc(p.choose.label)}">⚙</button>` : ""}` : ""}<div class="ssr-frame"><div class="ssr-fit">${html || ghost(p)}</div></div></div>`;
	};
	// the grid's measures: its columns, the gap, a column's width and a row's height (half a small square, less the gap)
	const grid_of = (g) => {
		const cs = getComputedStyle(g), gap = parseFloat(cs.columnGap) || 12, cols = cs.gridTemplateColumns.split(" ").length;
		const col = (g.clientWidth - gap * (cols - 1)) / cols;
		return { cols, gap, col, u: Math.max(16, (col - gap) / 2), rtl: cs.direction === "rtl" };
	};
	// a piece's height, and what is in it as big as its frame holds (scaled, its words wrapping at the width it then has);
	// one as tall as what is in it: as many rows as that takes. The frame (the widget's border) is not scaled
	// rows_only: its place on the grid alone, without measuring what is in it (drawn now, fitted on the next frame)
	const fit = (el, m, rows_only) => {
		const frame = el.querySelector(":scope > .ssr-frame"), box = frame && frame.firstElementChild;
		if (!box) return;
		const h = +el.style.getPropertyValue("--h");
		if (!el.classList.contains("fit")) el.style.setProperty("--rows", Math.round(h * m.u + h * m.gap));
		if (rows_only) return;
		Object.assign(box.style, { transform: "", width: "", height: "" });
		// its height on the grid, in rows of 1px (with the gap under it): a set one, or what is in it, exactly
		if (el.classList.contains("fit")) return el.style.setProperty("--rows", Math.ceil(box.offsetHeight + frame.offsetHeight - frame.clientHeight + m.gap));
		const W = frame.clientWidth, H = frame.clientHeight;
		if (!W || !H) return;
		const fits = (z) => {
			Object.assign(box.style, { width: `${W / z}px`, height: "auto" });
			return box.scrollWidth <= W / z + 1 && box.offsetHeight <= H / z + 1;
		};
		// A first guess from one measure at the frame's width (what is in it keeps about its area as it wraps narrower or
		// wider), then a step or two either way and two halvings: four or five measures a piece rather than eleven, each
		// laying out this piece alone (.ssr-frame's contain, ss_report.css). Eleven took 4 s on an old phone (2026-11-18).
		const least = +el.getAttribute("data-least") || 0.55;
		Object.assign(box.style, { width: `${W}px`, height: "auto" });
		let z = Math.min(3, Math.max(least, Math.sqrt(H / Math.max(1, box.offsetHeight)) * (box.scrollWidth > W + 1 ? W / box.scrollWidth : 1)));
		let lo = 0, hi = 0;  // the biggest size that fits, the smallest that doesn't
		const tryz = (x) => (fits(x) ? (lo = Math.max(lo, x), true) : (hi = hi ? Math.min(hi, x) : x, false));
		if (tryz(z)) while (!hi && z < 3) tryz(z = Math.min(3, z * 1.15));
		else while (!lo && z > least) tryz(z = Math.max(least, z / 1.15));
		for (let i = 0; i < 2 && lo && hi && hi - lo > 0.02; i++) tryz((lo + hi) / 2);
		el.classList.toggle("more", !lo);  // more than it holds even at its least: it fades out at its foot
		const at = lo || least;
		Object.assign(box.style, { width: `${W / at}px`, height: `${H / at}px`, transform: `scale(${at})`, transformOrigin: m.rtl ? "top right" : "top left" });
	};
	// fitted again whenever the grid's width changes: Home turned or shown, a sheet's preview once the sheet has opened
	const fit_all = (g, rows_only) => {
		if (!g || !g.isConnected) return;
		if (window.ResizeObserver && !g.ssr_watch) {
			let w = g.clientWidth;
			g.ssr_watch = new ResizeObserver(() => { if (g.clientWidth && g.clientWidth !== w) { w = g.clientWidth; fit_all(g); } });
			g.ssr_watch.observe(g);
		}
		if (!g.clientWidth) return;
		const m = grid_of(g);
		g.querySelectorAll(":scope > .ssr-piece").forEach((el) => fit(el, m, rows_only));
	};

	const draw_board = (b) => {
		const get = pieces_of(b.level), l = arranged(b), shown = l.order.filter((k) => !l.hidden.includes(k) && get(k));
		const asking = fetch_widgets(b, shown.map((k) => req_of(get(k), l)));  // the server widgets on Home load once, then draw again
		if (asking) asking.then(() => draw_board(b));
		const html = renderer(b);
		const on = shown.filter((k) => b.editing || html(k, size_of(get(k), l), choice_of(get(k), l)));  // while arranging, empty ones too
		// Lite mode (ss_lite.js) draws the first screen's pieces now and the rest a couple at a time right after, so Home
		// shows at once on a slow phone. All of them are in what the server sent (kept for offline as ever): only the
		// drawing waits. While arranging, all at once (they are dragged).
		const token = b.draw_token = (b.draw_token || 0) + 1;
		const later = window.ss_lite && !b.editing ? on.splice(4) : [];
		const one = (k) => { const z = size_of(get(k), l); return piece(get(k), z, html(k, z, choice_of(get(k), l)), b.editing); };
		b.width = null;  // to fit again (wire_board)
		const $board = b.$el.find(".ssr-board");
		$board.html(`
			<div class="ssr-home-bar ${b.editing ? "editing" : ""}">${b.editing
				? `<md-filled-tonal-icon-button class="ssr-add" aria-label="${esc(__("Add a widget"))}">${I.plus}</md-filled-tonal-icon-button>
					<md-text-button class="ssr-edit-reset">${__("Default layout")}</md-text-button><span></span>
					<md-text-button class="ssr-edit-cancel">${__("Cancel")}</md-text-button>
					<md-filled-button class="ssr-edit-done">${__("Save")}</md-filled-button>`
				: `<span></span><md-text-button class="ssr-edit">${__("Edit")}</md-text-button>`}</div>
			${b.editing ? `<div class="ssr-home-hint">${esc(__("Drag a piece to its place and − takes it off. Drag its corner to make it bigger or smaller, or tap the corner for its sizes."))}</div>` : ""}
			<div class="ssr-pieces ${b.editing ? "editing" : ""}">${on.map(one).join("")}</div>`);
		const g = $board.find(".ssr-pieces")[0];
		fit_all(g, true);  // each in its place now; what is in them fitted once its cards and rings are drawn
		requestAnimationFrame(() => fit_all(g));
		if (later.length) {
			const more = () => {
				if (b.draw_token !== token || !g.isConnected) return;  // drawn again meanwhile
				const before = g.children.length;
				g.insertAdjacentHTML("beforeend", later.splice(0, 2).map(one).join(""));
				if (g.clientWidth) {
					const m = grid_of(g), added = [...g.children].slice(before);
					added.forEach((el) => fit(el, m, true));
					requestAnimationFrame(() => added.forEach((el) => fit(el, m)));
				}
				if (later.length) setTimeout(more, 80);
			};
			setTimeout(more, 150);
		}
		if (!b.editing) return;
		// the bar sticks right under the page's tabs as they stick (lower in the phone app, under its page head: ss_offline.js)
		const tabs = [...document.querySelectorAll("md-tabs.ss-tabs")].find((t) => t.offsetParent);
		if (tabs) $board.find(".ssr-home-bar").css("top", `${(parseFloat(getComputedStyle(tabs).top) || 0) + tabs.offsetHeight}px`);
		new Sortable($board.find(".ssr-pieces")[0], {
			draggable: ".ssr-piece",
			filter: ".ssr-hide, .ssr-resize, .ssr-choose",
			preventOnFilter: false,
			animation: 150,
			delay: 120,
			delayOnTouchOnly: true,
			onEnd: () => {
				const placed = $board.find(".ssr-piece").map((i, x) => $(x).attr("data-piece")).get();
				b.draft.order = [...placed, ...b.draft.order.filter((k) => !placed.includes(k))];
			},
		});
	};

	// + : the widgets not on Home, each as it will look at the size chosen under it (as on an iPhone); one added goes
	// to the top
	const gallery = (b) => {
		const l = b.draft, off = PIECES(b.level).filter((p) => l.hidden.includes(p.key));
		const chosen = Object.fromEntries(off.map((p) => [p.key, p.size]));
		const cols = Math.max(2, grid_of(b.$el.find(".ssr-pieces")[0] || document.body).cols || 2);
		const picked = Object.fromEntries(off.filter((p) => p.choose).map((p) => [p.key, p.choose.first]));
		const as = { sizes: {}, choices: picked };  // the pieces as chosen here
		const d = ss.sheet({ title: __("Add a widget"), html: off.length ? `<div class="ssr ssr-gallery">${off.map((p) => `
			<div class="ssr-gal" data-piece="${esc(p.key)}">
				<div class="ssr-gal-head"><span class="ssr-gallery-icon">${p.icon}</span>
					<div><b>${esc(p.label)}</b>${p.desc ? `<div class="ssr-mini">${esc(p.desc)}</div>` : ""}</div></div>
				<div class="ssr-gal-preview"></div>
				${p.choose ? `<div class="ssr-gal-choices">${p.choose.choices.map((c) => `<button data-value="${esc(String(c.value))}"
					class="${c.value === p.choose.first ? "on" : ""}">${esc(c.label)}</button>`).join("")}</div>` : ""}
				<div class="ssr-gal-foot">${sizer(presets(p), p.size, "ssr-gal-sizes")}
					<md-filled-tonal-button class="ssr-gal-add">${I.plus.replace("<svg", `<svg slot="icon"`)}${esc(__("Add"))}</md-filled-tonal-button></div>
			</div>`).join("")}</div>` : ss.empty(__("Every widget is on Home already.")) });
		let html = renderer(b);
		const draw = (p) => fit_all(d.$wrapper.find(`.ssr-gal[data-piece="${p.key}"] .ssr-gal-preview`)
			.html(`<div class="ssr-pieces ssr-pv c${cols}">${piece(p, chosen[p.key], p.key === "student" ? student_card(SAMPLE) : html(p.key, chosen[p.key], picked[p.key]))}</div>`)
			.find(".ssr-pieces")[0]);
		setTimeout(() => off.forEach(draw), 350);  // once the sheet is open, its width known
		setTimeout(() => d.$wrapper.find(".ssr-gal-preview .ssr-pieces").each((i, g) => fit_all(g)), 900);  // and once it has settled
		off.forEach(draw);
		// their data, to show them as they are
		const ask = (pieces) => {
			const asking = fetch_widgets(b, pieces.map((p) => req_of(p, as)));
			if (asking) asking.then(() => { html = renderer(b); pieces.forEach(draw); });
		};
		ask(off);
		const key = (e) => $(e.currentTarget).closest(".ssr-gal").attr("data-piece");
		d.$wrapper.on("click", ".ssr-gal-sizes button", (e) => {
			chosen[key(e)] = $(e.currentTarget).attr("data-size");
			$(e.currentTarget).addClass("on").siblings().removeClass("on");
			draw(off.find((p) => p.key === key(e)));
		});
		d.$wrapper.on("click", ".ssr-gal-choices button", (e) => {
			const p = off.find((x) => x.key === key(e));
			picked[p.key] = p.choose.choices.find((c) => String(c.value) === $(e.currentTarget).attr("data-value")).value;
			$(e.currentTarget).addClass("on").siblings().removeClass("on");
			draw(p);
			ask([p]);
		});
		const add = (k) => {
			if (!b.editing) return d.hide();  // arranging ended meanwhile (Home left)
			Object.assign(l, { order: [k, ...l.order.filter((x) => x !== k)], hidden: l.hidden.filter((x) => x !== k) });
			if (chosen[k]) l.sizes[k] = chosen[k];
			if (picked[k] !== undefined) l.choices[k] = picked[k];
			d.hide();
			draw_board(b);
		};
		d.$wrapper.on("click", ".ssr-gal-add, .ssr-gal-preview", (e) => (key(e) === "student" ? pick_student(b, add) : add(key(e))));
	};

	// a piece's sizes: its width (a phone: half or all the row; wider: ¼ to all of it) and height (rows, or as tall as what
	// is in it), seen as they change; kept in the draft on Done
	const size_sheet = (b, k) => {
		const p = pieces_of(b.level)(k), g = b.$el.find(".ssr-pieces")[0], m = grid_of(g);
		let { w, h } = dims(size_of(p, b.draft));
		const widths = m.cols === 2 ? [[1, __("Half")], [4, __("Full width")]] : [[1, "¼"], [2, "½"], [3, "¾"], [4, __("Full width")]];
		const d = ss.sheet({ title: __("Size"), html: `<div class="ssr ssr-size-sheet">
			<div class="ssr-size-preview"></div>
			${p.squares ? sizer(presets(p), `${w}.${h}`, "ssr-gal-sizes ssr-sq") : `
			<div class="ssr-size-row"><b>${esc(__("Width"))}</b><div class="ssr-gal-sizes ssr-w">${widths.map(([x, name]) =>
				`<button data-w="${x}">${esc(name)}</button>`).join("")}</div></div>
			<div class="ssr-size-row"><b>${esc(__("Height"))}</b><div class="ssr-step"><button class="ssr-h" data-d="-1" aria-label="${esc(__("Smaller"))}">−</button>
				<span class="ssr-h-now"></span><button class="ssr-h" data-d="1" aria-label="${esc(__("Bigger"))}">+</button></div>
				<div class="ssr-gal-sizes"><button class="ssr-h-fit">${esc(__("Fits its content"))}</button></div></div>`}
			<div class="ssr-size-foot"><md-filled-button class="ssr-size-done">${esc(__("Save"))}</md-filled-button></div></div>` });
		const $w = d.$wrapper, html = renderer(b), l = b.draft;
		const draw = () => {
			const z = `${w}.${h}`;
			$w.find(".ssr-w button").each((i, x) => $(x).toggleClass("on", +$(x).attr("data-w") === (m.cols === 2 && w > 1 ? 4 : w)));
			$w.find(".ssr-sq button").each((i, x) => $(x).toggleClass("on", $(x).attr("data-size") === z));
			$w.find(".ssr-h-fit").toggleClass("on", !h);
			$w.find(".ssr-h-now").text(h || "—");
			const $g = $w.find(".ssr-size-preview").html(`<div class="ssr-pieces ssr-pv c${m.cols}">${piece(p, z, html(k, z, choice_of(p, l)))}</div>`);
			fit_all($g.find(".ssr-pieces")[0]);
		};
		// the height it has now, when it was as tall as what is in it
		const now_h = () => +($(g).find(`.ssr-piece[data-piece="${k}"]`)[0] || { style: { getPropertyValue: () => 2 } }).style.getPropertyValue("--h") || 2;
		$w.on("click", ".ssr-w button", (e) => { w = +$(e.currentTarget).attr("data-w"); draw(); });
		$w.on("click", ".ssr-sq button", (e) => { ({ w, h } = dims($(e.currentTarget).attr("data-size"))); draw(); });
		$w.on("click", ".ssr-h", (e) => { h = Math.min(MAX_H, Math.max(p.min_h || 1, (h || now_h()) + +$(e.currentTarget).attr("data-d"))); draw(); });
		$w.on("click", ".ssr-h-fit", () => { h = 0; draw(); });
		$w.on("click", ".ssr-size-done", () => {
			if (b.editing) { l.sizes[k] = `${w}.${h}`; draw_board(b); }
			d.hide();
		});
		setTimeout(draw, 350);  // once the sheet is open, its width known
		draw();
	};
	// a piece's size handle: dragged, the piece takes the cells it is dragged over (to its width and height); tapped, its
	// sizes (size_sheet). Kept in the draft
	const resize = (b, e) => {
		const el = e.currentTarget.closest(".ssr-piece"), k = el.getAttribute("data-piece"), p = pieces_of(b.level)(k);
		if (p.squares) return;
		const m = grid_of(el.parentElement), r = el.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY, z0 = dims(el.getAttribute("data-size"));
		let moved = false, z = null;
		e.preventDefault();
		e.stopPropagation();
		el.classList.add("ssr-sizing"); // shown as the one being sized until the finger lifts
		const move = (ev) => {
			const dx = (ev.clientX - x0) * (m.rtl ? -1 : 1), dy = ev.clientY - y0;  // the handle at the end corner: outwards is wider
			if (!moved && Math.hypot(dx, dy) < 8) return;
			moved = true;
			const W = r.width + dx, H = r.height + dy;
			let w = Math.min(m.cols, Math.max(1, Math.round((W + m.gap) / (m.col + m.gap))));
			if (m.cols === 2) w = w === 1 ? 1 : z0.w > 1 ? z0.w : 4;
			const h = Math.min(MAX_H, Math.max(p.min_h || 1, Math.round((H + m.gap) / (m.u + m.gap))));
			if (z === `${w}.${h}`) return;
			z = `${w}.${h}`;
			el.className = el.className.replace(/\b(s|m|l|fit|short)\b/g, " ").replace(/\s+/g, " ") + ` ${shape(z)}${h === 1 ? " short" : ""}`;
			el.style.setProperty("--w", w);
			el.style.setProperty("--h", h);
			fit(el, m);
		};
		const up = () => {
			removeEventListener("pointermove", move);
			removeEventListener("pointerup", up);
			removeEventListener("pointercancel", up);
			el.classList.remove("ssr-sizing");
			if (!b.editing) return;
			if (!moved) return size_sheet(b, k);
			if (z) b.draft.sizes[k] = z;
			draw_board(b);
		};
		addEventListener("pointermove", move);
		addEventListener("pointerup", up);
		addEventListener("pointercancel", up);
	};

	// the choices of a piece with one: kept at once, or while arranging, on Done
	const choose = (b, k) => {
		const p = pieces_of(b.level)(k), l = b.editing ? b.draft : layout(b.level), now = choice_of(p, l);
		const d = ss.sheet({ title: p.choose.label, html: `<div class="ss-rows ssr-choices">${p.choose.choices.map((c) => `
			<div class="ss-row static ssr-choice" data-value="${esc(String(c.value))}"><div class="ss-row-main"><div class="ss-row-title">${esc(c.label)}</div></div>
				${c.value === now ? `<span class="ssr-chip good">✓</span>` : ""}</div>`).join("")}</div>` });
		d.$wrapper.on("click", ".ssr-choice", (e) => {
			l.choices[k] = p.choose.choices.find((c) => String(c.value) === $(e.currentTarget).attr("data-value")).value;
			if (!b.editing) ss.store(LAYOUT(b.level), l);
			d.hide();
			draw_board(b);
		});
	};

	// the student for a new student's widget: one of this Home's students not on it yet, found by a forgiving search
	const pick_student = (b, add) => {
		const d = ss.sheet({ title: __("Which student?"), html: `<input class="form-control ssr-search" type="search" placeholder="${esc(__("Search"))}">
			<div class="ssr-pick">${WAITING}</div>` });
		let all = [];
		const draw = (q) => {
			const rows = ss.fuzzy_filter(q, all, (s) => `${s.full_name} ${s.class_title || ""}`).slice(0, 60);
			d.$wrapper.find(".ssr-pick").html(rows.length ? `<div class="ss-rows">${rows.map((s) => `<div class="ss-row-pick" data-student="${esc(s.student)}">
				${ss.row({ static: true, image: s.image || null, name: s.full_name, size: 40, title: esc(s.full_name),
					sub: b.level === "Class" ? "" : esc(s.class_title || "") })}</div>`).join("")}</div>` : ss.empty(__("No students found.")));
		};
		ss.call(WIDGETS_API.replace("get_widgets", "get_student_choices"), { level: b.level, name: b.name }).then((r) => {
			all = r.filter((s) => !b.draft.order.includes("student:" + s.student));
			draw("");
		});
		d.$wrapper.on("input", ".ssr-search", (e) => draw(e.target.value));
		d.$wrapper.on("click", ".ss-row-pick", (e) => {
			d.hide();
			add("student:" + $(e.currentTarget).attr("data-student"));
		});
	};
	// a student's widget, square: the photo and name (to their sheet), the class, the points there, the last meetings
	// (a dot each: came, late, excused, absent) and the call / WhatsApp buttons; "" when they are not here any more
	const SAMPLE = { full_name: __("Student"), class_title: __("Class"), points: 0, phones: [], recent: [], sample: true };
	const MARK = { Present: "P", Late: "L", Excused: "E", Absent: "A" };
	const student_card = (s) => (s === undefined ? WAITING : !s ? "" : `<md-outlined-card class="ssr-glance ssr-kid">
		<div class="ssr-kid-top">${ss.avatar(s.image || null, s.full_name, 52)}<div class="ssr-kid-name">
			<b>${s.sample ? esc(s.full_name) : ss.link(STUDENT, s.student, s.full_name)}</b><div class="ssr-mini">${esc(s.class_title || "")}</div></div></div>
		<div class="ssr-kid-mid"><span class="ssr-chip good">${I.star}${s.points}</span><span class="ssr-kid-dots">${s.recent.map((r) =>
			`<i class="ssr-mark ${MARK[r.status] || "none"}" title="${esc(`${day(r.date)}: ${r.status ? __(r.status) : "—"}`)}"></i>`).join("")}</span></div>
		${s.phones.some((p) => p.number) ? contact(s.phones) : ""}</md-outlined-card>`);

	// the board's controls, once per tab (it is drawn again on every change)
	const wire_board = (b) => {
		const $el = b.$el, redraw = () => draw_board(b);
		// on: a draft of the arrangement to change; off: keep it (Done) or let it go (Cancel)
		const edit = (on, keep) => {
			if (on) b.draft = layout(b.level);
			else if (keep) ss.store(LAYOUT(b.level), b.draft);
			b.draft = on ? b.draft : null;
			b.editing = on;
			redraw();
		};
		b.leave = () => edit(false);
		const key = (e) => $(e.currentTarget).closest(".ssr-piece").attr("data-piece");
		$el.on("click", ".ssr-edit", () => edit(true));
		$el.on("click", ".ssr-edit-done", () => edit(false, true));
		$el.on("click", ".ssr-edit-cancel", () => edit(false));
		$el.on("click", ".ssr-add", () => gallery(b));
		$el.on("click", ".ssr-edit-reset", () => ss.confirm({ title: __("Default layout"), yes: __("Yes"), no: __("No"),
			message: __("Put Home back to its first widgets, order and sizes? It is kept when you tap Done.") }).then((yes) => {
			if (!yes || !b.editing) return;
			b.draft = fill(b.level, {});
			redraw();
		}));
		$el.on("click", ".ssr-choose", (e) => choose(b, key(e)));
		$el.on("click", ".ssr-hide", (e) => {
			const k = key(e);  // a student's widget goes; the others wait in the + sheet
			if (k.startsWith("student:")) b.draft.order = b.draft.order.filter((x) => x !== k);
			else b.draft.hidden.push(k);
			redraw();
		});
		$el.on("pointerdown", ".ssr-resize", (e) => resize(b, e));
		$el.on("click", ".ssr-resize", (e) => { if (pieces_of(b.level)(key(e)).squares) size_sheet(b, key(e)); });
		// the pieces fitted again when Home's width changes (a turned phone, a tab shown)
		if (window.ResizeObserver) new ResizeObserver(() => {
			const g = $el.find(".ssr-pieces")[0];
			if (!g || !g.clientWidth || g.clientWidth === b.width) return;
			b.width = g.clientWidth;
			fit_all(g);
		}).observe($el[0]);
		// while arranging, a piece's links and buttons do nothing; nor does the tap that ends a hold
		$el[0].addEventListener("click", (e) => {
			if (!b.held && !(b.editing && e.target.closest(".ssr-piece") && !e.target.closest(".ssr-hide, .ssr-resize, .ssr-choose"))) return;
			b.held = false;
			e.preventDefault();
			e.stopPropagation();
		}, true);
		// hold a piece (half a second, without moving) → arrange; Safari on iPhone has no long-press event of its own
		let hold, at;
		const stop = () => clearTimeout(hold);
		$el.on("pointerdown", ".ssr-piece", (e) => {
			b.held = false;
			if (b.editing) return;
			stop();
			at = [e.clientX, e.clientY];
			hold = setTimeout(() => { b.held = true; navigator.vibrate && navigator.vibrate(10); edit(true); }, 500);
		});
		$el.on("pointermove", ".ssr-piece", (e) => { if (at && Math.hypot(e.clientX - at[0], e.clientY - at[1]) > 8) stop(); });
		$el.on("pointerup pointercancel pointerleave", ".ssr-piece", stop);
		$el.on("contextmenu", ".ssr-piece", (e) => e.preventDefault());
	};

	// the pieces made small (half a row on a phone, as a small widget on an iPhone): the icon and name, one value and a
	// line under it. A piece not here is small as it is: a fact, a number card (fitted to the square: ss_report.css), or
	// Shortcuts by its style; "" has nothing to show now
	const WAITING = `<md-outlined-card class="ssr-ghost"><div class="ssr-loading sm"><md-circular-progress indeterminate></md-circular-progress></div></md-outlined-card>`;
	const smalls = (b) => {
		const P = Object.fromEntries(PIECES(b.level).map((p) => [p.key, p]));
		// v: the value (html), sub: the line under it (html), t: its tone; txt: v is words, not a number
		const g = (k, v, sub = "", href = "", t = "", txt = false) => `<a class="ssr-glance-link" ${href ? `href="${href}"` : ""}>
			<md-outlined-card class="ssr-glance ${t}"><div class="ssr-glance-head">${P[k].icon}<span>${esc(P[k].label)}</span></div>
			<div class="ssr-glance-v ${txt ? "txt" : ""}">${v}</div><div class="ssr-glance-sub">${sub}</div>${href ? "<md-ripple></md-ripple>" : ""}</md-outlined-card></a>`;
		const of = (a, n) => `<bdi>${a}<small>/${n}</small></bdi>`;
		const w = b.w, k = b.name, out = {};
		const loaded = (key, draw) => (w[key] === undefined ? WAITING : draw(w[key]));
		const birthday = (x) => esc(`${x.full_name} · ${x.in_days === 0 ? __("Today") : ss.moment(x.date).format("D MMM")}`);
		if (b.level === "Class") {
			const s = b.s, last = s.last, f = s.followup, ls = last && last.students, lv = last && last.servants;
			const met = last ? meeting_url(k, last.meeting) : page_url(k, "meetings");
			const none = esc(__("No meeting has been recorded yet"));
			out.by_servant = f.servants.length ? g("by_servant", of(f.done, f.total), esc(__("{0} servants", [f.servants.length])), page_url(k, "followups"), tone(f.done, f.total)) : "";
			const t = s.trend[s.trend.length - 1];
			out.trend = t ? g("trend", of(t.attended, t.total), esc(day(t.date)), page_url(k, "meetings"), tone(t.attended, t.total)) : "";
			for (const r of REPORTS.filter((r) => !r.hidden)) out["report:" + r.key] = `<a class="ssr-glance-link" href="${page_url(k, r.key)}">
				<md-outlined-card class="ssr-glance ssr-report ${r.featured ? "featured" : ""}"><span class="ssr-report-icon">${r.icon}</span>
				<b>${esc(r.title)}</b><md-ripple></md-ripple></md-outlined-card></a>`;
			out.lesson_rota = loaded("lesson_rota", (m) => (m.turns.length
				? g("lesson_rota", esc(m.turns[0].full_name), esc(day(m.turns[0].date)), hub_url(k, "rota"), "", true) : ""));
		} else {
			const d = b.s, t = d.totals, n = d.classes.length;
			const across = esc(n === 1 ? __("Across 1 class") : __("Across {0} classes", [n]));
			out.by_class = n ? g("by_class", of(t.followup.done, t.followup.total), across, hub_url(k, "followup"), tone(t.followup.done, t.followup.total)) : "";
			out.by_servant = d.followup_servants.length ? g("by_servant", d.followup_servants.length, esc(__("{0} servants", [d.followup_servants.length])), hub_url(k, "followup")) : "";
			out.list = d.level === "Church" ? g("list", d.services.length, esc(__("{0} services · {1} classes", [d.services.length, n])), hub_url(k, "services"))
				: g("list", n, across, hub_url(k, "classes"));
			const x = place_lists(d);
			out.attention = g("attention", x.look.length, x.look.length ? esc(x.look[0].class_title) : `✓ ${esc(__("Every class is on track"))}`, hub_url(k, "classes"), x.look.length ? "low" : "good");
			out.meetings_today = x.today.length ? g("meetings_today", x.today.length,
				esc(`${x.today[0].class_title} · ${ss.moment(x.today[0].next_meeting.start).format("h:mm a")}`), hub_url(x.today[0].class, "attendance")) : "";
			const top = x.met[0], by_follow = out.by_class;
			const by_attendance = top ? g("by_class", esc(top.class_title), of(top.last.students.attended, top.last.students.total),
				hub_url(top.class), tone(top.last.students.attended, top.last.students.total), true) : "";
			const by_points = x.ranked.length ? g("by_class", esc(x.ranked[0].class_title), esc(__("{0} points", [x.ranked[0].points])), hub_url(k, "points"), "good", true) : "";
			out.by_class = (by) => (by === "attendance" ? by_attendance : by === "points" ? by_points : by_follow);
		}
		const by_servant = out.by_servant;
		out.by_servant = (who) => (who !== "mine" ? by_servant : loaded("my_followups", (m) => (m.total ? g("by_servant", of(m.done, m.total),
			esc(m.students.length ? __("{0} still to follow up", [m.students.length]) : __("You followed up everyone given to you")),
			hub_url(k, "followup"), tone(m.done, m.total)) : g("by_servant", "—", esc(__("No students are given to you to follow up."))))));
		// where each piece leads (2026-11-16: every widget opens the tab its data comes from)
		const to = (cls, place_tab) => hub_url(k, b.level === "Class" ? cls : place_tab);
		out.birthdays = (when) => loaded(`birthdays:${when}`, (m) => (m.birthdays.length ? g("birthdays", m.birthdays.length, birthday(m.birthdays[0]), to("students", "classes")) : ""));
		out.absent = (n) => loaded(`absent:${n}`, (m) => (m.students.length
			? g("absent", m.students.length, esc(n === 1 ? __("The last meeting") : __("The last {0} meetings", [n])), to("attendance", "classes"), "low") : ""));
		out.my_followup = loaded("my_followup", (m) => (!m.servant ? "" : m.given_total
			? g("my_followup", of(m.given_done, m.given_total), esc(__("You followed up {0} since {1}", [m.did, day(m.since)])), to("followup", "followup"), tone(m.given_done, m.given_total))
			: g("my_followup", m.did, esc(__("Since {0}", [day(m.since)])), to("followup", "followup"), m.did ? "good" : "")));
		out.not_followed = loaded("not_followed", (m) => g("not_followed", of(m.students.length, m.of),
			esc(m.students.length ? m.students[0].full_name : __("Everyone was followed up")), to("followup", "followup"), m.students.length ? "low" : "good", false));
		out.new_students = loaded("new_students", (m) => (m.students.length ? g("new_students", m.students.length, esc(m.students[0].full_name), to("students", "classes"), "good") : ""));
		out.next_lesson = loaded("next_lesson", (m) => (m.lesson ? g("next_lesson", esc(m.lesson.title), esc(day(m.lesson.date)), to("lessons", "classes"), "", true) : ""));
		out.month = loaded("month", (m) => {
			if (!m.this.meetings && !m.last.meetings) return "";
			const by = Math.round(m.this.rate - m.last.rate);
			return g("month", `${Math.round(m.this.rate)}%`, m.this.meetings && m.last.meetings
				? `${by >= 0 ? "▲" : "▼"} ${Math.abs(by)}% · ${esc(ss.moment(m.last.month).format("MMMM"))}` : esc(ss.moment(m.this.month).format("MMMM")),
			b.level === "Class" ? page_url(k, "meetings") : hub_url(k, "classes"), m.this.meetings ? tone(m.this.attended, m.this.total) : "");
		});
		out.top_students = (days) => loaded(`top_students:${days}`, (m) => (m.students.length
			? g("top_students", esc(m.students[0].full_name), esc(__("{0} points", [m.students[0].points])), hub_url(k, "points"), "good", true) : ""));
		out.competitions = loaded("competitions", (m) => {
			const c = m.competitions[0], r = c && c.rows[0];
			return c ? g("competitions", esc(r ? r.title : c.title), esc(c.title), frappe.utils.get_form_link("Class Competition", c.name), "", true) : "";
		});
		out.announcements = loaded("announcements", (m) => {
			const a = m.announcements[0];
			return a ? g("announcements", esc(a.title), esc(ss.ago(a.on)), hub_url(k, "news"), "", true) : "";
		});
		out.no_phone = loaded("no_phone", (m) => (m.students.length ? g("no_phone", of(m.students.length, m.of), "", to("students", "classes"), "low") : ""));
		return out;
	};

	// the widgets added with +; "" when one has nothing to show now
	const extra_pieces = (b, base) => {
		const w = b.w, k = b.name, place = b.level !== "Class", d = b.s;
		const loaded = (key, draw) => (w[key] === undefined ? WAITING : draw(w[key]));
		const where = (r) => (place ? esc(r.class_title || "") : "");
		// a section's link to the tab its data comes from (2026-11-16: every widget opens its data)
		const more = (cls_tab, place_tab, label = __("Open")) => `<a class="ssr-more" href="${hub_url(k, place ? place_tab : cls_tab)}">${esc(label)}</a>`;
		// a student in a follow-up widget (asked for on 2026-11-16): only who he is; the tap opens the Follow-up tab on his
		// row, where calling, WhatsApp and the follow-up record are (my_class.js build_followup)
		const fu_person = (x, sub) => `<a class="ssr-fu-link" href="${hub_url(k, "followup")}?fu=${encodeURIComponent(x.student)}">${ss.row({
			static: true, image: x.image || null, name: x.full_name, size: 36, title: esc(x.full_name), sub, end: `<span class="ssr-fu-go">${I.chev}</span>` })}</a>`;
		const shortcut = (tab, icon, label) => `<a class="ssr-quick-link" href="${hub_url(k, tab)}">${icon}<span>${esc(label)}</span><md-ripple></md-ripple></a>`;
		const p = {
			quick: `${section(I.bolt, __("Shortcuts"))}<md-outlined-card class="ssr-quick">${place
				? [shortcut("classes", I.bars, __("Classes")), shortcut("followup", I.phone, __("Follow-up")), shortcut("points", I.star, __("Points")),
					shortcut("servants", I.person, __("Servants")),
					`<a class="ssr-quick-link" href="/desk/church-structure">${I.table}<span>${esc(__("Churches"))}</span><md-ripple></md-ripple></a>`].join("")
				: [shortcut("attendance", I.event, __("Attendance")), shortcut("points", I.star, __("Points")), shortcut("followup", I.phone, __("Follow-up")),
					shortcut("students", I.group, __("Students")), shortcut("rota", I.person, __("Lesson Rota and Follow-up"))].join("")}</md-outlined-card>`,
			// Follow-up: by servant (Home's own), or only the students given to the user
			by_servant: (who) => (who !== "mine" ? base.by_servant : loaded("my_followups", (m) => `${section(I.phone,
				m.total ? __("My follow-up: {0} of {1}", [m.done, m.total]) : __("My follow-up"),
				`<a class="ssr-more" href="${hub_url(k, "followup")}">${__("Follow-up")}</a>`)}${!m.total ? nobody(__("No students are given to you to follow up."))
				: m.students.length ? capped(m.students.map((s) => fu_person(s, where(s))))
					: `<div class="ssr-done">✓ ${esc(__("You followed up everyone given to you"))}</div>`}`)),
			month: loaded("month", (m) => !m.this.meetings && !m.last.meetings ? "" : (() => {
				const col = (x, cls) => `<div class="ssr-month-col ${cls}">${ring(x.attended, x.total, tone(x.attended, x.total))}<div>
					<b>${esc(ss.moment(x.month).format("MMMM"))}</b><div class="ssr-mini">${esc(__("{0} meetings", [x.meetings]))}</div></div></div>`;
				const by = Math.round(m.this.rate - m.last.rate);
				return `${section(I.trend, __("This month"), (m.this.meetings && m.last.meetings
					? chip(`${by >= 0 ? "▲" : "▼"} ${Math.abs(by)}%`, by >= 0 ? "good" : "low") : "")
					+ (place ? more("", "classes") : `<a class="ssr-more" href="${page_url(k, "meetings")}">${esc(__("Open"))}</a>`))}
					<md-outlined-card class="ssr-month-card">${col(m.this, "")}${col(m.last, "last")}</md-outlined-card>`;
			})()),
			top_students: (days) => loaded(`top_students:${days}`, (m) => !m.students.length ? "" : `${section(I.star, __("Most points"), more("points", "points"))}
				<div class="ss-rows">${m.students.map((s, i) => person(STUDENT, s.student, s.full_name, s.image, "",
					`<span class="ssr-chip ${i ? "" : "good"}">${i + 1}. ${s.points}</span>`, 36)).join("")}</div>`),
			competitions: loaded("competitions", (m) => !m.competitions.length ? "" : `${section(I.trophy, __("Competitions"), more("points", "points"))}${m.competitions.map((x) => `
				<md-outlined-card class="ssr-compete"><div class="ssr-compete-head">${ss.link("Class Competition", x.name, x.title)}
					<span class="ssr-mini">${x.end_date ? esc(__("Ends {0}", [day(x.end_date)])) : ""}</span></div>
					${x.rows.map((r) => `<div class="ssr-compete-row ${r.mine ? "mine" : ""}"><span>${r.rank}. ${ss.link(r.doctype, r.name, r.title)}</span><b>${r.score}</b></div>`).join("")}
					${x.of > x.rows.length ? `<div class="ssr-mini">${esc(__("{0} taking part", [x.of]))}</div>` : ""}</md-outlined-card>`).join("")}`),
			announcements: loaded("announcements", (m) => !m.announcements.length ? "" : `${section(I.news, __("Announcements"), more("news", "news"))}
				<div class="ss-rows">${m.announcements.map((a) => ss.row({ static: true, title: ss.link("Sunday School Announcement", a.name, a.title),
					sub: `${esc(a.body)}<div class="ssr-mini">${esc(__(a.scope_type))} · ${esc(ss.ago(a.on))}</div>` })).join("")}</div>`),
			lesson_rota: loaded("lesson_rota", (m) => !m.turns.length ? "" : `${section(I.person, __("Next lessons"),
				`<a class="ssr-more" href="${hub_url(k, "rota")}">${__("All")}</a>`)}
				<div class="ss-rows">${m.turns.map((t) => ss.row({ static: true, title: ss.link(SERVANT, t.servant, t.full_name),
					end: `<span class="ssr-chip">${esc(day(t.date))}</span>` })).join("")}</div>`),
			no_phone: loaded("no_phone", (m) => !m.students.length ? "" : `${section(I.off, __("Students without a phone ({0} of {1})", [m.students.length, m.of]), more("students", "classes"))}
				${capped(m.students.map((s) => person(STUDENT, s.student, s.full_name, s.image, where(s), "", 36)), "ssr-alert")}`),
			// the birthdays of the chosen days: today's first, then the nearest; a call or a message to wish them
			birthdays: (when) => loaded(`birthdays:${when}`, (m) => !m.birthdays.length ? "" : `${section(I.cake, __("Birthdays ({0})", [m.birthdays.length]), more("students", "classes"))}
				${capped(m.birthdays.map((x) => person(STUDENT, x.student, x.full_name, x.image,
					`${x.in_days === 0 ? `<span class="ssr-chip good">🎂 ${esc(__("Today · turns {0}", [x.age]))}</span>`
						: esc(x.in_days > 0 ? __("{0} · turns {1}", [ss.moment(x.date).format("dddd D MMM"), x.age]) : __("{0} · turned {1}", [ss.moment(x.date).format("dddd D MMM"), x.age]))}${where(x) ? ` · ${where(x)}` : ""}`,
					contact(x.phones), 36)))}`),
			// those who missed each of the last n meetings (n = 1: the last meeting; once two pieces)
			absent: (n) => loaded(`absent:${n}`, (m) => !m.students.length ? "" : `${section(I.off, n === 1
				? __("Not at the last meeting ({0})", [m.students.length]) : __("Absent from the last {0} meetings ({1})", [n, m.students.length]), more("attendance", "classes"))}
				${capped(m.students.map((s) => person(STUDENT, s.student, s.full_name, s.image,
					[where(s), s.excused ? `<span class="ssr-chip">${esc(__("Excused"))}${s.excused > 1 ? ` ×${s.excused}` : ""}</span>` : ""].filter(Boolean).join(" "),
					contact(s.phones), 36)), n > 1 ? "ssr-alert" : "")}`),
			// the user's own follow-up since the last meeting: those given to him (done of all, and who is left), and how
			// many he followed up himself
			my_followup: loaded("my_followup", (m) => !m.servant ? "" : `${section(I.phone, __("My follow-up since the last meeting"), more("followup", "followup", __("Follow-up")))}
				<a class="ssr-stat-link" href="${hub_url(k, "followup")}"><md-elevated-card class="ssr-stat ${m.given_total ? tone(m.given_done, m.given_total) : m.did ? "good" : ""}">
					<div class="ssr-stat-body"><div>${m.given_total ? frac(m.given_done, m.given_total) : `<span class="ssr-frac"><b>${m.did}</b></span>`}
						<div class="ssr-stat-sub">${esc(m.given_total ? __("Of the students given to you · since {0}", [day(m.since)]) : __("Students you followed up since {0}", [day(m.since)]))}</div>
						${m.given_total ? `<div class="ssr-chips">${chip(esc(__("You followed up {0} in all", [m.did])), m.did ? "good" : "")}</div>` : ""}</div>
					${m.given_total ? ring(m.given_done, m.given_total) : ""}</div><md-ripple></md-ripple></md-elevated-card></a>
				${m.given_total && m.left.length ? `<div class="ssr-mini" style="margin:8px 4px 4px">${esc(__("Still to follow up ({0})", [m.left.length]))}</div>
					${capped(m.left.map((x) => fu_person(x, where(x))))}`
					: m.given_total ? `<div class="ssr-done">✓ ${esc(__("You followed up everyone given to you"))}</div>` : ""}`),
			not_followed: loaded("not_followed", (m) => `${section(I.phone, __("Still to follow up ({0} of {1})", [m.students.length, m.of]), more("followup", "followup"))}${m.students.length
				? capped(m.students.map((x) => fu_person(x,
					[where(x), x.servant_name ? esc(__("With {0}", [x.servant_name])) : `<span class="ssr-chip mid">${esc(__("No servant"))}</span>`].filter(Boolean).join(" · "))), "ssr-alert")
				: `<div class="ssr-done">✓ ${esc(__("Everyone was followed up"))}</div>`}`),
			new_students: loaded("new_students", (m) => !m.students.length ? "" : `${section(I.group, __("New students ({0})", [m.students.length]), more("students", "classes"))}
				${capped(m.students.map((x) => person(STUDENT, x.student, x.full_name, x.image,
					[esc(__("Joined {0}", [day(x.date)])), where(x)].filter(Boolean).join(" · "), "", 36)))}`),
			next_lesson: loaded("next_lesson", (m) => !m.lesson ? "" : `<a class="ssr-stat-link" href="${hub_url(k, "lessons")}"><md-outlined-card class="ssr-fact-card">
				<div class="ssr-fact">${I.news}<div><div class="ssr-fact-label">${esc(__("Next lesson"))} · ${esc(day(m.lesson.date))}</div>
				<div class="ssr-fact-value">${esc(m.lesson.title || "")}</div>${m.lesson.citation ? `<div class="ssr-mini">${esc(m.lesson.citation)}</div>` : ""}</div></div>
				<md-ripple></md-ripple></md-outlined-card></a>`),
		};
		if (!place) return p;
		const { issues, look, today, met, ranked } = place_lists(d);
		p.attention = `${section(I.warn, __("Classes to look at ({0})", [look.length]), more("", "classes"))}${look.length
			? capped(look.map((r) => ss.row({ static: true, title: `<a href="${hub_url(r.class)}">${esc(r.class_title)}</a>`,
				sub: `${d.level === "Church" ? `<div class="ssr-mini">${esc(r.service_title)}</div>` : ""}<div class="ssr-chips">${issues(r).join("")}</div>` })), "ssr-alert")
			: `<div class="ssr-done">✓ ${esc(__("Every class is on track"))}</div>`}`;
		p.meetings_today = today.length ? `${section(I.event, __("Meeting today ({0})", [today.length]), more("", "classes"))}${capped(today.map((r) => ss.row({ static: true,
			title: `<a href="${hub_url(r.class, "attendance")}">${esc(r.class_title)}</a>`,
			sub: esc(ss.moment(r.next_meeting.start).format("h:mm a")), end: r.next_meeting.on_now ? chip(__("On now"), "good") : "" })))}` : "";
		const by_attendance = met.length ? `${section(I.bars, __("Classes by attendance"), more("", "classes"))}${capped(met.map((r, i) => ss.row({ static: true,
			title: `${i + 1}. <a href="${hub_url(r.class)}">${esc(r.class_title)}</a>`,
			sub: esc(`${day(r.last.date)}: ${__("{0} of {1} came", [r.last.students.attended, r.last.students.total])}`),
			end: ring(r.last.students.attended, r.last.students.total, `sm ${tone(r.last.students.attended, r.last.students.total)}`) })))}` : "";
		const by_points = ranked.length ? `${section(I.trophy, __("Class points ranking"), `<a class="ssr-more" href="${hub_url(k, "points")}">${__("All")}</a>`)}
			<div class="ss-rows">${ranked.map((r, i) => ss.row({ static: true, title: `${i + 1}. <a href="${hub_url(r.class, "points")}">${esc(r.class_title)}</a>`,
				sub: d.level === "Church" ? esc(r.service_title) : "", end: `<span class="ssr-chip ${i ? "" : "good"}">${r.points}</span>` })).join("")}</div>` : "";
		// the classes ranked by follow-up (Home's own), their last meeting's attendance or their points (once three pieces)
		p.by_class = (by) => (by === "attendance" ? by_attendance : by === "points" ? by_points : base.by_class);
		return p;
	};
	// a service's or church's classes: those to look at (and why), meeting today, by their last meeting's attendance and
	// the five with the most points
	const place_lists = (d) => {
		const classes = d.classes || [];
		const issues = (r) => [
			!r.last || ss.moment().diff(ss.moment(r.last.date), "days") > 10
				? chip(r.last ? __("No meeting since {0}", [day(r.last.date)]) : __("No meeting yet"), "low") : "",
			r.followup.total && r.followup.done / r.followup.total < 0.5 ? chip(__("followed up {0}/{1}", [r.followup.done, r.followup.total]), "mid") : "",
			r.absent_twice ? chip(__("{0} absent twice", [r.absent_twice]), "low") : "",
			!r.servants ? chip(__("No servants"), "low") : "",
		].filter(Boolean);
		const rate = (r) => (r.last && r.last.students.total ? r.last.students.attended / r.last.students.total : -1);
		return {
			issues,
			look: classes.filter((r) => issues(r).length),
			today: classes.filter((r) => r.next_meeting && ss.moment(r.next_meeting.start).isSame(ss.moment(), "day"))
				.sort((a, b) => String(a.next_meeting.start).localeCompare(b.next_meeting.start)),
			met: classes.filter((r) => rate(r) >= 0).sort((a, b) => rate(b) - rate(a)),
			ranked: [...classes].sort((a, b) => b.points - a.points).slice(0, 5),
		};
	};

	// the students' own edits of their details (their web page, student_page.py), waiting for a servant to approve
	const CHANGES = "coptic_sunday_school.student_page.";
	const change_lines = (r) => r.changes.map((x) => `${esc(x.label)}: <s>${esc(x.old || "—")}</s> → <b>${esc(x.new || "—")}</b>`);
	const profile_changes = ($w, c, done) => ss.call(CHANGES + "get_profile_changes", { klass: c.name }).then((list) => {
		if (!list.length) return $w.empty();
		$w.html(`${section(I.person, __("Profile changes to approve ({0})", [list.length]))}
			${capped(list.map((r) => ss.row({ static: true, image: r.image || null, name: r.full_name, size: 40,
				title: ss.link(STUDENT, r.student, r.full_name),
				sub: `${change_lines(r).join("<br>")}<div class="ssr-mini">${esc(ss.ago(r.on))}</div>`,
				end: `<md-filled-tonal-button class="sm ssr-review" data-name="${esc(r.name)}">${__("Review")}</md-filled-tonal-button>` })), "ssr-alert")}`);
		$w.find(".ssr-review").on("click", (e) => {
			const r = list.find((x) => x.name === $(e.currentTarget).attr("data-name"));
			const review = (approve) => (v, d) => ss.call(CHANGES + "review_profile_change", { name: r.name, approve: approve ? 1 : 0, note: v.note },
				{ btn: approve ? d.get_primary_btn() : undefined })
				.then(() => { d.hide(); frappe.show_alert({ message: approve ? __("Approved") : __("Rejected"), indicator: approve ? "green" : "orange" }); done(); });
			ss.sheet({
				title: __("{0} asks to change", [r.full_name]),
				fields: [{ fieldname: "what", fieldtype: "HTML" }, { fieldname: "note", fieldtype: "Small Text", label: __("Note (optional)") }],
				primary_label: __("Approve"), primary: review(true),
				secondary_label: __("Reject"), secondary: review(false),
			}).fields_dict.what.$wrapper.html(`<div class="ss-history">${change_lines(r).map((l) => `<div>${l}</div>`).join("")}</div>`);
		});
	});

	const CLASS_PIECES = () => [
		// Home as it starts for everyone (2026-11-18): six small cards, then the lists and the chart, then the reports;
		// the class's points and its roll are one tap away in +
		MY_FOLLOWUP(false),
		{ key: "students", icon: I.group, label: __("Students at the last meeting"), kind: "stat" },
		{ key: "followup", icon: I.phone, label: __("Followed up since the last meeting"), kind: "stat" },
		{ key: "servants", icon: I.person, label: __("Servants at the last meeting"), kind: "stat" },
		{ key: "next_lesson", icon: I.news, label: __("Next lesson"), desc: __("The coming lesson: its title, day and verse"), kind: "fact", server: true },
		{ key: "next_meeting", icon: I.event, label: __("Next meeting"), kind: "fact" },
		{ key: "points", icon: I.star, label: __("Class points"), kind: "fact", extra: true },
		{ key: "roll", icon: I.group, label: __("On the roll"), kind: "fact", extra: true },
		FOLLOW_UP(),
		ABSENT(),
		{ key: "trend", icon: I.trend, label: __("Attendance, meeting by meeting"),
			choose: { label: __("How many meetings"), first: 8, choices: [4, 6, 8].map((n) => ({ value: n, label: __("The last {0} meetings", [n]) })) },
			min_h: 3, min_scale: 0.55 },  // a chart: its columns fill the piece's height
		BIRTHDAYS(),
		...REPORTS.filter((r) => !r.hidden).map((r) => ({ key: "report:" + r.key, icon: r.icon, label: r.title, desc: r.sub, kind: "report" })),
	];
	const render_summary = (s, c) => {
		const last = s.last, f = s.followup, k = c.name;
		const ls = last && last.students, lv = last && last.servants;
		const p = {
			students: stat({ href: last ? meeting_url(k, last.meeting) : page_url(k, "meetings"),
				icon: I.group, label: __("Students at the last meeting"), a: ls ? ls.attended : null, b: ls ? ls.total : s.students,
				sub: last ? esc(day(last.date)) : esc(__("No meeting has been recorded yet")),
				chips: ls && (ls.late || ls.excused) ? `<div class="ssr-chips">${ls.late ? chip(__("{0} late", [ls.late]), "mid") : ""}${ls.excused ? chip(__("{0} excused", [ls.excused])) : ""}</div>` : "" }),
			followup: stat({ href: page_url(k, "followups"), icon: I.phone, label: __("Followed up since the last meeting"),
				a: f.done, b: f.total, sub: esc(__("Since {0}", [day(f.since)])),
				chips: f.unassigned ? `<div class="ssr-chips">${chip(__("{0} with no servant", [f.unassigned]), "mid")}</div>` : "" }),
			servants: stat({ href: last ? meeting_url(k, last.meeting) : page_url(k, "meetings"),
				icon: I.person, label: __("Servants at the last meeting"), a: lv ? lv.attended : null, b: lv ? lv.total : s.servants,
				sub: lv && lv.attended == null ? esc(__("Servants' attendance wasn't taken")) : last ? esc(day(last.date)) : "" }),
		};

		const nm = s.next_meeting;
		const fact = (icon, label, value) => `<md-outlined-card class="ssr-fact-card"><div class="ssr-fact">${icon}<div>
			<div class="ssr-fact-label">${label}</div><div class="ssr-fact-value">${value}</div></div></div></md-outlined-card>`;
		// the next meeting and who leads it (Lesson leaders: the date beside the name when the turn is not that meeting's)
		const nl = s.next_leader, same = nl && nm && ss.moment(nl.date).isSame(ss.moment(nm.start), "day");
		p.next_meeting = fact(I.event, __("Next meeting"),
			`${nm ? `<a href="${hub_url(k, "attendance")}">${esc(ss.moment(nm.start).format("dddd D MMM · h:mm a"))}</a>${nm.on_now ? ` ${chip(__("On now"), "good")}` : ""}` : esc(__("Set the service's Meeting Days"))}
			<div class="ssr-lead">${I.person}${nl ? `${__("Leads it: {0}", [ss.link(SERVANT, nl.servant, nl.full_name)])}${same ? "" : ` · ${esc(day(nl.date))}`}`
				: `<a href="${hub_url(k, "rota")}">${esc(__("No lesson leader set"))}</a>`}</div>`);
		p.points = fact(I.star, __("Class points"),
			`<a href="${page_url(k, "class-points")}">${s.points.value}</a>${s.points.rank ? ` · ${esc(__("#{0} of {1} in the service", [s.points.rank, s.points.of]))}` : ""}`);
		p.roll = fact(I.group, __("On the roll"),
			`<a href="${hub_url(k, "students")}">${__("{0} students", [s.students])}</a> · <a href="${hub_url(k, "leaders")}">${__("{0} servants", [s.servants])}</a>${s.new_this_month ? ` · ${esc(__("{0} new this month", [s.new_this_month]))}` : ""}`);

		p.trend = (n) => (s.trend.length ? `${section(I.trend, __("Attendance, meeting by meeting"), `<a class="ssr-more" href="${page_url(k, "meetings")}">${__("All meetings")}</a>`)}
			<md-outlined-card class="ssr-trend">${Array.from({ length: Math.max(0, n - s.trend.length) }, () => `<span class="ssr-col none">
				<span class="ssr-col-n">—</span><span class="ssr-col-bar"></span><span class="ssr-col-d"><b>&nbsp;</b>&nbsp;</span></span>`).join("")}${s.trend.slice(-n).map((t) => `<a class="ssr-col ${tone(t.attended, t.total)}" href="${meeting_url(k, t.meeting)}"
				title="${esc(day(t.date))}: ${t.attended}/${t.total}"><span class="ssr-col-n"><bdi>${t.attended}/${t.total}</bdi></span>
				<span class="ssr-col-bar"><span style="height:${Math.max(4, t.rate)}%"></span></span>
				<span class="ssr-col-d"><b>${esc(ss.moment(t.date).format("D"))}</b>${esc(ss.moment(t.date).format("MMMM"))}</span></a>`).join("")}
				</md-outlined-card>${s.trend.length < n ? `<div class="ssr-trend-note">${esc(__("Only {0} meetings so far", [s.trend.length]))}</div>` : ""}` : "");

		p.by_servant = f.servants.length ? `${section(I.phone, __("Follow-up by servant"), `<a class="ssr-more" href="${page_url(k, "followups")}">${__("Visits")}</a>`)}
			${capped(f.servants.map((b) => person(SERVANT, b.servant, b.full_name, b.image,
				bar(b.done, b.total), `<span class="ssr-count ${tone(b.done, b.total)}">${b.done}/${b.total}</span>`)))}` : "";

		for (const r of REPORTS.filter((r) => !r.hidden)) p["report:" + r.key] = `
			<a class="ssr-report-link" href="${page_url(k, r.key)}"><md-outlined-card class="ssr-report ${r.featured ? "featured" : ""}">
				<span class="ssr-report-icon">${r.icon}</span><div class="ssr-report-text"><b>${esc(r.title)}</b><span>${esc(r.sub)}</span></div>
				<span class="ssr-report-go">${I.chev}</span><md-ripple></md-ripple></md-outlined-card></a>`;
		return p;
	};

	// ---- the report pages ----
	const Page = class {
		constructor(page) {
			this.page = page;
			this.filters = {};
			this.$root = $(`<div class="ss-hub ssr-page"><div class="ssr-top"></div><div class="ssr-tools"></div><div class="ssr"></div></div>`).appendTo(page.body);
			// where it came from (its link: My class, when opened directly). Bound before guard_links, and stopping it:
			// that one also followed the link, and with history.back() the two cancelled out (2026-11-16: did nothing)
			this.$root.on("click", ".ssr-back", (e) => {
				e.preventDefault();
				e.stopImmediatePropagation();
				ss.go_back(`my-class/${this.klass}`);
			});
			ss.guard_links(this.$root);
			wire_contacts(this.$root);
			watch_scroll();
		}

		show() {
			const [, klass, report, extra] = frappe.get_route();
			if (!klass || !REPORTS.some((r) => r.key === report)) return this.$root.find(".ssr").html(ss.empty(__("Choose a report from My class.")));
			if (klass !== this.klass || report !== this.report || extra !== this.extra) {
				this.klass = klass;
				this.report = report;
				this.extra = extra;
				this.filters = report === "meeting" ? { meeting: extra } : ss.store("report:" + report) || {};
				this.$root.find(".ssr-tools").empty();
			}
			this.load();
		}

		refresh() {
			if (this.report) this.load(true);
		}

		// quiet: what is on show stays until the new answer replaces it (pull to refresh)
		load(quiet) {
			const meta = REPORTS.find((r) => r.key === this.report);
			this.page.set_title(meta.title);
			if (!quiet) this.$root.find(".ssr").html(`<div class="ssr-loading"><md-circular-progress indeterminate></md-circular-progress></div>`);
			const range = RANGES[this.filters.range];  // a period chip: its dates from today
			ss.call(API + "get_report", { klass: this.klass, report: this.report, filters: { ...this.filters, ...(range ? range() : {}) } }).then((d) => {
				this.d = d;
				this.$root.find(".ssr-top").html(`<a class="ssr-back" href="/desk/my-class/${encodeURIComponent(this.klass)}/reports">${I.back}</a>
					<span class="ssr-top-icon">${meta.icon}</span><div><div class="ssr-top-title">${esc(meta.title)}</div>
					<div class="ssr-top-sub">${ss.link("Sunday School Class", d.class, d.class_title)}</div></div>`);
				this[this.report.replace("-", "_")](d);
				restore_scroll();
			});
		}

		set(filters) {
			this.filters = { ...this.filters, ...filters };
			ss.store("report:" + this.report, this.filters);
			this.load();
		}

		// a row of period chips that reloads the report
		range(options, value) {
			const $t = this.$root.find(".ssr-tools").empty();
			new ss.Chips({ parent: $t, value, options, on_change: (v) => v && this.set({ range: v }) });
		}

		body(html) {
			this.$root.find(".ssr").html(html);
		}

		tiles(list) {
			return `<div class="ssr-tiles">${list.map(([label, value, cls]) => `<md-outlined-card class="ssr-tile ${cls || ""}">
				<b>${value}</b><span>${esc(label)}</span></md-outlined-card>`).join("")}</div>`;
		}

		// ---- Follow-up visits ----
		followups(d) {
			const $t = this.$root.find(".ssr-tools").empty();
			new ss.Chips({ parent: $t, value: d.period, options: [
				{ value: "meeting", label: __("Since the last meeting") }, { value: "month", label: __("This month") },
				{ value: "3months", label: __("3 months") }, { value: "all", label: __("All") }],
				on_change: (v) => v && this.set({ period: v }) });
			const method = this.filters.method || "";
			const methods = Object.keys(d.methods).filter(Boolean);
			const reviews = d.reviews.filter((r) => !method || r.contact_method === method);
			const by_day = {};
			for (const r of reviews) (by_day[r.review_date.slice(0, 10)] = by_day[r.review_date.slice(0, 10)] || []).push(r);
			const hero = `<md-elevated-card class="ssr-hero ${tone(d.reached, d.total)}">
				${ring(d.reached, d.total, "big")}
				<div class="ssr-hero-text">${frac(d.reached, d.total)}<div>${esc(__("students reached"))}</div>
					<div class="ssr-stat-sub">${d.since ? esc(__("Since {0}", [ss.moment(d.since).format("dddd D MMM, h:mm a")])) : esc(__("All time"))}</div>
					<div class="ssr-chips">${methods.map((m) => `<span class="ssr-chip">${METHOD_ICON[m] || ""} ${esc(__(m))} · ${d.methods[m]}</span>`).join("")}
					<span class="ssr-chip">${esc(__("{0} visits", [d.reviews.length]))}</span></div></div></md-elevated-card>`;
			const servants = d.servants.length ? `${section(I.person, __("By servant"))}<div class="ss-rows">${d.servants.map((b) => person(SERVANT, b.servant, b.full_name, b.image,
				b.assigned ? `${bar(b.reached, b.assigned)}<span class="ssr-mini">${esc(__("{0} of his {1} students", [b.reached, b.assigned]))}</span>` : `<span class="ssr-mini">${esc(__("No students given to him"))}</span>`,
				`<span class="ssr-count">${b.visits}</span><div class="ssr-mini">${__("visits")}</div>`)).join("")}</div>` : "";
			const waiting = d.waiting.length ? `${section(I.warn, __("Not reached yet ({0})", [d.waiting.length]))}${capped(d.waiting.map((w) => person(STUDENT, w.student, w.full_name, w.image,
				w.servant ? __("with {0}", [ss.link(SERVANT, w.servant, w.servant_name)]) : esc(__("No servant")), contact(w.phones))), "ssr-alert")}`
				: `<div class="ssr-done">✓ ${esc(__("Every student was reached"))}</div>`;
			const filter = methods.length > 1 ? `<div class="ssr-filter"></div>` : "";
			const visits = `${section(I.history, __("Visits"))}${filter}${Object.keys(by_day).length ? Object.entries(by_day).map(([dd, list]) => `
				<div class="ssr-day">${esc(ss.moment(dd).calendar(null, { sameDay: `[${__("Today")}]`, lastDay: `[${__("Yesterday")}]`, lastWeek: "dddd D MMM", sameElse: "dddd D MMM YYYY" }))}</div>
				<div class="ss-rows">${list.map((r) => ss.row({ static: true, image: r.image || null, name: r.student_name, size: 40,
					title: ss.link(STUDENT, r.student, r.student_name),
					sub: `${esc(ss.moment(r.review_date).format("h:mm a"))} · ${__("by {0}", [ss.link(SERVANT, r.servant, r.servant_name)])}
						${r.review_notes ? `<div class="ssr-notes">${esc(r.review_notes)}</div>` : ""}`,
					end: r.contact_method ? `<span class="ssr-method" title="${esc(__(r.contact_method))}">${METHOD_ICON[r.contact_method] || esc(__(r.contact_method))}</span>` : "",
				})).join("")}</div>`).join("") : ss.empty(__("No visits in this period."))}`;
			this.body(hero + waiting + servants + visits);
			if (filter) new ss.Chips({ parent: this.$root.find(".ssr-filter"), value: method,
				options: [{ value: "", label: __("All") }, ...methods.map((m) => ({ value: m, label: __(m) }))],
				on_change: (v) => { this.filters.method = v || ""; ss.store("report:" + this.report, this.filters); this.followups(this.d); } });
		}

		// ---- One meeting: its lesson, then the students and servants by how they attended ----
		meeting(d) {
			const k = d.class, when = moment(`${d.date} ${d.start_time || "00:00:00"}`);
			this.page.set_title(when.format("dddd D MMM"));
			this.$root.find(".ssr-tools").html(`<div class="ssr-month">
				<md-icon-button class="prev" ${d.prev ? "" : "disabled"} aria-label="${__("Previous")}">${I.back}</md-icon-button>
				<b>${esc(when.format("D MMM YYYY"))}</b>
				<md-icon-button class="next" ${d.next ? "" : "disabled"} aria-label="${__("Next")}">${I.chev}</md-icon-button></div>`)
				.find("md-icon-button").on("click", (e) => {
					const to = $(e.currentTarget).hasClass("prev") ? d.prev : d.next;
					if (to) { frappe.route_flags.replace_route = true; frappe.set_route("class-report", k, "meeting", to); }
				});
			const count = (list, st) => list.filter((p) => p.status === st).length;
			const attended = (list) => count(list, "Present") + count(list, "Late");
			const ORDER = [["Absent", "low"], ["Excused", ""], ["Late", "mid"], ["Present", "good"]];
			const people = (list, doctype, key, with_phones) => ORDER.map(([st, cls]) => {
				const rows = list.filter((p) => p.status === st);
				return rows.length ? `<div class="ssr-day"><span class="ssr-chip ${cls}">${esc(__(st))} · ${rows.length}</span></div>
					${capped(rows.map((p) => person(doctype, p[key], p.full_name, p.image, p.reason ? esc(p.reason) : "",
						with_phones && st === "Absent" ? contact(p.phones) : "", 36)), st === "Absent" ? "ssr-alert" : "")}` : "";
			}).join("");
			const sa = attended(d.students), va = attended(d.servants);
			this.body(`<md-elevated-card class="ssr-hero ${tone(sa, d.students.length)}">
					${ring(sa, d.students.length, "big")}
					<div class="ssr-hero-text"><div class="ssr-top-title">${esc(d.lesson_topic || __("Meeting"))}</div>
						<div class="ssr-stat-sub">${esc(when.format("dddd D MMM YYYY"))}${d.start_time ? ` · ${esc(when.format("h:mm a"))}` : ""}</div>
						${d.lesson_leader ? `<div style="margin-top:6px">${esc(__("Lesson by"))} ${ss.link(SERVANT, d.lesson_leader, d.lesson_leader_name)}</div>` : ""}
						<div class="ssr-chips">${d.status !== "Submitted" ? `<span class="ssr-chip mid">${esc(__(d.status))}</span>` : ""}
							${d.meeting_type && d.meeting_type !== "Regular" ? `<span class="ssr-chip">${esc(__(d.meeting_type))}</span>` : ""}
							<span class="ssr-chip">${ss.link(MEETING, d.meeting, __("Record"), false, true)}</span></div></div></md-elevated-card>
				${this.tiles([[__("Students"), `${sa}/${d.students.length}`, tone(sa, d.students.length)],
					[__("Servants"), d.servants.length ? `${va}/${d.servants.length}` : "—", tone(va, d.servants.length)],
					[__("Late"), count(d.students, "Late")], [__("Absent"), count(d.students, "Absent"), count(d.students, "Absent") ? "low" : "good"]])}
				${d.remarks ? `<div class="ssr-notes" style="margin-top:12px">${esc(d.remarks)}</div>` : ""}
				${section(I.group, __("Students"))}${d.students.length ? people(d.students, STUDENT, "student", true) : ss.empty(__("No attendance was taken."))}
				${section(I.person, __("Servants"))}${d.servants.length ? people(d.servants, SERVANT, "servant") : ss.empty(__("Servants' attendance wasn't taken"))}`);
		}

		// ---- Monthly attendance sheet ----
		attendance_sheet(d) {
			const at = moment({ year: d.year, month: d.month - 1, day: 1 });
			const $t = this.$root.find(".ssr-tools").html(`<div class="ssr-month">
				<md-icon-button class="prev" aria-label="${__("Previous")}">${I.back}</md-icon-button>
				<b>${esc(at.format("MMMM YYYY"))}</b>
				<md-icon-button class="next" aria-label="${__("Next")}" ${at.clone().add(1, "month").isAfter(moment()) ? "disabled" : ""}>${I.chev}</md-icon-button></div>`);
			const go = (n) => { const m = at.clone().add(n, "month"); this.set({ year: m.year(), month: m.month() + 1 }); };
			$t.find(".prev").on("click", () => go(frappe.utils.is_rtl() ? 1 : -1));
			$t.find(".next").on("click", () => go(frappe.utils.is_rtl() ? -1 : 1));
			const [meetings, students, rate] = d.summary.map((x) => x.value);
			const head = `<tr><th class="ssr-name">${__("Student")}</th>${d.meetings.map((m) => `<th>${esc(m.label)}</th>`).join("")}<th>%</th></tr>`;
			const rows = d.rows.map((r) => `<tr><td class="ssr-name">${ss.avatar(r.image, r.student_name, 28)}${ss.link(STUDENT, r.student, r.student_name)}</td>
				${d.meetings.map((m) => `<td><span class="ssr-mark ${r[m.key] || "none"}">${r[m.key] || "·"}</span></td>`).join("")}
				<td><span class="ssr-count ${tone(r.rate, 100)}">${Math.round(r.rate)}%</span></td></tr>`).join("");
			this.body(this.tiles([[__("Meetings"), meetings], [__("Students"), students], [__("Attendance"), `${rate}%`, tone(rate, 100)]])
				+ (d.meetings.length ? `<md-outlined-card class="ssr-sheet"><div class="ssr-scroll"><table>${head}${rows}</table></div></md-outlined-card>
					<div class="ssr-legend"><span class="ssr-mark P">P</span>${__("Present")}<span class="ssr-mark L">L</span>${__("Late")}
					<span class="ssr-mark E">E</span>${__("Excused")}<span class="ssr-mark A">A</span>${__("Absent")}</div>`
					: ss.empty(__("No meetings this month."))));
		}

		// ---- Absent students ----
		absent(d) {
			this.range(RANGE_OPTIONS, this.filters.range || "30");
			const list = d.students.sort((a, b) => b.times - a.times);
			this.body(this.tiles([[__("Students"), list.length, list.length ? "low" : "good"], [__("Absences"), d.summary[0].value]])
				+ (list.length ? `<div class="ss-rows">${list.map((s) => person(STUDENT, s.student, s.full_name, s.image,
					`<div class="ssr-dates">${s.dates.map((x) => `<a href="${meeting_url(d.class, x.meeting)}">${esc(ss.moment(x.date).format("D MMM"))}</a>${x.reason ? ` (${esc(x.reason)})` : ""}`).join(" · ")}</div>`,
					`<span class="ssr-count low">${s.times}×</span>${contact(s.phones)}`)).join("")}</div>` : `<div class="ssr-done">✓ ${esc(__("Nobody was absent"))}</div>`));
		}

		// ---- Meetings ----
		meetings(d) {
			this.range(RANGE_OPTIONS, this.filters.range || "92");
			this.body(d.meetings.length ? `<div class="ssr-cards">${d.meetings.map((m) => `
				<a class="ssr-stat-link" href="${meeting_url(d.class, m.name)}"><md-outlined-card class="ssr-meeting">
					<div class="ssr-meeting-date"><b>${esc(ss.moment(m.meeting_date).format("D"))}</b><span>${esc(ss.moment(m.meeting_date).format("MMM"))}</span></div>
					<div class="ssr-meeting-main"><div class="ssr-meeting-title">${esc(m.lesson_topic || ss.moment(m.meeting_date).format("dddd"))}
						${m.status !== "Submitted" ? `<span class="ssr-chip mid">${esc(__(m.status))}</span>` : ""}</div>
						<div class="ssr-stat-sub">${m.lesson_leader_name ? esc(__("Lesson by {0}", [m.lesson_leader_name])) : ""}</div>
						${bar(m.students.attended, m.students.total)}
						<div class="ssr-mini">${esc(__("{0} of {1} students", [m.students.attended, m.students.total]))}${m.servants.total ? ` · ${esc(__("{0} of {1} servants", [m.servants.attended, m.servants.total]))}` : ""}</div></div>
					<span class="ssr-count ${tone(m.students.attended, m.students.total)}">${Math.round(m.rate)}%</span><md-ripple></md-ripple></md-outlined-card></a>`).join("")}</div>`
				: ss.empty(__("No meetings in this period.")));
		}

		// ---- Students' points ----
		points(d) {
			this.range(RANGE_OPTIONS, this.filters.range || "92");
			const top = d.students.slice(0, 3), max = Math.max(1, ...d.students.map((s) => s.points));
			const podium = top.length && top[0].points > 0 ? `<div class="ssr-podium">${top.map((s, i) => `<div class="ssr-place p${i + 1}">
				${ss.avatar(s.image, s.full_name, i ? 52 : 64)}<div class="ssr-place-name">${ss.link(STUDENT, s.student, s.full_name)}</div>
				<span class="ssr-chip good">${s.points}</span><div class="ssr-place-n">${i + 1}</div></div>`).join("")}</div>` : "";
			const board = `${section(I.star, __("Every student"))}<div class="ss-rows">${d.students.map((s, i) => person(STUDENT, s.student, s.full_name, s.image,
				`<md-linear-progress class="ssr-bar good" value="${s.points > 0 ? s.points / max : 0}"></md-linear-progress>`,
				`<b>${s.points}</b>`, 36)).join("")}</div>`;
			const entries = `${section(I.history, __("Points given"))}${d.entries.length ? `<div class="ss-rows">${d.entries.map((e) => ss.row({ static: true,
				title: `${ss.link(STUDENT, e.student, e.student_name)}`,
				sub: `${ss.link("Points Transaction", e.name, ss.date(e.transaction_date))}${e.reason ? ` · ${esc(e.reason)}` : ""}${e.by ? ` · ${esc(e.by)}` : ""}`,
				end: `<span class="ssr-chip ${e.points > 0 ? "good" : "low"}">${e.points > 0 ? "+" : ""}${e.points}</span>`,
			})).join("")}</div>` : ss.empty(__("No points in this period."))}`;
			this.body(podium + board + entries);
		}

		// ---- Class points ----
		class_points(d) {
			const max = Math.max(1, ...d.board.map((b) => b.points));
			this.body(`<md-elevated-card class="ssr-hero"><div class="ssr-big-n">${d.points}</div><div class="ssr-hero-text">
					<b>${esc(__("Class points"))}</b><div class="ssr-stat-sub">${esc(__("#{0} of {1} in the service", [1 + d.board.findIndex((b) => b.class === d.class), d.board.length]))}</div></div></md-elevated-card>
				${section(I.bars, __("The service's classes"))}<div class="ss-rows">${d.board.map((b) => ss.row({ static: true,
					title: `${b.class === d.class ? "★ " : ""}${ss.link("Sunday School Class", b.class, b.class_name)}`,
					sub: `<md-linear-progress class="ssr-bar ${b.class === d.class ? "good" : ""}" value="${Math.max(0, b.points) / max}"></md-linear-progress>`,
					end: `<b>${b.points}</b>` })).join("")}</div>
				${section(I.history, __("Points given to the class"))}${d.entries.length ? `<div class="ss-rows">${d.entries.map((e) => ss.row({ static: true,
					title: ss.link("Class Points", e.name, e.reason || ss.date(e.transaction_date)),
					sub: `${ss.date(e.transaction_date)}${e.by ? ` · ${esc(e.by)}` : ""}${e.reversed_by ? ` · ${esc(__("Reversed"))}` : ""}`,
					end: `<span class="ssr-chip ${e.points > 0 ? "good" : "low"}">${e.points > 0 ? "+" : ""}${e.points}</span>` })).join("")}</div>`
					: ss.empty(__("No points given to the class yet."))}`);
		}

		// ---- Classes' attendance ----
		classes(d) {
			this.range(RANGE_OPTIONS, this.filters.range || "30");
			const [classes, meetings, rate] = d.summary.map((x) => x.value);
			this.body(this.tiles([[__("Classes"), classes], [__("Meetings"), meetings], [__("Attendance"), `${rate}%`, tone(rate, 100)]])
				+ `${section(I.bars, d.service_title || __("Service"))}<div class="ss-rows">${d.rows.sort((a, b) => b.rate - a.rate).map((r) => ss.row({ static: true,
					title: `${r.class === d.class ? "★ " : ""}${ss.link("Sunday School Class", r.class, r.class_name)}`,
					sub: `${bar(r.rate, 100)}<span class="ssr-mini">${esc(__("{0} meetings · {1} students · {2} attending on average", [r.meetings, r.students, r.avg]))}</span>`,
					end: `<span class="ssr-count ${tone(r.rate, 100)}">${Math.round(r.rate)}%</span>` })).join("")}</div>`);
		}

		// ---- Contact details ----
		contacts(d) {
			const $t = this.$root.find(".ssr-tools").html(`<input type="search" class="form-control ssr-search" placeholder="${__("Search")}">`);
			const draw = (q) => {
				const rows = ss.fuzzy_filter ? ss.fuzzy_filter(q, d.rows, (r) => r.full_name) : d.rows;
				this.$root.find(".ssr-list").html(rows.length ? rows.map((r) => person(STUDENT, r.student, r.full_name, r.image,
					`<div class="ssr-phones">${r.phones.map((p) => `<span dir="ltr">${esc(p.number)}</span> <span class="ssr-mini">${esc(p.label)}</span>`).join("<br>")}</div>
					${r.address || r.area ? `<div class="ssr-mini">${esc([r.address, r.area].filter(Boolean).join(" · "))}</div>` : ""}`,
					contact(r.phones))).join("") : ss.empty(__("No students.")));
			};
			this.body(this.tiles([[__("Students"), d.summary[0].value], [__("Without any phone"), d.summary[1].value, d.summary[1].value ? "low" : "good"]])
				+ `<div class="ss-rows ssr-list"></div>`);
			draw("");
			$t.find("input").on("input", frappe.utils.debounce((e) => draw(e.target.value), 150));
		}
	};

	const RANGE_OPTIONS = [{ value: "7", label: __("7 days") }, { value: "30", label: __("30 days") },
		{ value: "92", label: __("3 months") }, { value: "365", label: __("A year") }];
	const RANGES = Object.fromEntries(RANGE_OPTIONS.map((o) => [o.value, () => ({
		from_date: frappe.datetime.add_days(frappe.datetime.get_today(), -+o.value), to_date: frappe.datetime.get_today() })]));

	// ---- My class for a service or a church (scope_report.py): one load, drawn by each of its tabs ----
	const SCOPE = "coptic_sunday_school.scope_report.";
	const hub_url = (name, tab = "reports") => `/desk/my-class/${encodeURIComponent(name)}/${tab}`;
	const PLACE_TABS = {
		Service: [{ key: "reports", label: __("Home") }, { key: "classes", label: __("Classes") }, { key: "followup", label: __("Follow-up") },
			{ key: "points", label: __("Points") }, { key: "servants", label: __("Servants") }, { key: "news", label: __("Announcements") },
			{ key: "approvals", label: __("Approval list") }, { key: "settings", label: __("Service settings") }],
		Church: [{ key: "reports", label: __("Home") }, { key: "services", label: __("Services") }, { key: "classes", label: __("Classes") },
			{ key: "followup", label: __("Follow-up") }, { key: "points", label: __("Points") }, { key: "servants", label: __("Servants") },
			{ key: "news", label: __("Announcements") }, { key: "approvals", label: __("Approval list") }],
	};
	const loads = {};
	// p: {level, name}; the data is loaded once per visit and shared by the tabs (refresh loads it again)
	const scope_load = (p, again) => {
		const key = `${p.level}|${p.name}`;
		if (again || !loads[key]) loads[key] = ss.call(SCOPE + "get_scope_summary", { level: p.level, name: p.name });
		return loads[key];
	};
	const place = ($el, p, tab, again) => {
		if (tab === "reports") return home($el, p.level, p.name, (a) => scope_load(p, again || a));
		const load = scope_load(p, again);
		$el.html(`<div class="ssr"><div class="ssr-loading"><md-circular-progress indeterminate></md-circular-progress></div></div>`);
		wire_contacts($el);
		watch_scroll();
		load.then((d) => {
			$el.find(".ssr").html(PLACE_DRAW[tab](d));
			restore_scroll();
		});
		return () => place($el, p, tab, true);
	};
	const nobody = (text) => `<md-outlined-card class="ssr-empty-card">${ss.empty(text)}</md-outlined-card>`;
	// one class: its last meeting and follow-up, opening it in My class
	const class_row = (r, extra = "") => ss.row({ static: true,
		title: `<a href="${hub_url(r.class)}">${esc(r.class_title)}</a>`,
		sub: [r.last ? `${esc(day(r.last.date))}: ${__("{0} of {1} came", [r.last.students.attended, r.last.students.total])}` : esc(__("No meeting has been recorded yet")),
			__("followed up {0}/{1}", [r.followup.done, r.followup.total]), extra].filter(Boolean).join(" · "),
		end: r.last ? ring(r.last.students.attended, r.last.students.total, `sm ${tone(r.last.students.attended, r.last.students.total)}`) : "" });
	const service_row = (r) => ss.row({ static: true,
		title: `<a href="${hub_url(r.service)}">${esc(r.title)}</a>`,
		sub: [__("{0} classes · {1} students", [r.classes, r.students]),
			r.last.total ? __("{0} of {1} came to the last meetings", [r.last.attended, r.last.total]) : "",
			__("followed up {0}/{1}", [r.followup.done, r.followup.total])].filter(Boolean).map(esc).join(" · "),
		end: r.last.total ? ring(r.last.attended, r.last.total, `sm ${tone(r.last.attended, r.last.total)}`) : "" });
	const by_servant = (d) => d.followup_servants.length
		? capped(d.followup_servants.map((b) => person(SERVANT, b.servant, b.full_name, b.image,
			`${bar(b.done, b.total)}<div class="ssr-mini">${esc(b.classes.join(" · "))}</div>`,
			`<span class="ssr-count ${tone(b.done, b.total)}">${b.done}/${b.total}</span>`)))
		: nobody(__("Nobody is given students to follow up yet."));
	// how many of each class's students the servants followed up since its last meeting
	const by_class = (d, all) => d.classes.length
		? (all ? (rows) => `<div class="ss-rows">${rows.join("")}</div>` : capped)(d.classes.map((r) => ss.row({ static: true,
			title: `<a href="${hub_url(r.class, "followup")}">${esc(r.class_title)}</a>`,
			sub: `${bar(r.followup.done, r.followup.total)}<div class="ssr-mini">${esc([d.level === "Church" ? r.service_title : "",
				__("{0} of {1} students followed up", [r.followup.done, r.followup.total]),
				r.followup.unassigned ? __("{0} with no servant", [r.followup.unassigned]) : ""].filter(Boolean).join(" · "))}</div>`,
			end: `<span class="ssr-count ${tone(r.followup.done, r.followup.total)}">${r.followup.done}/${r.followup.total}</span>` })))
		: nobody(__("No active classes."));
	const PLACE_PIECES = (level) => [
		{ key: "students", icon: I.group, label: __("Students at the last meetings"), kind: "stat" },
		{ key: "followup", icon: I.phone, label: __("Followed up since the last meetings"), kind: "stat" },
		{ key: "servants", icon: I.person, label: __("Servants at the last meetings"), kind: "stat" },
		{ key: "roll", icon: I.group, label: __("On the roll"), kind: "fact" },
		{ key: "count", icon: I.bars, label: level === "Church" ? __("Services and classes") : __("Classes"), kind: "fact" },
		{ key: "points", icon: I.star, label: __("Class points"), kind: "fact" },
		{ key: "by_class", icon: I.bars, label: __("Classes ranked"), desc: __("The classes by follow-up, attendance or points"),
			choose: { label: __("Rank by"), first: "followup", choices: [{ value: "followup", label: __("Follow-up") },
				{ value: "attendance", label: __("Attendance") }, { value: "points", label: __("Points") }] } },
		FOLLOW_UP(),
		{ key: "list", icon: I.bars, label: level === "Church" ? __("Services") : __("Classes") },
		ABSENT(),
		BIRTHDAYS(),
	];
	// a service's or church's Home pieces (draw_board arranges them)
	const place_pieces = (d) => {
		const t = d.totals, n = d.classes.length;
		const across = esc(n === 1 ? __("Across 1 class") : __("Across {0} classes", [n]));
		const fact = (icon, label, value) => `<md-outlined-card class="ssr-fact-card"><div class="ssr-fact">${icon}<div>
			<div class="ssr-fact-label">${label}</div><div class="ssr-fact-value">${value}</div></div></div></md-outlined-card>`;
		return {
			students: stat({ href: hub_url(d.name, "classes"), icon: I.group, label: __("Students at the last meetings"),
				a: t.last.total ? t.last.attended : null, b: t.last.total || t.students, sub: across }),
			followup: stat({ href: hub_url(d.name, "followup"), icon: I.phone, label: __("Followed up since the last meetings"),
				a: t.followup.done, b: t.followup.total, sub: across,
				chips: t.followup.unassigned ? `<div class="ssr-chips">${chip(__("{0} with no servant", [t.followup.unassigned]), "mid")}</div>` : "" }),
			servants: stat({ href: hub_url(d.name, "servants"), icon: I.person, label: __("Servants at the last meetings"),
				a: t.servants_last.total ? t.servants_last.attended : null, b: t.servants_last.total || t.servants,
				sub: t.servants_last.total ? across : esc(__("Servants' attendance wasn't taken")) }),
			roll: fact(I.group, __("On the roll"), __("{0} students · {1} servants", [t.students, t.servants])),
			count: fact(I.bars, d.level === "Church" ? __("Services and classes") : __("Classes"),
				d.level === "Church" ? esc(__("{0} services · {1} classes", [d.services.length, n])) : esc(n)),
			points: fact(I.star, __("Class points"), `<a href="${hub_url(d.name, "points")}">${t.points}</a>`),
			by_class: `${section(I.phone, __("Follow-up by class"), `<a class="ssr-more" href="${hub_url(d.name, "followup")}">${__("All")}</a>`)}${by_class(d)}`,
			by_servant: `${section(I.person, __("Follow-up by servant"))}${by_servant(d)}`,
			list: d.level === "Church"
				? `${section(I.bars, __("Services"), `<a class="ssr-more" href="${hub_url(d.name, "services")}">${__("All")}</a>`)}${capped(d.services.map(service_row))}`
				: `${section(I.bars, __("Classes"), `<a class="ssr-more" href="${hub_url(d.name, "classes")}">${__("All")}</a>`)}${capped(d.classes.map((r) => class_row(r)))}`,
		};
	};
	const PLACE_DRAW = {
		services: (d) => `${section(I.bars, __("Services ({0})", [d.services.length]))}${d.services.length
			? `<div class="ss-rows">${d.services.map(service_row).join("")}</div>` : nobody(__("No active services."))}`,
		classes: (d) => `${section(I.bars, __("Classes ({0})", [d.classes.length]))}${d.classes.length
			? `<div class="ss-rows">${d.classes.map((r) => class_row(r, [
				d.level === "Church" ? esc(r.service_title) : "",
				esc(__("{0} students · {1} servants", [r.students, r.servants])),
				r.next_meeting ? esc(__("Next: {0}", [ss.moment(r.next_meeting.start).format("ddd D MMM · h:mm a")])) : "",
				r.next_leader ? __("Next lesson by {0}", [ss.link(SERVANT, r.next_leader.servant, r.next_leader.full_name)]) : "",
				r.absent_twice ? `<span class="ssr-chip low">${esc(__("{0} absent twice", [r.absent_twice]))}</span>` : "",
			].filter(Boolean).join(" · "))).join("")}</div>` : nobody(__("No active classes."))}`,
		followup: (d) => {
			const t = d.totals.followup;
			return `${section(I.phone, __("Follow-up by class: {0} of {1} since the last meetings", [t.done, t.total]))}${by_class(d, true)}
				${section(I.person, __("Follow-up by servant"))}${by_servant(d)}`;
		},
		points: (d) => {
			const top = Math.max(1, ...d.classes.map((r) => r.points));
			return `${section(I.star, __("Class points: {0}", [d.totals.points]))}
				<div class="ss-rows">${[...d.classes].sort((a, b) => b.points - a.points).map((r, i) => ss.row({ static: true,
					title: `${i + 1}. <a href="${hub_url(r.class, "points")}">${esc(r.class_title)}</a>`,
					sub: `${bar(Math.max(0, r.points), top)}${d.level === "Church" ? `<div class="ssr-mini">${esc(r.service_title)}</div>` : ""}`,
					end: `<span class="ssr-count">${r.points}</span>` })).join("") || ss.empty(__("No active classes."))}</div>`;
		},
		servants: (d) => `${section(I.person, __("Servants ({0})", [d.servants.length]))}${d.servants.length
			? `<div class="ss-rows">${d.servants.map((s) => person(SERVANT, s.servant, s.full_name, s.image,
				esc(s.roles.map((r) => `${__(r.role)}: ${r.where}`).join(" · ")), s.mobile ? ss.tel_button(s.mobile) : "")).join("")}</div>`
			: nobody(__("Nobody serves here yet."))}`,
	};

	ss.report = { summary, Page, REPORTS, place, PLACE_TABS };
})();
