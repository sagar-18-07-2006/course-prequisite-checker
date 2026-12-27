"""Command line interface."""
import argparse
import os
import sys
from .models import load_catalog, load_student
from .rules import check_eligibility, describe
from .graph import validate, layers, to_dot, tree
from .planner import plan, recommend, benchmark

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _student(arg):
    p = arg if os.path.exists(arg) else os.path.join(ROOT, "data", "students", arg + ".json")
    return load_student(p)


def _hdr(t):
    print("\n" + "=" * 70 + f"\n{t}\n" + "=" * 70)


def cmd_validate(cat, a):
    probs = validate(cat)
    print(f"Catalog: {cat.meta.get('name','')}  ({len(cat.courses)} courses)")
    if probs:
        print("PROBLEMS FOUND:")
        for p in probs:
            print("  -", p)
        return 1
    print("OK: no unknown references, no prerequisite cycles.")
    print("Prerequisite levels (topological layers):")
    for i, l in enumerate(layers(cat)):
        print(f"  level {i}: {', '.join(l)}")
    return 0


def cmd_check(cat, a):
    s, c = _student(a.student), cat[a.course]
    r = check_eligibility(c, s)
    print(f"{s.name} ({s.program}, next semester {s.next_semester}, CGPA {s.cgpa}) -> {c.code} {c.title}")
    for k in r.checks:
        tag = "PASS" if k.ok else "FAIL"
        if not k.blocking:
            tag = "INFO"
        print(f"  [{tag}] {k.name}: {k.message}")
        if k.advice:
            print(f"         What to do: {k.advice}")
    print("RESULT:", "ELIGIBLE" if r.eligible else "NOT ELIGIBLE")


def cmd_eligible(cat, a):
    s = _student(a.student)
    ok, no = [], []
    for c in cat:
        if s.has_passed(c.code):
            continue
        r = check_eligibility(c, s)
        (ok if r.eligible else no).append((c, r))
    print(f"{s.name}: semester {s.next_semester}, CGPA {s.cgpa}")
    print("\nELIGIBLE NOW:")
    for c, _ in ok:
        print(f"  {c.code:7} {c.title} ({c.credits} cr)")
    print("\nNOT ELIGIBLE (first failing rule):")
    for c, r in no:
        f = next(k for k in r.checks if k.blocking and not k.ok)
        print(f"  {c.code:7} {f.name}: {f.message}")


def cmd_plan(cat, a):
    s = _student(a.student)
    res = plan(cat, s, a.targets, max_credits=a.max_credits)
    print(f"Goal: {', '.join(a.targets)}   Student: {s.name} (starts semester {s.next_semester}, "
          f"credit cap {a.max_credits})")
    if not res.feasible:
        print("NO PLAN:", res.reason)
        return 1
    if not res.schedule:
        print(res.reason)
        return 0
    for sem, codes in res.schedule.items():
        cr = sum(cat[c].credits for c in codes)
        print(f"  Semester {sem}  ({cr} cr): " +
              ", ".join(f"{c} {cat[c].title}" for c in codes))
    print(f"Shortest plan: {res.horizon} semester(s). Courses scheduled: {len(res.needed)}")
    for w in res.warnings:
        print("  WARNING:", w)
    print(f"[search effort: {res.attempts} CSP instance(s), {res.stats.nodes} nodes, "
          f"{res.stats.backtracks} backtracks]")


def cmd_recommend(cat, a):
    s = _student(a.student)
    r = recommend(cat, s, a.min_credits, a.max_credits, set(a.prefer))
    print(f"{s.name}: recommendation for semester {s.next_semester} "
          f"(credits {a.min_credits}-{a.max_credits})")
    print(f"  Eligible candidates ({len(r.candidates)}): {', '.join(r.candidates)}")
    if not r.courses:
        print("  No valid combination meets the credit limits.")
        return 1
    for c in r.courses:
        print(f"  -> {c:7} {cat[c].title} ({cat[c].credits} cr, slot {cat[c].slot or '-'})")
    print(f"  Total {r.credits} credits, priority score {r.score}  "
          f"[branch & bound explored {r.explored} nodes]")


def cmd_tree(cat, a):
    s = _student(a.student) if a.student else None
    print(tree(cat, a.course, s))


def cmd_graph(cat, a):
    s = _student(a.student) if a.student else None
    print(to_dot(cat, s))


def cmd_bench(cat, a):
    s = _student(a.student)
    out = benchmark(cat, s, a.targets, a.max_credits)
    if not out:
        print("Nothing to benchmark (no feasible plan).")
        return 1
    H, needed, rows = out
    print(f"Benchmark: {s.name} -> {', '.join(a.targets)}; {len(needed)} courses, optimal horizon {H}")
    print(f"{'Method':42}{'nodes @H (feasible)':>22}{'nodes @H-1 (infeasible)':>26}")
    fmt = lambda t: "-" if t is None else (f">{t[0]} (limit)" if t[1] else str(t[0]))
    for r in rows:
        print(f"{r['method']:42}{fmt(r['feasible']):>22}{fmt(r['infeasible']):>26}")


def cmd_demo(cat, a):
    cat_args = argparse.Namespace
    _hdr("1. Catalog validation (graph / cycle detection)")
    cmd_validate(cat, None)
    _hdr("2. Eligibility with explanation: Student B -> AD301")
    cmd_check(cat, cat_args(student="stu_b", course="AD301"))
    _hdr("3. Eligibility with explanation: Student A -> AD302 (CGPA/grade rules)")
    cmd_check(cat, cat_args(student="stu_a", course="AD302"))
    _hdr("4. Recommendation for next semester: Student A")
    cmd_recommend(cat, cat_args(student="stu_a", min_credits=12, max_credits=22, prefer=[]))
    _hdr("5. Shortest roadmap to Capstone AD401: Student C (fresher)")
    cmd_plan(cat, cat_args(student="stu_c", targets=["AD401"], max_credits=22))
    _hdr("6. Roadmap to Explainable AI + Capstone: Student A")
    cmd_plan(cat, cat_args(student="stu_a", targets=["AD307", "AD401"], max_credits=22))
    _hdr("7. Search benchmark (tight 10-credit cap, 4 target courses, from scratch)")
    cmd_bench(cat, cat_args(student="stu_c", targets=["AD401", "AD305", "AD304", "AD307"], max_credits=10))


def main(argv=None):
    p = argparse.ArgumentParser(prog="advisor", description="Course Prerequisite & Eligibility Advisor")
    p.add_argument("--catalog", default=os.path.join(ROOT, "data", "catalog.json"))
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate").set_defaults(f=cmd_validate)
    x = sub.add_parser("check"); x.add_argument("student"); x.add_argument("course"); x.set_defaults(f=cmd_check)
    x = sub.add_parser("eligible"); x.add_argument("student"); x.set_defaults(f=cmd_eligible)
    x = sub.add_parser("plan"); x.add_argument("student"); x.add_argument("targets", nargs="+")
    x.add_argument("--max-credits", type=int, default=22); x.set_defaults(f=cmd_plan)
    x = sub.add_parser("recommend"); x.add_argument("student")
    x.add_argument("--min-credits", type=int, default=12); x.add_argument("--max-credits", type=int, default=22)
    x.add_argument("--prefer", nargs="*", default=[]); x.set_defaults(f=cmd_recommend)
    x = sub.add_parser("tree"); x.add_argument("course"); x.add_argument("--student")
    x.set_defaults(f=cmd_tree)
    x = sub.add_parser("graph"); x.add_argument("--student"); x.set_defaults(f=cmd_graph)
    x = sub.add_parser("benchmark"); x.add_argument("student"); x.add_argument("targets", nargs="+")
    x.add_argument("--max-credits", type=int, default=22); x.set_defaults(f=cmd_bench)
    sub.add_parser("demo").set_defaults(f=cmd_demo)
    a = p.parse_args(argv)
    cat = load_catalog(a.catalog)
    return a.f(cat, a) or 0


if __name__ == "__main__":
    sys.exit(main())
