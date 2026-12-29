from app import create_app
from programmes import PROGRAMMES
import eligibility

app = create_app({"SECRET_KEY": "test", "SQLALCHEMY_DATABASE_URI": "sqlite://"})
client = app.test_client()
assert client.get("/").status_code == 200  # school site is the front door
assert b"The Emery School International" in client.get("/").data
assert client.get("/enrol").status_code == 200
assert client.get("/school/").status_code == 302  # legacy URL redirects
for url in ("/college", "/admissions", "/staff/login"):
    assert client.get(url).status_code == 200, url
assert client.get("/apply").status_code == 302  # requires an applicant account
for code, name, roles, phase in PROGRAMMES:
    page = client.get(f"/programmes/{code.lower()}")
    assert page.status_code == 200
    assert (b"Apply for " in page.data) == (code in eligibility.OPEN_PROGRAMMES)
assert client.get("/programmes/xxx").status_code == 404
print("website tests passed")
