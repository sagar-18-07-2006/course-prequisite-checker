import os, sys, unittest, copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from advisor.models import load_catalog, load_student, Course, Catalog, Student
from advisor.rules import check_eligibility, eval_expr
from advisor.graph import validate, find_cycle, layers
from advisor.csp import CSP, solve
from advisor.planner import plan, recommend

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = load_catalog(os.path.join(R, "data", "catalog.json"))
S = lambda n: load_student(os.path.join(R, "data", "students", n + ".json"))


class Rules(unittest.TestCase):
    def test_and_or(self):
        e = {"all": ["A", {"any": ["B", "C"]}]}
        self.assertTrue(eval_expr(e, lambda c: c in {"A", "C"}))
        self.assertFalse(eval_expr(e, lambda c: c in {"B", "C"}))

    def test_eligible_and_not(self):
        a, b = S("stu_a"), S("stu_b")
        self.assertTrue(check_eligibility(CAT["AD301"], a).eligible)
        r = check_eligibility(CAT["AD301"], b)
        self.assertFalse(r.eligible)
        failed = {c.name for c in r.checks if not c.ok}
        self.assertEqual(failed, {"minimum semester", "CGPA", "prerequisites"})
        for check in r.checks:
            if not check.ok:
                self.assertTrue(check.advice)
        prereq = next(c for c in r.checks if c.name == "prerequisites")
        self.assertIn("grade D", prereq.advice)

    def test_parity_rule(self):
        self.assertFalse(check_eligibility(CAT["AD302"], S("stu_a")).eligible)  # even-only, sem 5

    def test_min_grade(self):
        a = S("stu_a")
        a.next_semester = 6
        a.grades["AD201"] = "D"                       # AD302 needs >= C in prerequisites
        self.assertFalse(check_eligibility(CAT["AD302"], a).eligible)
        a.grades["AD201"] = "C"
        self.assertTrue(check_eligibility(CAT["AD302"], a).eligible)


class Graph(unittest.TestCase):
    def test_catalog_valid(self):
        self.assertEqual(validate(CAT), [])
        self.assertIsNotNone(layers(CAT))

    def test_cycle_detected(self):
        cs = {"X": Course("X", "x", 3, "Y"), "Y": Course("Y", "y", 3, "X")}
        cat = Catalog(cs)
        self.assertIsNotNone(find_cycle(cat))
        self.assertTrue(any("cycle" in p for p in validate(cat)))

    def test_unknown_ref(self):
        cat = Catalog({"X": Course("X", "x", 3, "NOPE")})
        self.assertTrue(any("unknown" in p for p in validate(cat)))


class CSPTests(unittest.TestCase):
    def test_map_colouring(self):
        csp = CSP({v: ["r", "g", "b"] for v in "ABCD"})
        for x, y in [("A", "B"), ("B", "C"), ("A", "C"), ("C", "D")]:
            csp.add([x, y], lambda a, x=x, y=y: x not in a or y not in a or a[x] != a[y])
        sol, _ = solve(csp)
        self.assertIsNotNone(sol)
        for x, y in [("A", "B"), ("B", "C"), ("A", "C"), ("C", "D")]:
            self.assertNotEqual(sol[x], sol[y])

    def test_unsat(self):
        csp = CSP({v: ["r", "g"] for v in "ABC"})
        for x, y in [("A", "B"), ("B", "C"), ("A", "C")]:
            csp.add([x, y], lambda a, x=x, y=y: x not in a or y not in a or a[x] != a[y])
        for mrv, fc in [(0, 0), (1, 0), (1, 1)]:
            self.assertIsNone(solve(csp, mrv, fc)[0])


def valid_plan(cat, stu, res, cap):
    when = {c: s for s, cs in res.schedule.items() for c in cs}
    for s, cs in res.schedule.items():
        assert sum(cat[c].credits for c in cs) <= cap
        slots = [cat[c].slot for c in cs]
        assert len(slots) == len(set(slots))
        for c in cs:
            assert cat[c].offered_in(s) and s >= cat[c].min_semester
            ok = eval_expr(cat[c].prereq, lambda p: stu.has_passed(p) or (p in when and when[p] < s))
            assert ok, (c, s)
            for q in cat[c].coreq:
                assert stu.has_passed(q) or when[q] <= s
    return True


class Planning(unittest.TestCase):
    def test_fresher_capstone(self):
        c = S("stu_c")
        r = plan(CAT, c, ["AD401"])
        self.assertTrue(r.feasible)
        self.assertEqual(r.horizon, 7)           # AD401 only from semester 7
        self.assertTrue(valid_plan(CAT, c, r, 22))

    def test_tight_cap_valid_and_minimal(self):
        c = S("stu_c")
        T = ["AD401", "AD305", "AD304", "AD307"]
        results = [plan(CAT, c, T, 10, use_mrv=m, use_fc=f) for m, f in [(0, 0), (1, 0), (1, 1)]]
        self.assertEqual({r.horizon for r in results}, {8})      # all strategies agree
        for r in results:
            self.assertTrue(valid_plan(CAT, c, r, 10))

    def test_program_restriction(self):
        c = S("stu_c"); c.program = "CSE"
        self.assertFalse(plan(CAT, c, ["AD401"]).feasible)

    def test_already_done(self):
        self.assertTrue(plan(CAT, S("stu_a"), ["MA101"]).feasible)

    def test_or_branch_chosen(self):
        r = plan(CAT, S("stu_a"), ["AD307"])
        self.assertTrue(r.feasible)
        self.assertTrue(valid_plan(CAT, S("stu_a"), r, 22))


class Recommend(unittest.TestCase):
    def test_constraints(self):
        a = S("stu_a")
        r = recommend(CAT, a, 12, 22)
        self.assertTrue(12 <= r.credits <= 22)
        slots = [CAT[c].slot for c in r.courses]
        self.assertEqual(len(slots), len(set(slots)))
        for c in r.courses:
            self.assertTrue(check_eligibility(CAT[c], a).eligible)
            for q in CAT[c].coreq:
                self.assertTrue(a.has_passed(q) or q in r.courses)

    def test_prefer(self):
        r = recommend(CAT, S("stu_a"), 12, 22, prefer={"AD308"})
        self.assertIn("AD308", r.courses)

    def test_brute_force_optimal(self):
        from itertools import combinations
        a = S("stu_a")
        r = recommend(CAT, a, 12, 22)
        from advisor.planner import unlock_counts
        u = unlock_counts(CAT)
        sc = lambda c: 2.0 * u[c] + 0.1 * CAT[c].credits + (5 if a.program in CAT[c].core_for else 0)
        best = 0
        for k in range(1, len(r.candidates) + 1):
            for sel in combinations(r.candidates, k):
                cr = sum(CAT[c].credits for c in sel)
                sl = [CAT[c].slot for c in sel]
                if not 12 <= cr <= 22 or len(sl) != len(set(sl)):
                    continue
                if any(not (a.has_passed(q) or q in sel) for c in sel for q in CAT[c].coreq):
                    continue
                best = max(best, sum(sc(c) for c in sel))
        self.assertAlmostEqual(r.score, round(best, 2), places=1)


class WebApi(unittest.TestCase):
    def test_api_check_and_validation(self):
        import web.server as web
        r = web.api_check({"student": "stu_a", "course": "AD301"})
        self.assertTrue(r["eligible"])
        self.assertIn("advice", r["checks"][0])
        blocked = web.api_check({"student": "stu_b", "course": "AD301"})
        failures = [check for check in blocked["checks"] if check["blocking"] and not check["ok"]]
        self.assertTrue(failures)
        self.assertTrue(all(check["advice"] for check in failures))
        with self.assertRaisesRegex(ValueError, "unknown student"):
            web.api_check({"student": "missing", "course": "AD301"})
        with self.assertRaisesRegex(ValueError, "unknown course"):
            web.api_check({"student": "stu_a", "course": "ZZ999"})

    def test_api_credit_ranges(self):
        import web.server as web
        with self.assertRaisesRegex(ValueError, "max_credits"):
            web.api_plan({"student": "stu_a", "targets": ["AD401"], "max_credits": 0})
        with self.assertRaisesRegex(ValueError, "cannot exceed"):
            web.api_recommend({"student": "stu_a", "min_credits": 23, "max_credits": 22})

    def test_ten_sample_students_cover_three_branches(self):
        import web.server as web
        students = web.api_meta({})["students"]
        self.assertEqual(len(students), 10)
        self.assertEqual({s["program"] for s in students}, {"AI&DS", "CSE", "M&C"})

    def test_sample_student_can_be_selected_by_api(self):
        import web.server as web
        result = web.api_check({"student": "stu_h", "course": "AD302"})
        self.assertEqual(result["course"], "AD302 Deep Learning")

    def test_api_guidance_for_branch_and_prerequisite_grade(self):
        import web.server as web
        branch_result = web.api_check({"student": "stu_d", "course": "AD307"})
        branch_check = next(c for c in branch_result["checks"] if c["name"] == "program")
        self.assertFalse(branch_check["ok"])
        self.assertIn("restricted to AI&DS", branch_check["advice"])

        grade_result = web.api_check({"student": "stu_i", "course": "AD302"})
        grade_check = next(c for c in grade_result["checks"] if c["name"] == "prerequisites")
        self.assertFalse(grade_check["ok"])
        self.assertIn("grade D is below", grade_check["msg"])
        self.assertIn("at least grade C", grade_check["advice"])

    def test_added_student_can_use_advisor_and_reject_future_grades(self):
        import web.server as web

        details = {
            "name": "New Sample",
            "program": "AI&DS",
            "semester": 4,
            "cgpa": 7.0,
            "grades": {"AD201": "C"},
        }
        result = web.api_check({
            "student": "custom-test",
            "student_details": details,
            "course": "AD302",
        })
        self.assertTrue(result["eligible"])
        plan_result = web.api_plan({
            "student": "custom-test",
            "student_details": details,
            "targets": ["AD302"],
        })
        self.assertTrue(plan_result["feasible"])

        mc_result = web.api_check({
            "student": "custom-mc",
            "student_details": {
                "name": "M and C Sample",
                "program": "M&C",
                "semester": 2,
                "cgpa": 6.0,
                "grades": {"MA101": "B"},
            },
            "course": "MA102",
        })
        self.assertTrue(mc_result["eligible"])

        with self.assertRaisesRegex(ValueError, "could not have been taken"):
            web.api_check({
                "student": "custom-test",
                "student_details": {
                    **details,
                    "semester": 2,
                },
                "course": "AD302",
            })


if __name__ == "__main__":
    unittest.main(verbosity=2)
