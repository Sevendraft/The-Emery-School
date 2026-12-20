"""Public programme information, Master Curriculum sections 3, 5.1 and 13.2."""
PROGRAMMES = [  # code, name, entry-level roles, phase (year of first intake)
    ("WDD", "Web Design and Development", ["Junior web developer or designer",
     "WordPress and e-commerce site builder", "Website administrator", "Freelance web developer"], 1),
    ("FSD", "Full-Stack Software Development", ["Junior full-stack developer",
     "Python or backend developer trainee", "Frontend developer trainee", "Software tester trainee"], 1),
    ("CNI", "Computer Networking and IT Support", ["IT support technician", "Help-desk technician",
     "Junior network technician", "Network cabling technician"], 1),
    ("CMR", "Computer and Mobile Device Repair", ["Computer and laptop repair technician",
     "Mobile phone repair technician", "Hardware support assistant", "IT workshop assistant"], 2),
    ("DAM", "Data Analysis and Machine Learning", ["Junior data analyst",
     "Business intelligence and reporting analyst", "Analytics or M&E data assistant",
     "Junior machine-learning practitioner (trainee)"], 2),
    ("CDF", "Cybersecurity and Digital Forensics", ["SOC analyst (Tier 1) trainee",
     "Junior cybersecurity analyst", "IT security support technician",
     "Junior digital forensics assistant"], 3),
]
STANDARD = ("GCSE or equivalent: passes (grade 4 or above on the 9–1 scale) in "
            "English Language and Mathematics, and in at least three other subjects.")
ENHANCED = ("GCSE or equivalent: grade 5 or above in English Language and Mathematics, "
            "and passes in at least three other subjects.")

def entry_requirement(code):
    text = ENHANCED if code in {"FSD", "CDF", "DAM"} else STANDARD
    if code == "DAM":
        text += " Core Mathematics must be C6 or better."
    return text
