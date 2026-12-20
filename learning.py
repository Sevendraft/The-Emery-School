"""Course materials, assignments, submissions, quizzes and announcements."""
import os, re, secrets
from datetime import datetime
from sqlalchemy import or_

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, url_for)

from models import db, Enrolment, Module, Student, paginate_list, page_url, record_audit
from review import Staff, login_required, now

learning = Blueprint("learning", __name__, url_prefix="/lms")

class Teaching(db.Model):  # legacy lecturer/module links retained for existing installations
    staff_id = db.Column(db.ForeignKey("staff.id"), primary_key=True)
    module_id = db.Column(db.ForeignKey("module.id"), primary_key=True)

class TeachingAssignment(db.Model):
    """A lecturer's module assignment for a whole academic year or one intake."""
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.ForeignKey("staff.id"), nullable=False, index=True)
    module_id = db.Column(db.ForeignKey("module.id"), nullable=False, index=True)
    academic_year_id = db.Column(db.ForeignKey("academic_year.id"), nullable=True, index=True)
    intake_year = db.Column(db.Integer, nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    staff = db.relationship("Staff")
    module = db.relationship("Module")
    academic_year = db.relationship("AcademicYear")
    __table_args__ = (db.UniqueConstraint("staff_id", "module_id", "academic_year_id", "intake_year", name="uq_teaching_assignment_scope"),)

class Post(db.Model):  # material, assignment or announcement
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.ForeignKey("module.id"))  # empty means college-wide
    kind = db.Column(db.String(12), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    body = db.Column(db.Text, nullable=False, default="")
    due_at = db.Column(db.DateTime)  # GMT, as used in Ghana
    stored_name = db.Column(db.String(60))
    created_at = db.Column(db.DateTime, nullable=False, default=now)

class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.ForeignKey("post.id"), nullable=False)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False)
    stored_name = db.Column(db.String(60), nullable=False)
    submitted_at = db.Column(db.DateTime, nullable=False, default=now)
    feedback = db.Column(db.String(1000))
    __table_args__ = (db.UniqueConstraint("post_id", "student_id"),)

class Quiz(db.Model):  # objective quiz set by a lecturer
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.ForeignKey("module.id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    opens_at = db.Column(db.DateTime, nullable=False)   # GMT
    closes_at = db.Column(db.DateTime, nullable=False)  # GMT
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    questions = db.relationship("QuizQuestion", backref="quiz",
                                order_by="QuizQuestion.id", cascade="all, delete-orphan")

class QuizQuestion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.ForeignKey("quiz.id"), nullable=False)
    text = db.Column(db.String(500), nullable=False)
    options = db.Column(db.JSON, nullable=False)   # list of answer strings
    correct = db.Column(db.Integer, nullable=False)  # index into options

class ScheduleSlot(db.Model):
    """Published weekly teaching timetable for a module and semester."""
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.ForeignKey("module.id"), nullable=False)
    day_of_week = db.Column(db.Integer, nullable=False)
    start_time = db.Column(db.String(5), nullable=False)
    end_time = db.Column(db.String(5), nullable=False)
    venue = db.Column(db.String(100), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    intake_year = db.Column(db.Integer)
    created_by = db.Column(db.String(254), nullable=False)
    module = db.relationship("Module")

class QuizAttempt(db.Model):  # one attempt per student per quiz, auto-graded
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.ForeignKey("quiz.id"), nullable=False)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False)
    answers = db.Column(db.JSON, nullable=False)   # {question_id: option_index}
    score = db.Column(db.Integer, nullable=False)  # correct count
    submitted_at = db.Column(db.DateTime, nullable=False, default=now)
    __table_args__ = (db.UniqueConstraint("quiz_id", "student_id"),)

def teaches(staff_id, module_id, term_id=None, intake_year=None):
    """Check an assignment against the exact academic year/intake in context.

    Legacy unscoped assignments are retained for audit/history but deliberately
    grant no ongoing teaching access: Registry must rescope them.
    """
    from college_academics import AcademicTerm, AcademicYear
    query = TeachingAssignment.query.filter_by(staff_id=staff_id, module_id=module_id)
    if term_id:
        term = db.session.get(AcademicTerm, term_id)
        if not term:
            return False
        query = query.filter(TeachingAssignment.academic_year_id == term.academic_year_id)
        if query.first():
            return True
        return bool(intake_year is not None and TeachingAssignment.query.filter_by(
            staff_id=staff_id, module_id=module_id, intake_year=intake_year).first())
    if intake_year is not None:
        # Legacy enrolments without a term cannot be safely matched to a
        # year-scoped assignment; only an exact intake assignment is sufficient.
        return TeachingAssignment.query.filter_by(staff_id=staff_id, module_id=module_id,
            intake_year=intake_year).first() is not None
    current = AcademicYear.query.filter_by(is_current=True, is_closed=False).first()
    if current and query.filter_by(academic_year_id=current.id).first():
        return True
    if intake_year is not None and query.filter_by(intake_year=intake_year).first():
        return True
    # For module-level staff pages, permit intake-scoped assignments only for
    # cohorts currently registered on this module, never all historic cohorts.
    active_intakes = {row[0] for row in db.session.query(Student.intake_year).join(
        Enrolment, Enrolment.student_id == Student.id).filter(
        Enrolment.module_id == module_id).distinct().all()}
    return bool(active_intakes and query.filter(TeachingAssignment.intake_year.in_(active_intakes)).first())

def enrolled(student_id, module_id):
    return Enrolment.query.filter_by(student_id=student_id, module_id=module_id).first() is not None

def store(upload):
    """Return a new file name, or None if the type is not allowed."""
    head = upload.stream.read(8)
    upload.stream.seek(0)
    ext = os.path.splitext(upload.filename or "")[1].lower()
    signatures = {".pdf": b"%PDF-", ".jpg": b"\xff\xd8\xff", ".png": b"\x89PNG",
                  ".zip": b"PK", ".docx": b"PK", ".pptx": b"PK"}
    if ext not in signatures or not head.startswith(signatures[ext]):
        return None
    name = secrets.token_hex(16) + ext
    upload.save(os.path.join(current_app.config["UPLOAD_DIR"], name))
    return name

def send(stored_name, label):
    return send_from_directory(current_app.config["UPLOAD_DIR"], stored_name, as_attachment=True,
                               download_name=label + os.path.splitext(stored_name)[1])

def create_post(module_id, kind):
    title = request.form.get("title", "").strip()[:150]
    body = request.form.get("body", "").strip()[:5000]
    due, upload = None, request.files.get("file")
    try:
        if kind == "assignment":
            due = datetime.fromisoformat(request.form.get("due_at", ""))
    except ValueError:
        return "Enter the due date and time."
    if not title:
        return "Enter a title."
    name = None
    if upload and upload.filename:
        name = store(upload)
        if not name:
            return "Use a PDF, JPG, PNG, ZIP, DOCX or PPTX file."
    db.session.add(Post(module_id=module_id, kind=kind, title=title, body=body,
                        due_at=due, stored_name=name))
    db.session.commit()

# ---------- Staff ----------
@learning.route("/staff/teaching", methods=["GET", "POST"])
@login_required
def teaching():
    if g.staff.role == "registry" and request.method == "POST":
        lecturer = db.session.get(Staff, request.form.get("staff_id", type=int) or 0)
        module = db.session.get(Module, request.form.get("module_id", type=int) or 0)
        scope = request.form.get("scope", "year")
        year_id = request.form.get("academic_year_id", type=int) if scope == "year" else None
        intake_year = request.form.get("intake_year", type=int) if scope == "intake" else None
        from college_academics import AcademicYear
        year = db.session.get(AcademicYear, year_id) if year_id else None
        if not lecturer or lecturer.role != "lecturer" or not module:
            abort(400)
        if scope == "year" and (not year or year.is_closed):
            flash("Select a valid, open academic year.")
        elif scope == "intake" and (not intake_year or intake_year < 2000 or intake_year > 2100):
            flash("Enter a valid intake year.")
        elif scope not in ("year", "intake"):
            abort(400)
        else:
            existing = TeachingAssignment.query.filter_by(staff_id=lecturer.id, module_id=module.id,
                academic_year_id=year_id, intake_year=intake_year).first()
            if not existing:
                assignment = TeachingAssignment(staff_id=lecturer.id, module_id=module.id,
                    academic_year_id=year_id, intake_year=intake_year)
                db.session.add(assignment)
                db.session.flush()
                record_audit("lecturer_assignment_created", "TeachingAssignment", assignment.id, {
                    "staff_id": lecturer.id, "module_id": module.id,
                    "academic_year_id": year_id, "intake_year": intake_year
                })
                db.session.commit()
                flash("Lecturer assigned to the course.")
            else:
                flash("That lecturer already has this course assignment.")
        return redirect(url_for("learning.teaching"))
    from college_academics import AcademicYear
    lecturer_filter = course_filter = year_filter = intake_filter = None
    status_filter = search_filter = ""
    assignment_statuses = {}
    filter_values = {"lecturer": None, "course": None, "academic_year": None,
        "intake": None, "status": "", "q": ""}
    if g.staff.role == "lecturer":
        current_year = AcademicYear.query.filter_by(is_current=True, is_closed=False).first()
        scoped = TeachingAssignment.query.filter_by(staff_id=g.staff.id).all()
        valid_ids = set()
        for item in scoped:
            if item.academic_year_id and current_year and item.academic_year_id == current_year.id:
                valid_ids.add(item.module_id)
            elif item.intake_year is not None and Student.query.filter_by(
                intake_year=item.intake_year).join(Enrolment, Enrolment.student_id == Student.id).filter(
                    Enrolment.module_id == item.module_id).first():
                valid_ids.add(item.module_id)
        assigned_ids = valid_ids
        modules = Module.query.filter(Module.id.in_(assigned_ids)).order_by(Module.code).all() if assigned_ids else []
        assignments = []
    elif g.staff.role == "registry":
        modules = Module.query.order_by(Module.code).all()
        # Preserve old lecturer links as visibly unscoped records. They do not
        # grant access until Registry assigns a year or intake.
        legacy_links = Teaching.query.all()
        if legacy_links:
            for legacy in legacy_links:
                exists = TeachingAssignment.query.filter_by(
                    staff_id=legacy.staff_id, module_id=legacy.module_id,
                    academic_year_id=None, intake_year=None).first()
                if not exists:
                    db.session.add(TeachingAssignment(staff_id=legacy.staff_id,
                        module_id=legacy.module_id, academic_year_id=None, intake_year=None))
                db.session.delete(legacy)
            db.session.commit()
        assignment_query = TeachingAssignment.query.join(Staff).join(Module)
        lecturer_filter = request.args.get("lecturer", type=int)
        course_filter = request.args.get("course", type=int)
        year_filter = request.args.get("academic_year", type=int)
        intake_filter = request.args.get("intake", type=int)
        status_filter = request.args.get("status", "").strip()
        search_filter = request.args.get("q", "").strip()[:100]
        if lecturer_filter:
            assignment_query = assignment_query.filter(TeachingAssignment.staff_id == lecturer_filter)
        if course_filter:
            assignment_query = assignment_query.filter(TeachingAssignment.module_id == course_filter)
        if year_filter:
            assignment_query = assignment_query.filter(TeachingAssignment.academic_year_id == year_filter)
        if intake_filter:
            assignment_query = assignment_query.filter(TeachingAssignment.intake_year == intake_filter)
        if search_filter:
            assignment_query = assignment_query.filter(or_(Staff.email.ilike(f"%{search_filter}%"),
                Module.code.ilike(f"%{search_filter}%"), Module.title.ilike(f"%{search_filter}%")))
        assignments = assignment_query.order_by(TeachingAssignment.id.desc()).all()
        current_year = AcademicYear.query.filter_by(is_current=True).first()
        def assignment_state(item):
            if not item.academic_year_id and not item.intake_year:
                return "unscoped"
            if item.academic_year and item.academic_year.is_closed:
                return "expired"
            if item.academic_year:
                return "active" if current_year and item.academic_year_id == current_year.id else "scheduled"
            return "active" if Student.query.filter_by(intake_year=item.intake_year).join(
                Enrolment, Enrolment.student_id == Student.id).filter(Enrolment.module_id == item.module_id).first() else "inactive"
        assignments = [a for a in assignments if not status_filter or assignment_state(a) == status_filter]
        assignment_statuses = {a.id: assignment_state(a) for a in assignments}
    else:
        abort(403)
    if g.staff.role == "lecturer":
        modules, page, pages, total = paginate_list(
            modules, request.args.get("page", 1, type=int))
        assignments = []
    else:
        assignments, page, pages, total = paginate_list(
            assignments, request.args.get("page", 1, type=int))
    return render_template("learning/teaching.html", modules=modules,
        lecturers=Staff.query.filter_by(role="lecturer", active=True).order_by(Staff.email).all(),
        assignments=assignments, academic_years=AcademicYear.query.order_by(AcademicYear.start_date.desc()).all(),
        page=page, pages=pages, total=total, page_link=page_url("learning.teaching"),
        filter_values={"lecturer": lecturer_filter, "course": course_filter,
            "academic_year": year_filter, "intake": intake_filter,
            "status": status_filter, "q": search_filter}, assignment_statuses=assignment_statuses)

@learning.post("/staff/teaching/<int:assignment_id>/remove")
@login_required
def remove_teaching_assignment(assignment_id):
    if g.staff.role != "registry":
        abort(403)
    assignment = db.get_or_404(TeachingAssignment, assignment_id)
    record_audit("lecturer_assignment_removed", "TeachingAssignment", assignment.id, {
        "staff_id": assignment.staff_id, "module_id": assignment.module_id,
        "academic_year_id": assignment.academic_year_id, "intake_year": assignment.intake_year
    })
    db.session.delete(assignment)
    db.session.commit()
    flash("Course assignment removed.")
    return redirect(url_for("learning.teaching"))

VIEWS = ("overview", "materials", "assignments", "announcements", "quizzes", "submissions")


@learning.route("/staff/module/<int:module_id>", methods=["GET", "POST"])
@login_required
def staff_module(module_id):
    module = db.get_or_404(Module, module_id)
    if g.staff.role != "lecturer" or not teaches(g.staff.id, module_id):
        abort(403)
    if request.method == "POST":
        kind = request.form.get("kind")
        if kind not in ("material", "assignment", "announcement"):
            abort(400)
        flash(create_post(module_id, kind) or "Published.")
        view = {"material": "materials", "assignment": "assignments",
                "announcement": "announcements"}[kind]
        return redirect(url_for("learning.staff_module", module_id=module_id, view=view))
    view = request.args.get("view", "overview")
    if view not in VIEWS:
        view = "overview"
    posts = Post.query.filter_by(module_id=module_id).order_by(Post.id.desc()).all()
    submissions = (db.session.query(Submission, Student, Post)
                   .join(Student, Submission.student_id == Student.id)
                   .join(Post, Submission.post_id == Post.id)
                   .filter(Post.module_id == module_id).all())
    submissions = [(submission, student, post) for submission, student, post in submissions
        if any(teaches(g.staff.id, module_id, term_id=enrolment.term_id,
                       intake_year=student.intake_year)
               for enrolment in Enrolment.query.filter_by(student_id=student.id, module_id=module_id).all())]
    quizzes = (Quiz.query.filter_by(module_id=module_id)
               .order_by(Quiz.id.desc()).all())
    quiz_ids = [q.id for q in quizzes]
    visible_attempts = (db.session.query(QuizAttempt, Student)
        .join(Student, QuizAttempt.student_id == Student.id)
        .filter(QuizAttempt.quiz_id.in_(quiz_ids)).all()) if quiz_ids else []
    visible_attempts = [(attempt, student) for attempt, student in visible_attempts if any(
        teaches(g.staff.id, module_id, term_id=enrolment.term_id, intake_year=student.intake_year)
        for enrolment in Enrolment.query.filter_by(student_id=student.id, module_id=module_id).all())]
    quiz_counts = {}
    for attempt, _student in visible_attempts:
        quiz_counts[attempt.quiz_id] = quiz_counts.get(attempt.quiz_id, 0) + 1
    enrolled_count = len({s.id for _, s, _ in submissions}) or \
        Enrolment.query.filter_by(module_id=module_id).count()
    submissions, page, pages, total = paginate_list(
        submissions, request.args.get("page", 1, type=int))
    def module_page_link(p):
        return url_for("learning.staff_module", module_id=module_id, view=view, page=p)
    return render_template("learning/staff_module.html", m=module, posts=posts,
                           submissions=submissions, quizzes=quizzes,
                           quiz_counts=quiz_counts, view=view,
                           page=page, pages=pages, total=total,
                           page_link=module_page_link,
                           enrolled_count=enrolled_count)

@learning.get("/staff/post/<int:post_id>/file")
@login_required
def staff_post_file(post_id):
    post = db.get_or_404(Post, post_id)
    if post.stored_name is None:
        abort(404)
    if (g.staff.role != "lecturer" or post.module_id is None
            or not teaches(g.staff.id, post.module_id)):
        abort(403)
    return send(post.stored_name, f"{post.title[:40]}{os.path.splitext(post.stored_name)[1]}")


@learning.post("/staff/post/<int:post_id>/delete")
@login_required
def delete_post(post_id):
    """Lecturer removes a material, assignment or announcement they published."""
    post = db.get_or_404(Post, post_id)
    module_id = post.module_id
    kind = post.kind
    if (g.staff.role != "lecturer" or module_id is None
            or not teaches(g.staff.id, module_id)):
        abort(403)
    for sub in Submission.query.filter_by(post_id=post.id).all():
        path = os.path.join(current_app.config["UPLOAD_DIR"], sub.stored_name)
        if os.path.exists(path):
            os.remove(path)
        db.session.delete(sub)
    if post.stored_name:
        path = os.path.join(current_app.config["UPLOAD_DIR"], post.stored_name)
        if os.path.exists(path):
            os.remove(path)
    record_audit("ems_post_deleted", "Post", post.id,
                 {"module_id": module_id, "kind": post.kind, "title": post.title})
    db.session.delete(post)
    db.session.commit()
    flash("Post removed.")
    view = {"material": "materials", "assignment": "assignments",
            "announcement": "announcements"}.get(kind, "overview")
    return redirect(url_for("learning.staff_module", module_id=module_id, view=view))


@learning.post("/staff/quiz/<int:quiz_id>/delete")
@login_required
def delete_quiz(quiz_id):
    """Lecturer removes a quiz they created — only while no attempts exist."""
    quiz = taught_quiz(quiz_id)
    if QuizAttempt.query.filter_by(quiz_id=quiz.id).first():
        flash("This quiz already has student attempts and cannot be deleted.", "error")
        return redirect(url_for("learning.staff_module", module_id=quiz.module_id, view="quizzes"))
    record_audit("ems_quiz_deleted", "Quiz", quiz.id,
                 {"module_id": quiz.module_id, "title": quiz.title})
    db.session.delete(quiz)
    db.session.commit()
    flash("Quiz removed.")
    return redirect(url_for("learning.staff_module", module_id=quiz.module_id, view="quizzes"))


def taught_submission(submission_id):
    submission = db.get_or_404(Submission, submission_id)
    post = db.session.get(Post, submission.post_id)
    student = db.session.get(Student, submission.student_id)
    enrolment = Enrolment.query.filter_by(student_id=student.id, module_id=post.module_id).order_by(Enrolment.id.desc()).first()
    if (g.staff.role != "lecturer" or not enrolment or not teaches(
            g.staff.id, post.module_id, term_id=enrolment.term_id, intake_year=student.intake_year)):
        abort(403)
    return submission, post

@learning.get("/staff/submission/<int:submission_id>")
@login_required
def download_submission(submission_id):
    submission, _ = taught_submission(submission_id)
    student = db.session.get(Student, submission.student_id)
    return send(submission.stored_name, student.index_number)

@learning.post("/staff/submission/<int:submission_id>/feedback")
@login_required
def feedback(submission_id):
    submission, post = taught_submission(submission_id)
    submission.feedback = request.form.get("feedback", "").strip()[:1000]
    db.session.commit()
    return redirect(url_for("learning.staff_module", module_id=post.module_id, view="submissions"))

@learning.route("/staff/announcements", methods=["GET", "POST"])
@login_required
def college_announcements():
    if g.staff.role != "registry":
        abort(403)
    if request.method == "POST":
        flash(create_post(None, "announcement") or "Published.")
        return redirect(url_for("learning.college_announcements"))
    return render_template("learning/announce.html")

# ---------- Quizzes ----------
def create_quiz(module_id):
    """Build a quiz from q{i}_text / q{i}_opt{j} / q{i}_correct form fields."""
    title = request.form.get("quiz_title", "").strip()[:150]
    try:
        opens = datetime.fromisoformat(request.form.get("quiz_opens", ""))
        closes = datetime.fromisoformat(request.form.get("quiz_closes", ""))
    except ValueError:
        return "Enter the open and close times."
    if not title or closes <= opens:
        return "Enter a title and a valid time window (close after open)."
    indexes = sorted({int(m.group(1)) for k in request.form
                      if (m := re.fullmatch(r"q(\d+)_text", k))})[:30]
    questions = []
    for i in indexes:
        text = request.form.get(f"q{i}_text", "").strip()[:500]
        options = [request.form.get(f"q{i}_opt{j}", "").strip()[:300]
                   for j in range(4)]
        options = [o for o in options if o]
        try:
            correct = int(request.form.get(f"q{i}_correct", "-1"))
        except ValueError:
            correct = -1
        if text and len(options) >= 2 and 0 <= correct < len(options):
            questions.append((text, options, correct))
    if not questions:
        return "Add at least one question with two options and a correct answer."
    quiz = Quiz(module_id=module_id, title=title, opens_at=opens, closes_at=closes)
    db.session.add(quiz)
    db.session.flush()
    for text, options, correct in questions:
        db.session.add(QuizQuestion(quiz_id=quiz.id, text=text,
                                    options=options, correct=correct))
    db.session.commit()

@learning.post("/staff/module/<int:module_id>/quiz")
@login_required
def create_module_quiz(module_id):
    if g.staff.role != "lecturer" or not teaches(g.staff.id, module_id):
        abort(403)
    flash(create_quiz(module_id) or "Quiz published.")
    return redirect(url_for("learning.staff_module", module_id=module_id, view="quizzes"))

def taught_quiz(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if g.staff.role != "lecturer" or not teaches(g.staff.id, quiz.module_id):
        abort(403)
    return quiz

@learning.get("/staff/quiz/<int:quiz_id>")
@login_required
def quiz_results(quiz_id):
    quiz = taught_quiz(quiz_id)
    attempts = (db.session.query(QuizAttempt, Student)
                .join(Student, QuizAttempt.student_id == Student.id)
                .filter(QuizAttempt.quiz_id == quiz.id)
                .order_by(Student.index_number).all())
    attempts = [(attempt, student) for attempt, student in attempts if any(
        teaches(g.staff.id, quiz.module_id, term_id=enrolment.term_id,
                intake_year=student.intake_year)
        for enrolment in Enrolment.query.filter_by(student_id=student.id, module_id=quiz.module_id).all())]
    enrolled_count = Enrolment.query.filter_by(module_id=quiz.module_id).count()
    attempts, page, pages, total = paginate_list(
        attempts, request.args.get("page", 1, type=int))
    def quiz_page_link(p):
        return url_for("learning.quiz_results", quiz_id=quiz_id, page=p)
    return render_template("learning/quiz_results.html", quiz=quiz,
                           m=db.session.get(Module, quiz.module_id),
                           attempts=attempts, enrolled=enrolled_count,
                           page=page, pages=pages, total=total,
                           page_link=quiz_page_link)


# ---------- Timetable management ----------
@learning.route("/staff/timetable", methods=["GET", "POST"])
@login_required
def timetable_admin():
    if g.staff.role != "registry":
        abort(403)
    if request.method == "POST":
        try:
            module_id = int(request.form.get("module_id", ""))
            day = int(request.form.get("day_of_week", ""))
            semester = int(request.form.get("semester", ""))
            start, end = request.form.get("start_time", ""), request.form.get("end_time", "")
            venue = request.form.get("venue", "").strip()[:100]
            year_raw = request.form.get("intake_year", "").strip()
            year = int(year_raw) if year_raw else None
            from datetime import time
            if (not db.session.get(Module, module_id) or day not in range(7)
                or semester not in (1, 2) or time.fromisoformat(end) <= time.fromisoformat(start)
                or not venue or (year is not None and not 2020 <= year <= 2100)):
                raise ValueError
            overlaps = ScheduleSlot.query.filter(
                ScheduleSlot.day_of_week == day, ScheduleSlot.semester == semester,
                ScheduleSlot.start_time < end, ScheduleSlot.end_time > start
            ).all()
            for existing in overlaps:
                same_venue = existing.venue.strip().casefold() == venue.casefold()
                same_cohort = (existing.intake_year == year or existing.intake_year is None or year is None)
                if same_venue or same_cohort:
                    raise ValueError("This timetable slot conflicts with an existing venue or cohort booking.")
            slot = ScheduleSlot(module_id=module_id, day_of_week=day,
                start_time=start, end_time=end, venue=venue, semester=semester,
                intake_year=year, created_by=g.staff.email)
            db.session.add(slot)
            db.session.flush()
            record_audit("college_lecture_timetable_created", "ScheduleSlot", slot.id, {
                "module_id": module_id, "day": day, "semester": semester,
                "start": start, "end": end, "venue": venue, "intake_year": year
            })
            db.session.commit()
            flash("Timetable session published. Venue and cohort clashes were checked.", "success")
            return redirect(url_for("learning.timetable_admin"))
        except (ValueError, TypeError):
            flash("Check the course, day, semester, times and venue.", "error")
    slots = ScheduleSlot.query.order_by(ScheduleSlot.day_of_week, ScheduleSlot.start_time).all()
    return render_template("learning/timetable_admin.html", slots=slots,
        modules=Module.query.order_by(Module.code).all(),
        days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"])

@learning.post("/staff/timetable/<int:slot_id>/delete")
@login_required
def delete_timetable_slot(slot_id):
    if g.staff.role != "registry":
        abort(403)
    slot = db.get_or_404(ScheduleSlot, slot_id)
    record_audit("college_lecture_timetable_deleted", "ScheduleSlot", slot.id, {
        "module_id": slot.module_id, "semester": slot.semester, "intake_year": slot.intake_year
    })
    db.session.delete(slot)
    db.session.commit()
    flash("Timetable session removed.", "success")
    return redirect(url_for("learning.timetable_admin"))
