"""Rules from the Master Curriculum, sections 8, 9.1-9.3 and 9.7."""
from decimal import Decimal, ROUND_HALF_UP

SCALE = [(80, "A", "4.0"), (75, "B+", "3.5"), (70, "B", "3.0"), (65, "C+", "2.5"),
         (60, "C", "2.0"), (55, "D+", "1.5"), (50, "D", "1.0"), (0, "F", "0.0")]

WEIGHTS = {  # section 8.2, in percent
    "specialist": {"continuous": 20, "practical": 50, "written": 30},
    "professional": {"continuous": 40, "portfolio": 40, "end_semester": 20},
    "capstone": {"artefact": 40, "report": 20, "defence": 30, "process": 10},
    "attachment": {"supervisor": 40, "logbook": 20, "report": 30, "presentation": 10},
}

def overall_mark(module_type, scores):
    weights = WEIGHTS[module_type]
    total = sum(Decimal(str(scores[k])) * w for k, w in weights.items()) / 100
    # ASSUMPTION: round half up to a whole mark. The curriculum does not say.
    return int(total.quantize(Decimal("1"), ROUND_HALF_UP))

def grade(mark, practical=None, reassessed=False):
    """Return (letter, grade point). Pass practical only if the module has one."""
    if practical is not None and practical < 50:
        return "F", Decimal("0.0")
    letter, point = next((g, Decimal(p)) for low, g, p in SCALE if mark >= low)
    if reassessed and point > 1:  # capped at D unless extenuating circumstances
        return "D", Decimal("1.0")
    return letter, point

def gpa(results):
    """results: list of (credits, grade point). Leave out exempted modules."""
    credits = sum(c for c, _ in results)
    if not credits:
        return None
    return (sum(c * p for c, p in results) / credits).quantize(Decimal("0.01"), ROUND_HALF_UP)

def classification(cgpa):
    for low, name in ((3.5, "Distinction"), (3.0, "Merit"), (2.0, "Credit"), (1.0, "Pass")):
        if cgpa >= Decimal(str(low)):
            return name
    return None

