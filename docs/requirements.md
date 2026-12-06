# Sunday School module — requirements digest

Source: "Frappe Student Overview.pdf" (ChatGPT requirements conversation, Rounds 1–15; Round 16 unanswered),
plus decisions made with Claude on 2026-10-21. Later decisions override earlier ones — overrides are marked **[OVERRIDE]**.

## 0. Core decisions

- Build a **new custom Frappe app** (`coptic_sunday_school`) directly on Frappe Framework. **No Frappe Education, no ERPNext** (Education depends on ERPNext; we'd only hide half of it). Do not fork. One app, multiple modules.
- Reuse Frappe's built-in **User / Role**; never build a separate login system. Org assignments + scope rules sit on top.
- Users never see stock Frappe Desk ("I don't like frappe plain interface") — fully custom web pages + Flutter. Product must feel 100% like ours.
- Multi-church from day one (start with one church, expand later). Every record tied to its org scope.
- All permissions enforced **server-side** (APIs + permission hooks), never by hiding buttons.
- Everything configurable without code changes; every permission change audited.
- Hosting **[2026-10-21]**: Ubuntu PC at home → KVM VM → hardened Docker (frappe_docker). Free services first (DuckDNS), upgrade later. Domain: `sundaysc.duckdns.org` (must be served over HTTPS).
- Flutter **[2026-10-21]**: becomes a section of the existing Coptic Data app. Approach decided per App Store safety (see plan).
- Offline **[OVERRIDE 2026-10-21]**: only important data offline — **students' data and contact information** (read cache). Replaces Round 12 "full offline" and Round 14 sync/conflict rules for now.

## 1. Hierarchy (Arabic explanation + Rounds 1–2)

Diocese/Bishopric → Governorate → Church → Service (خدمة: Primary/ابتدائي, Preparatory/إعدادي, …) → Grade (ordered, e.g. سنة أولى…رابعة) → Class (multiple classes per grade) → Servants (خدام) & Students (مخدومين).

- Each church is isolated: a priest/user of Church of the Angel (كنيسة الملاك) sees only that church, not St. Paul (الأنبا بولس).
- Inside a church, a Preparatory servant cannot see Primary's servants/students, and vice versa.
- A Grade-1 servant cannot see Grade-2 class data.
- A bishop over a governorate sees and controls every church under it.
- Each church manages its own services. Grades ordered within a service. Multiple classes per grade.
- Who manages a church: whatever user is assigned — roles are fully configurable; questions were about structure only.
- Service management: service supervisor + class servants.
- Servant can be assigned to **multiple classes, even in other churches**; sees **only** assigned classes in each church (unless another role grants broader scope).
- Multiple leadership roles with distinct permissions; one person may hold several.

## 2. Roles (default; all configurable)

System Administrator · Bishop/Governorate (or Diocese) Supervisor · Church Admin/Priest · Service Supervisor · Class Supervisor · Class Servant · Student. **No guardian accounts** (guardians = contact info only).

## 3. People, profiles, accounts (Rounds 3, 8)

- One person = one profile across all churches. Church/class membership tracked separately (enrollments/assignments).
- One login can hold both student and servant roles, with separate profiles as needed.
- Every student has an individual account. Student sees simple things: their year/grade, points, absences, birthday (+ screens in §10).
- Leaving: mark inactive, preserve all records; authorized users can also permanently delete (with safeguards + audit).
- Guardian details optional.
- **Student fields** (from Excel): Title, Name, Gender, Mobile, E-mail, Church Membership ID, Date of Birth, Grade/Academic Year, Address, Area, City, State, Country, Father Name/Mobile/E-mail, Mother Name/Mobile/E-mail, Parent Name/Mobile/E-mail, شماس (Deacon), تاريخ الزواج (Marriage date), أب الاعتراف (Confession father), ملاحظات (Notes), خدمات أخرى (Other services), كنائس أخرى (Other churches), الزوج أو الزوجة (Spouse), خادم الافتقاد (Follow-up servant), مدرسة/كلية (School/College), إخوة وأخوات (Siblings), هوايات (Hobbies), Facebook, QR Code, Student Image.
  - Grade/Academic Year, other churches, other services, follow-up servant, siblings = **relationships**, not free text.
  - Keep Arabic labels; UI bilingual.
- **Servant fields**: Title, Name, Gender, Mobile, E-mail, Church Membership ID, Date of Birth, Grade/Academic Year, Address, Area, City, State, Country.
- Account creation (defaults, changeable any time): servants by Service Supervisor or above; students by Class Servant or above. Registration configurable.
- Login: mobile+password, email+password, username+password.
- Password recovery: configurable; currently **verified email only**.
- Security: change password, logout, admin deactivate, force password reset, **2FA**, view & revoke active sessions. Device management permissions configurable.

## 4. Enrollment, promotion, transfer (Rounds 2, 7)

- **One class per service**; a student may be in multiple services and churches.
- Promotion: bulk yearly + manual.
- Transfers: preserve history, end old enrollment / create new, keep a transfer record; transfer workflow configurable; approval configurable.
- **Decision 2026-10-22 (supersedes the two lines above):** no transfer / promotion documents — it's Sunday School, not a school. The class is a field on the student profile; an authorized admin changes it (capability `change_student_class`, Service Supervisor by default, needed over both the old and new class). Yearly promotion = bulk Edit → Class from the student list. Enrollments stay as the automatic, read-only history behind it.
- Duplicate detection on registration → suggest existing profile to link.
- History visible to authorized users: previous classes, attendance, points, previous churches & services, previous servants & supervisors.

## 5. Meetings & attendance (Round 4)

- Each **service defines its own meeting days**; can be multiple times per week. Meetings recorded **per class**.
- Statuses for students AND servants: Present, Absent, Excused, Late.
- Separate Student Attendance and Servant Attendance (servant attendance per class meeting). Never mix the two.
- Any authorized servant records attendance for their assigned classes.
- Servants can edit within a configurable time window **without** approval; after it, correction needs approval.
- Absence reason optional.

## 6. Points (Round 5)

- Point categories custom per service. Who awards/deducts: configurable. Deductions allowed.
- Servant just enters a number (+/−); reason not required.
- Attendance points rules per class (e.g. per meeting, or bonus for 4 consecutive attendances).
- Admin sets a **weekly points limit per class**.
- Individual, group/class awards, and competitions.
- Immediate effect, no approval. Redemption/rewards: later.
- Balance computed from a transaction ledger. Auto-record who/when/how many/previous & new totals. Nothing disappears silently.
- **Everything in the app is tracked (audit).**
- Individual points and class competition scores are separate concepts.

## 7. Announcements & notifications (Round 6)

- Each announcement has its own scope: Diocese, Governorate, Church, Service, or Class. Publishing permission configurable. Read-only (no replies).
- Notification events: meeting reminders, attendance/absence, points added/deducted, announcements, birthdays, competitions/events, transfer/promotion (+ Round 10 reminders).
- Channels: in-app + push.

## 8. Dashboards & reports (Round 9)

- Dashboards configurable per level. Metrics: student counts, servant counts, attendance stats, points stats, class/service comparisons, birthday calendar, inactive students/servants, pending approvals.
- **Most important**: progress of افتقاد الأولاد (student follow-up) — supervisors check whether lower-level servants did it.
- Class servant dashboard: shows if it's **their turn to lead the lesson** (set by class supervisor); shows their kids' contacts; **WhatsApp icon** opens WhatsApp chat with the number; on return to the app, prompt to **enter a review** for that kid.
- Reports: student list/profiles, attendance, points/transactions, inactive, transfer/promotion history, class rankings/competitions, birthday lists, servant attendance, audit log, account & permission changes.
- Filters: date range, Diocese/Governorate/Church, service, grade, class, student/servant, attendance status, point category.
- Export: Excel, PDF, CSV, printable. Scheduled (automatic) reports: yes. Rankings visibility configurable.

## 9. Follow-up & lesson leadership (Round 10)

- Follow-up assignment configurable. Frequency weekly by default, configurable by class supervisor.
- Review fields: review notes, student's response/condition. Complete when review submitted.
- Supervisors monitor: completed/pending, students not checked, overdue, history per student, completion per servant.
- Lesson leader: class supervisor assigns manually per meeting **or** system auto-generates a schedule; only supervisor (or above) changes it.
- Reminders: follow-up, overdue → supervisors, lesson-lead, notify replacement when leader changes.
- Follow-up notes are sensitive — never visible in student app.

## 10. Competitions (Round 11) — no general activities/events module now

- Competitions between classes **of the same service** (e.g. follow-up progress, configurable metrics). Servant dashboard shows class comparisons. Student dashboard shows **other classes' points**. Permissions/participants configurable; manual registration.

## 11. App experience (Round 12)

- Students: Home, My points & history, My attendance, Class rankings, My profile, My class & servant info, Announcements/notifications. (Students can see total, history, reason/date, in-class rank, cross-class rank, badges.)
- Servants: Home, My class students, Attendance, Points management, Student follow-up, Lesson leader schedule, Class competitions, Announcements/notifications, Reports, My profile.
- Bottom navigation. Arabic + English with switch (RTL). Profile editing: all fields, but backend protects class/roles etc.

## 12. Administration (Round 13)

- Admin in both web and Flutter, by permission. Manage Dioceses, Governorates, Churches, Services, Grades/Classes, Servant assignments, Student enrollments.
- Configurable w/o code: roles & permissions, meeting schedules, attendance rules, point categories & weekly limits, follow-up rules, lesson leader schedules, competition rules, notification settings, student profile fields, approval workflows, languages/translations.
- Excel/CSV import: students, servants, class assignments, attendance history, points history.
- Deletion: authorized users only, safeguards. Audit: **all** actions; audit log immutable even to users who can delete business records.
- Initial setup: guided wizard.

## 13. Data protection (Round 14)

- Daily automatic backups; restore by admin only. Retain history indefinitely.
- Role-based access to contacts; audit access to sensitive student records; encrypted transport + storage; limit students' view of others' personal info; restrict exports of contact details; configurable visibility of sensitive fields.
- (Round 14 sync: auto, latest-wins, downloaded data offline — superseded for now by offline override in §0.)

## 14. Import (Round 15)

Preview + validate before confirm · suggest duplicate links with human confirmation · import valid rows, report failed rows · admin chooses update-vs-create per import · import all history · source = existing Excel/CSV. Log who/when/rows ok/failed/changes.

## 15. Open (Round 16, unanswered)

Scale (users), peak concurrency, access model, environments (dev/staging/prod), push on iOS+Android timing.

## Round 16 (2026-11-10): shared e-mail / mobile, merged profiles, profile switcher

- Logins are by e-mail or mobile. Siblings often share a parent's contact.
- **Student vs student** (creating a student whose e-mail/mobile is already a student's): ask the person adding him to
  either change the duplicated contact or **merge**. A servant who can't see the other student sees minimal info only
  (first name + class/church) and may still merge. Merge = one login with several student profiles; the login's
  password stays as it was, and the merged student is told his profile was merged into the other login.
- **Student vs servant** (same contact as a servant): ask whether to merge the student profile into the servant's
  login. If yes, the login has a servant profile plus the student profile(s).
- **Servant vs servant**: never allowed; duplicate e-mail/mobile is refused.
- **Bulk Data Import**: rows whose contact already exists are reported and skipped (no auto-merge).
- **Switcher**: a login with more than one profile is asked "which profile?" at every sign-in and every app launch.
  Picking a servant opens the servant interface; picking a student opens that student's page (the whole app follows
  the picked profile). A dock at the top shows the selected profile (servant, student 1, student 2…) and switches it.
- Arrival time (same day): attendance records the time automatically when a student is marked present.
