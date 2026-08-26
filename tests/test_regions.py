import datetime as dt

from gdshows import Show, assign_region, haversine_miles


def make(city, state):
    return Show(band="Dark Star Orchestra", date=dt.date(2026, 10, 1),
                raw_date="Oct 1", venue="Somewhere", city=city, state=state,
                source="seated")


def test_haversine_denver_to_morrison():
    d = haversine_miles(39.7392, -104.9903, 39.6536, -105.1911)
    assert 5 < d < 20


def test_full_state_is_midwest():
    s = assign_region(make("Kansas City", "MO"))
    assert s is not None
    assert s.region == "Midwest"
    assert s.distance_mi is None


def test_anchored_in_radius():
    s = assign_region(make("Morrison", "CO"))
    assert s is not None
    assert s.region == "Denver"
    assert s.distance_mi is not None and s.distance_mi < 80


def test_anchored_out_of_radius_dropped():
    assert assign_region(make("Pueblo", "CO")) is None


def test_vegas_metro():
    s = assign_region(make("Henderson", "NV"))
    assert s is not None
    assert s.region == "Vegas"


def test_unknown_anchored_city_dropped_without_geocode():
    assert assign_region(make("Nowhereville", "CO")) is None


def test_out_of_footprint_state_dropped():
    assert assign_region(make("Nashville", "TN")) is None
