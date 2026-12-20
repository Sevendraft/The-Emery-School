import io, tempfile
from werkzeug.security import generate_password_hash as hashed
from app import create_app
from admissions_models import Application
from models import db
from review import Staff

app = create_app({"SECRET_KEY": "test", "TESTING": True, "WTF_CSRF_ENABLED": False,
                  "SQLALCHEMY_DATABASE_URI": "sqlite://", "UPLOAD_DIR": tempfile.mkdtemp()})
with app.app_context():
    for role in ("registry", "committee"):
        db.session.add(Staff(email=f"{role}@example.com", role=role,
                             password_hash=hashed("long-test-password")))
    db.session.commit()

data = dict(full_name="Test Applicant", email="a@example.com", phone="0000000000",
            date_of_birth="2007-01-15", programme_code="FSD", qualification="wassce",
            english="C4", maths="C5", integrated_science="B3", social_studies="C6", elective1_subject="EMATH", elective1_grade="B3", elective2_subject="BIO", elective2_grade="C6", elective3_subject="ECON", elective3_grade="D7", consent="y")
for kind in ("photo", "certificate", "national_id"):
    data[kind] = (io.BytesIO(b"%PDF-1.4 test"), "f.pdf")
applicant = app.test_client()
applicant.post("/applicant/register", data={"email": "a@example.com",
       "password": "test-password-123", "confirm": "test-password-123"})
with app.app_context():
    from applicant import ApplicantUser
    ApplicantUser.query.filter_by(email="a@example.com").one().verified = True
    db.session.commit()
applicant.post("/apply", data=data)

def signed_in(role, password="long-test-password"):
    c = app.test_client()
    c.post("/staff/login", data={"email": f"{role}@example.com", "password": password})
    return c

def status():
    with app.app_context():
        return Application.query.one().status

anon = app.test_client()
for url in ("/staff/", "/staff/application/1", "/staff/document/1"):
    assert anon.get(url).status_code == 302

registry, committee = signed_in("registry"), signed_in("committee")
page = "/staff/application/1"
assert b"Test Applicant" in registry.get(page).data
assert registry.get("/staff/document/1").data.startswith(b"%PDF")
assert registry.post(page, data={"action": "offered"}).status_code == 403
committee.post(page, data={"action": "offered"})
assert status() == "offered"
committee.post(page, data={"action": "declined"})
assert status() == "offered"

for _ in range(5):
    signed_in("registry", "wrong")
assert signed_in("registry").get("/staff/").status_code == 302  # locked
app.config["WTF_CSRF_ENABLED"] = True
assert committee.post(page, data={"action": "declined"}).status_code == 400
print("review tests passed")
