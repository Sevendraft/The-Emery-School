"""Seed realistic sample data for testing every part of the platform.

Run:  py seed_demo.py
Safe to run more than once — existing demo records are skipped.

Demo logins (all passwords below):
  System Admin:        admin@theemeryschool.com        / SystemAdmin2026!
  Human Resources:     hr@theemeryschool.com           / HR2026!
  College Registry:    registry@theemeryschool.com     / Registry2026!
  School Registry:     schoolregistry@theemeryschool.com / SchoolRegistry2026!
  School Teacher:      schoolteacher@theemeryschool.com / SchoolTeacher2026!
  Staff (committee):   committee@theemeryschool.com    / Committee2026!
  Staff (lecturer):    lecturer@theemeryschool.com     / Lecturer2026!
  Staff (finance):     finance@theemeryschool.com      / Finance2026!
  Applicant:           ama.serwaa@example.com          / Applicant2026!
                       kwame.appiah@example.com        / Applicant2026!
                       efua.mensah@example.com         / Applicant2026!
                       yaw.boateng@example.com         / Applicant2026!
                       abena.osei@example.com          / Applicant2026!
                       kofi.asante@example.com         / Applicant2026!
  Student:             efua.mensah@example.com         / Student2026!
                       index number printed below
"""
from datetime import date, datetime, timedelta, timezone

from app import create_app
from models import db, Programme, Module, ProgrammeModule, Student, Enrolment
from admissions_models import Application, Document, SchoolEnquiry, ContactMessage
from applicant import ApplicantUser, Notice
from review import Staff, Review
from portal import StudentAccount, TranscriptRequest, StudentSupportRequest
from finance import FeeEntry
from learning import Teaching, TeachingAssignment, Post, Quiz, QuizQuestion, QuizAttempt, ScheduleSlot
from central_admin import StaffProfile
from college_academics import (AcademicYear, AcademicTerm, CourseRegistration,
                               ResitRequest, CollegeExam, DeferredExamRequest)
from school_system import (SchoolClass, SchoolPupil, SchoolParent, ParentPupil,
                           SchoolInvoice, SchoolPayment, SchoolAnnouncement,
                           SchoolTimetable, SchoolAssessment, SchoolMark,
                           SchoolAcademicYear, SchoolTeacherProfile,
                           SchoolTeacherAssignment, SchoolLessonPlan, SchoolAssignment)
from seed import seed
from grading import grade as letter_grade
from werkzeug.security import generate_password_hash

INTAKE = 2027
APPLICANT_PW = "Applicant2026!"
STUDENT_PW = "Student2026!"


def days_ago(n):
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=n)


def make_user(email):
    if ApplicantUser.query.filter_by(email=email).first():
        return None
    u = ApplicantUser(email=email, password_hash=generate_password_hash(APPLICANT_PW),
                      verified=True)
    db.session.add(u)
    return u


ELECTIVE_NAMES = ["Elective Mathematics", "Biology", "Chemistry", "Physics",
                  "Economics", "ICT (Elective)", "Geography", "Government"]


def modern_results(res):
    """Upgrade compact {english,maths,others} seed data to named WASSCE subjects."""
    if not res or "electives" in res or "others" not in res:
        return res
    others = list(res.get("others") or [])
    return {"english": res.get("english"), "maths": res.get("maths"), "others": [],
            "integrated_science": others[0] if len(others) > 0 else None,
            "social_studies": others[1] if len(others) > 1 else None,
            "electives": [{"subject": ELECTIVE_NAMES[i % len(ELECTIVE_NAMES)], "grade": g}
                          for i, g in enumerate(others[2:])]}


def make_application(email, name, phone, dob, code, qual, results, elig, status,
                     created_days_ago):
    if Application.query.filter_by(email=email, programme_code=code,
                                   intake_year=INTAKE).first():
        return None
    a = Application(
        reference=f"EC{INTAKE}-DEMO{Application.query.count() + 1:02d}",
        full_name=name, email=email, phone=phone, date_of_birth=dob,
        programme_code=code, intake_year=INTAKE, qualification=qual,
        results=modern_results(results), eligibility=elig, status=status,
        consented_at=days_ago(created_days_ago))
    a.created_at = days_ago(created_days_ago)
    db.session.add(a)
    db.session.flush()
    return a


def add_review(app, staff, action, note, days):
    if Review.query.filter_by(application_id=app.id, action=action).first():
        return
    r = Review(application_id=app.id, staff_id=staff.id, action=action, note=note)
    r.created_at = days_ago(days)
    db.session.add(r)


def main():
    app = create_app()
    with app.app_context():
        seed()  # curriculum: programmes, modules, competencies

        # ---------- staff ----------
        def staff(email, role, pw):
            s = Staff.query.filter_by(email=email).first()
            if not s:
                s = Staff(email=email, role=role,
                          password_hash=generate_password_hash(pw))
                db.session.add(s)
                db.session.flush()
            return s

        registry = staff("registry@theemeryschool.com", "registry", "Registry2026!")
        school_registry = staff("schoolregistry@theemeryschool.com", "school_registry", "SchoolRegistry2026!")
        committee = staff("committee@theemeryschool.com", "committee", "Committee2026!")
        lecturer = staff("lecturer@theemeryschool.com", "lecturer", "Lecturer2026!")
        staff("finance@theemeryschool.com", "finance", "Finance2026!")
        admin = staff("admin@theemeryschool.com", "system_admin", "SystemAdmin2026!")
        hr = staff("hr@theemeryschool.com", "human_resources", "HR2026!")
        school_teacher = staff("schoolteacher@theemeryschool.com", "school_teacher", "SchoolTeacher2026!")

        # ---------- HR staff profiles (linked to the staff accounts) ----------
        profiles = {
            registry.id: dict(full_name="Efua Owusu", employee_id="EC-HR-0001",
                rank="Registrar", department="Registry", designation="College Registrar",
                employment_type="Full-time", start_date=date(2019, 9, 1),
                highest_qualification="MSc Information Systems",
                qualification_details="University of Ghana, 2017"),
            school_registry.id: dict(full_name="Kojo Antwi", employee_id="EC-HR-0002",
                rank="School Administrator", department="School Administration",
                designation="School Registrar", employment_type="Full-time",
                start_date=date(2020, 1, 6),
                highest_qualification="BSc Education",
                qualification_details="University of Cape Coast, 2015"),
            committee.id: dict(full_name="Prof. Nana Akua Frimpong", employee_id="EC-HR-0003",
                rank="Professor", department="Academic Board",
                designation="Chairperson, Admissions Committee", employment_type="Full-time",
                start_date=date(2015, 9, 1),
                highest_qualification="PhD Computer Science",
                qualification_details="Kwame Nkrumah University of Science and Technology, 2009"),
            lecturer.id: dict(full_name="Dr. Ama Serwaa", employee_id="EC-HR-0004",
                rank="Senior Lecturer", department="Computing",
                designation="Programme Leader, Web Design & Development",
                employment_type="Full-time", start_date=date(2021, 9, 1),
                highest_qualification="MSc Web Engineering",
                qualification_details="University of Ghana, 2020"),
            admin.id: dict(full_name="Yaw Darko", employee_id="EC-HR-0005",
                rank="Systems Administrator", department="ICT Services",
                designation="Head of ICT", employment_type="Full-time",
                start_date=date(2018, 2, 1),
                highest_qualification="BSc Information Technology",
                qualification_details="Ashesi University, 2016"),
            hr.id: dict(full_name="Abena Osei", employee_id="EC-HR-0006",
                rank="HR Officer", department="Human Resources",
                designation="HR Manager", employment_type="Full-time",
                start_date=date(2022, 8, 1),
                highest_qualification="BA Human Resource Management",
                qualification_details="Ghana Institute of Management and Public Administration, 2021"),
        }
        finance_staff = Staff.query.filter_by(email="finance@theemeryschool.com").first()
        if finance_staff:
            profiles[finance_staff.id] = dict(full_name="Selorm Agbeko", employee_id="EC-HR-0007",
                rank="Finance Officer", department="Finance",
                designation="Bursar", employment_type="Full-time",
                start_date=date(2020, 9, 1),
                highest_qualification="BSc Accounting",
                qualification_details="University of Professional Studies, 2018")
        for staff_id, fields in profiles.items():
            if not db.session.get(StaffProfile, staff_id):
                db.session.add(StaffProfile(staff_id=staff_id, **fields))

        # ---------- programme fee structure ----------
        from finance import ProgrammeFee
        fee_amounts = {"WDD": (350000, 320000), "FSD": (420000, 380000),
                       "CNI": (300000, 280000)}
        for prog in Programme.query.all():
            amounts = fee_amounts.get(prog.code)
            if not amounts:
                continue
            for sem, pesewas in enumerate(amounts, start=1):
                if not ProgrammeFee.query.filter_by(
                        programme_id=prog.id, semester=sem).first():
                    db.session.add(ProgrammeFee(
                        programme_id=prog.id, semester=sem, amount_pesewas=pesewas))

        # ---------- college academic year and semesters ----------
        college_year = AcademicYear.query.filter_by(name="2026/2027").first()
        if not college_year:
            college_year = AcademicYear(name="2026/2027", start_date=date(2026, 9, 1),
                                        end_date=date(2027, 8, 31), is_current=True)
            db.session.add(college_year)
            db.session.flush()
        term1 = AcademicTerm.query.filter_by(academic_year_id=college_year.id,
                                             semester=1).first()
        if not term1:
            term1 = AcademicTerm(academic_year_id=college_year.id, semester=1,
                                 registration_open=True, start_date=date(2026, 9, 1),
                                 end_date=date(2027, 1, 31), exam_start=date(2027, 1, 18),
                                 exam_end=date(2027, 1, 29))
            db.session.add(term1)
        term2 = AcademicTerm.query.filter_by(academic_year_id=college_year.id,
                                             semester=2).first()
        if not term2:
            term2 = AcademicTerm(academic_year_id=college_year.id, semester=2,
                                 registration_open=False, start_date=date(2027, 2, 1),
                                 end_date=date(2027, 8, 31), exam_start=date(2027, 5, 3),
                                 exam_end=date(2027, 5, 14))
            db.session.add(term2)
        db.session.flush()
        # scope legacy unscoped teaching assignments to the current year
        for ta in TeachingAssignment.query.filter(
                TeachingAssignment.academic_year_id.is_(None),
                TeachingAssignment.intake_year.is_(None)).all():
            ta.academic_year_id = college_year.id

        # ---------- school teacher account, profile and class assignment ----------
        if not SchoolTeacherProfile.query.filter_by(staff_id=school_teacher.id).first():
            db.session.add(SchoolTeacherProfile(
                staff_id=school_teacher.id, full_name="Efia Danquah",
                employee_id="SCH-HR-0001", phone="0556677889", rank="Teacher",
                department="Primary", designation="Class Teacher",
                employment_type="Full-time", start_date=date(2022, 1, 10),
                highest_qualification="BEd Primary Education",
                qualification_details="University of Education, Winneba, 2021",
                qualifications="Montessori training (2022)"))
        db.session.flush()

        # ---------- applicants & applications at every stage ----------
        apps = {}

        # 1. fresh submission — nothing reviewed yet
        u = make_user("yaw.boateng@example.com")
        a = make_application("yaw.boateng@example.com", "Yaw Boateng", "0244123456",
                             date(2008, 3, 14), "DAM", "wassce",
                             {"english": "B2", "maths": "C4",
                              "others": ["C5", "C6", "B3"]},
                             "manual_review", "submitted", 2)
        if a:
            apps["yaw"] = a

        # 2. under review — Registry review in progress
        u = make_user("ama.serwaa@example.com")
        a = make_application("ama.serwaa@example.com", "Ama Serwaa", "0551234567",
                             date(2007, 6, 2), "FSD", "wassce",
                             {"english": "A1", "maths": "B3",
                              "others": ["B2", "C4", "C5"]},
                             "meets_requirements", "under_review", 9)
        if a:
            db.session.add(Notice(
                application_id=a.id,
                message="Your application is under Registry review. We will "
                        "contact you if any documents need to be replaced."))
            apps["ama"] = a

        # 3. offered — full pipeline done, waiting for answer
        u = make_user("kwame.appiah@example.com")
        a = make_application("kwame.appiah@example.com", "Kwame Appiah", "0209876543",
                             date(2006, 11, 21), "WDD", "wassce",
                             {"english": "B2", "maths": "C4",
                              "others": ["C5", "C6", "B3"]},
                             "meets_requirements", "offered", 16)
        if a:
            add_review(a, committee, "offered",
                       "Strong portfolio potential. Offer made subject to fee payment.", 3)
            apps["kwame"] = a

        # 4. accepted — becomes a student below
        u = make_user("efua.mensah@example.com")
        a = make_application("efua.mensah@example.com", "Efua Mensah", "0277123456",
                             date(2007, 1, 9), "WDD", "wassce",
                             {"english": "A1", "maths": "B2",
                              "others": ["B2", "C4", "C5"]},
                             "meets_requirements", "accepted", 20)
        if a:
            add_review(a, committee, "offered", "Excellent results and strong portfolio.", 10)
            add_review(a, registry, "accepted_note", "Offer accepted; student registered.", 7)
            apps["efua"] = a

        # 5. declined
        u = make_user("abena.osei@example.com")
        a = make_application("abena.osei@example.com", "Abena Osei", "0244556677",
                             date(2008, 8, 30), "CDF", "wassce",
                             {"english": "C5", "maths": "D7",
                              "others": ["D7", "C6", "C5"]},
                             "does_not_appear_to_meet", "declined", 25)
        if a:
            add_review(a, committee, "declined",
                       "Below cohort standard for this intake; encouraged to reapply.", 15)
            apps["abena"] = a

        # 6. mature route — flagged for careful review
        u = make_user("kofi.asante@example.com")
        a = make_application("kofi.asante@example.com", "Kofi Asante", "0558990011",
                             date(2000, 5, 17), "CNI", "wassce",
                             {"english": "C4", "maths": "D7",
                              "others": ["C6", "D7", "C5"]},
                             "mature_route", "under_review", 6)
        if a:
            apps["kofi"] = a

        # ---------- school enquiries & contact messages ----------
        if not SchoolEnquiry.query.first():
            db.session.add_all([
                SchoolEnquiry(
                    reference="SCH-DEMO01", child_name="Adwoa Frimpong",
                    child_dob=date(2019, 4, 11), brief_background="Loves drawing and football.",
                    parent_title="Mrs", parent_first_name="Efua", parent_last_name="Frimpong",
                    parent_occupation="Nurse", contact_address="East Legon, Accra",
                    mobile="0244001122", email="efua.frimpong@example.com",
                    interests=["Music", "Coding"], status="new"),
                SchoolEnquiry(
                    reference="SCH-DEMO02", child_name="Kojo Mensah",
                    child_dob=date(2017, 9, 3), brief_background="",
                    parent_title="Mr", parent_first_name="Kwame", parent_last_name="Mensah",
                    parent_occupation="Teacher", contact_address="Cantonments, Accra",
                    mobile="0205554433", email="kwame.mensah@example.com",
                    interests=["Homework Club"], status="contacted"),
                SchoolEnquiry(
                    reference="SCH-DEMO03", child_name="Abena Oduro",
                    child_dob=date(2015, 12, 25), brief_background="Transfers from another school.",
                    parent_title="Mrs", parent_first_name="Akosua", parent_last_name="Oduro",
                    parent_occupation="Accountant", contact_address="Lakeside Estates, Accra",
                    mobile="0277665544", email="akosua.oduro@example.com",
                    interests=["Art", "Beading"], status="enrolled"),
            ])
        if not ContactMessage.query.first():
            db.session.add_all([
                ContactMessage(name="Nana Yaw Darko", email="yaw.darko@example.com",
                               phone="0244889900",
                               message="Hello, I'd like to know the current fee schedule for the "
                                       "Full-Stack Software Development programme."),
                ContactMessage(name="Dr. Ama Owusu", email="ama.owusu@hospital.gh",
                               phone=None,
                               message="We are exploring a partnership for student attachments. "
                                       "Who should I speak to?"),
                ContactMessage(name="Selorm Agbeko", email="selorm.agbeko@example.com",
                               phone="0551122334",
                               message="Do you offer evening classes or only weekday daytime?"),
            ])

        # ---------- school pupils, parent portal account and sample records ----------
        school_year = SchoolAcademicYear.query.filter_by(name="2026/2027").first()
        if not school_year:
            school_year = SchoolAcademicYear(
                name="2026/2027", start_date=date(2026, 9, 7),
                end_date=date(2027, 7, 30), status="current")
            db.session.add(school_year)
            db.session.flush()
        school_class = SchoolClass.query.filter_by(name="Primary 4 A").first()
        if not school_class:
            school_class = SchoolClass(name="Primary 4 A", level="Primary",
                                       academic_year="2026/2027", active=True)
            db.session.add(school_class)
            db.session.flush()
        if not SchoolPupil.query.filter_by(admission_number="SCH-2026-0001").first():
            db.session.add(SchoolPupil(
                admission_number="SCH-2026-0001", first_name="Adwoa", last_name="Frimpong",
                date_of_birth=date(2019, 4, 11), gender="Female", class_id=school_class.id,
                guardian_name="Efua Frimpong", guardian_email="efua.frimpong@example.com",
                guardian_phone="0244001122", address="East Legon, Accra", status="active"))
        pupil = SchoolPupil.query.filter_by(admission_number="SCH-2026-0001").first()
        parent = SchoolParent.query.filter_by(email="efua.frimpong@example.com").first()
        if pupil and not parent:
            parent = SchoolParent(
                name="Efua Frimpong", email="efua.frimpong@example.com",
                password_hash=generate_password_hash("Parent2026!"),
                verified=True)
            db.session.add(parent)
            db.session.flush()
            db.session.add(ParentPupil(parent_id=parent.id, pupil_id=pupil.id))
        if pupil:
            invoice = SchoolInvoice.query.filter_by(pupil_id=pupil.id,
                                                    description="Term 1 school fees").first()
            if not invoice:
                invoice = SchoolInvoice(
                    pupil_id=pupil.id, description="Term 1 school fees",
                    academic_year="2026/2027", term="Term 1",
                    amount_pesewas=150000, due_date=date(2026, 10, 31))
                db.session.add(invoice)
                db.session.flush()
            if not SchoolPayment.query.filter_by(invoice_id=invoice.id).first():
                db.session.add(SchoolPayment(
                    invoice_id=invoice.id, amount_pesewas=75000,
                    receipt_number="SCH-RCPT-0001", recorded_by=registry.id))
            if not SchoolAnnouncement.query.filter_by(title="Welcome to the new school year").first():
                db.session.add(SchoolAnnouncement(
                    title="Welcome to the new school year",
                    body="School reopens on Monday, 7 September. Parents are welcome to the orientation briefing on Friday afternoon.",
                    audience="parents", published=True, created_by=registry.id))
            if not SchoolTimetable.query.filter_by(class_id=school_class.id).first():
                db.session.add_all([
                    SchoolTimetable(class_id=school_class.id, weekday=1,
                                    start_time="08:00", end_time="08:45",
                                    subject="Mathematics", teacher="Registry Office",
                                    room="P4-A"),
                    SchoolTimetable(class_id=school_class.id, weekday=3,
                                    start_time="10:00", end_time="10:45",
                                    subject="Creative Arts", teacher="Registry Office",
                                    room="P4-A"),
                ])
            if not SchoolAssessment.query.filter_by(class_id=school_class.id).first():
                assessment = SchoolAssessment(
                    title="Term 1 Mathematics", subject="Mathematics",
                    class_id=school_class.id, term="Term 1",
                    academic_year="2026/2027", max_score=100, created_by=registry.id)
                db.session.add(assessment)
                db.session.flush()
                db.session.add(SchoolMark(assessment_id=assessment.id, pupil_id=pupil.id,
                                          score=82, comment="Strong effort"))

        # school teacher: class assignment, lesson plan and a published assignment
        if school_class and not SchoolTeacherAssignment.query.filter_by(
                class_id=school_class.id, staff_id=school_teacher.id).first():
            db.session.add(SchoolTeacherAssignment(
                class_id=school_class.id, staff_id=school_teacher.id,
                subject="Mathematics", academic_year="2026/2027"))
        if school_class and pupil and not SchoolLessonPlan.query.filter_by(
                staff_id=school_teacher.id, class_id=school_class.id,
                subject="Mathematics", week_start=date(2026, 9, 7)).first():
            db.session.add(SchoolLessonPlan(
                staff_id=school_teacher.id, class_id=school_class.id,
                subject="Mathematics", week_start=date(2026, 9, 7),
                objectives="Pupils can add and subtract numbers up to 1000.",
                lesson_content="Place-value revision, worked examples, paired practice.",
                resources="Place-value charts, number cards",
                homework="Workbook pages 12-14"))
        if school_class and pupil and not SchoolAssignment.query.filter_by(
                class_id=school_class.id, title="Fractions in daily life").first():
            db.session.add(SchoolAssignment(
                title="Fractions in daily life", instructions="List three items at home "
                "that can be shared equally and write the fraction for each share.",
                class_id=school_class.id, subject="Mathematics",
                due_at=datetime(2026, 9, 18, 15, 0), created_by=school_teacher.id,
                published=True))

        # ---------- accepted applicant -> student with enrolments ----------
        student = Student.query.filter_by(full_name="Efua Mensah").first()
        if a := apps.get("efua"):
            if not StudentAccount.query.filter_by(application_id=a.id).first():
                prog = Programme.query.filter_by(code="WDD").first()
                student = Student(index_number=f"EC{INTAKE % 100:02d}0001",
                                  full_name=a.full_name, programme_id=prog.id,
                                  intake_year=INTAKE)
                db.session.add(student)
                db.session.flush()
                student.index_number = f"EC{INTAKE % 100:02d}{student.id:04d}"
                db.session.add(StudentAccount(
                    student_id=student.id, application_id=a.id,
                    email=a.email,
                    password_hash=generate_password_hash(STUDENT_PW)))
                # semester-1 enrolments and sample results
                sem1 = [m for m in Module.query.all()
                        if m.semester == 1 and
                        ProgrammeModule.query.filter_by(
                            programme_id=prog.id, module_id=m.id).first()]
                marks = [72, 65, 81, 58, 77, 69]
                for i, m in enumerate(sem1[:6]):
                    mark = marks[i] if i < 5 else None
                    db.session.add(Enrolment(
                        student_id=student.id, module_id=m.id, term_id=term1.id,
                        mark=mark, grade=None,
                        approved_at=days_ago(1) if mark else None))
                # fees: semester 1 charge + partial payment (term-linked)
                db.session.add(FeeEntry(
                    student_id=student.id, semester=1, kind="charge",
                    pesewas=350000, note="Semester 1 tuition",
                    academic_year_id=college_year.id, term_id=term1.id,
                    recorded_by=registry.email))
                db.session.add(FeeEntry(
                    student_id=student.id, semester=1, kind="payment",
                    pesewas=200000, note="Semester 1 fees — bank deposit",
                    payment_channel="Bank deposit", receipt_number="PAY-2026-0142",
                    academic_year_id=college_year.id, term_id=term1.id,
                    recorded_by=registry.email))
        db.session.flush()

        # pending workflow items for the demo student — also covers databases
        # seeded before academic terms existed
        student = Student.query.filter_by(full_name="Efua Mensah").first()
        if student and term1 and term2:
            prog = db.session.get(Programme, student.programme_id)
            # link legacy semester-1 enrolments to the semester-1 term
            for e in Enrolment.query.filter_by(student_id=student.id,
                                               term_id=None).all():
                e.term_id = term1.id
            # pending semester-2 registration requests for Registry review
            sem2_ids = sorted(m.id for m in Module.query.all()
                              if m.semester == 2 and ProgrammeModule.query.filter_by(
                                  programme_id=prog.id, module_id=m.id).first())
            for mid in sem2_ids[:2]:
                if not CourseRegistration.query.filter_by(
                        student_id=student.id, module_id=mid,
                        term_id=term2.id).first():
                    db.session.add(CourseRegistration(
                        student_id=student.id, module_id=mid, term_id=term2.id))
            if not TranscriptRequest.query.filter_by(student_id=student.id).first():
                db.session.add(TranscriptRequest(
                    student_id=student.id, status="pending",
                    note="Needed for a professional attachment application"))
            if not StudentSupportRequest.query.filter_by(student_id=student.id).first():
                db.session.add(StudentSupportRequest(
                    student_id=student.id, category="Fees",
                    subject="Payment plan for Semester 2",
                    message="I would like to discuss a instalment plan before "
                            "Semester 2 registration opens."))
            wdd104 = Module.query.filter_by(code="WDD 104").first()
            if wdd104 and not ResitRequest.query.filter_by(
                    student_id=student.id, module_id=wdd104.id).first():
                db.session.add(ResitRequest(
                    student_id=student.id, module_id=wdd104.id, term_id=term1.id,
                    reason="Would like to improve my JavaScript mark before results release."))
        db.session.flush()

        # link the demo student's legacy fee entries to the semester-1 term
        student = Student.query.filter_by(full_name="Efua Mensah").first()
        if student and term1:
            for e in FeeEntry.query.filter_by(student_id=student.id,
                                              term_id=None).all():
                if e.semester == 1:
                    e.term_id, e.academic_year_id = term1.id, college_year.id

        # backfill receipt details on legacy payment notes like "Receipt PAY-..."
        for e in FeeEntry.query.filter(FeeEntry.kind == "payment",
                                       FeeEntry.receipt_number.is_(None)).all():
            if e.note.startswith("Receipt "):
                e.receipt_number = e.note[len("Receipt "):][:80]
                e.payment_channel = e.payment_channel or "Bank deposit"

        # give grades to marked enrolments via grading scale
        if student:
            for e in Enrolment.query.filter_by(student_id=student.id).all():
                if e.mark is not None and not e.grade:
                    e.grade = letter_grade(e.mark)[0]

        # ---------- teaching assignments & a college-wide post ----------
        wdd_mods = [m for m in Module.query.all()
                    if ProgrammeModule.query.filter_by(
                        programme_id=Programme.query.filter_by(code="WDD").first().id,
                        module_id=m.id).first()][:4]
        for m in wdd_mods:
            if not TeachingAssignment.query.filter_by(staff_id=lecturer.id, module_id=m.id).first():
                current_academic_year = AcademicYear.query.filter_by(is_current=True).first()
                db.session.add(TeachingAssignment(staff_id=lecturer.id, module_id=m.id,
                    academic_year_id=current_academic_year.id if current_academic_year else None,
                    intake_year=None))
        # ---------- sample quiz on WDD 101 ----------
        wdd101 = Module.query.filter_by(code="WDD 101").first()
        if wdd101 and not Quiz.query.filter_by(module_id=wdd101.id).first():
            quiz = Quiz(module_id=wdd101.id, title="Week 3 Check: HTML & CSS",
                        opens_at=days_ago(1), closes_at=days_ago(-7))
            db.session.add(quiz)
            db.session.flush()
            db.session.add_all([
                QuizQuestion(quiz_id=quiz.id,
                             text="Which element defines the largest heading?",
                             options=["<h6>", "<h1>", "<head>", "<header>"], correct=1),
                QuizQuestion(quiz_id=quiz.id,
                             text="Which HTML attribute specifies an image source?",
                             options=["src", "href", "link", "img"], correct=0),
                QuizQuestion(quiz_id=quiz.id,
                             text="What does CSS stand for?",
                             options=["Computer Styled Sections", "Cascading Style Sheets",
                                      "Creative Style System", "Coded Style Sheets"], correct=1),
            ])

        # ---------- published teaching timetable slots ----------
        if wdd101:
            for day, start, end in ((0, "09:00", "10:30"), (2, "11:00", "12:30")):
                if not ScheduleSlot.query.filter_by(
                        module_id=wdd101.id, day_of_week=day, semester=1,
                        intake_year=INTAKE).first():
                    db.session.add(ScheduleSlot(
                        module_id=wdd101.id, day_of_week=day, start_time=start,
                        end_time=end, venue="Lab 2", semester=1,
                        intake_year=INTAKE, created_by=lecturer.email))

        if not Post.query.filter_by(module_id=None).first():
            db.session.add(Post(
                module_id=None, kind="announcement",
                title="Welcome to the September intake",
                body="Welcome, new students! Orientation runs in the first week of "
                     "September. Check your student portal for module materials and "
                     "fee invoices. The Library and IT lab are open Monday to Friday, "
                     "8am to 5pm.",
                due_at=None))

        # ============================================================
        # Volume dataset — a realistic in-use college
        # ============================================================
        if Student.query.count() < 10:
            import random
            rng = random.Random(2026)

            # ---- fee structure for the remaining programmes ----
            extra_fees = {"CMR": (250000, 230000), "DAM": (380000, 350000),
                          "CDF": (360000, 330000)}
            for prog in Programme.query.all():
                amounts = extra_fees.get(prog.code)
                if not amounts:
                    continue
                for sem, pesewas in enumerate(amounts, start=1):
                    if not ProgrammeFee.query.filter_by(
                            programme_id=prog.id, semester=sem).first():
                        db.session.add(ProgrammeFee(
                            programme_id=prog.id, semester=sem,
                            amount_pesewas=pesewas))
            db.session.flush()

            # ---- more lecturers with HR profiles and course assignments ----
            lecturers_extra = [
                ("lecturer.cni@theemeryschool.com", "Kwabena Osei",
                 "EC-HR-0011", "Lecturer", "Networking & IT Support",
                 "BSc Computer Science", "KNUST, 2019", "CNI"),
                ("lecturer.fsd@theemeryschool.com", "Dr. Efua Nyarko",
                 "EC-HR-0012", "Senior Lecturer", "Software Development",
                 "PhD Software Engineering", "University of Ghana, 2018", "FSD"),
                ("lecturer.cmr@theemeryschool.com", "Yaw Frimpong",
                 "EC-HR-0013", "Lecturer", "Computer & Mobile Repair",
                 "HND Electrical/Electronic Engineering", "ATU, 2020", "CMR"),
            ]
            prog_by_code = {p.code: p for p in Programme.query.all()}
            for email, fullname, emp_id, rank, dept, qual, qual_details, pcode in lecturers_extra:
                s = staff(email, "lecturer", "Lecturer2026!")
                if not db.session.get(StaffProfile, s.id):
                    db.session.add(StaffProfile(
                        staff_id=s.id, full_name=fullname, employee_id=emp_id,
                        rank=rank, department=dept, designation=f"Lecturer, {dept}",
                        employment_type="Full-time", start_date=date(2021, 9, 1),
                        highest_qualification=qual, qualification_details=qual_details))
                prog = prog_by_code.get(pcode)
                if prog:
                    sem1 = [m for m in Module.query.all() if m.semester == 1
                            and ProgrammeModule.query.filter_by(
                                programme_id=prog.id, module_id=m.id).first()]
                    for m in sem1[:3]:
                        if not TeachingAssignment.query.filter_by(
                                staff_id=s.id, module_id=m.id).first():
                            db.session.add(TeachingAssignment(
                                staff_id=s.id, module_id=m.id,
                                academic_year_id=college_year.id))
            db.session.flush()

            # ---- students across programmes, intakes and statuses ----
            first_names = ["Ama", "Kofi", "Abena", "Yaw", "Akosua", "Kwame", "Adjoa",
                           "Kojo", "Efua", "Kwadwo", "Akua", "Fiifi", "Esi", "Nana",
                           "Abdul", "Zainab", "Nii", "Mansa", "Selorm", "Eyram"]
            last_names = ["Mensah", "Owusu", "Boateng", "Osei", "Frimpong", "Agyei",
                          "Asante", "Darko", "Appiah", "Ofori", "Sarpong", "Tetteh",
                          "Quaye", "Ansah", "Lartey", "Gyamfi", "Baffoe", "Dzidzenyo"]
            prog_codes = ["WDD", "FSD", "CNI", "WDD", "FSD", "CNI",
                          "CMR", "DAM", "CDF", "WDD", "FSD", "CNI"]
            statuses = (["active"] * 31 + ["suspended", "suspended",
                                           "graduated", "graduated", "deferred"])
            created_students = []
            used_names = set()
            for i in range(36):
                status = statuses[i]
                intake = 2025 if status in ("suspended", "graduated") else 2026
                while True:
                    fn, ln = rng.choice(first_names), rng.choice(last_names)
                    if (fn, ln) not in used_names:
                        used_names.add((fn, ln))
                        break
                full_name = f"{fn} {ln}"
                if Student.query.filter_by(full_name=full_name).first():
                    continue
                prog = prog_by_code[prog_codes[i % len(prog_codes)]]
                student = Student(index_number=f"EC{intake % 100:02d}9{i + 1:03d}",
                                  full_name=full_name, programme_id=prog.id,
                                  intake_year=intake, status=status)
                db.session.add(student)
                db.session.flush()
                slug = f"{fn.lower()}.{ln.lower()}{i + 1}@example.com"
                app_row = Application(
                    reference=f"EC{intake}-VOL{i + 1:02d}",
                    full_name=full_name, email=slug,
                    phone=f"02{rng.randint(30000000, 59999999)}",
                    date_of_birth=date(2007 + (i % 3), (i % 12) + 1, (i % 27) + 1),
                    programme_code=prog.code, intake_year=intake,
                    qualification="wassce",
                    results=modern_results({"english": "C4", "maths": "C5",
                                            "others": ["C6", "C5", "D7"]}),
                    eligibility="meets_requirements", status="accepted",
                    consented_at=days_ago(400))
                db.session.add(app_row)
                db.session.flush()
                db.session.add(StudentAccount(
                    student_id=student.id, application_id=app_row.id, email=slug,
                    password_hash=generate_password_hash(STUDENT_PW)))
                created_students.append((student, prog, status))
            db.session.flush()

            # ---- enrolments, marks and grades ----
            def enrol(student, prog, term, marked_pct=0.75):
                mods = [m for m in Module.query.all() if m.semester == term.semester
                        and ProgrammeModule.query.filter_by(
                            programme_id=prog.id, module_id=m.id).first()]
                rng.shuffle(mods)
                for j, m in enumerate(mods[:6]):
                    if Enrolment.query.filter_by(
                            student_id=student.id, module_id=m.id).first():
                        continue
                    has_mark = rng.random() < marked_pct
                    mark = rng.randint(35, 98) if has_mark else None
                    grade = letter_grade(mark)[0] if mark is not None else None
                    approved = (days_ago(rng.randint(1, 20))
                                if mark is not None and rng.random() < 0.8 else None)
                    db.session.add(Enrolment(
                        student_id=student.id, module_id=m.id, term_id=term.id,
                        mark=mark, grade=grade, approved_at=approved))
            for student, prog, status in created_students:
                if status in ("active", "deferred", "suspended"):
                    enrol(student, prog, term1)
                elif status == "graduated":
                    # completed students: all semester-1 and 2 modules approved
                    enrol(student, prog, term1, marked_pct=1.0)
                    enrol(student, prog, term2, marked_pct=1.0)
            db.session.flush()

            # ---- fees: charges, partial/full/overdue payments ----
            channels = ["Bank deposit", "GCB Bank", "MTN Mobile Money",
                        "Vodafone Cash", "Zenith Bank"]
            receipt_seq = 2000
            def fee_for(prog, sem):
                pf = ProgrammeFee.query.filter_by(
                    programme_id=prog.id, semester=sem).first()
                return pf.amount_pesewas if pf else 300000
            for student, prog, status in created_students:
                if status in ("withdrawn", "graduated"):
                    continue
                charge = fee_for(prog, 1)
                db.session.add(FeeEntry(
                    student_id=student.id, semester=1, kind="charge",
                    pesewas=charge, note="Semester 1 tuition",
                    academic_year_id=college_year.id, term_id=term1.id,
                    recorded_by=finance_staff.email))
                roll = rng.random()
                if status in ("active", "deferred") and roll < 0.75:
                    if roll < 0.25:      # partial payment
                        paid = int(charge * rng.uniform(0.3, 0.8))
                    elif roll < 0.6:     # full payment
                        paid = charge
                    else:                # overpayment -> credit
                        paid = int(charge * rng.uniform(1.05, 1.2))
                    receipt_seq += 1
                    db.session.add(FeeEntry(
                        student_id=student.id, semester=1, kind="payment",
                        pesewas=paid, note="Semester 1 fees",
                        payment_channel=rng.choice(channels),
                        receipt_number=f"PAY-2026-{receipt_seq:04d}",
                        academic_year_id=college_year.id, term_id=term1.id,
                        recorded_by=finance_staff.email,
                        created_at=days_ago(rng.randint(5, 60))))
            db.session.flush()

            # ---- pending registrations, resits, transcripts, support ----
            active_students = [s for s, p, st in created_students if st == "active"]
            sem2_modules = {}
            for prog in prog_by_code.values():
                sem2_modules[prog.id] = sorted(
                    m.id for m in Module.query.all() if m.semester == 2
                    and ProgrammeModule.query.filter_by(
                        programme_id=prog.id, module_id=m.id).first())
            for student, prog, status in created_students:
                if status != "active":
                    continue
                for mid in sem2_modules.get(prog.id, [])[:2]:
                    if not CourseRegistration.query.filter_by(
                            student_id=student.id, module_id=mid,
                            term_id=term2.id).first():
                        db.session.add(CourseRegistration(
                            student_id=student.id, module_id=mid,
                            term_id=term2.id))
            # resit requests for students with an approved F
            failed = (db.session.query(Enrolment)
                      .filter(Enrolment.grade == "F", Enrolment.student_id.in_(
                          [s.id for s in active_students] or [0])).limit(6).all())
            for e in failed:
                if not ResitRequest.query.filter_by(
                        student_id=e.student_id, module_id=e.module_id,
                        status="pending").first():
                    db.session.add(ResitRequest(
                        student_id=e.student_id, module_id=e.module_id,
                        term_id=e.term_id,
                        reason="Failed first attempt; requesting resit."))
            # transcript + support requests on a handful of students
            for student in active_students[:6]:
                if not TranscriptRequest.query.filter_by(student_id=student.id).first():
                    db.session.add(TranscriptRequest(
                        student_id=student.id, status="pending",
                        note="Required for a scholarship application."))
                if rng.random() < 0.6 and not StudentSupportRequest.query.filter_by(
                        student_id=student.id).first():
                    db.session.add(StudentSupportRequest(
                        student_id=student.id,
                        category=rng.choice(["Fees", "Registration", "Accommodation", "General"]),
                        subject="Question about my account",
                        message="I need help with my student account — please advise."))
            db.session.flush()

            # ---- examination timetable for term 1 ----
            exam_modules = [m for m in Module.query.all()
                            if ProgrammeModule.query.filter_by(
                                programme_id=prog_by_code["WDD"].id,
                                module_id=m.id).first()][:5]
            exam_modules += [m for m in Module.query.all()
                             if ProgrammeModule.query.filter_by(
                                 programme_id=prog_by_code["FSD"].id,
                                 module_id=m.id).first()][:3]
            venues = ["Hall A", "Hall B", "Lab 1", "Lab 2", "Room 204"]
            for i, m in enumerate(exam_modules):
                if not CollegeExam.query.filter_by(term_id=term1.id,
                                                   module_id=m.id).first():
                    db.session.add(CollegeExam(
                        term_id=term1.id, module_id=m.id,
                        exam_date=date(2027, 1, 18) + timedelta(days=i),
                        start_time="09:00", end_time="11:00",
                        venue=venues[i % len(venues)],
                        exam_type="End of semester" if i % 3 else "Mid-semester"))
            # a deferred exam request on the first exam
            first_exam = CollegeExam.query.filter_by(term_id=term1.id).first()
            if first_exam and active_students:
                stu = active_students[0]
                if not DeferredExamRequest.query.filter_by(
                        student_id=stu.id, exam_id=first_exam.id).first():
                    db.session.add(DeferredExamRequest(
                        student_id=stu.id, exam_id=first_exam.id,
                        reason="I was admitted to hospital on the exam day and have a medical report."))
            db.session.flush()

            # ---- LMS content on several courses ----
            content_targets = []
            for pcode in ("WDD", "FSD", "CNI"):
                prog = prog_by_code[pcode]
                mods = [m for m in Module.query.all() if m.semester == 1
                        and ProgrammeModule.query.filter_by(
                            programme_id=prog.id, module_id=m.id).first()]
                content_targets += mods[:3]
            post_kinds = [("material", "Week 1 lecture slides"),
                          ("assignment", "Practical exercise 1"),
                          ("announcement", "Important: lab schedule update")]
            for m in content_targets:
                for kind, title in post_kinds:
                    if not Post.query.filter_by(module_id=m.id, title=title).first():
                        db.session.add(Post(
                            module_id=m.id, kind=kind, title=f"{title} — {m.code}",
                            body="Please review the attached materials and complete the exercise before the next class.",
                            due_at=datetime(2027, 1, 20, 17, 0) if kind == "assignment" else None))
            # two quizzes with attempts
            quiz_modules = [m for m in content_targets[:2]]
            for m in quiz_modules:
                if not Quiz.query.filter_by(module_id=m.id).first():
                    quiz = Quiz(module_id=m.id, title=f"{m.code} — Week 2 quiz",
                                opens_at=days_ago(5), closes_at=days_ago(-5))
                    db.session.add(quiz)
                    db.session.flush()
                    db.session.add_all([
                        QuizQuestion(quiz_id=quiz.id, text=f"Which best describes {m.title[:40]}?",
                                     options=["Correct answer", "Wrong A", "Wrong B", "Wrong C"], correct=0),
                        QuizQuestion(quiz_id=quiz.id, text="What is the main topic of this course?",
                                     options=["Unrelated", m.title[:30], "History", "Sports"], correct=1),
                    ])
                    db.session.flush()
                    for stu in active_students[:4]:
                        if not QuizAttempt.query.filter_by(
                                quiz_id=quiz.id, student_id=stu.id).first():
                            db.session.add(QuizAttempt(
                                quiz_id=quiz.id, student_id=stu.id,
                                answers={"1": 0, "2": 1}, score=2,
                                submitted_at=days_ago(rng.randint(1, 4))))
            # timetable slots across the week for the content courses
            slot_plan = [
                (0, "08:00", "09:30", "Room 101"), (0, "11:00", "12:30", "Lab 1"),
                (1, "09:00", "10:30", "Room 102"), (2, "13:00", "14:30", "Lab 2"),
                (3, "08:00", "09:30", "Room 101"), (4, "10:00", "11:30", "Lab 3"),
                (5, "09:00", "11:00", "Hall B"),
            ]
            for mi, m in enumerate(content_targets[:6]):
                for day, start, end, venue in slot_plan[mi % len(slot_plan):][:2]:
                    if not ScheduleSlot.query.filter_by(
                            module_id=m.id, day_of_week=day, semester=1,
                            start_time=start).first():
                        db.session.add(ScheduleSlot(
                            module_id=m.id, day_of_week=day, start_time=start,
                            end_time=end, venue=venue, semester=1,
                            intake_year=2026, created_by=lecturer.email))
            db.session.flush()

            # ---- more applications at every pipeline stage ----
            extra_apps = [
                ("fiifi.appiah@example.com", "Fiifi Appiah", "0244112233",
                 date(2007, 2, 14), "WDD", "submitted", 1),
                ("adjoa.mensimah@example.com", "Adjoa Mensimah", "0555223344",
                 date(2008, 7, 8), "FSD", "submitted", 3),
                ("nana.kwabena@example.com", "Nana Kwabena", "0206334455",
                 date(2007, 12, 1), "CNI", "under_review", 5),
                ("zainab.mohammed@example.com", "Zainab Mohammed", "0277445566",
                 date(2006, 4, 19), "DAM", "under_review", 7),
                ("selorm.tetteh@example.com", "Selorm Tetteh", "0248556677",
                 date(2007, 9, 27), "CDF", "offered", 12),
                ("mansa.dzidze@example.com", "Mansa Dzidze", "0559667788",
                 date(2008, 1, 5), "CMR", "offered", 14),
                ("eryam.ofori@example.com", "Eyram Ofori", "0204778899",
                 date(2007, 5, 23), "WDD", "declined", 18),
                ("nii.laryea@example.com", "Nii Laryea", "0245889900",
                 date(2000, 10, 11), "FSD", "under_review", 8),
                ("akua.baffoe@example.com", "Akua Baffoe", "0556990011",
                 date(2007, 3, 30), "CNI", "submitted", 2),
                ("kojo.asiamah@example.com", "Kojo Asiamah", "0208001122",
                 date(2006, 8, 16), "DAM", "offered", 11),
            ]
            for email, name, phone, dob, pcode, status, days in extra_apps:
                u = make_user(email)
                a = make_application(email, name, phone, dob, pcode, "wassce",
                                     {"english": "C4", "maths": "C5",
                                      "others": ["C6", "D7", "C5"]},
                                     "manual_review" if "mature" not in email else "mature_route",
                                     status, days)
                if a and status == "offered":
                    add_review(a, committee, "offered",
                               "Conditional offer subject to fee payment.", days - 2)
                if a and status == "declined":
                    add_review(a, committee, "declined",
                               "Below cohort standard; encouraged to reapply next intake.", days - 5)

            # ---- school side volume: classes, pupils, fees, marks ----
            extra_classes = [("Junior 1 A", "JHS"), ("Junior 1 B", "JHS")]
            class_map = {}
            for cname, level in extra_classes:
                cls = SchoolClass.query.filter_by(name=cname).first()
                if not cls:
                    cls = SchoolClass(name=cname, level=level,
                                      academic_year="2026/2027", active=True)
                    db.session.add(cls)
                    db.session.flush()
                class_map[cname] = cls
            db.session.flush()
            pupil_names = [("Kwame", "Osei"), ("Abena", "Frimpong"), ("Yaw", "Boateng"),
                           ("Akosua", "Agyei"), ("Kojo", "Asante"), ("Efua", "Owusu"),
                           ("Kofi", "Appiah"), ("Adjoa", "Ofori"), ("Nana", "Darko"),
                           ("Esi", "Tetteh"), ("Fiifi", "Quaye"), ("Zainab", "Sarpong"),
                           ("Nii", "Gyamfi"), ("Mansa", "Lartey"), ("Selorm", "Ansah")]
            all_classes = [school_class] + list(class_map.values())
            for i, (fn, ln) in enumerate(pupil_names):
                adm = f"SCH-2026-{i + 2:04d}"
                if SchoolPupil.query.filter_by(admission_number=adm).first():
                    continue
                cls = all_classes[i % len(all_classes)]
                pu = SchoolPupil(
                    admission_number=adm, first_name=fn, last_name=ln,
                    date_of_birth=date(2014 + (i % 4), (i % 12) + 1, (i % 27) + 1),
                    gender="Female" if i % 2 else "Male", class_id=cls.id,
                    guardian_name=f"{fn} {ln} (Guardian)",
                    guardian_email=f"guardian{i + 2}@example.com",
                    guardian_phone=f"02{rng.randint(30000000, 59999999)}",
                    address="Accra", status="active")
                db.session.add(pu)
                db.session.flush()
                inv = SchoolInvoice(
                    pupil_id=pu.id, description="Term 1 school fees",
                    academic_year="2026/2027", term="Term 1",
                    amount_pesewas=150000, due_date=date(2026, 10, 31))
                db.session.add(inv)
                db.session.flush()
                if rng.random() < 0.7:
                    db.session.add(SchoolPayment(
                        invoice_id=inv.id,
                        amount_pesewas=inv.amount_pesewas if rng.random() < 0.6
                        else int(inv.amount_pesewas * 0.5),
                        receipt_number=f"SCH-RCPT-{i + 2:04d}",
                        recorded_by=registry.id))
            db.session.flush()
            # marks for the new JHS classes
            for cls in class_map.values():
                if not SchoolAssessment.query.filter_by(class_id=cls.id).first():
                    for subject in ("Mathematics", "English Language", "Integrated Science"):
                        asm = SchoolAssessment(
                            title=f"Term 1 {subject}", subject=subject,
                            class_id=cls.id, term="Term 1",
                            academic_year="2026/2027", max_score=100,
                            created_by=school_registry.id)
                        db.session.add(asm)
                        db.session.flush()
                        for pu in SchoolPupil.query.filter_by(class_id=cls.id).limit(6):
                            db.session.add(SchoolMark(
                                assessment_id=asm.id, pupil_id=pu.id,
                                score=rng.randint(45, 98),
                                comment="" if rng.random() < 0.7 else "Steady improvement"))
            if not SchoolAnnouncement.query.filter_by(
                    title="Inter-house sports competition").first():
                db.session.add(SchoolAnnouncement(
                    title="Inter-house sports competition",
                    body="The inter-house sports day is scheduled for Friday 12 December. House captains should submit team lists to the school office by Wednesday.",
                    audience="parents", published=True, created_by=school_registry.id))
            db.session.flush()

        # ---------- admissions intake windows ----------
        from admissions_models import AdmissionWindow
        if not AdmissionWindow.query.first():
            fsd = Programme.query.filter_by(code="FSD").first()
            db.session.add_all([
                AdmissionWindow(
                    intake_year=INTAKE, programme_id=None,
                    opens_at=datetime(2026, 9, 1), closes_at=datetime(2027, 2, 28, 23, 59),
                    note="Main intake — all programmes", created_by=admin.email),
                AdmissionWindow(
                    intake_year=2028, programme_id=fsd.id if fsd else None,
                    opens_at=datetime(2027, 3, 1), closes_at=datetime(2027, 4, 30, 23, 59),
                    note="FSD mid-year intake", created_by=admin.email),
                AdmissionWindow(
                    intake_year=2026, programme_id=None,
                    opens_at=datetime(2026, 1, 5), closes_at=datetime(2026, 3, 31, 23, 59),
                    note="Previous intake (closed)", created_by=admin.email),
            ])

        db.session.commit()

        # report
        print("Curriculum programmes:", Programme.query.count())
        print("Applications:", Application.query.count())
        print("Applicant accounts:", ApplicantUser.query.count())
        print("Students:", Student.query.count())
        print("Staff:", Staff.query.count())
        print("Staff profiles:", StaffProfile.query.count())
        print("School enquiries:", SchoolEnquiry.query.count())
        print("Contact messages:", ContactMessage.query.count())
        s = Student.query.first()
        if s:
            print("Student login: index_number=%s email=efua.mensah@example.com pw=%s"
                  % (s.index_number, STUDENT_PW))
        print("Done.")


if __name__ == "__main__":
    main()
