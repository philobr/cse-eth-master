
# Course record schema

A course is assembled from up to three layers; later ones win field by field:

1. **VVZ facts**, fetched from the course catalogue and cached in
   `data/vvz/courses/<number>.json`. They're only fetched when `title`,
   `credits` or `eligible` isn't given by a layer below.
2. **`courses/<number>.toml`**, an optional file. Use it to keep curated facts
   or notes. Files whose name starts with `_` (like [`_example.toml`](_example.toml))
   are templates and are ignored.
3. **The `[[courses]]` entry in `config.toml`**. Usually just the planning
   fields (see [`../config.example.toml`](../config.example.toml)).

A course with a `courses/` file but no config entry is loaded too. Any field
below may appear in any layer.

## Short forms (config entries)

| Short form | Means |
| --- | --- |
| `semester = "HS26"` | `planned_semester = "HS26"` (a slot label, unlike the offering season `"HS"`/`"FS"`/`"both"`). |
| `ta = true` | `status = "teaching"`, with `eligible = []` and `counted_as = ""`. |
| `counted_as = "specialization"` | `counted_as = "specialization:<your specialization>"`. |
| no `counted_as` on a planned/taking/taken course | Your specialization if eligible, else the first of `core`, `case_studies`, `term_project`, `science_in_perspective`, `thesis`, `elective`. |

## Facts

| Field | Type | Required | Notes |
| --- | --- | :---: | --- |
| `number` | string | ✓ | VVZ Lerneinheit number, e.g. `401-3651-00L` (or a key like `master-thesis` for items without a VVZ unit). Also the file name for `courses/` files. |
| `title` | string | ✓ | Official course title. |
| `credits` | number | ✓ | ECTS credits. |
| `eligible` | list[string] | ✓ | Requirement categories this course **may** count toward (see below). From VVZ's *Offered in* listing under the CSE Master. |
| `url` | string | | Link to the VVZ unit page. |
| `lecturers` | list[string] | | |
| `semester` | string | | `"HS"`, `"FS"`, or `"both"`. |
| `periodicity` | string | | `"yearly"`, `"two-yearly"`, or `"once"`. |
| `language` | string | | Usually `"English"`. |
| `hours` | string | | e.g. `"4V+2U"` (lecture/exercise/practical per week). |
| `exam` | string | | `"session"`, `"end-of-semester"`, `"graded-semester-performance"` or `"ungraded-semester-performance"`. |
| `graded` | bool | | `true` → 1.0–6.0 grade; `false` → pass/fail. Default `true`. |
| `is_seminar` | bool | | `true` for specialization seminars (the block needs exactly one). |
| `abstract` | string | | Short description. |
| `prerequisites` | string | | |
| `notes` | string | | Free text. |
| `vvz_code` | string | | VVZ number to look the course up by when `number` is not one, e.g. `"401-3667"` (prefix) for the Case Studies Seminar, which is renumbered every semester. Used by the schedule tab. |
| `conflicts_with` | list[string] | | Course numbers this unit is mutually exclusive with — only one of them may contribute credits to the MSc CSE (Guidelines 2024). Undirected: declaring it on one side is enough; the partner need not have its own file. |

## Planning

| Field | Type | Required | Notes |
| --- | --- | :---: | --- |
| `status` | string | | `"taken"`, `"taking"`, `"planned"`, `"interested"`, or `"teaching"` (you are a teaching assistant: shown in the timeline and the schedule, never counted — leave `counted_as` empty, `eligible = []`, set `planned_semester`). Default `"interested"`. |
| `counted_as` | string | | The **single** category to count this toward; must be one of `eligible`. |
| `planned_semester` | string | | e.g. `"HS26"`; should match a slot in `semesters` of `config.toml`. |
| `grade` | number | | Only when `status = "taken"` and graded. |
| `from_bachelor` | bool | | `true` if carried over from the BSc (Art. 26 Abs. 7 lit. d). |

## Category keys

A course is *eligible* for one or more categories and *counted toward* exactly
one (credits count only once — Art. 31 Abs. 3). Keys:

| Key | Category | Article |
| --- | --- | --- |
| `core` | Core courses (Kernfächer) | Art. 30 / 26 Abs. 6 |
| `specialization:<Field>` | Specialization (Vertiefungsgebiete), namespaced with the field | Art. 30 / 26 Abs. 7 |
| `elective` | Elective courses (Wahlfächer) | Art. 30 / 26 Abs. 8 |
| `case_studies` | Case studies seminar (Fallstudien) | Art. 27 |
| `term_project` | Term/semester project (Semesterarbeit) | Art. 28 |
| `science_in_perspective` | Science in Perspective (Wissenschaft im Kontext) | Art. 30 lit. d |
| `thesis` | Master's thesis (Master-Arbeit) | Art. 29 |

Specialization fields (use the exact label as the namespace, e.g.
`specialization:Physics`): Physics of the Atmosphere, Physics, Robotics,
Geophysics, Systems and Control, Fluid Dynamics, Electromagnetics, Biology,
Chemistry, Computational Finance, Astrophysics *(minor only)*.

See [`../requirements.md`](../requirements.md) for the full rules these keys feed.
