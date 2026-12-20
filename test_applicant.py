import io, tempfile
from werkzeug.security import generate_password_hash as hashed
from app import create_app
from admissions_models import Application
from models import db
from review import Staff

app = create_app({"SECRET_KEY": "test", "TESTING": True, "WTF_CSRF_ENABLED": False,
                  "SQLALCHEMY_DATABASE_URI": "sqlite://", "UPLOAD_DIR": tempfile.mkdtemp()})
with app.app_context():
    db.session.add(Staff(email="r@example.com", role="registry", password_hash=hashed("long-test-password")))
    db.session.commit()
    from seed import seed
    seed()  # offer acceptance converts the application into a student record, which needs the programme register

data = dict(full_name="Test Applicant", email="a@example.com", phone="0000000000",
            date_of_birth="2007-01-15", programme_code="WDD", qualification="wassce",
            english="C4", maths="C5", integrated_science="B3", social_studies="C6", elective1_subject="EMATH", elective1_grade="B3", elective2_subject="BIO", elective2_grade="C6", elective3_subject="ECON", elective3_grade="D7", consent="y")
for kind in ("photo", "certificate", "national_id"):
    data[kind] = (io.BytesIO(b"%PDF-1.4 old"), "f.pdf")
me, other = app.test_client(), app.test_client()
assert other.get("/apply").status_code == 302  # must have an account first
me.post("/applicant/register", data={"email": "a@example.com",
       "password": "applicant-password", "confirm": "applicant-password"})
# verify email with the code sent (set manually since mail is dev-mode)
with app.app_context():
    from applicant import ApplicantUser
    from portal import digest
    from review import now
    from datetime import timedelta
    u = ApplicantUser.query.filter_by(email="a@example.com").one()
    u.code_hash = digest("123456")
    u.code_expires = now() + timedelta(hours=1)
    db.session.commit()
me.post("/applicant/verify", data={"code": "123456"})
me.post("/apply", data=data)
assert b"Received" in me.get("/applicant/").data
assert me.post("/applicant/offer", data={"answer": "accept"}).status_code == 400  # no offer yet
assert other.get("/applicant/").status_code == 302

registry = app.test_client()
registry.post("/staff/login", data={"email": "r@example.com", "password": "long-test-password"})
registry.post("/staff/application/1/notice", data={"message": "Please send a clearer copy.", "document": "certificate"})
assert b"clearer copy" in me.get("/applicant/").data
me.post("/applicant/notice/1/upload", data={"file": (io.BytesIO(b"%PDF-1.4 new"), "n.pdf")})
assert registry.get("/staff/document/2").data.endswith(b"new")

with app.app_context():
    a = Application.query.one(); a.status = "offered"; reference = a.reference; db.session.commit()
again = app.test_client()
again.post("/applicant/login", data={"email": "a@example.com", "password": "applicant-password"})
again.post("/applicant/offer", data={"answer": "accept"})
assert b"Offer accepted" in again.get("/applicant/").data
assert again.get("/staff/").status_code == 302
print("applicant tests passed")
