import os, secrets, time
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, redirect, render_template, request, session, url_for, g, flash, got_request_exception
from flask.sessions import SecureCookieSessionInterface
from flask_wtf import FlaskForm, CSRFProtect
from flask_wtf.file import FileField, FileRequired
from sqlalchemy.exc import IntegrityError
from wtforms import BooleanField, DateField, EmailField, SelectField, StringField
from wtforms.validators import DataRequired, Email, Length, Optional

import eligibility
from admissions_models import (Application, Document, AdmissionWindow, INTAKE_CHOICES,
                               open_windows, window_for, windows_configured)
from applicant import applicant, current_user
from models import db
from review import review
from public import public
from portal import portal, lms
from finance import finance
from learning import learning
from school import school
from school_system import school_system
from college_academics import college_academics
from institutional import institutional
from central_admin import central_admin



class EmerySessionInterface(SecureCookieSessionInterface):
    """Short session cookie by default; longer sliding expiry for Remember me."""
    def get_expiration_time(self, app, session):
        if not session.permanent:
            return None
        seconds = (app.config.get("REMEMBER_ME_SESSION_SECONDS", 7 * 24 * 60 * 60)
                   if session.get("remember_me") else
                   app.config.get("SESSION_IDLE_TIMEOUT_SECONDS", 20 * 60))
        return datetime.utcnow() + timedelta(seconds=int(seconds))

SIGNATURES = {b"%PDF-": ".pdf", b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}
DOCS = {"photo": "Passport-size photograph", "certificate": "Certificate or results slip",
        "national_id": "National identification", "prior_learning": "Prior learning (optional)"}
GRADE_CHOICES = [("", "Select")] + [(g, g) for g in eligibility.GRADES]

def text(label, size):
    return StringField(label, [DataRequired(), Length(max=size)])

def grade_field(label):
    return SelectField(label, [Optional()], choices=GRADE_CHOICES)

ELECTIVE_SUBJECTS = [
    ("", "— Select subject —"),
    ("EMATH", "Elective Mathematics"), ("BIO", "Biology"), ("CHEM", "Chemistry"),
    ("PHY", "Physics"), ("ICT", "ICT (Elective)"), ("ECON", "Economics"),
    ("GEOG", "Geography"), ("GOVT", "Government"), ("ACCT", "Accounting"),
    ("BMGT", "Business Management"), ("FRENCH", "French"),
    ("LIT", "Literature in English"), ("HIST", "History"),
    ("CRS", "Christian Religious Studies"), ("IRS", "Islamic Studies"),
]


GCSE_GRADE_CHOICES = [("", "—"), *[(g, g) for g in eligibility.GCSE_GRADES]]


def gscse_grade_field(label):
    return SelectField(label, [Optional()], choices=GCSE_GRADE_CHOICES)


class ApplicationForm(FlaskForm):
    full_name = text("Full name", 150)
    email = EmailField("Email", [DataRequired(), Email(), Length(max=254)])
    phone = text("Phone number", 30)
    date_of_birth = DateField("Date of birth", [DataRequired()])
    programme_code = SelectField("Programme", choices=list(eligibility.OPEN_PROGRAMMES.items()))
    intake = SelectField("Intake", choices=INTAKE_CHOICES, default="2027-09")
    qualification = SelectField("Qualification", choices=[
        ("gscse", "GCSE or equivalent"), ("wassce", "WASSCE"),
        ("sssce", "SSSCE"), ("other", "Other")])
    gscse_english = gscse_grade_field("English Language (GCSE)")
    gscse_maths = gscse_grade_field("Mathematics (GCSE)")
    gscse1_subject = SelectField("Subject 1", [Optional()], choices=ELECTIVE_SUBJECTS)
    gscse1_grade = gscse_grade_field("Subject 1 grade")
    gscse2_subject = SelectField("Subject 2", [Optional()], choices=ELECTIVE_SUBJECTS)
    gscse2_grade = gscse_grade_field("Subject 2 grade")
    gscse3_subject = SelectField("Subject 3", [Optional()], choices=ELECTIVE_SUBJECTS)
    gscse3_grade = gscse_grade_field("Subject 3 grade")
    gscse4_subject = SelectField("Subject 4", [Optional()], choices=ELECTIVE_SUBJECTS)
    gscse4_grade = gscse_grade_field("Subject 4 grade")
    english = grade_field("English Language (WASSCE)")
    maths = grade_field("Core Mathematics (WASSCE)")
    integrated_science = grade_field("Integrated Science (WASSCE)")
    social_studies = grade_field("Social Studies (WASSCE)")
    elective1_subject = SelectField("Elective subject 1", [Optional()], choices=ELECTIVE_SUBJECTS)
    elective1_grade = grade_field("Elective 1 grade")
    elective2_subject = SelectField("Elective subject 2", [Optional()], choices=ELECTIVE_SUBJECTS)
    elective2_grade = grade_field("Elective 2 grade")
    elective3_subject = SelectField("Elective subject 3", [Optional()], choices=ELECTIVE_SUBJECTS)
    elective3_grade = grade_field("Elective 3 grade")
    elective4_subject = SelectField("Elective subject 4", [Optional()], choices=ELECTIVE_SUBJECTS)
    elective4_grade = grade_field("Elective 4 grade")
    photo = FileField(DOCS["photo"], [FileRequired()])
    certificate = FileField(DOCS["certificate"], [FileRequired()])
    national_id = FileField(DOCS["national_id"], [FileRequired()])
    prior_learning = FileField(DOCS["prior_learning"])
    consent = BooleanField("I agree that the College may use these details to process my application.",
                           [DataRequired()])

def file_extension(upload):
    """Check the file's first bytes, not only its name."""
    head = upload.stream.read(8)
    upload.stream.seek(0)
    return next((ext for sig, ext in SIGNATURES.items() if head.startswith(sig)), None)

def ensure_columns():
    """Apply versioned, additive SQLite schema upgrades without dropping data."""
    from sqlalchemy import inspect, text
    wanted = {
        "applicant_user": {
            "verified": "BOOLEAN NOT NULL DEFAULT 0",
            "code_hash": "VARCHAR(64)",
            "code_expires": "DATETIME",
        },
        "student": {
            "phone": "VARCHAR(30)",
            "address": "VARCHAR(250)",
            "status": "VARCHAR(20) NOT NULL DEFAULT 'active'",
            "status_note": "VARCHAR(500) NOT NULL DEFAULT ''",
            "status_changed_at": "DATETIME",
        },
        "enrolment": {
            "term_id": "INTEGER REFERENCES academic_term(id)",
        },
        "fee_entry": {
            "academic_year_id": "INTEGER REFERENCES academic_year(id)",
            "term_id": "INTEGER REFERENCES academic_term(id)",
        },
        "transcript_request": {
            "reference": "VARCHAR(40)",
        },
        "resit_request": {
            "term_id": "INTEGER REFERENCES academic_term(id)",
        },
        "school_enquiry": {
            "documents": "JSON",
            "class_placed": "VARCHAR(40)",
        },
        "school_parent": {
            "verified": "BOOLEAN NOT NULL DEFAULT 0",
            "verification_hash": "VARCHAR(64)",
            "verification_expires": "DATETIME",
            "reset_hash": "VARCHAR(64)",
            "reset_expires": "DATETIME",
            "reset_attempts": "INTEGER NOT NULL DEFAULT 0",
            "reset_requested_at": "DATETIME",
        },
    }
    engine = db.engine
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migration (version INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, applied_at VARCHAR(40) NOT NULL)"))
        applied = {row[0] for row in conn.execute(text("SELECT version FROM schema_migration")).fetchall()}
        migrations = [
            (1, "additive_academic_term_finance_and_account_columns", wanted),
            (2, "parent_password_reset_attempt_limits", {
                "school_parent": {
                    "reset_attempts": "INTEGER NOT NULL DEFAULT 0",
                    "reset_requested_at": "DATETIME",
                }
            }),
            (3, "college_student_lifecycle_fields", {
                "student": {
                    "status": "VARCHAR(20) NOT NULL DEFAULT 'active'",
                    "status_note": "VARCHAR(500) NOT NULL DEFAULT ''",
                    "status_changed_at": "DATETIME",
                }
            }),
            (4, "staff_profile_academic_fields", {
                "staff_profile": {
                    "employee_id": "VARCHAR(40)",
                    "rank": "VARCHAR(80)",
                    "highest_qualification": "VARCHAR(160)",
                    "qualification_details": "VARCHAR(300)",
                }
            }),
            (5, "school_teacher_profile_academic_fields", {
                "school_teacher_profile": {
                    "employee_id": "VARCHAR(40)",
                    "rank": "VARCHAR(80)",
                    "department": "VARCHAR(120)",
                    "employment_type": "VARCHAR(40)",
                    "start_date": "DATE",
                    "highest_qualification": "VARCHAR(160)",
                    "qualification_details": "VARCHAR(300)",
                }
            }),
            (6, "fee_entry_payment_details", {
                "fee_entry": {
                    "payment_channel": "VARCHAR(40)",
                    "receipt_number": "VARCHAR(80)",
                }
            }),
            (7, "application_responded_at", {
                "application": {"responded_at": "DATETIME"}
            }),
            (8, "programme_department", {
                "programme": {"department_id": "INTEGER"}
            }),
            (9, "profile_photos", {
                "student": {"photo_name": "VARCHAR(120)"},
                "staff": {"photo_name": "VARCHAR(120)"},
            }),
            (10, "application_intake", {
                "application": {"intake": "VARCHAR(10)"},
                "student": {"intake": "VARCHAR(10)"},
                "admission_window": {"intake": "VARCHAR(10)"},
            }),
        ]
        for version, name, columns in migrations:
            if version in applied:
                continue
            inspector = inspect(conn)
            for table, additions in columns.items():
                if not inspector.has_table(table):
                    continue
                existing = {column["name"] for column in inspect(conn).get_columns(table)}
                for column_name, ddl in additions.items():
                    if column_name not in existing:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column_name} {ddl}"))
            conn.execute(text(
                "INSERT INTO schema_migration (version, name, applied_at) VALUES (:version, :name, :applied_at)"
            ), {"version": version, "name": name, "applied_at": datetime.utcnow().isoformat()})
        inspector = inspect(conn)
        if inspector.has_table("application") and any(
                c["name"] == "intake" for c in inspect(conn).get_columns("application")):
            conn.execute(text(
                "UPDATE application SET intake = CAST(intake_year AS TEXT) || '-09' "
                "WHERE intake IS NULL"))
        if inspector.has_table("student") and any(
                c["name"] == "intake" for c in inspect(conn).get_columns("student")):
            conn.execute(text(
                "UPDATE student SET intake = CAST(intake_year AS TEXT) || '-09' "
                "WHERE intake IS NULL"))


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///emery.db"),
        UPLOAD_DIR=os.path.join(app.instance_path, "uploads"),  # not publicly served
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",  # set to 1 with HTTPS
        PERMANENT_SESSION_LIFETIME=1200,
        SESSION_IDLE_TIMEOUT_SECONDS=1200,
        REMEMBER_ME_SESSION_SECONDS=604800,
        INTAKE_YEAR=int(os.environ.get("INTAKE_YEAR", 2027)),
    )
    app.config.update(config or {})
    app.session_interface = EmerySessionInterface()
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set the SECRET_KEY environment variable.")
    CSRFProtect(app)
    db.init_app(app)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data: https:; font-src 'self' data: https://fonts.gstatic.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.tailwindcss.com; script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com; connect-src 'self'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'")
        if request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        started = getattr(g, "request_started_at", None)
        elapsed_ms = int((time.perf_counter() - started) * 1000) if started else 0
        if response.status_code >= 500 or elapsed_ms >= 2000:
            try:
                from central_admin import SystemEvent
                with db.engine.begin() as connection:
                    connection.execute(SystemEvent.__table__.insert().values(
                        level="error" if response.status_code >= 500 else "warning",
                        event="Server error response" if response.status_code >= 500 else "Slow request",
                        path=request.path[:300], method=request.method[:12],
                        status_code=response.status_code, duration_ms=elapsed_ms))
            except Exception:
                db.session.rollback()
        return response

    @app.before_request
    def start_request_timer():
        g.request_started_at = time.perf_counter()
        # Enforce inactivity expiry across all authenticated portals. The LMS
        # and Student Portal share the same student session and timeout policy.
        auth_keys = ("student_id", "school_student_id", "staff_id", "applicant_id", "applicant_user_id", "school_parent_id")
        active_key = next((key for key in auth_keys if session.get(key)), None)
        if active_key:
            now_ts = time.time()
            timeout = (app.config.get("REMEMBER_ME_SESSION_SECONDS", 604800) if session.get("remember_me")
                       else app.config.get("SESSION_IDLE_TIMEOUT_SECONDS", 1200))
            last_activity = float(session.get("last_activity", now_ts))
            if now_ts - last_activity > int(timeout):
                session.clear()
                flash("Your session expired after a period of inactivity. Please sign in again.", "warning")
                login_endpoint = {"student_id": "portal.login", "staff_id": "review.login",
                    "applicant_id": "applicant.login", "applicant_user_id": "applicant.login",
                    "school_parent_id": "school_system.parent_login", "school_student_id": "school_system.student_login"}[active_key]
                if request.blueprint in {"portal", "lms", "review", "applicant", "school_system", "finance", "learning", "college_academics", "central_admin", "institutional"}:
                    return redirect(url_for(login_endpoint))
            else:
                session["last_activity"] = now_ts

    @app.context_processor
    def inject_globals():
        return {"current_year": date.today().year}
    app.register_blueprint(review)
    app.register_blueprint(public)
    app.register_blueprint(portal)
    app.register_blueprint(lms)
    app.register_blueprint(applicant)
    app.register_blueprint(finance)
    app.register_blueprint(learning)
    app.register_blueprint(school)
    app.register_blueprint(school_system)
    app.register_blueprint(college_academics)
    app.register_blueprint(institutional)
    app.register_blueprint(central_admin)
    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db.create_all()
        ensure_columns()
        # Departments group programmes; every current programme is an IT course.
        from models import Department, Programme, Module, ProgrammeModule
        from programmes import PROGRAMMES
        cit = Department.query.filter_by(code="CIT").first()
        if not cit:
            cit = Department(code="CIT", name="Computing & Information Technology")
            db.session.add(cit)
            db.session.flush()
        for programme in Programme.query.filter(Programme.department_id.is_(None)).all():
            programme.department_id = cit.id
        # Ensure every announced programme exists under the IT department.
        for code, name, *_ in PROGRAMMES:
            if not Programme.query.filter_by(code=code).first():
                db.session.add(Programme(code=code, name=name, department_id=cit.id))
        db.session.flush()
        # Programmes without curriculum yet still get the shared ECC modules.
        shared = Module.query.filter(Module.code.in_(["ECC 101", "ECC 201"])).all()
        if shared:
            linked = {pm.programme_id for pm in ProgrammeModule.query.all()}
            for programme in Programme.query.all():
                if programme.id not in linked:
                    for module in shared:
                        db.session.add(ProgrammeModule(programme_id=programme.id, module_id=module.id))
        db.session.commit()

    @app.route("/apply", methods=["GET", "POST"])
    def apply():
        user = current_user()
        if not user:
            return redirect(url_for("applicant.register", next=request.path))
        if not user.verified:
            return redirect(url_for("applicant.verify", next=request.path))
        form = ApplicationForm()
        if request.method == "GET":
            form.email.data = user.email
        open_now = open_windows()
        configured = windows_configured()
        if form.validate_on_submit():
            win = window_for(form.programme_code.data, form.intake.data or None)
            if configured and not win:
                form.programme_code.errors = [
                    "Applications for this programme and intake are not currently open. "
                    "Check the admissions page for the next intake."]
            elif form.email.data.strip().lower() != user.email:
                form.email.errors = ["Apply with the email address on your account."]
            else:
                uploads = {k: form[k].data for k in DOCS if form[k].data}
                types = {k: file_extension(f) for k, f in uploads.items()}
                for kind, ext in types.items():
                    if not ext:
                        form[kind].errors = ["Upload a PDF, JPG or PNG file."]
                if all(types.values()):
                    year = win.intake_year if win != "legacy" else app.config["INTAKE_YEAR"]
                    intake = form.intake.data or ""
                    if not intake.startswith(f"{year}-"):
                        intake = f"{year}-09"
                    reference = save(form, uploads, types, year, intake)
                    if reference:
                        return render_template("done.html", reference=reference, portal=True)
                    form.email.errors = ["An application with this email already exists "
                                         "for this programme."]
        intake_years = sorted({w.intake_year for w in open_now} |
                              ({app.config["INTAKE_YEAR"]} if not configured else set()))
        return render_template("apply.html", form=form,
                               intake=app.config["INTAKE_YEAR"],
                               open_windows=open_now, configured=configured,
                               intake_years=intake_years)

    def save(form, uploads, types, intake_year, intake):
        year, dob = intake_year, form.date_of_birth.data
        try:
            iy, im = (int(p) for p in intake.split("-"))
            start = date(iy, im, 1)  # age on the first of the intake month
        except Exception:
            start = date(year, 9, 1)
        age = start.year - dob.year - ((start.month, start.day) < (dob.month, dob.day))
        others = []
        eng, maths = form.english.data, form.maths.data
        results = {"english": eng, "maths": maths, "others": others}
        names = dict(ELECTIVE_SUBJECTS)
        if form.qualification.data == "wassce":
            electives = [{"subject": names.get(getattr(form, f"elective{i}_subject").data,
                                              getattr(form, f"elective{i}_subject").data),
                          "grade": getattr(form, f"elective{i}_grade").data}
                         for i in range(1, 5)
                         if getattr(form, f"elective{i}_subject").data]
            results.update({
                "integrated_science": form.integrated_science.data,
                "social_studies": form.social_studies.data,
                "electives": electives})
            others = [g for g in (form.integrated_science.data,
                                  form.social_studies.data,
                                  *(e["grade"] for e in electives)) if g]
        elif form.qualification.data == "gscse":
            eng, maths = form.gscse_english.data, form.gscse_maths.data
            results["english"], results["maths"] = eng, maths
            electives = [{"subject": names.get(getattr(form, f"gscse{i}_subject").data,
                                              getattr(form, f"gscse{i}_subject").data),
                          "grade": getattr(form, f"gscse{i}_grade").data}
                         for i in range(1, 5)
                         if getattr(form, f"gscse{i}_subject").data]
            results["electives"] = electives
            others = [e["grade"] for e in electives if e["grade"]]
        record = Application(
            reference=f"EC{year}-{secrets.token_hex(4).upper()}",
            full_name=form.full_name.data.strip(), email=form.email.data.strip().lower(),
            phone=form.phone.data.strip(), date_of_birth=dob,
            programme_code=form.programme_code.data, intake_year=year, intake=intake,
            qualification=form.qualification.data,
            results=results,
            eligibility=eligibility.check(form.programme_code.data, form.qualification.data,
                                          eng, maths, others, age),
            consented_at=datetime.now(timezone.utc))
        for kind, ext in types.items():
            record.documents.append(Document(kind=kind, stored_name=secrets.token_hex(16) + ext))
        db.session.add(record)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            return None
        for doc in record.documents:
            uploads[doc.kind].save(os.path.join(app.config["UPLOAD_DIR"], doc.stored_name))
        db.session.commit()
        try:
            from mailer import notify_admin
            notify_admin(
                f"New application {record.reference} — {record.programme_code} ({record.intake_label})",
                f"A new application was submitted on the college website.\n\n"
                f"Reference: {record.reference}\n"
                f"Name: {record.full_name}\n"
                f"Email: {record.email}\n"
                f"Phone: {record.phone}\n"
                f"Programme: {record.programme_code}\n"
                f"Intake: {record.intake_label}\n"
                f"Qualification: {record.qualification}\n\n"
                "The application and supporting documents are available in the staff portal.",
                brand="The Emery College")
        except Exception:
            pass
        return record.reference

    def _log_exception(sender, exception, **extra):
        try:
            import traceback
            log_path = Path(app.instance_path) / "error.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\n===== v2 {datetime.now(timezone.utc).isoformat()} {request.method} {request.path} =====\n")
                fh.write("".join(traceback.format_exception(type(exception), exception, exception.__traceback__)))
        except Exception:
            pass
    got_request_exception.connect(_log_exception, app)

    @app.errorhandler(404)
    def not_found(_):
        return render_template("errors/404.html"), 404

    @app.errorhandler(Exception)
    def catch_all(error):
        db.session.rollback()
        try:
            import traceback
            log_path = Path(app.instance_path) / "error.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\n===== v3 {datetime.now(timezone.utc).isoformat()} {request.method} {request.path} =====\n")
                fh.write("".join(traceback.format_exception(type(error), error, error.__traceback__)))
        except Exception:
            pass
        if isinstance(error, Exception) and getattr(error, "code", None) in (400, 401, 403, 404, 405, 413, 429):
            return render_template("errors/500.html"), error.code
        return render_template("errors/500.html"), 500

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        try:
            import traceback
            log_path = Path(app.instance_path) / "error.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\n===== {datetime.now(timezone.utc).isoformat()} {request.method} {request.path} =====\n")
                traceback.print_exception(type(error), error, error.__traceback__, file=fh)
        except Exception:
            pass
        return render_template("errors/500.html"), 500

    @app.get("/school")
    @app.get("/school/")
    def school_home_redirect():
        return redirect(url_for("school.home"))

    @app.get("/school/enrol")
    def school_enrol_redirect():
        return redirect(url_for("school.enrol"))

    @app.get("/school/status")
    def school_status_redirect():
        return redirect(url_for("school.status"))

    @app.get("/sitemap.xml")
    def sitemap():
        from flask import Response
        import programmes
        urls = ["/", "/college", "/about", "/about/founder", "/the-emery-college", "/news", "/contact", "/admissions",
                "/admissions/requirements", "/fees", "/international",
                "/visit", "/handbook", "/student-life", "/academics", "/research",
                "/library", "/careers", "/alumni", "/events", "/search",
                "/enrol", "/status", "/apply", "/programmes",
                "/applicant/login", "/applicant/register", "/portal/login",
                "/staff/login"] + [f"/programmes/{p[0]}" for p in programmes.PROGRAMMES]
        from institutional import ContentItem
        urls += [f"/content/{item.slug}" for item in ContentItem.query.filter_by(published=True).all()]
        base = request.host_url.rstrip("/")
        body = "".join(f"<url><loc>{base}{u}</loc></url>" for u in urls)
        return Response(f'<?xml version="1.0" encoding="UTF-8"?>'
                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>',
                        mimetype="application/xml")

    @app.get("/robots.txt")
    def robots():
        from flask import Response
        return Response(f"User-agent: *\nAllow: /\nDisallow: /staff\n"
                        f"Disallow: /applicant/\nDisallow: /portal/\nDisallow: /institutional/admin\n"
                        f"Sitemap: {request.host_url.rstrip('/')}/sitemap.xml\n",
                        mimetype="text/plain")

    @app.errorhandler(413)
    def too_large(_):
        return "The files are too large. The total limit is 10 MB.", 413

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
