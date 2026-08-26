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
