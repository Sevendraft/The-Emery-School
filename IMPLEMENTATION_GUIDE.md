# Emery College implementation and deployment guide

## What this update adds

This update builds on the existing Flask/Jinja/SQLAlchemy application and retains its existing admissions, applicant, student, staff, finance, learning and school workflows.

### Public institutional experience
- New searchable programme directory at `/programmes`, with text and intake-phase filters.
- Public institutional content detail pages at `/content/<slug>`.
- CMS-managed news feeds on the homepage and newsroom.
- CMS-managed research/publication items, library resources, careers, events, faculties and departments.
- Event listing and public event registration.
- Alumni registration.
- Career vacancy applications with CV upload.
- Newsletter subscription with explicit consent.
- Public resource downloads and featured content images.
- CMS content is indexed by the website search and included in the XML sitemap.

### Staff CMS
Registry and committee staff can open **Staff Portal → Website CMS** or visit `/institutional/admin`.
- Create, edit, publish, unpublish and delete institutional content.
- Manage news, pages, events, research, resources, careers, faculties and departments.
- Upload supported images and documents.
- Review newsletter subscribers, alumni registrations, career applications, event registrations and download submitted CVs.

### Student services
- Student support request submission and status tracking.
- Registry staff can review, respond to and update student support requests.

## New database tables

Created automatically by `db.create_all()` on application startup:
- `institutional_content`
- `newsletter_subscriber`
- `alumni_registration`
- `career_application`
- `event_registration`
- `student_support_request`

Existing database tables are not dropped or rewritten. Back up the production SQLite database before deploying.

## Deployment

1. Back up the production database and `instance/uploads` directory.
2. Preserve your current `.env` file and production secrets. The archive intentionally does not contain `.env`.
3. Upload and extract the project files, replacing the application code but preserving production user uploads and configuration.
4. Install the existing requirements in the application's virtual environment.
5. Ensure the Passenger/Flask process can write to `instance/` and `instance/uploads/`.
6. Restart the application. SQLAlchemy creates the new tables on startup.
7. Sign in with a Registry or Committee staff account and open `/institutional/admin`.
8. Add only verified institutional content before publishing.

## Post-deployment configuration checklist

Nothing operational is pre-configured by the application. After deploying, an administrator must set up the following manually — none of it is seeded automatically:

1. **Environment** — set `SECRET_KEY`, `DATABASE_URL` (if not SQLite), `INTAKE_YEAR` fallback, SMTP credentials for email verification/password resets, and `COOKIE_SECURE=1` behind HTTPS.
2. **First admin account** — `flask --app app:create_app create-staff admin@<domain> system_admin` (minimum 12-character password).
3. **Curriculum** — `flask --app app:create_app seed-curriculum` loads programmes, courses and competencies from `seed.py`; departments can then be managed in the UI.
4. **Staff accounts** — System Admin creates accounts under Users & Permissions or the Staff Directory (Registry, HR, Finance, Lecturers, School staff), then HR completes profiles.
5. **Academic calendar** — Registry creates the academic year and Semester 1/2 terms (dates, exam windows, registration flag) under Academic Operations.
6. **Programme fees** — Finance sets per-programme semester fee amounts, then runs bulk semester billing.
7. **Admissions windows** — System Admin opens each intake under Admissions Intakes (all programmes or per programme, with open/close dates). Until the first window is created, applications accept the `INTAKE_YEAR` fallback; once windows exist, only open windows accept applications.
8. **Admissions release date** — System Admin sets the offer release day in Institution Settings; applicant decisions stay hidden until then.
9. **Timetable** — Registry publishes teaching timetable slots per course/semester/intake.
10. **Content** — CMS pages, announcements, course materials and school data are all entered through the staff portals.

`seed_demo.py` is a development/testing script only — never run it against production; it creates fictional students, staff, applications and fee records.

## Important configuration and integration notes

- The existing project uses SQLite by default. Existing database records are preserved; new CMS tables are created automatically.
- Newsletter signups are stored with consent. No mailing provider or outbound newsletter delivery has been connected.
- Career applications and event registrations are stored for staff review. No external recruitment or event-ticketing service is connected.
- Library resources are downloadable documents managed through the CMS. This is not a third-party library catalogue or journal database.
- Programme information remains based on the existing `programmes.py` curriculum source; the CMS manages faculties/departments and related editorial content, not the academic curriculum data model.
- Accreditation, leadership, partnerships, statistics, institutional policies and other official claims must be supplied and verified by the institution before publication.
- Student support requests are routed to Registry staff in this implementation; there is no external ticketing/SLA integration.
- Uploaded content files are stored under the private `instance/uploads/institutional` directory. Public downloads are served only for published resource records; CV files require staff authentication.

## Validation performed

- All Python source files passed Python bytecode compilation.
- The project dependencies (Flask, Flask-SQLAlchemy, Flask-WTF and WTForms) were not installed in the execution environment, so the Flask test suite and live route/database integration tests could not be executed here.
- Run `pytest` in the application's virtual environment before production deployment.


## Unified Emery School and College website update

The public homepage now introduces The Emery as an education group, with prominent sections for The Emery School International (preschool and primary) and The Emery College (professional computing and technology education). The school is given prominent homepage placement and dedicated navigation. A dedicated Founder profile is available at `/about/founder`, using the founder portrait already present in the project assets. The original School page and its enrolment flow remain available at `/school/` and `/school/enrol`.

The existing project image assets have been reused as temporary/sample photography for the homepage and school/college sections. Replace these with current, approved photographs of the campus, preschool learners, primary classes, teachers, school activities and college learning before the public launch. The `founder.jpg` portrait already bundled in the project is retained. The publicly indexed content from the existing `theemeryschool.com` site was used to align the founder profile, age ranges, school offering, contact details and school identity.


## Additional portal functionality in this release

- Applicant accounts now include a switcher for all applications associated with the signed-in verified email address. The switcher only exposes records belonging to that account.
- Student portal includes a weekly timetable view. The Registry can publish/remove sessions by module, day, time, venue, semester and optional intake year.
- Registry staff can create staff accounts, assign roles (Registry, Admissions Committee, Lecturer, Finance), deactivate accounts and reset passwords. Passwords are hashed and minimum length is enforced.
- Finance staff can review aggregate charges, payments and waivers by semester. Student fee ledger and clearance logic remain in place.
- Timetable data is stored in `schedule_slot`; it is created by the existing startup `db.create_all()` call.

## Items that still require institutional or third-party configuration

The software does not create institutional policies or payment-provider credentials. Online payment collection (e.g. Paystack), SMS delivery, accounting-system integration, official identity verification, and external LMS integrations require the institution's provider accounts and configuration. The Finance portal currently records payments entered by authorised staff; it does not itself collect card or mobile-money payments. Timetable slots, course content, fees, staff accounts, and student records must be populated by authorised staff. A formal acceptance test with the College's actual academic regulations, fee schedule, and approved curriculum is required before production use.


### First Registry account and new portal setup

If no Registry account exists yet, create the first one from the project directory using the Flask CLI:

`flask --app app:create_app create-staff registry@example.com registry`

The command prompts for a password (minimum 12 characters). After signing in as Registry, use **Staff Accounts** to add the remaining staff accounts and assign their roles. Do not share passwords over email or commit them to source control.


## Phase 1 — The Emery School International management portal

A school operations module has been added under `/school-portal`. It is separate from the College student portal and is intended for Registry and Committee staff. The school homepage and public enrolment enquiry workflow remain available.

### Staff operations
- Create school classes and identify the school level (Pre-School or Primary) and academic year.
- Create pupil records with admission number, date of birth, class placement and parent/guardian contact details.
- Create class assessments and enter individual pupil marks and comments.
- Produce printable pupil academic summaries with subject totals and percentages. Registry must approve a term/year report before it is released to parents; the software does not invent letter-grade bands.
- Create fee invoices in Ghana cedis, track amounts paid and outstanding balances, and enter manual payment records.
- Assign teachers to classes and record class movements/promotions with a dated history.
- Publish class timetables and announcements.
- Review messages from parents and send replies into the parent portal.
- When a Registry user changes a school enrolment enquiry to `enrolled`, the application creates an active pupil record (if one does not already exist for that child/guardian email). A matching class name is used for placement when supplied.

### Parent portal
- Parents register using the email address already recorded against their child's pupil record.
- A six-digit email verification code is required before the parent account can be used. Codes expire after 15 minutes.
- Parents can view linked children, class placement, fee invoices and balances, recorded marks, class timetables and school announcements.
- Parents can message the school office and view the message history/replies. Parent report-card access checks both the parent-to-pupil relationship and Registry release approval on the server.

### School portal routes
- Staff dashboard: `/school-portal/`
- Classes: `/school-portal/classes`
- Pupil records: `/school-portal/pupils`
- Assessments: `/school-portal/assessments`
- Fees: `/school-portal/fees`
- Timetable: `/school-portal/timetable`
- Announcements: `/school-portal/announcements`
- Parent communication inbox: `/school-portal/messages`
- Parent sign-in: `/school-portal/parent/login`
- Parent registration: `/school-portal/parent/register`

### Important remaining school-system work
This is the first operational school-management phase, not a claim that every school process is finished. The next school iteration should add controlled pupil editing and transfer records, academic-year rollover tools, dedicated teacher accounts and class-scoped teacher access, configurable term calendars and grading policies, signed report-card PDFs, downloadable fee receipts, parent password reset, stronger audit history, and full end-to-end testing with the school's actual procedures. Online payments are not enabled; fee payments are manually recorded. Email verification requires working SMTP settings in `.env`. The parent portal does not send SMS or push notifications.

### Database and deployment notes
The new school tables are created by the existing startup `db.create_all()` call. The startup compatibility routine adds the parent verification columns if an earlier `school_parent` table exists. Back up the live database and uploads before deploying. Do not replace the production database with the development `instance/emery.db` included in a source archive. Configure SMTP before inviting parents to register.

### Validation status for this phase
Python source compilation and Jinja template parsing passed. Full Flask route, authentication, database migration and browser tests could not be run in this execution environment because Flask and its extensions are not installed and package download access is unavailable. Run the existing test suite plus the new school portal workflows in the target virtual environment before production use.


## Attendance workflow decision (December 2026)
The Emery School International portal does not include electronic daily attendance marking. The College also does not mark attendance electronically. Authorised Registry staff and lecturers can generate a printable class sign-in sheet at `/staff/modules/<module_id>/attendance-sheet`; students sign the paper register and the institution retains it physically. No electronic attendance percentage is used as an assessment eligibility gate.

The School portal includes teacher-to-class responsibility assignments, class movement history, Registry report-release approval, and an academic-year register. Registry can create planned/current/closed years, set the current year, and prepare class groups from a previous year while carrying forward class-teacher assignments. Because the legacy class table has globally unique class names, prepared class groups include the target year in their label. Pupil promotion is deliberately not automatic: Registry must review each learner and place them in the correct class, particularly when moving from Preschool to Primary. Parents only see reports after Registry has approved the relevant term and academic year.

## School operations follow-up release (December 2026)

This release extends the School International portal with separate school-teacher access and additional pupil lifecycle controls:

- Registry can create dedicated `school_teacher` staff accounts from School Portal → Teachers, maintain a teacher profile (name, phone, designation and qualifications), then assign them to classes from Class Management.
- School teachers can view only their assigned classes, pupils, assessments, marks, timetable entries and reports for pupils in those classes. They cannot access school fees, parent messages, Registry approvals, pupil editing, class moves or teacher account administration.
- Registry can edit pupil biographical/guardian details, mark a pupil withdrawn, reactivate a pupil, and view recorded class/status history.
- Class moves are checked to prevent accidental movement between Preschool and Primary. Teacher assignments prevent duplicate responsibility records and keep one current class-teacher assignment per class/year.
- Parent accounts have email-code password recovery. SMTP must be configured for the one-time code to be delivered.
- Parent reports remain hidden until Registry approves the report for the selected term and academic year.

### Attendance policy

There is no electronic attendance-marking workflow in the Preschool/Primary School portal or the College student portal. The College has a printable class sign-in sheet for students to sign physically. The School portal does not collect attendance marks or generate school attendance registers.

### Important operational notes

- New `school_parent.reset_hash` and `school_parent.reset_expires` columns are added by the application's existing `ensure_columns()` startup helper. Back up the database before deploying and verify the schema update in staging.
- The existing class model has a globally unique class-name field. For a new academic year, Registry should use distinct class labels (for example, include the year in the class name) until a dedicated academic-year/class offering migration is completed. This release does not perform an automatic whole-school year rollover.
- School teacher accounts use the existing staff login and password policy. Registry should issue temporary credentials securely and replace them with each teacher's chosen password through the staff account management workflow.
- SMTP delivery, live database operations, and role enforcement still require staging tests with separate Registry, teacher and parent accounts before production deployment.

## College academic management increment (December 2026)

The College academic administration area is available to Registry (full management), Committee (review decisions) and Lecturers (read-only academic calendar) at `/staff/college-academics/`.

Implemented in this increment:
- Academic-year records with current/closed state; closing a year preserves the underlying academic records.
- Semester 1 and Semester 2 setup with date ranges, optional examination windows and a registration-open flag.
- Registry-managed examination schedule with module, date, time, type and venue; students see examinations for their registered modules in `/portal/examinations`.
- Student resit requests for approved failed modules, with Registry/Committee approval or decline. Approval creates a new enrolment attempt; the previous attempt remains in the record.
- Manual academic-standing decisions (good standing, warning, probation, repeat level, suspension, graduation review) with a staff note and decision history.
- A preliminary graduation review page showing approved passed credits and programme competency sign-offs.

Important academic-policy boundaries:
- Graduation and progression thresholds must be entered as approved programme-specific regulations. The application must not assume a universal credit threshold or classification rule.
- GPA/repeat-attempt calculation rules have not been changed. The institution must approve whether earlier failed attempts are included, replaced or otherwise treated under its regulations before implementing final repeat calculations.
- The registration-open flag is maintained as an academic calendar control; it does not yet replace the existing student self-registration workflow with a full Registry approval queue. That is a separate next step.
- Examination timetables do not yet automatically detect student-level clashes across multiple modules; Registry should review clashes before publishing.
- No electronic attendance capture has been introduced. College attendance remains a printable manual sign-in sheet.

Deployment note: the new academic-year, term, examination, resit and standing tables are created by the application's existing `db.create_all()` startup. Back up the production database before deploying and verify schema creation on a staging copy first. Existing databases and uploads must not be overwritten.


## College course registration approval

Students now submit module selections against an open academic term from `/staff/college-academics/student/course-registration` (the student-facing route is linked from the dashboard). Requests are stored by student, module and term and remain pending until Registry or Committee approves or declines them. Approval creates the active enrolment record; declined requests can be resubmitted. The previous direct semester-registration endpoint now redirects to the controlled workflow. Registration still checks fee clearance and the existing Semester 2 progression rule.


## College academic management – examination controls update

The College academic administration now includes: 
- Venue-overlap checks when Registry schedules an examination.
- Student-level clash checks using approved course registrations for the exact academic term.
- Student applications for deferred examinations, with Registry/Committee approval or decline and a review note.
- A Registry/Committee CSV export for course-registration requests, decisions and review notes, filterable by semester.
- Student examination timetables now show only examinations for modules approved in the corresponding term, rather than matching a module across every year.

Deferred-examination approval records the decision only; it does not automatically create a new examination sitting. Registry must schedule and communicate the approved sitting separately. Academic progression and graduation decisions remain subject to institution-approved regulations and manual approval; do not rely on an unapproved automated threshold.


## Institutional systems completion update — December 2026

This release strengthens the College academic records, term-based finance, graduation review, and School payment workflows.

### College academic records and registration
- New course enrolments created through approved term-specific course registrations retain the exact academic term. Legacy enrolments remain valid with a blank term reference and are visibly treated as historical records.
- CGPA and earned credits now use only the latest approved attempt for each module. Earlier attempts remain visible in the student's academic history and are not double-counted. The institution should confirm this repeat-attempt rule against its formally approved regulations before operational use.
- Programme academic rules are configurable. Graduation credits, minimum CGPA, maximum term credits and Semester 2 progression thresholds remain unset until Registry enters formally approved values and provides a regulation reference.
- Module prerequisites can be configured by Registry. Circular prerequisite dependencies are rejected, and student registration checks the latest approved attempt for each prerequisite.
- Students can withdraw pending or approved course registrations during the open add/drop period if no mark has been recorded or approved. Formal withdrawals after assessment require Registry intervention.
- Approved course registrations can be printed as term-specific registration slips.
- Resit requests can optionally be linked to a specific academic term.
- Examination result and course registration CSV exports are available to Registry and Committee.
- Academic year and term creation validates date ranges and prevents overlapping academic periods.
- Lecture timetable creation checks venue and cohort time clashes.

### Graduation and governance
- Graduation review no longer uses a hardcoded 120-credit threshold. It uses the active programme rule, where configured, and shows when requirements are not configured.
- Graduation clearance records include academic, finance, document and competency checks, decision notes and the reviewing staff member. Recommendation and Board-approved statuses require all four clearance checks. Board approval also requires an active programme rule and the configured credit threshold. This workflow records decisions; it does not automatically confer an award.
- A central audit log records selected sensitive actions, including staff logins and account changes, course registration decisions and withdrawals, results entry and approval, transcript actions, academic standing, regulation changes, graduation clearance, fee ledger entries, School invoices and payments, School report release, timetable changes and report exports. The log is viewable by Registry and Committee and is not editable through the portal. Audit coverage is not yet exhaustive for every application mutation.

### College finance
- College fee entries can now be linked to an exact academic term and academic year. Finance reports group term-linked entries by academic term.
- Historical fee entries remain available and can be assigned to the correct term by authorised Finance staff. Until reconciled, legacy entries are shown separately and are used for term clearance only when the semester exists once in the configured academic terms; when multiple academic years exist, Finance must assign the legacy entries explicitly.
- This release does not activate online payment processing. Paystack/Mobile Money integration requires the institution's merchant account, API keys, callback configuration and live verification tests. Manual entries must continue to be verified by authorised staff.

### School finance and parent access
- School fee payments now create individual payment records with unique receipt references and a printable receipt page.
- Parents can view historical approved report cards for each child rather than only the latest released report.
- Parents can open receipt references for payments recorded against their linked children's invoices.
- School payments remain manually recorded by Registry; no online payment provider is connected.

### Transcript handling
- Registry can preview and print a student's transcript from the transcript request queue.
- When Registry marks a request as issued, the system creates a unique transcript reference and records the issue action in the audit log.
- The printed transcript is generated from the latest attempt per module and labels legacy records whose academic year was not captured. Formal transcript layout, grading rules, signatures and verification procedure still require institutional approval.

### Database compatibility and deployment
- New tables are created through SQLAlchemy `create_all()`. Existing SQLite databases receive a versioned additive schema upgrade recorded in the `schema_migration` table. The current upgrade adds nullable term links and transcript references while preserving existing rows. No existing academic or financial rows are intentionally deleted or rewritten.
- Back up the database, `.env`, upload directory and any custom deployment files before deploying. Test the update against a copy of the production database first.
- The current migration runner is deliberately additive and SQLite-oriented; it does not yet support arbitrary column alterations, data transformations or safe column drops. Future changes that require those operations should be handled through a reviewed Alembic/Flask-Migrate baseline. Do not manually delete migration history or bypass backups.

### Outstanding integrations and verification
- Online payment gateway integration, automatic payment reconciliation, SMS/push notifications, automated backups, external error monitoring, malware scanning and a full institutional library catalogue are not implemented in this release.
- Full Flask, database and browser tests must be run in an environment with the project dependencies installed. Static compilation and template parsing alone do not establish production readiness.
- The institution must formally approve the grading scale, repeat-attempt treatment, credit requirements, CGPA thresholds, competency requirements, progression and graduation rules before using these calculations for official decisions.

### Attendance policy
- No electronic attendance marking is provided for the School or College. The College retains printable physical sign-in sheets only.

## Student Portal / LMS separation

Use `/portal/` for administrative student services and `/lms/` for learning activities. Both use the same student identity and authenticated session. LMS staff routes are under `/lms/staff/`; lecturer access continues to be restricted to assigned modules. Keep course registration, fee records, official results and transcripts in the Student Portal. Keep learning resources, assignment submissions and quizzes in the LMS.

## Staff role separation: College Registry and School Registry

Use `registry` for College Academic Registry staff. Use `school_registry` for The Emery School International administrative staff. These are separate permissions and separate landing portals. Existing `registry` accounts are not automatically converted; assign a dedicated `school_registry` account through Central Administration → Users & Permissions, or create one with the staff CLI. College Registry accounts must not be used to administer School International records.
