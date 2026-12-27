"""Reasoning layer built on search + CSP.

1. plan()       - shortest multi-semester roadmap to reach target course(s).
2. recommend()  - best set of courses to register for in the coming semester.
3. benchmark()  - compares naive search, MRV, and MRV + forward checking.
"""
from dataclasses import dataclass, field
from itertools import combinations
from typing import Dict, List
from .csp import CSP, solve, Stats
from .rules import (expr_codes, eval_expr, min_pts, check_eligibility)
from .models import points, PASS_POINTS
from .graph import unlock_counts


# ----------------------------------------------------------------------------
# 1. Study-plan generation
# ----------------------------------------------------------------------------
@dataclass
class PlanResult:
    feasible: bool
    reason: str = ""
    horizon: int = 0                       # number of semesters used
    schedule: Dict[int, List[str]] = field(default_factory=dict)
    needed: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    stats: Stats = field(default_factory=Stats)
    attempts: int = 0                      # CSP instances solved


def _alternatives(expr, student, mp):
    """All minimal sets of courses that would satisfy `expr` (list of frozensets)."""
    if expr is None:
        return [frozenset()]
    if isinstance(expr, str):
        return [frozenset()] if student.has_passed(expr, mp) else [frozenset([expr])]
    if "all" in expr:
        combos = [frozenset()]
        for sub in expr["all"]:
            alts = _alternatives(sub, student, mp)
            combos = [a | b for a in combos for b in alts]
        return combos
    out = []
    for sub in expr["any"]:
        alts = _alternatives(sub, student, mp)
        if frozenset() in alts:
            return [frozenset()]
        out += alts
    return out


def need_sets(catalog, student, targets, cap=200):
    """SEARCH step 1: which not-yet-passed courses must be scheduled?

    Every OR-prerequisite is a branching point, so we enumerate the possible
    choices and return candidate course sets, cheapest (fewest credits) first.
    """
    results = set()

    def rec(needed, queue):
        if len(results) >= cap:
            return
        if not queue:
            results.add(needed)
            return
        code, rest = queue[0], queue[1:]
        c = catalog[code]
        coreqs = {q for q in c.coreq if not student.has_passed(q)}
        for alt in _alternatives(c.prereq, student, min_pts(c)):
            new = (set(alt) | coreqs) - needed
            rec(needed | new, rest + tuple(sorted(new)))

    start = frozenset(t for t in targets if not student.has_passed(t))
    rec(start, tuple(sorted(start)))
    return sorted(results, key=lambda s: (sum(catalog[c].credits for c in s), len(s), sorted(s)))


def build_csp(catalog, student, needed, horizon, max_credits):
    """SEARCH step 2: model 'which semester does each course go in?' as a CSP."""
    start = student.next_semester
    sems = range(start, start + horizon)
    domains = {}
    for code in sorted(needed):
        c = catalog[code]
        domains[code] = [s for s in sems if c.offered_in(s) and s >= c.min_semester
                         and (not c.programs or student.program in c.programs)]
    csp = CSP(domains)
    needed = set(needed)

    # Prerequisite constraints (handles AND / OR exactly; unassigned = optimistic).
    for code in sorted(needed):
        c = catalog[code]
        mp = min_pts(c)
        mentioned = [p for p in expr_codes(c.prereq) if p in needed]
        if c.prereq is None:
            continue

        def fn(a, code=code, expr=c.prereq, mp=mp):
            if code not in a:
                return True

            def leaf(p):
                if student.has_passed(p, mp):
                    return True
                if p in needed:
                    return (a[p] < a[code]) if p in a else True
                return False
            return eval_expr(expr, leaf)
        csp.add([code] + mentioned, fn, f"prereq({code})")

        # Co-requisites: taken in the same or an earlier semester.
    for code in sorted(needed):
        for q in catalog[code].coreq:
            if q in needed:
                csp.add([code, q], lambda a, code=code, q=q:
                        (code not in a or q not in a or a[q] <= a[code]), f"coreq({code},{q})")

    # Credit load per semester.
    def load(a):
        tot = {}
        for v, s in a.items():
            tot[s] = tot.get(s, 0) + catalog[v].credits
            if tot[s] > max_credits:
                return False
        return True
    if needed:
        csp.add(sorted(needed), load, "credit-load")

    # Timetable clashes: same slot -> different semesters.
    for x, y in combinations(sorted(needed), 2):
        sx, sy = catalog[x].slot, catalog[y].slot
        if sx and sx == sy:
            csp.add([x, y], lambda a, x=x, y=y: (x not in a or y not in a or a[x] != a[y]),
                    f"slot({x},{y})")
    return csp


def plan(catalog, student, targets, max_credits=22, max_horizon=10,
         use_mrv=True, use_fc=True) -> PlanResult:
    for t in targets:
        if t not in catalog:
            return PlanResult(False, f"unknown course {t}")
    pending = [t for t in targets if not student.has_passed(t)]
    if not pending:
        return PlanResult(True, "all target courses already completed", 0, {}, [])

    cands = need_sets(catalog, student, targets)
    total = Stats()
    attempts = 0
    # SEARCH step 3: iterative deepening on the horizon -> first feasible = shortest plan.
    for H in range(1, max_horizon + 1):
        for needed in cands:
            csp = build_csp(catalog, student, needed, H, max_credits)
            attempts += 1
            sol, st = solve(csp, use_mrv=use_mrv, use_fc=use_fc)
            total.nodes += st.nodes
            total.backtracks += st.backtracks
            total.hit_limit |= st.hit_limit
            if sol:
                sched = {}
                for code, s in sol.items():
                    sched.setdefault(s, []).append(code)
                sched = {s: sorted(v) for s, v in sorted(sched.items())}
                warns = []
                for code in sorted(needed):
                    c = catalog[code]
                    if c.min_cgpa > student.cgpa:
                        cur = f"current {student.cgpa}" if student.grades else "no CGPA yet"
                        warns.append(f"{code} needs CGPA >= {c.min_cgpa} at registration ({cur}) "
                                     "- cannot be verified in advance")
                return PlanResult(True, "", max(sched) - student.next_semester + 1, sched,
                                  sorted(needed), warns, total, attempts)
    why = (f"no feasible plan within {max_horizon} semesters "
           "(check program restrictions, offering parity, credit cap)")
    return PlanResult(False, why, 0, {}, [], [], total, attempts)


# ----------------------------------------------------------------------------
# 2. Next-semester recommendation (constraint-based branch & bound)
# ----------------------------------------------------------------------------
@dataclass
class Recommendation:
    courses: List[str]
    credits: int
    score: float
    candidates: List[str]
    explored: int


def recommend(catalog, student, min_credits=12, max_credits=22, prefer=()):
    unlock = unlock_counts(catalog)
    cands = []
    for c in catalog:
        r = check_eligibility(c, student)
        if r.eligible:
            cands.append(c.code)

    def score(code):
        c = catalog[code]
        s = 2.0 * unlock[code] + 0.1 * c.credits
        if student.program in c.core_for:
            s += 5
        if code in prefer:
            s += 10
        return s

    cands.sort(key=lambda x: -score(x))
    sc = {c: score(c) for c in cands}
    suffix = [0.0] * (len(cands) + 1)
    for i in range(len(cands) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + sc[cands[i]]

    best = {"score": -1, "sel": None, "cr": 0}
    counter = [0]

    def valid_final(sel):
        slots = [catalog[c].slot for c in sel if catalog[c].slot]
        if len(slots) != len(set(slots)):
            return False
        for c in sel:
            for q in catalog[c].coreq:
                if not (student.has_passed(q) or q in sel):
                    return False
        return True

    def rec(i, sel, cr, s):
        counter[0] += 1
        if i == len(cands):
            if cr >= min_credits and valid_final(sel) and (s, cr) > (best["score"], best["cr"]):
                best.update(score=s, sel=list(sel), cr=cr)
            return
        if s + suffix[i] < best["score"]:          # bound
            return
        code = cands[i]
        c = catalog[code]
        slot_ok = not c.slot or all(catalog[x].slot != c.slot for x in sel)
        if cr + c.credits <= max_credits and slot_ok:        # include
            sel.append(code)
            rec(i + 1, sel, cr + c.credits, s + sc[code])
            sel.pop()
        rec(i + 1, sel, cr, s)                                 # exclude

    rec(0, [], 0, 0.0)
    if best["sel"] is None:
        return Recommendation([], 0, 0, cands, counter[0])
    return Recommendation(sorted(best["sel"]), best["cr"], round(best["score"], 2), cands, counter[0])


# ----------------------------------------------------------------------------
# 3. Benchmark of search strategies
# ----------------------------------------------------------------------------
def benchmark(catalog, student, targets, max_credits=22):
    ref = plan(catalog, student, targets, max_credits)
    if not ref.feasible or not ref.needed:
        return None
    needed, H = ref.needed, ref.horizon
    rows = []
    for label, mrv, fc in [("Naive backtracking", False, False),
                           ("Backtracking + MRV", True, False),
                           ("Backtracking + MRV + Forward Checking", True, True)]:
        row = {"method": label}
        for tag, h in (("feasible", H), ("infeasible", H - 1)):
            if h < 1:
                row[tag] = None
                continue
            csp = build_csp(catalog, student, needed, h, max_credits)
            sol, st = solve(csp, use_mrv=mrv, use_fc=fc, node_limit=200_000)
            row[tag] = (st.nodes, st.hit_limit)
        rows.append(row)
    return H, needed, rows
