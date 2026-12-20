"""Applicant portal: accounts, applications, status, offers and documents."""
import os, re, secrets, time
from datetime import date, timedelta
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from admissions_models import Application
from models import db
from portal import digest
from review import DUMMY_HASH, Review, login_required, now

applicant = Blueprint("applicant", __name__)

class ApplicantUser(db.Model):
    """Portal account created before applying — email + password, like KNUST."""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    verified = db.Column(db.Boolean, nullable=False, default=False)
    code_hash = db.Column(db.String(64))   # email verification / password reset code
    code_expires = db.Column(db.DateTime)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

class ApplicantAccount(db.Model):
    application_id = db.Column(db.ForeignKey("application.id"), primary_key=True)
    password_hash = db.Column(db.String(255))
    code_hash = db.Column(db.String(64))
    code_expires = db.Column(db.DateTime)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)

class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.ForeignKey("application.id"), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    document = db.Column(db.String(20))  # kind of document to replace
    done = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

def by_reference(reference):
    found = Application.query.filter_by(reference=reference.strip().upper()).first()
    return found, db.session.get(ApplicantAccount, found.id) if found else None

def sign_in(application_id):
    session.clear()
    session["applicant_id"] = application_id
    session["remember_me"] = request.form.get("remember_me") == "on"
    session["last_activity"] = time.time()
    session.permanent = True
    return redirect(url_for("applicant.dashboard"))

def current_user():
    uid = session.get("applicant_user_id")
    return db.session.get(ApplicantUser, uid) if uid else None

def user_applications(user):
    return (Application.query.filter_by(email=user.email)
            .order_by(Application.id.desc()).all())

def sign_in_user(user):
    session.clear()
    session["applicant_user_id"] = user.id
    session["remember_me"] = request.form.get("remember_me") == "on"
    session["last_activity"] = time.time()
    session.permanent = True
    return redirect(url_for("applicant.dashboard"))

def applicant_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user:
            g.application = user_applications(user)[0] if user_applications(user) else None
            if not g.application:
                return redirect(url_for("applicant.dashboard"))
        else:
            g.application = db.session.get(Application, session.get("applicant_id") or 0)
            if not g.application:
                return redirect(url_for("applicant.login"))
        return view(*args, **kwargs)
    return wrapped

@applicant.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response

@applicant.post("/applicant/set-password")
def set_password():
    """Only for the browser that has just submitted the application."""
    found, account = by_reference(session.get("new_application", ""))
    password = request.form.get("password", "")
    if not found or account:
        abort(403)
    if len(password) < 10:
        abort(400)
    db.session.add(ApplicantAccount(application_id=found.id,
                                    password_hash=generate_password_hash(password)))
    db.session.commit()
    return sign_in(found.id)

def account_candidates(ident):
    """Resolve an email address or reference to (application, account) pairs."""
    ident = ident.strip()
    if "@" in ident:
        apps = Application.query.filter_by(email=ident.lower()).all()
        return [(a, db.session.get(ApplicantAccount, a.id)) for a in apps]
    found, account = by_reference(ident)
    return [(found, account)] if found else []

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def issue_email_code(user):
    """Generate a 6-digit code, store its hash, email it. Returns the code."""
    code = f"{secrets.randbelow(900000) + 100000:06d}"
    user.code_hash = digest(code)
    user.code_expires = now() + timedelta(hours=24)
    db.session.commit()
    return code

def code_matches(user, code):
    return (user.code_hash and user.code_expires > now()
            and secrets.compare_digest(user.code_hash, digest(code.strip())))

def mail_code(user, code, purpose):
    from mailer import send_mail
    if purpose == "verify":
        subject = "Verify your The Emery College applicant account"
        body = (f"Hello,\n\nYour verification code is {code}. "
                "It expires in 24 hours.\n\nThe Emery College")
    else:
        subject = "Reset your The Emery College applicant password"
        body = (f"Hello,\n\nYour password reset code is {code}. "
                "It expires in 24 hours. If you did not request this, ignore this email.\n\nThe Emery College")
    send_mail(user.email, subject, body)

@applicant.route("/applicant/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("applicant.dashboard"))
    nxt = request.values.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not EMAIL_RE.match(email):
            flash("Enter a valid email address.")
        elif len(password) < 10:
            flash("Password must be at least 10 characters.")
        elif password != request.form.get("confirm", ""):
            flash("Passwords do not match.")
        elif ApplicantUser.query.filter_by(email=email).first():
            flash("An account with this email already exists. Sign in instead.")
        else:
            user = ApplicantUser(email=email,
                                 password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            code = issue_email_code(user)
            try:
                mail_code(user, code, "verify")
            except Exception:
                flash("Your account was created but the verification email could not be sent. Use 'Resend code' on the next page.")
            session.clear()
            session["applicant_user_id"] = user.id
            session.permanent = True
            return redirect(url_for("applicant.verify", next=nxt))
    return render_template("applicant/register.html", next=nxt)

@applicant.route("/applicant/verify", methods=["GET", "POST"])
def verify():
    user = current_user()
    if not user:
        return redirect(url_for("applicant.login"))
    if user.verified:
        return redirect(url_for("applicant.dashboard"))
    nxt = request.values.get("next", "")
    if request.method == "POST":
        if request.form.get("resend"):
            code = issue_email_code(user)
            try:
                mail_code(user, code, "verify")
                flash("A new verification code has been sent to your email.")
            except Exception:
                flash("The email could not be sent. Try again later.")
        elif code_matches(user, request.form.get("code", "")):
            user.verified = True
            user.code_hash = user.code_expires = None
            db.session.commit()
            flash("Email verified. You can now apply.")
            if nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("applicant.dashboard"))
        else:
            flash("That code is incorrect or has expired.")
    return render_template("applicant/verify.html", email=user.email, next=nxt)

@applicant.route("/applicant/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = ApplicantUser.query.filter_by(email=email).first()
        if user:
            code = issue_email_code(user)
            try:
                mail_code(user, code, "reset")
            except Exception:
                pass
        flash("If an account exists for that email, a reset code has been sent.")
        return redirect(url_for("applicant.reset", email=email))
    return render_template("applicant/forgot.html")

@applicant.route("/applicant/reset", methods=["GET", "POST"])
def reset():
    email = request.values.get("email", "").strip().lower()
    user = ApplicantUser.query.filter_by(email=email).first()
    if request.method == "POST":
        password = request.form.get("password", "")
        if not user or not code_matches(user, request.form.get("code", "")):
            flash("The code is incorrect or has expired.")
        elif len(password) < 10:
            flash("Password must be at least 10 characters.")
        elif password != request.form.get("confirm", ""):
            flash("Passwords do not match.")
        else:
            user.password_hash = generate_password_hash(password)
            user.code_hash = user.code_expires = user.locked_until = None
            user.failed_logins = 0
            db.session.commit()
            flash("Password updated. Please sign in.")
            return redirect(url_for("applicant.login"))
    return render_template("applicant/reset.html", email=email)

@applicant.route("/applicant/login", methods=["GET", "POST"])
def login():
    if current_user() or session.get("applicant_id"):
        return redirect(url_for("applicant.dashboard"))
    if request.method == "POST":
        ident = request.form.get("email") or request.form.get("reference") or ""
        password = request.form.get("password", "")
        if "@" in ident:
            user = ApplicantUser.query.filter_by(email=ident.strip().lower()).first()
            if user:
                locked = user.locked_until and user.locked_until > now()
                valid = check_password_hash(user.password_hash, password)
                if valid and not locked:
                    user.failed_logins = 0
                    db.session.commit()
                    return sign_in_user(user)
                if not locked:
                    user.failed_logins += 1
                    if user.failed_logins >= 5:
                        user.failed_logins, user.locked_until = 0, now() + timedelta(minutes=15)
                    db.session.commit()
                flash("Sign-in failed. After several attempts, wait 15 minutes.")
                return render_template("applicant/login.html")
        for application, account in account_candidates(ident):
            if not account or not account.password_hash:
                continue
            locked = account.locked_until and account.locked_until > now()
            valid = check_password_hash(account.password_hash, password)
            if valid and not locked:
                account.failed_logins = 0
                db.session.commit()
                return sign_in(application.id)
            if not locked:
                account.failed_logins += 1
                if account.failed_logins >= 5:
                    account.failed_logins, account.locked_until = 0, now() + timedelta(minutes=15)
                db.session.commit()
        flash("Sign-in failed. After several attempts, wait 15 minutes.")
    return render_template("applicant/login.html")

@applicant.post("/applicant/logout")
def logout():
    session.clear()
    return redirect(url_for("applicant.login"))

@applicant.get("/applicant/")
def dashboard():
    user = current_user()
    if user and not user.verified:
        return render_template("applicant/verify.html", email=user.email, next="")
    if user:
        apps = user_applications(user)
        if not apps:
            return render_template("applicant/start.html", user_email=user.email)
        selected_id = request.args.get("application", type=int)
        a = next((item for item in apps if item.id == selected_id), apps[0])
    else:
        a = db.session.get(Application, session.get("applicant_id") or 0)
        apps = [a] if a else []
        if not a:
            return redirect(url_for("applicant.login"))
    reviews = Review.query.filter_by(application_id=a.id).order_by(Review.created_at).all()
    dates = {r.action: r.created_at for r in reviews}
    decision_date = next((r.created_at for r in reversed(reviews)
                          if r.action in ("offered", "declined")), None)
    steps = [("Application submitted", True, a.created_at)]
    decided = a.status not in ("submitted", "under_review")
    first_review = min(dates.values()) if dates else None
    steps.append(("Review", decided, first_review))
    steps.append(("Decision made", decided, decision_date))
    notices = Notice.query.filter_by(application_id=a.id).order_by(Notice.id.desc()).all()
    from central_admin import admissions_release_date, offer_released
    release_date = admissions_release_date()
    return render_template("applicant/dashboard.html", a=a, apps=apps, steps=steps, notices=notices,
                           user_email=(user.email if user else a.email),
                           release_date=release_date,
                           offer_released=offer_released(a))

@applicant.post("/applicant/offer")
@applicant_required
def answer_offer():
    from central_admin import offer_released
    answer = {"accept": "accepted", "decline": "offer_declined"}.get(request.form.get("answer"))
    if not answer or g.application.status != "offered" or not offer_released(g.application):
        abort(400)
    g.application.status = answer
    g.application.responded_at = now()
    if answer == "accepted":
        from portal import create_student_from_application
        try:
            create_student_from_application(g.application)
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc))
            return redirect(url_for("applicant.dashboard"))
    db.session.commit()
    if answer == "accepted":
        try:
            from mailer import send_mail
            send_mail(g.application.email.strip().lower(),
                      f"Admission confirmed - {g.application.reference}",
                      f"Hello {g.application.full_name},\n\n"
                      f"Congratulations! Your acceptance of the offer for "
                      f"{g.application.programme_code} ({g.application.intake_label} intake) "
                      f"has been recorded under reference {g.application.reference}.\n\n"
                      "Log in to your applicant portal to download your admission "
                      "letter and follow the next steps.\n\nThe Emery College")
        except Exception:
            pass
    return redirect(url_for("applicant.dashboard"))

@applicant.get("/applicant/admission-letter")
@applicant_required
def admission_letter():
    """Printable admission letter for an accepted applicant."""
    a = g.application
    if a.status != "accepted":
        abort(404)
    from central_admin import InstitutionalSetting
    institution = "The Emery College"
    row = db.session.get(InstitutionalSetting, "institution_name")
    if row and row.value.strip():
        institution = row.value.strip()
    from models import Programme, Student
    from portal import StudentAccount
    programme = Programme.query.filter_by(code=a.programme_code).first()
    account_row = StudentAccount.query.filter_by(application_id=a.id).first()
    student = db.session.get(Student, account_row.student_id) if account_row else None
    from college_academics import AcademicYear
    year = AcademicYear.query.filter_by(is_current=True).first()
    return render_template("applicant/admission_letter.html",
        a=a, institution=institution, programme=programme, student=student,
        academic_year=year,
        letter_date=(a.responded_at.date() if a.responded_at else date.today()))

@applicant.get("/applicant/application/<int:app_id>/print")
def print_application(app_id):
    """Printable proof-of-application document for the signed-in applicant."""
    a = db.get_or_404(Application, app_id)
    user = current_user()
    owned = (user and any(x.id == app_id for x in user_applications(user))) \
        or session.get("applicant_id") == app_id
    if not owned:
        abort(403)
    from central_admin import InstitutionalSetting
    institution = "The Emery College"
    row = db.session.get(InstitutionalSetting, "institution_name")
    if row and row.value.strip():
        institution = row.value.strip()
    from models import Programme
    programme = Programme.query.filter_by(code=a.programme_code).first()
    doc_labels = {"photo": "Passport photograph", "certificate": "Certificate or results slip",
                  "national_id": "National ID", "prior_learning": "Prior learning evidence"}
    return render_template("applicant/application_print.html",
                           a=a, institution=institution, programme=programme,
                           doc_labels=doc_labels)


@applicant.post("/applicant/notice/<int:notice_id>/upload")
@applicant_required
def replace_document(notice_id):
    from app import file_extension  # imported here to avoid a circular import
    notice = db.get_or_404(Notice, notice_id)
    if notice.application_id != g.application.id or notice.done or not notice.document:
        abort(404)
    upload = request.files.get("file")
    extension = file_extension(upload) if upload else None
    if not extension:
        flash("Upload a PDF, JPG or PNG file.")
        return redirect(url_for("applicant.dashboard"))
    doc = next(d for d in g.application.documents if d.kind == notice.document)
    folder = current_app.config["UPLOAD_DIR"]
    old, doc.stored_name = doc.stored_name, secrets.token_hex(16) + extension
    upload.save(os.path.join(folder, doc.stored_name))
    notice.done = True
    db.session.commit()
    if os.path.exists(os.path.join(folder, old)):
        os.remove(os.path.join(folder, old))
    flash("Document received.")
    return redirect(url_for("applicant.dashboard"))

# ---------- Registry ----------
def registry_application(app_id):
    if g.staff.role != "registry":
        abort(403)
    return db.get_or_404(Application, app_id)

@applicant.post("/staff/application/<int:app_id>/notice")
@login_required
def send_notice(app_id):
    application = registry_application(app_id)
    message = request.form.get("message", "").strip()[:500]
    kind = request.form.get("document") or None
    if not message or (kind and kind not in {d.kind for d in application.documents}):
        abort(400)
    db.session.add(Notice(application_id=app_id, message=message, document=kind))
    db.session.commit()
    flash("Message added to the applicant portal. No email was sent.")
    return redirect(url_for("review.detail", app_id=app_id))
