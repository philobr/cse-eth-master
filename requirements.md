
# CSE Master's — Graduation Requirements

Exhaustive, precise checklist of everything required to obtain the **MSc ETH in
Computational Science and Engineering** under the **Studienreglement 2024**
(RSETHZ 324.1.0900.53, in force from Fall 2024).

This document is the source of truth derived from the binding German
regulations in [`regulations/regulations-2024-de.pdf`](regulations/regulations-2024-de.pdf).
Article references (`Art. N`) point into that document; appendix references
(`Anhang 1/2`) likewise. Where the practical handbook adds detail, it is cited
as *Guidelines* ([`regulations/guidelines-2024.pdf`](regulations/guidelines-2024.pdf)).

> **Perspective.** This checklist is written for holders of the ETH Zürich
> **BSc in Computational Science and Engineering** — *consecutive* students with
> **admission without conditions** (*auflagenfreie Zulassung*, Anhang 1 §2.1).
> If you enter from another bachelor's, check the parts marked *(ETH BSc CSE)*
> against your admission decision. Consequences threaded through this document:
> - No admission *Auflagen* (extra-credit conditions) apply. Anything in
>   the regulations about *Zulassung mit Auflagen* is **N/A**.
> - Up to 30 mobility credits may be counted and ETH exchange programmes are
>   open (Art. 15) — both of which are *barred* for non-ETH-bachelor entrants.
> - The specialization-field rules have a **special variant for ETH-BSc-CSE
>   holders** (Art. 26 Abs. 7 lit. c) — see [§3](#3-fields-of-specialization-vertiefungsgebiete).

---

## ⚠️ The one thing that can cost you a semester

The category **minimums sum to exactly 120 credits**:

```
74 (main areas) + 6 (case studies) + 8 (term project) + 2 (SiP) + 30 (thesis) = 120
```

There is **no slack**. Over-performing in one category does **not** compensate
for a shortfall in another — the diploma application requires the minimum in
*each* category independently (Art. 30, Art. 31 Abs. 2). So every category
minimum below is mandatory, and several of them are stated as **counts of
learning units**, not just credit sums. Hitting the credit number with fewer
units than required does **not** satisfy the requirement.

Equally semester-critical: the **Master's thesis is gated** — you cannot even
start it until core courses, all five specialization units, and the term project
are done (see [§7](#7-masters-thesis-master-arbeit)). Do not leave those for the
final semester.

---

## Summary table (Art. 30)

| # | Category | Min. credits | Min. units / hard rule | Graded? | Grade weight (Art. 33) |
|---|----------|:---:|---|:---:|:---:|
| 1a | Core courses (*Kernfächer*) | 12 | **≥ 2 units** | yes | 2 each |
| 1b | Field of specialization (*Vertiefungsgebiete*) | 18 | **exactly 5 units, incl. 1 seminar** (max 5 countable here) | yes | 1 each |
| 1c | Elective courses (*Wahlfächer*) | 12 | **≥ 2 units** | yes | 1 each |
| 1 | **Main areas total (*Hauptgebiete*)** | **74** | sum of 1a–1c; top-up via electives | — | — |
| 2 | Case studies seminar (*Fallstudien*) | 6 | **≥ 2 units** | pass/fail | — |
| 3 | Term project (*Semesterarbeit*) | 8 | **≥ 1 project** | pass/fail | — |
| 4 | Science in Perspective (*Wissenschaft im Kontext*) | 2 | — | per unit | — (not in final grade) |
| 5 | Master's thesis (*Master-Arbeit*) | 30 | one thesis | yes | 4 |
| | **TOTAL** | **120** | | | |

Pass threshold for any unit: grade **≥ 4.0** or the predicate *bestanden*
(Art. 8, Art. 26 Abs. 4). Credits are awarded all-or-nothing — never partially
(Art. 8 Abs. 3).

---

## 1. Main areas (*Hauptgebiete*) — ≥ 74 credits

The three sub-categories below must together yield **≥ 74 credits** (Art. 30
Abs. 1 lit. a). Their individual minimums sum to only 12 + 18 + 12 = **42**, so
a further **≈ 32 credits** must be earned on top — in practice through
**additional elective courses** (*Guidelines* §3.6). Excess specialization units
beyond the 5 countable ones are reassigned to electives (Art. 30 Abs. 2 lit. b).

### 1a. Core courses (*Kernfächer*) — ≥ 12 credits

- At least **two** learning units must be passed, even if 12 credits could be
  reached with a single unit (Art. 26 Abs. 6, Art. 30 Abs. 2 lit. a).
- Purpose: computational mathematics + advanced computer-science methods
  (Art. 17 Abs. 1). The catalogue lists the eligible core courses each semester.

### 1b. Field of specialization (*Vertiefungsgebiete*) — ≥ 18 credits

- **Exactly five** learning units must be passed, **one of which is a seminar**
  (Art. 26 Abs. 7 lit. a, Art. 30 Abs. 2 lit. b). This holds even if 18 credits
  would be reached with fewer units.
- **At most five** units may be counted in this sub-category; any further
  specialization units count as **electives** instead (Art. 30 Abs. 2 lit. b).
- **Composition rule (ETH BSc CSE — *Belegungsvariante 2*, Art. 26
  Abs. 7 lit. c).** Choose **one** of:
  1. All five units (incl. the seminar) from **the same** specialization field —
     **but only if that field was *not* already taken in the Bachelor's**; or
  2. **Three** units (incl. the seminar) from the specialization field taken in
     the **Bachelor's**, plus **two** units from **another** specialization field.

  > The planner checks this against `bachelor_specialization` and
  > `specialization` in `config.toml`.
- Bachelor specialization units whose credits were **not used** for the BSc
  diploma may be carried over — into *Vertiefungsgebiete* (if the lit. c
  conditions hold) or into *Wahlfächer* (Art. 26 Abs. 7 lit. d).
- The eligible course portfolio per field is in *Guidelines* §3.5.2 (verify
  against the live course catalogue; some courses run only in alternate years,
  some only at UZH or as block courses). Choosing the field fixes which courses
  count here.
- The Director of Studies may, on justified request, approve units outside the
  listed fields (Art. 26 Abs. 7 lit. e).

### 1c. Elective courses (*Wahlfächer*) — ≥ 12 credits

- At least **two** learning units must be passed (Art. 26 Abs. 8 lit. a, Art. 30
  Abs. 2 lit. c).
- Units from the *Kernfächer* and *Vertiefungsgebiete* categories are also
  eligible as electives (Art. 26 Abs. 8 lit. b) — e.g. a 6th specialization
  course, or an unused core course.
- A course **not** listed for MSc CSE can count as an elective on justified
  request to the Director / Advisor of Studies (Art. 26 Abs. 8 lit. c). Per the
  *Guidelines*, a course already listed as an MSc CSE core/specialization course
  may be used as an elective without explicit approval, provided it is not
  already counted in those categories.
- This category absorbs the top-up to the 74-credit main-areas total.

---

## 2. Case studies seminar (*Fallstudien*) — ≥ 6 credits

- At least **two** learning units must be passed (Art. 27 Abs. 4 lit. b);
  one unit is offered per semester (lit. a). Effectively: attend the case
  studies seminar in **two** semesters.
- Graded **pass/fail** only (Art. 27 Abs. 2).
- A failed case-studies performance **cannot be repeated**; instead another
  case-studies unit must be taken and passed (Art. 27 Abs. 3).
- During a mobility stay the Director of Studies may grant exceptions (Art. 27
  Abs. 4 lit. b).

---

## 3. Term / semester project (*Semesterarbeit*) — ≥ 8 credits

- At least **one** term project (more are allowed) (Art. 30 Abs. 1 lit. c;
  *Guidelines* §3.8).
- Normally written within the topic area of a core course or specialization
  field (Art. 28 Abs. 1); supervised by an ETH lecturer (Abs. 2); topic approved
  by the Director / Advisor of Studies (Abs. 3).
- Concluded with a **written report and a talk** (Art. 28 Abs. 5); graded
  **pass/fail** (Abs. 6).
- A failed project may be repeated **once**, with a **new topic** (Abs. 7).
- **Prerequisite for the Master's thesis** — see [§7](#7-masters-thesis-master-arbeit).

---

## 4. Science in Perspective (*Wissenschaft im Kontext*) — ≥ 2 credits

- Units from the central **"Science in Perspective" / GESS** programme (Art. 17
  Abs. 6, Art. 30 Abs. 1 lit. d). Governed by the separate GESS directive.
- Not included in the final-grade computation (Art. 33 Abs. 4 lists only core,
  specialization, electives, thesis).

---

## 5. Master's thesis (*Master-Arbeit*) — 30 credits

### Admission gate (Art. 29 Abs. 1) — must ALL hold before starting

- a) Bachelor's degree successfully completed.
- b) Any admission *Auflagen* fulfilled — **N/A** for ETH BSc CSE holders (auflagenfrei).
- c) Minimum study achievements already earned in the master:
  1. **≥ 2 core courses** passed;
  2. **5 specialization units incl. the seminar** passed (per Art. 26 Abs. 7);
  3. the **term project** (Art. 28) passed.

  The Director of Studies may grant exceptions to (c) on justified request.

> **Sequencing consequence:** core courses, the *entire* specialization block,
> and the term project must be finished **before** the thesis begins. Plan them
> into semesters 1–3, not the last one.

### Execution & assessment

- Normally in the topic area of a core course or specialization field (Abs. 2);
  supervised by an ETH lecturer (Abs. 3); topic approved by Director / Advisor
  of Studies (Abs. 4).
- Working duration: **28 weeks** (26 weeks of work + 2 weeks to offset holidays,
  illness, short absences); extendable by the Director of Studies for important
  reasons on request (Abs. 5, fn. 18).
- Concluded with a **written report** (Abs. 6); **graded**, passed if grade
  **≥ 4.0** (Abs. 7).
- A failed thesis may be repeated **once**, with a **new topic** and possibly a
  different supervisor (Abs. 8). A passed thesis cannot be repeated.

---

## 6. Cross-cutting rules

### Time limits (Art. 12, Art. 31)
- Standard duration: **2 years** (4 semesters).
- **Maximum study duration: 4 years** (extendable only for important reasons via
  timely request to the Rector). Failing a deadline can trigger definitive
  failure and exclusion (Art. 36).
- The **diploma application** must be filed within **4 years** of the start of
  the master's studies (Art. 31 Abs. 1).

### Repeats (Art. 26, 27, 28, 29)
- A **passed** unit/exam can never be repeated (Art. 26 Abs. 4).
- A **failed** unit/exam may be repeated **once**, unless the offering
  department/university rules otherwise (Art. 26 Abs. 5).
- Failed case study → take a different one (no repeat; Art. 27 Abs. 3).
- Failed term project / thesis → repeat once with a new topic (Art. 28 Abs. 7,
  Art. 29 Abs. 8).

### Credit-counting caps (Art. 15, Art. 31)
- **Max 30 mobility credits** count toward the degree (Art. 15 Abs. 1). A
  mobility study programme must be agreed in advance with the RW advisor and
  approved by the Director of Studies (Art. 15 Abs. 5–6). Units from other
  universities that are part of the MSc CSE curriculum do **not** count as
  mobility credits (Art. 15 Abs. 2).
- A unit's credits may be counted **only once** and never split (Art. 31 Abs. 3).
- **At most 130 credits** total appear on the transcript; anything beyond goes on
  a separate sheet (Art. 31 Abs. 5).
- Credits from a **prior degree** cannot be transferred (Art. 31 Abs. 6).
  ETH credits earned *before* the master, not yet used for any degree, may be
  recognized at the Director's discretion — no entitlement (Art. 31 Abs. 7).
  Bachelor/Master dual-listed courses count toward the MSc only if not already
  used for the BSc (Art. 26 Abs. 7 lit. d; *Guidelines*).

### Final grade (Art. 33 Abs. 4)
Weighted average of graded items:
- Core courses — weight **2** each
- Specialization units — weight **1** each
- Elective courses — weight **1** each
- Master's thesis — weight **4**

(Case studies, term project, and Science in Perspective are pass/fail and do not
enter the final grade.)

### Language (Anhang 1 §1.3)
- Instruction and assessments are in **English** (Art. 13). A C1-level English
  proficiency is an admission requirement in general — **automatically satisfied**
  for ETH BSc CSE holders via the English-taught BSc; no separate certificate needed under
  the auflagenfreie Zulassung.

---

## Checklist

Admission / entry (Anhang 1 §2.1) — largely automatic for ETH BSc CSE holders:
- [ ] Enroll directly via myStudies (no application/`Zulassungsverfahren`).
- [ ] Eligible to enroll once ≤ 30 BSc credits remain **and** the minimum
      credits in the *Basisjahr* and *Grundlagenfächer* BSc categories are
      reached; admission stays **provisional** until the BSc diploma is issued.

Degree requirements:
- [ ] Core courses: ≥ 2 units, ≥ 12 cr.
- [ ] Specialization: exactly 5 units incl. 1 seminar, ≥ 18 cr. — field chosen in
      line with the Bachelor-overlap rule (Art. 26 Abs. 7 lit. c).
- [ ] Electives: ≥ 2 units, ≥ 12 cr.
- [ ] Main areas total ≥ 74 cr.
- [ ] Case studies: 2 semesters, ≥ 6 cr.
- [ ] Term project: ≥ 1, ≥ 8 cr., **before** thesis.
- [ ] Science in Perspective: ≥ 2 cr.
- [ ] Thesis admission gate cleared (2 core + 5 specialization + term project).
- [ ] Master's thesis: 30 cr., grade ≥ 4.
- [ ] Total ≥ 120 cr.; file diploma application within 4 years.

---

*Always re-verify category assignments and eligible courses against the live ETH
course catalogue (vvz.ethz.ch) and the current Guidelines — the binding article
numbers above are stable, but the per-course details are not. In any ambiguous
case the Director of Studies decides (Art. 37).*
