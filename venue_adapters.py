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
# Base for resolving anchor hrefs found in the schedule table (band site,
# "Gig Info" links). Observed hrefs are already absolute, but this keeps
# any relative href from resolving against the wrong page.
DIRECTORY_BASE_URL = "http://gratefuldeadtributebands.com/"
# Directory band cells can carry a trailing "Gig Info" link glued onto the
# band name; strip it wherever it survives into the parsed band text.
_GIG_INFO_SUFFIX_RE = re.compile(r"\s*gig info\s*$", re.IGNORECASE)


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
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue
        band_td = tds[0]
        band_cell = band_td.get_text(" ", strip=True)
        raw_date = tds[1].get_text(" ", strip=True)
        venue = tds[2].get_text(" ", strip=True)
        city = tds[3].get_text(" ", strip=True)

        # The band cell can concatenate a band-name anchor with a
        # venue/address anchor and/or a "Gig Info" anchor. The band name
        # is always the first anchor's text; only fall back to the
        # whole-cell text (cleaned via the roster longest-prefix match)
        # when the cell has no anchor at all.
        first_anchor = band_td.find("a")
        if first_anchor is not None:
            band = first_anchor.get_text(strip=True)
        else:
            band = band_cell
            for kb in sorted(known_bands, key=len, reverse=True):
                if band_cell.lower().startswith(kb.lower()):
                    band = kb
                    break
        band = _GIG_INFO_SUFFIX_RE.sub("", band).strip()

        event_url = None
        for a in band_td.find_all("a"):
            if "gig info" in a.get_text(strip=True).lower():
                href = a.get("href")
                if href:
                    event_url = urljoin(DIRECTORY_BASE_URL, href)
                break

        # Venue text sometimes repeats the city at the end (address text
        # glued to the venue name); strip only an exact trailing match.
        if city and venue.endswith(city):
            venue = venue[: -len(city)].rstrip()

        shows.append(Show(band=band, date=parse_show_date(raw_date, today),
                          raw_date=raw_date, venue=venue, city=city,
                          state=state, source="directory",
                          event_url=event_url))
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
# Live markup (Aug 2026) renders the month and day as separate text nodes
# ("Aug" then "27") instead of one combined node; match each independently
# so two adjacent parts can be recombined into a single date string.
_RB_MONTH_ONLY_RE = re.compile(
    r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?$",
    re.IGNORECASE)
_RB_DAY_ONLY_RE = re.compile(r"^\d{1,2}$")


def parse_recordbar_html(html: str, today: dt.date) -> list[Show]:
    soup = BeautifulSoup(html, "lxml")
    shows: list[Show] = []
    for item in soup.select("div.uui-layout88_item"):
        parts = [p.strip() for p in item.get_text("|", strip=True).split("|")
                 if p.strip()]
        date_part = next((p for p in parts if _RB_DATE_RE.search(p)), None)
        consumed = {date_part} if date_part else set()
        if date_part is None:
            for i in range(len(parts) - 1):
                if (_RB_MONTH_ONLY_RE.match(parts[i])
                        and _RB_DAY_ONLY_RE.match(parts[i + 1])):
                    date_part = f"{parts[i]} {parts[i + 1]}"
                    consumed = {parts[i], parts[i + 1]}
                    break
        title = next((p for p in parts
                      if p not in consumed and "buy tickets" not in p.lower()
                      and not TIME_RE.fullmatch(p)), None)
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


# Mike Kelly's: plain HTTP on purpose; the HTTPS host 503s to scrapers
# while HTTP returns the full page. The room is Dead-friendly, so the
# orchestrator never applies the Dead filter to this source.
MK_URL = "http://www.mikekellyswestsider.com/entertainment.html"
MK_VENUE = "Mike Kelly's Westsider"
_MK_HEADER_RE = re.compile(
    r"^(january|february|march|april|may|june|july|august|september|october|"
    r"november|december)\s+(\d{4})\s*$", re.IGNORECASE)
_MK_ROW_RE = re.compile(r"^\s*\w{3}\.?\s+(\d{1,2})/(\d{1,2})\s*-\s*(.+)$")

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
