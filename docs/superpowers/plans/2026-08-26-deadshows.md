# deadshows Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a scraper, dashboard, calendar feed, and scheduled GitHub Pages deploy that aggregates Grateful Dead tribute-band shows across the Midwest plus the Denver and Las Vegas metros.

**Architecture:** A Python CLI (`gdshows.py`) orchestrates five independent adapter functions (four venue/directory adapters in `venue_adapters.py`, one touring adapter in `touring_adapters.py`), pushes every row through one shared region assigner, filters, dedupes, and writes JSON/CSV/ICS. A single-file `index.html` renders the JSON. A GitHub Action rebuilds and deploys daily.

**Tech Stack:** Python 3.12, requests, beautifulsoup4, lxml, pytest (dev), Playwright (dev helper only), vanilla HTML/CSS/JS, GitHub Actions + Pages.

**Spec:** `docs/superpowers/specs/2026-08-26-deadshows-design.md`

## Global Constraints

- Runtime dependencies are exactly: requests, beautifulsoup4, lxml. Nothing else in the scheduled run.
- Playwright is a dev dependency used only by `find_seated_id.py`; never imported by `gdshows.py`, `venue_adapters.py`, or `touring_adapters.py`.
- No em dashes anywhere in code comments or docs.
- Every network call sends a browser-like User-Agent and an explicit timeout (use the shared `http_get` helper).
- One source failing must log to stderr and continue; it must never abort the run.
- Full states: MO, KS, IA, NE, IL, IN, OH, MI, WI, MN, ND, SD, OK, AR. Anchored: CO within 80 mi of (39.7392, -104.9903); NV within 80 mi of (36.1699, -115.1398).
- Adapters import from `gdshows`; `gdshows` imports adapter modules only inside functions (lazy) to avoid circular imports.
- Sentence-case headings in all docs and UI copy.
- Run tests before marking any task complete.

---

### Task 1: Scaffolding, Show dataclass, dedupe, http helper

**Files:**
- Create: `gdshows.py`, `tests/conftest.py`, `tests/test_core.py`, `.gitignore`, `requirements.txt`, `requirements-dev.txt`

**Interfaces:**
- Produces: `Show` dataclass with fields `band: str, date: datetime.date | None, raw_date: str, venue: str, city: str, state: str, source: str, region: str | None = None, event_url: str | None = None, distance_mi: float | None = None`
- Produces: `dedupe_key(show) -> tuple`, `dedupe(shows: list[Show]) -> list[Show]` (keeps first occurrence)
- Produces: `http_get(url, headers=None, **kwargs) -> requests.Response` with `USER_AGENT` and `TIMEOUT = 20`

- [ ] **Step 1: Write support files**

`.gitignore`:
```
__pycache__/
.pytest_cache/
site/
geocode_cache.json
.venv/
```

`requirements.txt`:
```
requests
beautifulsoup4
lxml
```

`requirements-dev.txt`:
```
-r requirements.txt
pytest
```

`tests/conftest.py`:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
```

Create a venv and install dev deps:
```bash
cd ~/Projects/deadshows
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

- [ ] **Step 2: Write the failing tests**

`tests/test_core.py`:
```python
import datetime as dt

from gdshows import Show, dedupe


def make(band="KC Bones", date=dt.date(2026, 9, 4), city="Kansas City", **kw):
    base = dict(band=band, date=date, raw_date="Fri Sep 4", venue="Mike Kelly's Westsider",
                city=city, state="MO", source="mike_kellys")
    base.update(kw)
    return Show(**base)


def test_show_defaults():
    s = make()
    assert s.region is None
    assert s.event_url is None
    assert s.distance_mi is None


def test_dedupe_case_insensitive_band_and_city():
    a = make(band="KC Bones", city="Kansas City")
    b = make(band="kc bones", city="KANSAS CITY", venue="Different Venue")
    out = dedupe([a, b])
    assert out == [a]


def test_dedupe_keeps_distinct_dates():
    a = make(date=dt.date(2026, 9, 4))
    b = make(date=dt.date(2026, 9, 5))
    assert len(dedupe([a, b])) == 2
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_core.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'gdshows'`

- [ ] **Step 4: Write the implementation**

`gdshows.py`:
```python
"""deadshows: aggregate Grateful Dead tribute shows into JSON, CSV, and ICS.

Orchestration, region model, shared parsing helpers, and output writers.
Adapters live in venue_adapters.py and touring_adapters.py and import the
helpers defined here; this module imports the adapter modules only inside
functions to avoid circular imports.

Excluded sources, on purpose:
- Bandsintown and Songkick: artist-scoped APIs whose terms forbid
  aggregating other artists' events, and the endpoints 403 scrapers.
- Facebook events: no open API. This is why local KC coverage lags.
- GoDaddy/Wix/Squarespace in-page tour builders (e.g. Terrapin Flyer):
  no clean public API, and per-site headless scrapers are too brittle.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import requests

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
              "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")
TIMEOUT = 20


@dataclass
class Show:
    band: str
    date: dt.date | None
    raw_date: str
    venue: str
    city: str
    state: str
    source: str
    region: str | None = None
    event_url: str | None = None
    distance_mi: float | None = None


def http_get(url: str, headers: dict | None = None, **kwargs) -> requests.Response:
    merged = {"User-Agent": USER_AGENT}
    if headers:
        merged.update(headers)
    return requests.get(url, headers=merged, timeout=TIMEOUT, **kwargs)


def dedupe_key(show: Show) -> tuple:
    return (show.band.strip().lower(), show.date, show.city.strip().lower())


def dedupe(shows: list[Show]) -> list[Show]:
    seen: set[tuple] = set()
    out: list[Show] = []
    for s in shows:
        k = dedupe_key(s)
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
    return out
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_core.py -v`
Expected: 3 PASS

- [ ] **Step 6: Commit**

```bash
git add .gitignore requirements.txt requirements-dev.txt tests/ gdshows.py
git commit -m "feat: scaffolding, Show dataclass, dedupe, http helper"
```

---

### Task 2: Lenient date parser with typo-year rule

**Files:**
- Modify: `gdshows.py` (append)
- Test: `tests/test_dates.py`

**Interfaces:**
- Consumes: nothing new
- Produces: `parse_show_date(raw: str, today: datetime.date) -> datetime.date | None` and `TIME_RE` (compiled regex matching trailing time tokens such as "8pm", "3-5pm", "6:00PM", "8:30")

Rules the parser must implement:
1. Split off a " / " suffix (directory format "Thu Sep 2 2027 / 6:00PM"). The spaced slash matters; "8/27" must survive.
2. Strip a trailing time token via `TIME_RE`.
3. Accept numeric M/D, M/D/YY, M/D/YYYY anywhere in the string and month-name forms ("Sep 4", "Sep 2 2027") with optional weekday prefix.
4. Typo-year rule: a parsed year later than `today.year + 1` is discarded.
5. Missing year: assume `today.year`; if the result is more than 30 days in the past, roll to `today.year + 1`.
6. Unparseable input returns None (never raises).

- [ ] **Step 1: Write the failing tests**

`tests/test_dates.py`:
```python
import datetime as dt

from gdshows import parse_show_date

TODAY = dt.date(2026, 8, 26)


def test_directory_full_form():
    assert parse_show_date("Thu Sep 2 2027 / 6:00PM", TODAY) == dt.date(2027, 9, 2)


def test_directory_no_year():
    assert parse_show_date("Fri Sep 4 / 8:30", TODAY) == dt.date(2026, 9, 4)


def test_typo_year_dropped_and_reinferred():
    assert parse_show_date("Sep 2 2031", TODAY) == dt.date(2026, 9, 2)


def test_missing_year_rolls_forward_when_past():
    assert parse_show_date("Jan 15", TODAY) == dt.date(2027, 1, 15)


def test_missing_year_recent_past_stays_this_year():
    assert parse_show_date("Aug 10", TODAY) == dt.date(2026, 8, 10)


def test_numeric_md():
    assert parse_show_date("8/27", TODAY) == dt.date(2026, 8, 27)


def test_numeric_mdyy():
    assert parse_show_date("9/12/26", TODAY) == dt.date(2026, 9, 12)


def test_numeric_full_datetime_string():
    assert parse_show_date("9/12/2026 8:00:00 PM", TODAY) == dt.date(2026, 9, 12)


def test_trailing_time_stripped():
    assert parse_show_date("Sep 4 8pm", TODAY) == dt.date(2026, 9, 4)
    assert parse_show_date("Sep 4 3-5pm", TODAY) == dt.date(2026, 9, 4)


def test_garbage_returns_none():
    assert parse_show_date("TBA", TODAY) is None
    assert parse_show_date("", TODAY) is None
    assert parse_show_date("Feb 30", TODAY) is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_dates.py -v`
Expected: FAIL with ImportError (parse_show_date not defined)

- [ ] **Step 3: Write the implementation**

Append to `gdshows.py`:
```python
import re

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun",
     "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

# Trailing time tokens: "8pm", "3-5pm", "6:00PM", "8:30". Anchored at the
# end so a bare day number ("Sep 4") is never eaten.
TIME_RE = re.compile(
    r"(?:\d{1,2}(?::\d{2})?\s*-\s*)?\d{1,2}(?::\d{2})(?::\d{2})?\s*(?:am|pm)?\s*$"
    r"|\d{1,2}\s*(?:am|pm)\s*$"
    r"|(?:\d{1,2}(?::\d{2})?\s*-\s*)\d{1,2}(?::\d{2})?\s*(?:am|pm)\s*$",
    re.IGNORECASE)

_NUM_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_NAME_RE = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})"
    r"(?:,?\s+(\d{4}))?", re.IGNORECASE)


def parse_show_date(raw: str, today: dt.date) -> dt.date | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip().split(" / ")[0]
    text = TIME_RE.sub("", text).strip(" -,")

    year = month = day = None
    m = _NUM_RE.search(text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        if m.group(3):
            year = int(m.group(3))
            if year < 100:
                year += 2000
    else:
        m = _NAME_RE.search(text)
        if not m:
            return None
        month = MONTHS[m.group(1).lower()[:3]]
        day = int(m.group(2))
        if m.group(3):
            year = int(m.group(3))

    if year is not None and year > today.year + 1:
        year = None  # submitter typo; re-infer below
    if year is None:
        try:
            candidate = dt.date(today.year, month, day)
        except ValueError:
            return None
        if candidate < today - dt.timedelta(days=30):
            candidate = dt.date(today.year + 1, month, day)
        return candidate
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None
```

Note: `import re` goes at the top of the file with the other imports, not mid-file.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_dates.py tests/test_core.py -v`
Expected: all PASS. If `test_numeric_full_datetime_string` fails because TIME_RE ate part of the string, remember the numeric regex searches the original date portion; the M/D/YYYY match does not need time stripping to succeed.

- [ ] **Step 5: Commit**

```bash
git add gdshows.py tests/test_dates.py
git commit -m "feat: lenient date parser with typo-year inference"
```

---

### Task 3: Region model (gazetteer, haversine, assign_region, geocode fallback)

**Files:**
- Modify: `gdshows.py` (append)
- Test: `tests/test_regions.py`

**Interfaces:**
- Consumes: `Show`, `http_get`
- Produces: `FULL_STATES: set[str]`, `ANCHORS: dict[str, tuple[str, float, float, float]]` mapping state to (region label, lat, lon, radius miles), `GAZETTEER: dict[tuple[str, str], tuple[float, float]]` keyed on (city lower, STATE), `haversine_miles(lat1, lon1, lat2, lon2) -> float`, `assign_region(show: Show, geocode: bool = False, cache_path: str = "geocode_cache.json") -> Show | None`, `geocode_city(city: str, state: str, cache_path: str) -> tuple[float, float] | None`

- [ ] **Step 1: Write the failing tests**

`tests/test_regions.py`:
```python
import datetime as dt

from gdshows import Show, assign_region, haversine_miles


def make(city, state):
    return Show(band="Dark Star Orchestra", date=dt.date(2026, 10, 1),
                raw_date="Oct 1", venue="Somewhere", city=city, state=state,
                source="seated")


def test_haversine_denver_to_morrison():
    d = haversine_miles(39.7392, -104.9903, 39.6536, -105.1911)
    assert 5 < d < 20


def test_full_state_is_midwest():
    s = assign_region(make("Kansas City", "MO"))
    assert s is not None
    assert s.region == "Midwest"
    assert s.distance_mi is None


def test_anchored_in_radius():
    s = assign_region(make("Morrison", "CO"))
    assert s is not None
    assert s.region == "Denver"
    assert s.distance_mi is not None and s.distance_mi < 80


def test_anchored_out_of_radius_dropped():
    assert assign_region(make("Pueblo", "CO")) is None


def test_vegas_metro():
    s = assign_region(make("Henderson", "NV"))
    assert s is not None
    assert s.region == "Vegas"


def test_unknown_anchored_city_dropped_without_geocode():
    assert assign_region(make("Nowhereville", "CO")) is None


def test_out_of_footprint_state_dropped():
    assert assign_region(make("Nashville", "TN")) is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_regions.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `gdshows.py` (with `import json`, `import math`, `import os`, `import sys`, `import time` moved to the top imports):
```python
FULL_STATES = {"MO", "KS", "IA", "NE", "IL", "IN", "OH", "MI",
               "WI", "MN", "ND", "SD", "OK", "AR"}

# state -> (region label, anchor lat, anchor lon, radius miles)
ANCHORS = {
    "CO": ("Denver", 39.7392, -104.9903, 80.0),
    "NV": ("Vegas", 36.1699, -115.1398, 80.0),
}

# (city lower, STATE) -> (lat, lon). Covers the Front Range and Vegas
# Valley cities likely to appear; --geocode handles the rest.
GAZETTEER = {
    ("denver", "CO"): (39.7392, -104.9903),
    ("aurora", "CO"): (39.7294, -104.8319),
    ("lakewood", "CO"): (39.7047, -105.0814),
    ("littleton", "CO"): (39.6133, -105.0166),
    ("englewood", "CO"): (39.6478, -104.9878),
    ("arvada", "CO"): (39.8028, -105.0875),
    ("westminster", "CO"): (39.8367, -105.0372),
    ("thornton", "CO"): (39.8680, -104.9719),
    ("broomfield", "CO"): (39.9205, -105.0866),
    ("boulder", "CO"): (40.0150, -105.2705),
    ("longmont", "CO"): (40.1672, -105.1019),
    ("golden", "CO"): (39.7555, -105.2211),
    ("morrison", "CO"): (39.6536, -105.1911),
    ("centennial", "CO"): (39.5807, -104.8772),
    ("parker", "CO"): (39.5186, -104.7614),
    ("castle rock", "CO"): (39.3722, -104.8561),
    ("wheat ridge", "CO"): (39.7661, -105.0772),
    ("commerce city", "CO"): (39.8083, -104.9339),
    ("greeley", "CO"): (40.4233, -104.7091),
    ("loveland", "CO"): (40.3978, -105.0750),
    ("fort collins", "CO"): (40.5853, -105.0844),
    ("colorado springs", "CO"): (38.8339, -104.8214),
    ("black hawk", "CO"): (39.7961, -105.4917),
    ("central city", "CO"): (39.8022, -105.5142),
    ("idaho springs", "CO"): (39.7425, -105.5133),
    ("nederland", "CO"): (39.9614, -105.5108),
    ("estes park", "CO"): (40.3772, -105.5217),
    ("dillon", "CO"): (39.6303, -106.0434),
    ("breckenridge", "CO"): (39.4817, -106.0384),
    ("evergreen", "CO"): (39.6333, -105.3172),
    ("pueblo", "CO"): (38.2544, -104.6091),
    ("las vegas", "NV"): (36.1699, -115.1398),
    ("north las vegas", "NV"): (36.1989, -115.1175),
    ("henderson", "NV"): (36.0397, -114.9819),
    ("boulder city", "NV"): (35.9789, -114.8319),
    ("paradise", "NV"): (36.0972, -115.1467),
    ("spring valley", "NV"): (36.1081, -115.2450),
    ("enterprise", "NV"): (36.0253, -115.2419),
    ("summerlin", "NV"): (36.1866, -115.3234),
    ("mesquite", "NV"): (36.8055, -114.0672),
    ("pahrump", "NV"): (36.2083, -115.9839),
    ("primm", "NV"): (35.6119, -115.3878),
    ("laughlin", "NV"): (35.1678, -114.5728),
    ("reno", "NV"): (39.5296, -119.8138),
}


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode_city(city: str, state: str, cache_path: str) -> tuple[float, float] | None:
    """Nominatim fallback: 1 request per second, cached in a JSON file."""
    key = f"{city.strip().lower()},{state}"
    cache: dict = {}
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            cache = json.load(f)
    if key in cache:
        val = cache[key]
        return tuple(val) if val else None
    try:
        resp = http_get("https://nominatim.openstreetmap.org/search",
                        params={"q": f"{city}, {state}, USA",
                                "format": "json", "limit": 1})
        time.sleep(1)
        rows = resp.json()
        val = (float(rows[0]["lat"]), float(rows[0]["lon"])) if rows else None
    except Exception as exc:
        print(f"geocode failed for {key}: {exc}", file=sys.stderr)
        return None
    cache[key] = val
    with open(cache_path, "w") as f:
        json.dump(cache, f, indent=0)
    return val


def assign_region(show: Show, geocode: bool = False,
                  cache_path: str = "geocode_cache.json") -> Show | None:
    state = (show.state or "").strip().upper()
    if state in FULL_STATES:
        show.region = "Midwest"
        return show
    if state in ANCHORS:
        label, alat, alon, radius = ANCHORS[state]
        coords = GAZETTEER.get(((show.city or "").strip().lower(), state))
        if coords is None and geocode:
            coords = geocode_city(show.city, state, cache_path)
        if coords is None:
            print(f"dropped (no coords): {show.city}, {state}", file=sys.stderr)
            return None
        dist = haversine_miles(alat, alon, coords[0], coords[1])
        if dist > radius:
            return None
        show.region = label
        show.distance_mi = round(dist, 1)
        return show
    return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/ -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add gdshows.py tests/test_regions.py
git commit -m "feat: region model with gazetteer, haversine, geocode fallback"
```

---

### Task 4: Dead-relevance filter and look-ahead window

**Files:**
- Modify: `gdshows.py` (append)
- Test: `tests/test_filters.py`

**Interfaces:**
- Consumes: `Show`
- Produces: `DEAD_TERMS: list[str]`, `is_dead_related(text: str) -> bool`, `apply_window(shows: list[Show], weeks: int, today: datetime.date) -> tuple[list[Show], list[Show]]` returning (dated shows within `today - 30 days` through `today + weeks`, undated shows held for review). Dated shows outside the window are dropped.

- [ ] **Step 1: Write the failing tests**

`tests/test_filters.py`:
```python
import datetime as dt

from gdshows import Show, apply_window, is_dead_related

TODAY = dt.date(2026, 8, 26)


def make(date, band="Anyone"):
    return Show(band=band, date=date, raw_date="x", venue="v", city="c",
                state="MO", source="test")


def test_dead_terms_match_case_insensitively():
    assert is_dead_related("Grateful Dead Tribute Night")
    assert is_dead_related("JAKE'S LEG")
    assert is_dead_related("An Evening of Jerry Garcia Band")
    assert is_dead_related("Shakedown Strings")


def test_non_dead_show_rejected():
    assert not is_dead_related("Polka Explosion")
    assert not is_dead_related("Metallica tribute")


def test_window_keeps_future_within_weeks():
    kept, held = apply_window([make(TODAY + dt.timedelta(days=7))], 26, TODAY)
    assert len(kept) == 1 and held == []


def test_window_drops_beyond_horizon():
    kept, _ = apply_window([make(TODAY + dt.timedelta(weeks=27))], 26, TODAY)
    assert kept == []


def test_window_keeps_recent_past_for_toggle():
    kept, _ = apply_window([make(TODAY - dt.timedelta(days=10))], 26, TODAY)
    assert len(kept) == 1


def test_window_drops_old_past():
    kept, _ = apply_window([make(TODAY - dt.timedelta(days=45))], 26, TODAY)
    assert kept == []


def test_undated_goes_to_held():
    kept, held = apply_window([make(None)], 26, TODAY)
    assert kept == [] and len(held) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_filters.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `gdshows.py`:
```python
# Keyword filter for mixed-genre rooms (Knuckleheads, recordBar). Mike
# Kelly's is never filtered; the directory and Seated feeds are
# Dead-relevant by construction.
DEAD_TERMS = [
    "grateful", "dead", "jerry", "garcia", "terrapin", "jgb", "shakedown",
    "dark star", "china cat", "uncle john", "wharf rat", "playin",
    "cornbread", "scarlet", "fire on the mountain",
    "kc bones", "play dead", "the schwag", "jake's leg", "better off dead",
    "dupree's diamonds", "shakedown strings",
]


def is_dead_related(text: str) -> bool:
    t = (text or "").lower()
    return any(term in t for term in DEAD_TERMS)


def apply_window(shows: list[Show], weeks: int,
                 today: dt.date) -> tuple[list[Show], list[Show]]:
    lo = today - dt.timedelta(days=30)
    hi = today + dt.timedelta(weeks=weeks)
    kept = [s for s in shows if s.date and lo <= s.date <= hi]
    held = [s for s in shows if s.date is None]
    return kept, held
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/ -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add gdshows.py tests/test_filters.py
git commit -m "feat: dead-relevance filter and look-ahead window"
```

---

### Task 5: Output writers (JSON, CSV, ICS)

**Files:**
- Modify: `gdshows.py` (append)
- Test: `tests/test_outputs.py`

**Interfaces:**
- Consumes: `Show`, `dedupe_key`
- Produces: `show_to_dict(show) -> dict` (date as ISO string or None), `write_json(shows, held, path, generated_at: datetime.datetime)`, `write_csv(shows, path)`, `write_ics(shows, path)`. CSV columns in order: band, date, raw_date, venue, city, state, region, source, event_url, distance_mi. ICS: all-day VEVENTs, SUMMARY "Band @ Venue", LOCATION "City, ST", URL when present, UID = sha1 of the dedupe key + "@deadshows", CRLF line endings.

- [ ] **Step 1: Write the failing tests**

`tests/test_outputs.py`:
```python
import csv
import datetime as dt
import json

from gdshows import Show, write_csv, write_ics, write_json


def make():
    return Show(band="Jake's Leg", date=dt.date(2026, 9, 4), raw_date="Sep 4",
                venue="Broadway Oyster Bar", city="St. Louis", state="MO",
                source="directory", region="Midwest",
                event_url="https://example.com/ev")


def test_write_json(tmp_path):
    p = tmp_path / "gd_shows.json"
    gen = dt.datetime(2026, 8, 26, 12, 0, tzinfo=dt.timezone.utc)
    write_json([make()], [], str(p), gen)
    data = json.loads(p.read_text())
    assert data["generated_at"].startswith("2026-08-26T12:00")
    assert data["count"] == 1
    assert data["shows"][0]["band"] == "Jake's Leg"
    assert data["shows"][0]["date"] == "2026-09-04"
    assert data["held_for_review"] == []


def test_write_csv(tmp_path):
    p = tmp_path / "gd_shows.csv"
    write_csv([make()], str(p))
    rows = list(csv.DictReader(p.open()))
    assert rows[0]["band"] == "Jake's Leg"
    assert rows[0]["date"] == "2026-09-04"
    assert rows[0]["region"] == "Midwest"


def test_write_ics(tmp_path):
    p = tmp_path / "gd_shows.ics"
    write_ics([make()], str(p))
    text = p.read_text()
    assert "BEGIN:VCALENDAR" in text
    assert "SUMMARY:Jake's Leg @ Broadway Oyster Bar" in text
    assert "DTSTART;VALUE=DATE:20260904" in text
    assert "LOCATION:St. Louis\\, MO" in text
    assert "URL:https://example.com/ev" in text
    assert "\r\n" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_outputs.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `gdshows.py` (add `import csv` and `import hashlib` to the top imports):
```python
CSV_COLUMNS = ["band", "date", "raw_date", "venue", "city", "state",
               "region", "source", "event_url", "distance_mi"]


def show_to_dict(show: Show) -> dict:
    return {
        "band": show.band,
        "date": show.date.isoformat() if show.date else None,
        "raw_date": show.raw_date,
        "venue": show.venue,
        "city": show.city,
        "state": show.state,
        "region": show.region,
        "source": show.source,
        "event_url": show.event_url,
        "distance_mi": show.distance_mi,
    }


def write_json(shows: list[Show], held: list[Show], path: str,
               generated_at: dt.datetime) -> None:
    payload = {
        "generated_at": generated_at.isoformat(),
        "count": len(shows),
        "shows": [show_to_dict(s) for s in shows],
        "held_for_review": [show_to_dict(s) for s in held],
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=1)


def write_csv(shows: list[Show], path: str) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for s in shows:
            w.writerow(show_to_dict(s))


def _ics_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;")
                .replace(",", "\\,").replace("\n", "\\n"))


def write_ics(shows: list[Show], path: str) -> None:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//deadshows//gd_shows//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Dead cover shows"]
    for s in shows:
        if not s.date:
            continue
        uid = hashlib.sha1(repr(dedupe_key(s)).encode()).hexdigest()
        end = s.date + dt.timedelta(days=1)
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@deadshows",
            f"DTSTAMP:{s.date.strftime('%Y%m%d')}T000000Z",
            f"DTSTART;VALUE=DATE:{s.date.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{end.strftime('%Y%m%d')}",
            f"SUMMARY:{_ics_escape(s.band)} @ {_ics_escape(s.venue)}",
            f"LOCATION:{_ics_escape(s.city)}\\, {s.state}",
        ]
        if s.event_url:
            lines.append(f"URL:{s.event_url}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    with open(path, "w", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")
```

Note on LOCATION: the test expects `St. Louis\, MO`; `_ics_escape` the city, then append the literal escaped comma and state as shown.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/ -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add gdshows.py tests/test_outputs.py
git commit -m "feat: JSON, CSV, and ICS writers"
```

---

### Task 6: Directory adapter (gratefuldeadtributebands.com)

**Files:**
- Create: `venue_adapters.py`
- Test: `tests/test_directory.py`

**Interfaces:**
- Consumes: `Show`, `parse_show_date`, `http_get` from `gdshows`
- Produces: `parse_directory_html(html: str, state: str, today: datetime.date) -> list[Show]`, `fetch_directory(states: list[str], today: datetime.date) -> list[Show]`. Source string: `"directory"`.

- [ ] **Step 1: Write the failing tests**

`tests/test_directory.py`:
```python
import datetime as dt

from venue_adapters import parse_directory_html

TODAY = dt.date(2026, 8, 26)

HTML = """
<html><body>
<table>
 <tr><td>Band</td><td>Home City</td></tr>
 <tr><td>Jake's Leg</td><td>St. Louis, MO</td></tr>
 <tr><td>The Schwag</td><td>Lake of the Ozarks, MO</td></tr>
</table>
<table>
 <tr><td>Band</td><td>Date</td><td>Venue</td><td>City</td></tr>
 <tr><td>Jake's LegBroadway Oyster Bar</td><td>Fri Sep 4 / 8:30</td>
     <td>Broadway Oyster Bar</td><td>St. Louis</td></tr>
 <tr><td>The Schwag</td><td>Thu Sep 2 2031 / 6:00PM</td>
     <td>The Blue Note</td><td>Columbia</td></tr>
</table>
</body></html>
"""


def test_parses_rows_and_cleans_jammed_band_names():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert len(shows) == 2
    assert shows[0].band == "Jake's Leg"
    assert shows[0].date == dt.date(2026, 9, 4)
    assert shows[0].venue == "Broadway Oyster Bar"
    assert shows[0].city == "St. Louis"
    assert shows[0].state == "MO"
    assert shows[0].source == "directory"


def test_typo_year_reinferred():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert shows[1].date == dt.date(2026, 9, 2)


def test_empty_page_returns_empty_list_not_error():
    assert parse_directory_html("<html><body></body></html>", "KS", TODAY) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_directory.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write the implementation**

`venue_adapters.py`:
```python
"""Venue and directory adapters. Each fetch_* returns list[Show] and is
called inside a try/except by the orchestrator, so raising is acceptable;
never call sys.exit. See gdshows.py docstring for excluded sources."""

from __future__ import annotations

import datetime as dt
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from gdshows import Show, TIME_RE, http_get, parse_show_date

DIRECTORY_URL = "http://gratefuldeadtributebands.com/showBandData.php?state={state}"


def _table_header_text(table) -> str:
    row = table.find("tr")
    return row.get_text(" ", strip=True).lower() if row else ""


def parse_directory_html(html: str, state: str, today: dt.date) -> list[Show]:
    soup = BeautifulSoup(html, "lxml")
    known_bands: list[str] = []
    schedule_rows = []
    for table in soup.find_all("table"):
        header = _table_header_text(table)
        if "home city" in header:
            for tr in table.find_all("tr")[1:]:
                cells = tr.find_all("td")
                if cells:
                    name = cells[0].get_text(" ", strip=True)
                    if name:
                        known_bands.append(name)
        elif "date" in header and "venue" in header:
            schedule_rows.extend(table.find_all("tr")[1:])

    shows: list[Show] = []
    for tr in schedule_rows:
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(cells) < 4:
            continue
        band_cell, raw_date, venue, city = cells[0], cells[1], cells[2], cells[3]
        band = band_cell
        for kb in sorted(known_bands, key=len, reverse=True):
            if band_cell.lower().startswith(kb.lower()):
                band = kb
                break
        shows.append(Show(band=band, date=parse_show_date(raw_date, today),
                          raw_date=raw_date, venue=venue, city=city,
                          state=state, source="directory"))
    return shows


def fetch_directory(states: list[str], today: dt.date) -> list[Show]:
    shows: list[Show] = []
    for state in states:
        try:
            resp = http_get(DIRECTORY_URL.format(state=state))
            # Served as windows-1252; forcing cp1252 avoids mojibake.
            resp.encoding = "cp1252"
            shows.extend(parse_directory_html(resp.text, state, today))
        except Exception as exc:
            # An empty or failed state is thin coverage, not a fatal error.
            print(f"directory {state} failed: {exc}", file=sys.stderr)
    return shows
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_directory.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
git add venue_adapters.py tests/test_directory.py
git commit -m "feat: gratefuldeadtributebands.com directory adapter"
```

---

### Task 7: Knuckleheads adapter (Etix JSON widget)

**Files:**
- Modify: `venue_adapters.py` (append)
- Test: `tests/test_knuckleheads.py`

**Interfaces:**
- Consumes: `Show`, `parse_show_date`, `http_get`
- Produces: `parse_knuckleheads_records(records: list[dict], today: datetime.date) -> list[Show]`, `fetch_knuckleheads(today: datetime.date) -> list[Show]`. Source string: `"knuckleheads"`. Venue "Knuckleheads", city "Kansas City", state "MO". Ticket URL `https://tickets.knuckleheadskc.com/eventperformances.asp?evt={EventID}`.

- [ ] **Step 1: Write the failing tests**

`tests/test_knuckleheads.py`:
```python
import datetime as dt

from venue_adapters import parse_knuckleheads_records

TODAY = dt.date(2026, 8, 26)

RECORDS = [
    {"Event": "Play Dead", "PerformanceDateTime": "9/12/2026 8:00:00 PM",
     "EventID": "12345"},
    {"Event": "Polka Explosion", "PerformanceDateTime": "9/13/2026 7:00:00 PM",
     "EventID": "12346"},
]


def test_parses_records():
    shows = parse_knuckleheads_records(RECORDS, TODAY)
    assert len(shows) == 2
    s = shows[0]
    assert s.band == "Play Dead"
    assert s.date == dt.date(2026, 9, 12)
    assert s.venue == "Knuckleheads"
    assert s.city == "Kansas City"
    assert s.state == "MO"
    assert s.source == "knuckleheads"
    assert s.event_url == "https://tickets.knuckleheadskc.com/eventperformances.asp?evt=12345"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_knuckleheads.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `venue_adapters.py`:
```python
# Knuckleheads: use the Etix widget JSON on the tickets subdomain. The
# main knuckleheadskc.com site returns 503 to bots; do not scrape it.
KH_URL = "https://tickets.knuckleheadskc.com/include/widgets/events/performancelist.asp"
KH_HEADERS = {"X-Requested-With": "XMLHttpRequest",
              "Referer": "https://tickets.knuckleheadskc.com/"}


def parse_knuckleheads_records(records: list[dict], today: dt.date) -> list[Show]:
    shows: list[Show] = []
    for rec in records:
        name = (rec.get("Event") or "").strip()
        raw = (rec.get("PerformanceDateTime") or "").strip()
        eid = rec.get("EventID")
        if not name:
            continue
        url = (f"https://tickets.knuckleheadskc.com/eventperformances.asp?evt={eid}"
               if eid else None)
        shows.append(Show(band=name, date=parse_show_date(raw, today),
                          raw_date=raw, venue="Knuckleheads",
                          city="Kansas City", state="MO",
                          source="knuckleheads", event_url=url))
    return shows


def fetch_knuckleheads(today: dt.date) -> list[Show]:
    records: list[dict] = []
    page = 1
    while True:
        resp = http_get(KH_URL, params={"action": "perf", "page": page},
                        headers=KH_HEADERS)
        data = resp.json()
        batch = data.get("performance") or []
        records.extend(batch)
        total = int(data.get("perfCount") or 0)
        if not batch or len(records) >= total or page > 40:
            break
        page += 1
    return parse_knuckleheads_records(records, today)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_knuckleheads.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add venue_adapters.py tests/test_knuckleheads.py
git commit -m "feat: Knuckleheads Etix JSON adapter"
```

---

### Task 8: recordBar adapter (Webflow shows page)

**Files:**
- Modify: `venue_adapters.py` (append)
- Test: `tests/test_recordbar.py`

**Interfaces:**
- Consumes: `Show`, `parse_show_date`, `http_get`
- Produces: `parse_recordbar_html(html: str, today: datetime.date) -> list[Show]`, `fetch_recordbar(today: datetime.date) -> list[Show]`. Source string: `"recordbar"`. Venue "recordBar", city "Kansas City", state "MO".

- [ ] **Step 1: Write the failing tests**

`tests/test_recordbar.py`:
```python
import datetime as dt

from venue_adapters import parse_recordbar_html

TODAY = dt.date(2026, 8, 26)

HTML = """
<html><body>
<div class="uui-layout88_item w-dyn-item">
  <div>Aug 27 7:00 pm</div>
  <div>Dark Star Revue</div>
  <a href="/event/dark-star-revue">Buy Tickets</a>
</div>
<div class="uui-layout88_item w-dyn-item">
  <div>Sep 15 8:00 pm</div>
  <div>Shoegaze Night</div>
  <a href="https://tix.example.com/sg">Buy Tickets</a>
</div>
</body></html>
"""


def test_parses_items():
    shows = parse_recordbar_html(HTML, TODAY)
    assert len(shows) == 2
    s = shows[0]
    assert s.band == "Dark Star Revue"
    assert s.date == dt.date(2026, 8, 27)
    assert s.venue == "recordBar"
    assert s.source == "recordbar"
    assert s.event_url == "https://www.therecordbar.com/event/dark-star-revue"


def test_absolute_href_kept():
    shows = parse_recordbar_html(HTML, TODAY)
    assert shows[1].event_url == "https://tix.example.com/sg"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_recordbar.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `venue_adapters.py`:
```python
# recordBar: the Webflow page at /shows. The /calendar and /events paths 404.
RB_URL = "https://www.therecordbar.com/shows"
_RB_DATE_RE = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}",
    re.IGNORECASE)


def parse_recordbar_html(html: str, today: dt.date) -> list[Show]:
    soup = BeautifulSoup(html, "lxml")
    shows: list[Show] = []
    for item in soup.select("div.uui-layout88_item"):
        parts = [p.strip() for p in item.get_text("|", strip=True).split("|")
                 if p.strip()]
        date_part = next((p for p in parts if _RB_DATE_RE.search(p)), None)
        title = next((p for p in parts
                      if p != date_part and "buy tickets" not in p.lower()), None)
        if not date_part or not title:
            continue
        a = item.find("a", href=True)
        url = urljoin(RB_URL, a["href"]) if a else None
        shows.append(Show(band=title, date=parse_show_date(date_part, today),
                          raw_date=date_part, venue="recordBar",
                          city="Kansas City", state="MO",
                          source="recordbar", event_url=url))
    return shows


def fetch_recordbar(today: dt.date) -> list[Show]:
    resp = http_get(RB_URL)
    return parse_recordbar_html(resp.text, today)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_recordbar.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add venue_adapters.py tests/test_recordbar.py
git commit -m "feat: recordBar Webflow adapter"
```

---

### Task 9: Mike Kelly's Westsider adapter with kclive411 fallback

**Files:**
- Modify: `venue_adapters.py` (append)
- Test: `tests/test_mikekellys.py`

**Interfaces:**
- Consumes: `Show`, `TIME_RE`, `parse_show_date`, `http_get`
- Produces: `parse_mike_kellys_text(text: str, today: datetime.date) -> list[Show]`, `parse_kclive411_html(html: str, today: datetime.date) -> list[Show]`, `fetch_mike_kellys(today: datetime.date) -> list[Show]` (primary page over plain HTTP, fallback to kclive411 when the primary raises or parses to zero rows). Source string: `"mike_kellys"`. Venue "Mike Kelly's Westsider", city "Kansas City", state "MO".

- [ ] **Step 1: Write the failing tests**

`tests/test_mikekellys.py`:
```python
import datetime as dt

from venue_adapters import parse_kclive411_html, parse_mike_kellys_text

TODAY = dt.date(2026, 8, 26)

PAGE_TEXT = """
August 2026
Fri 8/28 - KC Bones 8pm
Sat 8/29 - Play Dead // Dupree's Diamonds 7pm
September 2026
Wed 9/2 - Open Jam 3-5pm
"""

KCLIVE_HTML = """
<html><body>
<div class="frm12">8/28/26 8pm KC Bones @ Mike Kelly's Westsider</div>
<div class="frm12">8/29/26 7pm Play Dead @ Mike Kelly's Westsider</div>
<div class="frm12">8/29/26 9pm Some Band @ Elsewhere Lounge</div>
</body></html>
"""


def test_parses_rows_with_month_headers():
    shows = parse_mike_kellys_text(PAGE_TEXT, TODAY)
    bands = [s.band for s in shows]
    assert "KC Bones" in bands
    assert "Open Jam" in bands
    kc = next(s for s in shows if s.band == "KC Bones")
    assert kc.date == dt.date(2026, 8, 28)
    assert kc.venue == "Mike Kelly's Westsider"
    assert kc.source == "mike_kellys"


def test_double_billing_split():
    shows = parse_mike_kellys_text(PAGE_TEXT, TODAY)
    bands = [s.band for s in shows]
    assert "Play Dead" in bands
    assert "Dupree's Diamonds" in bands
    pd = next(s for s in shows if s.band == "Play Dead")
    dd = next(s for s in shows if s.band == "Dupree's Diamonds")
    assert pd.date == dd.date == dt.date(2026, 8, 29)


def test_time_tokens_stripped():
    shows = parse_mike_kellys_text(PAGE_TEXT, TODAY)
    for s in shows:
        assert "pm" not in s.band.lower()
        assert not s.band.strip().endswith(("8", "7", "3-5"))


def test_kclive411_fallback_parses_only_mike_kelly_rows():
    shows = parse_kclive411_html(KCLIVE_HTML, TODAY)
    assert len(shows) == 2
    assert shows[0].band == "KC Bones"
    assert shows[0].date == dt.date(2026, 8, 28)
    assert shows[0].source == "mike_kellys"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_mikekellys.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `venue_adapters.py`:
```python
# Mike Kelly's: plain HTTP on purpose; the HTTPS host 503s to scrapers
# while HTTP returns the full page. The room is Dead-friendly, so the
# orchestrator never applies the Dead filter to this source.
MK_URL = "http://www.mikekellyswestsider.com/entertainment.html"
MK_VENUE = "Mike Kelly's Westsider"
_MK_HEADER_RE = re.compile(
    r"^(january|february|march|april|may|june|july|august|september|october|"
    r"november|december)\s+(\d{4})\s*$", re.IGNORECASE)
_MK_ROW_RE = re.compile(r"^\s*\w{3}\.?\s+(\d{1,2})/(\d{1,2})\s*-\s*(.+)$")
_MONTH_NUM = {name: i for i, name in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}

KCLIVE_URL = "https://kclive411.com/"
_KCLIVE_RE = re.compile(
    r"^(\d{1,2}/\d{1,2}/\d{2,4})\s+(?:\d{1,2}(?::\d{2})?\s*(?:am|pm)\s+)?"
    r"(.+?)\s*@\s*mike kelly", re.IGNORECASE)


def _mk_make(act: str, date: dt.date | None, raw: str) -> Show:
    band = TIME_RE.sub("", act.strip()).strip(" -,")
    return Show(band=band, date=date, raw_date=raw, venue=MK_VENUE,
                city="Kansas City", state="MO", source="mike_kellys")


def parse_mike_kellys_text(text: str, today: dt.date) -> list[Show]:
    shows: list[Show] = []
    year: int | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        header = _MK_HEADER_RE.match(line)
        if header:
            year = int(header.group(2))
            continue
        row = _MK_ROW_RE.match(line)
        if not row:
            continue
        month, day, acts = int(row.group(1)), int(row.group(2)), row.group(3)
        if year is not None:
            try:
                date = dt.date(year, month, day)
            except ValueError:
                date = None
        else:
            date = parse_show_date(f"{month}/{day}", today)
        for act in acts.split(" // "):
            if act.strip():
                shows.append(_mk_make(act, date, line))
    return shows


def parse_kclive411_html(html: str, today: dt.date) -> list[Show]:
    soup = BeautifulSoup(html, "lxml")
    shows: list[Show] = []
    for div in soup.select("div.frm12"):
        text = div.get_text(" ", strip=True)
        m = _KCLIVE_RE.match(text)
        if not m:
            continue
        raw, act = m.group(1), m.group(2)
        shows.append(_mk_make(act, parse_show_date(raw, today), text))
    return shows


def fetch_mike_kellys(today: dt.date) -> list[Show]:
    try:
        resp = http_get(MK_URL)
        soup = BeautifulSoup(resp.text, "lxml")
        shows = parse_mike_kellys_text(soup.get_text("\n"), today)
        if shows:
            return shows
        print("mike_kellys primary parsed 0 rows; trying kclive411",
              file=sys.stderr)
    except Exception as exc:
        print(f"mike_kellys primary failed: {exc}; trying kclive411",
              file=sys.stderr)
    resp = http_get(KCLIVE_URL)
    return parse_kclive411_html(resp.text, today)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_mikekellys.py -v`
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add venue_adapters.py tests/test_mikekellys.py
git commit -m "feat: Mike Kelly's Westsider adapter with kclive411 fallback"
```

---

### Task 10: Seated touring adapter

**Files:**
- Create: `touring_adapters.py`
- Test: `tests/test_seated.py`

**Interfaces:**
- Consumes: `Show`, `http_get` from `gdshows`
- Produces: `SEATED_BANDS: dict[str, tuple[str, str]]`, `parse_seated_payload(payload: dict, band: str, referer: str) -> list[Show]`, `fetch_seated_bands(today: datetime.date) -> list[Show]`. Source string: `"seated"`. `event_url` = the event's own url attribute when present, else the band referer.

- [ ] **Step 1: Write the failing tests**

`tests/test_seated.py`:
```python
import datetime as dt

from touring_adapters import parse_seated_payload

PAYLOAD = {
    "data": {"type": "tours"},
    "included": [
        {"type": "tour-events", "attributes": {
            "starts-at-date-local": "2026-11-06",
            "venue-name": "The Midland Theatre",
            "formatted-address": "Kansas City, MO"}},
        {"type": "tour-events", "attributes": {
            "starts-at": "2026-11-08T20:00:00-07:00",
            "venue-name": "Mission Ballroom",
            "formatted-address": "Denver, CO"}},
        {"type": "venues", "attributes": {}},
    ],
}


def test_parses_tour_events_only():
    shows = parse_seated_payload(PAYLOAD, "Dark Star Orchestra",
                                 "https://www.darkstarorchestra.net/")
    assert len(shows) == 2
    s = shows[0]
    assert s.band == "Dark Star Orchestra"
    assert s.date == dt.date(2026, 11, 6)
    assert s.venue == "The Midland Theatre"
    assert s.city == "Kansas City"
    assert s.state == "MO"
    assert s.source == "seated"
    assert s.event_url == "https://www.darkstarorchestra.net/"


def test_starts_at_fallback():
    shows = parse_seated_payload(PAYLOAD, "DSO", "https://x.example/")
    assert shows[1].date == dt.date(2026, 11, 8)
    assert shows[1].state == "CO"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_seated.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: Write the implementation**

`touring_adapters.py`:
```python
"""Touring-band adapter over the Seated widget JSON API.

To add a band: run find_seated_id.py with the band's tour page URL and
paste the printed registry line into SEATED_BANDS. Bandsintown and
Songkick are excluded on purpose: artist-scoped APIs whose terms forbid
aggregating other artists' events, and endpoints that 403 scrapers."""

from __future__ import annotations

import datetime as dt
import sys

from gdshows import Show, http_get

# band name -> (seated tour id, referer to send)
SEATED_BANDS: dict[str, tuple[str, str]] = {
    "Dark Star Orchestra": ("40d4e76c-1a86-463b-8501-580ba33a230d",
                            "https://www.darkstarorchestra.net/"),
}

SEATED_URL = "https://cdn.seated.com/api/tour/{tour_id}?include=tour-events"


def parse_seated_payload(payload: dict, band: str, referer: str) -> list[Show]:
    shows: list[Show] = []
    for item in payload.get("included") or []:
        if item.get("type") != "tour-events":
            continue
        attrs = item.get("attributes") or {}
        raw = attrs.get("starts-at-date-local") or (attrs.get("starts-at") or "")[:10]
        try:
            date = dt.date.fromisoformat(raw)
        except ValueError:
            date = None
        addr = attrs.get("formatted-address") or ""
        city, state = addr, ""
        if "," in addr:
            city, state = [p.strip() for p in addr.rsplit(",", 1)]
        shows.append(Show(band=band, date=date, raw_date=raw,
                          venue=attrs.get("venue-name") or "",
                          city=city, state=state, source="seated",
                          event_url=attrs.get("url") or referer))
    return shows


def fetch_seated_bands(today: dt.date) -> list[Show]:
    shows: list[Show] = []
    for band, (tour_id, referer) in SEATED_BANDS.items():
        try:
            resp = http_get(SEATED_URL.format(tour_id=tour_id),
                            headers={"Accept": "application/vnd.api+json",
                                     "Referer": referer})
            shows.extend(parse_seated_payload(resp.json(), band, referer))
        except Exception as exc:
            print(f"seated {band} failed: {exc}", file=sys.stderr)
    return shows
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_seated.py -v`
Expected: 2 PASS

- [ ] **Step 5: Commit**

```bash
git add touring_adapters.py tests/test_seated.py
git commit -m "feat: Seated touring adapter seeded with Dark Star Orchestra"
```

---

### Task 11: Orchestrator and CLI

**Files:**
- Modify: `gdshows.py` (append)
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above, plus `venue_adapters.fetch_directory`, `fetch_knuckleheads`, `fetch_recordbar`, `fetch_mike_kellys` and `touring_adapters.fetch_seated_bands` (imported lazily inside `default_adapters`)
- Produces: `DEFAULT_STATES: list[str]` (the 14 full states plus CO and NV), `gather(today, states, geocode, venue_all, adapters=None) -> tuple[list[Show], list[Show], dict[str, int]]`, `default_adapters(states, today) -> list[tuple[str, callable]]`, `main(argv=None) -> int` with argparse flags `--states` (comma list, default all 16), `--weeks` (int, default 26), `--geocode`, `--venue-all`, `--csv PATH` (default gd_shows.csv), `--ics PATH` (default gd_shows.ics), `--json PATH` (default gd_shows.json)
- The Dead filter applies only to sources named `"knuckleheads"` and `"recordbar"`, and is bypassed by `--venue-all`

- [ ] **Step 1: Write the failing tests**

`tests/test_cli.py`:
```python
import datetime as dt

from gdshows import Show, gather

TODAY = dt.date(2026, 8, 26)


def fake_adapters():
    def kh():
        return [
            Show(band="Play Dead", date=dt.date(2026, 9, 12), raw_date="x",
                 venue="Knuckleheads", city="Kansas City", state="MO",
                 source="knuckleheads"),
            Show(band="Polka Explosion", date=dt.date(2026, 9, 13), raw_date="x",
                 venue="Knuckleheads", city="Kansas City", state="MO",
                 source="knuckleheads"),
        ]

    def mk():
        return [Show(band="Open Jam", date=dt.date(2026, 9, 2), raw_date="x",
                     venue="Mike Kelly's Westsider", city="Kansas City",
                     state="MO", source="mike_kellys")]

    def seated():
        return [Show(band="Dark Star Orchestra", date=dt.date(2026, 11, 8),
                     raw_date="x", venue="Mission Ballroom", city="Denver",
                     state="CO", source="seated"),
                Show(band="Dark Star Orchestra", date=dt.date(2026, 11, 10),
                     raw_date="x", venue="The Fillmore", city="San Francisco",
                     state="CA", source="seated")]

    def broken():
        raise RuntimeError("site down")

    return [("knuckleheads", kh), ("mike_kellys", mk),
            ("seated", seated), ("directory", broken)]


def test_gather_filters_and_survives_failure():
    kept, held, counts = gather(TODAY, ["MO"], geocode=False,
                                venue_all=False, adapters=fake_adapters())
    bands = [s.band for s in kept]
    assert "Play Dead" in bands            # dead-related at a mixed room
    assert "Polka Explosion" not in bands  # filtered out
    assert "Open Jam" in bands             # Mike Kelly's never filtered
    assert "Dark Star Orchestra" in bands  # Denver kept
    assert all(s.city != "San Francisco" for s in kept)  # CA dropped
    assert counts["directory"] == 0        # failed source counted as zero


def test_gather_venue_all_bypasses_filter():
    kept, _, _ = gather(TODAY, ["MO"], geocode=False, venue_all=True,
                        adapters=fake_adapters())
    assert "Polka Explosion" in [s.band for s in kept]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_cli.py -v`
Expected: FAIL with ImportError

- [ ] **Step 3: Write the implementation**

Append to `gdshows.py` (add `import argparse` to the top imports):
```python
DEFAULT_STATES = sorted(FULL_STATES) + ["CO", "NV"]
MIXED_ROOMS = {"knuckleheads", "recordbar"}


def default_adapters(states: list[str], today: dt.date) -> list[tuple[str, object]]:
    # Lazy imports keep gdshows importable by the adapter modules.
    import touring_adapters as ta
    import venue_adapters as va
    return [
        ("directory", lambda: va.fetch_directory(states, today)),
        ("knuckleheads", lambda: va.fetch_knuckleheads(today)),
        ("recordbar", lambda: va.fetch_recordbar(today)),
        ("mike_kellys", lambda: va.fetch_mike_kellys(today)),
        ("seated", lambda: ta.fetch_seated_bands(today)),
    ]


def gather(today: dt.date, states: list[str], geocode: bool, venue_all: bool,
           adapters: list[tuple[str, object]] | None = None
           ) -> tuple[list[Show], list[Show], dict[str, int]]:
    if adapters is None:
        adapters = default_adapters(states, today)
    all_shows: list[Show] = []
    counts: dict[str, int] = {}
    for name, fetch in adapters:
        try:
            rows = fetch()
        except Exception as exc:
            print(f"source {name} failed: {exc}", file=sys.stderr)
            rows = []
        kept_rows: list[Show] = []
        for s in rows:
            placed = assign_region(s, geocode=geocode)
            if placed is None:
                continue
            if (name in MIXED_ROOMS and not venue_all
                    and not is_dead_related(placed.band)):
                continue
            kept_rows.append(placed)
        counts[name] = len(kept_rows)
        all_shows.extend(kept_rows)
    all_shows = dedupe(all_shows)
    dated = [s for s in all_shows if s.date]
    dated.sort(key=lambda s: (s.date, s.band.lower()))
    undated = [s for s in all_shows if s.date is None]
    return dated + undated, [], counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aggregate Dead tribute shows.")
    ap.add_argument("--states", default=",".join(DEFAULT_STATES),
                    help="comma-separated state codes to query")
    ap.add_argument("--weeks", type=int, default=26,
                    help="look-ahead window in weeks")
    ap.add_argument("--geocode", action="store_true",
                    help="Nominatim fallback for unknown anchored cities")
    ap.add_argument("--venue-all", action="store_true",
                    help="include every show at mixed-genre KC rooms")
    ap.add_argument("--csv", default="gd_shows.csv")
    ap.add_argument("--ics", default="gd_shows.ics")
    ap.add_argument("--json", default="gd_shows.json")
    args = ap.parse_args(argv)

    today = dt.date.today()
    states = [s.strip().upper() for s in args.states.split(",") if s.strip()]
    shows, _, counts = gather(today, states, args.geocode, args.venue_all)
    kept, held = apply_window(shows, args.weeks, today)

    generated = dt.datetime.now(dt.timezone.utc)
    write_json(kept, held, args.json, generated)
    write_csv(kept, args.csv)
    write_ics(kept, args.ics)

    for name, n in counts.items():
        print(f"{name}: {n} kept", file=sys.stderr)
    print(f"total after window: {len(kept)} shows, {len(held)} held",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Note: `gather` returns held as an empty list because undated rows only split from dated ones in `apply_window`; the tuple shape keeps the call site stable.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/ -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add gdshows.py tests/test_cli.py
git commit -m "feat: orchestrator and CLI"
```

---

### Task 12: find_seated_id.py dev helper

**Files:**
- Create: `find_seated_id.py`

**Interfaces:**
- Consumes: nothing from the project (standalone; Playwright only)
- Produces: a CLI: `python find_seated_id.py https://band.example/tour` prints the tour id and a paste-ready SEATED_BANDS line

- [ ] **Step 1: Write the helper**

`find_seated_id.py`:
```python
"""Dev helper: discover a band's Seated tour id.

Usage: python find_seated_id.py <band tour page URL>

Renders the page with Playwright and watches network requests for
cdn.seated.com/api/tour/<id>. Playwright is a dev dependency for this
helper only; the scheduled run never imports this module.

Setup: pip install playwright && playwright install chromium
"""

from __future__ import annotations

import re
import sys
from urllib.parse import urlsplit

TOUR_RE = re.compile(r"cdn\.seated\.com/api/tour/([0-9a-f-]{36})")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    url = sys.argv[1]
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed. Run: pip install playwright "
              "&& playwright install chromium", file=sys.stderr)
        return 1

    found: list[str] = []

    def on_request(req):
        m = TOUR_RE.search(req.url)
        if m and m.group(1) not in found:
            found.append(m.group(1))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("request", on_request)
        page.goto(url, wait_until="networkidle", timeout=60000)
        browser.close()

    if not found:
        print("No Seated tour id seen. The band may not use Seated.",
              file=sys.stderr)
        return 1
    parts = urlsplit(url)
    referer = f"{parts.scheme}://{parts.netloc}/"
    for tid in found:
        print(f"tour id: {tid}")
        print(f'    "BAND NAME": ("{tid}", "{referer}"),')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Verify it compiles and refuses politely without Playwright**

Run: `.venv/bin/python -m py_compile find_seated_id.py && .venv/bin/python find_seated_id.py https://example.com/ ; echo "exit=$?"`
Expected: compiles; prints the Playwright install message; exit=1 (or runs if Playwright happens to be installed)

- [ ] **Step 3: Commit**

```bash
git add find_seated_id.py
git commit -m "feat: Playwright dev helper to discover Seated tour ids"
```

---

### Task 13: Dashboard (index.html)

**Files:**
- Create: `index.html`

**Interfaces:**
- Consumes: `gd_shows.json` shape from Task 5: `{generated_at, count, shows: [{band, date, raw_date, venue, city, state, region, source, event_url, distance_mi}], held_for_review}`
- Produces: the complete single-file dashboard

Design commitments (from the spec, anti-slop pass): navy `#0f1424` ground, bone `#efe9dd`, bolt red `#e0392f`, electric blue `#2f6fe0`; Barlow Semi Condensed headings, Barlow body, tabular figures for dates; a dense date-sheet layout (rows under month rules), not a card grid; original small bolt SVG; sentence-case headings; `prefers-reduced-motion` respected; responsive to about 380px; `aria-pressed` on the active chip; honest footer. No localStorage. KC venue chip filters `source` in `knuckleheads, recordbar, mike_kellys`.

- [ ] **Step 1: Write the file**

`index.html`:
```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dead shows near Kansas City</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@600;700&family=Barlow:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root {
    --bg: #0f1424;
    --ink: #efe9dd;
    --dim: rgba(239, 233, 221, 0.55);
    --rule: rgba(239, 233, 221, 0.14);
    --red: #e0392f;
    --blue: #2f6fe0;
    --row-hover: rgba(47, 111, 224, 0.10);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font: 400 16px/1.5 Barlow, system-ui, sans-serif;
  }
  h1, h2 {
    font-family: "Barlow Semi Condensed", Barlow, system-ui, sans-serif;
    letter-spacing: 0.01em;
  }
  a { color: var(--blue); text-decoration: none; }
  a:hover, a:focus-visible { text-decoration: underline; }
  .wrap { max-width: 880px; margin: 0 auto; padding: 24px 16px 48px; }

  header { display: flex; align-items: center; gap: 12px; margin-bottom: 4px; }
  header svg { flex: none; }
  h1 { font-size: 30px; font-weight: 700; margin: 0; }
  .sub { color: var(--dim); margin: 2px 0 20px; }
  .sub a.ics {
    color: var(--bg);
    background: var(--red);
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 3px;
    margin-left: 8px;
    white-space: nowrap;
  }
  .sub a.ics:hover, .sub a.ics:focus-visible { text-decoration: none; filter: brightness(1.1); }

  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; }
  .chip {
    font: 500 14px Barlow, system-ui, sans-serif;
    color: var(--ink);
    background: none;
    border: 1px solid var(--rule);
    border-radius: 999px;
    padding: 4px 12px;
    cursor: pointer;
  }
  .chip[aria-pressed="true"] {
    border-color: var(--blue);
    background: var(--blue);
    color: #fff;
  }
  #q {
    flex: 1 1 160px;
    min-width: 140px;
    background: none;
    border: 1px solid var(--rule);
    border-radius: 4px;
    color: var(--ink);
    font: 400 14px Barlow, system-ui, sans-serif;
    padding: 5px 10px;
  }
  #q::placeholder { color: var(--dim); }
  .toggle { color: var(--dim); font-size: 14px; display: inline-flex; gap: 6px; align-items: center; cursor: pointer; }
  .toggle input { accent-color: var(--red); }

  .month { margin-top: 28px; }
  .month h2 {
    font-size: 18px;
    font-weight: 600;
    color: var(--dim);
    text-transform: none;
    margin: 0 0 4px;
    padding-bottom: 4px;
    border-bottom: 2px solid var(--red);
  }
  .row {
    display: grid;
    grid-template-columns: 88px 1fr auto;
    gap: 4px 14px;
    padding: 9px 4px;
    border-bottom: 1px solid var(--rule);
    align-items: baseline;
  }
  .row:hover { background: var(--row-hover); }
  .row .date {
    font-variant-numeric: tabular-nums;
    color: var(--ink);
    font-weight: 600;
    white-space: nowrap;
  }
  .row .past-date { color: var(--dim); font-weight: 400; }
  .row .band { font-weight: 600; font-size: 17px; }
  .row .where { color: var(--dim); font-size: 14px; }
  .row .meta { text-align: right; font-size: 13px; color: var(--dim); white-space: nowrap; }
  .tag { color: var(--blue); font-weight: 600; }
  .tag.denver, .tag.vegas { color: var(--red); }

  .empty { color: var(--dim); margin-top: 32px; }
  footer {
    margin-top: 48px;
    padding-top: 16px;
    border-top: 1px solid var(--rule);
    color: var(--dim);
    font-size: 13px;
  }
  #refreshed { margin-top: 8px; }

  @media (max-width: 480px) {
    .row { grid-template-columns: 64px 1fr; }
    .row .meta { grid-column: 2; text-align: left; }
    h1 { font-size: 24px; }
  }
  @media (prefers-reduced-motion: no-preference) {
    .chip, .row { transition: background 0.15s ease, border-color 0.15s ease; }
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <svg width="26" height="38" viewBox="0 0 26 38" aria-hidden="true">
      <polygon points="16,0 2,22 11,22 8,38 24,14 14,14" fill="#e0392f"/>
      <polygon points="15,2 4,20 12,20 9,33 21,15 12,15" fill="#2f6fe0" opacity="0.55"/>
    </svg>
    <h1>Dead shows near Kansas City</h1>
  </header>
  <p class="sub">Tribute and cover bands across the Midwest, Denver, and Las Vegas.
    <a class="ics" href="./gd_shows.ics">Subscribe to calendar</a></p>

  <div class="controls" role="group" aria-label="Filters">
    <button class="chip" data-region="all" aria-pressed="true">All</button>
    <button class="chip" data-region="Midwest" aria-pressed="false">Midwest</button>
    <button class="chip" data-region="Denver" aria-pressed="false">Denver</button>
    <button class="chip" data-region="Vegas" aria-pressed="false">Vegas</button>
    <button class="chip" data-region="kc" aria-pressed="false">KC venues</button>
    <input id="q" type="search" placeholder="Search band, venue, city" aria-label="Search shows">
    <label class="toggle"><input id="past" type="checkbox"> show past shows</label>
  </div>

  <main id="list" aria-live="polite"></main>

  <footer>
    <p>KC coverage is thinner than reality: most local bands post shows only to
    Facebook, which this feed cannot reach. Dates and times change; confirm with
    the venue before driving.</p>
    <p id="refreshed"></p>
  </footer>
</div>

<script>
"use strict";
// SEED keeps the page rendering offline or before the first deploy; the
// fetch below overrides it whenever gd_shows.json is reachable.
const SEED = {"generated_at": null, "count": 0, "shows": [], "held_for_review": []};

const KC_SOURCES = new Set(["knuckleheads", "recordbar", "mike_kellys"]);
const MONTHS = ["January","February","March","April","May","June",
                "July","August","September","October","November","December"];
let DATA = SEED;
const state = { region: "all", q: "", past: false };

function todayISO() {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") +
         "-" + String(d.getDate()).padStart(2, "0");
}

function matches(show) {
  if (state.region === "kc") {
    if (!KC_SOURCES.has(show.source)) return false;
  } else if (state.region !== "all" && show.region !== state.region) {
    return false;
  }
  if (!state.past && show.date && show.date < todayISO()) return false;
  if (state.q) {
    const hay = (show.band + " " + show.venue + " " + show.city).toLowerCase();
    if (!hay.includes(state.q)) return false;
  }
  return true;
}

function fmtDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  const dow = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"][dt.getDay()];
  return dow + " " + MONTHS[m - 1].slice(0, 3) + " " + d;
}

function render() {
  const list = document.getElementById("list");
  list.textContent = "";
  const shows = (DATA.shows || []).filter(s => s.date).filter(matches);
  if (!shows.length) {
    const p = document.createElement("p");
    p.className = "empty";
    p.textContent = "No shows match. Try another region or clear the search.";
    list.appendChild(p);
  }
  const today = todayISO();
  let currentKey = null, monthDiv = null;
  for (const s of shows) {
    const key = s.date.slice(0, 7);
    if (key !== currentKey) {
      currentKey = key;
      monthDiv = document.createElement("section");
      monthDiv.className = "month";
      const h = document.createElement("h2");
      const [y, m] = key.split("-").map(Number);
      h.textContent = MONTHS[m - 1] + " " + y;
      monthDiv.appendChild(h);
      list.appendChild(monthDiv);
    }
    const row = document.createElement("div");
    row.className = "row";

    const date = document.createElement("span");
    date.className = "date" + (s.date < today ? " past-date" : "");
    date.textContent = fmtDate(s.date);
    row.appendChild(date);

    const mid = document.createElement("span");
    const band = document.createElement(s.event_url ? "a" : "span");
    band.className = "band";
    band.textContent = s.band;
    if (s.event_url) { band.href = s.event_url; band.rel = "noopener"; band.target = "_blank"; }
    mid.appendChild(band);
    const where = document.createElement("span");
    where.className = "where";
    where.textContent = "  " + s.venue + ", " + s.city + ", " + s.state;
    mid.appendChild(where);
    row.appendChild(mid);

    const meta = document.createElement("span");
    meta.className = "meta";
    const tag = document.createElement("span");
    tag.className = "tag " + (s.region || "").toLowerCase();
    tag.textContent = s.region || "";
    meta.appendChild(tag);
    if (s.distance_mi != null) {
      meta.appendChild(document.createTextNode(" " + Math.round(s.distance_mi) + " mi"));
    }
    row.appendChild(meta);
    monthDiv.appendChild(row);
  }
  const r = document.getElementById("refreshed");
  r.textContent = DATA.generated_at
    ? "Data refreshed " + new Date(DATA.generated_at).toLocaleString()
    : "Showing embedded seed data; live data not loaded yet.";
}

document.querySelectorAll(".chip").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".chip").forEach(b => b.setAttribute("aria-pressed", "false"));
    btn.setAttribute("aria-pressed", "true");
    state.region = btn.dataset.region;
    render();
  });
});
document.getElementById("q").addEventListener("input", e => {
  state.q = e.target.value.trim().toLowerCase();
  render();
});
document.getElementById("past").addEventListener("change", e => {
  state.past = e.target.checked;
  render();
});

render();
fetch("./gd_shows.json", { cache: "no-store" })
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(d => { DATA = d; render(); })
  .catch(() => { /* seed stays on screen */ });
</script>
</body>
</html>
```

- [ ] **Step 2: Verify by eye in a browser**

Run: `cd ~/Projects/deadshows && python3 -m http.server 8901 &` then open `http://localhost:8901/`. Expected: page renders from the empty seed with the "No shows match" empty state, chips toggle `aria-pressed`, and no console errors. Then create a throwaway `gd_shows.json` with two fake shows in different months, reload, confirm month grouping, region tags, and the past-toggle. Delete the throwaway file and kill the server afterward.

- [ ] **Step 3: Commit**

```bash
git add index.html
git commit -m "feat: single-file dashboard"
```

---

### Task 14: GitHub workflow and README

**Files:**
- Create: `.github/workflows/update.yml`, `README.md`

**Interfaces:**
- Consumes: the CLI from Task 11 (`--weeks`, `--json`, `--csv`, `--ics` flags)
- Produces: the scheduled deploy and the documentation

- [ ] **Step 1: Write the workflow**

`.github/workflows/update.yml`:
```yaml
name: Update show data

on:
  schedule:
    - cron: "17 10 * * *"
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install runtime dependencies
        run: pip install requests beautifulsoup4 lxml
      - name: Scrape and build site
        run: |
          mkdir -p site
          python gdshows.py --weeks 60 \
            --json site/gd_shows.json \
            --csv site/gd_shows.csv \
            --ics site/gd_shows.ics
          cp index.html site/
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: ./site
      - id: deployment
        uses: actions/deploy-pages@v4
```

- [ ] **Step 2: Write the README**

`README.md`:
```markdown
# deadshows

Aggregates Grateful Dead tribute and cover-band shows across the Midwest
plus the Denver and Las Vegas metros into a dashboard, an .ics calendar
feed, and CSV/JSON data files, rebuilt daily by a GitHub Action and
published on GitHub Pages.

## One-time setup

1. Create a GitHub repository and push these files.
2. In the repo settings, under Pages, set the source to "GitHub Actions".
3. Run the "Update show data" workflow once from the Actions tab
   (workflow_dispatch). After it finishes, the site is live at
   `https://<user>.github.io/<repo>/`.

## Subscribe to the calendar

Point any calendar app at:

    https://<user>.github.io/<repo>/gd_shows.ics

## Running locally

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python gdshows.py --weeks 26
    .venv/bin/pytest

Per-source counts print to stderr on every run. A source whose count
drops to zero across runs has probably changed its page structure; check
its adapter in `venue_adapters.py`.

Flags: `--states` (comma list), `--weeks` (look-ahead, default 26),
`--geocode` (Nominatim fallback for unknown Denver or Vegas suburb
names), `--venue-all` (include non-Dead shows at Knuckleheads and
recordBar), `--csv/--ics/--json` (output paths).

## Changing regions

Edit the config block at the top of `gdshows.py`: `FULL_STATES` for
whole states, `ANCHORS` for metro-radius states, and `GAZETTEER` for
city coordinates. The workflow needs no change.

## Changing the schedule

Edit the cron line in `.github/workflows/update.yml`. The default runs
daily at 10:17 UTC.

## Adding a touring band (Seated)

1. `pip install playwright && playwright install chromium`
2. `python find_seated_id.py https://theband.example/tour`
3. Paste the printed line into `SEATED_BANDS` in `touring_adapters.py`
   and fill in the band name.

Playwright is a dev-only dependency; the scheduled run needs only
requests, beautifulsoup4, and lxml.

## Why some sources are missing

Bandsintown and Songkick forbid aggregating other artists' events and
block scrapers. Facebook events have no open API, which is why local KC
coverage lags reality. Per-site scrapers for GoDaddy/Wix/Squarespace
tour widgets are too brittle to maintain.
```

- [ ] **Step 3: Validate the workflow YAML parses**

Run: `.venv/bin/python -c "import yaml" 2>/dev/null || .venv/bin/pip install pyyaml; .venv/bin/python -c "import yaml; yaml.safe_load(open('.github/workflows/update.yml')); print('ok')"`
Expected: `ok`

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/update.yml README.md
git commit -m "feat: scheduled Pages workflow and README"
```

---

### Task 15: Live verification and seed embedding

**Files:**
- Modify: `index.html` (replace the SEED constant with real data)

**Interfaces:**
- Consumes: the full CLI

- [ ] **Step 1: Run the scraper live**

Run: `cd ~/Projects/deadshows && .venv/bin/python gdshows.py --weeks 60 2>counts.txt; cat counts.txt`

Expected: nonzero kept counts for `directory`, `knuckleheads`, `mike_kellys`; `recordbar` may be zero after the Dead filter, so also run `.venv/bin/python gdshows.py --weeks 60 --venue-all 2>&1 >/dev/null | grep recordbar` and confirm the raw room produces rows. For Seated, run:
```bash
.venv/bin/python -c "
import datetime as dt
from touring_adapters import fetch_seated_bands
shows = fetch_seated_bands(dt.date.today())
print(len(shows), 'DSO dates before region filter')
assert shows, 'Seated returned nothing'
"
```
Expected: a positive DSO date count. If any source returns zero unexpectedly, debug the adapter against the live page before proceeding (fetch the page, inspect the actual structure, adjust the parser, keep tests green). Report the final per-source counts in the task summary.

- [ ] **Step 2: Embed the seed**

Run:
```bash
cd ~/Projects/deadshows
.venv/bin/python - <<'EOF'
import json, re
data = json.load(open("gd_shows.json"))
seed = json.dumps(data, separators=(",", ":"))
html = open("index.html").read()
new = re.sub(r"const SEED = \{.*?\};", "const SEED = " + seed + ";", html,
             count=1, flags=re.DOTALL)
assert new != html, "SEED constant not found"
open("index.html", "w").write(new)
print("embedded", data["count"], "shows into SEED")
EOF
```
Expected: "embedded N shows into SEED" with N > 0.

- [ ] **Step 3: Full test suite and a final local render check**

Run: `.venv/bin/pytest tests/ -v` (all PASS), then serve the directory and confirm the dashboard renders the real data offline (no gd_shows.json in the served dir is fine; the seed must render).

- [ ] **Step 4: Clean up and commit**

```bash
cd ~/Projects/deadshows
rm -f counts.txt gd_shows.json gd_shows.csv gd_shows.ics
git add index.html
git commit -m "feat: embed live seed data in dashboard"
```

Note: do not commit the generated gd_shows.* files at the repo root; the Action regenerates them into ./site.
