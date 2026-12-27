"""A small, self-written Constraint Satisfaction solver (no external libraries).

* Variables have finite domains.
* A constraint is a function of the PARTIAL assignment that returns False only
  when the partial assignment already makes it impossible to satisfy
  ("partial-safe"), so the same function serves for checking and pruning.
* Search: depth-first backtracking with optional
    - MRV  (Minimum Remaining Values) variable ordering, degree as tie-break
    - Forward checking (prune neighbours' domains after every assignment)
"""
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class Constraint:
    scope: tuple
    fn: callable
    name: str = ""


@dataclass
class Stats:
    nodes: int = 0          # value assignments tried
    backtracks: int = 0     # assignments undone
    hit_limit: bool = False


class CSP:
    def __init__(self, domains):
        self.domains = {v: list(d) for v, d in domains.items()}
        self.constraints = []
        self.by_var = defaultdict(list)

    def add(self, scope, fn, name=""):
        c = Constraint(tuple(scope), fn, name)
        self.constraints.append(c)
        for v in c.scope:
            self.by_var[v].append(c)


def solve(csp, use_mrv=True, use_fc=True, node_limit=300_000):
    """Return (assignment or None, Stats)."""
    stats = Stats()
    assign = {}
    order = list(csp.domains)          # static order used when MRV is off

    def consistent(var, val):
        assign[var] = val
        ok = all(c.fn(assign) for c in csp.by_var[var])
        del assign[var]
        return ok

    def forward_check(var, domains):
        nd = dict(domains)
        for c in csp.by_var[var]:
            for y in c.scope:
                if y in assign:
                    continue
                keep = []
                for w in nd[y]:
                    assign[y] = w
                    good = c.fn(assign)
                    del assign[y]
                    if good:
                        keep.append(w)
                if not keep:
                    return None        # domain wipe-out -> dead end detected early
                nd[y] = keep
        return nd

    def select(domains):
        free = [v for v in order if v not in assign]
        if use_mrv:
            return min(free, key=lambda v: (len(domains[v]), -len(csp.by_var[v])))
        return free[0]

    def rec(domains):
        if len(assign) == len(order):
            return True
        var = select(domains)
        for val in domains[var]:
            if stats.nodes >= node_limit:
                stats.hit_limit = True
                return False
            stats.nodes += 1
            if not consistent(var, val):
                continue
            assign[var] = val
            nd = forward_check(var, domains) if use_fc else domains
            if nd is not None and rec(nd):
                return True
            del assign[var]
            stats.backtracks += 1
            if stats.hit_limit:
                return False
        return False

    if any(len(d) == 0 for d in csp.domains.values()):
        return None, stats
    found = rec(dict(csp.domains))
    return (dict(assign) if found else None), stats
