"""College academic administration: sessions, examinations, resits and progression."""
from datetime import date, datetime
import csv
import io
from flask import Blueprint, abort, flash, g, make_response, redirect, render_template, request, url_for, session
from sqlalchemy import CheckConstraint
from sqlalchemy.exc import IntegrityError
from models import db, Student, Module, Enrolment, Competency, SignOff, ProgrammeModule, Programme, record_audit
from review import login_required, now
from academic_records import latest_attempts, latest_approved_attempts, earned_credits

college_academics = Blueprint('college_academics', __name__, url_prefix='/staff/college-academics')

class AcademicYear(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(30), unique=True, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_current = db.Column(db.Boolean, nullable=False, default=False)
    is_closed = db.Column(db.Boolean, nullable=False, default=False)

class AcademicTerm(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    academic_year_id = db.Column(db.ForeignKey('academic_year.id'), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    registration_open = db.Column(db.Boolean, nullable=False, default=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    exam_start = db.Column(db.Date)
    exam_end = db.Column(db.Date)
    year = db.relationship(AcademicYear, backref=db.backref('terms', lazy=True, cascade='all, delete-orphan'))
    __table_args__ = (db.UniqueConstraint('academic_year_id', 'semester'),)



class ModulePrerequisite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.ForeignKey('module.id'), nullable=False, index=True)
    prerequisite_module_id = db.Column(db.ForeignKey('module.id'), nullable=False, index=True)
    module = db.relationship(Module, foreign_keys=[module_id])
    prerequisite = db.relationship(Module, foreign_keys=[prerequisite_module_id])
    __table_args__ = (db.UniqueConstraint('module_id', 'prerequisite_module_id'),
                      CheckConstraint('module_id != prerequisite_module_id', name='ck_module_not_own_prerequisite'))


class CourseRegistration(db.Model):
    """A student's request to take a module in a specific academic term."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey('student.id'), nullable=False)
    module_id = db.Column(db.ForeignKey('module.id'), nullable=False)
    term_id = db.Column(db.ForeignKey('academic_term.id'), nullable=False)
    status = db.Column(db.String(15), nullable=False, default='pending')
    requested_at = db.Column(db.DateTime, nullable=False, default=now)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.ForeignKey('staff.id'))
    review_note = db.Column(db.String(300), nullable=False, default='')
    student = db.relationship(Student)
    module = db.relationship(Module)
    term = db.relationship(AcademicTerm)
    __table_args__ = (db.UniqueConstraint('student_id', 'module_id', 'term_id', name='uq_course_registration_term'),)


class CollegeExam(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    term_id = db.Column(db.ForeignKey('academic_term.id'), nullable=False)
    module_id = db.Column(db.ForeignKey('module.id'), nullable=False)
    exam_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.String(5), nullable=False)
    end_time = db.Column(db.String(5), nullable=False)
    venue = db.Column(db.String(120), nullable=False)
    exam_type = db.Column(db.String(20), nullable=False, default='End of semester')
    term = db.relationship(AcademicTerm, backref=db.backref('exams', lazy=True, cascade='all, delete-orphan'))
    module = db.relationship(Module)

class DeferredExamRequest(db.Model):
    """Student application to sit a scheduled examination at a later approved date."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey('student.id'), nullable=False)
    exam_id = db.Column(db.ForeignKey('college_exam.id'), nullable=False)
    reason = db.Column(db.String(1000), nullable=False)
    status = db.Column(db.String(15), nullable=False, default='pending')
    requested_at = db.Column(db.DateTime, nullable=False, default=now)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.ForeignKey('staff.id'))
    review_note = db.Column(db.String(500), nullable=False, default='')
    student = db.relationship(Student)
    exam = db.relationship(CollegeExam)
    __table_args__ = (db.UniqueConstraint('student_id', 'exam_id', name='uq_deferred_exam_student'),)


class ResitRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey('student.id'), nullable=False)
    module_id = db.Column(db.ForeignKey('module.id'), nullable=False)
    term_id = db.Column(db.ForeignKey('academic_term.id'), nullable=True)
    reason = db.Column(db.String(500), nullable=False, default='')
    status = db.Column(db.String(15), nullable=False, default='pending')
    requested_at = db.Column(db.DateTime, nullable=False, default=now)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.ForeignKey('staff.id'))
    student = db.relationship(Student)
    module = db.relationship(Module)
    term = db.relationship(AcademicTerm)
    __table_args__ = (db.UniqueConstraint('student_id', 'module_id', 'status', name='uq_resit_student_module_status'),)

class AcademicRule(db.Model):
    """Programme-specific approved regulations. Unset thresholds are deliberately not guessed."""
    id = db.Column(db.Integer, primary_key=True)
    programme_id = db.Column(db.ForeignKey('programme.id'), nullable=False, unique=True)
    required_credits = db.Column(db.Integer)
    minimum_cgpa = db.Column(db.Numeric(4, 2))
    maximum_term_credits = db.Column(db.Integer)
    semester_two_minimum_credits = db.Column(db.Integer)
    require_competencies = db.Column(db.Boolean, nullable=False, default=True)
    approved_reference = db.Column(db.String(180), nullable=False, default='')
    active = db.Column(db.Boolean, nullable=False, default=False)
    updated_by = db.Column(db.ForeignKey('staff.id'))
    updated_at = db.Column(db.DateTime, nullable=False, default=now)
    programme = db.relationship(Programme)


class GraduationReview(db.Model):
    """Human-controlled graduation clearance; no automatic award is issued."""
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey('student.id'), nullable=False, unique=True)
    academic_clearance = db.Column(db.Boolean, nullable=False, default=False)
    financial_clearance = db.Column(db.Boolean, nullable=False, default=False)
    document_clearance = db.Column(db.Boolean, nullable=False, default=False)
    competency_clearance = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(30), nullable=False, default='in_review')
    note = db.Column(db.String(1000), nullable=False, default='')
    reviewed_by = db.Column(db.ForeignKey('staff.id'))
    reviewed_at = db.Column(db.DateTime)
    student = db.relationship(Student)


class AcademicStanding(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey('student.id'), nullable=False)
    academic_year_id = db.Column(db.ForeignKey('academic_year.id'), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    note = db.Column(db.String(500), nullable=False, default='')
    decided_by = db.Column(db.ForeignKey('staff.id'), nullable=False)
    decided_at = db.Column(db.DateTime, nullable=False, default=now)
    student = db.relationship(Student)
    year = db.relationship(AcademicYear)
    __table_args__ = (db.UniqueConstraint('student_id', 'academic_year_id'),)


def _valid_time_range(start, end):
    """Validate 24-hour HH:MM input and require a positive duration."""
    try:
        datetime.strptime(start, '%H:%M')
        datetime.strptime(end, '%H:%M')
        return start < end
    except (TypeError, ValueError):
        return False


def _times_overlap(start_a, end_a, start_b, end_b):
    """Return True when two validated 24-hour HH:MM intervals overlap."""
    return start_a < end_b and end_a > start_b


def _role(*roles):
    if g.staff.role not in roles:
        abort(403)

@college_academics.get('/registry')
@login_required
def registry_home():
    _role('registry', 'committee')
    from admissions_models import Application
    from portal import TranscriptRequest
    current_year = AcademicYear.query.filter_by(is_current=True).first()
    stats = {
        'students': Student.query.count(), 'programmes': Programme.query.count(),
        'modules': Module.query.count(),
        'pending_registrations': CourseRegistration.query.filter_by(status='pending').count(),
        'pending_resits': ResitRequest.query.filter_by(status='pending').count(),
        'pending_deferred': DeferredExamRequest.query.filter_by(status='pending').count(),
        'pending_admissions': Application.query.filter(Application.status.in_(['submitted','under_review'])).count(),
        'pending_transcripts': TranscriptRequest.query.filter_by(status='pending').count(),
        'upcoming_exams': CollegeExam.query.filter(CollegeExam.exam_date >= date.today()).count(),
    }
    return render_template('college_academics/registry_home.html', stats=stats, current_year=current_year,
        recent_students=Student.query.order_by(Student.id.desc()).limit(6).all(),
        recent_registrations=CourseRegistration.query.filter_by(status='pending').order_by(CourseRegistration.requested_at.desc()).limit(6).all())

@college_academics.get('/registry/programmes')
@login_required
def registry_programmes():
    _role('registry', 'committee')
    from models import Department
    departments = Department.query.order_by(Department.name).all()
    programmes = Programme.query.order_by(Programme.code).all()
    dept_groups = [{'dept': d, 'programmes': [p for p in programmes
                    if p.department_id == d.id]} for d in departments]
    ungrouped = [p for p in programmes if not p.department_id]
    return render_template('college_academics/registry_section.html', section='programmes',
        dept_groups=dept_groups, ungrouped=ungrouped, departments=departments,
        programmes=programmes,
        modules=Module.query.order_by(Module.code).all(),
        programme_modules={p.id: [row.module_id for row in ProgrammeModule.query.filter_by(programme_id=p.id).all()]
            for p in Programme.query.all()})


@college_academics.post('/registry/programmes')
@login_required
def create_programme():
    """Registry adds a department and/or a new programme (course) with its modules."""
    _role('registry')
    from models import Department
    code = request.form.get('code', '').strip().upper()[:3]
    name = request.form.get('name', '').strip()[:120]
    dept = None
    dept_id = request.form.get('department_id', type=int)
    if dept_id:
        dept = db.session.get(Department, dept_id)
    new_code = request.form.get('new_department_code', '').strip().upper()[:10]
    new_name = request.form.get('new_department', '').strip()[:120]
    if not dept and new_code and new_name:
        dept = Department.query.filter_by(code=new_code).first()
        if not dept:
            dept = Department(code=new_code, name=new_name)
            db.session.add(dept)
            db.session.flush()
    if not dept or not code or not name:
        flash('Provide a programme code, name and a department (existing or new).')
    elif Programme.query.filter_by(code=code).first():
        flash('A programme with that code already exists.')
    else:
        programme = Programme(code=code, name=name, department_id=dept.id)
        db.session.add(programme)
        db.session.flush()
        for mid in request.form.getlist('module_ids', type=int):
            if db.session.get(Module, mid):
                db.session.add(ProgrammeModule(programme_id=programme.id, module_id=mid))
        record_audit('programme_created', 'Programme', programme.id,
                     {'code': code, 'name': name, 'department_id': dept.id})
        db.session.commit()
        flash(f'{code} — {name} added under {dept.name}.')
    return redirect(url_for('college_academics.registry_programmes'))


@college_academics.post('/registry/modules')
@login_required
def create_module():
    """Registry adds a teaching module so new programmes can build curricula."""
    _role('registry')
    code = request.form.get('code', '').strip().upper()[:7]
    title = request.form.get('title', '').strip()[:150]
    try:
        credits = int(request.form.get('credits', 0))
        semester = int(request.form.get('semester', 1))
    except ValueError:
        credits = semester = 0
    mtype = request.form.get('module_type', 'specialist')
    if not code or not title or not 1 <= credits <= 30 or semester not in (1, 2):
        flash('Enter a course code, title, credits (1–30) and semester (1 or 2).')
    elif Module.query.filter_by(code=code).first():
        flash('A course with that code already exists.')
    elif mtype not in ('professional', 'specialist', 'capstone', 'attachment'):
        flash('Invalid course type.')
    else:
        module = Module(code=code, title=title, credits=credits, semester=semester,
                        module_type=mtype, has_practical=bool(request.form.get('has_practical')))
        db.session.add(module)
        db.session.flush()
        record_audit('module_created', 'Module', module.id, {'code': code})
        db.session.commit()
        flash(f'Course {code} created — tick it when adding or editing a programme.')
    return redirect(url_for('college_academics.registry_programmes'))


@college_academics.post('/registry/programmes/<int:programme_id>/modules')
@login_required
def update_programme_modules(programme_id):
    """Registry sets which modules a programme offers."""
    _role('registry')
    programme = db.session.get_or_404(Programme, programme_id)
    wanted = set(request.form.getlist('module_ids', type=int))
    existing = {pm.module_id: pm for pm in ProgrammeModule.query.filter_by(programme_id=programme.id)}
    for mid in wanted - set(existing):
        if db.session.get(Module, mid):
            db.session.add(ProgrammeModule(programme_id=programme.id, module_id=mid))
    for mid, pm in existing.items():
        if mid not in wanted:
            db.session.delete(pm)
    record_audit('programme_modules_updated', 'Programme', programme.id,
                 {'code': programme.code, 'module_ids': sorted(wanted)})
    db.session.commit()
    flash(f'Courses updated for {programme.code}.')
    return redirect(url_for('college_academics.registry_programmes'))

@college_academics.get('/registry/calendar')
@login_required
def registry_calendar():
    _role('registry', 'committee')
    return render_template('college_academics/registry_section.html', section='calendar',
        years=AcademicYear.query.order_by(AcademicYear.start_date.desc()).all(),
        terms=AcademicTerm.query.order_by(AcademicTerm.start_date.desc()).all())

@college_academics.get('/registry/examinations')
@login_required
def registry_examinations():
    _role('registry', 'committee')
    return render_template('college_academics/registry_section.html', section='examinations',
        terms=AcademicTerm.query.order_by(AcademicTerm.start_date.desc()).all(),
        modules=Module.query.order_by(Module.code).all(),
        exams=CollegeExam.query.join(AcademicTerm).order_by(CollegeExam.exam_date, CollegeExam.start_time).all())

@college_academics.get('/registry/registrations')
@login_required
def registry_registrations():
    _role('registry', 'committee')
    from models import paginate, page_url
    rows, page, pages, total = paginate(
        CourseRegistration.query.order_by(CourseRegistration.requested_at.desc()),
        request.args.get('page', 1, type=int))
    return render_template('college_academics/registry_section.html', section='registrations', registrations=rows,
        page=page, pages=pages, total=total,
        page_link=page_url('college_academics.registry_registrations'))

@college_academics.get('/registry/results')
@login_required
def registry_results():
    _role('registry', 'committee')
    terms = AcademicTerm.query.order_by(AcademicTerm.start_date.desc()).all()
    return render_template('college_academics/registry_section.html', section='results', terms=terms,
        resits=ResitRequest.query.filter_by(status='pending').order_by(ResitRequest.requested_at).all(),
        deferred_requests=DeferredExamRequest.query.filter_by(status='pending').order_by(DeferredExamRequest.requested_at).all())

@college_academics.get('/')
@login_required
def dashboard():
    _role('registry', 'committee', 'lecturer')
    if g.staff.role == 'lecturer':
        return redirect(url_for('learning.teaching'))
    years = AcademicYear.query.order_by(AcademicYear.start_date.desc()).all()
    terms = AcademicTerm.query.order_by(AcademicTerm.start_date.desc()).all()
    exams = CollegeExam.query.join(AcademicTerm).order_by(CollegeExam.exam_date, CollegeExam.start_time).all()
    resits = ResitRequest.query.filter_by(status='pending').order_by(ResitRequest.requested_at).all() if g.staff.role in ('registry','committee') else []
    standings = AcademicStanding.query.order_by(AcademicStanding.decided_at.desc()).limit(30).all() if g.staff.role in ('registry','committee') else []
    modules = Module.query.order_by(Module.code).all()
    registrations = (CourseRegistration.query.filter_by(status='pending').order_by(CourseRegistration.requested_at).all()
                     if g.staff.role in ('registry', 'committee') else [])
    deferred_requests = (DeferredExamRequest.query.filter_by(status='pending').order_by(DeferredExamRequest.requested_at).all()
                         if g.staff.role in ('registry', 'committee') else [])
    current_year = next((y for y in years if y.is_current), None)
    pending_deferred_count = DeferredExamRequest.query.filter_by(status='pending').count()
    pending_resit_count = ResitRequest.query.filter_by(status='pending').count()
    pending_registration_count = CourseRegistration.query.filter_by(status='pending').count()
    active_students = Student.query.count()
    return render_template('college_academics/dashboard.html', years=years, terms=terms, exams=exams,
                           resits=resits, standings=standings, modules=modules, registrations=registrations,
                           deferred_requests=deferred_requests,
                           programmes=Programme.query.order_by(Programme.name).all(),
                           academic_rules=AcademicRule.query.order_by(AcademicRule.id).all(),
                           prerequisites=ModulePrerequisite.query.order_by(ModulePrerequisite.module_id).all(),
                           current_year=current_year, active_students=active_students,
                           pending_registration_count=pending_registration_count,
                           pending_resit_count=pending_resit_count,
                           pending_deferred_count=pending_deferred_count)

@college_academics.post('/years')
@login_required
def create_year():
    _role('registry')
    try:
        start, end = date.fromisoformat(request.form['start_date']), date.fromisoformat(request.form['end_date'])
        name = request.form['name'].strip()
        if not name or end <= start: raise ValueError
        overlap = AcademicYear.query.filter(AcademicYear.start_date <= end, AcademicYear.end_date >= start).first()
        if overlap: raise ValueError
        year = AcademicYear(name=name, start_date=start, end_date=end)
        db.session.add(year); db.session.flush(); record_audit('academic_year_created', 'AcademicYear', year.id, {'name': name, 'start_date': start, 'end_date': end}); db.session.commit()
        flash('Academic year created.')
    except (ValueError, KeyError, IntegrityError):
        db.session.rollback(); flash('Check the academic year name and dates. The name must be unique.')
    return redirect(url_for('college_academics.registry_calendar'))

@college_academics.post('/years/<int:year_id>/current')
@login_required
def set_current_year(year_id):
    _role('registry')
    year = db.get_or_404(AcademicYear, year_id)
    if year.is_closed: abort(400)
    AcademicYear.query.update({AcademicYear.is_current: False})
    year.is_current = True
    record_audit('academic_year_set_current', 'AcademicYear', year.id, {'name': year.name})
    db.session.commit(); flash(f'{year.name} is now the current academic year.')
    return redirect(url_for('college_academics.registry_calendar'))

@college_academics.post('/years/<int:year_id>/close')
@login_required
def close_year(year_id):
    _role('registry')
    year = db.get_or_404(AcademicYear, year_id)
    year.is_closed, year.is_current = True, False
    record_audit('academic_year_closed', 'AcademicYear', year.id, {'name': year.name})
    db.session.commit(); flash('Academic year closed. Existing records have been preserved.')
    return redirect(url_for('college_academics.registry_calendar'))

@college_academics.post('/terms')
@login_required
def create_term():
    _role('registry')
    try:
        year = db.get_or_404(AcademicYear, int(request.form['academic_year_id']))
        sem = int(request.form['semester'])
        start, end = date.fromisoformat(request.form['start_date']), date.fromisoformat(request.form['end_date'])
        exam_start = date.fromisoformat(request.form['exam_start']) if request.form.get('exam_start') else None
        exam_end = date.fromisoformat(request.form['exam_end']) if request.form.get('exam_end') else None
        if (year.is_closed or sem not in (1,2) or end <= start
                or start < year.start_date or end > year.end_date
                or bool(exam_start) != bool(exam_end)
                or (exam_start and (exam_end < exam_start or exam_start < year.start_date or exam_end > year.end_date))):
            raise ValueError
        term_overlap = AcademicTerm.query.filter(
            AcademicTerm.academic_year_id == year.id,
            AcademicTerm.start_date <= end, AcademicTerm.end_date >= start).first()
        if term_overlap: raise ValueError
        term = AcademicTerm(academic_year_id=year.id, semester=sem, start_date=start, end_date=end,
                            exam_start=exam_start, exam_end=exam_end,
                            registration_open=request.form.get('registration_open') == '1')
        db.session.add(term)
        db.session.flush(); record_audit('academic_term_created', 'AcademicTerm', term.id, {'academic_year_id': year.id, 'semester': sem, 'start_date': start, 'end_date': end}); db.session.commit(); flash('Semester created.')
    except (ValueError, KeyError, IntegrityError):
        db.session.rollback(); flash('Unable to create semester. Check dates and ensure it does not already exist.')
    return redirect(url_for('college_academics.registry_calendar'))

@college_academics.post('/terms/<int:term_id>/registration')
@login_required
def toggle_registration(term_id):
    _role('registry')
    term = db.get_or_404(AcademicTerm, term_id)
    if term.year.is_closed: abort(400)
    term.registration_open = not term.registration_open
    record_audit('course_registration_window_changed', 'AcademicTerm', term.id, {'registration_open': term.registration_open})
    db.session.commit(); flash('Registration setting updated.')
    return redirect(url_for('college_academics.registry_calendar'))

@college_academics.post('/exams')
@login_required
def create_exam():
    _role('registry')
    try:
        term = db.get_or_404(AcademicTerm, int(request.form['term_id']))
        module = db.get_or_404(Module, int(request.form['module_id']))
        exam_date = date.fromisoformat(request.form['exam_date'])
        start, end = request.form['start_time'], request.form['end_time']
        if term.year.is_closed or not _valid_time_range(start, end): raise ValueError
        if term.exam_start and exam_date < term.exam_start: raise ValueError
        if term.exam_end and exam_date > term.exam_end: raise ValueError
        venue = request.form['venue'].strip()
        if not venue: raise ValueError
        clash = CollegeExam.query.filter(
            CollegeExam.term_id == term.id, CollegeExam.exam_date == exam_date,
            CollegeExam.start_time < end, CollegeExam.end_time > start,
            db.func.lower(CollegeExam.venue) == venue.lower()).first()
        if clash:
            flash(f"Venue clash: {venue} is already booked for {clash.module.code} ({clash.start_time}–{clash.end_time}).")
            return redirect(url_for('college_academics.registry_examinations'))
        # Compare students approved for both modules in this term. This catches
        # timetable clashes even when two different venues are used.
        proposed_students = {r.student_id for r in CourseRegistration.query.filter_by(
            term_id=term.id, module_id=module.id, status='approved').all()}
        existing_exams = CollegeExam.query.filter(
            CollegeExam.term_id == term.id, CollegeExam.exam_date == exam_date,
            CollegeExam.start_time < end, CollegeExam.end_time > start).all()
        for other in existing_exams:
            other_students = {r.student_id for r in CourseRegistration.query.filter_by(
                term_id=term.id, module_id=other.module_id, status='approved').all()}
            overlap = proposed_students.intersection(other_students)
            if overlap:
                flash(f"Student timetable clash: {len(overlap)} student(s) are registered for both {module.code} and {other.module.code} during this time.")
                return redirect(url_for('college_academics.registry_examinations'))
        exam = CollegeExam(term_id=term.id, module_id=module.id, exam_date=exam_date,
                           start_time=start, end_time=end, venue=venue,
                           exam_type=request.form.get('exam_type','End of semester'))
        db.session.add(exam); db.session.flush()
        record_audit('college_exam_scheduled', 'CollegeExam', exam.id, {'term_id': term.id, 'module_id': module.id, 'date': exam_date, 'start': start, 'end': end, 'venue': venue})
        db.session.commit(); flash('Examination scheduled. Venue and known student clashes were checked.')
    except (ValueError, KeyError, IntegrityError):
        db.session.rollback(); flash('Unable to schedule examination. Check the date, time and term.')
    return redirect(url_for('college_academics.registry_examinations'))

@college_academics.post('/course-registrations/<int:registration_id>/review')
@login_required
def review_course_registration(registration_id):
    _role('registry', 'committee')
    item = db.get_or_404(CourseRegistration, registration_id)
    decision = request.form.get('decision')
    if item.status != 'pending' or decision not in ('approved', 'declined'):
        abort(400)
    if item.term.year.is_closed:
        abort(400)
    item.status = decision
    item.reviewed_at = now()
    item.reviewed_by = g.staff.id
    item.review_note = request.form.get('review_note', '').strip()[:300]
    if decision == 'approved':
        previous = (Enrolment.query.filter_by(student_id=item.student_id, module_id=item.module_id)
                    .order_by(Enrolment.attempt.desc()).first())
        if previous and (not previous.approved_at or previous.grade != 'F'):
            db.session.rollback()
            flash('This course already has an active or passed enrolment. The request was not approved.')
            return redirect(url_for('college_academics.registry_registrations'))
        attempt = previous.attempt + 1 if previous else 1
        db.session.add(Enrolment(student_id=item.student_id, module_id=item.module_id, attempt=attempt, term_id=item.term_id))
    if decision == 'approved':
        record_audit('course_registration_approved', 'CourseRegistration', item.id, {'student_id': item.student_id, 'module_id': item.module_id, 'term_id': item.term_id, 'attempt': attempt})
    else:
        record_audit('course_registration_declined', 'CourseRegistration', item.id, {'student_id': item.student_id, 'module_id': item.module_id, 'term_id': item.term_id, 'note': item.review_note})
    db.session.commit()
    flash(f'Course registration {decision}.')
    return redirect(url_for('college_academics.registry_registrations'))

@college_academics.post('/module-prerequisites')
@login_required
def add_module_prerequisite():
    _role('registry')
    module = db.get_or_404(Module, request.form.get('module_id', type=int))
    prerequisite = db.get_or_404(Module, request.form.get('prerequisite_module_id', type=int))
    if module.id == prerequisite.id:
        abort(400)
    # Reject cycles (A requires B while B already depends, directly or indirectly, on A).
    graph = {}
    for edge in ModulePrerequisite.query.all():
        graph.setdefault(edge.module_id, set()).add(edge.prerequisite_module_id)
    pending, visited = [prerequisite.id], set()
    while pending:
        node = pending.pop()
        if node == module.id:
            flash('This prerequisite would create a circular dependency.')
            return redirect(url_for('college_academics.dashboard'))
        if node not in visited:
            visited.add(node)
            pending.extend(graph.get(node, ()))
    if not ModulePrerequisite.query.filter_by(module_id=module.id, prerequisite_module_id=prerequisite.id).first():
        item = ModulePrerequisite(module_id=module.id, prerequisite_module_id=prerequisite.id)
        db.session.add(item)
        db.session.flush()
        record_audit('module_prerequisite_added', 'ModulePrerequisite', item.id,
                     {'module_id': module.id, 'prerequisite_module_id': prerequisite.id})
        db.session.commit()
        flash('Course prerequisite added.')
    return redirect(url_for('college_academics.dashboard'))

@college_academics.post('/module-prerequisites/<int:prerequisite_id>/delete')
@login_required
def delete_module_prerequisite(prerequisite_id):
    _role('registry')
    item = db.get_or_404(ModulePrerequisite, prerequisite_id)
    record_audit('module_prerequisite_removed', 'ModulePrerequisite', item.id,
                 {'module_id': item.module_id, 'prerequisite_module_id': item.prerequisite_module_id})
    db.session.delete(item)
    db.session.commit()
    flash('Course prerequisite removed.')
    return redirect(url_for('college_academics.dashboard'))

@college_academics.get('/student/course-registration')
def student_course_registration():
    from flask import session
    student = db.session.get(Student, session.get('student_id') or 0)
    if not student:
        return redirect(url_for('portal.login'))
    if (student.status or 'active') != 'active':
        abort(403)
    terms = (AcademicTerm.query.join(AcademicYear).filter(AcademicTerm.registration_open.is_(True),
             AcademicYear.is_closed.is_(False)).order_by(AcademicTerm.start_date.desc()).all())
    term_id = request.args.get('term_id', type=int)
    selected_term = db.session.get(AcademicTerm, term_id) if term_id else (terms[0] if terms else None)
    if selected_term and (not selected_term.registration_open or selected_term.year.is_closed):
        selected_term = None
    modules = []
    existing = {}
    prerequisite_map = {}
    if selected_term:
        modules = (Module.query.join(ProgrammeModule, ProgrammeModule.module_id == Module.id)
                   .filter(ProgrammeModule.programme_id == student.programme_id,
                           Module.semester == selected_term.semester).order_by(Module.code).all())
        existing = {r.module_id: r for r in CourseRegistration.query.filter_by(
            student_id=student.id, term_id=selected_term.id).all()}
        edges = ModulePrerequisite.query.filter(ModulePrerequisite.module_id.in_([m.id for m in modules] or [0])).all()
        for edge in edges:
            prerequisite_map.setdefault(edge.module_id, []).append(edge.prerequisite.code)
    programme = db.session.get(Programme, student.programme_id)
    return render_template('college_academics/student_registration.html', s=student, programme=programme, terms=terms,
                           selected_term=selected_term, modules=modules, existing=existing,
                           prerequisite_map=prerequisite_map)

@college_academics.post('/student/course-registration')
def submit_course_registration():
    from flask import session
    from finance import account as fee_account
    student = db.session.get(Student, session.get('student_id') or 0)
    if not student:
        return redirect(url_for('portal.login'))
    if (student.status or 'active') != 'active':
        abort(403)
    try:
        term_id = int(request.form.get('term_id', ''))
    except (TypeError, ValueError):
        abort(400)
    term = db.get_or_404(AcademicTerm, term_id)
    if not term.registration_open or term.year.is_closed:
        abort(400)
    if not fee_account(student.id, term.semester, term.id)['cleared']:
        flash('Please clear the applicable semester fees before submitting course registration.')
        return redirect(url_for('college_academics.student_course_registration', term_id=term.id))
    rule = AcademicRule.query.filter_by(programme_id=student.programme_id, active=True).first()
    allowed = {m.id for m in Module.query.join(ProgrammeModule, ProgrammeModule.module_id == Module.id)
               .filter(ProgrammeModule.programme_id == student.programme_id, Module.semester == term.semester)}
    requested = {int(v) for v in request.form.getlist('module_ids') if v.isdigit()}
    if not requested or not requested.issubset(allowed):
        flash('Select valid courses for your programme and semester.')
        return redirect(url_for('college_academics.student_course_registration', term_id=term.id))
    prerequisite_rows = ModulePrerequisite.query.filter(ModulePrerequisite.module_id.in_(requested)).all()
    missing = []
    from academic_records import latest_attempts
    for prerequisite_row in prerequisite_rows:
        prerequisite_history = (db.session.query(Enrolment, Module)
            .join(Module, Module.id == Enrolment.module_id)
            .filter(Enrolment.student_id == student.id,
                    Enrolment.module_id == prerequisite_row.prerequisite_module_id).all())
        latest_prerequisite = latest_approved_attempts(prerequisite_history)
        passed_prerequisite = bool(latest_prerequisite and latest_prerequisite[0][0].approved_at
                                   and latest_prerequisite[0][0].grade
                                   and latest_prerequisite[0][0].grade != 'F')
        if not passed_prerequisite:
            prerequisite_module = db.session.get(Module, prerequisite_row.prerequisite_module_id)
            target_module = db.session.get(Module, prerequisite_row.module_id)
            missing.append(f"{target_module.code} requires {prerequisite_module.code}")
    if missing:
        flash('Prerequisite requirements not met: ' + '; '.join(missing[:5]))
        return redirect(url_for('college_academics.student_course_registration', term_id=term.id))
    if term.semester == 2 and rule and rule.semester_two_minimum_credits is not None:
        # The Semester 2 threshold applies to Semester 1 in this same academic
        # year, not the student's accumulated credits from previous years.
        from academic_records import latest_approved_attempts, earned_credits
        semester_one_term_ids=[row.id for row in AcademicTerm.query.filter_by(
            academic_year_id=term.academic_year_id,semester=1).all()]
        semester_one_rows=(db.session.query(Enrolment,Module)
            .join(Module,Module.id==Enrolment.module_id)
            .filter(Enrolment.student_id==student.id,
                    Enrolment.term_id.in_(semester_one_term_ids or [-1])).all())
        semester_one_credits=earned_credits(latest_approved_attempts(semester_one_rows))
        if semester_one_credits < rule.semester_two_minimum_credits:
            flash(f"Programme regulations require at least {rule.semester_two_minimum_credits} approved Semester 1 credits in this academic year before Semester 2 registration. Your approved total is {semester_one_credits}.")
            return redirect(url_for('college_academics.student_course_registration', term_id=term.id))
    if rule and rule.maximum_term_credits is not None:
        already_active = {r.module_id for r in CourseRegistration.query.filter(
            CourseRegistration.student_id == student.id, CourseRegistration.term_id == term.id,
            CourseRegistration.status.in_(('pending', 'approved'))).all()}
        total_module_ids = requested | already_active
        requested_credits = sum(m.credits for m in Module.query.filter(Module.id.in_(total_module_ids)).all())
        if requested_credits > rule.maximum_term_credits:
            flash(f"Your selected courses and existing registrations exceed the approved term credit limit of {rule.maximum_term_credits}.")
            return redirect(url_for('college_academics.student_course_registration', term_id=term.id))
    for module_id in requested:
        row = CourseRegistration.query.filter_by(student_id=student.id, module_id=module_id, term_id=term.id).first()
        if row is None:
            db.session.add(CourseRegistration(student_id=student.id, module_id=module_id, term_id=term.id))
        elif row.status in ('declined', 'withdrawn'):
            row.status, row.requested_at, row.reviewed_at, row.reviewed_by, row.review_note = 'pending', now(), None, None, ''
    record_audit('course_registration_submitted', 'CourseRegistration', details={
        'student_id': student.id, 'term_id': term.id, 'module_ids': sorted(requested)
    }, actor_type='student')
    try:
        db.session.commit()
        flash('Your course registration request has been submitted for Registry review.')
    except IntegrityError:
        db.session.rollback()
        flash('Some course requests already exist. Please review your registration status.')
    return redirect(url_for('college_academics.student_course_registration', term_id=term.id))

@college_academics.get('/student/registration-slip/<int:term_id>')
def student_registration_slip(term_id):
    student = db.session.get(Student, session.get('student_id') or 0)
    if not student:
        return redirect(url_for('portal.login'))
    term = db.get_or_404(AcademicTerm, term_id)
    rows = (CourseRegistration.query.filter_by(student_id=student.id, term_id=term.id, status='approved')
            .order_by(CourseRegistration.module_id).all())
    if not rows:
        abort(404)
    programme = db.session.get(Programme, student.programme_id)
    return render_template('college_academics/registration_slip.html', s=student, student=student, programme=programme, term=term, rows=rows)

@college_academics.post('/student/course-registration/<int:registration_id>/withdraw')
def withdraw_course_registration(registration_id):
    from flask import session
    student = db.session.get(Student, session.get('student_id') or 0)
    if not student:
        return redirect(url_for('portal.login'))
    if (student.status or 'active') != 'active':
        abort(403)
    item = db.get_or_404(CourseRegistration, registration_id)
    if item.student_id != student.id or item.status not in ('pending', 'approved'):
        abort(403)
    if not item.term.registration_open or item.term.year.is_closed:
        flash('The add/drop period is closed for this academic term.')
        return redirect(url_for('college_academics.student_course_registration', term_id=item.term_id))
    enrolment = Enrolment.query.filter_by(student_id=student.id, module_id=item.module_id, term_id=item.term_id).first()
    if enrolment and (enrolment.approved_at or enrolment.mark is not None):
        flash('This course already has an assessed or approved result. Contact Registry to request a formal withdrawal.')
        return redirect(url_for('college_academics.student_course_registration', term_id=item.term_id))
    if enrolment:
        db.session.delete(enrolment)
    item.status = 'withdrawn'
    item.review_note = 'Withdrawn by student during the approved add/drop period.'
    item.reviewed_at, item.reviewed_by = now(), None
    record_audit('course_registration_withdrawn', 'CourseRegistration', item.id,
                 {'student_id': student.id, 'module_id': item.module_id, 'term_id': item.term_id}, actor_type='student')
    db.session.commit()
    flash('Course registration withdrawn.')
    return redirect(url_for('college_academics.student_course_registration', term_id=item.term_id))

@college_academics.post('/resits/<int:request_id>/review')
@login_required
def review_resit(request_id):
    _role('registry','committee')
    item = db.get_or_404(ResitRequest, request_id)
    decision = request.form.get('decision')
    if item.status != 'pending' or decision not in ('approved','declined'): abort(400)
    item.status, item.reviewed_at, item.reviewed_by = decision, now(), g.staff.id
    if decision == 'approved':
        previous = Enrolment.query.filter_by(student_id=item.student_id, module_id=item.module_id).order_by(Enrolment.attempt.desc()).first()
        next_attempt = (previous.attempt + 1) if previous else 2
        db.session.add(Enrolment(student_id=item.student_id, module_id=item.module_id, attempt=next_attempt, term_id=item.term_id))
    record_audit('resit_request_reviewed', 'ResitRequest', item.id, {'student_id': item.student_id, 'module_id': item.module_id, 'term_id': item.term_id, 'decision': decision})
    db.session.commit(); flash(f'Resit request {decision}.')
    return redirect(url_for('college_academics.registry_results'))

@college_academics.post('/standing')
@login_required
def set_standing():
    _role('registry','committee')
    student = db.get_or_404(Student, int(request.form['student_id']))
    year = db.get_or_404(AcademicYear, int(request.form['academic_year_id']))
    status = request.form.get('status')
    allowed = {'good_standing','academic_warning','probation','repeat_level','suspended','graduation_review'}
    if status not in allowed: abort(400)
    row = AcademicStanding.query.filter_by(student_id=student.id, academic_year_id=year.id).first()
    if row is None:
        row = AcademicStanding(student_id=student.id, academic_year_id=year.id, decided_by=g.staff.id)
        db.session.add(row)
    row.status, row.note, row.decided_by, row.decided_at = status, request.form.get('note','').strip()[:500], g.staff.id, now()
    db.session.flush()
    record_audit('academic_standing_decided', 'AcademicStanding', row.id, {'student_id': student.id, 'year_id': year.id, 'status': status, 'note': row.note})
    db.session.commit(); flash('Academic standing decision saved.')
    return redirect(url_for('college_academics.dashboard'))

@college_academics.get('/graduation-review/<int:student_id>')
@login_required
def graduation_review(student_id):
    _role('registry','committee')
    student = db.get_or_404(Student, student_id)
    rule = AcademicRule.query.filter_by(programme_id=student.programme_id, active=True).first()
    attempts = (db.session.query(Enrolment, Module).join(Module, Module.id == Enrolment.module_id)
                .filter(Enrolment.student_id == student.id)
                .order_by(Enrolment.module_id, Enrolment.attempt.desc(), Enrolment.id.desc()).all())
    latest = latest_approved_attempts(attempts)
    approved = [(enrolment, module) for enrolment, module in latest
                if enrolment.grade and enrolment.grade != 'F']
    credits = earned_credits(latest)
    signed = SignOff.query.filter_by(student_id=student.id).count()
    required = Competency.query.filter_by(programme_id=student.programme_id).count()
    review = GraduationReview.query.filter_by(student_id=student.id).first()
    cgpa = None
    try:
        from portal import record
        cgpa = record(student)[1]
    except Exception:
        pass
    checks = {
        'credits_configured': bool(rule and rule.required_credits is not None),
        'credits_met': bool(rule and rule.required_credits is not None and credits >= rule.required_credits),
        'cgpa_configured': bool(rule and rule.minimum_cgpa is not None),
        'cgpa_met': bool(rule and rule.minimum_cgpa is not None and cgpa is not None and cgpa >= __import__('decimal').Decimal(str(rule.minimum_cgpa))),
        'competencies_met': (signed >= required) if not rule or rule.require_competencies else True,
    }
    preliminary = checks['credits_configured'] and checks['credits_met'] and (
        (not rule.minimum_cgpa) or (checks['cgpa_configured'] and checks['cgpa_met'])) and checks['competencies_met']
    return render_template('college_academics/graduation.html', student=student, credits=credits,
                           signed=signed, required=required, approved=approved, rule=rule,
                           checks=checks, cgpa=cgpa, preliminary=preliminary, review=review)

@college_academics.post('/graduation-review/<int:student_id>/save')
@login_required
def save_graduation_review(student_id):
    _role('registry','committee')
    student = db.get_or_404(Student, student_id)
    item = GraduationReview.query.filter_by(student_id=student.id).first()
    if item is None:
        item = GraduationReview(student_id=student.id)
        db.session.add(item)
    item.academic_clearance = request.form.get('academic_clearance') == '1'
    item.financial_clearance = request.form.get('financial_clearance') == '1'
    item.document_clearance = request.form.get('document_clearance') == '1'
    item.competency_clearance = request.form.get('competency_clearance') == '1'
    decision = request.form.get('status', 'in_review')
    if decision not in ('in_review', 'recommended', 'not_cleared', 'board_approved'):
        abort(400)
    if decision in ('recommended', 'board_approved') and not all((
        item.academic_clearance, item.financial_clearance,
        item.document_clearance, item.competency_clearance
    )):
        flash('Complete all four clearance checks before recommending or recording Board approval.')
        return redirect(url_for('college_academics.graduation_review', student_id=student.id))
    if decision == 'board_approved':
        rule = AcademicRule.query.filter_by(programme_id=student.programme_id, active=True).first()
        if not rule or rule.required_credits is None:
            flash('Board approval cannot be recorded until approved programme graduation regulations are configured.')
            return redirect(url_for('college_academics.graduation_review', student_id=student.id))
        from portal import record as academic_record
        _rows, current_cgpa, current_credits = academic_record(student)
        competency_total = Competency.query.filter_by(programme_id=student.programme_id).count()
        competency_signed = SignOff.query.filter_by(student_id=student.id).count()
        requirements_met = current_credits >= rule.required_credits
        if rule.minimum_cgpa is not None:
            requirements_met = requirements_met and current_cgpa is not None and current_cgpa >= __import__('decimal').Decimal(str(rule.minimum_cgpa))
        if rule.require_competencies:
            requirements_met = requirements_met and competency_signed >= competency_total
        if not requirements_met:
            flash('The student has not met all configured academic graduation requirements.')
            return redirect(url_for('college_academics.graduation_review', student_id=student.id))
    item.status = decision
    item.note = request.form.get('note', '').strip()[:1000]
    item.reviewed_by, item.reviewed_at = g.staff.id, now()
    db.session.flush()
    record_audit('graduation_clearance_updated', 'GraduationReview', item.id, {
        'student_id': student.id, 'status': decision, 'academic': item.academic_clearance,
        'financial': item.financial_clearance, 'documents': item.document_clearance,
        'competencies': item.competency_clearance, 'note': item.note
    })
    db.session.commit()
    flash('Graduation clearance record saved. This does not itself confer an award.')
    return redirect(url_for('college_academics.graduation_review', student_id=student.id))

@college_academics.post('/academic-rules')
@login_required
def save_academic_rule():
    _role('registry','committee')
    programme = db.get_or_404(Programme, request.form.get('programme_id', type=int))
    def optional_int(key):
        raw = request.form.get(key, '').strip()
        return int(raw) if raw else None
    try:
        required = optional_int('required_credits')
        max_load = optional_int('maximum_term_credits')
        sem2_min = optional_int('semester_two_minimum_credits')
        cgpa_raw = request.form.get('minimum_cgpa', '').strip()
        cgpa = float(cgpa_raw) if cgpa_raw else None
        if any(v is not None and v <= 0 for v in (required, max_load, sem2_min)) or (cgpa is not None and not 0 <= cgpa <= 4):
            raise ValueError
        row = AcademicRule.query.filter_by(programme_id=programme.id).first()
        if row is None:
            row = AcademicRule(programme_id=programme.id)
            db.session.add(row)
        row.required_credits, row.maximum_term_credits = required, max_load
        row.semester_two_minimum_credits, row.minimum_cgpa = sem2_min, cgpa
        row.require_competencies = request.form.get('require_competencies') == '1'
        row.approved_reference = request.form.get('approved_reference', '').strip()[:180]
        row.active = request.form.get('active') == '1'
        if row.active and not row.approved_reference:
            raise ValueError('An approved regulation reference is required before activation.')
        row.updated_by, row.updated_at = g.staff.id, now()
        db.session.flush()
        record_audit('academic_regulations_updated', 'AcademicRule', row.id, {
            'programme_id': programme.id, 'required_credits': required, 'minimum_cgpa': cgpa,
            'maximum_term_credits': max_load, 'semester_two_minimum_credits': sem2_min,
            'active': row.active, 'approved_reference': row.approved_reference
        })
        db.session.commit()
        flash('Programme academic regulations saved. Activate them only after formal institutional approval.')
    except (ValueError, TypeError):
        db.session.rollback()
        flash('Check the academic regulation values. Leave unknown thresholds blank rather than guessing.')
    return redirect(url_for('college_academics.dashboard'))

@college_academics.post('/student/resit-request')
def student_resit_request():
    from flask import session
    student = db.session.get(Student, session.get('student_id') or 0)
    if not student:
        return redirect(url_for('portal.login'))
    try:
        module = db.get_or_404(Module, int(request.form['module_id']))
        previous = Enrolment.query.filter_by(student_id=student.id, module_id=module.id).order_by(Enrolment.attempt.desc()).first()
        if not previous or previous.grade != 'F' or not previous.approved_at:
            abort(400)
        pending = ResitRequest.query.filter_by(student_id=student.id, module_id=module.id, status='pending').first()
        if pending:
            flash('A resit request for this course is already awaiting review.')
        else:
            term_id = request.form.get('term_id', type=int)
            term = db.get_or_404(AcademicTerm, term_id) if term_id else None
            if term and term.year.is_closed:
                abort(400)
            item = ResitRequest(student_id=student.id, module_id=module.id, term_id=term.id if term else None, reason=request.form.get('reason','').strip()[:500])
            db.session.add(item)
            db.session.flush()
            record_audit('resit_request_submitted', 'ResitRequest', item.id, {'student_id': student.id, 'module_id': module.id, 'term_id': item.term_id}, actor_type='student')
            db.session.commit(); flash('Your resit request has been sent to Registry.')
    except (ValueError, KeyError):
        abort(400)
    return redirect(url_for('portal.results'))



@college_academics.post('/student/deferred-exam-request')
def student_deferred_exam_request():
    from flask import session
    student = db.session.get(Student, session.get('student_id') or 0)
    if not student:
        return redirect(url_for('portal.login'))
    exam = db.get_or_404(CollegeExam, request.form.get('exam_id', type=int))
    # The student must have an approved registration for this exact term/module.
    registered = CourseRegistration.query.filter_by(student_id=student.id, module_id=exam.module_id,
                                                       term_id=exam.term_id, status='approved').first()
    if not registered:
        abort(403)
    reason = request.form.get('reason', '').strip()
    if len(reason) < 10:
        flash('Please provide a brief explanation (at least 10 characters).')
        return redirect(url_for('portal.examinations'))
    existing = DeferredExamRequest.query.filter_by(student_id=student.id, exam_id=exam.id).first()
    if existing:
        flash('You have already submitted a request for this examination.')
    else:
        db.session.add(DeferredExamRequest(student_id=student.id, exam_id=exam.id, reason=reason[:1000]))
        try:
            db.session.commit()
            flash('Your deferred examination request has been sent to Registry for review.')
        except IntegrityError:
            db.session.rollback()
            flash('A request for this examination already exists.')
    return redirect(url_for('portal.examinations'))


@college_academics.post('/deferred-exams/<int:request_id>/review')
@login_required
def review_deferred_exam(request_id):
    _role('registry', 'committee')
    item = db.get_or_404(DeferredExamRequest, request_id)
    decision = request.form.get('decision')
    if item.status != 'pending' or decision not in ('approved', 'declined'):
        abort(400)
    item.status = decision
    item.reviewed_at = now()
    item.reviewed_by = g.staff.id
    item.review_note = request.form.get('review_note', '').strip()[:500]
    record_audit('deferred_exam_request_reviewed', 'DeferredExamRequest', item.id, {'student_id': item.student_id, 'exam_id': item.exam_id, 'decision': decision, 'note': item.review_note})
    db.session.commit()
    flash(f'Deferred examination request {decision}.')
    return redirect(url_for('college_academics.registry_results'))


@college_academics.get('/reports/results.csv')
@login_required
def export_results_report():
    _role('registry', 'committee')
    term_id = request.args.get('term_id', type=int)
    query = (db.session.query(Enrolment, Student, Module)
             .join(Student, Student.id == Enrolment.student_id)
             .join(Module, Module.id == Enrolment.module_id))
    if term_id:
        query = query.filter(Enrolment.term_id == term_id)
    rows = query.order_by(Student.index_number, Module.code, Enrolment.attempt).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Index number', 'Student', 'Programme', 'Academic term', 'Module code',
                     'Module title', 'Credits', 'Attempt', 'Mark', 'Grade', 'Result status'])
    for enrolment, student, module in rows:
        term_label = ''
        if enrolment.term_id:
            term = db.session.get(AcademicTerm, enrolment.term_id)
            term_label = f"{term.year.name} Semester {term.semester}" if term else ''
        programme = db.session.get(Programme, student.programme_id)
        status = 'Approved' if enrolment.approved_at else ('Marks entered - pending approval' if enrolment.mark is not None else 'Pending')
        writer.writerow([student.index_number, student.full_name, programme.name if programme else '',
                         term_label, module.code, module.title, module.credits, enrolment.attempt,
                         enrolment.mark if enrolment.approved_at else '',
                         enrolment.grade if enrolment.approved_at else '', status])
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = 'attachment; filename=emery-academic-results.csv'
    record_audit('academic_results_report_exported', 'AcademicReport', details={'term_id': term_id, 'row_count': len(rows)})
    db.session.commit()
    return response

@college_academics.get('/reports/course-registration.csv')
@login_required
def export_course_registration_report():
    _role('registry', 'committee')
    term_id = request.args.get('term_id', type=int)
    query = (db.session.query(CourseRegistration, Student, Module, AcademicTerm, AcademicYear, Programme)
             .join(Student, Student.id == CourseRegistration.student_id)
             .join(Module, Module.id == CourseRegistration.module_id)
             .join(AcademicTerm, AcademicTerm.id == CourseRegistration.term_id)
             .join(AcademicYear, AcademicYear.id == AcademicTerm.academic_year_id)
             .join(Programme, Programme.id == Student.programme_id))
    if term_id:
        query = query.filter(CourseRegistration.term_id == term_id)
    rows = query.order_by(AcademicYear.start_date.desc(), AcademicTerm.semester,
                          Programme.code, Student.index_number, Module.code).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Academic year', 'Semester', 'Programme', 'Student index', 'Student name',
                     'Module code', 'Module title', 'Credits', 'Registration status',
                     'Requested at', 'Reviewed at', 'Review note'])
    for registration, student, module, term, year, programme in rows:
        writer.writerow([year.name, term.semester, programme.name, student.index_number,
                         student.full_name, module.code, module.title, module.credits,
                         registration.status, registration.requested_at.isoformat() if registration.requested_at else '',
                         registration.reviewed_at.isoformat() if registration.reviewed_at else '',
                         registration.review_note])
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = 'attachment; filename=emery-course-registration-report.csv'
    return response
