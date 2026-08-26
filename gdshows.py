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

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import os
import re
import sys
import time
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


DEFAULT_STATES = sorted(FULL_STATES) + ["CO", "NV"]
MIXED_ROOMS = {"knuckleheads", "recordbar"}


def default_adapters(states: list[str], today: dt.date) -> list[tuple[str, object]]:
    """Lazy imports keep gdshows importable by the adapter modules."""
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
    if not kept:
        # A totally failed scrape (every adapter broken, or the window
        # excludes everything) should fail the Action rather than deploy
        # empty output files over good ones.
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
