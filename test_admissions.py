import io, tempfile
from app import create_app
from admissions_models import Application
from eligibility import check
from models import db

ok = ["D7", "D7", "D7"]
assert check("WDD", "wassce", "D7", "D7", ok, 18) == "meets_requirements"
assert check("FSD", "wassce", "D7", "C6", ok, 18) == "does_not_appear_to_meet"
assert check("FSD", "wassce", "C6", "C6", ok, 18) == "meets_requirements"
assert check("CNI", "wassce", "E8", "D7", ok, 22) == "mature_route"
assert check("CNI", "other", "", "", ["", "", ""], 19) == "manual_review"

tmp = tempfile.mkdtemp()
app = create_app({"SECRET_KEY": "test", "TESTING": True, "WTF_CSRF_ENABLED": False,
                  "SQLALCHEMY_DATABASE_URI": "sqlite://", "UPLOAD_DIR": tmp})
client = app.test_client()
client.post("/applicant/register", data={"email": "test@example.com",
       "password": "test-password-123", "confirm": "test-password-123"})
with app.app_context():
    from applicant import ApplicantUser
    ApplicantUser.query.filter_by(email="test@example.com").one().verified = True
    db.session.commit()

def data(content=b"%PDF-1.4 test"):
    d = dict(full_name="Test Applicant", email="test@example.com", phone="0000000000",
             date_of_birth="2007-01-15", programme_code="WDD", qualification="wassce",
             english="C4", maths="C5", integrated_science="B3", social_studies="C6", elective1_subject="EMATH", elective1_grade="B3", elective2_subject="BIO", elective2_grade="C6", elective3_subject="ECON", elective3_grade="D7", consent="y")
    for k in ("photo", "certificate", "national_id"):
        d[k] = (io.BytesIO(content), "file.pdf")
    return d

assert b"Upload a PDF" in client.post("/apply", data=data(b"not a pdf")).data
assert b"Application received" in client.post("/apply", data=data()).data
assert b"already exists" in client.post("/apply", data=data()).data
with app.app_context():
    assert Application.query.count() == 1
    assert Application.query.one().eligibility == "meets_requirements"
app.config["WTF_CSRF_ENABLED"] = True
assert client.post("/apply", data=data()).status_code == 400
print("admissions tests passed")
