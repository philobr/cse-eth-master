"""Data for the dashboard's *Schedule* tab.

Joins three sources per semester slot of the plan:

- the planned courses of that slot (status taking/planned/teaching);
- their VVZ timetables (:mod:`vvz`, cached in ``data/vvz/``);
- the ETH academic calendar (:mod:`academic`, cached in ``data/calendar.json``)
  — lecture period and lecture-free days, used for the ICS export.

The browser does the rest (layout, overlap detection, exercise-group choice,
ICS generation) in ``static/schedule.js``, so the payload is plain JSON.
"""

from __future__ import annotations

import os
import tomllib
from datetime import date
from pathlib import Path

from academic import load_calendar
from model import ON_SCHEDULE, TEACHING, Config, Course
from vvz import COURSE_CODE_RE, load_semester, semester_name, semkez

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "vvz"


def vvz_code(course: Course) -> str | None:
    """The number to look the course up by in VVZ, or ``None`` if it has none."""
    if course.vvz_code:
        return course.vvz_code
    return course.number if COURSE_CODE_RE.match(course.number) else None


def planned_codes(courses: list[Course], slot: str) -> dict[str, str]:
    """``{course number: VVZ code}`` for the in-plan courses of *slot*."""
    return {
        c.number: code
        for c in courses
        if c.status in ON_SCHEDULE and c.planned_semester == slot and (code := vvz_code(c))
    }


def build_schedule(
    config: Config,
    courses: list[Course],
    *,
    offline: bool | None = None,
    refresh: bool | None = None,
) -> dict:
    """Payload for the Schedule tab: one entry per semester slot of the plan.

    ``offline`` / ``refresh`` default to the ``VVZ_OFFLINE`` / ``VVZ_REFRESH``
    environment variables (``make offline`` / ``make vvz``).
    """
    if offline is None:
        offline = os.environ.get("VVZ_OFFLINE") == "1"
    if refresh is None:
        refresh = os.environ.get("VVZ_REFRESH") == "1"
    calendar, calendar_message = load_calendar(config.semesters, offline=offline, refresh=refresh)
    semesters = []
    for slot in config.semesters:
        in_slot = [c for c in courses if c.status in ON_SCHEDULE and c.planned_semester == slot]
        codes = planned_codes(courses, slot)
        entry = {
            "slot": slot,
            "semkez": semkez(slot),
            "name": semester_name(slot),
            "calendar": calendar.get(slot),
            "courses": [
                {
                    "number": c.number,
                    "title": c.title,
                    "status": c.status,
                    "category": "teaching" if c.status == TEACHING else (c.counted_category or ""),
                    "teaching": c.status == TEACHING,
                    "counted_as": c.counted_as,
                    "vvz_code": codes.get(c.number),
                }
                for c in in_slot
            ],
        }
        if not codes:
            entry.update(available=None, no_timetable=True, units={}, message=(
                "No course with a VVZ timetable is planned in this semester."
                if in_slot else "No courses planned in this semester."
            ))
        else:
            data = load_semester(slot, codes, CACHE_DIR, refresh=refresh, offline=offline)
            entry.update(
                available=data.get("available"),
                units=data.get("units", {}),
                message=data.get("message", ""),
                fetched=data.get("fetched"),
            )
        semesters.append(entry)
    return {"semesters": semesters, "calendar_message": calendar_message}
