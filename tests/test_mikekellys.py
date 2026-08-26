import datetime as dt

from venue_adapters import parse_kclive411_html, parse_mike_kellys_text

TODAY = dt.date(2026, 8, 26)

PAGE_TEXT = """
August 2026
Fri 8/28 - KC Bones 8pm
Sat 8/29 - Play Dead // Dupree's Diamonds 7pm
September 2026
Wed 9/2 - Open Jam 3-5pm
"""

KCLIVE_HTML = """
<html><body>
<div class="frm12">8/28/26 8pm KC Bones @ Mike Kelly's Westsider</div>
<div class="frm12">8/29/26 7pm Play Dead @ Mike Kelly's Westsider</div>
<div class="frm12">8/29/26 9pm Some Band @ Elsewhere Lounge</div>
</body></html>
"""


def test_parses_rows_with_month_headers():
    shows = parse_mike_kellys_text(PAGE_TEXT, TODAY)
    bands = [s.band for s in shows]
    assert "KC Bones" in bands
    assert "Open Jam" in bands
    kc = next(s for s in shows if s.band == "KC Bones")
    assert kc.date == dt.date(2026, 8, 28)
    assert kc.venue == "Mike Kelly's Westsider"
    assert kc.source == "mike_kellys"


def test_double_billing_split():
    shows = parse_mike_kellys_text(PAGE_TEXT, TODAY)
    bands = [s.band for s in shows]
    assert "Play Dead" in bands
    assert "Dupree's Diamonds" in bands
    pd = next(s for s in shows if s.band == "Play Dead")
    dd = next(s for s in shows if s.band == "Dupree's Diamonds")
    assert pd.date == dd.date == dt.date(2026, 8, 29)


def test_time_tokens_stripped():
    shows = parse_mike_kellys_text(PAGE_TEXT, TODAY)
    for s in shows:
        assert "pm" not in s.band.lower()
        assert not s.band.strip().endswith(("8", "7", "3-5"))


def test_kclive411_fallback_parses_only_mike_kelly_rows():
    shows = parse_kclive411_html(KCLIVE_HTML, TODAY)
    assert len(shows) == 2
    assert shows[0].band == "KC Bones"
    assert shows[0].date == dt.date(2026, 8, 28)
    assert shows[0].source == "mike_kellys"
