"""Prerequisite graph: validation, cycle detection, ordering, DOT export."""
from collections import defaultdict, deque
from .rules import expr_codes, describe


def edges(catalog):
    """prerequisite-of relation: course -> set of codes mentioned in its prereq expr."""
    return {c.code: set(expr_codes(c.prereq)) for c in catalog}


def dependents(catalog):
    """code -> set of courses that list it as a prerequisite (direct)."""
    dep = defaultdict(set)
    for c, ps in edges(catalog).items():
        for p in ps:
            dep[p].add(c)
    return dep


def validate(catalog):
    """Return a list of problems (empty list = catalog is sane)."""
    problems = []
    for c in catalog:
        for ref in list(expr_codes(c.prereq)) + c.coreq:
            if ref not in catalog:
                problems.append(f"{c.code}: references unknown course {ref}")
        if c.code in expr_codes(c.prereq):
            problems.append(f"{c.code}: is its own prerequisite")
        if c.offered not in ("odd", "even", "both"):
            problems.append(f"{c.code}: bad 'offered' value {c.offered!r}")
    cyc = find_cycle(catalog)
    if cyc:
        problems.append("prerequisite cycle: " + " -> ".join(cyc))
    return problems


def find_cycle(catalog):
    """DFS with white/grey/black colouring; returns one cycle path or None."""
    E = {k: [x for x in v if x in catalog] for k, v in edges(catalog).items()}
    colour = {c: 0 for c in E}
    stack = []

    def dfs(u):
        colour[u] = 1
        stack.append(u)
        for v in E[u]:
            if colour[v] == 1:
                return stack[stack.index(v):] + [v]
            if colour[v] == 0:
                r = dfs(v)
                if r:
                    return r
        colour[u] = 2
        stack.pop()
        return None

    for c in E:
        if colour[c] == 0:
            r = dfs(c)
            if r:
                return r
    return None


def layers(catalog):
    """Kahn's algorithm: groups of courses by prerequisite depth (level 0 = no prereqs)."""
    E = {k: {x for x in v if x in catalog} for k, v in edges(catalog).items()}
    indeg = {c: len(v) for c, v in E.items()}
    dep = dependents(catalog)
    q = deque(sorted(c for c, d in indeg.items() if d == 0))
    out, seen = [], 0
    while q:
        level = list(q)
        q.clear()
        out.append(level)
        seen += len(level)
        nxt = set()
        for u in level:
            for v in dep[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    nxt.add(v)
        q.extend(sorted(nxt))
    return out if seen == len(E) else None


def unlock_counts(catalog):
    """For each course: number of courses (transitively) that depend on it."""
    dep = dependents(catalog)
    res = {}
    for c in catalog:
        seen, st = set(), [c.code]
        while st:
            u = st.pop()
            for v in dep[u]:
                if v not in seen:
                    seen.add(v)
                    st.append(v)
        res[c.code] = len(seen)
    return res


def to_dot(catalog, student=None):
    lines = ["digraph prereqs {", "  rankdir=LR;", "  node [shape=box, style=rounded];"]
    for c in catalog:
        color = ""
        if student is not None and student.has_passed(c.code):
            color = ', style="rounded,filled", fillcolor="#c8e6c9"'
        lines.append(f'  "{c.code}" [label="{c.code}\\n{c.title}"{color}];')
    for c in catalog:
        for p in expr_codes(c.prereq):
            style = ' [style=dashed]' if isinstance(c.prereq, dict) and "any" in c.prereq else ""
            lines.append(f'  "{p}" -> "{c.code}"{style};')
        for q in c.coreq:
            lines.append(f'  "{q}" -> "{c.code}" [color=blue, label="coreq"];')
    lines.append("}")
    return "\n".join(lines)


def tree(catalog, code, student=None, indent="", seen=None):
    """ASCII prerequisite tree for one course."""
    c = catalog[code]
    mark = ""
    if student is not None:
        mark = "  [done]" if student.has_passed(code) else "  [todo]"
    lines = [f"{indent}{code} {c.title}{mark}"]
    expr = c.prereq

    def walk(e, ind, label=None):
        if e is None:
            return
        if isinstance(e, str):
            lines.extend(tree(catalog, e, student, ind).split("\n"))
            return
        kind = "all" if "all" in e else "any"
        lines.append(f"{ind}{'ALL of' if kind == 'all' else 'ANY one of'}:")
        for sub in e[kind]:
            walk(sub, ind + "  ")

    walk(expr, indent + "  ")
    return "\n".join(lines)
