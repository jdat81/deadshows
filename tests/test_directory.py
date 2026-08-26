import datetime as dt

from venue_adapters import parse_directory_html

TODAY = dt.date(2026, 8, 26)

# Mirrors the real showBandData.php markup: the band cell concatenates a
# band-name anchor with, variably, a venue/address anchor and/or a
# "Gig Info" anchor (whose text and href the site glues onto the cell).
HTML = """
<html><body>
<table>
 <tr><td>Band</td><td>Home City</td></tr>
 <tr><td>Jake's Leg</td><td>St. Louis, MO</td></tr>
 <tr><td>The Schwag</td><td>Lake of the Ozarks, MO</td></tr>
</table>
<table>
 <tr><td>Band</td><td>Date</td><td>Venue</td><td>City</td></tr>
 <tr><td><a href="#">Jake's Leg</a><a href="https://example.com/events/123">Gig Info</a></td>
     <td>Fri Sep 4 / 8:30</td>
     <td>Broadway Oyster Bar - 736 S Broadway St. Louis</td><td>St. Louis</td></tr>
 <tr><td><a href="#">The Schwag</a></td>
     <td>Thu Sep 2 2031 / 6:00PM</td>
     <td>The Blue Note</td><td>Columbia</td></tr>
 <tr><td>Mystic Ties Gig Info</td>
     <td>Sat Sep 5 / 9pm</td>
     <td>The Bottleneck</td><td>Lawrence</td></tr>
</table>
</body></html>
"""


def test_parses_rows_and_cleans_jammed_band_names():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert len(shows) == 3
    assert shows[0].band == "Jake's Leg"
    assert shows[0].date == dt.date(2026, 9, 4)
    assert shows[0].state == "MO"
    assert shows[0].source == "directory"


def test_typo_year_reinferred():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert shows[1].date == dt.date(2026, 9, 2)


def test_band_taken_from_first_anchor_not_gig_info_suffix():
    shows = parse_directory_html(HTML, "MO", TODAY)
    # Real pages jam a "Gig Info" anchor onto ~90% of band cells; the band
    # must be the first (band-name) anchor's text, never "... Gig Info".
    assert shows[0].band == "Jake's Leg"
    assert not shows[0].band.lower().endswith("gig info")


def test_event_url_taken_from_gig_info_anchor_href():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert shows[0].event_url == "https://example.com/events/123"
    # No "Gig Info" anchor in this row's band cell: event_url stays None.
    assert shows[1].event_url is None


def test_venue_strips_trailing_city_echo():
    shows = parse_directory_html(HTML, "MO", TODAY)
    assert shows[0].venue == "Broadway Oyster Bar - 736 S Broadway"
    assert shows[0].city == "St. Louis"
    # No echo present: venue passes through untouched.
    assert shows[1].venue == "The Blue Note"
    assert shows[1].city == "Columbia"


def test_band_without_anchor_falls_back_to_roster_and_strips_gig_info():
    shows = parse_directory_html(HTML, "MO", TODAY)
    # Whole-cell text, no anchor, no roster prefix match: falls back to
    # the raw cell text with the trailing "Gig Info" stripped.
    assert shows[2].band == "Mystic Ties"
    assert shows[2].event_url is None


def test_empty_page_returns_empty_list_not_error():
    assert parse_directory_html("<html><body></body></html>", "KS", TODAY) == []
