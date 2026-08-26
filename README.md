# deadshows

Aggregates Grateful Dead tribute and cover-band shows across the Midwest
plus the Denver and Las Vegas metros into a dashboard, an .ics calendar
feed, and CSV/JSON data files, rebuilt daily by a GitHub Action and
published on GitHub Pages.

## One-time setup

1. Create a GitHub repository and push these files.
2. In the repo settings, under Pages, set the source to "GitHub Actions".
3. Run the "Update show data" workflow once from the Actions tab
   (workflow_dispatch). After it finishes, the site is live at
   `https://<user>.github.io/<repo>/`.

## Subscribe to the calendar

Point any calendar app at:

    https://<user>.github.io/<repo>/gd_shows.ics

## Running locally

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python gdshows.py --weeks 26
    .venv/bin/pytest

Per-source counts print to stderr on every run. A source whose count
drops to zero across runs has probably changed its page structure; check
its adapter in `venue_adapters.py`.

Flags: `--states` (comma list), `--weeks` (look-ahead, default 26),
`--geocode` (Nominatim fallback for unknown Denver or Vegas suburb
names), `--venue-all` (include non-Dead shows at Knuckleheads and
recordBar), `--csv/--ics/--json` (output paths).

## Changing regions

Edit the config block at the top of `gdshows.py`: `FULL_STATES` for
whole states, `ANCHORS` for metro-radius states, and `GAZETTEER` for
city coordinates. The workflow needs no change.

## Changing the schedule

Edit the cron line in `.github/workflows/update.yml`. The default runs
daily at 10:17 UTC.

## Adding a touring band (Seated)

1. `pip install playwright && playwright install chromium`
2. `python find_seated_id.py https://theband.example/tour`
3. Paste the printed line into `SEATED_BANDS` in `touring_adapters.py`
   and fill in the band name.

Playwright is a dev-only dependency; the scheduled run needs only
requests, beautifulsoup4, and lxml.

## Why some sources are missing

Bandsintown and Songkick forbid aggregating other artists' events and
block scrapers. Facebook events have no open API, which is why local KC
coverage lags reality. Per-site scrapers for GoDaddy/Wix/Squarespace
tour widgets are too brittle to maintain.
