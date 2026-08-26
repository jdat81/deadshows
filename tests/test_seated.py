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
