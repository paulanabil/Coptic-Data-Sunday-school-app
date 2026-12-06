// Frappe's update-password page turns Confirm on only after a key is pressed, so a password the
// browser or a password manager fills in left the button off and the click did nothing. Keep it on:
// the page's own submit check says what is missing or doesn't match.
$(() => {
	if (location.pathname !== "/update-password") return;
	const button = $("#update");
	const enable = () => button.prop("disabled", false).css("cursor", "pointer");
	enable();
	// after the page's 500 ms keyup check, which turns it off again while the passwords differ
	$("#reset-password input").on("input change keyup paste", () => setTimeout(enable, 600));
});

// The sign-in page: a first sign-in (and a forgotten password) is a code to the e-mail (password_reset.py)
$(() => {
	// the sign-in page wherever it shows: /login in the app, and the site's own address in a browser (2026-11-18)
	if (!document.querySelector(".for-login .form-login") || document.querySelector(".ss-first-time")) return;
	const form = document.querySelector(".form-login, .login-content form, #page-login form");
	if (!form) return;
	const p = document.createElement("p");
	p.className = "ss-first-time text-center";
	p.style.marginTop = "12px";
	// the page's own language (a guest's web page has no translations loaded)
	const ar = (document.documentElement.lang || "").startsWith("ar");
	p.innerHTML = ar ? `اول مره تدخل، او نسيت كلمة المرور؟ <a href="/reset-password">احصل على رمز عبر البريد الالكترونى او تليجرام</a>`
		: `First time here, or forgot your password? <a href="/reset-password">Get a code by e-mail or Telegram</a>`;
	form.after(p);
	// Frappe's own "Forgot Password?" asks for an e-mail only: ours takes an e-mail or a Telegram number
	document.querySelectorAll('a[href="#forgot"]').forEach((a) => { a.href = "/reset-password"; });
	if (location.hash === "#forgot") location.replace("/reset-password");
	// a login that never had a password goes straight to its code, its login filled in: with a password typed
	// (accounts.FirstSignInError), or with none, before Frappe's "Password is required" (accounts.is_first_sign_in)
	const to_code = (usr) => { location.href = `/reset-password?first=1&login=${encodeURIComponent(usr)}`; };
	$(document).ajaxComplete((_e, xhr, opts) => {
		if (!(opts.url || "").includes("/api/method/login") || (xhr.responseJSON || {}).exc_type !== "FirstSignInError") return;
		to_code(new URLSearchParams(opts.data || "").get("usr") || $("#login_email").val() || "");
	});
	document.addEventListener("submit", (e) => {
		const login = e.target.closest && e.target.closest(".form-login");
		const usr = ($("#login_email").val() || "").trim();
		if (!login || !usr || $("#login_password").val()) return;
		e.preventDefault();
		e.stopImmediatePropagation();  // before Frappe's own check, on the form
		frappe.call({ method: "coptic_sunday_school.accounts.is_first_sign_in", args: { login: usr }, type: "POST",
			callback: (r) => (r.message ? to_code(usr) : $(login).trigger("submit")),  // jQuery's trigger: Frappe's check
			error: () => $(login).trigger("submit") });
	}, true);
});

// Sign in with Google (google_login.py): the button sits first on the sign-in page, above the password form. In the
// phone app (user agent "CopticDataApp") the app opens it in the system browser's sheet, as Google refuses web views
// (lib/khidma/google_sign_in.dart). A Google account that has no login here comes back with ?google_error=no_account:
// "contact Coptic Data service" and a WhatsApp button.
$(() => {
	if (document.querySelector(".ss-google")) return;
	const form = document.querySelector(".for-login .form-login");
	if (!form) return;
	const ar = (document.documentElement.lang || "").startsWith("ar");
	const t = (en, a) => (ar ? a : en);
	const params = new URLSearchParams(location.search);
	const app = navigator.userAgent.includes("CopticDataApp") ? 1 : 0;
	const next = params.get("redirect-to") || "";
	const q = new URLSearchParams({ app, redirect_to: next });
	const start = "/api/method/coptic_sunday_school.google_login.start?" + q;
	const start_telegram = "/api/method/coptic_sunday_school.telegram_login.start?" + q;

	const block = document.createElement("div");
	block.className = "ss-google";
	block.innerHTML = `
		<a class="ss-google-btn" href="${start}">
			<svg viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>
			<span>${t("Continue with Google", "المتابعة باستخدام Google")}</span>
		</a>
		<a class="ss-google-btn ss-telegram-btn" href="${start_telegram}">
			<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="24" fill="#27A7E7"/><path fill="#fff" d="M10.6 23.4 34.9 14c1.1-.4 2.1.3 1.7 1.9l-4.1 19.4c-.3 1.4-1.1 1.7-2.3 1.1l-6.3-4.6-3 2.9c-.3.3-.6.6-1.2.6l.4-6.4 11.6-10.5c.5-.4-.1-.7-.8-.3L14.5 28l-6.2-1.9c-1.3-.4-1.4-1.3.3-2z"/></svg>
			<span>${t("Continue with Telegram", "المتابعة باستخدام Telegram")}</span>
		</a>
		<div class="ss-or">${t("or sign in with your password", "او سجل الدخول بكلمة المرور")}</div>`;
	form.before(block);

	// "Try the demo" (demo.py): on the production site a link to the frozen demo site; on the demo site itself the way in
	fetch("/api/method/coptic_sunday_school.demo.info").then((r) => r.json()).then((r) => {
		const url = r.message && r.message.url;
		if (!url) return;
		const demo = document.createElement("a");
		demo.className = "ss-google-btn ss-demo-btn";
		demo.href = url;
		demo.innerHTML = `<span>${t("Try the demo", "جرّب النسخة التجريبية")}</span>`;
		block.querySelector(".ss-or").before(demo);
	}).catch(() => {});

	if (params.get("social_error") || params.get("google_error")) {
		const reason = params.get("social_error") || params.get("google_error");
		const text = {
			no_account: [t("No account found", "لا يوجد حساب"),
				t("This account isn't registered in Coptic Data. Please contact the Coptic Data service on WhatsApp.",
					"هذا الحساب غير مسجل في Coptic Data. من فضلك تواصل مع خدمة Coptic Data عبر واتساب.")],
			cancelled: [t("Sign-in cancelled", "تم الغاء الدخول"), t("You can try again, or sign in with your password.", "يمكنك المحاولة مرة اخرى او الدخول بكلمة المرور.")],
			expired: [t("Sign-in expired", "انتهت المحاولة"), t("Please try again.", "من فضلك حاول مرة اخرى.")],
			failed: [t("Sign-in failed", "تعذر تسجيل الدخول"), t("Please try again, or sign in with your password.", "حاول مرة اخرى او ادخل بكلمة المرور.")],
		}[reason] || [t("Sign-in failed", "تعذر تسجيل الدخول"), ""];
		history.replaceState(null, "", location.pathname + (next ? "?redirect-to=" + encodeURIComponent(next) : ""));
		const pop = document.createElement("div");
		pop.className = "ss-pop";
		pop.dir = ar ? "rtl" : "ltr";
		pop.innerHTML = `<div class="ss-pop-card"><h3></h3><p></p>
			${reason === "no_account" && window.SS_WHATSAPP ? `<a class="ss-wa" href="https://wa.me/${window.SS_WHATSAPP}" target="_blank" rel="noopener">
				<svg viewBox="0 0 32 32" aria-hidden="true"><path fill="#fff" d="M16.04 3C9.4 3 4 8.4 4 15.03c0 2.12.55 4.19 1.6 6.01L4 29l8.14-1.56a12 12 0 0 0 3.9.65h.01C22.68 28.09 28 22.7 28 16.07 28 9.4 22.69 3 16.04 3zm0 22.07h-.01a9.96 9.96 0 0 1-5.08-1.39l-.36-.21-4.83.93.96-4.7-.24-.38a9.9 9.9 0 0 1-1.52-5.29c0-5.5 4.5-9.97 10.03-9.97 5.52 0 10.02 4.47 10.02 9.99 0 5.5-4.5 9.02-10.97 9.02zm5.5-7.47c-.3-.15-1.78-.88-2.05-.98-.28-.1-.48-.15-.68.15-.2.3-.78.98-.95 1.18-.18.2-.35.22-.65.07-.3-.15-1.27-.47-2.42-1.5-.9-.8-1.5-1.78-1.67-2.08-.18-.3-.02-.46.13-.6.14-.13.3-.35.45-.52.15-.18.2-.3.3-.5.1-.2.05-.38-.02-.53-.08-.15-.68-1.64-.93-2.25-.24-.58-.5-.5-.68-.51h-.58c-.2 0-.53.08-.8.38-.28.3-1.05 1.03-1.05 2.5s1.08 2.9 1.23 3.1c.15.2 2.12 3.23 5.13 4.53.72.31 1.28.5 1.71.64.72.23 1.37.2 1.89.12.58-.09 1.78-.73 2.03-1.43.25-.7.25-1.3.18-1.43-.08-.13-.28-.2-.58-.35z"/></svg>
				<span>${t("Chat on WhatsApp", "تواصل عبر واتساب")}</span></a>` : ""}
			<button type="button" class="ss-pop-close">${t("Close", "اغلاق")}</button></div>`;
		pop.querySelector("h3").textContent = text[0];
		pop.querySelector("p").textContent = text[1];
		pop.querySelector(".ss-pop-close").onclick = () => pop.remove();
		document.body.append(pop);
	}
});

// An error page (Frappe's 403 / 404 / 500) is a dead end in the phone app, which has no address bar or back button
// (asked for on 2026-11-12: "stuck in any page"): it gets Back, Try again and Home.
$(() => {
	const box = document.querySelector(".error-page > div");
	if (!box || box.querySelector(".ss-error-actions")) return;
	// A sign-in step's answer (a POST, like mobile.open_site) cannot be loaded again: "again" is then the home page,
	// where the app signs in anew if it has to.
	const again = () => (location.pathname.startsWith("/api/") ? location.replace("/") : location.reload());
	// A 500 right after signing in is usually two requests meeting on the same database row: the same page a moment
	// later works, so it is retried once by itself before the person sees it.
	try {
		const key = "ss_500_retry:" + location.pathname;
		if (/\b500\b/.test(box.textContent) && Date.now() - (+sessionStorage.getItem(key) || 0) > 30000) {
			sessionStorage.setItem(key, Date.now());
			return setTimeout(again, 700);
		}
	} catch (e) {}
	const ar = (document.documentElement.lang || "").startsWith("ar");
	const t = (en, a) => (ar ? a : en);
	const row = document.createElement("div");
	row.className = "ss-error-actions";
	const button = (label, onclick, primary) => {
		const b = document.createElement("button");
		b.type = "button";
		b.className = "btn " + (primary ? "btn-primary" : "btn-default");
		b.textContent = label;
		b.onclick = onclick;
		row.append(b);
	};
	button(t("Back", "رجوع"), () => (history.length > 1 ? history.back() : (location.href = "/")), true);
	button(t("Try again", "حاول مرة اخرى"), () => (location.pathname.startsWith("/api/") ? again() : window.ss_reload ? window.ss_reload() : location.reload()));
	button(t("Home", "الرئيسية"), () => { location.href = "/"; });
	box.append(row);
});
