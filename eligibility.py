"""Entry requirements, Master Curriculum sections 5.1 and 5.2.
The result only guides the Registry. It never rejects an applicant."""
GRADES = ["A1", "B2", "B3", "C4", "C5", "C6", "D7", "E8", "F9"]
GCSE_GRADES = ["9", "8", "7", "6", "5", "4", "3", "2", "1"]  # current UK GCSE scale
GCSE_PASS = "4"  # grade 4 is the standard pass (old grade C)
OPEN_PROGRAMMES = {  # Phase 1 only (section 13.2)
    "WDD": "Web Design and Development",
    "FSD": "Full-Stack Software Development",
    "CNI": "Computer Networking and IT Support",
}
ENHANCED = {"FSD", "CDF", "DAM"}

def at_least(grade, minimum):
    return grade in GRADES and GRADES.index(grade) <= GRADES.index(minimum)

def at_least_g(grade, minimum=GCSE_PASS):
    return grade in GCSE_GRADES and GCSE_GRADES.index(grade) <= GCSE_GRADES.index(minimum)

def check(programme, qualification, english, maths, others, age):
    if qualification == "gscse":
        # Entry begins with GCSE or equivalent: English & Maths at grade 4+
        # (grade 5+ for enhanced programmes), plus three other passes.
        core = "5" if programme in ENHANCED else GCSE_PASS
        if at_least_g(english, core) and at_least_g(maths, core) and \
                sum(at_least_g(g) for g in others) >= 3:
            return "meets_requirements"
        if age >= 21:
            return "mature_route"
        return "does_not_appear_to_meet"
    if qualification == "wassce":
        core = "C6" if programme in ENHANCED else "D7"
        passes = sum(at_least(g, "D7") for g in others)
        if at_least(english, core) and at_least(maths, core) and passes >= 3:
            return "meets_requirements"
    if age >= 21:
        return "mature_route"  # needs assessment
    if qualification != "wassce":
        return "manual_review"  # SSSCE, technical or international
    return "does_not_appear_to_meet"
