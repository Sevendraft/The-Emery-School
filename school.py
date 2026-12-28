"""The Emery School International — public pages and enrolment enquiries."""
import re
import secrets
from datetime import date, datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for

from admissions_models import ContactMessage, SchoolEnquiry
from models import db

school = Blueprint("school", __name__, url_prefix="/school")

INTERESTS = ["Pre-School", "Primary School", "Homework Club", "Music Club",
             "Keyboard/Piano Lessons", "Coding Club", "Art and Crafts Club",
             "African Beading Club"]
TITLES = ["", "Mr", "Mrs", "Ms", "Dr"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SERVICES = [
    {"title": "Pre-School", "bg": "#CFF5E7", "text":
     "A nurturing program for children aged 2-5, focusing on play-based learning, "
     "social development, and early literacy skills in a warm, caring environment.",
     "list": ["Ages 2-5 years", "Play-based learning approach",
              "Social & emotional development"]},
    {"title": "Primary School", "bg": "#D8A7B1", "text":
     "Comprehensive education for children aged 6-12, with a strong academic "
     "foundation, creative expression, and character development programs.",
     "list": ["Ages 6-12 years", "British curriculum",
              "STEM & Arts integration"]},
]

CLUBS = [
    {"title": "Music Club", "img": "img/club-music.jpg", "interest": "Music Club",
     "text": "Learn instruments, vocal training, and music theory"},
    {"title": "Coding Club", "img": "img/club-coding.jpg", "interest": "Coding Club",
     "text": "Programming basics, robotics, and digital creativity"},
    {"title": "Art & Crafts", "img": "img/club-art.jpg", "interest": "Art and Crafts Club",
     "text": "Painting, drawing, sculpture, and creative expression"},
    {"title": "Homework Club", "img": "img/club-homework.jpg", "interest": "Homework Club",
     "text": "Guided study sessions and academic support"},
    {"title": "African Beading Club", "img": "img/club-beading.jpg", "interest": "African Beading Club",
     "text": "Traditional beading techniques and cultural crafts"},
]

WHY = [
    {"title": "Safe Environment",
     "text": "State-of-the-art security systems and trained staff ensure your child's safety at all times"},
    {"title": "Qualified Educators",
     "text": "Internationally certified teachers passionate about nurturing young minds"},
    {"title": "International Exposure",
     "text": "British curriculum and multicultural environment preparing students for the world"},
    {"title": "Leadership Development",
     "text": "Programs designed to build confidence, resilience, and leadership skills"},
]

ABOUT_CARDS = [
    {"img": "img/safe.png", "title": "Safe Learning",
     "text": "A secure and nurturing environment for all students"},
    {"img": "img/teachers.png", "title": "Expert Teachers",
     "text": "Highly qualified educators dedicated to excellence"},
    {"img": "img/global.png", "title": "Global Perspective",
     "text": "British curriculum and cultural exposure"},
    {"img": "img/future.png", "title": "Future Ready",
     "text": "Skills and knowledge for tomorrow's challenges"},
]

@school.route("/")
def home():
    return render_template("school/home.html", services=SERVICES, clubs=CLUBS,
                           why=WHY, about_cards=ABOUT_CARDS, interests=INTERESTS)

def age_on(dob, on=None):
    on = on or date.today()
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))

@school.route("/enrol", methods=["GET", "POST"])
def enrol():
    values = {k: "" for k in ("child_name", "dob", "brief_background",
                              "parent_first_name", "parent_last_name",
                              "parent_occupation", "contact_address", "mobile", "email")}
    values["parent_title"] = ""
    selected = []
    errors = {}
    age_display = ""

    if request.method == "POST":
        f = request.form
        values.update({k: (f.get(k) or "").strip() for k in values})
        selected = [i for i in INTERESTS if i in f.getlist("interests")]

        try:
            dob = datetime.strptime(values["dob"], "%Y-%m-%d").date()
            if dob >= date.today():
                raise ValueError
            age_display = f"{age_on(dob)} years"
        except ValueError:
            dob, errors["dob"] = None, "Enter a valid date of birth."
        for key, label in (("child_name", "the child's name"),
                           ("parent_first_name", "the parent's first name"),
                           ("parent_last_name", "the parent's last name"),
                           ("mobile", "a mobile number"),
                           ("email", "an email address")):
            if not values[key]:
                errors[key] = f"Please enter {label}."
        if values["email"] and not EMAIL_RE.match(values["email"]):
            errors["email"] = "Enter a valid email address."
        if values["parent_title"] not in TITLES:
            values["parent_title"] = ""

        uploads = [u for u in request.files.getlist("documents") if u.filename]
        stored_docs = []
        if uploads:
            from learning import store
            for u in uploads[:5]:
                name = store(u)
                if not name:
                    errors["documents"] = "Documents must be PDF, JPG, PNG, ZIP, DOCX or PPTX files."
                    break
                stored_docs.append({"name": u.filename[:120], "stored_name": name})

        if not errors:
            enquiry = SchoolEnquiry(
                reference=f"SCH-{secrets.token_hex(4).upper()}",
                child_name=values["child_name"], child_dob=dob,
                brief_background=values["brief_background"] or None,
                parent_title=values["parent_title"] or None,
                parent_first_name=values["parent_first_name"],
                parent_last_name=values["parent_last_name"],
                parent_occupation=values["parent_occupation"] or None,
                contact_address=values["contact_address"] or None,
                mobile=values["mobile"], email=values["email"].lower(),
                interests=selected, documents=stored_docs)
            db.session.add(enquiry)
            db.session.commit()
            from mailer import send_mail, notify_admin
            notify_admin(
                f"New school enrolment {enquiry.reference} — {enquiry.child_name}",
                f"A new enrolment enquiry was submitted on the school website.\n\n"
                f"Reference: {enquiry.reference}\n"
                f"Child: {enquiry.child_name} (born {enquiry.child_dob})\n"
                f"Parent/Guardian: {enquiry.parent_name}\n"
                f"Mobile: {enquiry.mobile}\n"
                f"Email: {enquiry.email}\n"
                f"Interests: {', '.join(enquiry.interests) or 'Not specified'}\n\n"
                "The enquiry is available in the EMS school registry.",
                brand="The Emery School International")
            send_mail(enquiry.email,
                      f"Enrolment received — {enquiry.reference}",
                      f"Hello {enquiry.parent_name},\n\n"
                      f"We have received the enrolment enquiry for {enquiry.child_name}.\n"
                      f"Your reference number is {enquiry.reference}.\n\n"
                      "Keep this reference safe — you will need it (with your mobile number "
                      "or email) to check your enrolment status:\n"
                      f"{url_for('school.status', _external=True)}\n\n"
                      "Our admissions team will contact you shortly.\n\nThe Emery School International",
                      brand="The Emery School International")
            return render_template("school/done.html", reference=enquiry.reference,
                                   child_name=enquiry.child_name, email=enquiry.email)

    return render_template("school/enrol.html", values=values, errors=errors,
                           interests=INTERESTS, selected=selected, titles=TITLES,
                           now_date=date.today().isoformat(), age_display=age_display)

@school.route("/status", methods=["GET", "POST"])
def status():
    """Parents check the progress of a school enrolment enquiry."""
    found = None
    errors = {}
    if request.method == "POST":
        reference = request.form.get("reference", "").strip().upper()
        contact = request.form.get("contact", "").strip().lower()
        if not reference or not contact:
            errors["form"] = "Enter both your reference number and the mobile number or email used on the form."
        else:
            found = SchoolEnquiry.query.filter_by(reference=reference).first()
            if not found or (found.mobile.lower() != contact
                             and found.email.lower() != contact):
                errors["form"] = "No enrolment found with those details. Check the reference and contact information."
                found = None
    return render_template("school/status.html", found=found, errors=errors,
                           reference=request.form.get("reference", "") if request.method == "POST" else "")

@school.post("/contact")
def contact():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    message = request.form.get("message", "").strip()
    if not name or not EMAIL_RE.match(email) or not message:
        flash("Please provide your name, a valid email and a message.", "error")
        return redirect(url_for("school.home") + "#contact")
    db.session.add(ContactMessage(name=name[:150], email=email, phone=phone[:30] or None,
                                  message=message[:5000]))
    db.session.commit()
    try:
        from mailer import notify_admin
        notify_admin("New message from the school website",
                     f"Name: {name}\nEmail: {email}\nPhone: {phone or '-'}\n\n{message}",
                     brand="The Emery School International")
    except Exception:
        pass
    flash("Thank you — your message has been received. We will get back to you soon.", "success")
    return redirect(url_for("school.home") + "#contact")
