# Agent guide — CSE Master's planner

This repo plans the user's MSc Computational Science and Engineering at ETH Zürich.
Their plan parameters (start, semester slots, specialization, bachelor field) are in
`config.toml` (template: `config.example.toml`). When the user names a course (by title, VVZ number, or any identifying hint) and tells
you its role ("taking", "planned", "interested", "taken"), your job is to find
the course in the ETH course catalogue, record it as a structured course record, and
rebuild the dashboard.

## Workflow for adding / updating a course

1. **Resolve the course.** Find its exact VVZ Lerneinheit number
   (e.g. `401-3651-00L`) in the ETH course catalogue (`www.vvz.ethz.ch`).
2. **Add a short entry** to `config.toml` (see `config.example.toml`):
   `number`, `semester` (planned slot, e.g. `"HS26"`), `status`, and when
   relevant `counted_as`, `grade` or `ta = true` (teaching assistant: shown in
   the timeline and schedule, never counted). Don't copy catalogue facts into
   it: `make` reads title, credits, lecturers, exam type and the eligible
   categories from VVZ (`src/catalog.py`, cache `data/vvz/courses/`).
3. **Run `make`** (inside `nix develop` or a Python ≥ 3.11 venv with Jinja2).
   Check the resolved course: the build prints catalogue problems. A course
   that is not found, or whose eligibility VVZ doesn't show, is flagged as an
   error.
4. **Check eligibility — the requirement-critical step.** Compare the derived
   `eligible` with the field course tables in
   [`regulations/guidelines-2024.pdf`](regulations/guidelines-2024.pdf). If VVZ
   is wrong or silent, override `eligible` (and any other fact) in the entry,
   or in `courses/<number>.toml` when there's more to record, with a `notes`
   line saying why. If still unclear, ask the user.
5. **Report** the new totals and any new warnings the engine surfaces.

## Schedule / VVZ timetables

- Timetables come from `src/vvz.py` (cache in `data/vvz/`), course facts from
  `src/catalog.py` (cache in `data/vvz/courses/`). After changing which
  courses are planned in a semester, `make` fetches what is missing; `make vvz`
  refreshes everything.
- VVZ blocks automated *web-fetch* tools (robots); the Python client works from
  the user's machine. If it cannot reach VVZ, data can be read in the user's
  browser instead and written to `data/vvz/<semkez>.json` in the same schema.
- Courses whose VVZ number changes each semester (Case Studies Seminar) carry a
  `vvz_code` prefix, e.g. `vvz_code = "401-3667"`.
- Semester dates and days without classes come from the ETH academic calendar
  feed (`src/academic.py`, cache `data/calendar.json`), fetched for the
  semesters in `config.toml`. Unpublished semesters are estimated.

## Rules to respect (see requirements.md)

- Read `specialization` and `bachelor_specialization` from `config.toml`.
  Option A: all 5 specialization units (incl. the seminar) from one field that is
  not the bachelor field. Option B: 3 units (incl. the seminar) from the bachelor
  field + 2 from one other field. The engine flags violations.
- Credits count only once; pick a single `counted_as`. Extra specialization units
  beyond 5 belong in `elective`.
- The thesis can't start until 2 core + 5 specialization (incl. seminar) + the
  term project are done. Keep scheduling consistent with that.

## Project layout

- `config.toml` — personal plan: start, semester slots, fields, and optionally the
  course list as `[[courses]]` (git-ignored; template `config.example.toml`).
- `courses/` — optional per-course overrides (git-ignored except `SCHEMA.md`,
  which documents every field and how the layers merge, and `_example.toml`).
- `src/catalog.py` — course facts and eligibility from VVZ.
- `src/academic.py` — ETH academic calendar (semester dates, days without classes).
- `src/` — `model.py` (data), `requirements.py` (the rules engine), `main.py` (build).
- `templates/`, `static/` — the Jinja2 dashboard.
- `requirements.md` — the binding graduation requirements; `regulations/` — source PDFs.
- Build: `nix develop -c make` (writes `build/index.html`); preview:
  `nix develop -c make serve`. `flake.nix` provides the interpreter and Jinja2.
