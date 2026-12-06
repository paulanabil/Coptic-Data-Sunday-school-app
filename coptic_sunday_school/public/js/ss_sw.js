// The site offline (offline.py, served as /sw.js). Online, everything goes to the server as usual and what it
// answers is kept: the pages, the files they load, and every read (a GET, or a call whose name reads: get…, find…,
// load…). Offline, those come from the copy; a change (any other call) is not sent: it answers with a message to
// connect first, except what the desk saves by itself (QUIET), and a student's profile or a follow-up (QUEUED), which
// wait on the device and are sent when it is online again (ss_offline.js). Signing out clears the copy and the queue.
const CACHE = "ss-offline-v1";
const HOME = "/__ss_home";  // the last app screen opened: an address never visited offline opens it
const HOME_URL = "/__ss_home_url";  // and its address, which the sign-in page leads to offline
const READS = /^(get|find|search|load|run|list|validate_link)/;
const READ_NAMES = new Set(["announcements", "boot", "devices", "existing_students", "home", "my_followups", "page_route",
	"places", "servants_of_class", "students_of_class", "suggest_next_class", "upcoming", "is_first_sign_in"]);
// what the desk saves by itself, not the user (the pages visited, notes seen, telemetry): offline it is let go quietly,
// not answered with "changes need the internet" over the page
const QUIET = new Set(["deferred_insert", "update_last_known_versions", "mark_as_seen", "set_seen", "log_client_error",
	"capture", "add_to_recents"]);
// changes made offline that wait on the device (asked for on 2026-11-03): sent by the page once online (ss_offline.js)
const QUEUED = new Set(["coptic_sunday_school.hub.save_student", "coptic_sunday_school.hub.record_followup"]);
// a read is also kept under the person or record it is about, so a profile opened from another screen (with other
// arguments) is found offline too
const ID_ARGS = ["student", "servant", "name", "doctype"];
const USER = "/__ss_user";  // who is signed in here: a change waits under his name
let lang = "";
const fresh_once = new Set();  // a page to be opened from the server next time, not its copy (ss_offline.js)

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil((async () => {
	for (const k of await caches.keys()) if (k !== CACHE) await caches.delete(k);
	await self.clients.claim();
})()));
self.addEventListener("message", (e) => {
	if (e.data && e.data.lang) lang = e.data.lang;
	if (e.data && e.data.user) e.waitUntil(caches.open(CACHE).then((c) => c.put(USER, new Response(e.data.user))));
	if (e.data && e.data.clear) e.waitUntil(caches.delete(CACHE));
	if (e.data && e.data.fresh) {
		fresh_once.add(e.data.fresh);
		e.ports[0] && e.ports[0].postMessage(true);  // the page reloads once this is known (ss_offline.js ss_reload)
	}
});

const method_of = (url) => (url.pathname.startsWith("/api/method/") ? url.pathname.slice(12) : url.searchParams.get("cmd") || "");
const is_read = (req, url) => {
	if (req.method === "GET") return true;
	if (req.method !== "POST" || !url.pathname.startsWith("/api/method/")) return false;
	const name = method_of(url).split(".").pop();
	return READS.test(name) || READ_NAMES.has(name);
};
const signs_out = (url) => /(^|\.)logout$/.test(method_of(url)) || url.searchParams.get("cmd") === "web_logout";

// a POST is kept under its address and body
const key_of = async (req) => (req.method === "GET" ? req : new Request(`${req.url}${req.url.includes("?") ? "&" : "?"}__ss_body=${encodeURIComponent(await req.clone().text())}`));

// a call's arguments, the same however they were sent (in the address, form-encoded or JSON; jQuery's "_" and empty
// ones left out), so that a call made again elsewhere finds the copy
const args_of = async (req, url) => {
	const out = {};
	for (const [k, v] of url.searchParams) out[k] = v;
	if (req.method !== "GET") {
		const text = await req.clone().text();
		if ((req.headers.get("Content-Type") || "").includes("json")) {
			try {
				for (const [k, v] of Object.entries(JSON.parse(text) || {})) out[k] = v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
			} catch (err) { /* not JSON after all */ }
		} else for (const [k, v] of new URLSearchParams(text)) out[k] = v;
	}
	for (const k of Object.keys(out)) if (k === "_" || k === "cmd" || out[k] === "") delete out[k];
	return out;
};
const api_key = (method, args) => `${location.origin}/__ss_api/${method}?${Object.keys(args).sort()
	.map((k) => `${encodeURIComponent(k)}=${encodeURIComponent(args[k])}`).join("&")}`;
const loose_key = (method, args) => {
	const id = ID_ARGS.find((k) => args[k]);
	return id && `${location.origin}/__ss_api/${method}?__${id}=${encodeURIComponent(args[id])}`;
};

const keep = async (key, res) => {
	if (res && res.ok && !res.redirected && res.type === "basic") await (await caches.open(CACHE)).put(key, res.clone());
	return res;
};
const saved = async (key) => (await caches.open(CACHE)).match(key, { ignoreVary: true });

const json = (body, headers = {}) => new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json", ...headers } });
const nothing = (status = 200) => new Response(JSON.stringify({}), { status, headers: { "Content-Type": "application/json", "X-SS-Offline": "1" } });

const offline = () => {
	const ar = lang ? lang.startsWith("ar") : true;
	const message = ar ? "لا يوجد اتصال بالانترنت. اتصل بالشبكه ثم حاول مره اخرى، فالتغييرات تحتاج الى الانترنت."
		: "You're offline. Connect to the internet and try again: changes need the network.";
	return new Response(JSON.stringify({ exc_type: "OfflineError",
		_server_messages: JSON.stringify([JSON.stringify({ message, title: ar ? "لا يوجد اتصال" : "Offline", indicator: "orange" })]) }),
	{ status: 417, headers: { "Content-Type": "application/json", "X-SS-Offline": "1" } });
};

const OFFLINE_PAGE = `<!doctype html><html dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<body style="font-family:system-ui;display:grid;place-items:center;min-height:90vh;text-align:center;color:#333">
<div><div style="font-size:48px">📡</div><h2>لا يوجد اتصال بالانترنت</h2><p>اتصل بالشبكه ثم حاول مره اخرى.</p>
<p dir="ltr" style="color:#777">You're offline. Connect to the internet and try again.</p>
<button onclick="location.reload()" style="font-size:16px;padding:8px 20px">↻</button></div></body></html>`;

const is_app = (url) => url.pathname.startsWith("/desk") || url.pathname.startsWith("/app") || url.pathname === "/student";

// The page from the server, kept; an app screen is also kept as the last one opened
const fresh_page = async (req, url) => {
	const res = await fetch(req);
	await keep(req, res);
	if (res.ok && !res.redirected && is_app(url)) {
		await keep(HOME, res);
		await (await caches.open(CACHE)).put(HOME_URL, new Response(url.pathname + url.search));
	}
	return res;
};

// An app screen opens at once from its saved copy (asked for on 2026-11-03: the phone app opening without a wait) and
// is fetched again behind it for the next time; the copy says so, and the page takes this session's CSRF token before
// it starts (ss_offline.js). Any other page: from the server, the copy only offline.
const page = async (e, req, url) => {
	const fresh = fresh_once.delete(url.pathname + url.search);
	const copy = !fresh && is_app(url) && req.cache !== "reload" && req.cache !== "no-cache" && (await saved(req));
	if (copy) {
		e.waitUntil(fresh_page(req.clone(), url).catch(() => {}));
		const text = (await copy.text()).replace("<head>", "<head><script>window.ss_from_copy = 1;</script>");
		const headers = new Headers(copy.headers);
		headers.delete("Content-Length");
		headers.delete("Content-Encoding");
		return new Response(text, { status: copy.status, headers });
	}
	try {
		return await fresh_page(req, url);
	} catch (err) {
		const copy = await saved(req);
		if (copy) return copy;
		// the sign-in page (where the phone app starts) or any other page not kept: on to the last app screen, at its
		// own address, so the desk opens that screen and not one it has no copy of
		const home_url = await saved(HOME_URL);
		if (home_url && !is_app(url)) return Response.redirect(new URL(await home_url.text(), url.origin).href, 302);
		return (await saved(HOME)) || new Response(OFFLINE_PAGE, { headers: { "Content-Type": "text/html; charset=utf-8" } });
	}
};

// A read goes to the server; one slow to answer (a weak network) is answered from its copy after a moment, and the
// server's answer is still kept for the next time
const SLOW = 3000;
const read = async (e, req, url) => {
	const method = method_of(url);
	const args = method && (await args_of(req, url));
	const key = method ? api_key(method, args) : await key_of(req);
	const loose = method && loose_key(method, args);
	const copy = () => saved(key).then((c) => c || (loose && saved(loose)));
	const net = fetch(req).then(async (res) => {
		await keep(key, res);
		if (loose) await keep(loose, res);
		return res;
	});
	e.waitUntil(net.catch(() => {}));
	const slow = new Promise((ok) => setTimeout(() => copy().then((c) => c && ok(c)), SLOW));
	try {
		return await Promise.race([net, slow]);
	} catch (err) {
		// a read never made online has no copy: it fails without a message (the banner already says offline)
		return (await copy()) || nothing(417);
	}
};

// ---- changes that wait offline (QUEUED), in IndexedDB, which the page reads too (ss_offline.js) ----
const done = (r) => new Promise((ok, fail) => { r.onsuccess = () => ok(r.result); r.onerror = () => fail(r.error); });
const queue = async (mode) => {
	const r = indexedDB.open("ss-offline", 1);
	r.onupgradeneeded = () => r.result.createObjectStore("queue", { keyPath: "id", autoIncrement: true });
	return (await done(r)).transaction("queue", mode).objectStore("queue");
};
const now = () => {
	const d = new Date(), p = (n) => String(n).padStart(2, "0");
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
};
const PARTS = ["first_name", "second_name", "third_name", "fourth_name"];

// the student's kept profile (and his row in his classes' lists) shows what was changed, until it is sent
const apply_student = async (student, values) => {
	const cache = await caches.open(CACHE);
	let shown = null;
	for (const k of await cache.keys()) {
		const u = new URL(k.url);
		const list = u.pathname === "/__ss_api/coptic_sunday_school.hub.get_students";
		if (!list && u.pathname !== "/__ss_api/coptic_sunday_school.hub.get_student") continue;
		if (!list && (u.searchParams.get("student") || u.searchParams.get("__student")) !== student) continue;
		const body = await (await cache.match(k)).json().catch(() => null);
		if (!body || !body.message) continue;
		for (const s of list ? body.message.filter((r) => r.student === student) : [body.message]) {
			for (const [f, v] of Object.entries(values)) if (!list || f in s) s[f] = v;
			if (PARTS.some((f) => f in values) && (list || PARTS.some((f) => f in s))) {
				const full = PARTS.map((f) => String((list ? values[f] : s[f]) || "").trim()).filter(Boolean).join(" ");
				if (full && (!list || PARTS.every((f) => f in values))) s.full_name = full;
			}
			if (!list) shown = s;
		}
		await cache.put(k, json(body));
	}
	return shown;
};

const queue_change = async (method, args) => {
	const user = await saved(USER).then((r) => r && r.text());
	const all = await done((await queue("readonly")).getAll());
	let change = { method, args, user, at: Date.now() };
	if (method.endsWith(".save_student")) {
		// several saves of one student are one change: what was changed last wins
		const values = JSON.parse(args.values || "{}");
		const before = all.find((c) => c.method === method && c.user === user && c.args.student === args.student);
		if (before) change = { ...before, args: { ...args, values: JSON.stringify({ ...JSON.parse(before.args.values || "{}"), ...values }) } };
		const s = await apply_student(args.student, values);
		change.label = s && s.full_name;
	} else {
		if (!args.review_date) change.args = { ...args, review_date: now() };  // when it was done, not when it is sent
		const s = await saved(loose_key("coptic_sunday_school.hub.get_student", { student: args.student })).then((r) => r && r.json()).catch(() => null);
		change.label = s && s.message && s.message.full_name;
	}
	await done((await queue("readwrite")).put(change));
	const count = all.length + (change.id ? 0 : 1);
	for (const c of await self.clients.matchAll()) c.postMessage({ queued: count });
	return change;
};

// a QUEUED change: as usual online; offline it waits, and the page is answered as if it was saved
const change = async (req, url, method) => {
	const args = await args_of(req, url);
	try {
		return await fetch(req);
	} catch (err) {
		await queue_change(method, args);
		const message = method.endsWith(".save_student")
			? { ...((await saved(loose_key("coptic_sunday_school.hub.get_student", args)).then((r) => r && r.json()).catch(() => null)) || {}).message, ss_queued: 1 }
			: { ss_queued: 1 };
		return json({ message }, { "X-SS-Offline": "1" });
	}
};

// a file of the site (scripts, styles, pictures): the copy at once, refreshed behind
const file = async (req) => {
	const copy = await saved(req);
	const fresh = fetch(req).then((res) => keep(req, res)).catch(() => null);
	return copy || (await fresh) || Response.error();
};

self.addEventListener("fetch", (e) => {
	const req = e.request;
	const url = new URL(req.url);
	if (url.origin !== location.origin || url.pathname.startsWith("/socket.io")) return;
	if (signs_out(url)) {
		e.respondWith(Promise.all([caches.delete(CACHE), queue("readwrite").then((q) => done(q.clear())).catch(() => {})]).then(() => fetch(req)));
		return;
	}
	if (req.headers.get("X-SS-Sync")) return;  // a waiting change, sent by the page: straight to the server
	// a file upload goes as the browser sends it: passed on from here, iOS drops its file and the server answers
	// "file_url or file_name must be set" (the gift photo, 2026-11-20)
	if (/(^|\.)upload_file$/.test(method_of(url))) return;
	if (req.mode === "navigate") return e.respondWith(page(e, req, url));
	if (req.method === "GET" && (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/files/"))) return e.respondWith(file(req));
	if (QUEUED.has(method_of(url))) return e.respondWith(change(req, url, method_of(url)));
	if (is_read(req, url)) return e.respondWith(read(e, req, url));
	// a change: as usual online; offline, it asks for the network instead
	const quiet = QUIET.has(method_of(url).split(".").pop());
	e.respondWith(fetch(req).catch(() => (quiet ? nothing() : offline())));
});
