"""Course facts from the ETH course catalogue (VVZ), with an on-disk cache.

The config only needs a course *number* plus planning fields (semester,
status, TA, …). This module fills in the rest from the unit's VVZ page: title,
credits, lecturers, periodicity, language, hours, exam type, abstract,
prerequisites, URL, whether it is a seminar, and — most importantly — the MSc
CSE categories it may count toward (``eligible``), read from the page's
*Offered in* table:

======================================  =====================================
Section under "Computational Science    eligible
and Engineering Master"
======================================  =====================================
``Core Courses``                        ``core`` (+ ``elective``)
``<Field>`` (e.g. ``Chemistry``)        ``specialization:<Field>`` (+ ``elective``)
``Electives``                           ``elective``
``Case Studies …``                      ``case_studies``
programme "Science in Perspective"      ``science_in_perspective``
======================================  =====================================

Facts are cached as JSON in ``data/vvz/courses/<number>.json``. ``make``
fetches missing ones, ``make vvz`` refreshes them, ``make offline`` uses only
the cache. Nothing here raises into the build: problems come back as a
``message`` in the facts.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from vvz import (
    COURSE_CODE_RE,
    VVZClient,
    VVZError,
    _section_table,
    parse_html,
    parse_unit,
    semkez,
    unit_url,
)

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "vvz" / "courses"
FACTS_VERSION = 1

CSE_MASTER = "Computational Science and Engineering Master"
SIP_PROGRAMME = "Science in Perspective"

# Specialization fields of the MSc CSE (Guidelines 2024); a CSE-Master section
# with one of these names is a specialization listing.
FIELDS = (
    "Physics of the Atmosphere", "Physics", "Robotics", "Geophysics",
    "Systems and Control", "Fluid Dynamics", "Electromagnetics", "Biology",
    "Chemistry", "Computational Finance", "Astrophysics",
)

# Checked in order: "ungraded …" contains "graded …".
EXAM_TYPES = (
    ("ungraded semester performance", "ungraded-semester-performance"),
    ("graded semester performance", "graded-semester-performance"),
    ("session examination", "session"),
    ("end-of-semester examination", "end-of-semester"),
)


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #

def _kv_rows(table) -> dict[str, str]:
    out: dict[str, str] = {}
    if table is None:
        return out
    for tr in table.rows():
        cells = tr.cells()
        if len(cells) >= 2 and cells[0].tag == "td":
            key = cells[0].clean()
            if key and key not in out:
                out[key] = " ".join(cells[1].text("\n").split())
    return out


def _info_table(doc) -> dict[str, str]:
    """The key/value table right under the heading (Semester, Lecturers, …)."""
    for table in doc.iter("table"):
        rows = _kv_rows(table)
        if "Lecturers" in rows or "Periodicity" in rows:
            return rows
    return {}


def eligible_from_offered(rows: list[tuple[str, str]]) -> list[str]:
    """MSc CSE categories from ``(programme, section)`` rows of *Offered in*."""
    cats: list[str] = []

    def add(key: str) -> None:
        if key not in cats:
            cats.append(key)

    for programme, section in rows:
        section = re.sub(r"\s*\(continued\)\s*$", "", section).strip()
        if programme.startswith(SIP_PROGRAMME):
            add("science_in_perspective")
        if programme != CSE_MASTER:
            continue
        low = section.lower()
        if low.startswith("core course"):
            add("core")
        elif section in FIELDS:
            add(f"specialization:{section}")
        elif low.startswith("case stud"):
            add("case_studies")
        elif low.startswith("elective"):
            add("elective")
    # Core and specialization units may also be counted as electives
    # (Art. 30 Abs. 2 lit. b; Guidelines §3.4).
    if any(c == "core" or c.startswith("specialization:") for c in cats):
        add("elective")
    return cats


def parse_facts(html: str) -> dict:
    """Course facts from a learning-unit page (``ansicht=ALLE``)."""
    doc = parse_html(html)
    h1 = doc.find("h1")
    heading = " ".join(h1.clean().split()) if h1 else ""
    m = re.match(r"(\d{3}-\d{4}-\d{2}[A-Z]{1,3})\s+(.*)", heading)
    title = m.group(2) if m else heading

    info = _info_table(doc)
    catalogue = _kv_rows(_section_table(doc, "Catalogue data"))
    assessment = _kv_rows(_section_table(doc, "Performance assessment"))
    unit = parse_unit(html)

    facts: dict = {"title": title}
    credits = re.search(r"([\d.]+)\s*credit", assessment.get("ECTS credits", ""))
    if credits:
        val = float(credits.group(1))
        facts["credits"] = int(val) if val.is_integer() else val
    if info.get("Lecturers"):
        facts["lecturers"] = [s.strip() for s in info["Lecturers"].split(",") if s.strip()]
    period = info.get("Periodicity", "").lower()
    if "two-yearly" in period or "every two" in period:
        facts["periodicity"] = "two-yearly"
    elif "yearly" in period:
        facts["periodicity"] = "yearly"
    elif "once" in period:
        facts["periodicity"] = "once"
    if info.get("Language of instruction"):
        facts["language"] = info["Language of instruction"]
    hours = [f"{p['hours'].replace('hrs', '').strip()}{p['type']}" for p in unit["parts"] if p["hours"]]
    if hours:
        facts["hours"] = "+".join(hours)
    exam = assessment.get("Type", "").lower()
    for label, key in EXAM_TYPES:
        if label in exam:
            facts["exam"] = key
            break
    grading = assessment.get("Grading scale", "").lower()
    if "pass" in grading or "ungraded" in exam:
        facts["graded"] = False
    if catalogue.get("Abstract"):
        facts["abstract"] = catalogue["Abstract"]
    if catalogue.get("Prerequisites / Notice"):
        facts["prerequisites"] = catalogue["Prerequisites / Notice"]

    offered: list[tuple[str, str]] = []
    table = _section_table(doc, "Offered in")
    if table is not None:
        for tr in table.rows():
            cells = tr.cells()
            if len(cells) >= 2 and cells[0].tag == "td":
                offered.append((cells[0].clean(), cells[1].clean()))
    facts["eligible"] = eligible_from_offered(offered)
    types = {p["type"] for p in unit["parts"]}
    facts["is_seminar"] = types == {"S"} and any(
        e.startswith("specialization:") for e in facts["eligible"]
    )
    return facts


# --------------------------------------------------------------------------- #
# Fetch + cache
# --------------------------------------------------------------------------- #

def _candidate_semesters(published: dict[str, str], slot: str | None) -> list[str]:
    """Semesters to try, best first: the planned one, then the most recent of
    the same season, then the rest (newest first)."""
    keys = sorted(published, reverse=True)
    want = ""
    if slot:
        try:
            want = semkez(slot)
        except ValueError:
            pass
    order: list[str] = [want] if want in published else []
    for season in (want[-1:] or "W", "S" if want.endswith("W") else "W"):
        latest = next((k for k in keys if k.endswith(season) and k not in order), None)
        if latest:
            order.append(latest)
    order += [k for k in keys if k not in order]
    return order[:5]


def fetch_facts(code: str, slot: str | None, client: VVZClient) -> dict:
    published = client.semesters()
    if not published:
        raise VVZError("could not read the list of published semesters")
    for key in _candidate_semesters(published, slot):
        hit = client.find_unit(code, key)
        if hit is None:
            continue
        html = client.get(
            "lerneinheit.view", lerneinheitId=hit["lerneinheit_id"],
            semkez=key, ansicht="ALLE", lang="en",
        )
        facts = parse_facts(html)
        facts["url"] = unit_url(hit["lerneinheit_id"], key)
        # Season it was found in. The planned season is tried first, so this
        # differs only when the course is not offered then.
        facts["semester"] = "HS" if key.endswith("W") else "FS"
        return {"found": True, "semkez": key, "facts": facts}
    return {"found": False, "message": f"{code} was not found in the recent VVZ semesters."}


class Catalog:
    """Cached course facts; one instance per build."""

    def __init__(self, cache_dir: Path = CACHE_DIR, offline: bool | None = None,
                 refresh: bool | None = None):
        self.cache_dir = cache_dir
        self.offline = os.environ.get("VVZ_OFFLINE") == "1" if offline is None else offline
        self.refresh = os.environ.get("VVZ_REFRESH") == "1" if refresh is None else refresh
        self._client: VVZClient | None = None
        self._down = False  # VVZ unreachable: stop trying for this build
        self.messages: list[str] = []

    def _path(self, number: str) -> Path:
        return self.cache_dir / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', number)}.json"

    def lookup(self, number: str, code: str | None = None, slot: str | None = None) -> dict:
        """Facts for course *number* (looked up in VVZ by *code*, default the
        number). Returns ``{}`` if unknown."""
        code = code or number
        if not COURSE_CODE_RE.match(code) and not re.fullmatch(r"\d{3}-\d{4}", code):
            return {}
        path = self._path(number)
        cached = None
        if path.exists():
            try:
                cached = json.loads(path.read_text(encoding="utf-8"))
                if cached.get("version") != FACTS_VERSION:
                    cached = None
            except (OSError, ValueError):
                cached = None
        if cached and (self.offline or not self.refresh):
            if not cached.get("found"):
                self.messages.append(f"{number}: {cached.get('message')} (`make vvz` retries)")
            return cached.get("facts", {})
        if self.offline or self._down:
            if not cached:
                self.messages.append(f"{number}: no cached VVZ facts (offline build).")
            return cached.get("facts", {}) if cached else {}
        try:
            self._client = self._client or VVZClient()
            result = fetch_facts(code, slot, self._client)
        except VVZError as e:
            self._down = True
            self.messages.append(f"VVZ unreachable, using cached course facts only ({e}).")
            return cached.get("facts", {}) if cached else {}
        if not result["found"]:
            self.messages.append(f"{number}: {result['message']}")
        result.update(version=FACTS_VERSION, code=code,
                      fetched=datetime.now().isoformat(timespec="seconds"))
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        return result.get("facts", {})
