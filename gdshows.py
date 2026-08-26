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
import re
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
