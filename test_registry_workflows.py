"""Regression tests for scoped lecturer access and Registry lifecycle models."""
import tempfile

from app import create_app
from models import db, Programme, Module, Student, Enrolment
from review import Staff
from college_academics import AcademicYear, AcademicTerm
from learning import TeachingAssignment, teaches


def test_lecturer_assignment_must_match_term_or_exact_intake():
    app = create_app({"SECRET_KEY": "workflow-test", "TESTING": True,
        "WTF_CSRF_ENABLED": False, "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "UPLOAD_DIR": tempfile.mkdtemp()})
    with app.app_context():
        programme = Programme(code="TST", name="Test Programme")
        module = Module(code="TST 101", title="Test Module", credits=3,
                        semester=1, module_type="theory")
        staff = Staff(email="lecturer@example.test", role="lecturer",
                      password_hash="not-used")
        db.session.add_all([programme, module, staff])
        db.session.flush()
        old_year = AcademicYear(name="2025/2026", start_date=__import__('datetime').date(2025, 9, 1),
                                end_date=__import__('datetime').date(2026, 8, 31))
        current_year = AcademicYear(name="2026/2027", start_date=__import__('datetime').date(2026, 9, 1),
                                    end_date=__import__('datetime').date(2027, 8, 31), is_current=True)
        db.session.add_all([old_year, current_year])
        db.session.flush()
        term = AcademicTerm(academic_year_id=current_year.id, semester=1,
            start_date=__import__('datetime').date(2026, 9, 1),
            end_date=__import__('datetime').date(2027, 1, 31))
        student = Student(index_number="EC270001", full_name="Test Student",
            programme_id=programme.id, intake_year=2027)
        db.session.add_all([term, student])
        db.session.flush()
        db.session.add(Enrolment(student_id=student.id, module_id=module.id, term_id=term.id))
        db.session.add(TeachingAssignment(staff_id=staff.id, module_id=module.id,
            academic_year_id=old_year.id))
        db.session.commit()

        assert teaches(staff.id, module.id, term_id=term.id, intake_year=2027) is False
        assert teaches(staff.id, module.id, term_id=term.id, intake_year=2026) is False

        db.session.add(TeachingAssignment(staff_id=staff.id, module_id=module.id,
            intake_year=2027))
        db.session.commit()
        assert teaches(staff.id, module.id, term_id=term.id, intake_year=2027) is True
        assert teaches(staff.id, module.id, term_id=term.id, intake_year=2026) is False
