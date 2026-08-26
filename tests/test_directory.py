import datetime as dt

from venue_adapters import parse_directory_html

TODAY = dt.date(2026, 8, 26)

HTML = """
<html><body>
<table>
 <tr><td>Band</td><td>Home City</td></tr>
 <tr><td>Jake's Leg</td><td>St. Louis, MO</td></tr>
 <tr><td>The Schwag</td><td>Lake of the Ozarks, MO</td></tr>
</table>
<table>
 <tr><td>Band</td><td>Date</td><td>Venue</td><td>City</td></tr>
 <tr><td>Jake's LegBroadway Oyster Bar</td><td>Fri Sep 4 / 8:30</td>
     <td>Broadway Oyster Bar</td><td>St. Louis</td></tr>
 <tr><td>The Schwag</td><td>Thu Sep 2 2031 / 6:00PM</td>
     <td>The Blue Note</td><td>Columbia</td></tr>
</table>
</body></html>
"""


def test_parses_rows_and_cleans_jammed_band_names():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert len(shows) == 2
    assert shows[0].band == "Jake's Leg"
    assert shows[0].date == dt.date(2026, 9, 4)
    assert shows[0].venue == "Broadway Oyster Bar"
    assert shows[0].city == "St. Louis"
    assert shows[0].state == "MO"
    assert shows[0].source == "directory"


def test_typo_year_reinferred():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert shows[1].date == dt.date(2026, 9, 2)


def test_empty_page_returns_empty_list_not_error():
    assert parse_directory_html("<html><body></body></html>", "KS", TODAY) == []
