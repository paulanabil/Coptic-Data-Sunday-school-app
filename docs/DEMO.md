# Frozen demo site ("Deep Freeze")

Let visitors try the app as the service admin of a made-up church. They can change anything; when they leave, the next visitor
finds the original data again. Real data is never involved: the demo is a **separate Frappe site with its own database**.

## How it works

- `coptic_sunday_school/demo.py` is inert unless the site has `"demo_mode": 1` in `site_config.json`. On the production site it refuses everything.
- `/api/method/coptic_sunday_school.demo.enter` signs the visitor in as `demo.admin@example.com` (no password is ever shown) and opens the app.
- The sign-in page shows a **Try the demo** button: on the demo site it goes to `enter`; on your real site set
  `bench --site <real site> set-config demo_url "https://demo.example.com/api/method/coptic_sunday_school.demo.enter"`.
- The demo account cannot change the shared password, delete itself, register push devices, or reach Sons of Light / Telegram.
- When the demo account logs out (all its sessions end) or has been idle for 12 minutes, `tools/demo-freeze.sh` restores a pristine data-only dump (about 10-30 seconds).
  While it runs, `enter` shows "Preparing the demo" and retries by itself.
- One shared account: whoever leaves ends the visit for everyone on the demo at that moment. That is fine for a demo.

## Set it up

1. Create a second site (own database, ideally its own stack) with the app: `bench new-site demo.example.com --install-app coptic_sunday_school`.
2. `bench --site demo.example.com set-config demo_mode 1`, then `bench --site demo.example.com execute coptic_sunday_school.demo.seed`
   (makes a made-up church: 32 students, 7 servants, 4 classes, meetings and points).
3. Edit the paths and site name at the top of `tools/demo-freeze.sh` to match your stack, run `tools/demo-freeze.sh snapshot`
   to take the pristine dump, then run `tools/demo-freeze.sh` as a service (systemd `Restart=always`).
4. After any migrate that changes tables, or when you change the made-up data, run `snapshot` again.
5. Serve it over HTTPS on its own domain, with a small upload limit (e.g. `client_max_body_size 2m`).
