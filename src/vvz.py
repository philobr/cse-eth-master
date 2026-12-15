"""Timetables from the ETH course catalogue (VVZ), with an on-disk cache.

For every semester slot of the plan (``HS26``, ``FS27``, …) this module answers
two questions for the schedule generator:

1. **Is the VVZ for that semester published?** — VVZ lists every published
   semester in the ``semkez`` drop-down of its search form; a semester missing
   there (e.g. one that is a year away) is reported as *unavailable*.
2. **When and where does each planned course meet?** — for each course it looks
   the learning unit up by number, reads the unit's *Courses* table (one row per
   part: ``V`` lecture, ``U`` exercises, ``G`` combined, ``S`` seminar, …), its
   *Groups* table (exercise groups ``G-01``, ``G-02``, …), and each part's
   *Course Dates* page (weekday, time, periodicity, exact dates, rooms).

Results are cached as JSON in ``data/vvz/<semkez>.json`` so the dashboard builds
offline and quickly. Nothing here ever raises into the build: network or parse
problems are reported in the returned data and shown as a message in the page.

Command line::

    python src/vvz.py              # refresh the cache for all planned semesters
    python src/vvz.py --semester FS27

Only the standard library is used (``urllib`` + ``html.parser``).
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://www.vvz.ethz.ch/Vorlesungsverzeichnis/"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 cse-master-planner"
)
CACHE_VERSION = 2  # bump to invalidate caches written by older parsers
# Re-check a semester that was unpublished at most this often.
UNAVAILABLE_RECHECK = timedelta(hours=12)
# Pause between requests, to be gentle with the catalogue.
REQUEST_DELAY_S = 0.15

COURSE_CODE_RE = re.compile(r"^\d{3}-\d{4}-\d{2}L$")
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DAY_ALIASES = {
    "mo": "Mon", "di": "Tue", "mi": "Wed", "do": "Thu", "fr": "Fri", "sa": "Sat", "so": "Sun",
    "mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat", "sun": "Sun",
}
TIME_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})")
DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})?")
PART_LABEL_RE = re.compile(r"^(\d{3}-\d{4}-\d{2})\s+([A-Z]{1,3})$")


# --------------------------------------------------------------------------- #
# Semester naming
# --------------------------------------------------------------------------- #

def semkez(slot: str) -> str:
    """``"HS26"`` → ``"2026W"``, ``"FS27"`` → ``"2027S"`` (VVZ semester key)."""
    m = re.fullmatch(r"(HS|FS)(\d{2})", slot)
    if not m:
        raise ValueError(f"not a semester slot: {slot!r}")
    return f"20{m.group(2)}{'W' if m.group(1) == 'HS' else 'S'}"


def semester_name(slot: str) -> str:
    kind, yy = slot[:2], slot[2:]
    return f"{'Autumn' if kind == 'HS' else 'Spring'} Semester 20{yy}"


def _year_for(month: int, key: str) -> int:
    """Calendar year of a ``dd.mm.`` date within VVZ semester *key*."""
    year = int(key[:4])
    if key.endswith("W") and month < 7:  # Jan/Feb of an autumn semester
        return year + 1
    return year


# --------------------------------------------------------------------------- #
# Minimal, forgiving DOM (enough for VVZ's table-based pages)
# --------------------------------------------------------------------------- #

VOID = {"br", "img", "input", "meta", "link", "hr", "col", "source", "wbr"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict[str, str], parent: "Node | None"):
        self.tag = tag
        self.attrs = attrs
        self.children: list[Node | str] = []
        self.parent = parent

    # -- traversal ------------------------------------------------------- #
    def iter(self, tag: str | None = None):
        for ch in self.children:
            if isinstance(ch, Node):
                if tag is None or ch.tag == tag:
                    yield ch
                yield from ch.iter(tag)

    def find(self, tag: str) -> "Node | None":
        return next(self.iter(tag), None)

    def text(self, br: str = " ") -> str:
        out: list[str] = []
        for ch in self.children:
            if isinstance(ch, str):
                out.append(ch)
            elif ch.tag == "br":
                out.append(br)
            else:
                out.append(ch.text(br))
        return "".join(out)

    def clean(self) -> str:
        return " ".join(self.text().split())

    def rows(self):
        """``tr`` rows of this table, not descending into nested tables.

        VVZ sometimes leaves a ``<tr>`` unclosed, which nests later rows inside
        it; those are still yielded.
        """
        def walk(node: Node):
            for ch in node.children:
                if not isinstance(ch, Node) or ch.tag == "table":
                    continue
                if ch.tag == "tr":
                    yield ch
                    yield from walk(ch)
                elif ch.tag in ("tbody", "thead", "tfoot"):
                    yield from walk(ch)
        yield from walk(self)

    def cells(self) -> list["Node"]:
        """Direct ``td``/``th`` children of a row."""
        return [c for c in self.children if isinstance(c, Node) and c.tag in ("td", "th")]


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, {k: (v or "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:  # ignore stray end tags
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data.replace("\xa0", " "))


def parse_html(html: str) -> Node:
    b = _Builder()
    b.feed(html)
    b.close()
    return b.root


def _section_table(doc: Node, heading: str) -> Node | None:
    """The first ``table`` following an ``h3`` whose text starts with *heading*."""
    seen = False
    for node in doc.iter():
        if node.tag == "h3" and node.clean().startswith(heading):
            seen = True
        elif seen and node.tag == "table":
            return node
    return None


def _norm_time(h: str, m: str) -> str:
    return f"{int(h):02d}:{m}"


def _norm_day(s: str) -> str | None:
    return DAY_ALIASES.get(s.strip().lower()[:3])


def _room(s: str) -> str:
    return " ".join(s.replace("»", " ").split())


# --------------------------------------------------------------------------- #
# Page parsers (pure functions of HTML — unit-tested with saved fixtures)
# --------------------------------------------------------------------------- #

def parse_semesters(html: str) -> dict[str, str]:
    """Published semesters from the search form: ``{"2027S": "Spring Semester 2027"}``."""
    doc = parse_html(html)
    for sel in doc.iter("select"):
        if sel.attrs.get("name") == "semkez" or sel.attrs.get("id") == "semkez":
            return {
                o.attrs.get("value", ""): o.clean()
                for o in sel.iter("option")
                if o.attrs.get("value")
            }
    return {}


def parse_search(html: str, code: str) -> list[dict]:
    """Learning units in a search result whose number matches *code*.

    *code* is a full number (``252-3900-00L``) or a prefix (``401-3667``) for
    units that are renumbered every semester, like the Case Studies Seminar.
    """
    doc = parse_html(html)
    found: dict[str, dict] = {}
    want = code.rstrip("L") if COURSE_CODE_RE.match(code) else code
    for tr in doc.iter("tr"):
        cells = tr.cells()
        if not cells:
            continue
        m = re.match(r"(\d{3}-\d{4}-\d{2}[A-Z]{1,3})", cells[0].clean())
        if not m or not m.group(1).startswith(want):
            continue
        link = next(
            (a for a in tr.iter("a") if "lerneinheitId=" in a.attrs.get("href", "")), None
        )
        if not link:
            continue
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(link.attrs["href"]).query)
        lid = qs.get("lerneinheitId", [""])[0]
        if lid and lid not in found:
            found[lid] = {"code": m.group(1), "lerneinheit_id": lid, "title": link.clean()}
    # Exact number matches first.
    return sorted(found.values(), key=lambda u: u["code"] != code)


def _slots_from_nested(table: Node) -> list[dict]:
    """``(day, start, end, room)`` rows of a nested time/place table.

    An empty day cell continues the previous row's day; a ``dd.mm.`` day cell is
    a one-off date.
    """
    slots: list[dict] = []
    last_day: str | None = None
    for tr in table.rows():
        cells = tr.cells()
        if len(cells) < 2:
            continue
        first = cells[0].clean()
        tm = TIME_RANGE_RE.search(cells[1].clean())
        if not tm:
            continue
        day = _norm_day(first) if first else last_day
        date_ = first if DATE_RE.match(first) else None
        if date_:
            day = None
        else:
            last_day = day
        slots.append({
            "day": day,
            "date": date_,
            "start": _norm_time(tm.group(1), tm.group(2)),
            "end": _norm_time(tm.group(3), tm.group(4)),
            "room": _room(cells[2].clean()) if len(cells) > 2 else "",
        })
    return slots


def _lv_id(node: Node) -> str | None:
    for a in node.iter("a"):
        m = re.search(r"lehrveranstaltungId=(\d+)", a.attrs.get("href", ""))
        if m:
            return m.group(1)
    return None


def parse_unit(html: str) -> dict:
    """Parts (``V``/``U``/``G``/…) and exercise groups of a learning-unit page."""
    doc = parse_html(html)
    h1 = doc.find("h1")
    parts: list[dict] = []
    courses = _section_table(doc, "Courses")
    if courses is not None:
        for tr in courses.rows():
            cells = tr.cells()
            if len(cells) < 4 or cells[0].tag == "th":
                continue
            m = PART_LABEL_RE.match(cells[0].clean())
            if not m:
                continue
            title_cell = cells[1]
            title = "".join(
                ch if isinstance(ch, str) else ""
                for ch in title_cell.children
            ).strip() or title_cell.clean()
            comment = " ".join(
                " ".join(d.text("\n").split()) for d in title_cell.iter("div")
            ).strip()
            nested = cells[3].find("table")
            parts.append({
                "label": f"{m.group(1)} {m.group(2)}",
                "type": m.group(2),
                "title": " ".join(title.split()),
                "comment": comment,
                "hours": cells[2].clean(),
                "lecturers": cells[4].clean() if len(cells) > 4 else "",
                "lv_id": _lv_id(cells[3]) if nested is not None else None,
                "slots": _slots_from_nested(nested) if nested is not None else [],
                "series": [],
                "groups": [],
            })

    groups = _section_table(doc, "Groups")
    if groups is not None:
        current: dict | None = None
        for tr in groups.rows():
            cells = tr.cells()
            if len(cells) < 2:
                continue
            label = cells[1].clean()
            pm = PART_LABEL_RE.match(label)
            if pm:
                key = f"{pm.group(1)} {pm.group(2)}"
                current = next((p for p in parts if p["label"] == key), None)
                continue
            nested = next(
                (c.find("table") for c in cells[2:] if c.find("table") is not None), None
            )
            if current is None or not label or nested is None:
                continue
            slots = _slots_from_nested(nested)
            if slots:
                current["groups"].append({"name": label, "slots": slots})

    return {"heading": h1.clean() if h1 else "", "parts": parts}


def _expand_dates(text: str, key: str) -> list[str]:
    """``"24.02.; 03.03."`` or ``"14.09. - 18.09."`` → ISO dates."""
    found = [(int(d), int(m), int(y) if y else None) for d, m, y in DATE_RE.findall(text)]
    to_iso = lambda d, m, y: date(y or _year_for(m, key), m, d)
    if len(found) == 2 and re.search(r"\d\.\s*-\s*\d", text):
        a, b = to_iso(*found[0]), to_iso(*found[1])
        out, cur = [], a
        while cur <= b:
            out.append(cur.isoformat())
            cur += timedelta(days=1)
        return out
    return [to_iso(*f).isoformat() for f in found]


def parse_course_dates(html: str, key: str) -> list[dict]:
    """Series of a course part from its *Course Dates* page.

    Each series: weekday, start/end, VVZ periodicity text, explicit ISO dates,
    rooms, and the inferred repeat interval in weeks (1 = weekly, 2 = biweekly,
    0 = one-off).
    """
    doc = parse_html(html)
    table = _section_table(doc, "Course Dates")
    if table is None:
        return []
    series: list[dict] = []
    for tr in table.rows():
        cells = tr.cells()
        if len(cells) < 5 or cells[0].tag == "th":
            continue
        day_txt, time_txt, period, dates_txt = (c.clean() for c in cells[:4])
        # Rooms are separated by <br>; the raw HTML also has line breaks *inside*
        # a room ("HG&nbsp;\n D&nbsp;\n 1.2"), so split on <br> only.
        rooms = [_room(r) for r in cells[4].text("\x00").split("\x00") if _room(r)]
        tm = TIME_RANGE_RE.search(time_txt) or TIME_RANGE_RE.search(dates_txt)
        if not tm:
            continue
        dates_only = TIME_RANGE_RE.sub("", dates_txt)
        dates = _expand_dates(dates_only, key)
        day = _norm_day(day_txt) if day_txt else None
        if day is None and len(dates) == 1:
            day = DAYS[date.fromisoformat(dates[0]).weekday()]
        interval = 0
        if day_txt and len(dates) >= 2:
            gaps = [
                (date.fromisoformat(b) - date.fromisoformat(a)).days
                for a, b in zip(dates, dates[1:])
            ]
            interval = 2 if min(gaps) >= 14 else 1
        elif day_txt and len(dates) <= 1:
            interval = 1 if re.search(r"week|wöch", period, re.I) else 0
        series.append({
            "day": day,
            "start": _norm_time(tm.group(1), tm.group(2)),
            "end": _norm_time(tm.group(3), tm.group(4)),
            "periodicity": period,
            "interval": interval,
            "dates": dates,
            "rooms": rooms,
        })
    return series


# --------------------------------------------------------------------------- #
# Network client
# --------------------------------------------------------------------------- #

class VVZError(RuntimeError):
    pass


class VVZClient:
    def __init__(self, timeout: float = 20.0):
        self.timeout = timeout
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self.opener.addheaders = [
            ("User-Agent", USER_AGENT),
            ("Accept-Language", "en"),
            ("Accept", "text/html,application/xhtml+xml"),
        ]
        self._warm = False

    def get(self, page: str, **params) -> str:
        if not self._warm:  # VVZ sets a session cookie on the first visit
            self._warm = True
            try:
                self._fetch("sucheLehrangebotPre.view", lang="en")
            except VVZError:
                pass
        return self._fetch(page, **params)

    def _fetch(self, page: str, **params) -> str:
        url = BASE + page + ("?" + urllib.parse.urlencode(params) if params else "")
        time.sleep(REQUEST_DELAY_S)
        try:
            with self.opener.open(url, timeout=self.timeout) as r:
                charset = r.headers.get_content_charset() or "utf-8"
                return r.read().decode(charset, errors="replace")
        except Exception as e:  # noqa: BLE001 — report, never crash the build
            raise VVZError(f"{type(e).__name__}: {e} ({url})") from e

    # -- high-level ------------------------------------------------------ #
    def semesters(self) -> dict[str, str]:
        return parse_semesters(self.get("sucheLehrangebotPre.view", lang="en"))

    def find_unit(self, code: str, key: str) -> dict | None:
        params = dict(
            lang="en", search="on", semkez=key, studiengangTyp="", deptId="",
            studiengangAbschnittId="", lerneinheitstitel="", lerneinheitscode=code.rstrip("L")
            if not COURSE_CODE_RE.match(code) else code,
            famname="", rufname="", wahlinfo="", lehrsprache="", periodizitaet="",
            katalogdaten="", _strukturAus="on",
        )
        hits = parse_search(self.get("sucheLehrangebot.view", **params), code)
        return hits[0] if hits else None

    def unit(self, lid: str, key: str) -> dict:
        unit = parse_unit(self.get(
            "lerneinheit.view", lerneinheitId=lid, semkez=key, ansicht="ALLE", lang="en"
        ))
        for part in unit["parts"]:
            if part["lv_id"]:
                part["series"] = parse_course_dates(self.get(
                    "lehrveranstaltung.view", semkez=key,
                    lehrveranstaltungId=part["lv_id"], lang="en",
                ), key)
        return unit


def unit_url(lid: str, key: str) -> str:
    return f"{BASE}lerneinheit.view?lerneinheitId={lid}&semkez={key}&lang=en"


# --------------------------------------------------------------------------- #
# Semester fetch + cache
# --------------------------------------------------------------------------- #

def fetch_semester(slot: str, codes: dict[str, str], client: VVZClient | None = None) -> dict:
    """Fetch timetables for *codes* (``{course number: VVZ code}``) in *slot*.

    Raises :class:`VVZError` only if VVZ itself cannot be reached; problems
    with single courses are recorded per course.
    """
    client = client or VVZClient()
    key = semkez(slot)
    published = client.semesters()
    if not published:
        raise VVZError("could not read the list of published semesters")
    data = {
        "version": CACHE_VERSION,
        "slot": slot,
        "semkez": key,
        "name": published.get(key, semester_name(slot)),
        "available": key in published,
        "fetched": datetime.now().isoformat(timespec="seconds"),
        "units": {},
    }
    if not data["available"]:
        data["message"] = f"VVZ for the {semester_name(slot)} is not published yet."
        return data
    for number, code in codes.items():
        entry: dict = {"code": code, "found": False}
        try:
            hit = client.find_unit(code, key)
            if hit is None:
                entry["message"] = f"{code} is not offered in the {semester_name(slot)}."
            else:
                unit = client.unit(hit["lerneinheit_id"], key)
                entry.update(
                    found=True,
                    vvz_code=hit["code"],
                    title=hit["title"] or unit["heading"],
                    url=unit_url(hit["lerneinheit_id"], key),
                    parts=unit["parts"],
                )
        except Exception as e:  # noqa: BLE001
            entry["message"] = f"Could not read {code} from VVZ: {e}"
        data["units"][number] = entry
    return data


def cache_path(cache_dir: Path, slot: str) -> Path:
    return cache_dir / f"{semkez(slot)}.json"


def _read_cache(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if data.get("version") == CACHE_VERSION else None
    except (OSError, ValueError):
        return None


def load_semester(
    slot: str,
    codes: dict[str, str],
    cache_dir: Path,
    *,
    refresh: bool = False,
    offline: bool = False,
    client: VVZClient | None = None,
) -> dict:
    """Timetable data for *slot*: from the cache, fetching from VVZ if needed.

    Never raises. The result always has ``available`` (``True``/``False``, or
    ``None`` when unknown because VVZ could not be reached) and a ``message``
    when something should be shown to the user.
    """
    path = cache_path(cache_dir, slot)
    cached = _read_cache(path)
    stale = cached is None or refresh
    if cached is not None and not stale:
        if cached.get("available"):
            have = cached.get("units", {})
            stale = any(
                n not in have or have[n].get("code") != c for n, c in codes.items()
            )
        else:
            try:
                age = datetime.now() - datetime.fromisoformat(cached["fetched"])
            except (KeyError, ValueError):
                age = UNAVAILABLE_RECHECK
            stale = age >= UNAVAILABLE_RECHECK

    if stale and not offline:
        try:
            data = fetch_semester(slot, codes, client)
            cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
            return data
        except Exception as e:  # noqa: BLE001 — never break the build
            if cached is not None:
                cached["message"] = (
                    f"VVZ could not be reached ({e}); showing the copy from "
                    f"{cached.get('fetched', '?')}."
                )
                return cached
            return {
                "slot": slot, "semkez": semkez(slot), "name": semester_name(slot),
                "available": None, "units": {},
                "message": f"VVZ could not be reached, and nothing is cached yet ({e}).",
            }

    if cached is None:
        return {
            "slot": slot, "semkez": semkez(slot), "name": semester_name(slot),
            "available": None, "units": {},
            "message": "No VVZ data cached for this semester (offline build). Run `make vvz`.",
        }
    return cached


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv: list[str]) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from schedule import CACHE_DIR, planned_codes  # local import: avoids a cycle
    from catalog import Catalog
    from model import load_plan

    root = Path(__file__).resolve().parent.parent
    config, courses = load_plan(root, Catalog(refresh=True).lookup)
    from academic import load_calendar
    calendar, message = load_calendar(config.semesters, refresh=True)
    print("academic calendar: " + (message or ", ".join(
        f"{slot} {c['status']}" for slot, c in calendar.items())))
    only = argv[argv.index("--semester") + 1] if "--semester" in argv else None
    client = VVZClient()
    for slot in config.semesters:
        if only and slot != only:
            continue
        codes = planned_codes(courses, slot)
        data = load_semester(slot, codes, CACHE_DIR, refresh=True, client=client)
        found = sum(1 for u in data.get("units", {}).values() if u.get("found"))
        state = {True: "published", False: "not published", None: "unknown"}[data.get("available")]
        print(f"{slot} ({data['semkez']}): {state}; {found}/{len(codes)} courses found"
              + (f" — {data['message']}" if data.get("message") else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
