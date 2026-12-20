from app import create_app
from programmes import PROGRAMMES
import eligibility

app = create_app({"SECRET_KEY": "test", "SQLALCHEMY_DATABASE_URI": "sqlite://"})
client = app.test_client()
assert client.get("/").status_code == 302  # landing redirects to the school site
assert client.get("/", follow_redirects=True).request.path == "/school/"
for url in ("/college", "/admissions", "/staff/login"):
    assert client.get(url).status_code == 200, url
assert client.get("/apply").status_code == 302  # requires an applicant account
for code, name, roles, phase in PROGRAMMES:
    page = client.get(f"/programmes/{code.lower()}")
    assert page.status_code == 200
    assert (b"Apply for " in page.data) == (code in eligibility.OPEN_PROGRAMMES)
assert client.get("/programmes/xxx").status_code == 404
print("website tests passed")
