from decimal import Decimal as D
from grading import *

assert grade(80) == ("A", D("4.0"))
assert grade(79) == ("B+", D("3.5"))
assert grade(49)[0] == "F"
assert grade(70, practical=45)[0] == "F"
assert grade(85, reassessed=True)[0] == "D"
assert overall_mark("specialist", {"continuous": 60, "practical": 70, "written": 50}) == 62
assert all(sum(w.values()) == 100 for w in WEIGHTS.values())
assert gpa([(8, D("4.0")), (12, D("3.0"))]) == D("3.40")
assert classification(D("3.50")) == "Distinction"
print("grading tests passed")
