"""Builds web/index.html = index.src.html + embedded catalog/students + JS engine (offline fallback).
Run again after editing data/*.json:   python3 web/build.py"""
import glob, json, os, sys
from dataclasses import asdict
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from advisor.models import load_catalog, load_students
cat = load_catalog(os.path.join(ROOT, "data", "catalog.json"))
studs = [s for p in sorted(glob.glob(os.path.join(ROOT, "data", "students", "*.json")))
         for s in load_students(p)]
studs.sort(key=lambda student: student.id)
data = {"name": cat.meta.get("name", ""), "courses": [asdict(c) for c in cat],
        "students": [{"id": s.id, "name": s.name, "program": s.program, "semester": s.next_semester,
                      "cgpa": s.cgpa, "grades": s.grades, "batch": s.batch or "Legacy"} for s in studs]}
t = open(os.path.join(HERE, "index.src.html"), encoding="utf-8").read()
t = t.replace("/*__DATA__*/", "const DATA=" + json.dumps(data) + ";")
t = t.replace("/*__ENGINE__*/", open(os.path.join(HERE, "engine.js"), encoding="utf-8").read())
open(os.path.join(HERE, "index.html"), "w", encoding="utf-8").write(t)
print("built web/index.html")
