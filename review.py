"""Staff login and application review, Master Curriculum section 5.3."""
from datetime import date, datetime, timedelta, timezone
from functools import wraps

import click
import os, secrets, time
from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_file, send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from admissions_models import Application, ContactMessage, Document, SchoolEnquiry
from models import db, Student, AuditLog, paginate, page_url, record_audit

review = Blueprint("review", __name__, url_prefix="/staff", cli_group=None)
CAPACITY = 25  # learners per programme per intake (section 13.1)
DUMMY_HASH = generate_password_hash("not-a-real-account")

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class Staff(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # College registry, school registry, committee, lecturer, school teacher or finance
    active = db.Column(db.Boolean, nullable=False, default=True)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)
    photo_name = db.Column(db.String(120))

    @property
    def display_name(self):
        """HR or school-teacher profile name when completed, otherwise the account email."""
        profile = getattr(self, "hr_profile", None)
        if profile and profile.full_name:
            return profile.full_name
        try:
            from school_system import SchoolTeacherProfile
            teacher = SchoolTeacherProfile.query.filter_by(staff_id=self.id).first()
            if teacher and teacher.full_name:
                return teacher.full_name
        except Exception:
            pass
        return self.email

class Review(db.Model):  # history of every action
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.ForeignKey("application.id"), nullable=False)
    staff_id = db.Column(db.ForeignKey("staff.id"), nullable=False)
    action = db.Column(db.String(30), nullable=False)
    note = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    staff = db.relationship(Staff)

ACTIONS = {  # action: role allowed
    "offered": "committee", "declined": "committee",
}

def admissions_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.staff.role not in ("registry", "committee"):
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def school_enquiries_only(view):
    """School enrolment enquiries — Registry, Committee and School Registry."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.staff.role not in ("registry", "committee", "school_registry"):
            abort(403)
        return view(*args, **kwargs)
    return wrapped

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.staff = db.session.get(Staff, session.get("staff_id") or 0)
        if not g.staff or not g.staff.active:
            return redirect(url_for("review.login"))
        return view(*args, **kwargs)
    return wrapped

@review.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response

@review.route("/login", methods=["GET", "POST"])
def login():
    if session.get("staff_id"):
        return redirect(url_for("review.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        staff = Staff.query.filter_by(email=email).first()
        locked = staff and staff.locked_until and staff.locked_until > now()
        valid = check_password_hash(staff.password_hash if staff else DUMMY_HASH, password)
        if staff and staff.active and not locked and valid:
            staff.failed_logins, staff.locked_until = 0, None
            db.session.commit()
            session.clear()
            session["staff_id"] = staff.id
            session["remember_me"] = request.form.get("remember_me") == "on"
            session["last_activity"] = time.time()
            session.permanent = True
            g.staff = staff
            record_audit("staff_login", "Staff", staff.id, {"role": staff.role})
            db.session.commit()
            home = {"lecturer": "learning.teaching", "school_teacher": "school_system.dashboard", "registry": "college_academics.registry_home", "school_registry": "school_system.dashboard", "finance": "finance.students", "system_admin": "central_admin.dashboard", "human_resources": "central_admin.hr_directory"}
            return redirect(url_for(home.get(staff.role, "review.applications")))
        if staff and not locked:
            staff.failed_logins += 1
            if staff.failed_logins >= 5:
                staff.failed_logins, staff.locked_until = 0, now() + timedelta(minutes=15)
            db.session.commit()
        flash("Sign-in failed. After several attempts, wait 15 minutes.")
    return render_template("staff/login.html")

@review.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("review.login"))

@review.get("/")
@login_required
def dashboard():
    role = g.staff.role
    if role == "registry":
        return redirect(url_for("college_academics.dashboard"))
    if role == "school_registry":
        return redirect(url_for("school_system.dashboard"))
    if role == "system_admin":
        return redirect(url_for("central_admin.dashboard"))
    if role == "human_resources":
        return redirect(url_for("central_admin.hr_directory"))
    stats = {}
    if role in ("registry", "committee"):
        stats = {
            "pending": Application.query.filter(
                Application.status.in_(["submitted", "under_review"])).count(),
            "offered": Application.query.filter_by(status="offered").count(),
            "enquiries": SchoolEnquiry.query.filter_by(status="new").count(),
            "messages": ContactMessage.query.count(),
            "students": Student.query.count(),
        }
        recent_apps = (Application.query
                       .order_by(Application.created_at.desc()).limit(6).all())
        recent_enquiries = (SchoolEnquiry.query
                            .order_by(SchoolEnquiry.created_at.desc()).limit(4).all())
    elif role == "lecturer":
        from learning import Teaching, Submission
        stats = {
            "modules": Teaching.query.filter_by(staff_id=g.staff.id).count(),
            "submissions": Submission.query.filter(Submission.feedback.is_(None)).count(),
            "students": Student.query.count(),
        }
        recent_apps = recent_enquiries = []
    elif role == "school_teacher":
        from school_system import SchoolTeacherAssignment, SchoolPupil
        assigned_class_ids = [a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()]
        stats = {"classes": len(set(assigned_class_ids)), "pupils": SchoolPupil.query.filter(SchoolPupil.class_id.in_(assigned_class_ids)).count() if assigned_class_ids else 0}
        recent_apps = recent_enquiries = []
    elif role == "school_registry":
        from school_system import SchoolPupil
        stats = {
            "enquiries": SchoolEnquiry.query.filter_by(status="new").count(),
            "pupils": SchoolPupil.query.count(),
        }
        recent_enquiries = (SchoolEnquiry.query
                            .order_by(SchoolEnquiry.created_at.desc()).limit(4).all())
        recent_apps = []
    else:  # finance
        from finance import FeeEntry
        stats = {"students": Student.query.count(), "entries": FeeEntry.query.count()}
        recent_apps = recent_enquiries = []
    return render_template("staff/dashboard.html", role=role, stats=stats,
                           recent_apps=recent_apps, recent_enquiries=recent_enquiries)

@review.get("/audit-log")
@login_required
def audit_log():
    if g.staff.role not in ("system_admin", "registry", "committee"):
        abort(403)
    query = AuditLog.query
    action = request.args.get("action", "").strip()
    entity = request.args.get("entity", "").strip()
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action[:80]}%"))
    if entity:
        query = query.filter(AuditLog.entity_type.ilike(f"%{entity[:80]}%"))
    rows, page, pages, total = paginate(
        query.order_by(AuditLog.created_at.desc()),
        request.args.get("page", 1, type=int))
    return render_template("staff/audit_log.html", rows=rows, action=action,
                           entity=entity, page=page, pages=pages, total=total,
                           page_link=page_url("review.audit_log"))

@review.get("/applications")
@login_required
@admissions_only
def applications():
    from sqlalchemy import func
    from admissions_models import intake_label
    query = Application.query
    programme = request.args.get("programme")
    if programme:
        query = query.filter_by(programme_code=programme)
    intake = request.args.get("intake", "").strip()
    if intake:
        query = query.filter(Application.intake == intake)
    apps, page, pages, total = paginate(
        query.order_by(Application.created_at.desc()),
        request.args.get("page", 1, type=int))
    intake_counts = dict(db.session.query(Application.intake, func.count(Application.id))
                         .group_by(Application.intake).all())
    intakes = sorted(((k, intake_label(k), v) for k, v in intake_counts.items() if k),
                     key=lambda x: x[0])
    from models import Programme
    programme_counts = dict(db.session.query(Application.programme_code, func.count(Application.id))
                            .group_by(Application.programme_code).all())
    programmes = sorted(programme_counts)
    return render_template("staff/list.html",
                           applications=apps, page=page, pages=pages, total=total,
                           intakes=intakes, programmes=programmes,
                           programme_counts=programme_counts,
                           page_link=page_url("review.applications"))

ENQUIRY_STATUSES = {"new", "contacted", "enrolled", "closed"}

@review.get("/enquiries")
@login_required
@school_enquiries_only
def enquiries():
    rows, page, pages, total = paginate(
        SchoolEnquiry.query.order_by(SchoolEnquiry.created_at.desc()),
        request.args.get("page", 1, type=int))
    return render_template("staff/enquiries.html", enquiries=rows,
                           page=page, pages=pages, total=total,
                           page_link=page_url("review.enquiries"))

@review.post("/enquiries/<int:enq_id>")
@login_required
@school_enquiries_only
def enquiry_update(enq_id):
    enquiry = db.get_or_404(SchoolEnquiry, enq_id)
    status = request.form.get("status")
    if status in ENQUIRY_STATUSES:
        enquiry.status = status
    class_placed = request.form.get("class_placed", "").strip()[:40]
    if class_placed or "class_placed" in request.form:
        enquiry.class_placed = class_placed or None
    # Once Registry confirms enrolment, create the operational pupil record.
    # This is idempotent: repeated updates do not create duplicate pupil records.
    if status == "enrolled":
        from school_system import SchoolClass, SchoolPupil
        existing = SchoolPupil.query.filter_by(
            first_name=enquiry.child_name.split()[0],
            guardian_email=enquiry.email.lower()).first()
        if not existing:
            class_record = SchoolClass.query.filter_by(name=class_placed).first() if class_placed else None
            parts = enquiry.child_name.strip().split(maxsplit=1)
            db.session.add(SchoolPupil(
                admission_number=f"EM-{datetime.utcnow().strftime('%y%m%d')}-{secrets.token_hex(2).upper()}",
                first_name=parts[0], last_name=parts[1] if len(parts) > 1 else "",
                date_of_birth=enquiry.child_dob, class_id=class_record.id if class_record else None,
                guardian_name=enquiry.parent_name, guardian_email=enquiry.email.lower(),
                guardian_phone=enquiry.mobile, address=enquiry.contact_address,
                status="active"))
    db.session.commit()
    flash("Enquiry updated.")
    return redirect(url_for("review.enquiries"))

@review.get("/enquiry/<int:enq_id>/doc/<int:idx>")
@login_required
@school_enquiries_only
def enquiry_document(enq_id, idx):
    enquiry = db.get_or_404(SchoolEnquiry, enq_id)
    docs = enquiry.documents or []
    if not (0 <= idx < len(docs)):
        abort(404)
    doc = docs[idx]
    return send_from_directory(current_app.config["UPLOAD_DIR"], doc["stored_name"],
                               as_attachment=True, download_name=doc["name"])

@review.get("/messages")
@login_required
@admissions_only
def messages():
    rows, page, pages, total = paginate(
        ContactMessage.query.order_by(ContactMessage.created_at.desc()),
        request.args.get("page", 1, type=int))
    return render_template("staff/messages.html", messages=rows,
                           page=page, pages=pages, total=total,
                           page_link=page_url("review.messages"))

def offer_problem(application):
    q = Application.query.filter_by(
        programme_code=application.programme_code).filter(
        Application.status.in_(["offered", "accepted"]))
    if application.intake:
        q = q.filter(Application.intake == application.intake)
    else:
        q = q.filter(Application.intake_year == application.intake_year)
    offered = q.count()
    if offered >= CAPACITY:
        return f"All {CAPACITY} places have been offered."
    return None

@review.route("/application/<int:app_id>", methods=["GET", "POST"])
@login_required
@admissions_only
def detail(app_id):
    application = db.get_or_404(Application, app_id)
    if request.method == "POST":
        action = request.form.get("action")
        note = request.form.get("note", "").strip()[:500]
        if ACTIONS.get(action) != g.staff.role:
            abort(403)
        decision = action in ("offered", "declined")
        if application.status in ("offered", "declined", "accepted", "offer_declined"):
            problem = "A decision has already been recorded."
        else:
            problem = offer_problem(application) if action == "offered" else None
        if problem:
            flash(problem)
        else:
            application.status = action if decision else "under_review"
            db.session.add(Review(application_id=application.id, staff_id=g.staff.id,
                                  action=action, note=note))
            db.session.commit()
            if decision:
                email_applicant_status(application)
        return redirect(url_for("review.detail", app_id=app_id))
    history = Review.query.filter_by(application_id=app_id).order_by(Review.id).all()
    from portal import StudentAccount
    student_account = StudentAccount.query.filter_by(application_id=app_id).first()
    from central_admin import admissions_release_date, offer_released
    return render_template("staff/detail.html", a=application, history=history,
                           student_account=student_account,
                           release_date=admissions_release_date(),
                           offer_released=offer_released(application),
                           actions=[k for k, role in ACTIONS.items() if role == g.staff.role])

def email_applicant_status(application):
    """Email the applicant's portal account when a decision is recorded."""
    try:
        from applicant import ApplicantUser
        from mailer import send_mail
        user = ApplicantUser.query.filter_by(
            email=application.email.strip().lower()).first()
        if not user:
            return
        status = application.status.replace("_", " ")
        if application.status == "offered":
            from central_admin import admissions_release_date, offer_released
            release = admissions_release_date()
            when = ("" if offer_released(application) else
                    f" Offers are released on {release.strftime('%d %B %Y')} — "
                    "your offer will appear in your portal on that day.\n\n"
                    if release else "")
            body = (f"Hello,\n\nCongratulations — your application {application.reference} "
                    f"for {application.programme_code} "
                    "has been offered a place.\n\n" + when +
                    "Sign in to your applicant portal to read the "
                    "offer and accept or decline it.\n\nThe Emery College")
        elif application.status == "declined":
            body = (f"Hello,\n\nThank you for applying to The Emery College. After careful "
                    f"review, your application {application.reference} was not successful this time.\n\n"
                    "You are welcome to apply again in a future intake.\n\nThe Emery College")
        else:
            body = (f"Hello,\n\nAn update on your application {application.reference}: "
                    f"status is now {status}.\n\nSign in to your applicant portal for details.\n\n"
                    "The Emery College")
        send_mail(user.email, f"Application update: {status.title()} — {application.reference}", body)
    except Exception as exc:
        print(f"[mail:error] status email failed for application {application.id}: {exc}")

@review.get("/document/<int:doc_id>")
@login_required
@admissions_only
def document(doc_id):
    doc = db.get_or_404(Document, doc_id)
    return send_from_directory(current_app.config["UPLOAD_DIR"], doc.stored_name,
                               as_attachment=True,
                               download_name=f"{doc.application.reference}_{doc.kind}."
                                             f"{doc.stored_name.rsplit('.', 1)[1]}")

@review.cli.command("create-staff")
@click.argument("email")
@click.argument("role", type=click.Choice(["system_admin", "registry", "school_registry", "committee", "lecturer", "school_teacher", "finance", "human_resources"]))
@click.password_option()
def create_staff(email, role, password):
    if len(password) < 12:
        raise click.ClickException("Use at least 12 characters.")
    email = email.strip().lower()
    if Staff.query.filter_by(email=email).first():
        raise click.ClickException("That account already exists.")
    db.session.add(Staff(email=email, role=role,
                         password_hash=generate_password_hash(password)))
    db.session.commit()
    click.echo("Staff account created.")


@review.get("/profile")
@login_required
def profile():
    """Read-only view of the signed-in staff member's HR profile."""
    from central_admin import StaffProfile
    return render_template("staff/profile.html", member=g.staff,
                           profile=db.session.get(StaffProfile, g.staff.id))


@review.post("/profile/photo")
@login_required
def profile_photo():
    from learning import store
    upload = request.files.get("photo")
    name = store(upload) if upload and upload.filename else None
    if not name or not name.lower().endswith((".jpg", ".png")):
        flash("Please upload a passport photograph as a JPG or PNG image.", "error")
        return redirect(url_for("review.profile"))
    old = g.staff.photo_name
    g.staff.photo_name = name
    db.session.commit()
    if old:
        old_path = os.path.join(current_app.config["UPLOAD_DIR"], old)
        if os.path.exists(old_path):
            os.remove(old_path)
    flash("Photograph updated.")
    return redirect(url_for("review.profile"))


@review.get("/profile/photo")
@login_required
def staff_photo():
    if not g.staff.photo_name:
        abort(404)
    return send_file(os.path.join(current_app.config["UPLOAD_DIR"], g.staff.photo_name))

STAFF_ROLE_LABELS = {
    "system_admin": "System Admin",
    "human_resources": "Human Resources",
    "registry": "College Registry",
    "school_registry": "School Registry",
    "committee": "Admissions Committee",
    "lecturer": "College Lecturer",
    "school_teacher": "School Teacher",
    "finance": "Finance",
}
DIRECTORY_ROLES = {"registry", "school_registry", "committee", "lecturer",
                   "school_teacher", "finance"}
TEACHING_ROLES = {"lecturer", "school_teacher"}


def _profile_start_date(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _directory_data():
    """Load staff grouped into teaching and non-teaching with profile context."""
    from central_admin import StaffProfile
    from learning import TeachingAssignment
    from school_system import SchoolTeacherProfile, SchoolTeacherAssignment
    members = Staff.query.order_by(Staff.email).all()
    hr_profiles = {p.staff_id: p for p in StaffProfile.query.all()}
    teacher_profiles = {p.staff_id: p for p in SchoolTeacherProfile.query.all()}
    college_load, lecturer_modules = {}, {}
    for a in TeachingAssignment.query.all():
        college_load[a.staff_id] = college_load.get(a.staff_id, 0) + 1
        if a.module:
            lecturer_modules.setdefault(a.staff_id, []).append(a.module.code)
    school_load = {}
    for a in SchoolTeacherAssignment.query.all():
        school_load[a.staff_id] = school_load.get(a.staff_id, 0) + 1
    return {
        "teaching": [m for m in members if m.role in TEACHING_ROLES],
        "non_teaching": [m for m in members if m.role not in TEACHING_ROLES],
        "hr_profiles": hr_profiles, "teacher_profiles": teacher_profiles,
        "college_load": college_load, "school_load": school_load,
        "lecturer_modules": lecturer_modules,
    }


@review.get("/directory")
@login_required
def directory():
    """Staff directory hub — links to the teaching and non-teaching lists."""
    data = _directory_data()
    return render_template("staff/directory.html",
        teaching_count=len(data["teaching"]),
        non_teaching_count=len(data["non_teaching"]),
        role_labels=STAFF_ROLE_LABELS,
        can_manage=g.staff.role in {"registry", "system_admin"})


@review.get("/directory/teaching")
@login_required
def directory_teaching():
    from models import paginate_list
    data = _directory_data()
    members, page, pages, total = paginate_list(
        data["teaching"], request.args.get("page", 1, type=int))
    return render_template("staff/directory_list.html", kind="teaching",
        members=members, non_teaching_count=len(data["non_teaching"]),
        page=page, pages=pages, total=total,
        page_link=page_url("review.directory_teaching"),
        **{k: data[k] for k in ("hr_profiles", "teacher_profiles", "college_load",
                                "school_load", "lecturer_modules")},
        role_labels=STAFF_ROLE_LABELS)


@review.get("/directory/non-teaching")
@login_required
def directory_non_teaching():
    from models import paginate_list
    data = _directory_data()
    members, page, pages, total = paginate_list(
        data["non_teaching"], request.args.get("page", 1, type=int))
    return render_template("staff/directory_list.html", kind="non_teaching",
        members=members,
        page=page, pages=pages, total=total,
        page_link=page_url("review.directory_non_teaching"),
        **{k: data[k] for k in ("hr_profiles", "teacher_profiles", "college_load",
                                "school_load", "lecturer_modules")},
        role_labels=STAFF_ROLE_LABELS)


@review.post("/directory/add")
@login_required
def directory_add_staff():
    """Create a staff account together with its HR or school-teacher profile."""
    if g.staff.role not in {"registry", "system_admin"}:
        abort(403)
    from central_admin import StaffProfile
    from school_system import SchoolTeacherProfile
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    role = request.form.get("role", "")
    full_name = request.form.get("full_name", "").strip()[:160]
    if (not email or "@" not in email or len(email) > 254 or len(password) < 12
            or role not in DIRECTORY_ROLES or not full_name):
        flash("Enter a valid email, full name, a password of at least 12 "
              "characters and a valid role.", "error")
    elif Staff.query.filter_by(email=email).first():
        flash("A staff account with that email already exists.", "error")
    else:
        member = Staff(email=email, password_hash=generate_password_hash(password),
                       role=role, active=True)
        db.session.add(member)
        db.session.flush()
        fields = dict(
            full_name=full_name,
            employee_id=request.form.get("employee_id", "").strip()[:40] or None,
            phone=request.form.get("phone", "").strip()[:40] or None,
            rank=request.form.get("rank", "").strip()[:80] or None,
            department=request.form.get("department", "").strip()[:120] or None,
            designation=request.form.get("designation", "").strip()[:120] or None,
            employment_type=request.form.get("employment_type", "").strip()[:40] or None,
            start_date=_profile_start_date(request.form.get("start_date", "")),
            highest_qualification=request.form.get("highest_qualification", "").strip()[:160] or None,
            qualification_details=request.form.get("qualification_details", "").strip()[:300] or None)
        if role == "school_teacher":
            fields["full_name"] = full_name[:150]
            fields["phone"] = (fields["phone"] or "")[:30] or None
            fields["designation"] = (fields["designation"] or "")[:100] or None
            fields["qualifications"] = request.form.get("qualifications", "").strip()[:500] or None
            db.session.add(SchoolTeacherProfile(staff_id=member.id, **fields))
        else:
            db.session.add(StaffProfile(staff_id=member.id, **fields))
        record_audit("staff_account_created", "Staff", member.id,
                     {"email": email, "role": role, "full_name": full_name})
        db.session.commit()
        flash(f"{full_name} added as {STAFF_ROLE_LABELS[role]}.", "success")
    return redirect(url_for("review.directory"))


@review.get("/users")
@login_required
def staff_users():
    if g.staff.role != "registry":
        abort(403)
    members, page, pages, total = paginate(
        Staff.query.order_by(Staff.email), request.args.get("page", 1, type=int))
    return render_template("staff/users.html",
        staff_members=members, page=page, pages=pages, total=total,
        page_link=page_url("review.staff_users"))

@review.post("/users")
@login_required
def create_staff_user():
    if g.staff.role != "registry":
        abort(403)
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    role = request.form.get("role", "")
    if (not email or "@" not in email or len(email) > 254 or len(password) < 12
        or role not in {"registry", "school_registry", "committee", "lecturer", "school_teacher", "finance"}):
        flash("Enter a valid email, a password of at least 12 characters and a valid role.", "error")
    elif Staff.query.filter_by(email=email).first():
        flash("A staff account with that email already exists.", "error")
    else:
        member = Staff(email=email, password_hash=generate_password_hash(password),
                       role=role, active=True)
        db.session.add(member)
        db.session.flush()
        record_audit("staff_account_created", "Staff", member.id, {"email": email, "role": role})
        db.session.commit()
        flash("Staff account created.", "success")
    return redirect(url_for("review.staff_users"))

@review.post("/users/<int:staff_id>")
@login_required
def update_staff_user(staff_id):
    if g.staff.role != "registry":
        abort(403)
    member = db.get_or_404(Staff, staff_id)
    if member.id == g.staff.id:
        flash("You cannot change your own access here.", "error")
        return redirect(url_for("review.staff_users"))
    role = request.form.get("role", member.role)
    if role not in {"registry", "school_registry", "committee", "lecturer", "school_teacher", "finance"}:
        abort(400)
    new_password = request.form.get("new_password", "")
    if new_password and len(new_password) < 12:
        flash("A replacement password must contain at least 12 characters.", "error")
        return redirect(url_for("review.staff_users"))
    old_role, old_active = member.role, member.active
    member.role = role
    member.active = request.form.get("active") == "1"
    if new_password:
        member.password_hash = generate_password_hash(new_password)
        member.failed_logins = 0
        member.locked_until = None
    record_audit("staff_account_updated", "Staff", member.id, {
        "email": member.email, "old_role": old_role, "new_role": member.role,
        "old_active": old_active, "new_active": member.active,
        "password_reset": bool(new_password)
    })
    db.session.commit()
    flash("Staff account updated.", "success")
    return redirect(url_for("review.staff_users"))
