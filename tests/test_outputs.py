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
    text = open(p, newline="").read()
    assert "BEGIN:VCALENDAR" in text
    assert "SUMMARY:Jake's Leg @ Broadway Oyster Bar" in text
    assert "DTSTART;VALUE=DATE:20260904" in text
    assert "LOCATION:St. Louis\\, MO" in text
    assert "URL:https://example.com/ev" in text
    assert "\r\n" in text
