# Emery platform remediation release — December 2026

## Parent portal and school reports
- Parent dashboards now show assessment marks only when the exact pupil, term and academic-year report has an active Registry approval.
- Parent historical report pages continue to use the selected approval record and its matching term/year.
- Editing a mark or comment withdraws the affected report approval. Registry must review and release the amended report again.
- Registry cannot release a report until every assessment recorded for the pupil's class, term and academic year has a mark for that pupil.
- Assessment creation now requires an active class, matching academic year, non-empty term and a sensible maximum score. Teacher assessment creation is checked against the teacher's class assignment for that year.
- Invalid marks prevent the entire submission from being saved rather than being silently skipped.

## Parent password recovery
- Reset codes expire after 15 minutes and are limited to five verification attempts.
- A new reset-code email cannot be requested more than once per 60 seconds for the same parent account.
- Reset attempt counts and request timestamps are stored on the parent record.
- Additive schema migration version 2 adds the two new parent reset fields to existing SQLite databases without dropping records.
- The reset form explains the expiry and attempt limit.

## College academic workflow
- The Semester 2 minimum-credit rule now evaluates approved Semester 1 credits from the same academic year, rather than accumulated credits from earlier years.
- Programme-specific thresholds remain configurable; no unapproved graduation or progression thresholds have been invented.

## Public website and navigation
- Removed hard-coded, dated newsroom entries. Only content explicitly published through the institutional CMS is shown as news.
- Added clear empty states when there are no published news items.
- Rewrote research, library, alumni and events copy to distinguish current services from activities that are not yet operating.
- Added a keyboard-accessible skip link and stronger visible focus styles for navigation and portal controls.
- Added a conservative Content Security Policy and HSTS on HTTPS requests.

## Deployment notes
- `app.py` applies the additive schema migration on startup after `db.create_all()`.
- Set a unique `SECRET_KEY` and set `COOKIE_SECURE=1` when deploying behind HTTPS.
- The source release intentionally excludes `.env`, local SQLite databases, uploads, and local virtual environments. Back up and preserve any existing production database and uploads separately before deployment.
- Do not run demo seeding scripts against a production database.

## Verification
- Python source compilation passed.
- All 112 Jinja templates parsed successfully.
- The standalone grading checks passed.
- Full Flask route/database integration tests and live browser testing were not run in this environment because Flask, Flask-SQLAlchemy and Flask-WTF are not installed here.

### Student Portal and LMS separation
- Separated the College LMS student experience from administrative Student Portal navigation.
- Added LMS entry points at `/lms/login` and `/lms/`, with shared student authentication and account identity.
- Moved course pages, quizzes, assignment file access and assignment submissions to LMS routes.
- Moved lecturer teaching, course publishing, submissions/feedback, quiz results and teaching timetable tools under `/lms/staff/`.
- Kept admissions conversion, registration, fees, timetable, examinations, official results, transcripts and student support in the Student Portal.
- Preserved the shared database and Registry approval workflow for official results.


### Student Portal / LMS separation
- Added a dedicated `/lms/login` screen rather than redirecting LMS visitors to the Student Portal login page.
- Both portals use the same student credentials and session; no duplicate student account is created.
- Added separate public and footer entry links for Student Portal and College LMS.
- Kept administration (registration, fees, timetable, official records) in the Student Portal and learning activity (materials, assignments, quizzes, submissions and feedback) in the LMS.


## Portal usability and session security update

- Public portal entry links open in separate tabs with `noopener noreferrer`; ordinary website navigation stays in the current tab.
- Added server-enforced inactivity expiry: 20 minutes by default, extended to 7 days when Remember me is selected.
- Applied the session policy across Student Portal, LMS, Staff, Applicant and Parent sign-ins.
- See `SESSION_TIMEOUT_AND_PORTAL_TABS.md` for configuration and behaviour.

## College and School Registry separation

- The `registry` staff role is now reserved for the College Registry and opens the College Academic Registry workspace.
- The new `school_registry` staff role is reserved for The Emery School International and opens the School Administration portal.
- School portal routes and administration controls now require `school_registry`; College Academic Administration remains restricted to `registry`, `committee` and the existing lecturer read/use cases.
- Central Administration can assign the new School Registry role. Existing accounts with the `registry` role remain College Registry accounts; create or assign a separate `school_registry` account for School International operations.
- The College Academic Registry landing page now includes academic-year context, student and semester metrics, pending registration/resit/deferred-exam queues, and shortcuts to academic records, examinations, progression, transcripts, reports and audit history.
- Added regression coverage in `test_registry_separation.py` for the two-way portal access boundary.

## College Registry workflow completion increment

- Replaced Registry home shortcuts that previously reused the general Academic Operations destination with focused Academic Calendar, Examinations, Course Registration and Results workspaces. Existing dedicated destinations remain in use for Student Records, Admissions, Lecturer Assignments, Transcripts, Timetable, Student Services and Audit History.
- Lecturer assignment register now supports search and filtering by lecturer, course, academic year, intake and assignment status. Assignment creation and removal are audited; unscoped legacy lecturer links remain visible for Registry reconciliation but no longer grant unrestricted teaching access.
- Lecturer course visibility and student-facing teaching tools now check the matching academic year or exact intake. Lecturer student lists, student academic records, mark entry, sign-off, attendance sheets, submissions and quiz-result views are restricted to the relevant assignment scope. Legacy enrolments without a term require an exact intake assignment rather than being assumed to belong to the current year.
- Added a student lifecycle register for profile edits, programme changes, deferment, withdrawal and graduation status. Each lifecycle decision records a reason, actor and audit event. Recording the graduated status requires a Board-approved graduation review.
- Applicant acceptance now idempotently creates the College Student and StudentAccount records. The Registry recovery action uses the same idempotent conversion function, preventing duplicate student records.
- Transcript processing now follows pending → verified → issued, with Registry-only verification and issue actions, a generated reference, printable transcript output and audit history.
- Added role-aware Registry workspaces and student-register filtering. Committee access remains read/review-oriented; student profile and lifecycle mutations remain Registry-only.
- Added additive schema migration version 3 for student lifecycle fields; the new lifecycle history table is created through SQLAlchemy's normal additive table creation. Back up the production database before deploying.
- Added regression coverage for academic-year and intake-specific lecturer assignment checks.

### Verification boundary

Python syntax and all Jinja templates were parsed successfully in the build workspace, and the standalone grading checks passed. Full Flask/SQLAlchemy route and database integration tests could not be executed in this workspace because Flask, Flask-SQLAlchemy and Flask-WTF are not installed and package installation was unavailable. Staging verification with separate Registry, Committee, Lecturer and Student accounts remains required before production deployment. Transcript output is a printable HTML document; no PDF signing provider or external credential-verification service is connected. Approved deferred-exam requests still require Registry to schedule the actual later sitting.
