"""Data models + JSON loading.

Grade scale is an ASSUMPTION (10-point style); edit GRADE_POINTS / PASS_POINTS
to match your institute's real regulations.
"""
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List

GRADE_POINTS = {"A": 10, "B": 8, "C": 6, "D": 4, "F": 0}
PASS_POINTS = 4  # minimum points to count a course as "passed"


def points(grade):
    """Grade letter -> points; -1 if the grade is missing/unknown."""
    return GRADE_POINTS.get(grade, -1) if grade else -1


@dataclass
class Course:
    code: str
    title: str
    credits: int
    prereq: Any = None                 # None | "CODE" | {"all":[..]} | {"any":[..]}
    coreq: List[str] = field(default_factory=list)
    min_cgpa: float = 0.0
    min_semester: int = 1
    offered: str = "both"              # "odd" | "even" | "both"
    programs: List[str] = field(default_factory=list)   # empty = open to all
    core_for: List[str] = field(default_factory=list)   # programs where it is compulsory
    slot: str = ""                     # timetable slot; same slot = clash
    min_prereq_grade: str = "D"        # minimum grade needed in the prerequisites

    @staticmethod
    def from_dict(d):
        return Course(
            code=d["code"], title=d["title"], credits=int(d["credits"]),
            prereq=d.get("prereq"), coreq=list(d.get("coreq", [])),
            min_cgpa=float(d.get("min_cgpa", 0)), min_semester=int(d.get("min_semester", 1)),
            offered=d.get("offered", "both"), programs=list(d.get("programs", [])),
            core_for=list(d.get("core_for", [])), slot=d.get("slot", ""),
            min_prereq_grade=d.get("min_prereq_grade", "D"))

    def offered_in(self, semester: int) -> bool:
        if self.offered == "both":
            return True
        return (semester % 2 == 1) == (self.offered == "odd")


@dataclass
class Student:
    id: str
    name: str
    program: str
    next_semester: int                 # the semester the student is about to register for
    cgpa: float
    grades: Dict[str, str] = field(default_factory=dict)   # course code -> grade letter
    batch: str = ""

    def passed(self, min_points: int = PASS_POINTS):
        return {c for c, g in self.grades.items() if points(g) >= min_points}

    def has_passed(self, code: str, min_points: int = PASS_POINTS) -> bool:
        return points(self.grades.get(code)) >= min_points


class Catalog:
    def __init__(self, courses: Dict[str, Course], meta=None):
        self.courses = courses
        self.meta = meta or {}

    def __getitem__(self, code):
        return self.courses[code]

    def __contains__(self, code):
        return code in self.courses

    def __iter__(self):
        return iter(self.courses.values())


def load_catalog(path) -> Catalog:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    courses = {}
    for d in raw["courses"]:
        c = Course.from_dict(d)
        if c.code in courses:
            raise ValueError(f"Duplicate course code {c.code}")
        courses[c.code] = c
    return Catalog(courses, raw.get("meta", {}))


def load_student(path) -> Student:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return Student(id=d["id"], name=d["name"], program=d["program"],
                   next_semester=int(d["next_semester"]), cgpa=float(d["cgpa"]),
                   grades=dict(d.get("grades", {})), batch=str(d.get("batch", "")))


def load_students(path) -> List[Student]:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    records = raw.get("students", []) if isinstance(raw, dict) and "students" in raw else [raw]
    return [Student(id=d["id"], name=d["name"], program=d["program"],
                    next_semester=int(d["next_semester"]), cgpa=float(d["cgpa"]),
                    grades=dict(d.get("grades", {})), batch=str(d.get("batch", "")))
            for d in records]
