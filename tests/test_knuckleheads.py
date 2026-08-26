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
