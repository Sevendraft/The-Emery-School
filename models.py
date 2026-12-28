from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import json

db = SQLAlchemy()

class Department(db.Model):
    """Academic department/school — groups programmes (courses) under it."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    programmes = db.relationship("Programme", backref="department", lazy=True)


class Programme(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(3), unique=True, nullable=False)  # WDD, FSD, CNI...
    name = db.Column(db.String(120), nullable=False)
    department_id = db.Column(db.ForeignKey("department.id"))

class Module(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(7), unique=True, nullable=False)  # "ECC 101"
    title = db.Column(db.String(150), nullable=False)
    credits = db.Column(db.Integer, nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    module_type = db.Column(db.String(20), nullable=False)
    has_practical = db.Column(db.Boolean, nullable=False, default=True)

class ProgrammeModule(db.Model):  # ECC modules belong to all programmes
    programme_id = db.Column(db.ForeignKey("programme.id"), primary_key=True)
    module_id = db.Column(db.ForeignKey("module.id"), primary_key=True)

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    index_number = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    programme_id = db.Column(db.ForeignKey("programme.id"), nullable=False)
    programme = db.relationship(Programme)
    intake_year = db.Column(db.Integer, nullable=False)
    intake = db.Column(db.String(10))  # e.g. "2027-02" or "2027-09"
    phone = db.Column(db.String(30))
    address = db.Column(db.String(250))
    photo_name = db.Column(db.String(120))
    status = db.Column(db.String(20), nullable=False, default="active")
    status_note = db.Column(db.String(500), nullable=False, default="")
    status_changed_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def intake_label(self):
        from calendar import month_name
        if self.intake:
            try:
                y, m = (int(p) for p in self.intake.split("-"))
                return f"{month_name[m]} {y}"
            except Exception:
                pass
        return f"{self.intake_year} intake"

class StudentLifecycleEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False, index=True)
    event_type = db.Column(db.String(30), nullable=False)
    old_value = db.Column(db.String(250))
    new_value = db.Column(db.String(250))
    note = db.Column(db.String(500), nullable=False, default="")
    actor_staff_id = db.Column(db.ForeignKey("staff.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    student = db.relationship("Student", backref=db.backref("lifecycle_events", lazy=True,
        cascade="all, delete-orphan"))
    actor = db.relationship("Staff")

class Enrolment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False)
    module_id = db.Column(db.ForeignKey("module.id"), nullable=False)
    attempt = db.Column(db.Integer, nullable=False, default=1)
    # Nullable for legacy records; new approved registrations are term-linked.
    term_id = db.Column(db.ForeignKey("academic_term.id"), nullable=True, index=True)
    term = db.relationship("AcademicTerm")
    exempted = db.Column(db.Boolean, nullable=False, default=False)
    # Legacy columns retained for compatibility with existing SQLite databases.
    # The application no longer records or evaluates electronic attendance.
    sessions_attended = db.Column(db.Integer, nullable=False, default=0)
    sessions_scheduled = db.Column(db.Integer, nullable=False, default=0)
    mark = db.Column(db.Integer)
    grade = db.Column(db.String(2))
    approved_at = db.Column(db.DateTime)  # Academic Board approval
    __table_args__ = (db.UniqueConstraint("student_id", "module_id", "attempt"),)

class Competency(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    programme_id = db.Column(db.ForeignKey("programme.id"), nullable=False)
    description = db.Column(db.Text, nullable=False)

class SignOff(db.Model):  # kept separate from marks (section 8.4)
    student_id = db.Column(db.ForeignKey("student.id"), primary_key=True)
    competency_id = db.Column(db.ForeignKey("competency.id"), primary_key=True)
    assessor_name = db.Column(db.String(150), nullable=False)
    signed_at = db.Column(db.DateTime, nullable=False)


class AuditLog(db.Model):
    """Append-only record of sensitive administrative and academic actions."""
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.ForeignKey("staff.id"), nullable=True, index=True)
    actor_type = db.Column(db.String(20), nullable=False, default="staff")
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(80), nullable=False, index=True)
    entity_id = db.Column(db.String(80), nullable=True, index=True)
    details = db.Column(db.Text, nullable=False, default="{}")
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    staff = db.relationship("Staff", foreign_keys=[staff_id])

    @property
    def details_data(self):
        try:
            return json.loads(self.details or "{}")
        except (TypeError, ValueError):
            return {}


def record_audit(action, entity_type, entity_id=None, details=None, actor_type="staff"):
    """Queue an audit entry in the current transaction; callers commit with their change."""
    from flask import g, has_request_context, request, session
    staff = getattr(g, "staff", None) if has_request_context() else None
    student_id = session.get("student_id") if has_request_context() else None
    if student_id and not staff:
        actor_type = "student"
    entry = AuditLog(
        staff_id=getattr(staff, "id", None), actor_type=actor_type,
        action=str(action)[:80], entity_type=str(entity_type)[:80],
        entity_id=str(entity_id)[:80] if entity_id is not None else None,
        details=json.dumps(details or {}, default=str, ensure_ascii=False)[:4000],
        ip_address=(request.remote_addr or "")[:45] if has_request_context() else None,
    )
    db.session.add(entry)
    return entry


def paginate(query, page=1, per_page=50):
    """Paginate an ordered SQLAlchemy query.

    Returns (items, page, pages, total). Clamps page into range.
    """
    page = max(1, int(page or 1))
    total = query.order_by(None).count()
    pages = max(1, -(-total // per_page))
    page = min(page, pages)
    items = query.offset((page - 1) * per_page).limit(per_page).all()
    return items, page, pages, total


def paginate_list(items, page=1, per_page=50):
    """Paginate an already-materialised list. Returns (slice, page, pages, total)."""
    page = max(1, int(page or 1))
    total = len(items)
    pages = max(1, -(-total // per_page))
    page = min(page, pages)
    return items[(page - 1) * per_page: page * per_page], page, pages, total


def page_url(endpoint, per_page=None):
    """Return a link(page) callable preserving the current GET args for pagination."""
    from flask import request, url_for
    base = request.args.to_dict() if request else {}
    if per_page:
        base["per_page"] = per_page

    def link(page):
        args = dict(base)
        args["page"] = page
        return url_for(endpoint, **{k: v for k, v in args.items()
                                    if v not in (None, "")})
    return link
