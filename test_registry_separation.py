"""Regression coverage for the College and School Registry boundary."""
import tempfile
from app import create_app
from models import db
from review import Staff
from werkzeug.security import generate_password_hash

app = create_app({"SECRET_KEY": "registry-test", "TESTING": True,
                  "WTF_CSRF_ENABLED": False, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                  "UPLOAD_DIR": tempfile.mkdtemp()})
with app.app_context():
    for email, role in (("college-registry@example.test", "registry"),
                        ("school-registry@example.test", "school_registry")):
        db.session.add(Staff(email=email, role=role,
                             password_hash=generate_password_hash("long-test-password")))
    db.session.commit()

def login(email):
    client = app.test_client()
    response = client.post("/staff/login", data={"email": email,
                             "password": "long-test-password"})
    assert response.status_code == 302
    return client

college = login("college-registry@example.test")
assert college.get("/staff/college-academics/").status_code == 200
assert college.get("/school-portal/").status_code == 403

school = login("school-registry@example.test")
assert school.get("/school-portal/", follow_redirects=True).status_code == 200
assert school.get("/staff/college-academics/").status_code == 403
print("registry separation tests passed")
