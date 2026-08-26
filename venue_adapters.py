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
