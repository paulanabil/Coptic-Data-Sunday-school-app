# Install prompt for Claude Code / Codex (Ubuntu)

Open a terminal on the Ubuntu server (22.04 or 24.04, sudo access, a domain name pointing at it), start Claude Code or Codex there,
and paste everything inside the box. Replace the three values in `<...>` first.

```text
Install the "Coptic Data Sunday school app" on this Ubuntu server, next to Frappe, and make it work over HTTPS.

Values: DOMAIN=<school.example.com>  ADMIN_EMAIL=<me@example.com>  SITE_ADMIN_PASSWORD=<choose a strong password>

Source: https://github.com/paulanabil/Coptic-Data-Sunday-school-app (read its README.md first). It is a Frappe v16 app named
coptic_sunday_school. It needs Python 3.14, Node 20+, MariaDB 11, Redis, nginx, supervisor, wkhtmltopdf and git.

Do this step by step, checking each step worked before the next, and tell me before anything destructive:
1. Check the OS, free disk (>= 10 GB) and RAM (>= 4 GB). Use sudo only where needed. Do not touch other sites or databases already on the machine.
2. Install system packages, MariaDB 11 (utf8mb4, collation utf8mb4_unicode_ci), Redis, nginx, Node 20 + yarn, and Python 3.14
   (use uv or the deadsnakes PPA if Ubuntu's Python is older). Create a normal user "frappe" to own the bench.
3. As that user: pip install frappe-bench, then `bench init --frappe-branch version-16 ~/frappe-bench`.
4. `bench new-site $DOMAIN --admin-password $SITE_ADMIN_PASSWORD`, then `bench get-app https://github.com/paulanabil/Coptic-Data-Sunday-school-app`
   and `bench --site $DOMAIN install-app coptic_sunday_school`, then `bench --site $DOMAIN migrate` and `bench build --app coptic_sunday_school`.
5. Optional, ask me first: photo attendance needs `./env/bin/pip install "opencv-python-headless==5.1.0.95"` and
   `./env/bin/python apps/coptic_sunday_school/fetch_face_models.py ~/models`.
6. Production: `sudo bench setup production frappe`, then HTTPS with Let's Encrypt (`bench setup lets-encrypt $DOMAIN` or certbot --nginx, email $ADMIN_EMAIL).
   Open only ports 80/443 (and SSH) in ufw. Turn on `bench --site $DOMAIN set-config` options: disable public sign-up, scheduler enabled.
7. Backups: a nightly cron for `bench --site $DOMAIN backup --with-files`, keeping 7 days, and tell me where the files are and that I must
   copy them off this machine together with site_config.json's encryption_key.
8. Verify: `curl -s https://$DOMAIN/api/method/coptic_sunday_school.mobile.session_info` returns JSON containing "csrf_token";
   the login page loads; `bench --site $DOMAIN list-apps` shows coptic_sunday_school. Optionally run
   `bench --site $DOMAIN set-config allow_tests true && bench --site $DOMAIN run-tests --app coptic_sunday_school` on a THROWAWAY site only, never the real one.
9. Finish with a short report: URL, admin login name (never print the password), what was installed, backup location, and what I still must do by hand
   (DNS, firewall on my router, entering my domain under "نطاق خاص" in the Coptic Data phone app).

Never print or store my passwords in files other than the site config Frappe itself writes. Do not commit anything anywhere.
```
