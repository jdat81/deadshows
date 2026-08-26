import datetime as dt

from gdshows import Show, apply_window, is_dead_related

TODAY = dt.date(2026, 8, 26)


def make(date, band="Anyone"):
    return Show(band=band, date=date, raw_date="x", venue="v", city="c",
                state="MO", source="test")


def test_dead_terms_match_case_insensitively():
    assert is_dead_related("Grateful Dead Tribute Night")
    assert is_dead_related("JAKE'S LEG")
    assert is_dead_related("An Evening of Jerry Garcia Band")
    assert is_dead_related("Shakedown Strings")


def test_non_dead_show_rejected():
    assert not is_dead_related("Polka Explosion")
    assert not is_dead_related("Metallica tribute")


def test_window_keeps_future_within_weeks():
    kept, held = apply_window([make(TODAY + dt.timedelta(days=7))], 26, TODAY)
    assert len(kept) == 1 and held == []


def test_window_drops_beyond_horizon():
    kept, _ = apply_window([make(TODAY + dt.timedelta(weeks=27))], 26, TODAY)
    assert kept == []


def test_window_keeps_recent_past_for_toggle():
    kept, _ = apply_window([make(TODAY - dt.timedelta(days=10))], 26, TODAY)
    assert len(kept) == 1


def test_window_drops_old_past():
    kept, _ = apply_window([make(TODAY - dt.timedelta(days=45))], 26, TODAY)
    assert kept == []


def test_undated_goes_to_held():
    kept, held = apply_window([make(None)], 26, TODAY)
    assert kept == [] and len(held) == 1
