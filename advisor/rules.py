"""Logic / rule layer: prerequisite expressions and eligibility inference.

Prerequisite expression grammar (JSON):
    expr := null | "COURSE" | {"all": [expr,...]} | {"any": [expr,...]}
"""
from dataclasses import dataclass
from typing import List
from .models import points, GRADE_POINTS


def expr_codes(expr):
    """All course codes mentioned in an expression."""
    if expr is None:
        return []
    if isinstance(expr, str):
        return [expr]
    out = []
    for key in ("all", "any"):
        for sub in expr.get(key, []):
            out += expr_codes(sub)
    return out


def eval_expr(expr, leaf):
    """Evaluate an expression; `leaf(code)->bool` decides each course."""
    if expr is None:
        return True
    if isinstance(expr, str):
        return bool(leaf(expr))
    if "all" in expr:
        return all(eval_expr(e, leaf) for e in expr["all"])
    if "any" in expr:
        return any(eval_expr(e, leaf) for e in expr["any"])
    raise ValueError(f"Bad prerequisite expression: {expr}")


def min_pts(course):
    return GRADE_POINTS[course.min_prereq_grade]


def prereq_satisfied(course, student) -> bool:
    mp = min_pts(course)
    return eval_expr(course.prereq, lambda c: student.has_passed(c, mp))


def describe(expr) -> str:
    """Human-readable form, e.g. (CS102 AND (MA102 OR MA103))."""
    if expr is None:
        return "none"
    if isinstance(expr, str):
        return expr
    if "all" in expr:
        return "(" + " AND ".join(describe(e) for e in expr["all"]) + ")"
    return "(" + " OR ".join(describe(e) for e in expr["any"]) + ")"


def unmet(expr, student, mp) -> List[str]:
    """Minimal explanation of what is still missing."""
    if expr is None:
        return []
    if isinstance(expr, str):
        if student.has_passed(expr, mp):
            return []
        g = student.grades.get(expr)
        if g is None:
            return [f"{expr} not completed"]
        return [f"{expr} grade {g} is below the required minimum"]
    if "all" in expr:
        out = []
        for e in expr["all"]:
            out += unmet(e, student, mp)
        return out
    if eval_expr(expr, lambda c: student.has_passed(c, mp)):
        return []
    return ["need at least one of: " + ", ".join(expr_codes(expr))]


@dataclass
class Check:
    name: str
    ok: bool
    message: str
    blocking: bool = True
    advice: str = ""


@dataclass
class Result:
    course: str
    eligible: bool
    checks: List[Check]


def check_eligibility(course, student, ignore_coreq=True) -> Result:
    """Apply every rule to (course, student) and keep the explanation."""
    checks = []
    sem = student.next_semester
    if student.has_passed(course.code):
        checks.append(Check("not already passed", False,
                            f"already completed with grade {student.grades[course.code]}"))
    elif course.code in student.grades:
        checks.append(Check("not already passed", True,
                            f"previous grade {student.grades[course.code]} (retake allowed)"))
    else:
        checks.append(Check("not already passed", True, "not taken yet"))

    ok = (not course.programs) or student.program in course.programs
    checks.append(Check("program", ok,
                        "open to " + ("all programs" if not course.programs
                                      else "/".join(course.programs)) +
                        ("" if ok else f" - not to {student.program}")))
    checks.append(Check("minimum semester", sem >= course.min_semester,
                        f"needs semester >= {course.min_semester}, student is in {sem}"))
    checks.append(Check("offered this semester", course.offered_in(sem),
                        f"offered in {course.offered} semesters; semester {sem} is "
                        f"{'odd' if sem % 2 else 'even'}"))
    checks.append(Check("CGPA", student.cgpa >= course.min_cgpa,
                        f"needs CGPA >= {course.min_cgpa}, student has {student.cgpa}"))
    mp = min_pts(course)
    missing = unmet(course.prereq, student, mp)
    checks.append(Check("prerequisites", not missing,
                        f"requires {describe(course.prereq)}" +
                        (f" -> missing: {'; '.join(missing)}" if missing else " -> satisfied")))
    if course.coreq:
        todo = [q for q in course.coreq if not student.has_passed(q)]
        checks.append(Check("co-requisites", True,
                            ("register together with " + ", ".join(todo)) if todo
                            else "already satisfied", blocking=False))
    for check in checks:
        if check.name == "co-requisites" and not check.blocking and "register together" in check.message:
            courses = check.message[len("register together with "):]
            check.advice = f"Add {courses} to the same semester registration, unless already completed."
        elif check.ok:
            continue
        elif check.name == "not already passed":
            check.advice = ("This course is already passed. Choose an uncompleted course; "
                            "contact your academic advisor if a retake is required.")
        elif check.name == "program":
            check.advice = ("This course is restricted to " + "/".join(course.programs) +
                            f", not {student.program}. Choose a course open to your branch or ask "
                            "your department about an approved exception.")
        elif check.name == "minimum semester":
            check.advice = (f"You are in semester {sem}; this course requires semester "
                            f"{course.min_semester} or later. Wait until then and check its "
                            "offering pattern again.")
        elif check.name == "offered this semester":
            next_semester = max(sem, course.min_semester)
            while not course.offered_in(next_semester):
                next_semester += 1
            check.advice = (f"This course is offered in {course.offered} semesters. "
                            f"Your earliest eligible offering is semester {next_semester}.")
        elif check.name == "CGPA":
            check.advice = (f"Your CGPA is {student.cgpa}, below the required {course.min_cgpa}. "
                            "Improve your CGPA under your institute's grading rules, then check "
                            "eligibility again.")
        elif check.name == "prerequisites":
            check.advice = (f"Complete the missing prerequisite(s) shown above with at least "
                            f"grade {course.min_prereq_grade}. For an 'OR' requirement, passing "
                            "any one listed alternative is sufficient.")
    eligible = all(c.ok for c in checks if c.blocking)
    return Result(course.code, eligible, checks)
