"""Central administration and College human-resources portal."""
from functools import wraps
from datetime import datetime, date
import os, secrets
from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for, send_from_directory
from models import db, record_audit

central_admin = Blueprint('central_admin', __name__, url_prefix='/system-admin')

class InstitutionalSetting(db.Model):
    __tablename__ = 'institutional_setting'
    key = db.Column(db.String(100), primary_key=True)
    value = db.Column(db.Text, nullable=False, default='')
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = db.Column(db.Integer, db.ForeignKey('staff.id'))


def admissions_release_date():
    """Date offers become visible to applicants, or None if offers release immediately."""
    row = db.session.get(InstitutionalSetting, 'admissions_release_on')
    raw = (row.value if row else '').strip()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def offer_released(application):
    """Whether an offered application's offer may be seen and answered yet."""
    if application.status != 'offered':
        return False
    release = admissions_release_date()
    return release is None or date.today() >= release

class StaffProfile(db.Model):
    __tablename__ = 'staff_profile'
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), primary_key=True)
    full_name = db.Column(db.String(160), nullable=False, default='')
    employee_id = db.Column(db.String(40))
    phone = db.Column(db.String(40))
    rank = db.Column(db.String(80))
    department = db.Column(db.String(120))
    designation = db.Column(db.String(120))
    highest_qualification = db.Column(db.String(160))
    qualification_details = db.Column(db.String(300))
    employment_type = db.Column(db.String(40))
    start_date = db.Column(db.Date)
    notes = db.Column(db.Text)
    staff = db.relationship('Staff', backref=db.backref('hr_profile', uselist=False))

class SystemEvent(db.Model):
    __tablename__ = 'system_event'
    id = db.Column(db.Integer, primary_key=True)
    level = db.Column(db.String(20), nullable=False, index=True)
    event = db.Column(db.String(160), nullable=False)
    path = db.Column(db.String(300))
    method = db.Column(db.String(12))
    status_code = db.Column(db.Integer)
    duration_ms = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

class StaffDocument(db.Model):
    __tablename__ = 'staff_document'
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False, index=True)
    label = db.Column(db.String(160), nullable=False)
    stored_name = db.Column(db.String(255), nullable=False, unique=True)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('staff.id'), nullable=False)

def signed_in():
    from review import Staff
    staff = db.session.get(Staff, session.get('staff_id') or 0)
    if not staff or not staff.active:
        return None
    g.staff = staff
    return staff

def _session_lifetime_seconds():
    value = current_app.config.get('PERMANENT_SESSION_LIFETIME')
    if not value:
        return None
    if hasattr(value, 'total_seconds'):
        return int(value.total_seconds())
    return int(value)

def system_admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        staff = signed_in()
        if not staff:
            return redirect(url_for('review.login', next=request.path))
        if staff.role != 'system_admin':
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

def hr_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        staff = signed_in()
        if not staff:
            return redirect(url_for('review.login', next=request.path))
        if staff.role not in ('human_resources', 'system_admin'):
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

@central_admin.get('/')
@system_admin_required
def dashboard():
    from review import Staff
    from admissions_models import Application
    from models import AuditLog
    from institutional import ContentItem
    from school_system import SchoolPupil
    return render_template('central_admin/dashboard.html',
        staff_count=Staff.query.count(), active_staff=Staff.query.filter_by(active=True).count(),
        applications=Application.query.count(), pupils=SchoolPupil.query.count(),
        content=ContentItem.query.count(), audit_count=AuditLog.query.count())

@central_admin.route('/settings', methods=['GET','POST'])
@system_admin_required
def settings():
    keys = {'institution_name':'Institution name','head_office':'Head office','contact_email':'Public contact email','contact_phone':'Public contact phone','default_timezone':'Institution timezone','admissions_release_on':'Admissions release date (YYYY-MM-DD, optional)'}
    if request.method == 'POST':
        for key in keys:
            value = request.form.get(key, '').strip()[:250]
            row = db.session.get(InstitutionalSetting, key) or InstitutionalSetting(key=key)
            row.value, row.updated_by = value, g.staff.id
            db.session.add(row)
        record_audit('institution_settings_updated','InstitutionalSetting',None,{'keys':list(keys)})
        db.session.commit()
        flash('Institutional settings saved.','success')
        return redirect(url_for('central_admin.settings'))
    values = {r.key:r.value for r in InstitutionalSetting.query.all()}
    return render_template('central_admin/settings.html', keys=keys, values=values)

@central_admin.get('/reports')
@system_admin_required
def reports():
    from review import Staff
    from admissions_models import Application, SchoolEnquiry, ContactMessage
    from models import Student, Module
    from school_system import SchoolPupil, SchoolClass
    from institutional import ContentItem, AlumniRegistration, CareerApplication, EventRegistration, NewsletterSubscriber
    from finance import FeeEntry
    from learning import Submission, QuizAttempt
    from college_academics import CourseRegistration, ResitRequest
    data = [
        ('College students', Student.query.count()), ('Applications', Application.query.count()),
        ('School pupils', SchoolPupil.query.count()), ('School classes', SchoolClass.query.count()),
        ('Staff accounts', Staff.query.count()), ('Teaching courses', Module.query.count()),
        ('Course registrations', CourseRegistration.query.count()), ('Resit requests', ResitRequest.query.count()),
        ('Fee entries', FeeEntry.query.count()), ('EMS submissions', Submission.query.count()),
        ('Quiz attempts', QuizAttempt.query.count()), ('Published website items', ContentItem.query.filter_by(published=True).count()),
        ('Alumni registrations', AlumniRegistration.query.count()), ('Career applications', CareerApplication.query.count()),
        ('Event registrations', EventRegistration.query.count()), ('Newsletter subscribers', NewsletterSubscriber.query.filter_by(active=True).count()),
        ('School enquiries', SchoolEnquiry.query.count()), ('Contact messages', ContactMessage.query.count()),
    ]
    return render_template('central_admin/reports.html', data=data)

@central_admin.get('/health')
@system_admin_required
def health():
    from sqlalchemy import text
    from models import AuditLog
    database_ok = False
    try:
        db.session.execute(text('SELECT 1'))
        database_ok = True
    except Exception:
        db.session.rollback()
    config = {
        'CSRF protection': bool(current_app.config.get('WTF_CSRF_ENABLED', True)),
        'Secure session cookie': bool(current_app.config.get('SESSION_COOKIE_SECURE')),
        'HTTP-only session cookie': bool(current_app.config.get('SESSION_COOKIE_HTTPONLY')),
        'SameSite session policy': current_app.config.get('SESSION_COOKIE_SAMESITE','Lax'),
        'Maximum upload size': current_app.config.get('MAX_CONTENT_LENGTH'),
        'Session lifetime (seconds)': _session_lifetime_seconds(),
    }
    recent = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(30).all()
    events = SystemEvent.query.order_by(SystemEvent.created_at.desc()).limit(50).all()
    return render_template('central_admin/health.html', database_ok=database_ok, config=config, recent=recent, events=events)

@central_admin.get('/users')
@system_admin_required
def users():
    from review import Staff
    from models import paginate, page_url
    members, page, pages, total = paginate(
        Staff.query.order_by(Staff.email), request.args.get('page', 1, type=int))
    return render_template('central_admin/users.html', staff_members=members,
                           page=page, pages=pages, total=total,
                           page_link=page_url('central_admin.users'))

@central_admin.post('/users')
@system_admin_required
def create_user():
    from review import Staff
    from werkzeug.security import generate_password_hash
    email = request.form.get('email','').strip().lower()
    password = request.form.get('password','')
    role = request.form.get('role','')
    allowed = {'system_admin','registry','school_registry','committee','lecturer','finance','school_teacher','human_resources'}
    if '@' not in email or len(email) > 254 or len(password) < 12 or role not in allowed:
        flash('Provide a valid email, a password of at least 12 characters and a valid role.','error')
    elif Staff.query.filter_by(email=email).first():
        flash('An account with that email already exists.','error')
    else:
        member = Staff(email=email,password_hash=generate_password_hash(password),role=role,active=True)
        db.session.add(member)
        db.session.flush()
        record_audit('central_user_created','Staff',member.id,{'email':email,'role':role})
        db.session.commit()
        flash('User account created.','success')
    return redirect(url_for('central_admin.users'))

@central_admin.post('/users/<int:staff_id>')
@system_admin_required
def update_user(staff_id):
    from review import Staff
    member = db.get_or_404(Staff, staff_id)
    allowed = {'system_admin','registry','school_registry','committee','lecturer','finance','school_teacher','human_resources'}
    role = request.form.get('role', member.role)
    password = request.form.get('new_password','')
    if role not in allowed or (password and len(password) < 12):
        abort(400)
    if member.id == g.staff.id and (role != member.role or request.form.get('active') != '1'):
        flash('You cannot deactivate or change your own role.','error')
        return redirect(url_for('central_admin.users'))
    before = {'role':member.role,'active':member.active}
    member.role = role
    member.active = request.form.get('active') == '1'
    if password:
        from werkzeug.security import generate_password_hash
        member.password_hash = generate_password_hash(password)
        member.failed_logins, member.locked_until = 0, None
    record_audit('central_user_updated','Staff',member.id,{'before':before,'role':role,'active':member.active,'password_reset':bool(password)})
    db.session.commit()
    flash('User access updated.','success')
    return redirect(url_for('central_admin.users'))

@central_admin.get('/hr')
@hr_required
def hr_directory():
    from review import Staff
    from models import paginate, page_url
    rows, page, pages, total = paginate(
        Staff.query.order_by(Staff.email), request.args.get('page', 1, type=int))
    profiles = {p.staff_id:p for p in StaffProfile.query.all()}
    return render_template('central_admin/hr.html', staff_members=rows, profiles=profiles,
                           page=page, pages=pages, total=total,
                           page_link=page_url('central_admin.hr_directory'))

@central_admin.route('/hr/<int:staff_id>', methods=['GET','POST'])
@hr_required
def hr_profile(staff_id):
    from review import Staff
    member = db.get_or_404(Staff, staff_id)
    profile = db.session.get(StaffProfile, staff_id) or StaffProfile(staff_id=staff_id)
    if request.method == 'POST':
        profile.full_name = request.form.get('full_name','').strip()[:160]
        profile.employee_id = request.form.get('employee_id','').strip()[:40] or None
        profile.phone = request.form.get('phone','').strip()[:40] or None
        profile.rank = request.form.get('rank','').strip()[:80] or None
        profile.department = request.form.get('department','').strip()[:120] or None
        profile.designation = request.form.get('designation','').strip()[:120] or None
        profile.highest_qualification = request.form.get('highest_qualification','').strip()[:160] or None
        profile.qualification_details = request.form.get('qualification_details','').strip()[:300] or None
        profile.employment_type = request.form.get('employment_type','').strip()[:40] or None
        profile.notes = request.form.get('notes','').strip()[:4000] or None
        raw_start = request.form.get('start_date','').strip()
        try:
            profile.start_date = date.fromisoformat(raw_start) if raw_start else None
        except ValueError:
            flash('Enter a valid employment start date.','error')
            return render_template('central_admin/hr_profile.html', member=member, profile=profile, documents=StaffDocument.query.filter_by(staff_id=staff_id).all())
        if not profile.full_name:
            flash('Enter the staff member’s full name.','error')
        else:
            db.session.add(profile)
            record_audit('staff_hr_profile_updated','StaffProfile',staff_id,{'department':profile.department,'designation':profile.designation})
            db.session.commit()
            flash('Staff profile saved.','success')
            return redirect(url_for('central_admin.hr_directory'))
    return render_template('central_admin/hr_profile.html', member=member, profile=profile, documents=StaffDocument.query.filter_by(staff_id=staff_id).order_by(StaffDocument.uploaded_at.desc()).all())

@central_admin.post('/hr/<int:staff_id>/documents')
@hr_required
def hr_upload_document(staff_id):
    from review import Staff
    member = db.get_or_404(Staff, staff_id)
    upload = request.files.get('document')
    label = request.form.get('label','').strip()[:160]
    if not upload or not upload.filename or not label:
        flash('Provide a document label and choose a file.','error')
        return redirect(url_for('central_admin.hr_profile',staff_id=staff_id))
    from werkzeug.utils import secure_filename
    filename = secure_filename(upload.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in {'.pdf','.doc','.docx','.png','.jpg','.jpeg'}:
        flash('Upload a PDF, Word document or image.','error')
        return redirect(url_for('central_admin.hr_profile',staff_id=staff_id))
    folder = os.path.join(current_app.config['UPLOAD_DIR'],'hr')
    os.makedirs(folder,exist_ok=True)
    stored = secrets.token_hex(16)+ext
    upload.save(os.path.join(folder,stored))
    row = StaffDocument(staff_id=member.id,label=label,stored_name=stored,uploaded_by=g.staff.id)
    db.session.add(row)
    record_audit('staff_document_uploaded','StaffDocument',None,{'staff_id':member.id,'label':label})
    db.session.commit()
    flash('Staff document uploaded.','success')
    return redirect(url_for('central_admin.hr_profile',staff_id=staff_id))

@central_admin.get('/hr/documents/<int:document_id>')
@hr_required
def hr_download_document(document_id):
    row = db.get_or_404(StaffDocument,document_id)
    folder = os.path.join(current_app.config['UPLOAD_DIR'],'hr')
    return send_from_directory(folder,row.stored_name,as_attachment=True,download_name=row.label.replace('/','-'))


# ---------- Admissions intake windows ----------
@central_admin.route('/admissions', methods=['GET', 'POST'])
@system_admin_required
def admissions_windows():
    from admissions_models import AdmissionWindow, INTAKE_CHOICES, open_windows
    from models import Programme
    if request.method == 'POST':
        try:
            intake_year = int(request.form.get('intake_year', ''))
            opens_at = datetime.strptime(request.form.get('opens_at', ''), '%Y-%m-%dT%H:%M')
            closes_at = datetime.strptime(request.form.get('closes_at', ''), '%Y-%m-%dT%H:%M')
        except (TypeError, ValueError):
            flash('Provide a valid intake year and opening/closing dates.', 'error')
            return redirect(url_for('central_admin.admissions_windows'))
        if closes_at <= opens_at:
            flash('The closing date must be after the opening date.', 'error')
            return redirect(url_for('central_admin.admissions_windows'))
        programme_id = request.form.get('programme_id', type=int) or None
        intake = request.form.get('intake', '').strip() or None
        if intake and not intake.startswith(f"{intake_year}-"):
            flash('The selected intake must belong to the chosen intake year.', 'error')
            return redirect(url_for('central_admin.admissions_windows'))
        note = request.form.get('note', '').strip()[:300]
        db.session.add(AdmissionWindow(
            intake_year=intake_year, intake=intake, programme_id=programme_id,
            opens_at=opens_at, closes_at=closes_at, note=note,
            created_by=g.staff.email))
        record_audit('admission_window_created', 'AdmissionWindow', None,
                     {'intake_year': intake_year, 'intake': intake,
                      'programme_id': programme_id,
                      'opens_at': opens_at.isoformat(), 'closes_at': closes_at.isoformat()})
        db.session.commit()
        flash('Admissions window created.', 'success')
        return redirect(url_for('central_admin.admissions_windows'))
    windows = (AdmissionWindow.query
               .order_by(AdmissionWindow.intake_year.desc(),
                         AdmissionWindow.closes_at.desc()).all())
    return render_template('central_admin/admissions.html',
                           windows=windows, open_now=open_windows(),
                           programmes=Programme.query.order_by(Programme.code).all(),
                           intake_choices=INTAKE_CHOICES,
                           now=datetime.utcnow())


@central_admin.post('/admissions/<int:window_id>/delete')
@system_admin_required
def delete_admission_window(window_id):
    from admissions_models import AdmissionWindow
    window = db.get_or_404(AdmissionWindow, window_id)
    record_audit('admission_window_deleted', 'AdmissionWindow', window.id,
                 {'intake_year': window.intake_year,
                  'programme_id': window.programme_id})
    db.session.delete(window)
    db.session.commit()
    flash('Admissions window removed.', 'success')
    return redirect(url_for('central_admin.admissions_windows'))
