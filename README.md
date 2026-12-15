# ETH MSc CSE planner

A planner for the Master's in **Computational Science and Engineering (CSE)** at
ETH Zürich (German: *Rechnergestützte Wissenschaften*, D-MATH) under the
**Studienreglement 2024**. You describe your plan in one config file: when you
start, your specialization, and the courses you take, plan or are interested in.
The planner checks it against the graduation requirements and builds a dashboard
with a weekly timetable from the ETH course catalogue (VVZ).

## Quick start

```bash
git clone <this repo> && cd <repo>
nix develop -c make serve     # first run creates config.toml; serves http://localhost:8000
```

Without Nix you need Python ≥ 3.11 (for `tomllib`) and Jinja2, so not the
macOS system `python3` from the Xcode command-line tools:

```bash
python3.13 -m venv venv && source venv/bin/activate
pip install jinja2
make serve
```

On its first run `make` copies [`config.example.toml`](config.example.toml) to
`config.toml`, which shows a demo plan. Edit `config.toml` to make it yours.
It's git-ignored, so your plan never ends up in the repo.

| Command | What it does |
| --- | --- |
| `make` | build `build/index.html` (fetches missing course facts, timetables and semester dates) |
| `make serve` | build, then serve the dashboard locally |
| `make offline` | build from the caches only, no network |
| `make vvz` | re-fetch course facts, timetables and semester dates, then build |
| `make test` | run the tests |
| `nix build` | render the dashboard into `result/` |

## Configuration

Everything goes in `config.toml`: a few plan settings, then one short
`[[courses]]` entry per course. You only write what VVZ can't know: which
semester, your status, whether you're a TA. Title, credits, lecturers and exam
type come from the ETH course catalogue (VVZ), and so do the categories the
course may count toward.

```toml
master_start = "HS26"
semesters = ["HS26", "FS27", "HS27", "FS28"]   # ordered semester slots
specialization = "Physics"                     # your master field
bachelor_specialization = ""                   # your ETH BSc CSE field, or ""

[[courses]]
number = "401-4656-21L"     # VVZ number
semester = "HS26"
status = "taking"           # planned | taking | taken | interested
counted_as = "core"         # optional, see below

[[courses]]
number = "402-0205-00L"
semester = "HS26"
status = "planned"          # counts toward your specialization by default

[[courses]]
number = "263-0007-00L"
semester = "FS27"
status = "taken"
grade = 5.5

[[courses]]
number = "252-0237-00L"
semester = "HS27"
ta = true                   # teaching assistant: shown, never counted
```

**Plan settings**

| Key | Required | Meaning |
| --- | :---: | --- |
| `master_start` | ✓ | First semester, e.g. `"HS26"` (HS = autumn, FS = spring). |
| `semesters` | ✓ | Ordered semester slots of the plan. |
| `specialization` | | Your master field; planned courses listed for it count there by default, and units in other fields are flagged. |
| `bachelor_specialization` | | Your ETH BSc CSE field. It decides which specialization layout (Option A / B) is allowed. |

**Course entries**

| Key | Meaning |
| --- | --- |
| `number` | VVZ number, e.g. `"401-4656-21L"` (required). |
| `semester` | The semester you take it, e.g. `"HS26"`. |
| `status` | `planned`, `taking`, `taken` or `interested` (default). |
| `ta` | `true` if you're a teaching assistant: it shows in the timeline and schedule but never counts. |
| `counted_as` | The one category it counts toward: `core`, `specialization` (your field), `elective`, `case_studies`, `term_project`, `science_in_perspective`, `thesis`. If you leave it out, it's your specialization when VVZ lists the course there, then core, …, elective. |
| `grade` | Once taken, e.g. `5.25`. |

**Where course facts come from.** For each entry, the planner reads the unit's
VVZ page in the planned semester. If that semester isn't published yet, it
uses the most recent one. The facts are cached in `data/vvz/courses/`. Any
fact can be overridden in the entry itself (`title`, `credits`, `eligible`, …),
or in a file `courses/<number>.toml`. Items without a VVZ unit of their own
(Case Studies, the term project, the thesis) spell out `title`, `credits` and
`eligible`, as in [`config.example.toml`](config.example.toml). All fields are
documented in [`courses/SCHEMA.md`](courses/SCHEMA.md).

## What the dashboard shows

- **Plan tab:** progress per requirement category (credits **and** unit
  counts), the specialization composition check, a semester timeline, a
  filterable course table, and a warnings panel. Warnings cover the bachelor-field
  rule, the thesis admission gate, scheduling clashes and the exactly-120 credit
  budget.
- **Schedule tab:** a weekly timetable per semester, built from VVZ.
  - Timetables are cached in `data/vvz/<semkez>.json`. Network problems never
    break the build. If the VVZ for a semester isn't published yet, the tab
    says so.
  - Overlaps are laid out side by side and outlined in red.
  - Exercise sessions (`G-01`, …) are drawn dashed until you pick one. Your
    choices are remembered in the browser.
  - Teaching-assistant duties (`status = "teaching"`) appear in pink with a *TA*
    tag and never count toward credits.
  - **Export .ics** writes recurring events for the lecture period and skips
    days without classes. Both come from the
    [ETH academic calendar](https://ethz.ch/staffnet/en/news-and-events/academic-calendar.html):
    `make` fetches the dates for the semesters in `config.toml` and caches them
    in `data/calendar.json`. Semesters ETH hasn't published yet use the usual
    pattern (autumn weeks 38–51, spring weeks 8–22), marked as estimated.

## Programme structure (120 ECTS)

| Category | Min. ECTS | Notes |
| --- | --- | --- |
| **Main areas** | **≥74** | sum of the three rows below, topped up with electives |
| – Core courses | ≥12 | two core courses |
| – Field of specialization | 18 | four lectures + a seminar |
| – Elective courses | ≥12 | at least two courses; also absorbs the top-up to 74 |
| **Case studies seminar** | 6 | attend twice |
| **Term/semester project(s)** | 8 | at least one |
| **Science in Perspective** (GESS) | 2 | |
| **Master's thesis** | 30 | 6 months |

Fields of specialization: Physics of the Atmosphere, Physics, Robotics,
Geophysics, Systems and Control, Fluid Dynamics, Electromagnetics, Biology,
Chemistry, Computational Finance, Astrophysics *(minor only)*.

[`requirements.md`](requirements.md) is the full checklist, derived article by
article from the binding regulations. It is written for ETH BSc CSE holders,
who are admitted without conditions.

## Working with a coding agent

You can also let a coding agent keep the config. Tell it *"I'm taking /
planning / interested in &lt;course&gt;"*. It finds the VVZ number, adds the
entry, runs `make` and reports the new totals and warnings.
[`AGENTS.md`](AGENTS.md) describes that workflow.

## Layout

- `config.example.toml` — config template (`make` copies it to `config.toml`).
- `courses/` — optional per-course overrides; [`SCHEMA.md`](courses/SCHEMA.md) documents every field.
- `data/` — caches: course facts and timetables from VVZ, the ETH academic calendar (not tracked).
- `src/` — `model.py` (data + loading), `catalog.py` (course facts from VVZ),
  `academic.py` (ETH academic calendar),
  `requirements.py` (rules engine), `schedule.py` / `vvz.py` (timetables),
  `main.py` (build).
- `templates/`, `static/` — the dashboard.
- `tests/` — tests for config loading and the VVZ parsers.
- `regulations/` — official programme documents (see below).

## Documents

| File | Description | Source |
| --- | --- | --- |
| `regulations-2024-de.pdf` | Binding programme regulations (*Studienreglement 2024*, German) | [rechtssammlung.sp.ethz.ch](https://rechtssammlung.sp.ethz.ch/Dokumente/324.1.0900.53.pdf) |
| `guidelines-2024.pdf` | Guidelines to the 2024 regulations: credit tables and per-field course portfolios (English) | [ethz.ch](https://ethz.ch/content/dam/ethz/special-interest/study-programme-websites/ms-compsci-and-eng-dam/documents/master-programme/MSc-CSE-Guidelines.pdf) |
| `admission-profile-2024.pdf` | Admission / requirement profile (Appendix 1 of the regulations) | [ethz.ch](https://ethz.ch/content/dam/ethz/special-interest/study-programme-websites/ms-compsci-and-eng-dam/documents/master-programme/Appendix1_Admission_MSc_CSE_Regl.%202024.pdf) |
| `qualification-profile.pdf` | Qualification profile (intended learning outcomes) | [ethz.ch](https://ethz.ch/content/dam/ethz/special-interest/study-programme-websites/ms-compsci-and-eng-dam/documents/master-programme/MSc_CSE-QualProf.pdf) |

## Useful links

- Programme website: <https://rw.ethz.ch/>
- Course catalogue: <https://www.vorlesungen.ethz.ch/>
- Academic calendar: <https://ethz.ch/students/en/news/academic-calendar.html>
- CSE/RW wiki: <https://wiki.math.ethz.ch/RW/>

This is an unofficial tool. The regulations and the course catalogue are binding;
check your plan with the study administration.
