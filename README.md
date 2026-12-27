# Course Prerequisite and Eligibility Advisor
**AD301 - AI Course Project (Title #19)** | Student: Sagar Maheshwari (AD24B1055) | Solo

An AI advisor that, given a course catalog and a student's record, (1) decides whether the
student may register for a course and **explains why or why not**, (2) generates the
**shortest semester-by-semester roadmap** to reach a target course, and (3) **recommends the
best course set** for the coming semester.

Pure Python 3 standard library. No API calls, no ML model: all reasoning is hand-written.

![Block diagram](docs/block_diagram.png)

## AI techniques used (syllabus: search / constraint satisfaction)
| Feature | Technique | File |
|---|---|---|
| Eligibility with explanation | Rule-based logical inference over AND/OR prerequisite expressions | `advisor/rules.py` |
| Catalog sanity | Graph search: DFS cycle detection, Kahn topological layers | `advisor/graph.py` |
| Which courses are needed (OR branches) | State-space search over alternatives | `planner.need_sets` |
| Semester roadmap | **CSP**: backtracking + MRV + forward checking, iterative deepening on #semesters | `advisor/csp.py`, `planner.plan` |
| Next-semester selection | Constraint-based **branch & bound** optimisation | `planner.recommend` |
| Evidence the heuristics matter | Benchmark: naive vs MRV vs MRV+FC (node counts) | `planner.benchmark` |

## Run
```
python3 main.py demo                              # full walkthrough
python3 main.py validate
python3 main.py check stu_b AD301                 # why is Student B not eligible?
python3 main.py eligible stu_a
python3 main.py plan stu_c AD401                  # shortest roadmap for a fresher
python3 main.py plan stu_a AD307 AD401 --max-credits 20
python3 main.py recommend stu_a --prefer AD308
python3 main.py tree AD401 --student stu_a        # prerequisite tree
python3 main.py graph --student stu_a > g.dot     # Graphviz (optional)
python3 main.py benchmark stu_c AD401 AD305 AD304 AD307 --max-credits 10
python3 -m unittest discover -s tests             # 23 tests
```

The application is a working, explainable AI-style academic advisor:

- rule-based eligibility decisions with human-readable blocking reasons
- constraint satisfaction planning with MRV and forward checking
- branch-and-bound next-semester optimization
- server and offline-browser modes using the same course data

## Web interface
```
python3 web/server.py          # then open http://localhost:8000
```
The page also works **without the server**: open `web/index.html` directly (it falls back to a built-in
JavaScript port of the engine; the page shows which mode it is in).
After editing `data/*.json` run `python3 web/build.py` to refresh that built-in copy.
Pick one of the 10 saved sample students, select a course, and see each eligibility rule, why it passes
or fails, and predefined steps to become eligible. The sample profiles cover AI & DS, CSE, and M&C.
Use **Add a student** to enter a name, branch, semester, and CGPA. The form then asks for a grade or
"Not taken" status for each catalog course that could have been offered before that semester. Added
profiles are saved in the current browser and can be selected in later visits.
The web app calls the Python engine through a small JSON API (`/api/check`, `/api/plan`,
`/api/recommend`). Standard library only.

## Data (important)
`data/catalog.json` is a **sample/illustrative catalog, not an official institute curriculum**,
and the grade scale in `advisor/models.py` is an assumption. To use real rules, edit the JSON;
no code change is needed. `data/students/*.json` contains 10 made-up demo profiles, not real student records.

## Rule format
Prerequisite: `null`, `"CS102"`, `{"all":[...]}`, `{"any":[...]}` (nestable).
Other fields: `credits, coreq, min_cgpa, min_semester, offered (odd/even/both), programs, core_for, slot, min_prereq_grade`.

## Known limitations
- Future CGPA cannot be predicted, so the planner only **warns** about CGPA thresholds.
- Plans assume every planned course is passed.
- Recommendation priority (courses unlocked, core status, preference) is a simple heuristic.
- Seat limits and instructor data are not modelled.
