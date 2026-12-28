"""Student portal: registration, marks, approval, printable class registers and sign-off."""
import hashlib, os, random, secrets, time
from datetime import datetime, timedelta
from functools import wraps

from sqlalchemy import or_
from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import grading
from academic_records import latest_attempts, latest_approved_attempts, earned_credits
from admissions_models import Application
from models import (db, Competency, Enrolment, Module, Programme, ProgrammeModule,
                    SignOff, Student, StudentLifecycleEvent, paginate, paginate_list,
                    page_url, record_audit)
from review import DUMMY_HASH, login_required, now
from finance import account as fee_account
from learning import (Post, Quiz, QuizAttempt, QuizQuestion, Submission, Teaching,
                      enrolled, send, store, teaches)
from seed import seed

portal = Blueprint("portal", __name__, cli_group=None)
lms = Blueprint("lms", __name__, url_prefix="/lms")

class StudentAccount(db.Model):
    student_id = db.Column(db.ForeignKey("student.id"), primary_key=True)
    application_id = db.Column(db.ForeignKey("application.id"), unique=True, nullable=False)
    email = db.Column(db.String(254), nullable=False)
    password_hash = db.Column(db.String(255))
    code_hash = db.Column(db.String(64))  # one-time activation code
    code_expires = db.Column(db.DateTime)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)

class TranscriptRequest(db.Model):
    """Student request for an official transcript; Registry issues it."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False)
    status = db.Column(db.String(12), nullable=False, default="pending")  # pending, issued
    note = db.Column(db.String(300))
    reference = db.Column(db.String(40), unique=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    issued_at = db.Column(db.DateTime)

class StudentSupportRequest(db.Model):
    __tablename__ = "student_support_request"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    subject = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="open")
    staff_note = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now)
    student = db.relationship(Student)

@portal.cli.command("seed-curriculum")
def seed_command():
    seed()
    print("Curriculum loaded.")

def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()

def enrol(student, semester):
    modules = (Module.query.join(ProgrammeModule, ProgrammeModule.module_id == Module.id)
               .filter(ProgrammeModule.programme_id == student.programme_id,
                       Module.semester == semester))
    for module in modules:
        if not Enrolment.query.filter_by(student_id=student.id, module_id=module.id).first():
            db.session.add(Enrolment(student_id=student.id, module_id=module.id))

def record(student):
    """Enrolments, plus GPA from approved results only."""
    rows = (db.session.query(Enrolment, Module).join(Module, Enrolment.module_id == Module.id)
            .filter(Enrolment.student_id == student.id).order_by(Enrolment.term_id, Module.semester, Module.code, Enrolment.attempt).all())
    # Use only the latest attempt for each module in GPA and earned-credit totals.
    # Earlier attempts remain visible in the academic record for transparency.
    latest = latest_approved_attempts(rows)
    grade_points = {letter: grading.Decimal(point) for _mark, letter, point in grading.SCALE}
    done = [(m.credits, grade_points[e.grade], e.grade)
            for e, m in latest if e.grade in grade_points]
    cgpa = grading.gpa([(c, grading.Decimal(p)) for c, p, _ in done])
    passed = sum(c for c, _, letter in done if letter != "F")
    return rows, cgpa, passed

def competencies(student):
    signed = {s.competency_id: s for s in SignOff.query.filter_by(student_id=student.id)}
    return [(c, signed.get(c.id))
            for c in Competency.query.filter_by(programme_id=student.programme_id)]

def require(*roles):
    if g.staff.role not in roles:
        abort(403)

# ---------- Staff ----------
def create_student_from_application(application):
    """Idempotently convert an accepted College application into its student record."""
    existing = StudentAccount.query.filter_by(application_id=application.id).first()
    if existing:
        return db.session.get(Student, existing.student_id), False
    if application.status != "accepted":
        return None, False
    programme = Programme.query.filter_by(code=application.programme_code).first()
    if not programme:
        raise ValueError("The applicant's programme is not configured in the College register.")
    student = Student(index_number=f"PENDING-{application.id}", full_name=application.full_name,
        programme_id=programme.id, intake_year=application.intake_year,
        intake=application.intake or f"{application.intake_year}-09",
        phone=application.phone,
        status="active")
    db.session.add(student)
    db.session.flush()
    student.index_number = f"EC{student.intake_year % 100:02d}{student.id:04d}"
    db.session.add(StudentAccount(student_id=student.id, application_id=application.id,
        email=application.email))
    db.session.add(StudentLifecycleEvent(student_id=student.id, event_type="admitted",
        old_value=None, new_value="active", note=f"Converted from application {application.reference}"))
    record_audit("student_record_created_from_admission", "Student", student.id,
        {"application_id": application.id, "application_reference": application.reference})
    return student, True

@portal.post("/staff/register/<int:app_id>")
@login_required
def register(app_id):
    require("registry")
    application = db.get_or_404(Application, app_id)
    try:
        student, created = create_student_from_application(application)
        if not student:
            abort(400)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback(); flash(str(exc)); return redirect(url_for("review.detail", app_id=app_id))
    flash("Student record created." if created else "This applicant is already registered.")
    return redirect(url_for("portal.staff_student", student_id=student.id))

@portal.get("/staff/students")
@login_required
def students():
    require("registry", "committee", "lecturer")
    from admissions_models import intake_label
    q = request.args.get("q", "").strip()[:100]
    status = request.args.get("status", "").strip()
    intake = request.args.get("intake", "").strip()  # "2027-09" or legacy year "2027"
    programme_id = request.args.get("programme", type=int)
    filtered = bool(q or status or intake or programme_id
                    or request.args.get("all"))
    if not filtered and g.staff.role != "lecturer":
        from sqlalchemy import func
        programme_counts = dict(db.session.query(
            Student.programme_id, func.count(Student.id))
            .group_by(Student.programme_id).all())
        intake_rows = (db.session.query(Student.intake, func.count(Student.id))
                       .group_by(Student.intake).all())
        intakes = sorted(
            ((k or "", intake_label(k) if k else "Unspecified", v)
             for k, v in intake_rows if k),
            key=lambda x: x[0], reverse=True)
        status_counts = dict(db.session.query(
            Student.status, func.count(Student.id))
            .group_by(Student.status).all())
        from models import Department
        departments = Department.query.order_by(Department.name).all()
        all_programmes = Programme.query.order_by(Programme.code).all()
        dept_groups = [{'dept': d, 'programmes': [p for p in all_programmes
                        if p.department_id == d.id]} for d in departments]
        ungrouped = [p for p in all_programmes if not p.department_id]
        return render_template("portal/students_hub.html",
            total=Student.query.count(),
            dept_groups=dept_groups, ungrouped=ungrouped,
            programme_counts=programme_counts,
            intakes=intakes, status_counts=status_counts)
    query = Student.query
    if q:
        query = query.filter(or_(Student.full_name.ilike(f"%{q}%"),
            Student.index_number.ilike(f"%{q}%")))
    if status:
        query = query.filter(Student.status == status)
    if intake:
        if "-" in intake:
            query = query.filter(Student.intake == intake)
        else:
            query = query.filter(Student.intake_year == int(intake))
    if programme_id:
        query = query.filter(Student.programme_id == programme_id)
    page = request.args.get("page", 1, type=int)
    lecturer_course = None
    lecturer_courses = []
    if g.staff.role == "lecturer":
        from learning import TeachingAssignment
        taught_ids = {a.module_id for a in
                      TeachingAssignment.query.filter_by(staff_id=g.staff.id).all()
                      if teaches(g.staff.id, a.module_id)}
        course_ids = set()
        for mid in taught_ids:
            for e in Enrolment.query.filter_by(module_id=mid).all():
                st = db.session.get(Student, e.student_id)
                if st and teaches(g.staff.id, mid, term_id=e.term_id,
                                  intake_year=st.intake_year):
                    course_ids.add(mid)
                    break
        taught_modules = (Module.query.filter(Module.id.in_(course_ids))
                          .order_by(Module.code).all() if course_ids else [])
        for m in taught_modules:
            enrolled_ids = set()
            for e in Enrolment.query.filter_by(module_id=m.id).all():
                st = db.session.get(Student, e.student_id)
                if (st and st.id not in enrolled_ids
                        and (st.status or "active") not in ("graduated", "withdrawn")
                        and teaches(g.staff.id, m.id, term_id=e.term_id,
                                    intake_year=st.intake_year)):
                    enrolled_ids.add(st.id)
            lecturer_courses.append({"module": m, "count": len(enrolled_ids)})
        course_id = request.args.get("course", type=int)
        if not course_id:
            return render_template("portal/lecturer_courses.html",
                                   courses=lecturer_courses)
        if course_id not in {c["module"].id for c in lecturer_courses}:
            abort(403)
        lecturer_course = db.get_or_404(Module, course_id)
        by_student = {}
        for e in Enrolment.query.filter_by(module_id=course_id).all():
            st = db.session.get(Student, e.student_id)
            if not st or st.id in by_student:
                continue
            if not teaches(g.staff.id, course_id, term_id=e.term_id,
                           intake_year=st.intake_year):
                continue
            by_student[st.id] = st
        visible = list(by_student.values())
        # Alumni and withdrawn students stay hidden unless explicitly requested.
        if status:
            visible = [s for s in visible if (s.status or "active") == status]
        else:
            visible = [s for s in visible
                       if (s.status or "active") not in ("graduated", "withdrawn")]
        if q:
            visible = [s for s in visible
                       if q.lower() in s.full_name.lower()
                       or q.lower() in s.index_number.lower()]
        if intake:
            if "-" in intake:
                visible = [s for s in visible if s.intake == intake]
            else:
                visible = [s for s in visible if s.intake_year == int(intake)]
        if programme_id:
            visible = [s for s in visible if s.programme_id == programme_id]
        visible.sort(key=lambda s: s.index_number)
        students_list, page, pages, total = paginate_list(visible, page)
    else:
        students_list, page, pages, total = paginate(
            query.order_by(Student.index_number), page)
    return render_template("portal/students.html", students=students_list,
        q=q, status=status, intake=intake, programme=programme_id,
        programmes=Programme.query.order_by(Programme.name).all(),
        intake_options=sorted({
            (r.intake or f"{r.intake_year}-09"): intake_label(r.intake or f"{r.intake_year}-09")
            for r in db.session.query(Student.intake, Student.intake_year).all()}.items()),
        lecturer_course=lecturer_course, lecturer_courses=lecturer_courses,
        page=page, pages=pages, total=total,
        page_link=page_url("portal.students"))

@portal.post("/staff/students/<int:student_id>/profile")
@login_required
def update_student_profile(student_id):
    require("registry")
    student = db.get_or_404(Student, student_id)
    old = {"full_name": student.full_name, "phone": student.phone, "address": student.address}
    name = request.form.get("full_name", "").strip()[:150]
    phone = request.form.get("phone", "").strip()[:30]
    address = request.form.get("address", "").strip()[:250]
    if not name:
        flash("Student name is required.")
    else:
        student.full_name, student.phone, student.address = name, phone or None, address or None
        record_audit("student_profile_updated", "Student", student.id,
            {"before": old, "after": {"full_name": name, "phone": phone, "address": address}})
        db.session.commit(); flash("Student profile updated.")
    return redirect(url_for("portal.staff_student", student_id=student.id))

@portal.post("/staff/students/<int:student_id>/programme")
@login_required
def change_student_programme(student_id):
    require("registry")
    student = db.get_or_404(Student, student_id)
    programme = db.session.get(Programme, request.form.get("programme_id", type=int) or 0)
    note = request.form.get("note", "").strip()[:500]
    if not programme or not note:
        flash("Select a programme and provide a reason for the change.")
    else:
        old = student.programme_id
        student.programme_id = programme.id
        db.session.add(StudentLifecycleEvent(student_id=student.id, event_type="programme_change",
            old_value=str(old), new_value=str(programme.id), note=note, actor_staff_id=g.staff.id))
        record_audit("student_programme_changed", "Student", student.id,
            {"old_programme_id": old, "new_programme_id": programme.id, "note": note})
        db.session.commit(); flash("Student programme updated.")
    return redirect(url_for("portal.staff_student", student_id=student.id))

@portal.post("/staff/students/<int:student_id>/status")
@login_required
def change_student_status(student_id):
    require("registry")
    student = db.get_or_404(Student, student_id)
    status = request.form.get("status", "")
    note = request.form.get("note", "").strip()[:500]
    allowed = {"active", "deferred", "withdrawn", "graduated"}
    if status not in allowed or not note:
        flash("Choose a valid student status and provide a reason.")
    elif status == "graduated":
        from college_academics import GraduationReview
        clearance = GraduationReview.query.filter_by(student_id=student.id).first()
        if not clearance or clearance.status != "board_approved":
            flash("Graduation status can only be recorded after the graduation review has Board approval.")
            return redirect(url_for("portal.staff_student", student_id=student.id))
    if status in allowed and note and (status != "graduated" or (clearance and clearance.status == "board_approved")):
        old = student.status or "active"
        student.status, student.status_note = status, note
        from datetime import datetime
        student.status_changed_at = datetime.utcnow()
        db.session.add(StudentLifecycleEvent(student_id=student.id, event_type="status_change",
            old_value=old, new_value=status, note=note, actor_staff_id=g.staff.id))
        record_audit("student_status_changed", "Student", student.id,
            {"old_status": old, "new_status": status, "note": note})
        db.session.commit(); flash(f"Student status changed to {status}.")
    return redirect(url_for("portal.staff_student", student_id=student.id))

@portal.get("/staff/students/<int:student_id>")
@login_required
def staff_student(student_id):
    require("registry", "committee", "lecturer")
    student = db.get_or_404(Student, student_id)
    rows, cgpa, passed = record(student)
    if g.staff.role == "lecturer":  # only their own modules
        rows = [(e, m) for e, m in rows if teaches(g.staff.id, m.id, term_id=e.term_id,
                 intake_year=student.intake_year)]
        if not rows:
            abort(403)
        cgpa = passed = None
    return render_template("portal/staff_student.html", s=student, rows=rows, cgpa=cgpa,
                           passed=passed, competencies=competencies(student),
                           programmes=Programme.query.order_by(Programme.name).all(),
                           weights=grading.WEIGHTS)

@portal.post("/staff/enrolment/<int:enrolment_id>")
@login_required
def update_enrolment(enrolment_id):
    entry = db.get_or_404(Enrolment, enrolment_id)
    module = db.session.get(Module, entry.module_id)
    action = request.form.get("action")
    back = redirect(url_for("portal.staff_student", student_id=entry.student_id))
    if action == "approve":  # records the Academic Board's approval
        require("registry")
        if entry.grade is None:
            flash("Enter marks first.")
        else:
            entry.approved_at = entry.approved_at or now()
            record_audit("result_approved_for_release", "Enrolment", entry.id, {
                "student_id": entry.student_id, "module_id": entry.module_id,
                "term_id": entry.term_id, "grade": entry.grade, "mark": entry.mark
            })
            db.session.commit()
        return back
    require("lecturer")
    if not teaches(g.staff.id, module.id, term_id=entry.term_id,
                   intake_year=db.session.get(Student, entry.student_id).intake_year):
        abort(403)
    if entry.approved_at:
        flash("Approved results cannot be changed here.")
        return back
    try:
        if action == "marks":
            scores = {k: int(request.form[k]) for k in grading.WEIGHTS[module.module_type]}
            if not all(0 <= v <= 100 for v in scores.values()):
                raise ValueError
            entry.mark = grading.overall_mark(module.module_type, scores)
            entry.grade = grading.grade(
                entry.mark, scores["practical"] if module.has_practical else None)[0]
        else:
            abort(400)
    except (KeyError, ValueError):
        flash("Check the numbers entered.")
        return back
    record_audit("result_marks_recorded", "Enrolment", entry.id, {
        "student_id": entry.student_id, "module_id": entry.module_id,
        "term_id": entry.term_id, "grade": entry.grade, "mark": entry.mark
    })
    db.session.commit()
    return back

@portal.get("/staff/modules/<int:module_id>/attendance-sheet")
@login_required
def attendance_sheet(module_id):
    """Print a blank physical sign-in register; attendance is not marked in the portal."""
    require("registry", "lecturer")
    module = db.get_or_404(Module, module_id)
    if g.staff.role == "lecturer" and not teaches(g.staff.id, module.id):
        abort(403)
    rows = (db.session.query(Enrolment, Student)
            .join(Student, Enrolment.student_id == Student.id)
            .filter(Enrolment.module_id == module.id, Enrolment.exempted.is_(False))
            .order_by(Student.index_number).all())
    if g.staff.role == "lecturer":
        rows = [(entry, student) for entry, student in rows if teaches(
            g.staff.id, module.id, term_id=entry.term_id, intake_year=student.intake_year)]
    return render_template("portal/attendance_sheet.html", module=module, rows=rows,
                           session_date=request.args.get("date", ""),
                           session_time=request.args.get("time", ""),
                           venue=request.args.get("venue", ""))

@portal.post("/staff/students/<int:student_id>/signoff/<int:competency_id>")
@login_required
def sign_off(student_id, competency_id):
    require("lecturer")
    student = db.get_or_404(Student, student_id)
    competency = db.get_or_404(Competency, competency_id)
    if competency.programme_id != student.programme_id:
        abort(400)
    if not any(teaches(g.staff.id, e.module_id, term_id=e.term_id,
                       intake_year=student.intake_year)
               for e in Enrolment.query.filter_by(student_id=student_id)):
        abort(403)
    if not db.session.get(SignOff, (student_id, competency_id)):
        db.session.add(SignOff(student_id=student_id, competency_id=competency_id,
                               assessor_name=g.staff.email, signed_at=now()))
        record_audit("competency_signed_off", "SignOff", f"{student_id}:{competency_id}",
                     {"student_id": student_id, "competency_id": competency_id})
        db.session.commit()
    return redirect(url_for("portal.staff_student", student_id=student_id))

# ---------- Student ----------
def student_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.student = db.session.get(Student, session.get("student_id") or 0)
        if not g.student or (g.student.status or "active") in ("withdrawn", "graduated"):
            session.pop("student_id", None)
            flash("This student account is not active for portal access. Contact Registry if you need assistance.")
            return redirect(url_for("portal.login"))
        return view(*args, **kwargs)
    return wrapped

@portal.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response

def issue_student_code(account):
    import secrets as _secrets
    code = f"{_secrets.randbelow(900000) + 100000:06d}"
    account.code_hash = digest(code)
    account.code_expires = now() + timedelta(hours=24)
    db.session.commit()
    return code

def student_by_credentials(index_number, email):
    """Find a student account by index number + the email on file."""
    student = Student.query.filter_by(
        index_number=index_number.strip().upper()).first()
    if not student:
        return None, None
    account = db.session.get(StudentAccount, student.id)
    if not account or account.email.lower() != email.strip().lower():
        return None, None
    return student, account

# ---------- Transcripts (registry) ----------
@portal.get("/staff/transcripts")
@login_required
def transcripts():
    require("registry")
    query = (db.session.query(TranscriptRequest, Student)
             .join(Student, TranscriptRequest.student_id == Student.id)
             .order_by(TranscriptRequest.id.desc()))
    rows, page, pages, total = paginate(query, request.args.get("page", 1, type=int))
    return render_template("portal/transcripts.html", rows=rows,
                           page=page, pages=pages, total=total,
                           page_link=page_url("portal.transcripts"))

@portal.post("/staff/transcript/<int:req_id>/verify")
@login_required
def verify_transcript(req_id):
    require("registry")
    req = db.get_or_404(TranscriptRequest, req_id)
    if req.status == "pending":
        req.status = "verified"
        record_audit("transcript_request_verified", "TranscriptRequest", req.id,
            {"student_id": req.student_id})
        db.session.commit()
        flash("Transcript request verified. It is ready for approval and issue.")
    return redirect(url_for("portal.transcripts"))

@portal.post("/staff/transcript/<int:req_id>/issue")
@login_required
def issue_transcript(req_id):
    require("registry")
    req = db.get_or_404(TranscriptRequest, req_id)
    if req.status == "verified":
        import secrets
        req.status, req.issued_at = "issued", now()
        req.reference = req.reference or f"EM-TR-{now().year}-{secrets.token_hex(4).upper()}"
        record_audit("transcript_request_issued", "TranscriptRequest", req.id,
            {"student_id": req.student_id, "reference": req.reference})
        db.session.commit()
        flash("Verified transcript approved and marked as issued.")
    elif req.status == "pending":
        flash("Verify the transcript request before issuing it.")
    return redirect(url_for("portal.transcripts"))

@portal.get("/staff/transcript/<int:req_id>/print")
@login_required
def print_transcript(req_id):
    require("registry")
    req = db.get_or_404(TranscriptRequest, req_id)
    student = db.get_or_404(Student, req.student_id)
    rows, cgpa, passed = record(student)
    latest = latest_attempts(rows)
    programme = db.session.get(Programme, student.programme_id)
    record_audit("official_transcript_viewed_for_print", "TranscriptRequest", req.id, {"student_id": student.id})
    db.session.commit()
    return render_template("portal/transcript_print.html", request_record=req, student=student,
                           programme=programme, rows=latest, cgpa=cgpa, passed=passed)

@portal.route("/portal/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        student, account = student_by_credentials(
            request.form.get("index_number", ""), request.form.get("email", ""))
        if account:
            code = issue_student_code(account)
            from mailer import send_mail
            try:
                send_mail(account.email, "Reset your The Emery College student password",
                          f"Hello,\n\nYour password reset code is {code}. "
                          "It expires in 24 hours. If you did not request this, ignore this email.\n\nThe Emery College")
            except Exception:
                pass
        flash("If those details match a student account, a reset code has been sent to the email on file.")
        return redirect(url_for("portal.reset",
                                index=request.form.get("index_number", "").strip().upper()))
    return render_template("portal/forgot.html")

@portal.route("/portal/reset", methods=["GET", "POST"])
def reset():
    index = request.values.get("index", "").strip().upper()
    student = Student.query.filter_by(index_number=index).first() if index else None
    account = db.session.get(StudentAccount, student.id) if student else None
    if request.method == "POST":
        password = request.form.get("password", "")
        if len(password) < 10:
            flash("Use at least 10 characters.")
        elif (account and account.code_hash and account.code_expires > now()
              and secrets.compare_digest(account.code_hash,
                                         digest(request.form.get("code", "").strip()))):
            account.password_hash = generate_password_hash(password)
            account.code_hash = account.code_expires = account.locked_until = None
            account.failed_logins = 0
            db.session.commit()
            flash("Password set. Please sign in.")
            return redirect(url_for("portal.login"))
        else:
            flash("The code is incorrect or has expired.")
    return render_template("portal/reset.html", index=index)

@portal.route("/portal/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next") or request.form.get("next")
    if session.get("student_id"):
        return redirect(next_url if next_url and next_url.startswith("/") and not next_url.startswith("//") else url_for("portal.dashboard"))
    if request.method == "POST":
        student = Student.query.filter_by(
            index_number=request.form.get("index_number", "").strip().upper()).first()
        account = db.session.get(StudentAccount, student.id) if student else None
        locked = account and account.locked_until and account.locked_until > now()
        valid = check_password_hash((account and account.password_hash) or DUMMY_HASH,
                                    request.form.get("password", ""))
        if account and student and (student.status or "active") in ("active", "deferred") and account.password_hash and valid and not locked:
            account.failed_logins = 0
            db.session.commit()
            session.clear()
            session["student_id"] = student.id
            session["remember_me"] = request.form.get("remember_me") == "on"
            session["last_activity"] = time.time()
            session.permanent = True
            safe_next = next_url if next_url and next_url.startswith("/") and not next_url.startswith("//") else url_for("portal.dashboard")
            return redirect(safe_next)
        if account and not locked:
            account.failed_logins += 1
            if account.failed_logins >= 5:
                account.failed_logins, account.locked_until = 0, now() + timedelta(minutes=15)
            db.session.commit()
        flash("Sign-in failed. After several attempts, wait 15 minutes.")
    return render_template("portal/login.html", next_url=next_url)

@portal.post("/portal/logout")
def logout():
    session.clear()
    return redirect(url_for("portal.login"))

def portal_context():
    return {"s": g.student,
            "programme": Programme.query.get(g.student.programme_id)}

@portal.get("/portal/")
@student_required
def dashboard():
    rows, cgpa, passed = record(g.student)
    return render_template("portal/dashboard.html", rows=rows,
                           **portal_context(),
                           competencies=competencies(g.student),
                           semester=next_semester(g.student),
                           notices=Post.query.filter(Post.kind == "announcement", or_(
                               Post.module_id.is_(None),
                               Post.module_id.in_([m.id for _, m in rows])))
                           .order_by(Post.id.desc()).limit(6).all())

@portal.get("/portal/modules")
@student_required
def modules_page():
    return redirect(url_for("lms.dashboard"))

def _timetable_grid(student):
    """Weekly timetable grid: {day_of_week: {start_time: slot}} + sorted time rows."""
    from learning import ScheduleSlot
    rows, _, _ = record(student)
    module_ids = [m.id for _, m in rows]
    semesters = {m.semester for _, m in rows}
    slots = (ScheduleSlot.query.filter(ScheduleSlot.module_id.in_(module_ids or [0]))
             .filter(ScheduleSlot.semester.in_(semesters or [0]))
             .filter(or_(ScheduleSlot.intake_year.is_(None),
                            ScheduleSlot.intake_year == student.intake_year))
             .order_by(ScheduleSlot.day_of_week, ScheduleSlot.start_time).all())
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    by_day, time_rows = {}, set()
    for slot in slots:
        by_day.setdefault(slot.day_of_week, {})[slot.start_time] = slot
        time_rows.add((slot.start_time, slot.end_time))
    columns = list(range(6)) + ([6] if 6 in by_day else [])  # Mon–Sat, +Sun if used
    return {"slots": slots, "by_day": by_day,
            "columns": columns, "time_rows": sorted(time_rows),
            "day_names": day_names}


@portal.get("/portal/timetable")
@student_required
def timetable_page():
    grid = _timetable_grid(g.student)
    return render_template("portal/timetable.html", **grid, **portal_context())


@portal.get("/portal/timetable/print")
@student_required
def timetable_print():
    grid = _timetable_grid(g.student)
    return render_template("portal/timetable_print.html", generated=datetime.now().strftime("%d %b %Y"), **grid, **portal_context())

@portal.get("/portal/finance")
@student_required
def finance_page():
    """Financial information: overall balance, payment guidance, recent payments."""
    from college_academics import AcademicTerm
    from finance import FeeEntry, overall_position
    terms = AcademicTerm.query.join(AcademicTerm.year).order_by(AcademicTerm.start_date.desc()).all()
    accounts = {t.id: fee_account(g.student.id, t.semester, t.id) for t in terms}
    billed = sum(a["charged"] for a in accounts.values() if not a["waived"])
    paid = sum(a["paid"] for a in accounts.values())
    payments = (FeeEntry.query.filter_by(student_id=g.student.id, kind="payment")
                .order_by(FeeEntry.id.desc()).limit(6).all())
    return render_template("portal/finance.html",
                           terms=terms, accounts=accounts,
                           position=overall_position(g.student.id),
                           billed=billed, paid=paid, payments=payments,
                           has_entries=FeeEntry.query.filter_by(student_id=g.student.id).first() is not None,
                           semester=next_semester(g.student),
                           **portal_context())

@portal.get("/portal/fees")
@student_required
def fees_page():
    from college_academics import AcademicTerm
    terms = AcademicTerm.query.join(AcademicTerm.year).order_by(AcademicTerm.start_date.desc()).all()
    accounts = {t.id: fee_account(g.student.id, t.semester, t.id) for t in terms}
    legacy_accounts = {n: fee_account(g.student.id, n) for n in (1, 2)}
    return render_template("portal/fees.html", terms=terms, accounts=accounts,
                           legacy_accounts=legacy_accounts, semester=next_semester(g.student),
                           **portal_context())

@portal.get("/portal/profile")
@student_required
def profile():
    return render_template("portal/profile.html", transcript=latest_transcript(),
                           **portal_context())

@portal.post("/portal/profile")
@student_required
def profile_update():
    g.student.phone = request.form.get("phone", "").strip()[:30] or None
    g.student.address = request.form.get("address", "").strip()[:250] or None
    db.session.commit()
    flash("Profile updated.")
    return redirect(url_for("portal.profile"))

def latest_transcript():
    return (TranscriptRequest.query.filter_by(student_id=g.student.id)
            .order_by(TranscriptRequest.id.desc()).first())

@portal.post("/portal/transcript")
@student_required
def request_transcript():
    if TranscriptRequest.query.filter_by(student_id=g.student.id,
                                         status="pending").first():
        flash("You already have a transcript request being processed.")
    else:
        item = TranscriptRequest(student_id=g.student.id,
                                 note=request.form.get("note", "").strip()[:300] or None)
        db.session.add(item)
        db.session.flush()
        record_audit("transcript_requested", "TranscriptRequest", item.id, {"student_id": g.student.id}, actor_type="student")
        db.session.commit()
        flash("Transcript request submitted — the Registry will process it.")
    return redirect(url_for("portal.results"))

@portal.get("/portal/notices")
@student_required
def notices():
    rows, cgpa, passed = record(g.student)
    module_ids = [m.id for _, m in rows]
    items = (Post.query.filter(Post.kind == "announcement", or_(
                Post.module_id.is_(None), Post.module_id.in_(module_ids or [0])))
             .order_by(Post.id.desc()).all())
    labels = {None: "College-wide"}
    for _, m in rows:
        labels[m.id] = m.code
    return render_template("portal/notices.html", items=items, labels=labels,
                           **portal_context())

@portal.route("/portal/support", methods=["GET", "POST"])
@student_required
def support():
    if request.method == "POST":
        category = request.form.get("category", "").strip()[:40]
        subject = request.form.get("subject", "").strip()[:180]
        message = request.form.get("message", "").strip()[:5000]
        if category not in {"Academic", "Fees", "ICT", "Wellbeing", "Other"} or not subject or not message:
            flash("Choose a category and provide a subject and message.", "error")
        else:
            db.session.add(StudentSupportRequest(student_id=g.student.id, category=category,
                                                 subject=subject, message=message))
            db.session.commit()
            flash("Your support request has been submitted.", "success")
            return redirect(url_for("portal.support"))
    requests = StudentSupportRequest.query.filter_by(student_id=g.student.id).order_by(
        StudentSupportRequest.created_at.desc()).all()
    return render_template("portal/support.html", requests=requests, **portal_context())


@portal.get("/staff/support")
@login_required
def support_queue():
    require("registry")
    query = StudentSupportRequest.query.order_by(StudentSupportRequest.created_at.desc())
    requests, page, pages, total = paginate(query, request.args.get("page", 1, type=int))
    return render_template("portal/support_queue.html", requests=requests,
                           page=page, pages=pages, total=total,
                           page_link=page_url("portal.support_queue"))


@portal.post("/staff/support/<int:request_id>")
@login_required
def update_support_request(request_id):
    require("registry")
    row = db.get_or_404(StudentSupportRequest, request_id)
    status = request.form.get("status")
    if status not in {"open", "in_progress", "resolved", "closed"}:
        abort(400)
    row.status = status
    row.staff_note = request.form.get("staff_note", "").strip()[:500] or None
    row.updated_at = now()
    db.session.commit()
    flash("Support request updated.", "success")
    return redirect(url_for("portal.support_queue"))


@portal.post("/portal/profile/photo")
@student_required
def profile_photo():
    upload = request.files.get("photo")
    name = store(upload) if upload and upload.filename else None
    if not name or not name.lower().endswith((".jpg", ".png")):
        flash("Please upload a passport photograph as a JPG or PNG image.", "error")
        return redirect(url_for("portal.profile"))
    old = g.student.photo_name
    g.student.photo_name = name
    db.session.commit()
    if old:
        old_path = os.path.join(current_app.config["UPLOAD_DIR"], old)
        if os.path.exists(old_path):
            os.remove(old_path)
    flash("Photograph updated.")
    return redirect(url_for("portal.profile"))


@portal.get("/portal/photo")
@student_required
def photo():
    if g.student.photo_name:
        path = os.path.join(current_app.config["UPLOAD_DIR"], g.student.photo_name)
        if os.path.exists(path):
            return send_file(path)
    account_row = StudentAccount.query.filter_by(student_id=g.student.id).first()
    app = db.session.get(Application, account_row.application_id) if account_row else None
    doc = next((d for d in (app.documents if app else []) if d.kind == "photo"), None)
    if not doc:
        abort(404)
    return send_file(os.path.join(current_app.config["UPLOAD_DIR"], doc.stored_name))

@portal.get("/staff/id-cards")
@login_required
def id_cards():
    """Printable student ID cards for current students (Registry)."""
    if g.staff.role not in ("registry", "system_admin"):
        abort(403)
    programme_id = request.args.get("programme", type=int)
    intake = request.args.get("intake", type=int)
    query = Student.query.filter(
        Student.status.is_(None) | Student.status.in_(["active", "deferred"]))
    if programme_id:
        query = query.filter(Student.programme_id == programme_id)
    if intake:
        query = query.filter(Student.intake_year == intake)
    students = query.order_by(Student.index_number).all()
    return render_template(
        "portal/id_cards.html", students=students,
        programmes=Programme.query.order_by(Programme.name).all(),
        programme=programme_id, intake=intake, year=datetime.now().year)


@portal.get("/staff/students/<int:student_id>/photo")
@login_required
def staff_student_photo(student_id):
    student = db.get_or_404(Student, student_id)
    if g.staff.role == "lecturer":
        allowed = any(
            teaches(g.staff.id, e.module_id, term_id=e.term_id,
                    intake_year=student.intake_year)
            for e in Enrolment.query.filter_by(student_id=student.id))
        if not allowed:
            abort(403)
    if not student.photo_name:
        abort(404)
    return send_file(os.path.join(current_app.config["UPLOAD_DIR"], student.photo_name))


def next_semester(student):
    """Return the currently open academic semester, not a lifetime enrolment guess."""
    from college_academics import AcademicTerm, AcademicYear
    active = (AcademicTerm.query.join(AcademicYear)
              .filter(AcademicTerm.registration_open.is_(True), AcademicYear.is_closed.is_(False))
              .order_by(AcademicTerm.start_date.desc()).first())
    return active.semester if active else None

@portal.get("/portal/results")
@student_required
def results():
    rows, cgpa, passed = record(g.student)
    terms = []
    for e, m in rows:
        if e.term_id:
            from college_academics import AcademicTerm
            term = db.session.get(AcademicTerm, e.term_id)
            label = f"{term.year.name} · Semester {term.semester}" if term else f"Semester {m.semester} · legacy record"
        else:
            label = f"Semester {m.semester} · historical record (academic year not recorded)"
        if not terms or terms[-1][0] != label:
            terms.append((label, []))
        terms[-1][1].append((e, m))
    latest = latest_attempts(rows)
    from college_academics import AcademicTerm
    resit_terms = AcademicTerm.query.join(AcademicTerm.year).filter(AcademicTerm.registration_open.is_(True)).order_by(AcademicTerm.start_date.desc()).all()
    from college_academics import AcademicRule
    academic_rule = AcademicRule.query.filter_by(programme_id=g.student.programme_id, active=True).first()
    required_credits = academic_rule.required_credits if academic_rule else None
    return render_template("portal/results.html", s=g.student, terms=terms, resit_terms=resit_terms, required_credits=required_credits,
                           programme=Programme.query.get(g.student.programme_id),
                           cgpa=cgpa, passed=passed,
                           classification=(grading.classification(cgpa)
                                           if cgpa is not None else None),
                           failed_modules=[(e, m) for e, m in latest if e.approved_at and e.grade == "F"])

@portal.post("/portal/register-courses")
@student_required
def register_courses():
    # Course selections are now submitted as term-specific requests and approved by Registry.
    return redirect(url_for("college_academics.student_course_registration"))

def my_post(post_id):
    post = db.get_or_404(Post, post_id)
    if post.module_id and not enrolled(g.student.id, post.module_id):
        abort(404)
    return post

@lms.route("/login", methods=["GET", "POST"])
def login():
    """Dedicated LMS sign-in using the same student credentials/session as the Student Portal."""
    if session.get("student_id") and db.session.get(Student, session.get("student_id")):
        return redirect(url_for("lms.dashboard"))
    if request.method == "POST":
        student = Student.query.filter_by(
            index_number=request.form.get("index_number", "").strip().upper()).first()
        account = db.session.get(StudentAccount, student.id) if student else None
        locked = account and account.locked_until and account.locked_until > now()
        valid = check_password_hash((account and account.password_hash) or DUMMY_HASH,
                                    request.form.get("password", ""))
        if account and student and (student.status or "active") == "active" and account.password_hash and valid and not locked:
            account.failed_logins = 0
            db.session.commit()
            session.clear()
            session["student_id"] = student.id
            session["remember_me"] = request.form.get("remember_me") == "on"
            session["last_activity"] = time.time()
            session.permanent = True
            return redirect(url_for("lms.dashboard"))
        if account and not locked:
            account.failed_logins += 1
            if account.failed_logins >= 5:
                account.failed_logins, account.locked_until = 0, now() + timedelta(minutes=15)
            db.session.commit()
        flash("Sign-in failed. After several attempts, wait 15 minutes.")
    return render_template("learning/login.html")

def lms_context():
    return {"s": g.student, "programme": Programme.query.get(g.student.programme_id)}

def lms_student_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.student = db.session.get(Student, session.get("student_id") or 0)
        if not g.student or (g.student.status or "active") != "active":
            session.pop("student_id", None)
            flash("EMS access is available to active students only. Contact Registry for assistance.")
            return redirect(url_for("lms.login"))
        return view(*args, **kwargs)
    return wrapped

@lms.get("/")
@lms_student_required
def dashboard():
    rows, cgpa, passed = record(g.student)
    cards = []
    for e, m in latest_attempts(rows):
        counts = dict(db.session.query(Post.kind, db.func.count(Post.id))
                      .filter_by(module_id=m.id).group_by(Post.kind).all())
        quizzes = Quiz.query.filter_by(module_id=m.id).all()
        quiz_ids = [q.id for q in quizzes]
        attempted = ({a.quiz_id for a in QuizAttempt.query.filter(
            QuizAttempt.student_id == g.student.id,
            QuizAttempt.quiz_id.in_(quiz_ids))} if quiz_ids else set())
        cards.append({
            "e": e, "m": m,
            "materials": counts.get("material", 0),
            "assignments": counts.get("assignment", 0),
            "announcements": counts.get("announcement", 0),
            "quizzes": len(quizzes),
            "quiz_open": any(q.opens_at <= now() <= q.closes_at
                             and q.id not in attempted for q in quizzes),
            "quiz_done": len(attempted),
        })
    return render_template("learning/dashboard.html", cards=cards, **lms_context())


@lms.get("/module/<int:module_id>")
@lms_student_required
def module_page(module_id):
    if not enrolled(g.student.id, module_id):
        abort(404)
    posts = Post.query.filter_by(module_id=module_id).order_by(Post.id.desc()).all()
    mine = {s.post_id: s for s in Submission.query.filter_by(student_id=g.student.id)}
    quizzes = Quiz.query.filter_by(module_id=module_id).order_by(Quiz.id.desc()).all()
    attempts = {a.quiz_id: a for a in QuizAttempt.query.filter_by(student_id=g.student.id)}
    return render_template("learning/student_module.html", posts=posts, mine=mine,
                           m=db.session.get(Module, module_id), now=now(),
                           quizzes=quizzes, attempts=attempts, **lms_context())

@lms.get("/quiz/<int:quiz_id>")
@lms_student_required
def quiz_page(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if not enrolled(g.student.id, quiz.module_id):
        abort(404)
    attempt = QuizAttempt.query.filter_by(quiz_id=quiz.id,
                                          student_id=g.student.id).first()
    if not attempt and not (quiz.opens_at <= now() <= quiz.closes_at):
        flash("This quiz is not open right now.")
        return redirect(url_for("lms.module_page", module_id=quiz.module_id))
    result, display = None, None
    if attempt:
        pct = round(attempt.score * 100 / len(quiz.questions))
        result = {"pct": pct, "letter": grading.grade(pct)[0],
                  "total": len(quiz.questions)}
    else:
        # shuffle option order per student; radio values keep original indices
        display = [(q, random.sample(list(enumerate(q.options)), len(q.options)))
                   for q in quiz.questions]
    return render_template("portal/quiz.html", quiz=quiz, questions=quiz.questions,
                           display=display, attempt=attempt, result=result,
                           m=db.session.get(Module, quiz.module_id),
                           now=now(), **lms_context())

@lms.post("/quiz/<int:quiz_id>")
@lms_student_required
def quiz_submit(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if not enrolled(g.student.id, quiz.module_id):
        abort(404)
    if QuizAttempt.query.filter_by(quiz_id=quiz.id, student_id=g.student.id).first():
        flash("You have already attempted this quiz.")
        return redirect(url_for("lms.quiz_page", quiz_id=quiz.id))
    if not (quiz.opens_at <= now() <= quiz.closes_at):
        flash("The quiz window has closed.")
        return redirect(url_for("lms.module_page", module_id=quiz.module_id))
    answers, score = {}, 0
    for q in quiz.questions:
        try:
            pick = int(request.form.get(f"a_{q.id}", "-1"))
        except ValueError:
            pick = -1
        if 0 <= pick < len(q.options):
            answers[q.id] = pick
            score += pick == q.correct
    db.session.add(QuizAttempt(quiz_id=quiz.id, student_id=g.student.id,
                               answers=answers, score=score))
    db.session.commit()
    flash("Quiz submitted — your score is shown below.")
    return redirect(url_for("lms.quiz_page", quiz_id=quiz.id))

@lms.get("/file/<int:post_id>")
@lms_student_required
def post_file(post_id):
    post = my_post(post_id)
    if not post.stored_name:
        abort(404)
    return send(post.stored_name, f"file-{post.id}")

@lms.post("/submit/<int:post_id>")
@lms_student_required
def submit(post_id):
    post = my_post(post_id)
    if post.kind != "assignment":
        abort(400)
    upload = request.files.get("file")
    if now() > post.due_at:
        flash("The deadline has passed.")
    else:
        name = store(upload) if upload else None
        if not name:
            flash("Use a PDF, JPG, PNG, ZIP, DOCX or PPTX file.")
        else:
            work = Submission.query.filter_by(post_id=post.id, student_id=g.student.id).first()
            if not work:
                work = Submission(post_id=post.id, student_id=g.student.id)
                db.session.add(work)
            work.stored_name, work.submitted_at, work.feedback = name, now(), None
            db.session.commit()
            flash("Work submitted.")
    return redirect(url_for("lms.module_page", module_id=post.module_id))

@portal.get("/portal/examinations")
@student_required
def examinations():
    from sqlalchemy import and_, or_
    from college_academics import CollegeExam, AcademicTerm, CourseRegistration, DeferredExamRequest
    registrations = CourseRegistration.query.filter_by(student_id=g.student.id, status='approved').all()
    pairs = {(r.term_id, r.module_id) for r in registrations}
    exams = (CollegeExam.query.join(AcademicTerm).filter(
        or_(*[and_(CollegeExam.term_id == term_id, CollegeExam.module_id == module_id)
              for term_id, module_id in pairs])).order_by(CollegeExam.exam_date, CollegeExam.start_time).all()) if pairs else []
    requests = {r.exam_id: r for r in DeferredExamRequest.query.filter_by(student_id=g.student.id).all()}
    return render_template("college_academics/student_exams.html", **portal_context(),
                           exams=exams, deferred_requests=requests)
