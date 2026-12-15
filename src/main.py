"""Build the static CSE Master's planning dashboard.

Loads the personal config (``config.toml``, incl. its course list) and any
``courses/*.toml`` records, runs the requirements
engine, and renders a single self-contained HTML page into ``build/``. A tiny Python +
Jinja2 generator, served with ``python -m http.server``.

Run via the makefile (``make`` / ``make serve``), or directly:

    python src/main.py
"""

from __future__ import annotations

import hashlib
import shutil
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

import json

from catalog import Catalog
from model import IN_PLAN, TEACHING, load_plan
from requirements import ERROR, WARN, build_report
from schedule import build_schedule

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"
BUILD_DIR = ROOT / "build"

# Display order of statuses in the course table.
STATUS_ORDER = {"taking": 0, "planned": 1, "teaching": 2, "taken": 3, "interested": 4}


def asset_version() -> str:
    """Short hash of the static files, appended to their URLs so browsers never
    show a stale stylesheet/script from an earlier build."""
    h = hashlib.sha1()
    for p in sorted(STATIC_DIR.rglob("*")) if STATIC_DIR.exists() else []:
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


def main() -> None:
    catalog = Catalog()
    config, courses = load_plan(ROOT, catalog.lookup)
    for msg in catalog.messages:
        print(f"  catalogue: {msg}")
    report = build_report(courses, config)
    schedule = build_schedule(config, courses)
    # Embedded in a <script type="application/json">; escape "</" so no value can
    # close the tag early.
    schedule_json = json.dumps(schedule, ensure_ascii=False).replace("</", "<\\/")

    # Group in-plan courses by semester slot for the timeline.
    by_semester: dict[str, list] = {sem: [] for sem in config.semesters}
    unscheduled = []
    # Teaching-assistant duties: shown per semester, never in the credit sums.
    teaching_by_semester: dict[str, list] = {sem: [] for sem in config.semesters}
    for c in courses:
        if c.status == TEACHING and c.planned_semester in teaching_by_semester:
            teaching_by_semester[c.planned_semester].append(c)
    for c in courses:
        if c.status not in IN_PLAN:
            continue
        if c.planned_semester in by_semester:
            by_semester[c.planned_semester].append(c)
        else:
            unscheduled.append(c)

    table_courses = sorted(
        courses,
        key=lambda c: (STATUS_ORDER.get(c.status, 9), c.planned_semester, c.number),
    )

    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html"]),
    )
    template = env.get_template("index.html.jinja")
    html = template.render(
        config=config,
        report=report,
        courses=table_courses,
        by_semester=by_semester,
        unscheduled=unscheduled,
        teaching_by_semester=teaching_by_semester,
        n_errors=sum(1 for w in report.warnings if w.severity == ERROR),
        n_warnings=sum(1 for w in report.warnings if w.severity == WARN),
        generated=date.today().isoformat(),
        schedule_json=schedule_json,
        asset_v=asset_version(),
    )

    BUILD_DIR.mkdir(exist_ok=True)
    (BUILD_DIR / "index.html").write_text(html, encoding="utf-8")
    if STATIC_DIR.exists():
        shutil.copytree(STATIC_DIR, BUILD_DIR / "static", dirs_exist_ok=True)

    for sem in schedule["semesters"]:
        units = sem.get("units", {})
        found = sum(1 for u in units.values() if u.get("found"))
        if sem.get("available"):
            state = f"VVZ published, {found}/{len(units)} courses with timetable"
        else:
            state = sem.get("message") or "no VVZ data"
        cal = sem.get("calendar") or {}
        if cal:
            state = state.rstrip(".") + f"; lectures {cal['classes_start']} – {cal['classes_end']} ({cal['status']})"
        print(f"  schedule {sem['slot']}: {state}")
    if schedule.get("calendar_message"):
        print(f"  calendar: {schedule['calendar_message']}")

    print(
        f"Built dashboard: {len(courses)} courses, "
        f"{report.total_projected:g}/120 cr planned, "
        f"{sum(1 for w in report.warnings if w.severity == ERROR)} errors, "
        f"{sum(1 for w in report.warnings if w.severity == WARN)} warnings."
    )


if __name__ == "__main__":
    main()
