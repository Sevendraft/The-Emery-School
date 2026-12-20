# Emery College website redesign

## Implemented in this update

- Rebuilt the public homepage with an editorial institutional layout, existing project photography, programme directory, news, digital service gateway and admissions call to action.
- Added a locally hosted responsive institutional stylesheet at `static/css/institutional.css`.
- Added public information routes for Academics, Research, Library & Learning Resources, Careers, Alumni and Events.
- Added a functional website search at `/search` covering published institutional information, current programme data and the existing news list.
- Added links to the new sections in the shared site footer and desktop/mobile search entry points.
- Extended the XML sitemap with the new public pages.
- Preserved the existing Flask/Jinja/SQLAlchemy stack, database, application workflows and portal routes.

## Important content limitations

The new pages deliberately do not invent accreditation, rankings, faculty, research centres, international partnerships, job vacancies, library catalogue integrations or alumni programmes. These sections provide a structured starting point and must be populated with approved institutional information. The current news list is still defined in `public.py`; it is not yet a database-backed CMS.

## Deployment

1. Back up the current application directory and SQLite database.
2. Replace the application files with this project version, retaining production `.env` values and uploaded documents.
3. Ensure `static/css/institutional.css` is deployed.
4. Restart the Flask/Passenger application.
5. Test `/`, `/academics`, `/research`, `/library`, `/careers`, `/alumni`, `/events`, `/search`, `/apply`, `/applicant/login`, `/portal/login` and `/staff/login`.

No database schema changes or new Python dependencies are required for this update.
