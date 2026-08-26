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
