/* Schedule tab: weekly timetable per semester from VVZ data, exercise-session
 * choice, overlap detection, and ICS export with recurring events.
 *
 * Data comes from the JSON block #schedule-data rendered by src/main.py
 * (see src/schedule.py). Choices are remembered in localStorage per semester.
 * Vanilla JS, no dependencies.
 */
(() => {
  "use strict";

  const root = document.getElementById("schedule-app");
  if (!root) return;

  let DATA = { semesters: [] };
  try {
    DATA = JSON.parse(document.getElementById("schedule-data").textContent);
  } catch (e) {
    root.innerHTML = `<div class="sch-msg bad">Schedule data could not be read (${esc(e.message)}).</div>`;
    return;
  }

  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const DAY_LONG = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };
  const TYPE_NAMES = {
    V: "Lecture", U: "Exercise", G: "Lecture with exercise", S: "Seminar", P: "Practical",
    A: "Project work", K: "Colloquium", R: "Revision", D: "Diploma thesis", Z: "Other",
  };
  const HOUR_PX = 54;
  const STORE_KEY = "cse-master.schedule.v1";

  // ---------------------------------------------------------------- utils
  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  const toMin = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
  const ddmm = (iso) => { const [, m, d] = iso.split("-"); return `${d}.${m}.`; };
  const ddmmyyyy = (iso) => { const [y, m, d] = iso.split("-"); return `${d}.${m}.${y}`; };
  const typeName = (t) => TYPE_NAMES[t] || t;
  const parseISO = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); };
  const isoOf = (dt) => dt.toISOString().slice(0, 10);
  const addDays = (dt, n) => new Date(dt.getTime() + n * 86400000);
  const weekdayIdx = (dt) => (dt.getUTCDay() + 6) % 7; // Mon = 0

  function loadStore() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY)) || {}; } catch (e) { return {}; }
  }
  function saveStore() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (e) { /* private mode etc. */ }
  }
  const store = loadStore();
  store.choices = store.choices || {};

  // ------------------------------------------------------------- model
  /** Turn one semester's VVZ data into grid items, choices and side notes. */
  function buildModel(sem) {
    const sel = store.choices[sem.slot] || {};
    const items = [];       // blocks on the weekly grid (solid or ghost)
    const choices = [];     // exercise parts where one session must be picked
    const roomChoices = []; // fixed series offered in several rooms
    const oneOffs = [];     // single dates not part of a weekly series
    const offGrid = [];     // things without a weekly slot

    for (const c of sem.courses) {
      const unit = (sem.units || {})[c.number];
      if (!c.vvz_code) {
        offGrid.push({ course: c, reason: "No VVZ timetable (project, thesis, …)." });
        continue;
      }
      if (!unit || !unit.found) {
        offGrid.push({ course: c, reason: (unit && unit.message) || "Not found in VVZ for this semester." });
        continue;
      }
      for (const p of unit.parts || []) {
        const base = { course: c, unit, part: p, category: c.category || "none" };
        const series = p.series && p.series.length ? p.series : slotsAsSeries(p.slots || []);
        const recurring = series.filter((s) => s.day && s.interval > 0);
        const singles = series.filter((s) => !(s.day && s.interval > 0));

        if (!recurring.length && !singles.length && !(p.groups || []).length) {
          offGrid.push({ course: c, part: p, reason: p.comment || "No fixed time in VVZ." });
          continue;
        }

        // Single dates at the time of a weekly series = extra/changed rooms on that date.
        const extras = new Map();
        for (const s of singles) {
          const match = recurring.find((r) => r.day === s.day && r.start === s.start && r.end === s.end);
          if (match) {
            const k = seriesKey(match);
            if (!extras.has(k)) extras.set(k, []);
            for (const d of s.dates) extras.get(k).push({ date: d, rooms: s.rooms });
          } else {
            oneOffs.push({ ...base, series: s });
          }
        }
        const recurringFor = (day, start, end) =>
          recurring.find((r) => r.day === day && r.start === start && r.end === end);

        const distinctTimes = new Set(recurring.map((r) => r.day + r.start + r.end)).size;
        // Weekly slots that add up to more than the part's listed weekly hours
        // must be alternatives (e.g. a 2-hour seminar offered Mon *or* Tue).
        const listedMin = (parseFloat(p.hours) || 0) * 60;
        const slotMin = [...new Map(recurring.map((r) => [r.day + r.start + r.end, toMin(r.end) - toMin(r.start)])).values()]
          .reduce((a, b) => a + b, 0);
        const parallelSlots = distinctTimes > 1 && listedMin > 0 && slotMin > listedMin + 15;
        const isChoice = (p.groups || []).length > 0 || parallelSlots ||
          (p.type === "U" && (distinctTimes > 1 || recurring.some((r) => r.rooms.length > 1)));

        if (isChoice) {
          const key = `${c.number}|${p.label}`;
          let options;
          if ((p.groups || []).length) {
            options = p.groups.map((g) => ({
              id: g.name,
              name: g.name,
              slots: g.slots.filter((s) => s.day).map((s) => {
                const r = recurringFor(s.day, s.start, s.end);
                return { day: s.day, start: s.start, end: s.end, room: s.room,
                  interval: r ? r.interval : 1, extra: r ? extras.get(seriesKey(r)) : null };
              }),
            })).filter((o) => o.slots.length);
          } else {
            options = recurring.flatMap((r) => (r.rooms.length ? r.rooms : [""]).map((room) => ({
              id: `${r.day} ${r.start} ${room}`,
              name: "",
              slots: [{ day: r.day, start: r.start, end: r.end, room, interval: r.interval,
                extra: extras.get(seriesKey(r)) }],
            })));
          }
          const chosen = options.find((o) => o.id === sel[key]) || (options.length === 1 ? options[0] : null);
          choices.push({ key, ...base, options, chosen });
          if (chosen) {
            for (const s of chosen.slots) {
              items.push({ ...base, ...s, rooms: s.room ? [s.room] : [], kind: "solid", choiceKey: key, option: chosen });
            }
          } else {
            const byTime = new Map();
            for (const o of options) {
              for (const s of o.slots) {
                const k = s.day + s.start + s.end;
                if (!byTime.has(k)) {
                  byTime.set(k, { ...base, day: s.day, start: s.start, end: s.end, interval: s.interval,
                    kind: "ghost", choiceKey: key, options: [] });
                }
                byTime.get(k).options.push({ option: o, room: s.room });
              }
            }
            items.push(...byTime.values());
          }
        } else {
          for (const r of recurring) {
            const rkey = `${c.number}|${p.label}|${r.day} ${r.start}`;
            let rooms = r.rooms;
            if (r.rooms.length > 1) {
              const pick = r.rooms.includes(sel[rkey]) ? sel[rkey] : null;
              roomChoices.push({ key: rkey, ...base, series: r, chosen: pick });
              if (pick) rooms = [pick];
            }
            items.push({ ...base, day: r.day, start: r.start, end: r.end, interval: r.interval,
              rooms, allRooms: r.rooms, kind: "solid", extra: extras.get(seriesKey(r)) });
          }
        }
      }
    }

    // Overlaps between things you actually attend (solid blocks).
    const conflicts = [];
    const solid = items.filter((i) => i.kind === "solid");
    for (let a = 0; a < solid.length; a++) {
      for (let b = a + 1; b < solid.length; b++) {
        const x = solid[a], y = solid[b];
        if (x.day === y.day && toMin(x.start) < toMin(y.end) && toMin(y.start) < toMin(x.end)) {
          x.conflict = y.conflict = true;
          conflicts.push([x, y]);
        }
      }
    }
    // Ghost (unchosen) sessions that would clash with a fixed block.
    for (const g of items.filter((i) => i.kind === "ghost")) {
      g.clashes = solid.filter((s) => s.day === g.day && toMin(s.start) < toMin(g.end) && toMin(g.start) < toMin(s.end));
    }
    for (const ch of choices) {
      for (const o of ch.options) {
        o.clashes = solid.filter((s) => s.choiceKey !== ch.key && o.slots.some((t) =>
          s.day === t.day && toMin(s.start) < toMin(t.end) && toMin(t.start) < toMin(s.end)));
      }
    }
    return { items, choices, roomChoices, oneOffs, offGrid, conflicts };
  }

  function seriesKey(r) { return `${r.day}|${r.start}|${r.end}`; }

  /** Fallback when no Course Dates page was read: weekly slots from the unit table. */
  function slotsAsSeries(slots) {
    const by = new Map();
    for (const s of slots) {
      if (!s.day) continue;
      const k = s.day + s.start + s.end + (s.date || "");
      if (!by.has(k)) by.set(k, { day: s.day, start: s.start, end: s.end, interval: s.date ? 0 : 1, dates: [], rooms: [] });
      if (s.room) by.get(k).rooms.push(s.room);
    }
    return [...by.values()];
  }

  /** Side-by-side columns for overlapping blocks within a day. */
  function layoutDay(dayItems) {
    const sorted = dayItems.slice().sort((a, b) => toMin(a.start) - toMin(b.start) || toMin(b.end) - toMin(a.end));
    let cluster = [], clusterEnd = -1;
    const flush = () => {
      const colsEnd = [];
      for (const it of cluster) {
        let col = colsEnd.findIndex((e) => e <= toMin(it.start));
        if (col === -1) { col = colsEnd.length; colsEnd.push(0); }
        colsEnd[col] = toMin(it.end);
        it.col = col;
      }
      for (const it of cluster) it.ncol = colsEnd.length;
      cluster = [];
    };
    for (const it of sorted) {
      if (cluster.length && toMin(it.start) >= clusterEnd) flush();
      cluster.push(it);
      clusterEnd = Math.max(clusterEnd, toMin(it.end));
    }
    flush();
  }

  // ------------------------------------------------------------ render
  let active = pickDefaultSlot();

  function pickDefaultSlot() {
    const slots = DATA.semesters.map((s) => s.slot);
    if (store.active && slots.includes(store.active)) return store.active;
    const today = new Date().toISOString().slice(0, 10);
    const current = DATA.semesters.find((s) => s.available && s.calendar && s.calendar.classes_end >= today);
    return (current || DATA.semesters.find((s) => s.available) || DATA.semesters[0] || {}).slot;
  }

  function render() {
    const sem = DATA.semesters.find((s) => s.slot === active);
    if (!sem) {
      root.innerHTML = `<div class="sch-msg">No semesters configured in <code>config.toml</code>.</div>`;
      return;
    }
    let model = null;
    let body = "";
    try {
      if (sem.available === true) {
        model = buildModel(sem);
        body = renderSemester(sem, model);
      } else {
        body = renderUnavailable(sem);
      }
    } catch (e) {
      console.error(e);
      body = `<div class="sch-msg bad">Could not build the schedule for ${esc(sem.name)}: ${esc(e.message)}</div>`;
    }
    root.innerHTML = renderToolbar(sem, model) + body;
    wire(sem, model);
  }

  function renderToolbar(sem, model) {
    const pills = DATA.semesters.map((s) => {
      const st = s.available === true ? "ok" : (s.available === false || s.no_timetable) ? "off" : "unknown";
      const tip = s.available === true ? "VVZ published" : s.message || "No VVZ data";
      return `<button class="sem-pill ${s.slot === active ? "active" : ""}" data-slot="${esc(s.slot)}" title="${esc(tip)}">
        <span class="dot dot-${st}"></span>${esc(s.slot)}</button>`;
    }).join("");
    const canExport = sem.available === true && sem.calendar && model && model.items.some((i) => i.kind === "solid");
    const open = model ? model.choices.filter((c) => !c.chosen).length : 0;
    return `
      <div class="sch-toolbar">
        <div class="sem-pills" role="tablist" aria-label="Semester">${pills}</div>
        <div class="sch-actions">
          ${open ? `<span class="sch-hint">${open} exercise session${open > 1 ? "s" : ""} not chosen yet</span>` : ""}
          <button class="btn" id="sch-export" ${canExport ? "" : "disabled"}
            title="${canExport ? "Download recurring events for your calendar app" : "Nothing to export for this semester"}">
            ⤓ Export .ics</button>
        </div>
      </div>
      <div class="sch-meta">${esc(sem.name)}${sem.calendar ? ` · lectures ${ddmmyyyy(sem.calendar.classes_start)} – ${ddmmyyyy(sem.calendar.classes_end)}
        <span class="cal-status cal-${esc(sem.calendar.status)}">${esc(calStatusText(sem.calendar.status))}</span>` : ""}
        ${sem.fetched ? ` · VVZ data from ${esc(sem.fetched.replace("T", " ").slice(0, 16))}` : ""}</div>`;
  }

  function calStatusText(s) {
    return { official: "dates official", partial: "days off not published yet", provisional: "dates estimated (not published yet)" }[s] || s;
  }

  function renderUnavailable(sem) {
    const planned = sem.courses.map((c) => `<li>${esc(c.title)}</li>`).join("");
    let text;
    if (sem.available === false) {
      text = `<strong>The VVZ for the ${esc(sem.name)} is not published yet.</strong>
        The schedule appears automatically once ETH publishes it — rebuild with <code>make</code> to check again
        (or <code>make vvz</code> to force a fresh look-up).`;
    } else {
      text = esc(sem.message || "No timetable data for this semester.");
    }
    return `<div class="sch-msg">${text}</div>
      ${planned ? `<div class="sch-panel"><h3>Planned this semester</h3><ul class="plain">${planned}</ul></div>` : ""}`;
  }

  function renderSemester(sem, m) {
    if (!m.items.length) {
      return `<div class="sch-msg">None of the planned courses has weekly sessions in VVZ for this semester.</div>` + renderPanels(sem, m);
    }
    const usedDays = DAYS.filter((d, i) => i < 5 || m.items.some((it) => it.day === d));
    let minM = Math.min(...m.items.map((i) => toMin(i.start)));
    let maxM = Math.max(...m.items.map((i) => toMin(i.end)));
    const startH = Math.min(8, Math.floor(minM / 60));
    const endH = Math.max(18, Math.ceil(maxM / 60));
    const height = (endH - startH) * HOUR_PX;

    const hours = [];
    for (let h = startH; h <= endH; h++) hours.push(h);
    const axis = hours.map((h) => `<div class="sch-hour" style="top:${(h - startH) * HOUR_PX}px">${String(h).padStart(2, "0")}:00</div>`).join("");
    const lines = hours.map((h) => `<div class="sch-line" style="top:${(h - startH) * HOUR_PX}px"></div>`).join("");

    const cols = usedDays.map((d) => {
      const dayItems = m.items.filter((i) => i.day === d);
      layoutDay(dayItems);
      const blocks = dayItems.map((it) => renderBlock(it, startH)).join("");
      return `<div class="sch-day"><div class="sch-dayhead">${DAY_LONG[d]}</div>
        <div class="sch-daybody" style="height:${height}px">${lines}${blocks}</div></div>`;
    }).join("");

    return `
      <div class="sch-grid" style="--days:${usedDays.length}">
        <div class="sch-axis"><div class="sch-dayhead"></div><div class="sch-axisbody" style="height:${height}px">${axis}</div></div>
        ${cols}
      </div>
      <div class="sch-legend">
        <span><i class="lg solid"></i>attending</span>
        <span><i class="lg ghost"></i>exercise session to choose — click to pick</span>
        <span><i class="lg conflict"></i>overlap</span>
        ${m.items.some((i) => i.course.teaching) ? `<span><i class="lg ta"></i>teaching assistant (no credits)</span>` : ""}
      </div>
      ${renderPanels(sem, m)}`;
  }

  function renderBlock(it, startH) {
    const top = (toMin(it.start) - startH * 60) * HOUR_PX / 60;
    const h = Math.max(22, (toMin(it.end) - toMin(it.start)) * HOUR_PX / 60 - 2);
    const left = (it.col / it.ncol) * 100;
    const width = 100 / it.ncol;
    const title = it.course.title;
    const time = `${it.start}–${it.end}`;
    const every2 = it.interval === 2 ? `<span class="ev-tag">every 2 wks</span>` : "";
    let room, extraCls = "", attrs = "", tip;
    if (it.kind === "ghost") {
      const rooms = it.options.map((o) => o.room).filter(Boolean);
      room = rooms.length > 1 ? `${rooms.length} rooms` : (rooms[0] || "");
      const names = it.options.map((o) => o.option.name).filter(Boolean);
      extraCls = " ghost" + (it.clashes.length ? " clash" : "");
      attrs = ` data-choice="${esc(it.choiceKey)}" data-pick="${esc(it.options[0].option.id)}" role="button" tabindex="0"`;
      tip = `${title} — ${typeName(it.part.type)} ${time}\nChoose this session` +
        (names.length ? ` (${names.join(", ")})` : "") + (rooms.length ? `\nRooms: ${rooms.join(", ")}` : "") +
        (it.clashes.length ? `\n⚠ overlaps ${it.clashes.map((c) => c.course.title).join(", ")}` : "");
    } else {
      room = it.rooms.join(" / ");
      if (it.conflict) extraCls += " conflict";
      if (it.choiceKey) attrs = ` data-focus="${esc(it.choiceKey)}" role="button" tabindex="0"`;
      const extra = (it.extra || []).map((e) => `${ddmm(e.date)} ${e.rooms.join(", ")}`).join("; ");
      tip = `${it.course.teaching ? "TA: " : ""}${title} — ${typeName(it.part.type)}${it.option && it.option.name ? " " + it.option.name : ""}\n` +
        `${DAY_LONG[it.day]} ${time}${it.interval === 2 ? " (every 2 weeks)" : ""}` +
        (room ? `\n${room}` : "") + (extra ? `\nDate-specific rooms: ${extra}` : "") +
        (it.part.lecturers ? `\n${it.part.lecturers}` : "");
    }
    const short = h < 46;
    const roomTxt = room ? `${it.kind === "ghost" ? "choose · " : ""}${esc(room)}` : "";
    return `<div class="ev cat-${esc(it.category)}${extraCls}${short ? " short" : ""}${short && it.ncol > 1 ? " cramped" : ""}" style="top:${top}px;height:${h}px;left:calc(${left}% + 2px);width:calc(${width}% - 4px)" title="${esc(tip)}"${attrs}>
      <div class="ev-top"><span class="ev-type" title="${esc(typeName(it.part.type))}">${esc(it.part.type)}</span>
        <span class="ev-time">${time}</span>${it.course.teaching ? `<span class="ev-ta" title="You are a teaching assistant">TA</span>` : ""}${short && roomTxt ? `<span class="ev-room-inline">${roomTxt}</span>` : ""}${it.conflict ? `<span class="ev-warn" title="Overlaps another course">⚠</span>` : ""}</div>
      <div class="ev-title">${esc(title)}</div>
      ${!short && roomTxt ? `<div class="ev-room">${roomTxt}</div>` : ""}
      ${every2}
    </div>`;
  }

  function optionLabel(o) {
    const s = o.slots.map((t) => `${t.day} ${t.start}–${t.end}${t.room ? " · " + t.room : ""}`).join(" + ");
    return `${o.name ? o.name + " · " : ""}${s}${o.clashes && o.clashes.length ? "  ⚠ overlaps " + o.clashes.map((c) => c.course.title).join(", ") : ""}`;
  }

  function renderPanels(sem, m) {
    const panels = [];

    if (m.choices.length) {
      panels.push(`<div class="sch-panel"><h3>Sessions to choose</h3>
        <p class="hint">Pick the session you attend; only that one is shown and exported.</p>
        ${m.choices.map((ch) => `
          <label class="pick ${ch.chosen ? "" : "open"}" data-key="${esc(ch.key)}">
            <span class="pick-name"><span class="ev-type">${esc(ch.part.type)}</span> ${esc(ch.course.title)}</span>
            <select data-choice-select="${esc(ch.key)}">
              <option value="">— choose a session (${ch.options.length}) —</option>
              ${ch.options.map((o) => `<option value="${esc(o.id)}" ${ch.chosen && ch.chosen.id === o.id ? "selected" : ""}>${esc(optionLabel(o))}</option>`).join("")}
            </select>
          </label>`).join("")}
      </div>`);
    }

    if (m.roomChoices.length) {
      panels.push(`<div class="sch-panel"><h3>Rooms</h3>
        <p class="hint">These sessions run in several rooms at the same time. Optionally pick yours.</p>
        ${m.roomChoices.map((rc) => `
          <label class="pick" data-key="${esc(rc.key)}">
            <span class="pick-name"><span class="ev-type">${esc(rc.part.type)}</span> ${esc(rc.course.title)} · ${esc(rc.series.day)} ${esc(rc.series.start)}</span>
            <select data-room-select="${esc(rc.key)}">
              <option value="">any of ${rc.series.rooms.length} rooms (${esc(rc.series.rooms.join(", "))})</option>
              ${rc.series.rooms.map((r) => `<option ${rc.chosen === r ? "selected" : ""}>${esc(r)}</option>`).join("")}
            </select>
          </label>`).join("")}
      </div>`);
    }

    if (m.conflicts.length) {
      panels.push(`<div class="sch-panel warn"><h3>⚠ Overlaps</h3><ul class="plain">
        ${m.conflicts.map(([a, b]) => `<li><strong>${DAY_LONG[a.day]}</strong>
          ${esc(a.course.title)} (${a.start}–${a.end}) ↔ ${esc(b.course.title)} (${b.start}–${b.end})
          ${a.interval === 2 || b.interval === 2 ? `<span class="muted">— one of them is biweekly, check the dates</span>` : ""}</li>`).join("")}
      </ul></div>`);
    }

    const extras = m.items.filter((i) => i.kind === "solid" && i.extra && i.extra.length);
    if (m.oneOffs.length || extras.length) {
      panels.push(`<div class="sch-panel"><h3>Single dates</h3><ul class="plain">
        ${m.oneOffs.map((o) => `<li>${esc(o.course.title)} · ${o.series.dates.map(ddmm).join(", ")} ${esc(o.series.start)}–${esc(o.series.end)}
          ${o.series.rooms.length ? "· " + esc(o.series.rooms.join(", ")) : ""}</li>`).join("")}
        ${extras.map((i) => `<li>${esc(i.course.title)} · date-specific rooms: ${i.extra.map((e) => `${ddmm(e.date)} ${esc(e.rooms.join(", "))}`).join("; ")}</li>`).join("")}
      </ul></div>`);
    }

    if (m.offGrid.length) {
      panels.push(`<div class="sch-panel"><h3>Not on the grid</h3><ul class="plain">
        ${m.offGrid.map((o) => `<li><strong>${esc(o.course.title)}</strong>${o.part ? ` (${esc(typeName(o.part.type))})` : ""} — ${esc(o.reason)}</li>`).join("")}
      </ul></div>`);
    }

    if (sem.calendar) {
      const br = sem.calendar.breaks;
      panels.push(`<div class="sch-panel"><h3>Academic calendar</h3>
        <p>Lectures ${ddmmyyyy(sem.calendar.classes_start)} – ${ddmmyyyy(sem.calendar.classes_end)}
          <span class="cal-status cal-${esc(sem.calendar.status)}">${esc(calStatusText(sem.calendar.status))}</span></p>
        ${br.length ? `<ul class="plain">${br.map((b) => `<li>${esc(b.name)}: ${ddmmyyyy(b.start)}${b.end !== b.start ? " – " + ddmmyyyy(b.end) : ""}${b.from ? ` (from ${esc(b.from)})` : ""}</li>`).join("")}</ul>`
          : `<p class="muted">No lecture-free days during the lecture period.</p>`}
        <p class="muted small">From the <a href="https://ethz.ch/staffnet/en/news-and-events/academic-calendar.html" target="_blank" rel="noopener">ETH academic calendar</a>; the export skips these days.</p>
      </div>`);
    }
    return `<div class="sch-panels">${panels.join("")}</div>`;
  }

  function choose(slot, key, value) {
    store.choices[slot] = store.choices[slot] || {};
    if (value) store.choices[slot][key] = value; else delete store.choices[slot][key];
    saveStore();
    render();
  }

  function wire(sem, model) {
    root.querySelectorAll(".sem-pill").forEach((b) => b.addEventListener("click", () => {
      active = b.dataset.slot;
      store.active = active;
      saveStore();
      render();
    }));
    root.querySelectorAll("[data-choice-select]").forEach((s) =>
      s.addEventListener("change", () => choose(sem.slot, s.dataset.choiceSelect, s.value)));
    root.querySelectorAll("[data-room-select]").forEach((s) =>
      s.addEventListener("change", () => choose(sem.slot, s.dataset.roomSelect, s.value)));
    root.querySelectorAll(".ev.ghost").forEach((el) => {
      const act = () => choose(sem.slot, el.dataset.choice, el.dataset.pick);
      el.addEventListener("click", act);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(); } });
    });
    root.querySelectorAll(".ev[data-focus]").forEach((el) => el.addEventListener("click", () => {
      const lab = [...root.querySelectorAll(".pick")].find((p) => p.dataset.key === el.dataset.focus);
      if (lab) {
        lab.scrollIntoView({ behavior: "smooth", block: "center" });
        lab.classList.add("flash");
        setTimeout(() => lab.classList.remove("flash"), 1200);
        const s = lab.querySelector("select");
        if (s) s.focus();
      }
    }));
    const exp = root.querySelector("#sch-export");
    if (exp && model) exp.addEventListener("click", () => downloadICS(sem, model));
  }

  // --------------------------------------------------------------- ICS
  const ICS_TZ = [
    "BEGIN:VTIMEZONE", "TZID:Europe/Zurich",
    "BEGIN:DAYLIGHT", "TZOFFSETFROM:+0100", "TZOFFSETTO:+0200", "TZNAME:CEST",
    "DTSTART:19700329T020000", "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU", "END:DAYLIGHT",
    "BEGIN:STANDARD", "TZOFFSETFROM:+0200", "TZOFFSETTO:+0100", "TZNAME:CET",
    "DTSTART:19701025T030000", "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU", "END:STANDARD",
    "END:VTIMEZONE",
  ];
  const icsText = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
  const icsLocal = (iso, hhmm) => iso.replace(/-/g, "") + "T" + hhmm.replace(":", "") + "00";

  function fold(line) {
    // RFC 5545: lines longer than 75 octets are folded (CRLF + space).
    const enc = new TextEncoder();
    if (enc.encode(line).length <= 75) return line;
    const out = [];
    let cur = "", bytes = 0, limit = 75;
    for (const ch of line) {
      const b = enc.encode(ch).length;
      if (bytes + b > limit) { out.push(cur); cur = ""; bytes = 0; limit = 74; }
      cur += ch; bytes += b;
    }
    out.push(cur);
    return out.join("\r\n ");
  }

  /** Is an occurrence on *iso* from start–end cancelled by the academic calendar? */
  function cancelled(cal, iso, start, end) {
    for (const b of cal.breaks) {
      if (iso < b.start || iso > b.end) continue;
      if (b.from && iso === b.start && toMin(end) <= toMin(b.from)) continue; // ends before the cut-off
      return b.name;
    }
    return null;
  }

  function buildICS(sem, model) {
    const cal = sem.calendar;
    const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
    const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//cse-master//schedule//EN", "CALSCALE:GREGORIAN",
      "METHOD:PUBLISH", `X-WR-CALNAME:${icsText("ETH " + sem.name)}`, "X-WR-TIMEZONE:Europe/Zurich", ...ICS_TZ];
    const until = cal.classes_end.replace(/-/g, "") + "T215959Z"; // 23:59 Zurich (CEST) / 22:59 (CET)
    let count = 0;

    const describe = (it, extraLines) => [
      it.course.teaching ? "Teaching assistant duty (no credits)." : "",
      `${typeName(it.part.type)} · ${it.part.label}${it.option && it.option.name ? " · " + it.option.name : ""}`,
      it.part.lecturers ? `Lecturers: ${it.part.lecturers}` : "",
      it.allRooms && it.allRooms.length > 1 && it.rooms.length > 1 ? `Held in several rooms: ${it.allRooms.join(", ")}` : "",
      ...extraLines,
      it.unit.url ? `VVZ: ${it.unit.url}` : "",
      `Lecture period per ETH academic calendar (${calStatusText(cal.status)}).`,
    ].filter(Boolean).join("\n");

    for (const it of model.items.filter((i) => i.kind === "solid")) {
      const dayIdx = DAYS.indexOf(it.day);
      const startDate = parseISO(cal.classes_start);
      let first = addDays(startDate, (dayIdx - weekdayIdx(startDate) + 7) % 7);
      const step = it.interval === 2 ? 14 : 7;
      if (it.interval === 2) {
        // keep VVZ's week parity for biweekly series
        const vv = (it.part.series || []).find((s) => s.day === it.day && s.start === it.start && s.dates.length);
        if (vv) {
          const d0 = parseISO(vv.dates[0]);
          const diff = Math.round((d0 - first) / 86400000);
          if (((diff % 14) + 14) % 14 === 7) first = addDays(first, 7);
        }
      }
      const end = parseISO(cal.classes_end);
      const exdates = [];
      let n = 0;
      for (let d = first; d <= end; d = addDays(d, step)) {
        const iso = isoOf(d);
        if (cancelled(cal, iso, it.start, it.end)) exdates.push(iso); else n++;
      }
      if (!n) continue;
      const extra = (it.extra || []).map((e) => `${ddmm(e.date)}: also/instead ${e.rooms.join(", ")}`);
      const uid = `${sem.slot}-${it.course.number}-${it.part.label}-${it.day}-${it.start}`.replace(/[^A-Za-z0-9-]/g, "") + "@cse-master";
      lines.push("BEGIN:VEVENT", `UID:${uid}`, `DTSTAMP:${stamp}`,
        `DTSTART;TZID=Europe/Zurich:${icsLocal(isoOf(first), it.start)}`,
        `DTEND;TZID=Europe/Zurich:${icsLocal(isoOf(first), it.end)}`,
        `RRULE:FREQ=WEEKLY;INTERVAL=${step / 7};UNTIL=${until}`);
      if (exdates.length) lines.push(`EXDATE;TZID=Europe/Zurich:${exdates.map((d) => icsLocal(d, it.start)).join(",")}`);
      lines.push(`SUMMARY:${icsText(`${it.course.teaching ? "TA: " : ""}${it.course.title} (${it.part.type})`)}`);
      if (it.rooms.length) lines.push(`LOCATION:${icsText(it.rooms.join(" / "))}`);
      lines.push(`DESCRIPTION:${icsText(describe(it, extra.length ? ["Date-specific rooms: " + extra.join("; ")] : []))}`);
      if (it.unit.url) lines.push(`URL:${it.unit.url}`);
      lines.push(`CATEGORIES:${icsText(typeName(it.part.type))}`, "END:VEVENT");
      count++;
    }

    for (const o of model.oneOffs) {
      const s = o.series;
      s.dates.forEach((d, i) => {
        const uid = `${sem.slot}-${o.course.number}-${o.part.label}-${d}-${s.start}-${i}`.replace(/[^A-Za-z0-9-]/g, "") + "@cse-master";
        lines.push("BEGIN:VEVENT", `UID:${uid}`, `DTSTAMP:${stamp}`,
          `DTSTART;TZID=Europe/Zurich:${icsLocal(d, s.start)}`,
          `DTEND;TZID=Europe/Zurich:${icsLocal(d, s.end)}`,
          `SUMMARY:${icsText(`${o.course.teaching ? "TA: " : ""}${o.course.title} (${o.part.type})`)}`);
        if (s.rooms.length) lines.push(`LOCATION:${icsText(s.rooms.join(" / "))}`);
        lines.push(`DESCRIPTION:${icsText(describe({ ...o, rooms: s.rooms, option: null }, []))}`);
        if (o.unit.url) lines.push(`URL:${o.unit.url}`);
        lines.push("END:VEVENT");
        count++;
      });
    }
    lines.push("END:VCALENDAR");
    return { text: lines.map(fold).join("\r\n") + "\r\n", count };
  }

  function downloadICS(sem, model) {
    const { text, count } = buildICS(sem, model);
    const blob = new Blob([text], { type: "text/calendar;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `ETH-${sem.slot}-schedule.ics`;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    const note = document.createElement("span");
    note.className = "sch-done";
    note.textContent = `✓ ${count} event series exported`;
    root.querySelector(".sch-actions").prepend(note);
    setTimeout(() => note.remove(), 4000);
  }

  // Exposed for tests / debugging in the console.
  window.cseSchedule = { buildModel, buildICS, data: DATA, render, setActive: (s) => { active = s; render(); } };

  render();
})();
