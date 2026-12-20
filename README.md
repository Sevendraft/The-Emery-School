# Emery College admissions

```bash
pip install -r requirements.txt
export SECRET_KEY="$(python -c "import secrets; print(secrets.token_hex(32))")"
flask --app app run
```

## Staff accounts

```bash
flask --app app create-staff registry@your-domain registry
flask --app app create-staff committee@your-domain committee
```

Sign in at `/staff/login`. Set `COOKIE_SECURE=1` when the site uses HTTPS.

## Student portal

```bash
flask --app app seed-curriculum
flask --app app create-staff lecturer@your-domain lecturer
```

1. Registry opens an offered application and registers the applicant as a student.
2. Registry creates an activation code and gives it to the student.
3. The student sets a password at `/portal/activate`, then signs in at `/portal/login`.

## Applicant portal

Applicants set a password on the confirmation page, then sign in at `/applicant/login`
with their reference number. The Registry can issue an access code if a password is lost.
Students can be registered only after the applicant accepts the offer.

## Fees, registration and learning

1. Create `finance` and `lecturer` accounts with `create-staff`.
2. Registry assigns lecturers to modules at `/staff/teaching`.
3. Finance records fees and payments at `/staff/fees/`.
4. Registry opens registration for the relevant academic term at `/staff/college-academics/`.
5. A student with cleared semester fees selects eligible programme modules from **Course registration** in the student portal.
6. Requests remain pending until Registry or Committee reviews them in the College Academic Management dashboard. Approval creates the active enrolment; declined requests can be resubmitted.

Course registration is term-specific and retained as a review record. The legacy direct-registration endpoint now redirects to the controlled approval workflow.


School portal note: the School International system has no electronic attendance marking. The College provides printable paper sign-in sheets only; staff and students complete these physically.

### College examination administration update

The current Phase 2 release includes examination venue and known student-clash checks, student deferred-examination requests with Registry/Committee decisions, and CSV exports for course-registration reports. Student examination timetables are scoped to approved module registrations for the matching academic term. Deferred approval is an administrative decision only; Registry schedules any later sitting separately.


### December 2026 institutional systems update
- Term-linked College enrolments and finance ledger entries, latest-attempt CGPA/credit calculations, configurable programme regulations and prerequisite checks.
- Student add/drop withdrawals during the open period, printable registration slips, term-linked resit requests and academic results CSV exports.
- Graduation clearance checklist and selected institutional audit logging.
- Printable College transcript preview with issue reference, School payment receipts, and parent access to historical approved reports.
- No online payment gateway is enabled; payment entries remain manually verified.
- See `IMPLEMENTATION_GUIDE.md` for database compatibility, deployment and remaining verification requirements.

### December 2026 remediation release
See `RELEASE_NOTES_DEC_2026.md` for the parent report-release controls, password-reset attempt limits, same-year Semester 1 credit check, public content updates and deployment precautions. Existing databases are upgraded additively at application startup. Back up the production database and uploads before deploying any source update.


## Central administration and HR setup

The platform includes a dedicated Central Administration role (`system_admin`) and a Human Resources role (`human_resources`). Create the first system administrator from the deployment environment after configuring the database and `SECRET_KEY`:

```bash
flask --app app create-staff admin@example.org system_admin
```

The command prompts for a password; use a unique password of at least 12 characters. Sign in at `/staff/login`. Central administrators can manage staff accounts and roles, institution-wide contact settings, HR records and the audit log. HR users can maintain staff profiles and upload restricted staff documents. Do not create an administrator account with a shared or example password.

## Separate Student Portal and LMS

The College now exposes two separate student experiences while retaining the same Flask application, database, student identity and session authentication:

- `/portal/login` and `/portal/` — Student Portal for profile, registration, fees, timetable, examinations, official results, transcripts and student support.
- `/lms/login` and `/lms/` — Learning Management System for enrolled courses, learning materials, assignments, submissions, quizzes and lecturer feedback.
- `/lms/staff/...` — lecturer teaching and LMS administration workflows, protected by the existing staff role and assigned-course checks.

The LMS login entry uses the existing Student Portal authentication and returns students to the LMS after successful sign-in. The two portals do not create duplicate accounts. Course enrolment and official student records remain in the shared institutional database. Registry approval remains required before official results are released in the Student Portal.


## Separate College Student Portal and LMS

The College now exposes two distinct student-facing entry points while retaining one student account and shared application session:

- **Student Portal:** `/portal/login` and `/portal/` for course registration, fees, timetable, examinations, official results, transcripts, profile and student support.
- **Learning Management System:** `/lms/login` and `/lms/` for course spaces, learning materials, assignments, submissions, quizzes and lecturer feedback.

The LMS has its own sign-in screen and dashboard. It authenticates against the same `StudentAccount` credentials as the Student Portal; successful sign-in creates the same `student_id` session, so a student can move between portals without maintaining duplicate accounts. Password reset remains centralised through the Student Portal account recovery workflow. Course enrolments remain the source for which learning spaces are shown in the LMS. Official marks remain subject to Registry approval before publication in the Student Portal.

Suggested production hostnames are `portal.theemery.edu.gh` and `lms.theemery.edu.gh`; configure both hosts to the same Flask application during deployment, with host-based routing/reverse-proxy rules as required.


## The Emery School International portals

School International uses its own pupil records and student login accounts, separate from the College Student Portal. Student accounts use the pupil's existing unique admission number as the username and require a password change after the first sign-in.

- Student login: `/school-portal/student/login`
- Student dashboard: `/school-portal/student`
- Parent login: `/school-portal/parent/login`
- School staff login: `/staff/login` (Registry and School Teacher roles)
- School management / Registry: `/school-portal/` and `/school-portal/registry/overview`
- Weekly lesson plans: `/school-portal/lesson-plans`
- Assignments and submissions: `/school-portal/assignments`
- Student accounts (Registry): `/school-portal/student-accounts`

School assignments support typed answers and file submissions; teachers can review work and return feedback and scores. The class register is a printable pupil roster only; it does not introduce electronic attendance marking. Student assignment files are stored under the private instance upload directory and are served only through authenticated routes.

**Deployment caution:** develop and test these additions on a separate branch or staging environment. Do not replace the live School International website, enrolment routes, or production database while active enrolment is ongoing.
#   T h e - E m e r y - S c h o o l  
 