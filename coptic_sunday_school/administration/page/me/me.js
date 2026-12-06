// Me (the bottom bar's fourth tab, ss_shell.js): who is signed in, his own profile, his language and password,
// signing out; a System Manager also reaches every app from here (desk_shell.py).
frappe.pages["me"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Me"), single_column: true });
	wrapper.me = new Me(page);
};
frappe.pages["me"].on_page_show = (wrapper) => { if (wrapper.me) { wrapper.me.draw(); wrapper.me.load_pref(); } };

class Me {
	constructor(page) {
		this.$root = $(`<div class="ss-hub ss-me"></div>`).appendTo(page.body);
		this.$root.on("click", "[data-do]", (e) => { e.preventDefault(); this[$(e.currentTarget).attr("data-do")](); });
		// a whole row is its button: a page of the site, or something here
		const HREF = { password: "/reset-password", apps: "/apps?all=1" };  // ?all: the screen of apps opens (desk_shell.py keep_out_of_desk)
		this.$root.on("click", ".ss-row[data-key]", (e) => {
			const key = $(e.currentTarget).attr("data-key");
			HREF[key] ? (location.href = HREF[key]) : this[key]();
		});
		this.$root.on("click", ".ss-lang[data-lang]", (e) => this.language($(e.currentTarget).attr("data-lang")));
		// which profile opens at sign-in, for a login with more than one (accounts.set_profile_pref)
		this.$root.on("click", "[data-profile-pref]", (e) => frappe.call({ method: "coptic_sunday_school.accounts.set_profile_pref",
			args: { pref: $(e.currentTarget).attr("data-profile-pref") }, type: "POST" }).then((r) => { this.pref = r.message; this.draw(); }));
		// lite mode (ss_lite.js): in the phone app it is the app's own Settings (site_view.dart), here in a browser
		this.$root.on("click", "[data-lite]", (e) => { window.ss_set_lite($(e.currentTarget).attr("data-lite")); this.draw(); });
	}

	refresh() {
		this.draw();
	}

	load_pref() {
		frappe.call({ method: "coptic_sunday_school.accounts.get_profile_pref" }).then((r) => { this.pref = r.message; this.draw(); });
	}

	draw() {
		const s = frappe.boot.ss_shell || {};
		const user = frappe.boot.user;
		const lang = (frappe.boot.lang || "ar").slice(0, 2);
		const esc = frappe.utils.escape_html;
		const item = (action, label, sub) => ss.row({ key: action, title: esc(label), sub: sub ? esc(sub) : "",
			end: '<span class="ss-chevron" aria-hidden="true">›</span>' });
		this.$root.html(`
			${ss.profile_dock()}
			<div class="ss-me-card">
				${ss.avatar(user.user_image || frappe.user.image(), frappe.user.full_name(), 72)}
				<div><div class="ss-me-name">${esc(frappe.user.full_name())}</div>
				<div class="ss-note" dir="ltr">${esc(frappe.session.user)}</div></div>
			</div>
			<div class="ss-section-title">${__("My account")}</div>
			<div class="ss-rows">
				${s.servant ? item("profile", __("My profile"), __("Your details, photo and where you serve")) : ""}
				${item("password", __("Change password"), __("With your current password, or a code by e-mail or Telegram"))}
			</div>
			<div class="ss-section-title">${__("Language")}</div>
			<div class="ss-langs ss-me-langs">${[["ar", "العربيه"], ["en", "English"]].map(([k, l]) =>
				`<button type="button" class="ss-lang${k === lang ? " on" : ""}" data-lang="${k}">${l}</button>`).join("")}</div>
			${window.ss_set_lite && !document.documentElement.classList.contains("ss-in-app") ? `<div class="ss-section-title">${__("Lite mode")}</div>
				<div class="ss-note">${__("For an old or slow phone: fewer effects and less drawn at once. Your offline data stays as it is.")}</div>
				<div class="ss-langs ss-me-langs">${[["auto", __("Automatic")], ["on", __("On")], ["off", __("Off")]].map(([k, l]) =>
					`<button type="button" class="ss-lang${k === (window.ss_lite_pref || "auto") ? " on" : ""}" data-lite="${k}">${l}</button>`).join("")}</div>` : ""}
			${this.pref && this.pref.several ? `<div class="ss-section-title">${__("When I sign in")}</div>
				<div class="ss-note">${__("This login opens more than one profile. Choose what opens when you sign in or open the app.")}</div>
				<div class="ss-langs ss-me-langs">${[["ask", __("Ask me each time")], ["last", __("The last one I used")], ["servant", __("The servant profile first")]].map(([k, l]) =>
					`<button type="button" class="ss-lang${k === this.pref.pref ? " on" : ""}" data-profile-pref="${k}">${l}</button>`).join("")}</div>` : ""}
			${window.ss_free && ss_free() ? `<div class="ss-section-title">${__("Administration")}</div>
				<div class="ss-rows">${item("apps", __("All apps"), __("Frappe and every other app on this site"))}</div>` : ""}
			<div class="ss-me-out"><button type="button" class="btn btn-default" data-do="logout">${__("Log out")}</button></div>
			${s.servant ? `<div class="ss-me-out"><button type="button" class="btn btn-link text-danger" data-do="delete_account">${__("Delete my account")}</button></div>` : ""}`);
	}

	profile() {
		const s = frappe.boot.ss_shell || {};
		s.servant && ss.servant_sheet(s.servant, { done: () => this.draw() });
	}

	language(lang) {
		if (lang === (frappe.boot.lang || "").slice(0, 2)) return;
		frappe.call({ method: "coptic_sunday_school.language.choose_language", args: { language: lang }, type: "POST", freeze: true })
			.then(() => location.reload());
	}

	// asked in the app's own sheet (ss.confirm), not Frappe's Yes / No box
	logout() {
		ss.confirm({ title: __("Log out?"), message: __("You'll need your password to sign in again."), yes: __("Log out"), danger: true })
			.then((yes) => yes && frappe.call({ method: "logout", freeze: true }).then(() => frappe.app.redirect_to_login()));
	}

	// the App Store asks for deleting an account inside the app: asked in the sheet, then the password
	delete_account() {
		ss.confirm({ title: __("Delete my account?"), message: __("Your login, your profile and everything about you are deleted for good. This can't be undone."),
			yes: __("Delete my account"), danger: true }).then((yes) => {
			if (!yes) return;
			frappe.prompt([{ fieldname: "password", fieldtype: "Password", label: __("Your password"), reqd: 1 }], (v) =>
				frappe.call({ method: "coptic_sunday_school.delete_account.delete_my_account", args: { password: v.password }, type: "POST", freeze: true })
					.then(() => { location.href = "/login"; }), __("Delete my account"), __("Delete"));
		});
	}
}
