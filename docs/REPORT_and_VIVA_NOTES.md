# Report and viva notes

## 1. Problem
Students often cannot tell if they may register for a course, what blocks them, or which
courses to take in which semester. Rules are interlinked (AND/OR prerequisites, minimum
grades, CGPA, odd/even offering, credit limits, timetable slots).

## 2. Design (see block diagram)
Input (catalog + student + query) -> knowledge representation/validation -> reasoning engine
(three modules) -> output.

## 3. Algorithms in plain words
**Eligibility (rules.py).** A course is eligible only if every rule passes. Prerequisites are a
recursive AND/OR tree evaluated against the student's passed courses. Each rule returns a
message, so failures are explained.

**Catalog validation (graph.py).** DFS with three colours (white/grey/black) finds a prerequisite
cycle (a back edge to a grey node). Kahn's algorithm gives topological levels.

**Roadmap as a CSP (planner.py, csp.py).**
- Variables: each needed course. Domain: semesters where it is offered, allowed for the program,
  and >= its minimum semester.
- Constraints: prerequisite earlier than course (exact AND/OR), co-requisite same or earlier,
  credits per semester <= cap, two courses with the same slot not in one semester.
- Search: backtracking. MRV picks the variable with the fewest remaining values (fail-first).
  Forward checking removes values from other variables' domains after each assignment and stops
  as soon as a domain becomes empty.
- Shortest plan: try horizon H = 1, 2, 3, ... (iterative deepening). The first H with a solution
  is minimal.
- OR prerequisites: `need_sets` enumerates the alternative course sets (cheapest first) because
  the choice changes which courses must be scheduled.

**Recommendation.** Candidates = eligible courses. Choose a subset with credits in [min,max],
no slot clash, co-requisites satisfied, maximising priority = 2 x (courses unlocked) +
0.1 x credits + 5 if core for program + 10 if preferred. Branch & bound prunes using an upper
bound (current score + sum of remaining priorities). Tested against brute force.

## 4. Results (from `python3 main.py demo`)
- Student B is refused AD301 for three explained reasons (semester, CGPA, missing CS201).
- A fresher reaches the Capstone (AD401) in 7 semesters, the minimum since AD401 opens in
  semester 7.
- Benchmark (4 targets, 10-credit cap, 15 courses): naive 270 nodes, MRV 38, MRV+FC 15 for the
  optimal horizon. Note: at the infeasible horizon MRV (4) beat MRV+FC (7) here; FC does extra
  work per node, so it is not always fewer. Report this honestly.

## 5. Likely viva questions
- *Why CSP?* Timetabling-style problem: discrete variables, finite domains, constraints.
- *Why is MRV good?* Fail-first: tackles the most constrained variable, exposing dead ends early.
- *Complexity?* Worst case exponential (d^n); heuristics reduce the average case.
- *Is the plan optimal?* Minimal in number of semesters (iterative deepening); not optimised for
  anything else (e.g. workload balance).
- *Why not ML?* The task is rule-and-constraint based; learning would add nothing and lose
  explainability.
- *Limitations?* See README.
