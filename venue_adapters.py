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
