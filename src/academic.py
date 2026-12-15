"""ETH academic calendar for the semester slots of the plan.

The schedule tab and its ICS export need, per semester, the lecture period and
the lecture-free days. ETH publishes them in the "Academic Calendar"
(https://ethz.ch/staffnet/en/news-and-events/academic-calendar.html), whose
timeline is fed by a public JSON service. Two of its series matter here:

- **370** — "Start of Autumn semester", "End of Spring semester", …;
- **368** — days without classes ("Labour day (no classes)", "Week after
  Easter (no classes)", "Sechseläuten …: no classes from 12.00 h", …).

The relevant entries are cached in ``data/calendar.json``. ``make`` fetches
when a planned semester is not covered yet, ``make vvz`` refreshes, ``make
offline`` uses the cache only. A semester ETH has not published yet gets the
usual pattern (autumn: weeks 38–51, spring: weeks 8–22) marked *provisional*.
Nothing here raises into the build.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_PATH = ROOT / "data" / "calendar.json"
SOURCE_PAGE = "https://ethz.ch/staffnet/en/news-and-events/academic-calendar.html"
FEED_URL = "https://idapps.ethz.ch/pcm-pub-services/v2/entries"
SERIES_SEMESTER = 370
SERIES_NO_CLASSES = 368
CACHE_VERSION = 1
RECHECK = timedelta(hours=12)  # retry at most this often for an uncovered semester
USER_AGENT = "Mozilla/5.0 (compatible; cse-master-planner)"

FROM_TIME_RE = re.compile(r"from (\d{1,2})[.:](\d{2})")


# --------------------------------------------------------------------------- #
# Feed
# --------------------------------------------------------------------------- #

def fetch_entries(timeout: float = 20.0) -> list[dict]:
    """Semester and no-class entries from the ETH calendar feed:
    ``[{"series": 370, "title": "Start of Autumn semester", "dates": [...]}, …]``."""
    params = {
        "rs-first": 0, "rs-size": 9999, "lang": "en", "client-id": "wcms",
        "filters[0].series": f"{SERIES_SEMESTER},{SERIES_NO_CLASSES}",
        "filters[0].min-till-end": -24, "filters[0].max-till-start": 999,
        "filters[0].cals": 2,
    }
    url = FEED_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    return parse_entries(data)


def parse_entries(data: dict) -> list[dict]:
    out = []
    for e in data.get("entry-array", []):
        series = e.get("classification", {}).get("series-id")
        if series not in (SERIES_SEMESTER, SERIES_NO_CLASSES):
            continue
        content = e.get("content", {})
        title = (content.get("title-en") or content.get("title") or "").strip()
        dates = sorted(
            d["date"] for d in e.get("date-time-indication", {}).get("date-with-times-array", [])
            if d.get("date")
        )
        if title and dates:
            out.append({"series": series, "title": title, "dates": dates})
    return out


# --------------------------------------------------------------------------- #
# Per-semester calendar
# --------------------------------------------------------------------------- #

def _slot_info(slot: str) -> tuple[str, int]:
    m = re.fullmatch(r"(HS|FS)(\d{2})", slot)
    if not m:
        raise ValueError(f"not a semester slot: {slot!r}")
    return m.group(1), 2000 + int(m.group(2))


def _boundary(entries: list[dict], kind: str, season: str, year: int) -> str | None:
    """Date of "Start/End of Autumn/Spring semester" in *year*."""
    name = f"{kind} of {'Autumn' if season == 'HS' else 'Spring'} semester".lower()
    for e in entries:
        if e["series"] == SERIES_SEMESTER and e["title"].lower() == name:
            for d in e["dates"]:
                if d.startswith(str(year)):
                    return d
    return None


def _break_name(title: str) -> str:
    name = re.split(r"[(:]", title)[0].strip()
    return name or "No classes"


def _ranges(dates: list[str]) -> list[tuple[str, str]]:
    """Consecutive ISO dates → ``(start, end)`` ranges."""
    out: list[tuple[str, str]] = []
    for d in sorted(dates):
        if out and date.fromisoformat(d) - date.fromisoformat(out[-1][1]) == timedelta(days=1):
            out[-1] = (out[-1][0], d)
        else:
            out.append((d, d))
    return out


def estimate(slot: str) -> dict:
    """The usual lecture period: autumn weeks 38–51, spring weeks 8–22."""
    season, year = _slot_info(slot)
    first, last = (38, 51) if season == "HS" else (8, 22)
    return {
        "classes_start": date.fromisocalendar(year, first, 1).isoformat(),
        "classes_end": date.fromisocalendar(year, last, 5).isoformat(),
        "status": "provisional",
        "breaks": [],
    }


def semester_calendar(entries: list[dict], slot: str) -> dict:
    season, year = _slot_info(slot)
    start = _boundary(entries, "Start", season, year)
    end = _boundary(entries, "End", season, year)
    if not (start and end):
        return estimate(slot)
    breaks = []
    for e in entries:
        if e["series"] != SERIES_NO_CLASSES or "classes!" in e["title"].lower():
            continue
        inside = [d for d in e["dates"] if start <= d <= end]
        m = FROM_TIME_RE.search(e["title"])
        for a, b in _ranges(inside):
            breaks.append({
                "name": _break_name(e["title"]),
                "start": a,
                "end": b,
                "from": f"{int(m.group(1)):02d}:{m.group(2)}" if m else None,
            })
    breaks.sort(key=lambda b: b["start"])
    # A spring semester always has the Easter week off: without it, ETH has
    # published the lecture period but not yet the days without classes.
    status = "partial" if season == "FS" and not breaks else "official"
    return {"classes_start": start, "classes_end": end, "status": status, "breaks": breaks}


def _covered(entries: list[dict], slot: str) -> bool:
    season, year = _slot_info(slot)
    return bool(_boundary(entries, "Start", season, year) and _boundary(entries, "End", season, year))


# --------------------------------------------------------------------------- #
# Cache
# --------------------------------------------------------------------------- #

def _read_cache(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if data.get("version") == CACHE_VERSION else None


def load_calendar(
    slots: list[str],
    *,
    cache_path: Path = CACHE_PATH,
    offline: bool | None = None,
    refresh: bool | None = None,
    fetch=fetch_entries,
) -> tuple[dict[str, dict], str | None]:
    """``({slot: calendar}, message)`` for the plan's semester slots."""
    if offline is None:
        offline = os.environ.get("VVZ_OFFLINE") == "1"
    if refresh is None:
        refresh = os.environ.get("VVZ_REFRESH") == "1"
    cache = _read_cache(cache_path)
    entries = cache["entries"] if cache else []
    message = None

    stale = cache is None or (
        not all(_covered(entries, s) for s in slots)
        and datetime.now() - datetime.fromisoformat(cache["fetched"]) > RECHECK
    )
    if not offline and (refresh or stale):
        try:
            entries = fetch()
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({
                "version": CACHE_VERSION,
                "source": SOURCE_PAGE,
                "fetched": datetime.now().isoformat(timespec="seconds"),
                "entries": entries,
            }, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:  # noqa: BLE001 — never break the build
            message = f"ETH academic calendar unreachable, using {'cache' if cache else 'estimates'} ({e})."
    elif offline and cache is None:
        message = "No cached academic calendar (offline build); using estimates."

    return {slot: semester_calendar(entries, slot) for slot in slots}, message
