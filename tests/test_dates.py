import datetime as dt

from gdshows import parse_show_date

TODAY = dt.date(2026, 8, 26)


def test_directory_full_form():
    assert parse_show_date("Thu Sep 2 2027 / 6:00PM", TODAY) == dt.date(2027, 9, 2)


def test_directory_no_year():
    assert parse_show_date("Fri Sep 4 / 8:30", TODAY) == dt.date(2026, 9, 4)


def test_typo_year_dropped_and_reinferred():
    assert parse_show_date("Sep 2 2031", TODAY) == dt.date(2026, 9, 2)


def test_missing_year_rolls_forward_when_past():
    assert parse_show_date("Jan 15", TODAY) == dt.date(2027, 1, 15)


def test_missing_year_recent_past_stays_this_year():
    assert parse_show_date("Aug 10", TODAY) == dt.date(2026, 8, 10)


def test_numeric_md():
    assert parse_show_date("8/27", TODAY) == dt.date(2026, 8, 27)


def test_numeric_mdyy():
    assert parse_show_date("9/12/26", TODAY) == dt.date(2026, 9, 12)


def test_numeric_full_datetime_string():
    assert parse_show_date("9/12/2026 8:00:00 PM", TODAY) == dt.date(2026, 9, 12)


def test_trailing_time_stripped():
    assert parse_show_date("Sep 4 8pm", TODAY) == dt.date(2026, 9, 4)
    assert parse_show_date("Sep 4 3-5pm", TODAY) == dt.date(2026, 9, 4)


def test_garbage_returns_none():
    assert parse_show_date("TBA", TODAY) is None
    assert parse_show_date("", TODAY) is None
    assert parse_show_date("Feb 30", TODAY) is None
