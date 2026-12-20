# The Emery — Demo Accounts & Test Data

Run the app with `py app.py`, then use the logins below.

To (re)seed the sample data at any time:

```
py seed_demo.py
```

The script is safe to run more than once — it skips records that already exist.

---

## Staff logins — `/staff/login`

| Role | Email | Password |
|---|---|---|
| System Admin | `admin@theemeryschool.com` | `SystemAdmin2026!` |
| Human Resources | `hr@theemeryschool.com` | `HR2026!` |
| Registry | `registry@theemeryschool.com` | `Registry2026!` |
| School Registry | `schoolregistry@theemeryschool.com` | `SchoolRegistry2026!` |
| School Teacher | `schoolteacher@theemeryschool.com` | `SchoolTeacher2026!` |
| Committee (Admissions) | `committee@theemeryschool.com` | `Committee2026!` |
| Lecturer | `lecturer@theemeryschool.com` | `Lecturer2026!` |
| Finance | `finance@theemeryschool.com` | `Finance2026!` |

What each role can do:

- **System Admin** — full central administration: user accounts & roles (`/system-admin/users`), institution settings (including the **admissions release date** — offers stay hidden from applicants until that day), staff & HR directory, system health, institutional reports.
- **Human Resources** — staff directory and profiles at `/system-admin/hr` (names, employee IDs, rank, department, designation, qualifications, documents).
- **Registry** — review applications, arrange required interviews, upload documents, register accepted students, manage enrolments, course-registration approvals, marks, resits, deferred exams, transcript requests, academic calendar/terms, printed class sign-in sheets, school enquiries, contact messages, lecturer assignments, timetable. Also manages **departments & programmes** at `/staff/college-academics/registry/programmes` — all six current courses sit under *Computing & Information Technology*; Registry can add new departments (Business, Nursing…), programmes and modules there without code changes.
- **School Registry** — school portal admin at `/school-portal/` (classes, pupils, teachers, fees, reports, timetable).
- **School Teacher** — school portal at `/school-portal/` limited to assigned classes: register, assessments/marks, lesson plans, assignments, own profile.
- **Committee** — make final decisions (offer / decline) after Registry review and any required interview are complete.
- **Lecturer** — view assigned modules, post materials/assignments/quizzes, mark submissions, timetable.
- **Finance** — fee ledger per student (charges, payments with channel + receipt number, waivers) at `/staff/fees`. Also manages the **programme fee structure** (`/staff/fees/structure` — per-programme semester amounts) and **bulk semester billing** (`/staff/fees/bill` — charges all active students in a programme for a term, skipping anyone already billed). Overpayments carry forward as credit and reduce the next semester's bill automatically. Defaulters list at `/staff/fees?owing=1`.

Every staff account also has **My Profile** (`/staff/profile`, sidebar link) — a read-only view of their HR record (name, employee ID, rank, department, qualifications). School teachers edit their own profile at `/school-portal/teacher-profile`.

### Staff directory

`/staff/directory` (sidebar: **Staff Directory**) is a hub with two pages: **Teaching staff** (`/staff/directory/teaching` — college lecturers + school teachers, with rank, department, designation and assignment counts/module codes) and **Non-teaching staff** (`/staff/directory/non-teaching` — registry, committee, finance, admin, HR).

Registry and System Admin also get an **Add a staff account** form on that page — it creates the login *and* the HR profile (or school-teacher profile) in one step, so adding a lecturer is a single screen. Assign courses afterwards at `/lms/staff/teaching` (lecturers) or `/school-portal/classes` (school teachers).

`/staff/` is now a **role-aware dashboard** (like UG's MISweb):

- Registry/Committee — pending applications, offers awaiting answer, new enquiries, messages, student count + latest applications & enquiries
- Lecturer — modules taught, unmarked submissions, student count
- Finance — student count, fee ledger entries

All staff pages now use a **sidebar layout** (like the student portal): profile card with role, role-filtered nav, active-page highlight.

The applications list moved to `/staff/applications`.

Registry also manages **transcript requests** at `/staff/transcripts` — students request from My Profile, registry marks issued. A pending transcript request is seeded for the demo student.

### Staff profiles & HR

Every demo staff account has a seeded HR profile (except the school teacher, who has a school profile): names like *Dr. Ama Serwaa* (Senior Lecturer, Computing), *Prof. Nana Akua Frimpong* (Admissions Committee chair), *Efua Owusu* (Registrar) etc., with employee IDs `EC-HR-0001`–`0007`, ranks, departments, designations and qualifications.

- **HR / System Admin** → `/system-admin/hr` directory → **Manage profile** to edit any field or upload documents (contracts, CVs, certificates)
- **Any staff member** → **My Profile** in the sidebar shows their own record read-only
- Names now appear across the app: lecturer assignment register, staff account lists, sidebar identity

### Academic year, terms & course registration

Seeded: academic year **2026/2027** (current) with **Semester 1** (registration OPEN) and **Semester 2** (closed).

- Student enrolments are linked to Semester 1; lecturer assignments are scoped to the current year
- **Pending items waiting for Registry**: 2 semester-2 course-registration requests (approve at `/staff/college-academics/registry/registrations`), 1 resit request and exam registry at `/staff/college-academics/registry/examinations`, 1 transcript request (`/staff/transcripts`), 1 support request (`/staff/support`)
- Registry can open Semester 2 registration at `/staff/college-academics/registry/calendar` (toggle on the term) — then the student can submit more requests from `/staff/college-academics/student/course-registration`
- Fee prerequisite is enforced: students with an uncleared semester balance can't submit registrations

---

## Applicant accounts — `/applicant/login`

All passwords: `Applicant2026!`

| Email | Programme | Status | What to check |
|---|---|---|---|
| `yaw.boateng@example.com` | DAM | submitted | Fresh dashboard, empty progress steps |
| `ama.serwaa@example.com` | FSD | under_review | Registry review in progress, interview pending, registry notice |
| `kwame.appiah@example.com` | WDD | offered | Accept / decline buttons on dashboard |
| `efua.mensah@example.com` | WDD | accepted | Was converted into the student account below |
| `abena.osei@example.com` | CDF | declined | Decision date shown on progress timeline |
| `kofi.asante@example.com` | CNI | under_review | Mature route (age 21+) — interview required |

Pipeline order to try as staff:

1. Registry logs in → reviews the application and records an interview where required (FSD/CNI/mature)
2. Committee logs in → records offer or decline
3. Applicant logs in → sees updated status, accepts offer
4. Registry → `/staff/register/<app_id>` creates the student account

---

## Student portal — `/portal/login`

| Field | Value |
|---|---|
| Index number | `EC270001` |
| Email | `efua.mensah@example.com` |
| Password | `Student2026!` |

Student: **Efua Mensah**, WDD, intake 2027.

The portal has a sidebar layout (photo, index number, programme) with pages:

- **Dashboard** — welcome banner, CGPA/credits/fee-status cards, quick links, registration CTA, announcements, competencies
- **My Courses** — course cards with materials/assignment/quiz counts
- **My Results** — printable official statement of results (CGPA, classification)
- **Fees & Registration** — full fee ledger per semester + registration status
- **Notices** — unified feed of college-wide + course announcements
- **My Profile** — editable phone/address, official transcript requests
- **Module pages** (click a module) — course materials, lecturer announcements, assignments with file submission, and **quizzes**

**Quizzes**: lecturers create MCQ quizzes on their module page (`/staff/module/<id>`) with an open/close window. Students see them only on modules they're enrolled in, get **one attempt**, are auto-graded instantly, and can review answers afterwards. Lecturer results page: `/staff/quiz/<id>`.

A sample quiz "Week 3 Check: HTML & CSS" is seeded on **WDD 101** (open now, closes in ~7 days) — log in as `EC270001` and open the WDD 101 module to try it.

- 5 semester-1 enrolments with marks/letter grades; class sign-in sheets are printed for manual signatures
- Fees: GHS 3,500 semester-1 tuition charge, GHS 2,000 payment recorded (GHS 1,500 balance)
- College-wide announcement post from the lecturer

The applicant portal (`/applicant/`) uses the same sidebar layout: profile card with application reference, nav to My application / New application / Sign out.

---

## Public pages with sample content

- `/academic-calendar` — term dates, registration windows, exams, results (2027/28 indicative calendar)

- `/school/` — school homepage (enrolment form, clubs, contact)
- `/school/enrol` — enrolment form with optional document upload (birth cert, reports); confirmation email sent with the `SCH-` reference
- `/school/status` — parent enrolment-status lookup (use a `SCH-DEMO` reference); shows class placement once staff set it
- Staff `/staff/enquiries` — status workflow (new → contacted → enrolled/closed), class placement field, document downloads
- `/contact` — general contact form (messages appear at `/staff/messages`)

Seeded school enquiries: `SCH-DEMO01` (Adwoa Frimpong, new), `SCH-DEMO02` (Kojo Mensah, contacted), `SCH-DEMO03` (Abena Oduro, enrolled).

Seeded contact messages: fee-schedule question, partnership enquiry, class-times question.

### Parent portal demo

| Field | Value |
|---|---|
| Portal | `/school-portal/parent/login` |
| Email | `efua.frimpong@example.com` |
| Password | `Parent2026!` |

The demo parent is linked to pupil `SCH-2026-0001` (Adwoa Frimpong) and can view class placement, fee invoice/payment history, timetable entries, announcements, marks and the contact form.

### School teacher portal demo

| Field | Value |
|---|---|
| Portal | `/school-portal/` (same login page as school registry) |
| Email | `schoolteacher@theemeryschool.com` |
| Password | `SchoolTeacher2026!` |

The demo teacher **Efia Danquah** (profile: rank, department, BEd Primary Education) is assigned to **Primary 4 A** for Mathematics 2026/2027. She can view the class register, enter assessment marks, manage lesson plans, publish assignments and edit her own profile. School Registry manages teachers at `/school-portal/teachers`.

Seeded for her: 1 class assignment, 1 lesson plan (week of 7 Sep 2026), 1 published assignment ("Fractions in daily life", due 18 Sep 2026).

---

## Curriculum data

- 3 programmes seeded: **WDD** Web Design & Development, **FSD** Full-Stack Software Development, **CNI** Computer Networking & IT Support
- ~30 modules across 2 semesters + shared ECC professional modules
- Competencies per programme for sign-off
- Lecturer `lecturer@theemeryschool.com` is assigned to the WDD semester-1 modules

---

## Notes

- Email: configure `SMTP_HOST`, `SMTP_PORT` (587 STARTTLS or 465 SSL), `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` in `.env` — codes and status emails then send for real (branded HTML + plain text). Without `SMTP_HOST`, codes print to the console (dev mode). Demo accounts are pre-verified.
- Uploads go to `instance/uploads/`.
- Database: `instance/emery.db` (SQLite).
