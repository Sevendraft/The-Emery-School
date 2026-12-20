"""Institutional CMS and public engagement features for The Emery College.

All published content is managed by authorised staff. Public forms create records
for follow-up; they do not claim external integrations or automated approvals.
"""
import os, re, secrets
from datetime import datetime, date
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, session, url_for)
from werkzeug.utils import secure_filename

from models import db

institutional = Blueprint("institutional", __name__, url_prefix="/institutional")

CONTENT_CATEGORIES = {
    "page": "Institutional pages",
    "news": "News articles",
    "event": "Events",
    "research": "Research and publications",
    "resource": "Library resources",
    "career": "Career opportunities",
    "faculty": "Faculties and schools",
    "department": "Departments",
    "campus": "Campuses",
}

ALLOWED_FILES = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
                 ".png", ".jpg", ".jpeg", ".webp"}

def utcnow():
    return datetime.utcnow()

def make_slug(value):
    value = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return value[:150] or secrets.token_hex(4)

class ContentItem(db.Model):
    __tablename__ = "institutional_content"
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(30), nullable=False, index=True)
    title = db.Column(db.String(220), nullable=False)
    slug = db.Column(db.String(180), nullable=False, unique=True, index=True)
    summary = db.Column(db.String(600), nullable=False, default="")
    body = db.Column(db.Text, nullable=False, default="")
    location = db.Column(db.String(220))
    event_date = db.Column(db.DateTime)
    attachment = db.Column(db.String(255))
    image = db.Column(db.String(255))
    published = db.Column(db.Boolean, nullable=False, default=False, index=True)
    featured = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

class NewsletterSubscriber(db.Model):
    __tablename__ = "newsletter_subscriber"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    consented_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    active = db.Column(db.Boolean, nullable=False, default=True)

class AlumniRegistration(db.Model):
    __tablename__ = "alumni_registration"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(254), nullable=False, index=True)
    phone = db.Column(db.String(40))
    programme = db.Column(db.String(160))
    graduation_year = db.Column(db.Integer)
    occupation = db.Column(db.String(160))
    consented_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    status = db.Column(db.String(20), nullable=False, default="new")

class CareerApplication(db.Model):
    __tablename__ = "career_application"
    id = db.Column(db.Integer, primary_key=True)
    vacancy_id = db.Column(db.Integer, db.ForeignKey("institutional_content.id"), nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    phone = db.Column(db.String(40))
    cover_note = db.Column(db.Text, nullable=False)
    cv_filename = db.Column(db.String(255))
    submitted_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    status = db.Column(db.String(20), nullable=False, default="received")
    vacancy = db.relationship(ContentItem)

class EventRegistration(db.Model):
    __tablename__ = "event_registration"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("institutional_content.id"), nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    phone = db.Column(db.String(40))
    registered_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    event = db.relationship(ContentItem)

def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        from review import Staff
        staff = db.session.get(Staff, session.get("staff_id") or 0)
        if not staff or not staff.active:
            return redirect(url_for("review.login", next=request.path))
        if staff.role not in ("system_admin", "registry", "committee"):
            abort(403)
        g.staff = staff
        return view(*args, **kwargs)
    return wrapped

def valid_email(value):
    value = (value or "").strip().lower()
    return len(value) <= 254 and bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value))

def store_upload(file, allowed=ALLOWED_FILES):
    if not file or not file.filename:
        return None
    filename = secure_filename(file.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in allowed:
        raise ValueError("Unsupported file type.")
    folder = os.path.join(current_app.config["UPLOAD_DIR"], "institutional")
    os.makedirs(folder, exist_ok=True)
    stored = secrets.token_hex(16) + ext
    file.save(os.path.join(folder, stored))
    return stored

@institutional.get("/admin")
@staff_required
def admin():
    counts = {key: ContentItem.query.filter_by(category=key).count() for key in CONTENT_CATEGORIES}
    return render_template("institutional/admin.html", counts=counts,
                           categories=CONTENT_CATEGORIES,
                           subscribers=NewsletterSubscriber.query.count(),
                           alumni=AlumniRegistration.query.count(),
                           applications=CareerApplication.query.count())

@institutional.get("/admin/content")
@staff_required
def content_list():
    category = request.args.get("category", "")
    query = ContentItem.query
    if category in CONTENT_CATEGORIES:
        query = query.filter_by(category=category)
    items = query.order_by(ContentItem.updated_at.desc()).all()
    return render_template("institutional/content_list.html", items=items,
                           categories=CONTENT_CATEGORIES, selected=category)

@institutional.route("/admin/content/new", methods=["GET", "POST"])
@institutional.route("/admin/content/<int:item_id>/edit", methods=["GET", "POST"])
@staff_required
def content_edit(item_id=None):
    item = db.session.get(ContentItem, item_id) if item_id else ContentItem()
    if item_id and not item:
        abort(404)
    if request.method == "POST":
        category = request.form.get("category", "")
        title = request.form.get("title", "").strip()[:220]
        summary = request.form.get("summary", "").strip()[:600]
        body = request.form.get("body", "").strip()
        if category not in CONTENT_CATEGORIES or not title or not body:
            flash("Choose a content type and provide a title and body.", "error")
        else:
            item.category, item.title, item.summary, item.body = category, title, summary, body
            item.slug = make_slug(request.form.get("slug") or title)
            collision = ContentItem.query.filter(ContentItem.slug == item.slug,
                                                  ContentItem.id != item.id).first()
            if collision:
                item.slug += "-" + secrets.token_hex(3)
            item.location = request.form.get("location", "").strip()[:220] or None
            raw_date = request.form.get("event_date", "").strip()
            if raw_date:
                try:
                    item.event_date = datetime.fromisoformat(raw_date)
                except ValueError:
                    item.event_date = None
            else:
                item.event_date = None
            item.published = request.form.get("published") == "on"
            item.featured = request.form.get("featured") == "on"
            try:
                upload = request.files.get("attachment")
                if upload and upload.filename:
                    item.attachment = store_upload(upload)
                image = request.files.get("image")
                if image and image.filename:
                    item.image = store_upload(image, {".png", ".jpg", ".jpeg", ".webp"})
                if not item.created_at:
                    db.session.add(item)
                db.session.commit()
                flash("Content saved.", "success")
                return redirect(url_for("institutional.content_list", category=category))
            except ValueError as exc:
                db.session.rollback()
                flash(str(exc), "error")
    return render_template("institutional/content_form.html", item=item,
                           categories=CONTENT_CATEGORIES)

@institutional.post("/admin/content/<int:item_id>/delete")
@staff_required
def content_delete(item_id):
    item = db.session.get(ContentItem, item_id) or abort(404)
    db.session.delete(item)
    db.session.commit()
    flash("Content deleted.", "success")
    return redirect(url_for("institutional.content_list", category=item.category))

@institutional.get("/admin/engagement")
@staff_required
def engagement():
    return render_template("institutional/engagement.html",
        subscribers=NewsletterSubscriber.query.order_by(NewsletterSubscriber.consented_at.desc()).all(),
        alumni=AlumniRegistration.query.order_by(AlumniRegistration.consented_at.desc()).all(),
        applications=CareerApplication.query.order_by(CareerApplication.submitted_at.desc()).all(),
        registrations=EventRegistration.query.order_by(EventRegistration.registered_at.desc()).all())

@institutional.post("/newsletter")
def newsletter():
    email = request.form.get("email", "").strip().lower()
    if not valid_email(email) or request.form.get("consent") != "yes":
        flash("Enter a valid email and confirm your consent to receive updates.", "error")
    else:
        row = NewsletterSubscriber.query.filter_by(email=email).first()
        if row:
            row.active = True
        else:
            db.session.add(NewsletterSubscriber(email=email))
        db.session.commit()
        flash("Thank you. Your email has been added to the updates list.", "success")
    return redirect(request.referrer or url_for("public.home"))

@institutional.route("/alumni/register", methods=["GET", "POST"])
def alumni_register():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()[:160]
        email = request.form.get("email", "").strip().lower()
        if not name or not valid_email(email) or request.form.get("consent") != "yes":
            flash("Please provide your name, a valid email and consent.", "error")
        else:
            db.session.add(AlumniRegistration(
                full_name=name, email=email,
                phone=request.form.get("phone", "").strip()[:40] or None,
                programme=request.form.get("programme", "").strip()[:160] or None,
                graduation_year=int(request.form["graduation_year"]) if request.form.get("graduation_year", "").isdigit() else None,
                occupation=request.form.get("occupation", "").strip()[:160] or None))
            db.session.commit()
            flash("Thank you. Your alumni registration has been received.", "success")
            return redirect(url_for("institutional.alumni_register"))
    return render_template("institutional/alumni_register.html")

@institutional.route("/events/<slug>/register", methods=["GET", "POST"])
def event_register(slug):
    event = ContentItem.query.filter_by(slug=slug, category="event", published=True).first_or_404()
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()[:160]
        email = request.form.get("email", "").strip().lower()
        if not name or not valid_email(email):
            flash("Provide your name and a valid email address.", "error")
        else:
            db.session.add(EventRegistration(event_id=event.id, full_name=name, email=email,
                phone=request.form.get("phone", "").strip()[:40] or None))
            db.session.commit()
            flash("Your event registration has been received.", "success")
            return redirect(url_for("public.events"))
    return render_template("institutional/event_register.html", event=event)

@institutional.route("/careers/<slug>/apply", methods=["GET", "POST"])
def career_apply(slug):
    vacancy = ContentItem.query.filter_by(slug=slug, category="career", published=True).first_or_404()
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()[:160]
        email = request.form.get("email", "").strip().lower()
        note = request.form.get("cover_note", "").strip()[:5000]
        cv = request.files.get("cv")
        if not name or not valid_email(email) or not note or not cv or not cv.filename:
            flash("Complete the required fields and attach your CV.", "error")
        else:
            try:
                stored = store_upload(cv, {".pdf", ".doc", ".docx"})
                db.session.add(CareerApplication(vacancy_id=vacancy.id, full_name=name,
                    email=email, phone=request.form.get("phone", "").strip()[:40] or None,
                    cover_note=note, cv_filename=stored))
                db.session.commit()
                flash("Your application has been received.", "success")
                return redirect(url_for("public.careers"))
            except ValueError as exc:
                flash(str(exc), "error")
    return render_template("institutional/career_apply.html", vacancy=vacancy)

@institutional.get("/media/<int:item_id>")
def content_media(item_id):
    item = db.session.get(ContentItem, item_id) or abort(404)
    if not item.published or not item.image:
        abort(404)
    folder = os.path.join(current_app.config["UPLOAD_DIR"], "institutional")
    return send_from_directory(folder, item.image, as_attachment=False)


@institutional.get("/resource/<int:item_id>/download")
def resource_download(item_id):
    item = db.session.get(ContentItem, item_id) or abort(404)
    if item.category != "resource" or not item.published or not item.attachment:
        abort(404)
    folder = os.path.join(current_app.config["UPLOAD_DIR"], "institutional")
    return send_from_directory(folder, item.attachment, as_attachment=True)


@institutional.get("/admin/career/<int:application_id>/cv")
@staff_required
def career_cv(application_id):
    application = db.session.get(CareerApplication, application_id) or abort(404)
    if not application.cv_filename:
        abort(404)
    folder = os.path.join(current_app.config["UPLOAD_DIR"], "institutional")
    return send_from_directory(folder, application.cv_filename, as_attachment=True)
