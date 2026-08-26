import datetime as dt

from gdshows import Show, gather

TODAY = dt.date(2026, 8, 26)


def fake_adapters():
    def kh():
        return [
            Show(band="Play Dead", date=dt.date(2026, 9, 12), raw_date="x",
                 venue="Knuckleheads", city="Kansas City", state="MO",
                 source="knuckleheads"),
            Show(band="Polka Explosion", date=dt.date(2026, 9, 13), raw_date="x",
                 venue="Knuckleheads", city="Kansas City", state="MO",
                 source="knuckleheads"),
        ]

    def mk():
        return [Show(band="Open Jam", date=dt.date(2026, 9, 2), raw_date="x",
                     venue="Mike Kelly's Westsider", city="Kansas City",
                     state="MO", source="mike_kellys")]

    def seated():
        return [Show(band="Dark Star Orchestra", date=dt.date(2026, 11, 8),
                     raw_date="x", venue="Mission Ballroom", city="Denver",
                     state="CO", source="seated"),
                Show(band="Dark Star Orchestra", date=dt.date(2026, 11, 10),
                     raw_date="x", venue="The Fillmore", city="San Francisco",
                     state="CA", source="seated")]

    def broken():
        raise RuntimeError("site down")

    return [("knuckleheads", kh), ("mike_kellys", mk),
            ("seated", seated), ("directory", broken)]


def test_gather_filters_and_survives_failure():
    kept, held, counts = gather(TODAY, ["MO"], geocode=False,
                                venue_all=False, adapters=fake_adapters())
    bands = [s.band for s in kept]
    assert "Play Dead" in bands            # dead-related at a mixed room
    assert "Polka Explosion" not in bands  # filtered out
    assert "Open Jam" in bands             # Mike Kelly's never filtered
    assert "Dark Star Orchestra" in bands  # Denver kept
    assert all(s.city != "San Francisco" for s in kept)  # CA dropped
    assert counts["directory"] == 0        # failed source counted as zero


def test_gather_venue_all_bypasses_filter():
    kept, _, _ = gather(TODAY, ["MO"], geocode=False, venue_all=True,
                        adapters=fake_adapters())
    assert "Polka Explosion" in [s.band for s in kept]
