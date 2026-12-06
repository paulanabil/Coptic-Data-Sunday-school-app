# Coptic Data Sunday school app

Open-source Sunday School management for Coptic Orthodox churches, built as a **Frappe v16 app**. It runs the server side of the
**Coptic Data** phone app (Services tab) and also has a full web desk.

- Church structure: dioceses, governorates, churches, services, grades and classes, academic years
- People: students (with siblings and other services) and servants, enrollments, transfers, promotions
- Attendance (also from a photo, using face matching), points ledger, achievements, competitions, follow-up and lesson-leader rotation
- Announcements, reports, Arabic and English interface (right-to-left supported), push notifications, Telegram and Google sign-in
- Scoped permissions: roles say *what* someone is, servant assignments say *where* (class, service, church, governorate, diocese)

The Python package is called `coptic_sunday_school`; the name people see is **Coptic Data Sunday school app**.

## Get the phone app

The **Coptic Data** iOS and Android app is optimised for this Sunday School app: its Services tab is built to work with this server out of the box.

| Platform | Link |
|---|---|
| iPhone / iPad (App Store) | https://apps.apple.com/us/app/coptic-data/id6831604246 |
| Android (Google Play) | https://play.google.com/store/apps/details?id=org.copticdata.coptic_data |

## Try the live demo

https://demosundaycd.duckdns.org (tap **Try the demo** on the sign-in page). You enter as the service admin of a made-up church and can edit anything:
nothing is kept, and the next visitor always finds the original data. How it works and how to run your own: [docs/DEMO.md](docs/DEMO.md).

## Follow Coptic Data

- Facebook: https://facebook.com/copticdata
- Instagram: https://instagram.com/copticdata
- YouTube: https://youtube.com/@copticdata
- TikTok: https://tiktok.com/@copticdata

## Install the server

You need a **Frappe Framework v16** site (Python 3.14, Node 20+, MariaDB 11, Redis). If you already run Frappe, skip to step 2.

### 1. Install Frappe (once)

Follow the official guide: <https://frappeframework.com/docs/user/en/installation>. In short:

```bash
pip install frappe-bench
bench init --frappe-branch version-16 frappe-bench
cd frappe-bench
bench new-site school.example.com --admin-password 'choose-a-strong-one'
```

### 2. Install this app next to Frappe

```bash
bench get-app https://github.com/paulanabil/Coptic-Data-Sunday-school-app
bench --site school.example.com install-app coptic_sunday_school
bench --site school.example.com migrate
bench build --app coptic_sunday_school
bench restart
```

Open the site, sign in as `Administrator`, and open the **Coptic Data Sunday school app** tile on the Apps screen.
Installation creates the roles (`SS Administrator`, `SS Servant`, `SS Student`), the 22 common grades, and the default settings.

Optional: attendance from a photo needs OpenCV and two small face models:

```bash
./env/bin/pip install "opencv-python-headless==5.1.0.95"
./env/bin/python apps/coptic_sunday_school/fetch_face_models.py ~/models
```

### Let Claude Code or Codex install it (Ubuntu)

Don't want to type the commands yourself? Open Claude Code or Codex on your Ubuntu server and paste the ready-made prompt from
[docs/AI-INSTALL-PROMPT.md](docs/AI-INSTALL-PROMPT.md). It installs Frappe, this app, HTTPS and nightly backups, and checks that it works.

### Docker instead

`Containerfile` builds an image on top of the official Frappe image with the app, OpenCV and the face models included
(`docker build -f Containerfile -t coptic-sunday-school .`). Run it with the standard
[frappe_docker](https://github.com/frappe/frappe_docker) compose files, using that image as `CUSTOM_IMAGE`, then create the site and run
`bench --site <site> install-app coptic_sunday_school` as above.

### Production checklist

- Serve the site over **HTTPS** with a valid certificate (Let's Encrypt). The phone app needs HTTPS.
- Run `bench setup production` (nginx + supervisor), or use the Docker route behind your own reverse proxy.
- Turn off public sign-up; accounts are created by administrators (a profile and its login are created together).
- Back up nightly: `bench --site <site> backup --with-files`, and keep a copy off the machine, together with `site_config.json`'s `encryption_key`.
- Optional integrations (push notifications, Google sign-in, Telegram, WhatsApp link on the sign-in message) are configured per site; see the settings pages and the code comments in `push.py`, `google_login.py`, `telegram.py`. To show a WhatsApp contact button on the "no account" message, set `window.SS_WHATSAPP = "<number with country code>"` in your site's custom JS.

## Use your own server in the phone app (نطاق خاص / custom domain)

The Coptic Data app connects to the default Coptic Data server. To use **your own** server instead:

1. Make sure your site is online over HTTPS, for example `school.example.com`.
2. Open the Coptic Data app, go to the **Services** tab, and on the sign-in screen tap **نطاق خاص** (Custom domain) at the bottom.
3. Type your domain (`school.example.com`, without `https://`) and tap **Save**. The app checks that the address is a Sunday School server (it asks the server's public `session_info` endpoint and rejects anything else, or a server that does not answer within 10 seconds).
4. Sign in with an account from your server. To go back to the default server, open the same dialog and tap **Use default**.

The setting is stored only on that phone.

## How to use it

1. **Set up the structure** (administrator): add your Diocese, Governorate, Church, Sunday School Service, then its Classes (service + grade) and the Academic Year.
2. **Add people**: students and servants, one by one or with Data Import / the Excel import. Each profile gets a login (e-mail or mobile). First sign-in lets the person choose a password.
3. **Give servants their scope**: create a *Servant Assignment* (role + class/service/church...). What each role may do is a table in **Sunday School Settings**.
4. **Run the weekly routine** in the phone app or web: open *My class* (فصلى), take attendance, award points, record follow-up and visits, publish announcements.
5. Students sign in to their own page to see points, achievements and announcements.

More detail: the requirements and the assumptions the design makes are in `docs/`.

## Development

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app coptic_sunday_school
python3 tools/gen_doctypes.py   # regenerates DocType JSON from the spec; controllers (*.py) are hand-written
```

The Sons of Light sync (`sol_*.py`) is optional code only: it ships with no data, accounts or credentials, and stays off until an administrator enters their own credentials in Sons of Light Sync Settings. The Google Drive lesson-copy endpoints stay disabled until you set your own `lessons_drive_token` in site config.

## License

MIT, see [LICENSE](LICENSE). Contributions are welcome.

---

<div dir="rtl">

# تطبيق كوبتيك داتا لمدارس الأحد (Coptic Data Sunday school app)

نظام مفتوح المصدر لإدارة مدارس الأحد في الكنيسة القبطية الأرثوذكسية، مبني كتطبيق على **Frappe الإصدار 16**. هو الخادم الذي يعمل عليه تبويب «الخدمة» في تطبيق **Coptic Data** على الموبايل، وفيه أيضاً واجهة ويب كاملة.

**ماذا يقدم؟**
- هيكل الكنيسة: الإيبارشيات والمحافظات والكنائس والخدمات والمراحل والفصول والعام الدراسي
- الأشخاص: المخدومون (وإخوتهم) والخدام، القيد والنقل والترقية
- الحضور (ويمكن أيضاً من صورة بالتعرف على الوجوه)، سجل النقاط، الإنجازات، المسابقات، المتابعة وتوزيع قراءة الدرس
- الإعلانات والتقارير، واجهة عربية وإنجليزية بالكامل، إشعارات، دخول بتيليجرام وجوجل
- صلاحيات بحسب النطاق: الدور يحدد *من هو* الشخص، وتكليف الخادم يحدد *أين* (فصل، خدمة، كنيسة، محافظة، إيبارشية)

## حمّل تطبيق الموبايل

| المنصة | الرابط |
|---|---|
| آيفون / آيباد (App Store) | https://apps.apple.com/us/app/coptic-data/id6831604246 |
| أندرويد (Google Play) | https://play.google.com/store/apps/details?id=org.copticdata.coptic_data |

تطبيق **Coptic Data** على iOS وأندرويد مُهيّأ ليعمل مع هذا النظام (تطبيق مدارس الأحد) مباشرة من تبويب «الخدمة».

## جرّب النسخة التجريبية

https://demosundaycd.duckdns.org (اضغط **جرّب النسخة التجريبية** في صفحة الدخول). تدخل كمسؤول خدمة في كنيسة تجريبية وتستطيع تعديل أي شيء:
لا يُحفظ شيء، وكل زائر جديد يجد البيانات الأصلية. شرح طريقة العمل وكيف تشغّل نسختك: [docs/DEMO.md](docs/DEMO.md).

## تابع كوبتيك داتا

- فيسبوك: https://facebook.com/copticdata
- إنستجرام: https://instagram.com/copticdata
- يوتيوب: https://youtube.com/@copticdata
- تيك توك: https://tiktok.com/@copticdata

## تثبيت الخادم بجانب Frappe

تحتاج موقع **Frappe v16** (بايثون 3.14، Node 20+، MariaDB 11، Redis). إن كان عندك Frappe شغال انتقل للخطوة 2.

**1) تثبيت Frappe (مرة واحدة)** — اتبع الدليل الرسمي: <https://frappeframework.com/docs/user/en/installation>

```bash
pip install frappe-bench
bench init --frappe-branch version-16 frappe-bench
cd frappe-bench
bench new-site school.example.com --admin-password 'كلمة-سر-قوية'
```

**2) تثبيت التطبيق**

```bash
bench get-app https://github.com/paulanabil/Coptic-Data-Sunday-school-app
bench --site school.example.com install-app coptic_sunday_school
bench --site school.example.com migrate
bench build --app coptic_sunday_school
bench restart
```

افتح الموقع وادخل بحساب `Administrator` ثم افتح أيقونة **Coptic Data Sunday school app**. التثبيت ينشئ الأدوار (`SS Administrator` و`SS Servant` و`SS Student`) والمراحل الـ22 والإعدادات الافتراضية.

**أو اترك Claude Code / Codex يثبّته لك (أوبونتو):** افتح الأداة على سيرفر أوبونتو والصق الأمر الجاهز من [docs/AI-INSTALL-PROMPT.md](docs/AI-INSTALL-PROMPT.md) بعد تغيير الدومين والبريد وكلمة السر؛ هو يثبّت Frappe والتطبيق وHTTPS والنسخ الاحتياطي ويتأكد أن كل شيء يعمل.

**للإنتاج:** استخدم **HTTPS** بشهادة صحيحة (Let's Encrypt) فتطبيق الموبايل يحتاجه، وأوقف التسجيل العام (الحسابات ينشئها المسؤولون)، وخذ نسخة احتياطية يومياً: `bench --site <site> backup --with-files` واحتفظ بنسخة خارج الجهاز مع `encryption_key` من `site_config.json`.

## استخدام خادمك الخاص في التطبيق (نطاق خاص)

1. تأكد أن موقعك يعمل على HTTPS، مثلاً `school.example.com`.
2. افتح تطبيق Coptic Data، تبويب **الخدمة**، وفي شاشة الدخول اضغط **نطاق خاص** في الأسفل.
3. اكتب النطاق (`school.example.com` بدون `https://`) واضغط **حفظ**. يتحقق التطبيق أن العنوان خادم مدارس أحد فعلاً، ويرفض أي عنوان آخر أو خادماً لا يرد خلال 10 ثوانٍ.
4. ادخل بحساب من خادمك. للعودة للخادم الأصلي افتح نفس النافذة واضغط **استخدام الافتراضي**.

الإعداد يُحفظ على هذا الهاتف فقط.

## طريقة الاستخدام

1. **جهّز الهيكل** (المسؤول): أضف الإيبارشية والمحافظة والكنيسة والخدمة ثم الفصول (خدمة + مرحلة) والعام الدراسي.
2. **أضف الأشخاص**: مخدومين وخداماً، واحداً واحداً أو بالاستيراد من Excel. كل ملف شخصي يأخذ حساب دخول (بريد أو موبايل)، وفي أول دخول يختار الشخص كلمة سره.
3. **حدد نطاق كل خادم**: أنشئ *تكليف خادم* (دور + فصل/خدمة/كنيسة...). وما يستطيعه كل دور جدول في **إعدادات مدارس الأحد**.
4. **الروتين الأسبوعي** من الموبايل أو الويب: افتح «فصلي»، سجّل الحضور، أعط النقاط، دوّن المتابعة والافتقاد، وانشر الإعلانات.
5. يدخل المخدوم صفحته ليرى نقاطه وإنجازاته والإعلانات.

الترخيص: MIT. المساهمات مرحب بها.

</div>
