# The Emery platform — documentation implementation audit

This audit maps the supplied *The Emery Institutional Platform: Portals, Purpose and Functions* (7 pages) to the current source package. It distinguishes existing code from additions made in this implementation. A route or template being present is not, by itself, proof that the workflow has passed live testing.

## Public institutional website (document §2, p.2)

| Requirement | Source implementation | Status |
|---|---|---|
| Home, institutional introduction and important links | `public.home`, `templates/public/home.html` | Implemented; homepage includes the approved full-width centred hero, both divisions, six current programmes, founder, news and service links |
| About The Emery: background, vision, mission, values, history | `public.about`, `templates/public/about.html` | Page exists; content should be institutionally approved before publication |
| Founder profile | `public.founder`, `templates/public/founder.html` | Implemented; founder feature retained on homepage |
| College and School International information | `public.college`, `public.international` | Implemented |
| Admissions, requirements, fees, application | `public.admissions`, `public.requirements`, `public.fees`, applicant blueprint and `/apply` | Implemented |
| Programmes, descriptions, entry requirements, career pathways | `programmes.py`, public programme routes | Six programme records exist; institution must confirm they match the formally approved December 2026 curriculum |
| News and events | public news/events routes and CMS | Implemented; publication depends on authorised staff adding confirmed content |
| Library and research | public library/research routes and CMS resource/research categories | Implemented as resource and publication pages; no third-party catalogue or external research repository integration is configured |
| Careers and alumni | public careers/alumni routes and application/registration forms | Implemented |
| Contact and enquiries | `public.contact` | Implemented |
| Website CMS | `institutional` blueprint | Implemented for pages, news, events, research, resources, careers, faculties and departments |

## College portals (document §3, pp.2–4)

| Requirement | Source implementation | Status |
|---|---|---|
| Applicant portal: accounts, applications, documents, status, offers | `applicant.py`, `app.py`, `review.py` | Implemented; requires live end-to-end test |
| Student portal: profile, registration, timetable, results, fees, materials, requests | `portal.py`, `college_academics.py`, `finance.py`, `learning.py` | Implemented; requires live workflow test |
| Lecturer portal: assigned courses, classes, materials, assignments, quizzes, marks, feedback | `learning.py`, `portal.py` | Implemented; permissions are assignment-scoped in key teaching workflows |
| LMS | `learning.py`, student/lecturer module templates | Implemented for module resources, submissions, quizzes, feedback and announcements |
| Registry and academic administration | `college_academics.py`, `review.py` | Implemented for terms, programmes, registration review, exams, results, resits, progression, graduation and reports |
| Finance | `finance.py`, finance templates | Implemented for fee entries, student accounts and reports |
| Committee and academic review | `college_academics.py`, review workflow | Implemented for designated approval and review functions |
| College HR and staff records | New `central_admin.py` HR area and `StaffProfile`/`StaffDocument` models | Added: staff profiles, departments, designations, employment type/start date, HR notes and restricted document upload/download |

## School portals (document §4, p.5)

| Requirement | Source implementation | Status |
|---|---|---|
| School management: pupils, classes, staff, terms, assessments, fees, announcements, reports | `school_system.py` and `templates/school_portal/` | Implemented; requires live role and report-release tests |
| Teacher portal and assigned classes | `school_system.py` | Implemented with class-assignment checks in teacher workflows |
| Parent portal: linked children, reports, fees, notices, messages | `school_system.py` | Implemented; requires live account-linking and permission tests |

## Central administration (document §5, pp.5–6)

Added dedicated `system_admin` role and `/system-admin` blueprint. It provides account creation, role assignment, activation/deactivation, password reset, institutional contact settings, central overview, consolidated operational counts, database/security diagnostics, slow-request/server-error event records and audit-log access. HR is a separate `human_resources` role. Registry account management remains limited to operational staff roles; only central administration can grant privileged system-admin or HR roles.

## Additional services (document §6, p.6)

| Service | Implementation | Status |
|---|---|---|
| Alumni | Alumni registration and CMS/public page | Implemented |
| Digital library | Published resource records and downloads | Implemented; no external library catalogue integration |
| Research | Research/publication content category and page | Implemented |
| Careers centre | Vacancy publishing and application/CV intake | Implemented |
| Events management | Event publishing and registration | Implemented |
| Newsletter | Consent-based subscription form and management list | Implemented |
| Website CMS | Institutional content CRUD | Implemented |
| Reporting and analytics | Academic, finance and staff audit reports | Partially implemented; no single cross-institution analytics dashboard |

## Cross-platform rules (document §§7–8, pp.6–7)

- Separate College academic terms/programmes from School classes/terms: separate models and blueprints exist.
- Role-based access: separate staff roles, applicant accounts, student accounts and parent accounts exist; central `system_admin` and `human_resources` roles were added.
- Lecturer/teacher result approval: existing approval/release paths retained; must be verified in a running database.
- No electronic attendance marking: the College provides a printable physical sign-in sheet; there is no attendance-marking route. Legacy attendance counters remain in the database model for compatibility but are not used by the current portal workflow.
- Future faculties/programmes/campuses: programme and CMS structures are extensible; a Campus content category and public campus directory have been added so confirmed locations can be published as expansion occurs. A full multi-campus academic/finance partitioning workflow is not yet established.
- Approved six-programme restriction: the source currently contains six programme definitions; final approval against the official curriculum document is an institutional sign-off, not something inferred from code.

## Visual and project-wide changes

- Retained the approved full-width photographic hero with centred, heavy headline; no carousel.
- Kept the existing founder feature and homepage information architecture.
- Enforced dusty rose, pale mint, white and charcoal tokens across shared public and portal styling; removed green/gold utility palette use in the shared theme.
- Added public homepage links to events, library, research, careers, alumni and contact.

## Verification boundary

Python source compilation and Jinja template parsing are performed on the package. The current execution environment does not have Flask, Flask-SQLAlchemy or Flask-WTF installed, and network/package installation is unavailable here. Therefore this package has **not** been run as a live Flask service, against a real database, or browser-tested. Institution-specific content, approved programme sign-off, email delivery, deployment configuration, role-by-role access tests and complete end-to-end workflows remain deployment acceptance tasks.
