from calendar import month_name
from datetime import date, datetime, timezone
from models import db

INTAKE_CHOICES = [("2027-02", "February 2027"), ("2027-09", "September 2027")]
INTAKE_LABELS = dict(INTAKE_CHOICES)


def intake_label(value):
    if not value:
        return ""
    if value in INTAKE_LABELS:
        return INTAKE_LABELS[value]
    try:
        y, m = (int(p) for p in value.split("-"))
        return f"{month_name[m]} {y}"
    except Exception:
        return value

class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    programme_code = db.Column(db.String(3), nullable=False)
    intake_year = db.Column(db.Integer, nullable=False)
    intake = db.Column(db.String(10))  # e.g. "2027-02" (February) or "2027-09" (September)
    qualification = db.Column(db.String(20), nullable=False)
    results = db.Column(db.JSON, nullable=False)
    eligibility = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="submitted")
    consented_at = db.Column(db.DateTime, nullable=False)
    responded_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False,
                           default=lambda: datetime.now(timezone.utc))
    documents = db.relationship("Document", backref="application")
    __table_args__ = (db.UniqueConstraint("email", "programme_code", "intake_year"),)

    @property
    def intake_label(self):
        if self.intake:
            try:
                y, m = (int(p) for p in self.intake.split("-"))
                return f"{month_name[m]} {y}"
            except Exception:
                pass
        return f"{self.intake_year} intake"

    @property
    def intake_start(self):
        if self.intake:
            try:
                y, m = (int(p) for p in self.intake.split("-"))
                return date(y, m, 1)
            except Exception:
                pass
        return date(self.intake_year, 9, 1)

class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.ForeignKey("application.id"), nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    stored_name = db.Column(db.String(60), nullable=False)

class SchoolEnquiry(db.Model):
    """Enrolment enquiry for The Emery School International (preschool & primary)."""
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    child_name = db.Column(db.String(150), nullable=False)
    child_dob = db.Column(db.Date, nullable=False)
    brief_background = db.Column(db.Text)
    parent_title = db.Column(db.String(10))
    parent_first_name = db.Column(db.String(80), nullable=False)
    parent_last_name = db.Column(db.String(80), nullable=False)
    parent_occupation = db.Column(db.String(120))
    contact_address = db.Column(db.String(250))
    mobile = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    interests = db.Column(db.JSON, nullable=False, default=list)
    documents = db.Column(db.JSON, nullable=False, default=list)  # [{name, stored_name}]
    class_placed = db.Column(db.String(40))  # set by staff on enrolment
    status = db.Column(db.String(20), nullable=False, default="new")  # new, contacted, enrolled
    created_at = db.Column(db.DateTime, nullable=False,
                           default=lambda: datetime.now(timezone.utc))

    @property
    def parent_name(self):
        parts = [p for p in (self.parent_title, self.parent_first_name,
                             self.parent_last_name) if p]
        return " ".join(parts)

    @property
    def child_age(self):
        today = date.today()
        return today.year - self.child_dob.year - (
            (today.month, today.day) < (self.child_dob.month, self.child_dob.day))

class ContactMessage(db.Model):
    """General enquiries sent through the website contact form."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    phone = db.Column(db.String(30))
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False,
                           default=lambda: datetime.now(timezone.utc))


class AdmissionWindow(db.Model):
    """Controlled admissions period for an intake, optionally limited to one programme."""
    id = db.Column(db.Integer, primary_key=True)
    intake_year = db.Column(db.Integer, nullable=False)
    intake = db.Column(db.String(10))  # NULL = all intakes that year; else "YYYY-MM"
    programme_id = db.Column(db.ForeignKey("programme.id"))
    opens_at = db.Column(db.DateTime, nullable=False)
    closes_at = db.Column(db.DateTime, nullable=False)
    note = db.Column(db.String(300), nullable=False, default="")
    created_by = db.Column(db.String(254))
    created_at = db.Column(db.DateTime, nullable=False,
                           default=lambda: datetime.now(timezone.utc))
    programme = db.relationship("Programme")

    @property
    def intake_label(self):
        return intake_label(self.intake) if self.intake else f"{self.intake_year} (all intakes)"


def _window_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def windows_configured():
    """True once an administrator has defined at least one intake window."""
    return db.session.query(AdmissionWindow.id).first() is not None


def open_windows():
    now = _window_now()
    return (AdmissionWindow.query
            .filter(AdmissionWindow.opens_at <= now,
                    AdmissionWindow.closes_at >= now)
            .order_by(AdmissionWindow.closes_at).all())


def window_for(programme_code, intake=None):
    """The open window covering this programme/intake, or None when closed.

    A programme-specific window wins over an all-programmes window. Windows may
    target a single intake ("YYYY-MM") or the whole year (intake NULL). When no
    windows are configured at all, admissions stay open on the default intake.
    """
    from models import Programme
    wins = open_windows()
    if not wins:
        return "legacy" if not windows_configured() else None
    year = int(intake[:4]) if intake else None

    def matches(w):
        if intake and w.intake:
            return w.intake == intake
        return year is None or w.intake_year == year

    wins = [w for w in wins if matches(w)]
    prog = Programme.query.filter_by(code=programme_code).first()
    if prog:
        for w in wins:
            if w.programme_id == prog.id:
                return w
    for w in wins:
        if w.programme_id is None:
            return w
    return None
