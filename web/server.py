"""Tiny web UI server (standard library only). Run:  python3 web/server.py  -> http://localhost:8000"""
import glob, json, math, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from advisor.models import Student, load_catalog, load_students
from advisor.rules import check_eligibility
from advisor.planner import plan, recommend

CAT = load_catalog(os.path.join(ROOT, "data", "catalog.json"))
STUDENTS = {}
for p in sorted(glob.glob(os.path.join(ROOT, "data", "students", "*.json"))):
    for s in load_students(p):
        STUDENTS[s.id] = s


def api_meta(_):
    return {"catalog": CAT.meta.get("name", ""),
            "courses": [{"code": c.code, "title": c.title, "credits": c.credits,
                         "min_semester": c.min_semester, "offered": c.offered,
                         "programs": c.programs}
                        for c in CAT],
            "students": [{"id": s.id, "name": s.name, "program": s.program,
                          "semester": s.next_semester, "cgpa": s.cgpa, "grades": s.grades,
                          "batch": s.batch or "Legacy"}
                         for s in sorted(STUDENTS.values(), key=lambda student: student.id)]}


def api_check(d):
    s, c = require_student(d), require_course(d)
    r = check_eligibility(c, s)
    return {"course": f"{c.code} {c.title}", "eligible": r.eligible,
            "checks": [{"name": k.name, "ok": k.ok, "blocking": k.blocking,
                        "msg": k.message, "advice": k.advice}
                       for k in r.checks]}


def api_plan(d):
    require_object(d)
    s = require_student(d)
    targets = d.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("targets must contain at least one course")
    if any(not isinstance(code, str) or code not in CAT for code in targets):
        raise ValueError("targets contains an unknown course")
    max_credits = require_int(d, "max_credits", 22, 1, 50)
    r = plan(CAT, s, list(dict.fromkeys(targets)), max_credits=max_credits)
    return {"feasible": r.feasible, "reason": r.reason, "horizon": r.horizon,
            "schedule": [{"semester": k, "credits": sum(CAT[c].credits for c in v),
                          "courses": [f"{c} {CAT[c].title}" for c in v]} for k, v in r.schedule.items()],
            "warnings": r.warnings,
            "effort": f"{r.attempts} CSP instance(s), {r.stats.nodes} nodes, {r.stats.backtracks} backtracks"}


def api_recommend(d):
    require_object(d)
    s = require_student(d)
    min_credits = require_int(d, "min_credits", 12, 1, 50)
    max_credits = require_int(d, "max_credits", 22, 1, 50)
    if min_credits > max_credits:
        raise ValueError("min_credits cannot exceed max_credits")
    prefer = d.get("prefer", [])
    if not isinstance(prefer, list):
        raise ValueError("prefer must be a JSON array")
    if any(not isinstance(code, str) or code not in CAT for code in prefer):
        raise ValueError("prefer contains an unknown course")
    r = recommend(CAT, s, min_credits, max_credits, set(prefer))
    return {"courses": [f"{c} {CAT[c].title} ({CAT[c].credits} cr)" for c in r.courses],
            "credits": r.credits, "score": r.score, "candidates": r.candidates, "explored": r.explored}


ROUTES = {"/api/meta": api_meta, "/api/check": api_check, "/api/plan": api_plan,
          "/api/recommend": api_recommend}


def require_object(d):
    if not isinstance(d, dict):
        raise ValueError("request body must be a JSON object")


def require_student(d):
    require_object(d)
    details = d.get("student_details")
    if details is not None:
        if not isinstance(details, dict):
            raise ValueError("student_details must be a JSON object")
        name = details.get("name")
        program = details.get("program")
        semester = details.get("semester")
        cgpa = details.get("cgpa")
        grades = details.get("grades", {})
        if not isinstance(name, str) or not name.strip():
            raise ValueError("student name is required")
        if len(name.strip()) > 80:
            raise ValueError("student name must be at most 80 characters")
        if program not in {"AI&DS", "CSE", "M&C"}:
            raise ValueError("branch must be AI&DS, CSE, or M&C")
        if isinstance(semester, bool):
            raise ValueError("semester must be an integer")
        try:
            semester = int(semester)
            cgpa = float(cgpa)
        except (TypeError, ValueError):
            raise ValueError("semester and CGPA must be numeric")
        if not 1 <= semester <= 8:
            raise ValueError("semester must be between 1 and 8")
        if not math.isfinite(cgpa) or not 0 <= cgpa <= 10:
            raise ValueError("CGPA must be between 0 and 10")
        if not isinstance(grades, dict):
            raise ValueError("grades must be a JSON object")

        clean_grades = {}
        for code, grade in grades.items():
            if not isinstance(code, str) or code not in CAT:
                raise ValueError(f"unknown completed course {code}")
            course = CAT[code]
            if course.programs and program not in course.programs:
                raise ValueError(f"{code} is not available to branch {program}")
            could_have_taken = any(
                course.offered_in(term)
                for term in range(course.min_semester, semester)
            )
            if not could_have_taken:
                raise ValueError(f"{code} could not have been taken before semester {semester}")
            if not isinstance(grade, str) or grade.upper() not in {"A", "B", "C", "D", "F"}:
                raise ValueError(f"{code} grade must be A, B, C, D, or F")
            clean_grades[code] = grade.upper()

        return Student(
            id=str(d.get("student", "custom")),
            name=name.strip(),
            program=program,
            next_semester=semester,
            cgpa=cgpa,
            grades=clean_grades,
        )

    student_id = d.get("student")
    if not isinstance(student_id, str) or student_id not in STUDENTS:
        raise ValueError("unknown student")
    return STUDENTS[student_id]


def require_course(d):
    course_code = d.get("course")
    if not isinstance(course_code, str) or course_code not in CAT:
        raise ValueError("unknown course")
    return CAT[course_code]


def require_int(d, key, default, low, high):
    value = d.get(key, default)
    if isinstance(value, bool):
        raise ValueError(f"{key} must be an integer")
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be an integer")
    if not low <= value <= high:
        raise ValueError(f"{key} must be between {low} and {high}")
    return value


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/api/meta":
            return self._send(200, api_meta({}))
        self._send(404, {"error": "not found"})

    def do_POST(self):
        fn = ROUTES.get(self.path)
        if not fn:
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            self._send(200, fn(json.loads(self.rfile.read(n) or b"{}")))
        except (KeyError, ValueError) as e:
            self._send(400, {"error": f"bad request: {e}"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"Advisor web UI on http://localhost:{port}  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", port), H).serve_forever()
