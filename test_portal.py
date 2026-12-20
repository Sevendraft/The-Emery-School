import io, re, tempfile
from werkzeug.security import generate_password_hash as hashed
from app import create_app
from admissions_models import Application
from models import db, Enrolment, Module, Programme, ProgrammeModule
from review import Staff
from seed import seed
from learning import Teaching

app = create_app({"SECRET_KEY": "test", "TESTING": True, "WTF_CSRF_ENABLED": False,
                  "SQLALCHEMY_DATABASE_URI": "sqlite://", "UPLOAD_DIR": tempfile.mkdtemp()})
with app.app_context():
    seed(); seed()
    for p in Programme.query:  # programmes with their own curriculum total 120 credits
        ids = [x.module_id for x in ProgrammeModule.query.filter_by(programme_id=p.id)]
        if len(ids) <= 2:  # shared ECC modules only — curriculum still being defined
            continue
        for sem in (1, 2):
            assert sum(m.credits for m in Module.query.filter(Module.id.in_(ids), Module.semester == sem)) == 60
    for role in ("registry", "lecturer", "finance"):
        db.session.add(Staff(email=f"{role}@example.com", role=role, password_hash=hashed("long-test-password")))
    from college_academics import AcademicYear, AcademicTerm
    from datetime import date
    year = AcademicYear(name="2026/2027", start_date=date(2026, 9, 1),
                        end_date=date(2027, 8, 31), is_current=True)
    db.session.add(year)
    db.session.flush()
    term = AcademicTerm(academic_year_id=year.id, semester=1, registration_open=True,
                        start_date=date(2026, 9, 1), end_date=date(2027, 1, 31))
    db.session.add(term)
    db.session.commit()
    academic_year_id, registration_term_id = year.id, term.id

data = dict(full_name="Test Student", email="s@example.com", phone="0000000000",
            date_of_birth="2007-01-15", programme_code="WDD", qualification="wassce",
            english="C4", maths="C5", other1="B3", other2="C6", other3="D7", consent="y")
for kind in ("photo", "certificate", "national_id"):
    data[kind] = (io.BytesIO(b"%PDF-1.4 test"), "f.pdf")
applicant = app.test_client()
applicant.post("/applicant/register", data={"email": "s@example.com",
       "password": "test-password-123", "confirm": "test-password-123"})
with app.app_context():
    from applicant import ApplicantUser
    ApplicantUser.query.filter_by(email="s@example.com").one().verified = True
    db.session.commit()
applicant.post("/apply", data=data)
with app.app_context():
    Application.query.one().status = "accepted"; db.session.commit()

def staff(role):
    c = app.test_client()
    c.post("/staff/login", data={"email": f"{role}@example.com", "password": "long-test-password"})
    return c
registry, lecturer = staff("registry"), staff("lecturer")

for url in ("/staff/application/1", "/staff/document/1"):
    assert lecturer.get(url).status_code == 403
assert lecturer.get("/staff/").status_code == 200  # staff dashboard is open to all roles
assert lecturer.post("/staff/register/1").status_code == 403
registry.post("/staff/register/1")
student = app.test_client()
index = "EC270001"
student.post("/portal/forgot", data={"index_number": index, "email": "s@example.com"})
with app.app_context():
    from portal import StudentAccount, digest
    from review import now
    from datetime import timedelta
    acc = db.session.get(StudentAccount, 1)
    acc.code_hash = digest("123456")
    acc.code_expires = now() + timedelta(hours=1)
    db.session.commit()
student.post("/portal/reset", data={"index": index, "code": "123456",
       "password": "student-password", "confirm": "student-password"})
student.post("/portal/login", data={"index_number": index, "password": "student-password"})
assert b"Test Student" in student.get("/portal/").data

# The LMS has its own sign-in page but authenticates against the same student account.
lms_guest = app.test_client()
lms_login_page = lms_guest.get("/lms/login")
assert lms_login_page.status_code == 200
assert b"EMS sign in" in lms_login_page.data
assert b"Student Portal" in lms_login_page.data
lms_login_response = lms_guest.post("/lms/login", data={
    "index_number": index, "password": "student-password"})
assert lms_login_response.status_code == 302
assert lms_login_response.headers["Location"].endswith("/lms/")
assert lms_guest.get("/lms/").status_code == 200
assert lms_guest.get("/portal/").status_code == 200  # shared student session
assert student.get("/portal/examinations").status_code == 200
assert student.get("/staff/college-academics/student/course-registration").status_code == 200
assert student.get("/staff/students").status_code == 302

finance = staff("finance")
assert finance.get("/staff/students").status_code == 403
for kind, extra in (("charge", {}),
                    ("payment", {"payment_channel": "Bank deposit",
                                 "receipt_number": "RCT-001"})):
    finance.post("/staff/fees/1", data={"semester": 1, "kind": kind, "amount": "100",
                                        "note": "test", **extra})
student.post("/portal/register-courses")
# Registration is a term-scoped request that Registry approves before enrolment.
with app.app_context():
    from college_academics import CourseRegistration
    semester_one_ids = [row[0] for row in db.session.query(Module.id)
        .join(ProgrammeModule, ProgrammeModule.module_id == Module.id)
        .join(Programme, Programme.id == ProgrammeModule.programme_id)
        .filter(Programme.code == "WDD", Module.semester == 1).all()]
student.post("/staff/college-academics/student/course-registration",
             data={"term_id": registration_term_id,
                   "module_ids": [str(i) for i in semester_one_ids]})
with app.app_context():
    pending_ids = [r.id for r in CourseRegistration.query.filter_by(status="pending").all()]
for registration_id in pending_ids:
    registry.post(f"/staff/college-academics/course-registrations/{registration_id}/review",
                  data={"decision": "approved"})
with app.app_context():
    assert Enrolment.query.count() == 5
    module_id = Module.query.filter_by(code="WDD 101").one().id
    first = Enrolment.query.filter_by(module_id=module_id).one().id
    lecturer_id = Staff.query.filter_by(role="lecturer").one().id
assert lecturer.get(f"/lms/staff/module/{module_id}").status_code == 403
registry.post("/lms/staff/teaching", data={"staff_id": lecturer_id, "module_id": module_id,
                                           "scope": "year", "academic_year_id": academic_year_id})

page = f"/lms/staff/module/{module_id}"
lecturer.post(page, data={"kind": "material", "title": "Week 1 notes",
                          "file": (io.BytesIO(b"%PDF-1.4 notes"), "n.pdf")})
lecturer.post(page, data={"kind": "assignment", "title": "Task one", "due_at": "2099-01-01T12:00"})
lecturer.post(page, data={"kind": "announcement", "title": "Welcome class"})
assert b"Week 1 notes" in student.get(f"/lms/module/{module_id}").data
assert student.get("/lms/file/1").data.endswith(b"notes")
assert b"Welcome class" in student.get("/portal/").data
student.post("/lms/submit/2", data={"file": (io.BytesIO(b"PK work"), "w.zip")})
assert lecturer.get("/lms/staff/submission/1").data == b"PK work"
lecturer.post("/lms/staff/submission/1/feedback", data={"feedback": "Good start"})
assert b"Good start" in student.get(f"/lms/module/{module_id}").data
assert registry.get("/lms/staff/submission/1").status_code == 403

url = f"/staff/enrolment/{first}"
marks = {"action": "marks", "continuous": 60, "practical": 70, "written": 50}
# Attendance is handled on a printed paper register, not in the portal.
lecturer.post(url, data=marks)
assert lecturer.get(f"/staff/modules/{module_id}/attendance-sheet").status_code == 200
assert b"62% (C)" not in student.get("/lms/").data  # scores live on the results page
assert lecturer.post(url, data={"action": "approve"}).status_code == 403
registry.post(url, data={"action": "approve"})
assert b"Web Foundations" in student.get("/lms/").data  # course card
assert b">62</td>" in student.get("/portal/results").data  # result slip shows mark + grade
assert b"cannot be changed" in lecturer.post(url, data=marks, follow_redirects=True).data
finance.post("/staff/fees/1", data={"semester": 2, "kind": "waiver", "note": "test"})
registration_response = student.post("/portal/register-courses", follow_redirects=True)
assert b"48 approved" not in registration_response.data  # no hardcoded progression threshold without an approved programme rule

# quizzes: lecturer creates one, student attempts once and is auto-graded
from datetime import datetime, timedelta
from review import now
lecturer.post(f"/lms/staff/module/{module_id}/quiz", data={
    "quiz_title": "Quiz one", "quiz_opens": "2020-01-01T00:00",
    "quiz_closes": "2099-01-01T00:00",
    "q0_text": "2+2?", "q0_opt0": "3", "q0_opt1": "4", "q0_opt2": "5", "q0_correct": "1",
    "q1_text": "Capital of Ghana?", "q1_opt0": "Kumasi", "q1_opt1": "Accra",
    "q1_correct": "1"})
with app.app_context():
    from learning import Quiz
    quiz_id = Quiz.query.one().id
page = f"/lms/quiz/{quiz_id}"
assert b"2+2?" in student.get(page).data
# answers are keyed by question id
with app.app_context():
    from learning import QuizQuestion
    qids = [q.id for q in QuizQuestion.query.filter_by(quiz_id=quiz_id)]
student.post(page, data={f"a_{qid}": "1" for qid in qids})
assert b"100%" in student.get(page).data or b"2/2" in student.get(page).data
assert b"already attempted" in student.post(page, follow_redirects=True).data
assert app.test_client().get("/portal/").status_code == 302
print("portal tests passed")
