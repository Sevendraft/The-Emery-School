"""Year 1 programmes, modules and competencies from the Master Curriculum, section 7."""
from models import db, Programme, Module, ProgrammeModule, Competency
from programmes import PROGRAMMES

SHARED = [("ECC 101", "Professional Communication, Ethics and Workplace Safety", 8),
          ("ECC 201", "Career Launch: Portfolio, Interviews and Freelancing", 6)]
MODULES = {
    "CNI": [("101", "Computer Systems, Operating Systems and IT Support Practice", 14),
            ("102", "Networking Fundamentals and TCP/IP", 14),
            ("103", "Structured Cabling and Physical Infrastructure", 12),
            ("104", "Server Fundamentals and Virtualisation", 12),
            ("201", "Switching, Routing and Wireless Networks", 10),
            ("202", "Network Services and Directory Administration", 10),
            ("203", "Network Security, Monitoring and Troubleshooting", 10),
            ("204", "Capstone Project: Network Deployment", 6),
            ("205", "Industrial Attachment: IT and Network Support", 18)],
    "WDD": [("101", "Web Foundations and Semantic HTML5", 12),
            ("102", "CSS, Responsive Layout and Interface Design", 14),
            ("103", "Digital Graphics, Branding and Content for the Web", 12),
            ("104", "JavaScript for the Browser", 14),
            ("201", "Content Management and E-commerce Websites", 10),
            ("202", "Backend Basics, APIs and Database-Driven Websites", 10),
            ("203", "Web Security, Search Optimisation, Performance and Deployment", 10),
            ("204", "Capstone Project: Client Website", 6),
            ("205", "Industrial Attachment: Web Practice and Portfolio", 18)],
    "FSD": [("101", "Programming Fundamentals with Python", 14),
            ("102", "Web Foundations: HTML, CSS and JavaScript", 14),
            ("103", "Git, Command Line, Data Structures and Problem Solving", 12),
            ("104", "Relational Databases and SQL", 12),
            ("201", "Backend Development and REST APIs", 10),
            ("202", "Frontend Frameworks and Application Integration", 10),
            ("203", "Testing, Security, Deployment and Agile Teamwork", 10),
            ("204", "Capstone Project: Full-Stack Application", 6),
            ("205", "Industrial Attachment: Software Development Practice", 18)],
    # Curriculum for these programmes is still being finalised; they enrol in
    # the shared ECC modules until their own modules are added.
    "CMR": [], "DAM": [], "CDF": [],
}
COMPETENCIES = {
    "CNI": ["Install and configure Windows and Linux desktops and servers, including user accounts, file sharing and remote access.",
            "Plan an IPv4 addressing scheme with subnetting and configure wired and wireless networks using managed switches, routers and access points.",
            "Install, terminate, test and label structured copper cabling safely and to standard.",
            "Set up core network services (DHCP, DNS, directory, file and print) in a virtualised environment.",
            "Diagnose connectivity and infrastructure faults with a systematic method and resolve tickets within a service-desk workflow.",
            "Apply baseline security to a small network: firewall rules, patching, access control and tested backups.",
            "Produce network diagrams, asset records and incident reports that another technician can use."],
    "WDD": ["Build standards-based, semantic and responsive web pages with HTML5 and CSS.",
            "Add interactivity with JavaScript, including forms, validation and calls to web APIs.",
            "Design clear interfaces and prepare brand graphics and content, applying usability and accessibility principles.",
            "Build and customise content-managed and e-commerce websites, including a test payment-gateway integration.",
            "Connect a website to a database-driven backend or API at an introductory level.",
            "Deploy a site with a domain, HTTPS and backups, and secure, optimise and maintain it.",
            "Scope a small web project, quote for it, communicate with the client and deliver it on time."],
    "FSD": ["Write, test and debug Python programs using functions, collections, file handling, exception handling and basic classes.",
            "Apply core data structures and write readable, well-organised code.",
            "Build responsive front ends with HTML, CSS, JavaScript and a modern component framework.",
            "Design a relational database and write SQL to create, query and change data.",
            "Build and secure a REST API with a Python web framework, including validation and authentication.",
            "Join front end, API and database into a working application backed by automated tests.",
            "Use Git branches and pull requests in a team, and deploy an application to a cloud platform."],
    "CMR": [], "DAM": [], "CDF": [],
}

def module_type(code):
    if code.startswith("ECC"):
        return "professional"
    return {"204": "capstone", "205": "attachment"}.get(code[-3:], "specialist")

def seed():
    """Safe to run more than once."""
    from models import Department
    cit = Department.query.filter_by(code="CIT").first()
    if not cit:
        cit = Department(code="CIT", name="Computing & Information Technology")
        db.session.add(cit)
    db.session.flush()
    if ProgrammeModule.query.first():
        # Curriculum already linked — just make sure departments are assigned.
        for programme in Programme.query.filter(Programme.department_id.is_(None)).all():
            programme.department_id = cit.id
        db.session.commit()
        return
    shared = []
    for c, t, n in SHARED:
        module = Module.query.filter_by(code=c).first()
        if not module:
            module = Module(code=c, title=t, credits=n, semester=int(c[4]),
                            module_type="professional", has_practical=False)
            db.session.add(module)
        shared.append(module)
    db.session.flush()
    for code, rows in MODULES.items():
        name = next((p[1] for p in PROGRAMMES if p[0] == code), code)
        programme = Programme.query.filter_by(code=code).first()
        if not programme:
            programme = Programme(code=code, name=name, department_id=cit.id)
            db.session.add(programme)
        db.session.flush()
        own = []
        for num, title, credits in rows:
            module_code = f"{code} {num}"
            module = Module.query.filter_by(code=module_code).first()
            if not module:
                module = Module(code=module_code, title=title, credits=credits,
                                semester=int(num[0]), module_type=module_type(module_code),
                                has_practical=module_type(module_code) == "specialist")
                db.session.add(module)
            own.append(module)
        db.session.flush()
        existing_links = {(pm.programme_id, pm.module_id) for pm in ProgrammeModule.query.all()}
        db.session.add_all(ProgrammeModule(programme_id=programme.id, module_id=m.id)
                           for m in shared + own
                           if (programme.id, m.id) not in existing_links)
        db.session.add_all(Competency(programme_id=programme.id, description=d)
                           for d in COMPETENCIES.get(code, []))
    db.session.commit()
