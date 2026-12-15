"""Requirements engine for the CSE Master's planner.

Given the loaded courses and the personal :class:`~model.Config`, this module
computes, for every requirement category of the Studienreglement 2024, how the
plan currently stands and which problems would cost a semester if left
unaddressed. The encoded rules and their article references live in
``requirements.md``; the constants below mirror that document.

The engine reports two views per category:

- **earned** — only courses with status ``taken``;
- **projected** — everything in the plan (``taken`` + ``taking`` + ``planned``).

On top of the per-category tallies it runs the cross-cutting checks that are easy
to get wrong: the specialization composition rule (which forbids taking all five
units from the bachelor field), the Master's-thesis
admission gate, double-counting, the exactly-120 no-slack budget, the projected
final grade, and per-semester scheduling feasibility.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from model import (
    CASE_STUDIES,
    CORE,
    ELECTIVE,
    SCIENCE_IN_PERSPECTIVE,
    SPECIALIZATION,
    TERM_PROJECT,
    THESIS,
    Config,
    Course,
)


@dataclass(frozen=True)
class CategoryRule:
    """A single graduation requirement category (Art. 30)."""

    key: str
    name: str
    min_credits: float
    min_units: int  # 0 means "no explicit unit-count minimum"
    grade_weight: int  # per-unit weight in the final grade; 0 = not graded
    article: str


# Order matters: this is the display order on the dashboard.
CATEGORY_RULES: tuple[CategoryRule, ...] = (
    CategoryRule(CORE, "Core courses", 12, 2, 2, "Art. 30 / 26 Abs. 6"),
    CategoryRule(SPECIALIZATION, "Specialization", 18, 5, 1, "Art. 30 / 26 Abs. 7"),
    CategoryRule(ELECTIVE, "Electives", 12, 2, 1, "Art. 30 / 26 Abs. 8"),
    CategoryRule(CASE_STUDIES, "Case studies", 6, 2, 0, "Art. 27 Abs. 4"),
    CategoryRule(TERM_PROJECT, "Term project", 8, 1, 0, "Art. 28 / 30"),
    CategoryRule(SCIENCE_IN_PERSPECTIVE, "Science in Perspective", 2, 0, 0, "Art. 30 lit. d"),
    CategoryRule(THESIS, "Master's thesis", 30, 1, 4, "Art. 29 / 30"),
)

RULES_BY_KEY = {r.key: r for r in CATEGORY_RULES}

# Main-areas umbrella (Art. 30 Abs. 1 lit. a).
MAIN_AREAS_KEYS = (CORE, SPECIALIZATION, ELECTIVE)
MAIN_AREAS_MIN = 74
TOTAL_MIN = 120
TRANSCRIPT_MAX = 130  # Art. 31 Abs. 5
MAX_SPECIALIZATION_UNITS = 5  # Art. 30 Abs. 2 lit. b — extras spill into electives
NOMINAL_SEMESTER_CREDITS = 30  # Art. 6 Abs. 3 — full-time target per semester
SEMESTER_LOAD_WARN = 36  # soft cap before a semester is flagged as overloaded

# Severity levels for warnings.
ERROR = "error"
WARN = "warn"
INFO = "info"


@dataclass
class Warning_:
    """A single advisory message, with a severity and the article it stems from."""

    severity: str
    message: str
    article: str = ""


@dataclass
class CategoryStatus:
    """Computed standing for one requirement category."""

    rule: CategoryRule
    earned_credits: float = 0.0
    earned_units: int = 0
    projected_credits: float = 0.0
    projected_units: int = 0
    courses: list[Course] = field(default_factory=list)

    @property
    def credits_met(self) -> bool:
        return self.projected_credits >= self.rule.min_credits

    @property
    def units_met(self) -> bool:
        return self.projected_units >= self.rule.min_units

    @property
    def met(self) -> bool:
        return self.credits_met and self.units_met

    @property
    def credit_gap(self) -> float:
        return max(0.0, self.rule.min_credits - self.projected_credits)

    @property
    def unit_gap(self) -> int:
        return max(0, self.rule.min_units - self.projected_units)


@dataclass
class SpecializationStatus:
    """Standing of the specialization composition rule (Art. 26 Abs. 7 lit. c)."""

    by_field: dict[str, int]
    seminar_fields: list[str]  # fields in which a seminar is counted
    total_units: int
    option: str | None  # "A", "B", or None if undetermined/invalid
    valid: bool
    messages: list[str]


@dataclass
class Report:
    """The complete computed state of the plan, consumed by the template."""

    categories: list[CategoryStatus]
    specialization: SpecializationStatus
    warnings: list[Warning_]
    main_areas_projected: float
    main_areas_met: bool
    total_projected: float
    total_earned: float
    final_grade: float | None
    thesis_gate_ok: bool | None
    interested: list[Course]
    grade_items: list[tuple[Course, int]] = field(default_factory=list)
    grade_weight_done: int = 0
    grade_weight_total: int = 0

    def category(self, key: str) -> CategoryStatus:
        for c in self.categories:
            if c.rule.key == key:
                return c
        raise KeyError(key)


def _tally(courses: list[Course]) -> dict[str, CategoryStatus]:
    """Aggregate counted courses into per-category :class:`CategoryStatus`."""
    statuses = {r.key: CategoryStatus(rule=r) for r in CATEGORY_RULES}
    for c in courses:
        cat = c.counted_category
        if cat is None or cat not in statuses:
            continue
        st = statuses[cat]
        st.courses.append(c)
        if c.in_plan:
            st.projected_credits += c.credits
            st.projected_units += 1
        if c.done:
            st.earned_credits += c.credits
            st.earned_units += 1
    return statuses


def _check_specialization(courses: list[Course], config: Config) -> SpecializationStatus:
    """Validate the specialization block against Belegungsvariante 2.

    For an ETH BSc CSE graduate the regulations (Art. 26 Abs. 7 lit. c) allow two
    shapes for the five specialization units:

    - **Option A:** all five (incl. the seminar) from one field, *only if that
      field was not already taken in the bachelor's*;
    - **Option B:** three (incl. the seminar) from the bachelor field, plus two
      from one further field.

    Option A is unavailable for the configured bachelor field. Without a
    configured bachelor field only the single-field shape is checked. If the
    config names a master ``specialization``, units outside it (and outside the
    bachelor field) are flagged. This function classifies the current (possibly partial) selection
    and returns guidance rather than a hard pass/fail, because the plan is built
    up incrementally.
    """
    spec = [c for c in courses if c.in_plan and c.counted_category == SPECIALIZATION]
    by_field: dict[str, int] = dict(Counter(c.counted_field or "?" for c in spec))
    seminar_fields = [c.counted_field or "?" for c in spec if c.is_seminar]
    total = len(spec)
    bsc = config.bachelor_specialization
    fields = list(by_field)
    messages: list[str] = []
    option: str | None = None
    valid = True

    if total == 0:
        messages.append("No specialization courses assigned yet.")
        return SpecializationStatus(by_field, seminar_fields, total, None, True, messages)

    target = config.specialization
    if target:
        stray = [f for f in fields if f not in (target, bsc)]
        if stray:
            messages.append(
                f"Specialization units counted in {', '.join(stray)}, but the config "
                f"names '{target}' as your specialization."
            )

    if len(fields) == 1:
        only = fields[0]
        if bsc and only == bsc:
            option = "B"
            valid = False
            messages.append(
                f"All specialization units are in your bachelor field '{bsc}'. "
                f"Option A (5 from one field) is not allowed for a field taken in "
                f"the bachelor's. Use Option B: keep 3 here (incl. the seminar) and "
                f"add 2 units from a second field."
            )
        else:
            option = "A"
            messages.append(
                f"On track for Option A: all units from '{only}'"
                + (" (≠ bachelor field)." if bsc else ".")
            )
            if by_field[only] > MAX_SPECIALIZATION_UNITS:
                valid = False
                messages.append(
                    f"{by_field[only]} units assigned to '{only}', but at most "
                    f"{MAX_SPECIALIZATION_UNITS} count here — move extras to electives."
                )
    elif len(fields) == 2:
        option = "B"
        if not bsc:
            valid = False
            messages.append(
                f"Two fields used ({', '.join(fields)}). Option B (3 + 2) is only for "
                f"the field of your ETH BSc CSE — set bachelor_specialization in "
                f"config.toml, or keep all five units in one field (Option A)."
            )
        elif bsc not in fields:
            valid = False
            messages.append(
                f"Two fields used ({', '.join(fields)}) but neither is your bachelor "
                f"field '{bsc}'. Option B requires 3 units from '{bsc}' + 2 from one "
                f"other field. (Option A allows only a single field.)"
            )
        else:
            other = next(f for f in fields if f != bsc)
            messages.append(
                f"On track for Option B: '{bsc}' (bachelor) + '{other}'. "
                f"Target split is 3 (incl. seminar) from '{bsc}' and 2 from '{other}'."
            )
            if by_field[bsc] > 3 or by_field[other] > 2:
                messages.append(
                    f"Current split {bsc}={by_field[bsc]}, {other}={by_field[other]} "
                    f"exceeds the 3 + 2 target; only 3 + 2 will count — extras go to "
                    f"electives."
                )
    else:
        valid = False
        messages.append(
            f"Specialization units span {len(fields)} fields ({', '.join(fields)}). "
            f"Only one field (Option A) or two fields with a 3 + 2 split (Option B) "
            f"are permitted."
        )

    # Seminar requirement (one of the five must be a seminar).
    if total >= MAX_SPECIALIZATION_UNITS and not seminar_fields:
        valid = False
        messages.append("None of the specialization units is a seminar (one is required).")
    if option == "B" and seminar_fields and bsc not in seminar_fields and bsc in by_field:
        messages.append(
            f"For Option B the seminar must be among the 3 units from '{bsc}'."
        )

    return SpecializationStatus(by_field, seminar_fields, total, option, valid, messages)


def _check_thesis_gate(courses: list[Course], config: Config) -> tuple[bool | None, list[Warning_]]:
    """Check the Art. 29 thesis admission gate and its scheduling.

    Returns ``(ok, warnings)`` where *ok* is ``None`` if no thesis is in the plan.
    The gate requires, before the thesis: ≥2 core units, the 5 specialization
    units (incl. seminar), and the term project. When the thesis has a planned
    semester, prerequisites scheduled in the same or a later slot are flagged.
    """
    thesis = next((c for c in courses if c.in_plan and c.counted_category == THESIS), None)
    if thesis is None:
        return None, []

    t_idx = config.semester_index(thesis.planned_semester)

    def completed_before(cat: str) -> list[Course]:
        out = []
        for c in courses:
            if not c.in_plan or c.counted_category != cat:
                continue
            if c.done:
                out.append(c)
                continue
            c_idx = config.semester_index(c.planned_semester)
            if t_idx is not None and c_idx is not None and c_idx < t_idx:
                out.append(c)
        return out

    core_ok = len(completed_before(CORE)) >= 2
    spec_done = completed_before(SPECIALIZATION)
    spec_ok = len(spec_done) >= 5 and any(c.is_seminar for c in spec_done)
    project_ok = len(completed_before(TERM_PROJECT)) >= 1

    warnings: list[Warning_] = []
    if not (core_ok and spec_ok and project_ok):
        missing = []
        if not core_ok:
            missing.append("2 core courses")
        if not spec_ok:
            missing.append("5 specialization units incl. seminar")
        if not project_ok:
            missing.append("the term project")
        warnings.append(
            Warning_(
                WARN,
                "Thesis admission gate not yet satisfied by the schedule: "
                + ", ".join(missing)
                + " must be completed before the thesis "
                + (f"({thesis.planned_semester})." if thesis.planned_semester else "(no semester set)."),
                "Art. 29 Abs. 1",
            )
        )
    return (core_ok and spec_ok and project_ok), warnings


def _grade_items(courses: list[Course]) -> list[tuple[Course, int]]:
    """Graded, in-plan courses with their Art. 33 Abs. 4 weight (grade recorded)."""
    out = []
    for c in courses:
        if not c.in_plan or c.grade is None:
            continue
        rule = RULES_BY_KEY.get(c.counted_category) if c.counted_category else None
        if rule is not None and rule.grade_weight:
            out.append((c, rule.grade_weight))
    return out


def _grade_weight_total(courses: list[Course]) -> int:
    """Total weight once every planned graded unit has its grade (the seminar is ungraded)."""
    total = 0
    for c in courses:
        if not c.in_plan or not c.graded:
            continue
        rule = RULES_BY_KEY.get(c.counted_category) if c.counted_category else None
        if rule is not None:
            total += rule.grade_weight
    return total


def _final_grade(courses: list[Course]) -> float | None:
    """Projected final grade: weighted average over graded, in-plan courses.

    Uses the Art. 33 Abs. 4 weights (core 2, specialization 1, elective 1,
    thesis 4). Courses without a recorded grade are skipped, so the figure is a
    running projection over what is graded so far.
    """
    num = 0.0
    den = 0.0
    for c in courses:
        if not c.in_plan or c.grade is None:
            continue
        cat = c.counted_category
        rule = RULES_BY_KEY.get(cat) if cat else None
        if rule is None or rule.grade_weight == 0:
            continue
        num += c.grade * rule.grade_weight
        den += rule.grade_weight
    return round(num / den, 3) if den else None


def _scheduling_warnings(courses: list[Course], config: Config) -> list[Warning_]:
    """Flag courses planned in a semester whose season they are not offered in."""
    out: list[Warning_] = []
    for c in courses:
        if c.status != "planned" or not c.planned_semester:
            continue
        season = Config.semester_season(c.planned_semester)
        if c.semester and c.semester != "both" and c.semester != season:
            out.append(
                Warning_(
                    WARN,
                    f"{c.number} ({c.title}) is offered in {c.semester} but planned "
                    f"in {c.planned_semester} ({season}).",
                    "Art. 4 (Vorlesungsverzeichnis)",
                )
            )
        if config.semester_index(c.planned_semester) is None:
            out.append(
                Warning_(
                    INFO,
                    f"{c.number} planned in '{c.planned_semester}', which is not a "
                    f"slot in config.toml.",
                )
            )
    return out


def _semester_load_warnings(courses: list[Course], config: Config) -> list[Warning_]:
    """Flag semesters whose planned credit load exceeds the soft cap.

    The curriculum is designed around ~30 credits per semester (Art. 6 Abs. 3).
    A load above :data:`SEMESTER_LOAD_WARN` is almost certainly impractical, so
    we surface it rather than let an overloaded draft pass silently.
    """
    loads: dict[str, float] = {}
    for c in courses:
        if not c.in_plan or not c.planned_semester:
            continue
        loads[c.planned_semester] = loads.get(c.planned_semester, 0.0) + c.credits
    out: list[Warning_] = []
    for sem in config.semesters:
        load = loads.get(sem, 0.0)
        if load > SEMESTER_LOAD_WARN:
            out.append(
                Warning_(
                    WARN,
                    f"{sem} is overloaded: {load:g} cr planned (nominal "
                    f"{NOMINAL_SEMESTER_CREDITS}). Consider moving courses to another "
                    f"semester.",
                    "Art. 6 Abs. 3",
                )
            )
    return out


def _mutual_exclusion_warnings(courses: list[Course]) -> list[Warning_]:
    """Flag mutually exclusive course pairs where both contribute credits.

    The Guidelines 2024 list pairs of courses of which only one may contribute
    credits to the MSc CSE — for instance Advanced ML / Probabilistic AI, or
    Computer Vision / Image Analysis and Computer Vision. Each course names its
    partners in :attr:`Course.conflicts_with`; the relation is treated as
    undirected, so declaring it on a single side suffices, and a partner that is
    not itself in the plan is simply ignored.

    A conflict is only a problem once *both* members are counted toward a
    category (i.e. actually contributing credits). Two courses one merely keeps
    as candidates — like an undecided Advanced ML vs. Probabilistic AI — trip the
    warning precisely because both are planned and counted; resolving it means
    dropping one.
    """
    by_number = {c.number: c for c in courses}
    counted = {
        c.number for c in courses if c.in_plan and c.counted_category is not None
    }
    seen: set[frozenset[str]] = set()
    out: list[Warning_] = []
    for c in courses:
        for other_num in c.conflicts_with:
            pair = frozenset((c.number, other_num))
            if pair in seen:
                continue
            seen.add(pair)
            if c.number not in counted or other_num not in counted:
                continue
            other = by_number.get(other_num)
            other_title = other.title if other else other_num
            other_cr = f"{other.credits:g} cr" if other else "?"
            out.append(
                Warning_(
                    WARN,
                    f"{c.number} ({c.title}) and {other_num} ({other_title}) are "
                    f"mutually exclusive — only one may contribute credits to the MSc "
                    f"CSE, but both are counted in your plan ({c.credits:g} cr + "
                    f"{other_cr}). Drop one; until then the total is over-counted.",
                    "Guidelines 2024 (mutually exclusive courses)",
                )
            )
    return out


def build_report(courses: list[Course], config: Config) -> Report:
    """Run the full requirements analysis over the plan."""
    warnings: list[Warning_] = []

    # Data integrity first: validation problems and duplicate course numbers.
    for c in courses:
        for problem in c.validate():
            warnings.append(Warning_(ERROR, problem, "data"))
    dupes = [n for n, k in Counter(c.number for c in courses).items() if k > 1]
    for n in dupes:
        warnings.append(
            Warning_(ERROR, f"Course {n} appears more than once (no double counting — "
                     "Art. 31 Abs. 3).", "Art. 31 Abs. 3")
        )

    statuses = _tally(courses)
    category_list = [statuses[r.key] for r in CATEGORY_RULES]

    # Per-category shortfalls (informational while planning; the diploma needs all).
    for st in category_list:
        if st.rule.min_units and st.projected_units > 0 and not st.units_met:
            warnings.append(
                Warning_(
                    INFO,
                    f"{st.rule.name}: {st.projected_units}/{st.rule.min_units} units "
                    f"planned ({st.projected_credits:g}/{st.rule.min_credits:g} cr).",
                    st.rule.article,
                )
            )

    spec_status = _check_specialization(courses, config)
    for msg in spec_status.messages:
        sev = ERROR if not spec_status.valid else INFO
        warnings.append(Warning_(sev, "Specialization: " + msg, "Art. 26 Abs. 7 lit. c"))

    thesis_ok, thesis_warnings = _check_thesis_gate(courses, config)
    warnings.extend(thesis_warnings)
    warnings.extend(_scheduling_warnings(courses, config))
    warnings.extend(_semester_load_warnings(courses, config))
    warnings.extend(_mutual_exclusion_warnings(courses))

    main_areas = sum(statuses[k].projected_credits for k in MAIN_AREAS_KEYS)
    total_proj = sum(st.projected_credits for st in category_list)
    total_earned = sum(st.earned_credits for st in category_list)

    if main_areas < MAIN_AREAS_MIN:
        warnings.append(
            Warning_(
                INFO,
                f"Main areas (core + specialization + electives): "
                f"{main_areas:g}/{MAIN_AREAS_MIN} cr planned — top up the remainder "
                f"with electives.",
                "Art. 30 Abs. 1 lit. a",
            )
        )
    if total_proj > TRANSCRIPT_MAX:
        warnings.append(
            Warning_(
                WARN,
                f"Plan totals {total_proj:g} cr; at most {TRANSCRIPT_MAX} appear on the "
                f"transcript (Art. 31 Abs. 5).",
                "Art. 31 Abs. 5",
            )
        )

    interested = [c for c in courses if c.status == "interested"]

    # Surface a clear, friendly headline when everything checks out.
    return Report(
        categories=category_list,
        specialization=spec_status,
        warnings=warnings,
        main_areas_projected=main_areas,
        main_areas_met=main_areas >= MAIN_AREAS_MIN,
        total_projected=total_proj,
        total_earned=total_earned,
        final_grade=_final_grade(courses),
        thesis_gate_ok=thesis_ok,
        interested=interested,
        grade_items=_grade_items(courses),
        grade_weight_done=sum(w for _, w in _grade_items(courses)),
        grade_weight_total=_grade_weight_total(courses),
    )
