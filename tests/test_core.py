import datetime as dt

from gdshows import Show, dedupe


def make(band="KC Bones", date=dt.date(2026, 9, 4), city="Kansas City", **kw):
    base = dict(band=band, date=date, raw_date="Fri Sep 4", venue="Mike Kelly's Westsider",
                city=city, state="MO", source="mike_kellys")
    base.update(kw)
    return Show(**base)


def test_show_defaults():
    s = make()
    assert s.region is None
    assert s.event_url is None
    assert s.distance_mi is None


def test_dedupe_case_insensitive_band_and_city():
    a = make(band="KC Bones", city="Kansas City")
    b = make(band="kc bones", city="KANSAS CITY", venue="Different Venue")
    out = dedupe([a, b])
    assert out == [a]


def test_dedupe_keeps_distinct_dates():
    a = make(date=dt.date(2026, 9, 4))
    b = make(date=dt.date(2026, 9, 5))
    assert len(dedupe([a, b])) == 2
