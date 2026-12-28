from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, url_for)
from programmes import PROGRAMMES, entry_requirement
from models import db
import grading
from admissions_models import ContactMessage, AdmissionWindow, INTAKE_CHOICES, windows_configured
from institutional import ContentItem

public = Blueprint("public", __name__)

NEWS = []  # Public news is published through the institutional CMS only.


def intake_statuses():
    """Open/scheduled/closed state for each advertised intake, from admin windows."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    configured = windows_configured()
    out = {}
    for key, label in INTAKE_CHOICES:
        year = int(key[:4])
        wins = (AdmissionWindow.query
                .filter(AdmissionWindow.intake_year == year,
                        db.or_(AdmissionWindow.intake == key,
                               AdmissionWindow.intake.is_(None)))
                .all())
        if not configured:
            out[key] = {"label": label, "state": "open", "opens": None}
            continue
        if any(w.opens_at <= now <= w.closes_at for w in wins):
            state, opens = "open", None
        else:
            future = sorted((w for w in wins if w.opens_at > now),
                            key=lambda w: w.opens_at)
            state, opens = ("scheduled", future[0].opens_at) if future else ("closed", None)
        out[key] = {"label": label, "state": state, "opens": opens}
    return out


@public.get("/college")
def home():
    published = ContentItem.query.filter_by(category="news", published=True).order_by(
        ContentItem.created_at.desc()).limit(3).all()
    live_news = [{"tag": "News", "date": n.created_at.strftime("%d %B %Y"),
                  "title": n.title, "body": n.summary or n.body[:220],
                  "url": url_for("public.content_detail", slug=n.slug)} for n in published]
    home_news = live_news[:3]
    return render_template("public/home.html", programmes=PROGRAMMES,
                           intake=current_app.config["INTAKE_YEAR"],
                           open_count=sum(1 for p in PROGRAMMES if p[3] == 1),
                           intakes=intake_statuses(),
                           news=home_news)

@public.get("/about")
def about():
    return render_template("public/about.html")

@public.get("/about/founder")
def founder():
    return render_template("public/founder.html")

@public.get("/the-emery-college")
def college():
    return render_template("public/college.html", programmes=PROGRAMMES)

@public.get("/programmes")
def programme_directory():
    from programmes import PROGRAMMES
    q = request.args.get("q", "").strip()[:100].casefold()
    phase = request.args.get("phase", "").strip()
    items = [p for p in PROGRAMMES if (not q or q in (p[0] + " " + p[1] + " " + " ".join(p[2])).casefold())
             and (not phase or str(p[3]) == phase)]
    return render_template("public/programmes.html", programmes=items, query=request.args.get("q", ""),
                           phase=phase)


@public.get("/programmes/<code>")
def programme(code):
    found = next((p for p in PROGRAMMES if p[0] == code.upper()), None) or abort(404)
    return render_template("public/programme.html", p=found,
                           requirement=entry_requirement(found[0]))

@public.get("/admissions")
def admissions():
    return render_template("public/admissions.html")

@public.get("/admissions/requirements")
def requirements():
    return render_template("public/requirements.html", programmes=PROGRAMMES,
                           standard=eligibility_check_texts())

def eligibility_check_texts():
    return {
        "standard": ("GCSE or equivalent: grade 4 or above in English Language and "
                     "Mathematics, and passes in at least three other subjects."),
        "enhanced": ("GCSE or equivalent: grade 5 or above in English Language and "
                     "Mathematics, and passes in at least three other subjects."),
        "mature": "Applicants aged 21 or over may be considered through the mature route, subject to assessment.",
        "manual": "WASSCE, SSSCE, technical and international qualifications are reviewed as equivalents by the Registry.",
    }

@public.get("/news")
def news():
    published = ContentItem.query.filter_by(category="news", published=True).order_by(
        ContentItem.created_at.desc()).all()
    items = [{"tag": n.category.title(), "date": n.created_at.strftime("%d %B %Y"),
              "title": n.title, "body": n.summary or n.body[:220],
              "url": url_for("public.content_detail", slug=n.slug), "link_text": "Read article"}
             for n in published]
    return render_template("public/news.html", news=items)

@public.get("/content/<slug>")
def content_detail(slug):
    item = ContentItem.query.filter_by(slug=slug, published=True).first_or_404()
    return render_template("public/content_detail.html", item=item)

@public.get("/fees")
def fees():
    return render_template("public/fees.html")

@public.get("/academic-calendar")
def academic_calendar():
    from calendar_data import calendar_for
    return render_template("public/calendar.html",
                           cal=calendar_for(current_app.config["INTAKE_YEAR"]))

@public.get("/international")
def international():
    return render_template("public/international.html")

@public.get("/visit")
def visit():
    return render_template("public/visit.html")

@public.get("/handbook")
def handbook():
    weights = {k: {c: f"{w}%" for c, w in v.items()} for k, v in grading.WEIGHTS.items()}
    return render_template("public/handbook.html", scale=grading.SCALE,
                           weights=weights)

@public.get("/student-life")
def student_life():
    return render_template("public/student_life.html")

@public.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:150]
        email = request.form.get("email", "").strip().lower()[:254]
        phone = request.form.get("phone", "").strip()[:30]
        message = request.form.get("message", "").strip()[:5000]
        if not name or "@" not in email or len(email) < 5 or not message:
            flash("Please provide your name, a valid email and a message.", "error")
        else:
            db.session.add(ContactMessage(name=name, email=email, phone=phone or None,
                                          message=message))
            db.session.commit()
            try:
                from mailer import notify_admin
                notify_admin("New message from the college website",
                             f"Name: {name}\nEmail: {email}\nPhone: {phone or '-'}\n\n{message}",
                             brand="The Emery College")
            except Exception:
                pass
            flash("Thank you — your message has been received. We will respond shortly.", "success")
            return redirect(url_for("public.contact") + "#sent")
    return render_template("public/contact.html")


# Additional institutional information pages. Content is deliberately limited to
# information supported by the current project; administrators can expand it later.
INSTITUTIONAL_PAGES = {
    "academics": {"eyebrow":"Academic information", "title":"Learning built around practical capability", "intro":"Explore the College’s current professional certificate programmes, their entry requirements and the academic information available to students.", "sections":[("Programmes and study areas", "The Emery College currently lists professional certificate programmes in web design and development, full-stack software development, computer networking and IT support, computer and mobile device repair, data analysis and machine learning, and cybersecurity and digital forensics."), ("Academic year", "The published academic calendar organises teaching into two semesters, with examination and resit periods. Students should use the academic calendar and their portal notices for current dates."), ("Academic guidance", "The student handbook provides information about grading, assessment, attendance and academic progression. Programme pages provide the available course and module information.")] , "links":[("Browse programmes","/college#programmes"),("Academic calendar","/academic-calendar"),("Student handbook","/handbook")]},
    "research": {"eyebrow":"Research and projects", "title":"Student projects and applied work", "intro":"This page presents research, practical projects and knowledge-sharing activities that have been formally published by The Emery College.", "sections":[("Published work", "Only research items and project reports approved for publication are displayed here. Browse the updates below when material is available."), ("Student projects", "Project work forms part of practical learning in the College’s technology programmes. Individual projects will be featured here when they have been reviewed and approved for public sharing."), ("Research enquiries", "For a research or collaboration enquiry, contact the College through its official contact page.")], "links":[("Contact the College","/contact"),("Explore programmes","/college#programmes")]},
    "library": {"eyebrow":"Library and learning resources", "title":"Academic documents and learning resources", "intro":"Access the institutional documents and learning materials currently made available by The Emery College.", "sections":[("Course materials", "Students should use the learning area in the student portal for module-specific materials, assignments and announcements."), ("Public academic documents", "The student handbook and academic calendar are available through the website. Additional approved documents appear in the resources list below."), ("Library assistance", "The online catalogue and lending system are not currently provided through this website. Contact the College for assistance with access to learning resources.")], "links":[("Student portal","/portal/login"),("Student handbook","/handbook"),("Academic calendar","/academic-calendar")]},
    "careers": {"eyebrow":"Careers and opportunities", "title":"Build skills for the world of work", "intro":"The College’s professional certificate programmes are designed around practical computing and technology skills and entry-level career pathways.", "sections":[("Programme pathways", "Current programme pages outline example entry-level roles associated with each area of study. These are indicative pathways, not guarantees of employment."), ("Recruitment enquiries", "Employment and recruitment enquiries can be directed to the institution through its official contact channels."), ("Career preparation", "Students can use programme learning, practical assignments and project work to develop skills relevant to their chosen area.")], "links":[("Explore programmes","/college#programmes"),("Contact us","/contact")]},
    "alumni": {"eyebrow":"Alumni", "title":"Alumni relations", "intro":"The College will publish alumni updates and engagement activities here as its graduate community develops.", "sections":[("Alumni registration", "Graduates may submit their contact details through the alumni registration form. Registration records interest; it does not imply that a formal alumni association or programme is already operating."), ("Stories and activities", "Alumni profiles, reunions and mentorship activities will be published when they are confirmed by the institution."), ("Contact", "For alumni enquiries, contact the College through its official contact page.")], "links":[("Contact the College","/contact")]},
    "events": {"eyebrow":"Events and important dates", "title":"Academic dates and confirmed events", "intro":"Use the academic calendar for published dates. Public events are listed here only after they have been confirmed by the institution.", "sections":[("Academic calendar", "The academic calendar provides the published academic-year structure. Students should also check their portal notices for changes that apply to their programme or class."), ("Confirmed events", "Confirmed public lectures, workshops, orientation sessions and other institutional events will appear in the updates below."), ("Event enquiries", "For event-related enquiries, contact the institution through its official contact page.")], "links":[("View academic calendar","/academic-calendar"),("Latest news","/news"),("Contact us","/contact")]}
}

@public.get("/academics")
def academics():
    items = ContentItem.query.filter(ContentItem.category.in_(["faculty", "department"]),
                                     ContentItem.published.is_(True)).order_by(ContentItem.title.asc()).all()
    return render_template("public/section.html", page=INSTITUTIONAL_PAGES["academics"], content_items=items)

@public.get("/research")
def research():
    items = ContentItem.query.filter_by(category="research", published=True).order_by(ContentItem.created_at.desc()).all()
    return render_template("public/section.html", page=INSTITUTIONAL_PAGES["research"], content_items=items)

@public.get("/library")
def library():
    items = ContentItem.query.filter_by(category="resource", published=True).order_by(ContentItem.created_at.desc()).all()
    return render_template("public/section.html", page=INSTITUTIONAL_PAGES["library"], content_items=items)

@public.get("/careers")
def careers():
    items = ContentItem.query.filter_by(category="career", published=True).order_by(ContentItem.created_at.desc()).all()
    return render_template("public/section.html", page=INSTITUTIONAL_PAGES["careers"], content_items=items)

@public.get("/alumni")
def alumni():
    return render_template("public/section.html", page=INSTITUTIONAL_PAGES["alumni"], content_items=[],
                           alumni_registration_url=url_for("institutional.alumni_register"))

@public.get("/events")
def events():
    items = ContentItem.query.filter_by(category="event", published=True).order_by(
        ContentItem.event_date.is_(None), ContentItem.event_date.asc(), ContentItem.created_at.desc()).all()
    return render_template("public/events.html", items=items)

@public.get("/search")
def site_search():
    from flask import url_for
    from programmes import PROGRAMMES
    query = request.args.get("q", "").strip()[:100]
    results = []
    if query:
        needle = query.casefold()
        pages = [("About the College", "Practical education and institutional information", "/about"),
                 ("Admissions", "How to apply, entry requirements and application guidance", "/admissions"),
                 ("Academic calendar", "Semester dates and academic year information", "/academic-calendar"),
                 ("Fees and payment", "Tuition and payment information", "/fees"),
                 ("Student handbook", "Grading, assessment and academic guidance", "/handbook"),
                 ("Student life", "Student activities and support", "/student-life"),
                 ("Research and innovation", "Research and applied learning information", "/research"),
                 ("Library and learning resources", "Academic resources and documents", "/library"),
                 ("Careers", "Career pathways and opportunities", "/careers"),
                 ("Alumni", "Graduate community and alumni information", "/alumni"),
                 ("News and announcements", "Latest institutional updates", "/news"),
                 ("Contact", "Contact details and enquiry form", "/contact")]
        for title, desc, href in pages:
            if needle in (title + " " + desc).casefold():
                results.append({"title":title,"description":desc,"url":href,"type":"Information"})
        for item in PROGRAMMES:
            if needle in (item[0] + " " + item[1] + " " + " ".join(item[2])).casefold():
                results.append({"title":item[1],"description":"Programme information, entry requirements and career pathways.","url":url_for("public.programme",code=item[0]),"type":"Programme"})
        for item in NEWS:
            if needle in (item["title"] + " " + item["body"] + " " + item["tag"]).casefold():
                results.append({"title":item["title"],"description":item["body"],"url":item["url"],"type":"News"})
        for item in ContentItem.query.filter_by(published=True).all():
            if needle in (item.title + " " + item.summary + " " + item.body + " " + item.category).casefold():
                results.append({"title": item.title, "description": item.summary or item.body[:220],
                                "url": url_for("public.content_detail", slug=item.slug),
                                "type": item.category.title()})
    return render_template("public/search.html", query=query, results=results)


@public.get("/campuses")
def campuses():
    items = ContentItem.query.filter_by(category="campus", published=True).order_by(ContentItem.title.asc()).all()
    return render_template("public/campuses.html", items=items)
