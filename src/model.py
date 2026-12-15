"""Data model for the CSE Master's course planner.

This module defines the in-memory representation of the planning data and the
loaders that read it from disk:

- :class:`Course` mirrors one course record: a ``[[courses]]`` entry of
  ``config.toml`` or a ``courses/<number>.toml`` file. It bundles the
  factual course metadata (sourced from the ETH course catalogue, VVZ) with the
  planning fields the user controls (status, the category the course is counted
  toward, the planned semester, …).
- :class:`Config` mirrors ``config.toml`` and captures the personal
  parameters of the study plan (master start, the bachelor and master
  specialization fields, the ordered list of semester slots).
- :func:`load_plan` reads both and returns ``(config, courses)``.

The category model deserves a note. A course can be *eligible* for several
requirement categories at once (e.g. a lecture listed both as a core course and,
for a different audience, as a specialization course). Eligibility is stored as a
list of category keys in :attr:`Course.eligible`. Specialization eligibility is
namespaced with the field, e.g. ``specialization:Physics``. The single category a
course is actually *counted toward* for the diploma is :attr:`Course.counted_as`;
it must be one of the eligible keys. This separation reflects the regulations:
credits may be counted only once (Art. 31 Abs. 3), so each course contributes to
exactly one category.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

# --- Requirement category keys (see requirements.md / Studienreglement Art. 30).
CORE = "core"
SPECIALIZATION = "specialization"
ELECTIVE = "elective"
CASE_STUDIES = "case_studies"
TERM_PROJECT = "term_project"
SCIENCE_IN_PERSPECTIVE = "science_in_perspective"
THESIS = "thesis"

CATEGORY_KEYS = frozenset(
    {
        CORE,
        SPECIALIZATION,
        ELECTIVE,
        CASE_STUDIES,
        TERM_PROJECT,
        SCIENCE_IN_PERSPECTIVE,
        THESIS,
    }
)

# --- Planning status values.
TAKEN = "taken"  # completed and graded/passed
TAKING = "taking"  # currently enrolled
PLANNED = "planned"  # scheduled for a future semester
INTERESTED = "interested"  # a candidate, not yet scheduled
TEACHING = "teaching"  # you are a teaching assistant: shown, never counted

STATUS_VALUES = frozenset({TAKEN, TAKING, PLANNED, INTERESTED, TEACHING})

# Statuses that contribute to the *projected* plan (everything you intend to do).
IN_PLAN = frozenset({TAKEN, TAKING, PLANNED})
# Statuses that are already *earned*.
DONE = frozenset({TAKEN})
# Statuses that occupy time in a semester's weekly schedule. Teaching (TA) duties
# appear there but never contribute credits or count as a taken course.
ON_SCHEDULE = IN_PLAN | {TEACHING}


def split_category(key: str) -> tuple[str, str | None]:
    """Split a (possibly namespaced) category key into ``(category, field)``.

    ``"specialization:Physics"`` becomes ``("specialization", "Physics")``;
    ``"core"`` becomes ``("core", None)``.
    """
    if ":" in key:
        cat, _, fld = key.partition(":")
        return cat, fld
    return key, None


@dataclass
class Course:
    """One course/learning unit in the plan, loaded from a TOML file.

    Attributes group into *facts* (from VVZ) and *planning* fields (user-set).
    Unknown-but-harmless fields in the TOML are ignored on load; missing required
    fields raise a clear error so agent-written data fails loudly, not silently.
    """

    # Identity & facts (from VVZ / catalogue).
    number: str
    title: str
    credits: float
    eligible: list[str]  # requirement category keys this course may count for
    url: str = ""
    lecturers: list[str] = field(default_factory=list)
    semester: str = ""  # "HS" | "FS" | "both"
    periodicity: str = ""  # "yearly" | "two-yearly" | "once"
    language: str = ""
    hours: str = ""  # e.g. "4V+2U"
    exam: str = ""  # "session" | "end-of-semester" | "graded-semester-performance"
    graded: bool = True  # True => grade; False => pass/fail
    is_seminar: bool = False
    abstract: str = ""
    prerequisites: str = ""
    notes: str = ""
    # Course numbers this unit is mutually exclusive with: only one of them may
    # contribute credits to the MSc CSE (Guidelines 2024 lists such pairs, e.g.
    # Advanced ML / Probabilistic AI). The relation is undirected — declaring it
    # on one side is enough — and a partner need not have its own file.
    conflicts_with: list[str] = field(default_factory=list)
    # VVZ number to look the course up by, when `number` is not one (e.g. the
    # Case Studies Seminar, renumbered every semester: a prefix like "401-3667").
    vvz_code: str = ""

    # Planning (user-controlled).
    status: str = INTERESTED
    counted_as: str = ""  # the single category key this counts toward
    planned_semester: str = ""  # e.g. "HS26"
    grade: float | None = None  # if taken and graded
    from_bachelor: bool = False  # carry-over from the BSc (Art. 26 Abs. 7 lit. d)

    # Provenance.
    source_file: str = ""
    # Problems found while assembling the record (e.g. facts missing from VVZ).
    load_problems: list[str] = field(default_factory=list)

    @property
    def counted_category(self) -> str | None:
        """The base category key (without field) this course is counted toward."""
        if not self.counted_as:
            return None
        return split_category(self.counted_as)[0]

    @property
    def counted_field(self) -> str | None:
        """The specialization field this course is counted toward, if any."""
        return split_category(self.counted_as)[1]

    @property
    def in_plan(self) -> bool:
        return self.status in IN_PLAN

    @property
    def done(self) -> bool:
        return self.status in DONE

    def validate(self) -> list[str]:
        """Return a list of human-readable problems with this record (empty = ok)."""
        problems: list[str] = list(self.load_problems)
        where = self.source_file or self.number
        if self.status not in STATUS_VALUES:
            problems.append(
                f"{where}: status '{self.status}' is not one of {sorted(STATUS_VALUES)}"
            )
        for key in self.eligible:
            cat, _ = split_category(key)
            if cat not in CATEGORY_KEYS:
                problems.append(f"{where}: eligible category '{key}' is unknown")
        if self.counted_as:
            cat, _ = split_category(self.counted_as)
            if cat not in CATEGORY_KEYS:
                problems.append(f"{where}: counted_as '{self.counted_as}' is unknown")
            elif self.counted_as not in self.eligible:
                problems.append(
                    f"{where}: counted_as '{self.counted_as}' is not in eligible "
                    f"{self.eligible}"
                )
        if self.counted_category == SPECIALIZATION and not self.counted_field:
            problems.append(
                f"{where}: specialization courses must specify a field, "
                "e.g. counted_as = 'specialization:Physics'"
            )
        if self.status == TEACHING:
            if self.counted_as:
                problems.append(
                    f"{where}: teaching-assistant courses never count toward the "
                    f"degree — remove counted_as '{self.counted_as}'"
                )
            if not self.planned_semester:
                problems.append(f"{where}: set planned_semester for the semester you teach")
        if self.done and self.graded and self.grade is None:
            problems.append(f"{where}: taken & graded but no grade recorded")
        return problems


COURSE_FIELDS = frozenset(Course.__dataclass_fields__)


def course_from_dict(raw: dict, source: str) -> Course:
    """Build a :class:`Course` from a TOML table, ignoring unknown keys."""
    data = {k: v for k, v in raw.items() if k in COURSE_FIELDS}
    data["source_file"] = source
    try:
        return Course(**data)
    except TypeError as exc:  # missing required field
        raise ValueError(f"{source}: {exc}") from None


def load_course(path: Path) -> Course:
    """Load one course from a TOML file, ignoring unknown keys."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return course_from_dict(raw, path.name)


def load_courses(directory: Path) -> list[Course]:
    """Load all ``*.toml`` course files in *directory* (skipping ``_``-prefixed)."""
    courses: list[Course] = []
    if not directory.is_dir():
        return courses
    for path in sorted(directory.glob("*.toml")):
        if path.name.startswith("_"):
            continue  # template / example files are ignored
        courses.append(load_course(path))
    return courses


@dataclass
class Config:
    """Personal study-plan parameters, loaded from ``config.toml``."""

    master_start: str  # e.g. "HS26"
    semesters: list[str]  # ordered slots, e.g. ["HS26", "FS27", "HS27", "FS28"]
    # Specialization field of an ETH BSc CSE ("" if none): constrains the
    # composition of the specialization block (Art. 26 Abs. 7 lit. c).
    bachelor_specialization: str = ""
    # Field you specialize in during the master (informational + checked).
    specialization: str = ""
    source_file: str = "config.toml"

    def semester_index(self, sem: str) -> int | None:
        """Index of a semester slot in the plan order, or ``None`` if unknown."""
        try:
            return self.semesters.index(sem)
        except ValueError:
            return None

    @staticmethod
    def semester_season(sem: str) -> str:
        """Return ``"HS"`` or ``"FS"`` for a slot label like ``"HS26"``."""
        return sem[:2]


def _config_from_raw(raw: dict, source: str) -> Config:
    missing = [k for k in ("master_start", "semesters") if k not in raw]
    if missing:
        raise ValueError(f"{source}: missing required key(s) {', '.join(missing)}")
    return Config(
        master_start=raw["master_start"],
        semesters=list(raw["semesters"]),
        bachelor_specialization=raw.get("bachelor_specialization", ""),
        specialization=raw.get("specialization", ""),
        source_file=source,
    )


def load_config(path: Path) -> Config:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return _config_from_raw(raw, path.name)


def find_config(root: Path) -> Path:
    """``config.toml`` if present, else the committed ``config.example.toml``."""
    own = root / "config.toml"
    if own.exists():
        return own
    example = root / "config.example.toml"
    if example.exists():
        print("note: no config.toml found, using config.example.toml "
              "(copy it to config.toml to make your own plan)")
        return example
    raise FileNotFoundError(f"no config.toml in {root} (start from config.example.toml)")


# Order in which a category is picked when a planned course gives no
# `counted_as`: your own specialization first, then the rest.
AUTO_COUNT_ORDER = (
    "core", "case_studies", "term_project", "science_in_perspective", "thesis", "elective",
)
SLOT_RE = re.compile(r"^(HS|FS)\d{2}$")

# Signature of the course-facts lookup: (number, vvz_code, slot) -> facts dict.
FactsLookup = Callable[[str, "str | None", "str | None"], dict]


def _normalize_entry(entry: dict, config: Config) -> dict:
    """Expand the short forms allowed in a config ``[[courses]]`` entry."""
    e = dict(entry)
    # `semester = "HS26"` is the semester you take it in.
    if SLOT_RE.match(str(e.get("semester", ""))):
        e.setdefault("planned_semester", e.pop("semester"))
    # `ta = true` → teaching-assistant duty.
    if e.pop("ta", False):
        e["status"] = TEACHING
    # `counted_as = "specialization"` → your configured field.
    if e.get("counted_as") == SPECIALIZATION and config.specialization:
        e["counted_as"] = f"{SPECIALIZATION}:{config.specialization}"
    return e


def _auto_counted_as(data: dict, config: Config) -> str:
    eligible = data.get("eligible", [])
    own = f"{SPECIALIZATION}:{config.specialization}" if config.specialization else ""
    if own and own in eligible:
        return own
    for key in AUTO_COUNT_ORDER:
        if key in eligible:
            return key
    return eligible[0] if len(eligible) == 1 else ""


def load_plan(root: Path, lookup: FactsLookup | None = None) -> tuple[Config, list[Course]]:
    """Load the config and every course.

    A course is assembled from up to three layers, later ones winning:

    1. facts from the course catalogue (*lookup*, i.e. VVZ) — only fetched
       when title, credits or eligibility are not given otherwise;
    2. ``courses/<number>.toml``, if that file exists;
    3. the course's ``[[courses]]`` entry in the config.

    So a config entry can be as short as ``number`` + ``semester`` + ``status``.
    """
    path = find_config(root)
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    config = _config_from_raw(raw, path.name)

    files: dict[str, tuple[dict, str]] = {}
    courses_dir = root / "courses"
    if courses_dir.is_dir():
        for f in sorted(courses_dir.glob("*.toml")):
            if f.name.startswith("_"):
                continue
            data = tomllib.loads(f.read_text(encoding="utf-8"))
            files[str(data.get("number", f.stem))] = (data, f.name)

    entries: list[tuple[dict, str]] = []
    seen: set[str] = set()
    for i, entry in enumerate(raw.get("courses", [])):
        number = str(entry.get("number", ""))
        where = f"{path.name}[{number or i + 1}]"
        if not number:
            raise ValueError(f"{where}: a course needs a `number`")
        if number in seen:
            raise ValueError(f"{where}: course {number} is listed twice in {path.name}")
        seen.add(number)
        entries.append((_normalize_entry(entry, config), where))
    for number, (data, name) in files.items():
        if number not in seen:
            entries.append((data, name))

    courses: list[Course] = []
    for entry, where in entries:
        number = str(entry["number"])
        file_data, file_name = files.get(number, ({}, ""))
        data = {**file_data, **entry}
        problems: list[str] = []
        if any(k not in data for k in ("title", "credits", "eligible")) and lookup:
            facts = lookup(number, data.get("vvz_code") or None, data.get("planned_semester"))
            data = {**facts, **data}
        missing = [k for k in ("title", "credits", "eligible") if k not in data]
        if missing:
            problems.append(
                f"{where}: {', '.join(missing)} not found in VVZ — add them to the entry"
            )
            data.setdefault("title", number)
            data.setdefault("credits", 0)
            data.setdefault("eligible", [])
        if (not missing and not data["eligible"] and data.get("status") in IN_PLAN
                and not data.get("counted_as")):
            problems.append(
                f"{where}: VVZ doesn't list {number} for the CSE Master — set `eligible` "
                f"(and `counted_as`) in the entry if it counts anyway"
            )
        if data.get("status") == TEACHING:
            data["eligible"], data["counted_as"] = [], ""
        elif "counted_as" not in data and data.get("status", INTERESTED) in IN_PLAN:
            data["counted_as"] = _auto_counted_as(data, config)
        source = where
        if file_name and where != file_name:
            source = f"{where} + courses/{file_name}"
        course = course_from_dict(data, source)
        course.load_problems = problems
        courses.append(course)
    return config, courses
