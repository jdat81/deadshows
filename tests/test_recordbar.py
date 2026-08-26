import datetime as dt

from venue_adapters import parse_recordbar_html

TODAY = dt.date(2026, 8, 26)

HTML = """
<html><body>
<div class="uui-layout88_item w-dyn-item">
  <div>Aug 27 7:00 pm</div>
  <div>Dark Star Revue</div>
  <a href="/event/dark-star-revue">Buy Tickets</a>
</div>
<div class="uui-layout88_item w-dyn-item">
  <div>Sep 15 8:00 pm</div>
  <div>Shoegaze Night</div>
  <a href="https://tix.example.com/sg">Buy Tickets</a>
</div>
</body></html>
"""


def test_parses_items():
    shows = parse_recordbar_html(HTML, TODAY)
    assert len(shows) == 2
    s = shows[0]
    assert s.band == "Dark Star Revue"
    assert s.date == dt.date(2026, 8, 27)
    assert s.venue == "recordBar"
    assert s.source == "recordbar"
    assert s.event_url == "https://www.therecordbar.com/event/dark-star-revue"


def test_absolute_href_kept():
    shows = parse_recordbar_html(HTML, TODAY)
    assert shows[1].event_url == "https://tix.example.com/sg"


# Live markup (observed Aug 2026) renders month, day, and time as separate
# text nodes instead of one combined "Aug 27 7:00 pm" node.
SPLIT_HTML = """
<html><body>
<div class="uui-layout88_item w-dyn-item">
  <div>Aug</div>
  <div>27</div>
  <div>7:00 pm</div>
  <div>Dark Star Revue</div>
  <a href="/event/dark-star-revue">Buy Tickets</a>
</div>
</body></html>
"""


def test_split_month_day_nodes_recombined():
    shows = parse_recordbar_html(SPLIT_HTML, TODAY)
    assert len(shows) == 1
    s = shows[0]
    assert s.band == "Dark Star Revue"
    assert s.date == dt.date(2026, 8, 27)
