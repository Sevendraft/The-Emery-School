"""Operational school management for The Emery School International."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib, secrets, time
from functools import wraps
from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for, current_app, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import os, uuid
from sqlalchemy import and_
from models import db, paginate, page_url, record_audit

school_system = Blueprint('school_system', __name__, url_prefix='/school-portal')

def _profile_start_date(raw):
    """Parse an optional ISO employment start date; invalid input clears the field."""
    raw = (raw or '').strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None

@school_system.after_request
def no_cache_school_portal(response):
    response.headers['Cache-Control'] = 'no-store'
    return response

class SchoolAcademicYear(db.Model):
    __tablename__ = 'school_academic_year'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='planned')  # planned, current, closed
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class SchoolClass(db.Model):
    __tablename__ = 'school_class'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    level = db.Column(db.String(30), nullable=False, default='Primary')
    academic_year = db.Column(db.String(20), nullable=False)
    class_teacher_id = db.Column(db.Integer, db.ForeignKey('staff.id'))
    active = db.Column(db.Boolean, nullable=False, default=True)

class SchoolPupil(db.Model):
    __tablename__ = 'school_pupil'
    id = db.Column(db.Integer, primary_key=True)
    admission_number = db.Column(db.String(30), unique=True, nullable=False)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    gender = db.Column(db.String(20))
    class_id = db.Column(db.Integer, db.ForeignKey('school_class.id'))
    guardian_name = db.Column(db.String(150), nullable=False)
    guardian_email = db.Column(db.String(254), nullable=False, index=True)
    guardian_phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.String(300))
    status = db.Column(db.String(20), nullable=False, default='active')
    enrolled_on = db.Column(db.Date, nullable=False, default=date.today)
    school_class = db.relationship(SchoolClass)
    @property
    def full_name(self): return f'{self.first_name} {self.last_name}'

class SchoolStudentAccount(db.Model):
    __tablename__ = 'school_student_account'
    id = db.Column(db.Integer, primary_key=True)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), unique=True, nullable=False, index=True)
    username = db.Column(db.String(30), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    must_change_password = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    pupil = db.relationship(SchoolPupil)

class SchoolAssignment(db.Model):
    __tablename__ = 'school_assignment'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    instructions = db.Column(db.Text, nullable=False)
    class_id = db.Column(db.Integer, db.ForeignKey('school_class.id'), nullable=False, index=True)
    subject = db.Column(db.String(100), nullable=False)
    due_at = db.Column(db.DateTime)
    created_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    published = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    school_class = db.relationship(SchoolClass)

class SchoolAssignmentSubmission(db.Model):
    __tablename__ = 'school_assignment_submission'
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey('school_assignment.id'), nullable=False, index=True)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), nullable=False, index=True)
    answer_text = db.Column(db.Text)
    stored_name = db.Column(db.String(180))
    original_name = db.Column(db.String(180))
    submitted_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    feedback = db.Column(db.Text)
    score = db.Column(db.Float)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('staff.id'))
    reviewed_at = db.Column(db.DateTime)
    assignment = db.relationship(SchoolAssignment)
    pupil = db.relationship(SchoolPupil)
    __table_args__ = (db.UniqueConstraint('assignment_id', 'pupil_id'),)

class SchoolLessonPlan(db.Model):
    __tablename__ = 'school_lesson_plan'
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False, index=True)
    class_id = db.Column(db.Integer, db.ForeignKey('school_class.id'), nullable=False, index=True)
    subject = db.Column(db.String(100), nullable=False)
    week_start = db.Column(db.Date, nullable=False)
    objectives = db.Column(db.Text, nullable=False)
    lesson_content = db.Column(db.Text, nullable=False)
    resources = db.Column(db.Text)
    homework = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    school_class = db.relationship(SchoolClass)
    __table_args__ = (db.UniqueConstraint('staff_id','class_id','subject','week_start'),)

class SchoolParent(db.Model):
    __tablename__ = 'school_parent'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    verified = db.Column(db.Boolean, nullable=False, default=False)
    verification_hash = db.Column(db.String(64))
    verification_expires = db.Column(db.DateTime)
    reset_hash = db.Column(db.String(64))
    reset_expires = db.Column(db.DateTime)
    reset_attempts = db.Column(db.Integer, nullable=False, default=0)
    reset_requested_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class ParentPupil(db.Model):
    __tablename__ = 'parent_pupil'
    parent_id = db.Column(db.Integer, db.ForeignKey('school_parent.id'), primary_key=True)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), primary_key=True)


class SchoolTeacherProfile(db.Model):
    __tablename__ = 'school_teacher_profile'
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    employee_id = db.Column(db.String(40))
    phone = db.Column(db.String(30))
    rank = db.Column(db.String(80))
    department = db.Column(db.String(120))
    designation = db.Column(db.String(100))
    employment_type = db.Column(db.String(40))
    start_date = db.Column(db.Date)
    highest_qualification = db.Column(db.String(160))
    qualification_details = db.Column(db.String(300))
    qualifications = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    staff = db.relationship('Staff', foreign_keys=[staff_id])


class SchoolTeacherAssignment(db.Model):
    __tablename__ = 'school_teacher_assignment'
    id = db.Column(db.Integer, primary_key=True)
    class_id = db.Column(db.Integer, db.ForeignKey('school_class.id'), nullable=False, index=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False, index=True)
    subject = db.Column(db.String(100), nullable=False, default='Class Teacher')
    academic_year = db.Column(db.String(20), nullable=False)
    school_class = db.relationship(SchoolClass)
    staff = db.relationship('Staff', foreign_keys=[staff_id])

class SchoolPupilHistory(db.Model):
    __tablename__ = 'school_pupil_history'
    id = db.Column(db.Integer, primary_key=True)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), nullable=False, index=True)
    from_class = db.Column(db.String(80))
    to_class = db.Column(db.String(80))
    academic_year = db.Column(db.String(20), nullable=False)
    action = db.Column(db.String(20), nullable=False, default='promotion')
    note = db.Column(db.String(300))
    recorded_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    pupil = db.relationship(SchoolPupil)

class SchoolAssessment(db.Model):
    __tablename__ = 'school_assessment'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    class_id = db.Column(db.Integer, db.ForeignKey('school_class.id'), nullable=False)
    term = db.Column(db.String(30), nullable=False)
    academic_year = db.Column(db.String(20), nullable=False)
    max_score = db.Column(db.Float, nullable=False, default=100)
    created_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    school_class = db.relationship(SchoolClass)

class SchoolMark(db.Model):
    __tablename__ = 'school_mark'
    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(db.Integer, db.ForeignKey('school_assessment.id'), nullable=False)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), nullable=False)
    score = db.Column(db.Float, nullable=False)
    comment = db.Column(db.String(500))
    __table_args__ = (db.UniqueConstraint('assessment_id','pupil_id'),)
    assessment = db.relationship(SchoolAssessment)
    pupil = db.relationship(SchoolPupil)

class SchoolReportApproval(db.Model):
    __tablename__ = 'school_report_approval'
    id = db.Column(db.Integer, primary_key=True)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), nullable=False, index=True)
    term = db.Column(db.String(30), nullable=False)
    academic_year = db.Column(db.String(20), nullable=False)
    approved_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    approved_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    pupil = db.relationship(SchoolPupil)
    __table_args__ = (db.UniqueConstraint('pupil_id', 'term', 'academic_year'),)

class SchoolInvoice(db.Model):
    __tablename__ = 'school_invoice'
    id = db.Column(db.Integer, primary_key=True)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'), nullable=False, index=True)
    description = db.Column(db.String(180), nullable=False)
    academic_year = db.Column(db.String(20), nullable=False)
    term = db.Column(db.String(30), nullable=False)
    amount_pesewas = db.Column(db.Integer, nullable=False)
    paid_pesewas = db.Column(db.Integer, nullable=False, default=0)
    due_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    pupil = db.relationship(SchoolPupil)
    @property
    def balance_pesewas(self): return max(0, self.amount_pesewas-self.paid_pesewas)

class SchoolPayment(db.Model):
    __tablename__ = 'school_payment'
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('school_invoice.id'), nullable=False, index=True)
    amount_pesewas = db.Column(db.Integer, nullable=False)
    receipt_number = db.Column(db.String(40), unique=True, nullable=False)
    recorded_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    invoice = db.relationship(SchoolInvoice, backref=db.backref('payments', lazy=True, cascade='all, delete-orphan'))


class SchoolAnnouncement(db.Model):
    __tablename__ = 'school_announcement'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    body = db.Column(db.Text, nullable=False)
    audience = db.Column(db.String(20), nullable=False, default='all')
    published = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class SchoolMessage(db.Model):
    __tablename__ = 'school_message'
    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey('school_parent.id'), nullable=False)
    pupil_id = db.Column(db.Integer, db.ForeignKey('school_pupil.id'))
    subject = db.Column(db.String(180), nullable=False)
    body = db.Column(db.Text, nullable=False)
    sender = db.Column(db.String(10), nullable=False, default='parent')
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    parent = db.relationship(SchoolParent)
    pupil = db.relationship(SchoolPupil)

class SchoolTimetable(db.Model):
    __tablename__ = 'school_timetable'
    id = db.Column(db.Integer, primary_key=True)
    class_id = db.Column(db.Integer, db.ForeignKey('school_class.id'), nullable=False)
    weekday = db.Column(db.Integer, nullable=False)
    start_time = db.Column(db.String(5), nullable=False)
    end_time = db.Column(db.String(5), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    teacher = db.Column(db.String(120))
    room = db.Column(db.String(50))
    school_class = db.relationship(SchoolClass)

def school_staff(view):
    @wraps(view)
    def wrapped(*a, **kw):
        from review import Staff
        g.staff = db.session.get(Staff, session.get('staff_id') or 0)
        if not g.staff or not g.staff.active: return redirect(url_for('review.login', next=request.path))
        if g.staff.role not in ('school_registry','school_teacher'): abort(403)
        teacher_endpoints={'school_system.dashboard','school_system.classes','school_system.pupils','school_system.assessments','school_system.marks','school_system.timetable','school_system.report_card','school_system.teacher_profile','school_system.lesson_plans','school_system.assignments','school_system.assignment_submissions','school_system.review_assignment_submission','school_system.staff_submission_file','school_system.class_register'}
        if g.staff.role=='school_teacher' and request.endpoint not in teacher_endpoints: abort(403)
        return view(*a, **kw)
    return wrapped

def parent_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        g.parent = db.session.get(SchoolParent, session.get('school_parent_id') or 0)
        if not g.parent or not g.parent.active: return redirect(url_for('school_system.parent_login'))
        return view(*a, **kw)
    return wrapped

@school_system.get('/')
@school_staff
def dashboard():
    if g.staff.role=='school_registry':
        return redirect(url_for('school_system.registry_overview'))
    if g.staff.role=='school_teacher':
        assigned_ids=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()]
        pupil_count=SchoolPupil.query.filter(SchoolPupil.class_id.in_(assigned_ids)).count() if assigned_ids else 0
        return render_template('school_portal/staff_dashboard.html', pupils=pupil_count, classes=len(set(assigned_ids)), enquiries=0, invoices=0, assignments=len(assigned_ids), teacher_mode=True, can_manage=False)
    return render_template('school_portal/staff_dashboard.html', pupils=SchoolPupil.query.count(), classes=SchoolClass.query.filter_by(active=True).count(), enquiries=__import__('admissions_models').SchoolEnquiry.query.filter_by(status='new').count(), invoices=SchoolInvoice.query.count(), assignments=SchoolTeacherAssignment.query.count(), teacher_mode=False, can_manage=g.staff.role=='school_registry')

@school_system.route('/academic-years', methods=['GET', 'POST'])
@school_staff
def academic_years():
    if g.staff.role != 'school_registry': abort(403)
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        try:
            start = date.fromisoformat(request.form.get('start_date', ''))
            end = date.fromisoformat(request.form.get('end_date', ''))
        except ValueError:
            start = end = None
        if not name or len(name) > 20 or not start or not end or end <= start:
            flash('Enter a year label and valid start and end dates.', 'error')
        elif SchoolAcademicYear.query.filter_by(name=name).first():
            flash('That academic year already exists.', 'error')
        else:
            db.session.add(SchoolAcademicYear(name=name, start_date=start, end_date=end, status='planned'))
            db.session.commit()
            flash('Academic year created. Set it as current when Registry is ready.', 'success')
        return redirect(url_for('school_system.academic_years'))
    years = SchoolAcademicYear.query.order_by(SchoolAcademicYear.start_date.desc()).all()
    classes_by_year = {y.name: SchoolClass.query.filter_by(academic_year=y.name).count() for y in years}
    return render_template('school_portal/academic_years.html', years=years, classes_by_year=classes_by_year,
                           source_years=[y for y in years if y.status in ('current', 'closed')])

@school_system.post('/academic-years/<int:year_id>/make-current')
@school_staff
def make_academic_year_current(year_id):
    if g.staff.role != 'school_registry': abort(403)
    year = SchoolAcademicYear.query.get_or_404(year_id)
    if year.status == 'closed':
        flash('A closed academic year cannot be reopened. Create a new year instead.', 'error')
    else:
        SchoolAcademicYear.query.filter(SchoolAcademicYear.id != year.id, SchoolAcademicYear.status == 'current').update({'status': 'closed'})
        year.status = 'current'
        db.session.commit()
        flash(f'{year.name} is now the current school year. Previous current year(s) have been closed.', 'success')
    return redirect(url_for('school_system.academic_years'))

@school_system.post('/academic-years/<int:year_id>/close')
@school_staff
def close_academic_year(year_id):
    if g.staff.role != 'school_registry': abort(403)
    year = SchoolAcademicYear.query.get_or_404(year_id)
    if year.status == 'current':
        flash('Set another academic year as current before closing this one.', 'error')
    else:
        year.status = 'closed'
        db.session.commit()
        flash(f'{year.name} has been closed. Historical records remain available.', 'success')
    return redirect(url_for('school_system.academic_years'))

@school_system.post('/academic-years/<int:year_id>/prepare-classes')
@school_staff
def prepare_academic_year_classes(year_id):
    if g.staff.role != 'school_registry': abort(403)
    target_year = SchoolAcademicYear.query.get_or_404(year_id)
    source_name = request.form.get('source_year', '').strip()
    if target_year.status == 'closed':
        flash('You cannot prepare classes in a closed academic year.', 'error')
        return redirect(url_for('school_system.academic_years'))
    source_classes = SchoolClass.query.filter_by(academic_year=source_name).order_by(SchoolClass.name).all()
    if not source_classes:
        flash('Choose a source year that has existing classes.', 'error')
        return redirect(url_for('school_system.academic_years'))
    created = 0
    for old in source_classes:
        # Class names are globally unique in the legacy schema; the year suffix preserves
        # distinct historical class records without renaming the old class.
        new_name = f'{old.name} ({target_year.name})'
        if SchoolClass.query.filter_by(name=new_name).first():
            continue
        new_class = SchoolClass(name=new_name, level=old.level, academic_year=target_year.name, active=True)
        db.session.add(new_class)
        db.session.flush()
        old_assignment = SchoolTeacherAssignment.query.filter_by(class_id=old.id, subject='Class Teacher', academic_year=source_name).first()
        if old_assignment:
            db.session.add(SchoolTeacherAssignment(class_id=new_class.id, staff_id=old_assignment.staff_id,
                                                   subject='Class Teacher', academic_year=target_year.name))
            new_class.class_teacher_id = old_assignment.staff_id
        created += 1
    db.session.commit()
    flash(f'Prepared {created} class(es) for {target_year.name}. Pupil placements are intentionally left for Registry to review individually.', 'success')
    return redirect(url_for('school_system.academic_years'))

@school_system.route('/classes', methods=['GET','POST'])
@school_staff
def classes():
    if request.method=='POST':
        if g.staff.role!='school_registry': abort(403)
        name=request.form.get('name','').strip(); level=request.form.get('level','Primary'); year=request.form.get('academic_year','').strip()
        if not name or not year: flash('Enter a class name and academic year.','error')
        elif SchoolClass.query.filter_by(name=name).first(): flash('That class already exists.','error')
        else:
            db.session.add(SchoolClass(name=name,level=level,academic_year=year)); db.session.commit(); flash('Class created.','success')
        return redirect(url_for('school_system.classes'))
    teacher_mode=g.staff.role=='school_teacher'
    assigned_ids=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()] if teacher_mode else None
    class_query=SchoolClass.query.filter(SchoolClass.id.in_(assigned_ids)) if teacher_mode else SchoolClass.query
    assignment_query=SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id) if teacher_mode else SchoolTeacherAssignment.query
    return render_template('school_portal/classes.html', classes=class_query.order_by(SchoolClass.name).all(), assignments=assignment_query.order_by(SchoolTeacherAssignment.academic_year.desc()).all(), teachers=__import__('review').Staff.query.filter_by(active=True).filter(__import__('review').Staff.role=='school_teacher').all(), teacher_mode=teacher_mode)

@school_system.post('/classes/assign-teacher')
@school_staff
def assign_teacher():
    if g.staff.role!='school_registry': abort(403)
    f=request.form
    try: cid=int(f.get('class_id','')); sid=int(f.get('staff_id',''))
    except ValueError: cid=sid=0
    from review import Staff
    school_class=SchoolClass.query.get(cid); teacher=Staff.query.get(sid)
    subject=f.get('subject','').strip() or 'Class Teacher'
    if not school_class or not teacher or not teacher.active or teacher.role != 'school_teacher':
        flash('Choose a valid class and active teaching staff member.','error')
    else:
        duplicate=SchoolTeacherAssignment.query.filter_by(class_id=cid,staff_id=sid,subject=subject[:100],academic_year=school_class.academic_year).first()
        if duplicate:
            flash('That teacher already has this responsibility for the selected class.','error')
        else:
            if subject.lower()=='class teacher':
                existing=SchoolTeacherAssignment.query.filter_by(class_id=cid,subject='Class Teacher',academic_year=school_class.academic_year).first()
                if existing:
                    existing.staff_id=sid
                else:
                    db.session.add(SchoolTeacherAssignment(class_id=cid,staff_id=sid,subject='Class Teacher',academic_year=school_class.academic_year))
                school_class.class_teacher_id=sid
            else:
                db.session.add(SchoolTeacherAssignment(class_id=cid,staff_id=sid,subject=subject[:100],academic_year=school_class.academic_year))
            db.session.commit(); flash('Teacher assignment saved.','success')
    return redirect(url_for('school_system.classes'))

@school_system.post('/pupils/<int:pupil_id>/promote')
@school_staff
def promote_pupil(pupil_id):
    pupil=SchoolPupil.query.get_or_404(pupil_id)
    try: target_id=int(request.form.get('class_id',''))
    except ValueError: target_id=0
    target=SchoolClass.query.get(target_id)
    current=pupil.school_class
    if not target or not target.active:
        flash('Choose an active destination class.','error')
    elif current and current.level != target.level:
        flash('A pupil cannot be moved between Preschool and Primary using the class-promotion action. Use the transfer workflow and confirm the placement with Registry.','error')
    elif pupil.class_id==target.id:
        flash('The pupil is already in that class.','error')
    else:
        previous=current.name if current else 'Unassigned'
        action='promotion' if current and current.level==target.level else 'placement'
        db.session.add(SchoolPupilHistory(pupil_id=pupil.id,from_class=previous,to_class=target.name,academic_year=target.academic_year,action=action,note=request.form.get('note','')[:300],recorded_by=g.staff.id))
        pupil.class_id=target.id; db.session.commit(); flash(f'{pupil.full_name} has been moved to {target.name}.','success')
    return redirect(url_for('school_system.pupils'))

@school_system.route('/pupils', methods=['GET','POST'])
@school_staff
def pupils():
    if request.method=='POST':
        if g.staff.role!='school_registry': abort(403)
        f=request.form
        try: dob=date.fromisoformat(f.get('date_of_birth',''))
        except ValueError: dob=None
        required=[f.get('first_name','').strip(),f.get('last_name','').strip(),f.get('guardian_name','').strip(),f.get('guardian_email','').strip().lower(),f.get('guardian_phone','').strip()]
        if not dob or not all(required): flash('Complete all required pupil and guardian details.','error')
        else:
            pupil=SchoolPupil(admission_number='EM-'+datetime.utcnow().strftime('%y%m%d')+'-'+__import__('secrets').token_hex(2).upper(),first_name=required[0],last_name=required[1],date_of_birth=dob,gender=f.get('gender'),class_id=int(f['class_id']) if f.get('class_id') else None,guardian_name=required[2],guardian_email=required[3],guardian_phone=required[4],address=f.get('address','').strip() or None)
            db.session.add(pupil); db.session.commit(); flash(f'Pupil record created: {pupil.admission_number}','success'); return redirect(url_for('school_system.pupils'))
    if g.staff.role=='school_teacher':
        assigned_ids=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()]
        pupil_query=SchoolPupil.query.filter(SchoolPupil.class_id.in_(assigned_ids)) if assigned_ids else SchoolPupil.query.filter(db.false())
        pupil_rows, page, pages, total = paginate(pupil_query.order_by(SchoolPupil.last_name), request.args.get('page',1,type=int))
        pupil_ids=[p.id for p in pupil_rows]
        history=SchoolPupilHistory.query.filter(SchoolPupilHistory.pupil_id.in_(pupil_ids)).order_by(SchoolPupilHistory.created_at.desc()).limit(100).all() if pupil_ids else []
    else:
        pupil_rows, page, pages, total = paginate(SchoolPupil.query.order_by(SchoolPupil.last_name), request.args.get('page',1,type=int))
        history=SchoolPupilHistory.query.order_by(SchoolPupilHistory.created_at.desc()).limit(100).all()
    return render_template('school_portal/pupils.html', pupils=pupil_rows, classes=SchoolClass.query.filter_by(active=True).all(), history=history, teacher_mode=g.staff.role=='school_teacher', page=page, pages=pages, total=total, page_link=page_url('school_system.pupils'))

@school_system.route('/teachers', methods=['GET','POST'])
@school_staff
def teachers():
    if g.staff.role!='school_registry': abort(403)
    from review import Staff
    if request.method=='POST':
        email=request.form.get('email','').strip().lower(); password=request.form.get('password',''); full_name=request.form.get('full_name','').strip(); phone=request.form.get('phone','').strip()
        if not email or '@' not in email or len(password)<12 or not full_name:
            flash('Enter a valid email and a password of at least 12 characters.','error')
        elif Staff.query.filter_by(email=email).first():
            flash('A staff account already uses that email address.','error')
        else:
            teacher=Staff(email=email,password_hash=generate_password_hash(password),role='school_teacher',active=True)
            db.session.add(teacher); db.session.flush()
            db.session.add(SchoolTeacherProfile(staff_id=teacher.id,full_name=full_name[:150],phone=phone[:30] or None,designation=request.form.get('designation','').strip()[:100] or None,qualifications=request.form.get('qualifications','').strip()[:500] or None,
                employee_id=request.form.get('employee_id','').strip()[:40] or None,
                rank=request.form.get('rank','').strip()[:80] or None,
                department=request.form.get('department','').strip()[:120] or None,
                employment_type=request.form.get('employment_type','').strip()[:40] or None,
                start_date=_profile_start_date(request.form.get('start_date','')),
                highest_qualification=request.form.get('highest_qualification','').strip()[:160] or None,
                qualification_details=request.form.get('qualification_details','').strip()[:300] or None))
            db.session.commit(); flash('School teacher account and profile created. Assign the teacher to classes below.','success')
        return redirect(url_for('school_system.teachers'))
    teachers, page, pages, total = paginate(Staff.query.filter_by(role='school_teacher').order_by(Staff.email), request.args.get('page',1,type=int))
    return render_template('school_portal/teachers.html',teachers=teachers,profiles={p.staff_id:p for p in SchoolTeacherProfile.query.all()},assignments=SchoolTeacherAssignment.query.order_by(SchoolTeacherAssignment.academic_year.desc()).all(), page=page, pages=pages, total=total, page_link=page_url('school_system.teachers'))

@school_system.route('/teacher-profile', methods=['GET','POST'])
@school_staff
def teacher_profile():
    if g.staff.role not in ('school_teacher','school_registry'): abort(403)
    try: target_id=int(request.args.get('staff_id') or g.staff.id)
    except ValueError: abort(404)
    if g.staff.role=='school_teacher' and target_id!=g.staff.id: abort(403)
    from review import Staff
    target=Staff.query.filter_by(id=target_id,role='school_teacher').first_or_404()
    profile=SchoolTeacherProfile.query.filter_by(staff_id=target.id).first()
    if request.method=='POST':
        if g.staff.role!='school_teacher' and g.staff.role!='school_registry': abort(403)
        full_name=request.form.get('full_name','').strip()
        if not full_name:
            flash('Enter the teacher name.','error')
        else:
            if not profile:
                profile=SchoolTeacherProfile(staff_id=target.id,full_name=full_name[:150]); db.session.add(profile)
            profile.full_name=full_name[:150]; profile.phone=request.form.get('phone','').strip()[:30] or None
            profile.employee_id=request.form.get('employee_id','').strip()[:40] or None
            profile.rank=request.form.get('rank','').strip()[:80] or None
            profile.department=request.form.get('department','').strip()[:120] or None
            profile.designation=request.form.get('designation','').strip()[:100] or None
            profile.employment_type=request.form.get('employment_type','').strip()[:40] or None
            profile.start_date=_profile_start_date(request.form.get('start_date',''))
            profile.highest_qualification=request.form.get('highest_qualification','').strip()[:160] or None
            profile.qualification_details=request.form.get('qualification_details','').strip()[:300] or None
            profile.qualifications=request.form.get('qualifications','').strip()[:500] or None
            db.session.commit(); flash('Teacher profile updated.','success')
            return redirect(url_for('school_system.teacher_profile',staff_id=target.id) if g.staff.role=='school_registry' else url_for('school_system.teacher_profile'))
    return render_template('school_portal/teacher_profile.html',teacher=target,profile=profile)

@school_system.route('/pupils/<int:pupil_id>/edit', methods=['GET','POST'])
@school_staff
def edit_pupil(pupil_id):
    pupil=SchoolPupil.query.get_or_404(pupil_id)
    if request.method=='POST':
        f=request.form
        try: dob=date.fromisoformat(f.get('date_of_birth',''))
        except ValueError: dob=None
        first=f.get('first_name','').strip(); last=f.get('last_name','').strip()
        guardian=f.get('guardian_name','').strip(); email=f.get('guardian_email','').strip().lower(); phone=f.get('guardian_phone','').strip()
        if not all([dob,first,last,guardian,email,phone]) or '@' not in email:
            flash('Complete the required pupil and guardian details using a valid email address.','error')
        else:
            pupil.first_name=first[:80]; pupil.last_name=last[:80]; pupil.date_of_birth=dob
            pupil.gender=f.get('gender','')[:20] or None; pupil.guardian_name=guardian[:150]
            pupil.guardian_email=email[:254]; pupil.guardian_phone=phone[:30]
            pupil.address=f.get('address','').strip()[:300] or None
            db.session.commit(); flash('Pupil record updated.','success')
            return redirect(url_for('school_system.pupils'))
    return render_template('school_portal/edit_pupil.html',pupil=pupil)

@school_system.post('/pupils/<int:pupil_id>/status')
@school_staff
def update_pupil_status(pupil_id):
    pupil=SchoolPupil.query.get_or_404(pupil_id)
    status=request.form.get('status','').strip()
    if status not in ('active','withdrawn','transferred','completed'):
        abort(400)
    if status != pupil.status:
        pupil.status=status
        if status != 'active':
            db.session.add(SchoolPupilHistory(pupil_id=pupil.id,from_class=pupil.school_class.name if pupil.school_class else 'Unassigned',to_class=status.title(),academic_year=pupil.school_class.academic_year if pupil.school_class else str(date.today().year),action=status,note=request.form.get('note','')[:300],recorded_by=g.staff.id))
        db.session.commit(); flash(f'{pupil.full_name} status updated to {status}.','success')
    return redirect(url_for('school_system.pupils'))

@school_system.route('/assessments', methods=['GET','POST'])
@school_staff
def assessments():
    classes=SchoolClass.query.filter_by(active=True).all()
    if g.staff.role=='school_teacher':
        assigned_ids=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()]
        classes=SchoolClass.query.filter(SchoolClass.id.in_(assigned_ids)).all() if assigned_ids else []
    if request.method=='POST':
        if g.staff.role not in ('school_registry','school_teacher'): abort(403)
        f=request.form
        try: maximum=float(f.get('max_score','100')); cid=int(f.get('class_id',''))
        except ValueError: maximum=0; cid=0
        school_class=SchoolClass.query.get(cid)
        term=f.get('term','').strip(); academic_year=f.get('academic_year','').strip()
        assigned=(g.staff.role!='school_teacher' or SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=cid,academic_year=academic_year).first())
        if (not f.get('title','').strip() or not f.get('subject','').strip() or maximum<=0 or maximum>1000
                or not school_class or not school_class.active or school_class.academic_year!=academic_year
                or not term or len(term)>30 or not academic_year or len(academic_year)>20 or not assigned):
            flash('Enter a title, subject, valid term, matching academic year, active class and maximum score (up to 1,000).','error')
        else:
            db.session.add(SchoolAssessment(title=f['title'].strip()[:150],subject=f['subject'].strip()[:100],class_id=cid,term=term,academic_year=academic_year,max_score=maximum,created_by=g.staff.id)); db.session.commit(); flash('Assessment created.','success')
        return redirect(url_for('school_system.assessments'))
    assessment_query=SchoolAssessment.query
    if g.staff.role=='school_teacher':
        assigned_ids=[c.id for c in classes]
        assessment_query=assessment_query.filter(SchoolAssessment.class_id.in_(assigned_ids)) if assigned_ids else assessment_query.filter(db.false())
    assessments, page, pages, total = paginate(assessment_query.order_by(SchoolAssessment.id.desc()), request.args.get('page',1,type=int))
    return render_template('school_portal/assessments.html',classes=classes,assessments=assessments,page=page,pages=pages,total=total,page_link=page_url('school_system.assessments'))

@school_system.route('/assessments/<int:assessment_id>', methods=['GET','POST'])
@school_staff
def marks(assessment_id):
    assessment=SchoolAssessment.query.get_or_404(assessment_id)
    if g.staff.role=='school_teacher' and not SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=assessment.class_id).first(): abort(403)
    pupils=SchoolPupil.query.filter_by(class_id=assessment.class_id,status='active').all()
    if request.method=='POST':
        updates=[]; invalid=[]
        for pupil in pupils:
            raw=request.form.get('mark_'+str(pupil.id),'').strip()
            if not raw:
                continue
            try:
                score=float(raw)
                if not (0<=score<=assessment.max_score): raise ValueError
            except (TypeError, ValueError):
                invalid.append(pupil.admission_number)
                continue
            updates.append((pupil,score,request.form.get('comment_'+str(pupil.id),'').strip()[:500]))
        if invalid:
            db.session.rollback()
            flash('No marks were saved. Check the scores for: '+', '.join(invalid[:8])+'. Scores must be between zero and the assessment maximum.','error')
        else:
            changed_pupils=[]
            for pupil,score,comment in updates:
                mark=SchoolMark.query.filter_by(assessment_id=assessment.id,pupil_id=pupil.id).first()
                changed=(mark is None or mark.score != score or (mark.comment or '') != comment)
                if not mark:
                    mark=SchoolMark(assessment_id=assessment.id,pupil_id=pupil.id); db.session.add(mark)
                mark.score=score; mark.comment=comment
                if changed:
                    changed_pupils.append(pupil.id)
                    SchoolReportApproval.query.filter_by(
                        pupil_id=pupil.id, term=assessment.term,
                        academic_year=assessment.academic_year).delete(synchronize_session=False)
            record_audit('school_assessment_marks_saved','SchoolAssessment',assessment.id,{
                'class_id':assessment.class_id,'subject':assessment.subject,'term':assessment.term,
                'academic_year':assessment.academic_year,'updated_pupil_ids':changed_pupils,
                'report_approvals_withdrawn':len(changed_pupils)})
            db.session.commit(); flash('Assessment marks saved. Any previously released report changed by this update has been withdrawn for Registry review.','success')
    marks={m.pupil_id:m for m in SchoolMark.query.filter_by(assessment_id=assessment.id).all()}
    return render_template('school_portal/marks.html',assessment=assessment,pupils=pupils,marks=marks)

@school_system.route('/fees', methods=['GET','POST'])
@school_staff
def fees():
    if g.staff.role!='school_registry': abort(403)
    pupils=SchoolPupil.query.order_by(SchoolPupil.last_name).all()
    if request.method=='POST':
        f=request.form
        try:
            amount=int((Decimal(f.get('amount','0'))*100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
            pid=int(f.get('pupil_id',''))
        except (ValueError, InvalidOperation): amount=0; pid=0
        pupil=SchoolPupil.query.get(pid)
        if not pupil or amount<=0 or amount>100_000_000 or not f.get('description','').strip(): flash('Enter a pupil, description and positive amount.','error')
        else:
            due=None
            try: due=date.fromisoformat(f.get('due_date','')) if f.get('due_date') else None
            except ValueError: pass
            invoice=SchoolInvoice(pupil_id=pid,description=f['description'].strip(),academic_year=f.get('academic_year','').strip(),term=f.get('term','Term 1'),amount_pesewas=amount,due_date=due); db.session.add(invoice); db.session.flush(); record_audit('school_invoice_created','SchoolInvoice',invoice.id,{'pupil_id':pid,'amount_pesewas':amount,'academic_year':invoice.academic_year,'term':invoice.term}); db.session.commit(); flash('School fee invoice created.','success')
        return redirect(url_for('school_system.fees'))
    invoices, page, pages, total = paginate(SchoolInvoice.query.order_by(SchoolInvoice.id.desc()), request.args.get('page',1,type=int))
    return render_template('school_portal/fees.html',pupils=pupils,invoices=invoices,page=page,pages=pages,total=total,page_link=page_url('school_system.fees'))

@school_system.post('/fees/<int:invoice_id>/record-payment')
@school_staff
def record_payment(invoice_id):
    if g.staff.role!='school_registry': abort(403)
    invoice=SchoolInvoice.query.get_or_404(invoice_id)
    try:
        paid=int((Decimal(request.form.get('amount','0'))*100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except (ValueError, InvalidOperation): paid=0
    if paid<=0 or paid>invoice.balance_pesewas: flash('Enter a valid payment not exceeding the outstanding balance.','error')
    else:
        import secrets
        payment=SchoolPayment(invoice_id=invoice.id,amount_pesewas=paid,receipt_number='ESI-'+secrets.token_hex(5).upper(),recorded_by=g.staff.id)
        invoice.paid_pesewas+=paid; db.session.add(payment); db.session.flush()
        record_audit('school_fee_payment_recorded','SchoolPayment',payment.id,{'invoice_id':invoice.id,'amount_pesewas':paid,'receipt_number':payment.receipt_number})
        db.session.commit(); flash(f'Payment recorded. Receipt: {payment.receipt_number}','success')
    return redirect(url_for('school_system.fees'))

@school_system.get('/fees/receipt/<int:payment_id>')
@school_staff
def staff_fee_receipt(payment_id):
    if g.staff.role != 'school_registry': abort(403)
    payment = SchoolPayment.query.get_or_404(payment_id)
    return render_template('school_portal/fee_receipt.html', payment=payment)

@school_system.get('/parent/fees/receipt/<int:payment_id>')
@parent_required
def parent_fee_receipt(payment_id):
    payment = SchoolPayment.query.get_or_404(payment_id)
    linked = ParentPupil.query.filter_by(parent_id=g.parent.id, pupil_id=payment.invoice.pupil_id).first()
    if not linked: abort(404)
    return render_template('school_portal/fee_receipt.html', payment=payment, parent_view=True)

@school_system.route('/announcements', methods=['GET','POST'])
@school_staff
def announcements():
    if request.method=='POST':
        title=request.form.get('title','').strip(); body=request.form.get('body','').strip(); audience=request.form.get('audience','all')
        if title and body and audience in ('all','parents','students'):
            db.session.add(SchoolAnnouncement(title=title,body=body,audience=audience,created_by=g.staff.id)); db.session.commit(); flash('Announcement published.','success')
        else: flash('Enter a title, message and valid audience.','error')
        return redirect(url_for('school_system.announcements'))
    announcements, page, pages, total = paginate(SchoolAnnouncement.query.order_by(SchoolAnnouncement.created_at.desc()), request.args.get('page',1,type=int))
    return render_template('school_portal/announcements.html',announcements=announcements,page=page,pages=pages,total=total,page_link=page_url('school_system.announcements'))

@school_system.route('/timetable', methods=['GET','POST'])
@school_staff
def timetable():
    classes=SchoolClass.query.filter_by(active=True).all()
    if g.staff.role=='school_teacher':
        assigned_ids=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()]
        classes=SchoolClass.query.filter(SchoolClass.id.in_(assigned_ids)).all() if assigned_ids else []
    if request.method=='POST':
        if g.staff.role!='school_registry': abort(403)
        f=request.form
        try: cid=int(f.get('class_id','')); weekday=int(f.get('weekday','')); start=f.get('start_time',''); end=f.get('end_time','')
        except ValueError: cid=-1; weekday=-1; start=end=''
        if not SchoolClass.query.get(cid) or weekday not in range(5) or not start or not end or start>=end or not f.get('subject','').strip(): flash('Check the timetable details.','error')
        else: db.session.add(SchoolTimetable(class_id=cid,weekday=weekday,start_time=start,end_time=end,subject=f['subject'].strip(),teacher=f.get('teacher','').strip(),room=f.get('room','').strip())); db.session.commit(); flash('Timetable entry added.','success')
        return redirect(url_for('school_system.timetable'))
    slot_query=SchoolTimetable.query
    if g.staff.role=='school_teacher':
        assigned_ids=[c.id for c in classes]
        slot_query=slot_query.filter(SchoolTimetable.class_id.in_(assigned_ids)) if assigned_ids else slot_query.filter(db.false())
    return render_template('school_portal/timetable.html',classes=classes,slots=slot_query.order_by(SchoolTimetable.weekday,SchoolTimetable.start_time).all())

@school_system.route('/student/login', methods=['GET','POST'])
def student_login():
    if request.method == 'POST':
        username = request.form.get('username','').strip().upper()
        account = SchoolStudentAccount.query.filter_by(username=username, active=True).first()
        if account and account.pupil.status == 'active' and check_password_hash(account.password_hash, request.form.get('password','')):
            session.clear(); session['school_student_id'] = account.id
            session['remember_me'] = request.form.get('remember_me') == 'on'
            session['last_activity'] = time.time(); session.permanent = True
            return redirect(url_for('school_system.student_dashboard'))
        flash('Sign-in failed. Check your student number and password, or contact the school office.','error')
    return render_template('school_portal/student_login.html')

def student_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.student_account = db.session.get(SchoolStudentAccount, session.get('school_student_id') or 0)
        if not g.student_account or not g.student_account.active or g.student_account.pupil.status != 'active':
            session.pop('school_student_id', None)
            return redirect(url_for('school_system.student_login'))
        if g.student_account.must_change_password and request.endpoint not in ('school_system.student_dashboard','school_system.student_logout'):
            return redirect(url_for('school_system.student_dashboard'))
        g.pupil = g.student_account.pupil
        return view(*args, **kwargs)
    return wrapped

@school_system.get('/student/id-card')
@student_required
def student_id_card():
    return render_template('school_portal/student_id_card.html',pupil=g.pupil)

@school_system.post('/student/logout')
@student_required
def student_logout():
    session.pop('school_student_id', None)
    return redirect(url_for('school_system.student_login'))

@school_system.route('/student', methods=['GET','POST'])
@student_required
def student_dashboard():
    if request.method == 'POST':
        if not g.student_account.must_change_password:
            abort(403)
        password = request.form.get('new_password','')
        if len(password) < 12:
            flash('Choose a password of at least 12 characters.','error')
        else:
            g.student_account.password_hash = generate_password_hash(password)
            g.student_account.must_change_password = False
            db.session.commit(); flash('Your password has been updated.','success')
        return redirect(url_for('school_system.student_dashboard'))
    pupil = g.pupil
    timetable_rows = SchoolTimetable.query.filter_by(class_id=pupil.class_id).order_by(SchoolTimetable.weekday,SchoolTimetable.start_time).all() if pupil.class_id else []
    assignments = SchoolAssignment.query.filter_by(class_id=pupil.class_id,published=True).order_by(SchoolAssignment.due_at.desc()).all() if pupil.class_id else []
    submissions = {x.assignment_id:x for x in SchoolAssignmentSubmission.query.filter_by(pupil_id=pupil.id).all()}
    invoices = SchoolInvoice.query.filter_by(pupil_id=pupil.id).order_by(SchoolInvoice.created_at.desc()).all()
    announcements = SchoolAnnouncement.query.filter(SchoolAnnouncement.published.is_(True), SchoolAnnouncement.audience.in_(['all','students'])).order_by(SchoolAnnouncement.created_at.desc()).all()
    return render_template('school_portal/student_dashboard.html',pupil=pupil,timetable_rows=timetable_rows,assignments=assignments,submissions=submissions,invoices=invoices,announcements=announcements)

@school_system.post('/student/assignments/<int:assignment_id>/submit')
@student_required
def student_submit_assignment(assignment_id):
    assignment = SchoolAssignment.query.filter_by(id=assignment_id,class_id=g.pupil.class_id,published=True).first_or_404()
    answer = request.form.get('answer_text','').strip()
    upload = request.files.get('submission_file')
    if not answer and (not upload or not upload.filename):
        flash('Write an answer or attach your completed assignment.','error')
        return redirect(url_for('school_system.student_dashboard'))
    submission = SchoolAssignmentSubmission.query.filter_by(assignment_id=assignment.id,pupil_id=g.pupil.id).first()
    if submission and submission.reviewed_at:
        flash('This assignment has already been reviewed. Contact your teacher if you need to resubmit.','error')
        return redirect(url_for('school_system.student_dashboard'))
    stored = original = None
    if upload and upload.filename:
        ext = os.path.splitext(upload.filename)[1].lower()
        signatures = {'.pdf': (b'%PDF-',), '.jpg': (b'\xff\xd8\xff',), '.jpeg': (b'\xff\xd8\xff',),
                      '.png': (b'\x89PNG\r\n\x1a\n',), '.doc': (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1',),
                      '.docx': (b'PK\x03\x04',)}
        head = upload.stream.read(8); upload.stream.seek(0)
        if ext not in signatures or not any(head.startswith(sig) for sig in signatures[ext]):
            flash('The file content does not match a supported PDF, Word, JPG or PNG document.','error')
            return redirect(url_for('school_system.student_dashboard'))
        original = secure_filename(upload.filename)[:180]
        stored = f'school-submission-{uuid.uuid4().hex}{ext}'
        folder = os.path.join(current_app.config['UPLOAD_DIR'],'school_submissions')
        os.makedirs(folder,exist_ok=True); upload.save(os.path.join(folder,stored))
    if not submission:
        submission = SchoolAssignmentSubmission(assignment_id=assignment.id,pupil_id=g.pupil.id)
        db.session.add(submission)
    submission.answer_text=answer or None
    if stored:
        if submission.stored_name:
            try: os.remove(os.path.join(current_app.config['UPLOAD_DIR'],'school_submissions',submission.stored_name))
            except OSError: pass
        submission.stored_name=stored; submission.original_name=original
    submission.submitted_at=datetime.utcnow(); db.session.commit()
    flash('Your assignment has been submitted.','success')
    return redirect(url_for('school_system.student_dashboard'))

@school_system.route('/student-accounts', methods=['GET','POST'])
@school_staff
def student_accounts():
    if g.staff.role != 'school_registry': abort(403)
    if request.method == 'POST':
        try: pupil_id=int(request.form.get('pupil_id',''))
        except ValueError: pupil_id=0
        pupil=SchoolPupil.query.get(pupil_id); password=request.form.get('temporary_password','')
        if not pupil or pupil.status!='active' or len(password)<12:
            flash('Select an active pupil and enter a temporary password of at least 12 characters.','error')
        elif SchoolStudentAccount.query.filter_by(pupil_id=pupil.id).first():
            flash('That pupil already has a student login.','error')
        else:
            account=SchoolStudentAccount(pupil_id=pupil.id,username=pupil.admission_number,password_hash=generate_password_hash(password),must_change_password=True)
            db.session.add(account); db.session.commit()
            flash(f"Student login created. Username: {account.username}. Give the temporary password securely to the student/guardian.",'success')
        return redirect(url_for('school_system.student_accounts'))
    pupils=SchoolPupil.query.filter_by(status='active').order_by(SchoolPupil.last_name).all()
    accounts, page, pages, total = paginate(SchoolStudentAccount.query.order_by(SchoolStudentAccount.created_at.desc()), request.args.get('page',1,type=int))
    return render_template('school_portal/student_accounts.html',pupils=pupils,accounts=accounts,page=page,pages=pages,total=total,page_link=page_url('school_system.student_accounts'))

@school_system.route('/lesson-plans', methods=['GET','POST'])
@school_staff
def lesson_plans():
    if g.staff.role not in ('school_registry','school_teacher'): abort(403)
    assigned=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()] if g.staff.role=='school_teacher' else None
    classes=SchoolClass.query.filter(SchoolClass.id.in_(assigned)).all() if assigned is not None and assigned else ( [] if assigned is not None else SchoolClass.query.filter_by(active=True).all())
    if request.method=='POST':
        try: cid=int(request.form.get('class_id','')); week=date.fromisoformat(request.form.get('week_start',''))
        except (ValueError,TypeError): cid=0; week=None
        subject=request.form.get('subject','').strip()
        if not week or week.weekday()!=0 or not any(c.id==cid for c in classes) or not subject or not request.form.get('objectives','').strip() or not request.form.get('lesson_content','').strip():
            flash('Choose an assigned class, a Monday week-start date, subject, objectives and lesson content.','error')
        else:
            plan=SchoolLessonPlan.query.filter_by(staff_id=g.staff.id,class_id=cid,subject=subject,week_start=week).first()
            if not plan: plan=SchoolLessonPlan(staff_id=g.staff.id,class_id=cid,subject=subject,week_start=week); db.session.add(plan)
            plan.objectives=request.form['objectives'].strip(); plan.lesson_content=request.form['lesson_content'].strip(); plan.resources=request.form.get('resources','').strip() or None; plan.homework=request.form.get('homework','').strip() or None
            db.session.commit(); flash('Weekly lesson plan saved.','success')
        return redirect(url_for('school_system.lesson_plans'))
    query=SchoolLessonPlan.query
    if g.staff.role=='school_teacher': query=query.filter_by(staff_id=g.staff.id)
    plans=query.order_by(SchoolLessonPlan.week_start.desc()).limit(100).all()
    return render_template('school_portal/lesson_plans.html',classes=classes,plans=plans,teacher_mode=g.staff.role=='school_teacher')

@school_system.route('/assignments', methods=['GET','POST'])
@school_staff
def assignments():
    if g.staff.role not in ('school_registry','school_teacher'): abort(403)
    assigned=[a.class_id for a in SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id).all()] if g.staff.role=='school_teacher' else None
    classes=SchoolClass.query.filter(SchoolClass.id.in_(assigned)).all() if assigned is not None and assigned else ([] if assigned is not None else SchoolClass.query.filter_by(active=True).all())
    if request.method=='POST':
        try: cid=int(request.form.get('class_id','')); due=datetime.fromisoformat(request.form.get('due_at','')) if request.form.get('due_at') else None
        except ValueError: cid=0; due=None
        subject=request.form.get('subject','').strip(); title=request.form.get('title','').strip(); instructions=request.form.get('instructions','').strip()
        if not any(c.id==cid for c in classes) or not subject or not title or not instructions:
            flash('Complete the assignment details and choose one of your assigned classes.','error')
        else:
            db.session.add(SchoolAssignment(title=title[:180],instructions=instructions,class_id=cid,subject=subject[:100],due_at=due,created_by=g.staff.id,published=request.form.get('published')=='on'))
            db.session.commit(); flash('Assignment saved.','success')
        return redirect(url_for('school_system.assignments'))
    query=SchoolAssignment.query
    if g.staff.role=='school_teacher': query=query.filter(SchoolAssignment.class_id.in_(assigned)) if assigned else query.filter(db.false())
    rows, page, pages, total = paginate(query.order_by(SchoolAssignment.created_at.desc()), request.args.get('page',1,type=int))
    return render_template('school_portal/assignments.html',classes=classes,assignments=rows,teacher_mode=g.staff.role=='school_teacher',page=page,pages=pages,total=total,page_link=page_url('school_system.assignments'))

@school_system.get('/assignments/<int:assignment_id>/submissions')
@school_staff
def assignment_submissions(assignment_id):
    assignment=SchoolAssignment.query.get_or_404(assignment_id)
    if g.staff.role=='school_teacher' and not SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=assignment.class_id).first(): abort(403)
    if g.staff.role not in ('school_registry','school_teacher'): abort(403)
    submissions=SchoolAssignmentSubmission.query.filter_by(assignment_id=assignment.id).order_by(SchoolAssignmentSubmission.submitted_at.desc()).all()
    return render_template('school_portal/assignment_submissions.html',assignment=assignment,submissions=submissions)

@school_system.post('/submissions/<int:submission_id>/review')
@school_staff
def review_assignment_submission(submission_id):
    submission=SchoolAssignmentSubmission.query.get_or_404(submission_id)
    if g.staff.role=='school_teacher' and not SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=submission.assignment.class_id).first(): abort(403)
    if g.staff.role not in ('school_registry','school_teacher'): abort(403)
    try: score=float(request.form.get('score','')) if request.form.get('score','').strip() else None
    except ValueError: score=None
    submission.score=score; submission.feedback=request.form.get('feedback','').strip() or None; submission.reviewed_by=g.staff.id; submission.reviewed_at=datetime.utcnow(); db.session.commit()
    flash('Feedback saved.','success')
    return redirect(url_for('school_system.assignment_submissions',assignment_id=submission.assignment_id))

@school_system.get('/submissions/<int:submission_id>/file')
@school_staff
def staff_submission_file(submission_id):
    submission=SchoolAssignmentSubmission.query.get_or_404(submission_id)
    if g.staff.role not in ('school_registry','school_teacher'): abort(403)
    if g.staff.role=='school_teacher' and not SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=submission.assignment.class_id).first(): abort(403)
    return send_from_directory(os.path.join(current_app.config['UPLOAD_DIR'],'school_submissions'),submission.stored_name,as_attachment=True,download_name=submission.original_name)

@school_system.get('/student/submissions/<int:submission_id>/file')
@student_required
def student_submission_file(submission_id):
    submission=SchoolAssignmentSubmission.query.filter_by(id=submission_id,pupil_id=g.pupil.id).first_or_404()
    return send_from_directory(os.path.join(current_app.config['UPLOAD_DIR'],'school_submissions'),submission.stored_name,as_attachment=True,download_name=submission.original_name)

@school_system.get('/class-register/<int:class_id>')
@school_staff
def class_register(class_id):
    school_class=SchoolClass.query.get_or_404(class_id)
    if g.staff.role=='school_teacher' and not SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=class_id).first(): abort(403)
    if g.staff.role not in ('school_registry','school_teacher'): abort(403)
    pupils=SchoolPupil.query.filter_by(class_id=class_id,status='active').order_by(SchoolPupil.last_name,SchoolPupil.first_name).all()
    return render_template('school_portal/class_register.html',school_class=school_class,pupils=pupils)

@school_system.get('/registry/overview')
@school_staff
def registry_overview():
    if g.staff.role!='school_registry': abort(403)
    from review import Staff
    return render_template('school_portal/registry_overview.html',pupils=SchoolPupil.query.count(),classes=SchoolClass.query.filter_by(active=True).count(),teachers=Staff.query.filter_by(role='school_teacher',active=True).count(),invoices=SchoolInvoice.query.count(),accounts=SchoolStudentAccount.query.count(),timetable=SchoolTimetable.query.count())

@school_system.route('/parent/register', methods=['GET','POST'])
def parent_register():
    if request.method=='POST':
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password',''); pupils=SchoolPupil.query.filter_by(guardian_email=email,status='active').all()
        if not name or '@' not in email or len(password)<12 or not pupils: flash('Use the email address registered with the school and a password of at least 12 characters.','error')
        elif SchoolParent.query.filter_by(email=email).first(): flash('An account already exists. Please sign in.','error')
        else:
            parent=SchoolParent(name=name,email=email,password_hash=generate_password_hash(password)); db.session.add(parent); db.session.flush()
            for pupil in pupils: db.session.add(ParentPupil(parent_id=parent.id,pupil_id=pupil.id))
            code=f"{secrets.randbelow(1000000):06d}"
            parent.verification_hash=hashlib.sha256(code.encode()).hexdigest()
            parent.verification_expires=datetime.utcnow()+timedelta(minutes=15)
            db.session.commit()
            from mailer import send_mail
            try:
                from mailer import notify_admin
                notify_admin('New EMS parent account registration',f"Name: {name}\nEmail: {email}\n\nA parent account was registered on the school portal (pending email verification).",brand='The Emery School International')
            except Exception: pass
            if send_mail(email,'Verify your Emery parent portal account',f"Your verification code is {code}. It expires in 15 minutes. If you did not request this account, please ignore this email.",brand='The Emery School International'):
                session['pending_parent_email']=email
                return redirect(url_for('school_system.parent_verify'))
            flash('We could not send the verification email. Contact the school office before trying again.','error')
    return render_template('school_portal/parent_register.html')

@school_system.route('/parent/verify', methods=['GET','POST'])
def parent_verify():
    email=session.get('pending_parent_email')
    if not email: return redirect(url_for('school_system.parent_register'))
    parent=SchoolParent.query.filter_by(email=email).first()
    if not parent: session.pop('pending_parent_email',None); return redirect(url_for('school_system.parent_register'))
    if request.method=='POST':
        code=request.form.get('code','').strip()
        digest=hashlib.sha256(code.encode()).hexdigest()
        if parent.verification_expires and parent.verification_expires>=datetime.utcnow() and secrets.compare_digest(parent.verification_hash or '',digest):
            parent.verified=True; parent.verification_hash=None; parent.verification_expires=None; db.session.commit()
            session.clear(); session['school_parent_id']=parent.id; session['remember_me']=False; session['last_activity']=time.time(); session.permanent=True
            return redirect(url_for('school_system.parent_dashboard'))
        flash('The code is invalid or has expired. Please contact the school office for assistance.','error')
    return render_template('school_portal/parent_verify.html')

@school_system.route('/parent/login', methods=['GET','POST'])
def parent_login():
    if request.method == 'GET':
        return redirect(url_for('school_system.student_login', role='parent'))
    if request.method=='POST':
        email=request.form.get('email','').strip().lower(); parent=SchoolParent.query.filter_by(email=email,active=True).first()
        if parent and parent.active and parent.verified and check_password_hash(parent.password_hash,request.form.get('password','')): session.clear(); session['school_parent_id']=parent.id; session['remember_me']=request.form.get('remember_me') == 'on'; session['last_activity']=time.time(); session.permanent=True; return redirect(url_for('school_system.parent_dashboard'))
        flash('Sign-in failed. Check your email and password, or verify your account first.','error')
    return render_template('school_portal/parent_login.html')

@school_system.route('/parent/forgot-password', methods=['GET','POST'])
def parent_forgot_password():
    if request.method=='POST':
        session.pop('pending_parent_reset',None)
        email=request.form.get('email','').strip().lower()
        parent=SchoolParent.query.filter_by(email=email,active=True,verified=True).first()
        if parent:
            now=datetime.utcnow()
            # Do not allow repeated email sends to become a delivery-based denial of service.
            if parent.reset_requested_at and now-parent.reset_requested_at < timedelta(seconds=60):
                session['pending_parent_reset']=email
                flash('If a verified account exists, a reset code may already have been sent. Wait a minute before requesting another code.','info')
                return redirect(url_for('school_system.parent_reset_password'))
            code=f"{secrets.randbelow(1000000):06d}"
            parent.reset_hash=hashlib.sha256(code.encode()).hexdigest()
            parent.reset_expires=now+timedelta(minutes=15)
            parent.reset_attempts=0
            parent.reset_requested_at=now
            db.session.commit()
            from mailer import send_mail
            if send_mail(email,'Reset your Emery parent portal password',f"Your password reset code is {code}. It expires in 15 minutes and can be tried no more than five times. If you did not request this, ignore this email.",brand='The Emery School International'):
                session['pending_parent_reset']=email
            else:
                parent.reset_hash=None; parent.reset_expires=None; parent.reset_attempts=0; db.session.commit()
        flash('If a verified parent account exists for that email address, a password reset code has been sent.','success')
        return redirect(url_for('school_system.parent_reset_password'))
    return render_template('school_portal/parent_forgot_password.html')

@school_system.route('/parent/reset-password', methods=['GET','POST'])
def parent_reset_password():
    email=session.get('pending_parent_reset')
    if not email: return redirect(url_for('school_system.parent_forgot_password'))
    parent=SchoolParent.query.filter_by(email=email,active=True,verified=True).first()
    if not parent: session.pop('pending_parent_reset',None); return redirect(url_for('school_system.parent_forgot_password'))
    if request.method=='POST':
        code=request.form.get('code','').strip(); password=request.form.get('password','')
        now=datetime.utcnow()
        if parent.reset_attempts >= 5:
            parent.reset_hash=None; parent.reset_expires=None; db.session.commit()
            flash('Too many incorrect attempts. Request a new reset code after the waiting period.','error')
        elif not (len(code)==6 and code.isdigit()):
            parent.reset_attempts=(parent.reset_attempts or 0)+1
            if parent.reset_attempts >= 5:
                parent.reset_hash=None; parent.reset_expires=None
            db.session.commit()
            flash('The code is invalid or expired. You have a limited number of attempts.','error')
        else:
            digest=hashlib.sha256(code.encode()).hexdigest()
            valid=bool(parent.reset_hash and parent.reset_expires and parent.reset_expires>=now and secrets.compare_digest(parent.reset_hash,digest))
            if not valid:
                parent.reset_attempts=(parent.reset_attempts or 0)+1
                if parent.reset_attempts >= 5:
                    parent.reset_hash=None; parent.reset_expires=None
                db.session.commit()
                flash('The code is invalid or expired. You have a limited number of attempts.','error')
            elif len(password)<12:
                flash('Use a password of at least 12 characters.','error')
            else:
                parent.password_hash=generate_password_hash(password)
                parent.reset_hash=None; parent.reset_expires=None; parent.reset_attempts=0
                db.session.commit(); session.pop('pending_parent_reset',None)
                flash('Your password has been reset. You can now sign in.','success')
                return redirect(url_for('school_system.parent_login'))
    return render_template('school_portal/parent_reset_password.html')

@school_system.post('/parent/logout')
@parent_required
def parent_logout(): session.pop('school_parent_id',None); return redirect(url_for('school_system.parent_login'))

@school_system.get('/parent')
@parent_required
def parent_dashboard():
    links=ParentPupil.query.filter_by(parent_id=g.parent.id).all(); pupils=[db.session.get(SchoolPupil,l.pupil_id) for l in links]
    ids=[p.id for p in pupils]
    invoices=SchoolInvoice.query.filter(SchoolInvoice.pupil_id.in_(ids)).order_by(SchoolInvoice.id.desc()).all() if ids else []
    announcements=SchoolAnnouncement.query.filter_by(published=True).filter(SchoolAnnouncement.audience.in_(['all','parents'])).order_by(SchoolAnnouncement.created_at.desc()).all()
    messages=SchoolMessage.query.filter_by(parent_id=g.parent.id).order_by(SchoolMessage.created_at.desc()).all()
    approved_reports=SchoolReportApproval.query.filter(SchoolReportApproval.pupil_id.in_(ids)).order_by(SchoolReportApproval.approved_at.desc()).all() if ids else []
    # A mark is parent-visible only when its exact pupil + term + year report has
    # an active Registry approval. A pupil-level approval is not sufficient.
    marks=(SchoolMark.query.join(SchoolAssessment, SchoolMark.assessment_id==SchoolAssessment.id)
           .join(SchoolReportApproval, and_(
               SchoolReportApproval.pupil_id==SchoolMark.pupil_id,
               SchoolReportApproval.term==SchoolAssessment.term,
               SchoolReportApproval.academic_year==SchoolAssessment.academic_year))
           .filter(SchoolMark.pupil_id.in_(ids))
           .order_by(SchoolAssessment.academic_year.desc(), SchoolAssessment.term.desc(), SchoolMark.id.desc()).all() if ids else [])
    approved_report_pupil_ids={row.pupil_id for row in approved_reports}
    class_ids=[p.class_id for p in pupils if p.class_id]
    timetable_rows=SchoolTimetable.query.filter(SchoolTimetable.class_id.in_(class_ids)).order_by(SchoolTimetable.weekday,SchoolTimetable.start_time).all() if class_ids else []
    return render_template('school_portal/parent_dashboard.html',pupils=pupils,invoices=invoices,announcements=announcements,messages=messages,marks=marks,timetable_rows=timetable_rows,approved_report_pupil_ids=approved_report_pupil_ids,approved_reports=approved_reports)

@school_system.route('/parent/messages', methods=['GET','POST'])
@parent_required
def parent_messages():
    links=ParentPupil.query.filter_by(parent_id=g.parent.id).all(); ids=[l.pupil_id for l in links]
    if request.method=='POST':
        subject=request.form.get('subject','').strip(); body=request.form.get('body','').strip(); pid=request.form.get('pupil_id',type=int)
        if subject and body and (not pid or pid in ids): db.session.add(SchoolMessage(parent_id=g.parent.id,pupil_id=pid,subject=subject[:180],body=body[:5000])); db.session.commit(); flash('Your message has been sent to the school office.','success')
        else: flash('Complete the message details.','error')
        return redirect(url_for('school_system.parent_messages'))
    return render_template('school_portal/parent_messages.html',pupils=[db.session.get(SchoolPupil,i) for i in ids],messages=SchoolMessage.query.filter_by(parent_id=g.parent.id).order_by(SchoolMessage.created_at.desc()).all())

@school_system.get('/messages')
@school_staff
def message_inbox():
    messages, page, pages, total = paginate(SchoolMessage.query.order_by(SchoolMessage.created_at.desc()), request.args.get('page',1,type=int))
    return render_template('school_portal/message_inbox.html',messages=messages,page=page,pages=pages,total=total,page_link=page_url('school_system.message_inbox'))

@school_system.post('/messages/<int:message_id>/reply')
@school_staff
def message_reply(message_id):
    original=SchoolMessage.query.get_or_404(message_id)
    body=request.form.get('body','').strip()
    if body:
        db.session.add(SchoolMessage(parent_id=original.parent_id,pupil_id=original.pupil_id,subject='Re: '+original.subject[:175],body=body[:5000],sender='school'))
        db.session.commit(); flash('Reply sent to the parent portal.','success')
    else: flash('Enter a reply before sending.','error')
    return redirect(url_for('school_system.message_inbox'))

def _report_data(pupil_id, term, year):
    pupil=SchoolPupil.query.get_or_404(pupil_id)
    query=(SchoolMark.query.join(SchoolAssessment).filter(SchoolMark.pupil_id==pupil_id))
    if term: query=query.filter(SchoolAssessment.term==term)
    if year: query=query.filter(SchoolAssessment.academic_year==year)
    marks=query.order_by(SchoolAssessment.subject,SchoolAssessment.title).all()
    summary={}
    for mark in marks:
        key=mark.assessment.subject
        item=summary.setdefault(key,{'earned':0.0,'maximum':0.0,'count':0})
        item['earned']+=mark.score; item['maximum']+=mark.assessment.max_score; item['count']+=1
    for item in summary.values(): item['percentage']=round(100*item['earned']/item['maximum'],1) if item['maximum'] else 0
    return pupil,marks,summary

@school_system.get('/reports/<int:pupil_id>')
@school_staff
def report_card(pupil_id):
    if g.staff.role=='school_teacher':
        pupil=SchoolPupil.query.get_or_404(pupil_id)
        if not pupil.class_id or not SchoolTeacherAssignment.query.filter_by(staff_id=g.staff.id,class_id=pupil.class_id).first(): abort(403)
    term=request.args.get('term','').strip(); year=request.args.get('year','').strip()
    pupil,marks,summary=_report_data(pupil_id,term,year)
    approval=SchoolReportApproval.query.filter_by(pupil_id=pupil_id,term=term,academic_year=year).first() if term and year else None
    return render_template('school_portal/report_card.html',pupil=pupil,marks=marks,summary=summary,term=term,year=year,approval=approval)

@school_system.post('/reports/<int:pupil_id>/approve')
@school_staff
def approve_report(pupil_id):
    if g.staff.role!='school_registry': abort(403)
    SchoolPupil.query.get_or_404(pupil_id)
    if g.staff.role != 'school_registry': abort(403)
    term=request.form.get('term','').strip(); year=request.form.get('year','').strip()
    _, report_marks, _ = _report_data(pupil_id, term, year)
    if not term or not year:
        flash('Choose a term and academic year before approving the report.','error')
    elif not report_marks:
        flash('A report cannot be released until assessment marks have been entered.','error')
    else:
        pupil=SchoolPupil.query.get_or_404(pupil_id)
        assessment_ids=[row.id for row in SchoolAssessment.query.filter_by(
            class_id=pupil.class_id,term=term,academic_year=year).all()]
        if not assessment_ids:
            flash('There are no assessments recorded for this pupil’s class, term and academic year.','error')
            return redirect(url_for('school_system.report_card',pupil_id=pupil_id,term=term,year=year))
        completed=SchoolMark.query.filter(SchoolMark.pupil_id==pupil_id,
            SchoolMark.assessment_id.in_(assessment_ids)).count()
        if completed != len(assessment_ids):
            flash('The report cannot be released until a mark is recorded for every assessment in the selected period.','error')
            return redirect(url_for('school_system.report_card',pupil_id=pupil_id,term=term,year=year))
        approval=SchoolReportApproval.query.filter_by(pupil_id=pupil_id,term=term,academic_year=year).first()
        if not approval:
            approval=SchoolReportApproval(pupil_id=pupil_id,term=term,academic_year=year,approved_by=g.staff.id)
            db.session.add(approval)
        else:
            approval.approved_by=g.staff.id; approval.approved_at=datetime.utcnow()
        db.session.flush()
        record_audit('school_report_released_to_parent','SchoolReportApproval',approval.id,{'pupil_id':pupil_id,'term':term,'academic_year':year})
        db.session.commit(); flash('The academic report has been approved and released to the parent portal.','success')
    return redirect(url_for('school_system.report_card',pupil_id=pupil_id,term=term,year=year))

@school_system.get('/parent/reports/<int:pupil_id>')
@parent_required
def parent_report_card(pupil_id):
    if not ParentPupil.query.filter_by(parent_id=g.parent.id,pupil_id=pupil_id).first(): abort(404)
    approval=SchoolReportApproval.query.filter_by(pupil_id=pupil_id).order_by(SchoolReportApproval.approved_at.desc()).first()
    if not approval: abort(404)
    term=approval.term; year=approval.academic_year
    pupil,marks,summary=_report_data(pupil_id,term,year)
    return render_template('school_portal/report_card.html',pupil=pupil,marks=marks,summary=summary,term=term,year=year,parent_view=True,approval=approval)

@school_system.get('/parent/reports/<int:pupil_id>/<int:approval_id>')
@parent_required
def parent_historical_report_card(pupil_id, approval_id):
    if not ParentPupil.query.filter_by(parent_id=g.parent.id,pupil_id=pupil_id).first(): abort(404)
    approval=SchoolReportApproval.query.filter_by(id=approval_id,pupil_id=pupil_id).first_or_404()
    pupil,marks,summary=_report_data(pupil_id,approval.term,approval.academic_year)
    return render_template('school_portal/report_card.html',pupil=pupil,marks=marks,summary=summary,term=approval.term,year=approval.academic_year,parent_view=True,approval=approval)
