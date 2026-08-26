# deadshows design spec

Date: 2026-08-26
Status: approved design, pending user review of this document

## Purpose

Aggregate Grateful Dead cover-band and tribute-band shows into a self-refreshing
dashboard, an .ics calendar feed, and CSV/JSON data files, published on GitHub
Pages by a scheduled GitHub Action. The user lives in Kansas City. Output is
geofiltered to the Midwest plus the Denver and Las Vegas metros so the tracker
stays local, not national.

## Success criteria

- A live run produces nonzero rows from gratefuldeadtributebands.com,
  Knuckleheads, recordBar, and Mike Kelly's Westsider, and the Seated adapter
  returns Dark Star Orchestra dates before region filtering.
- One source failing degrades coverage and logs to stderr; it never aborts the
  run or empties the other sources.
- The published site renders the show list from gd_shows.json, works offline
  from an embedded seed, and serves a subscribable gd_shows.ics.
- The scheduled workflow needs only requests, beautifulsoup4, and lxml.

## Project layout

- gdshows.py: CLI orchestration, region model, gazetteer, haversine, shared
  date parser, Dead-relevance filter, dedupe, look-ahead window, JSON/CSV/ICS
  writers. Config blocks (regions, gazetteer, DEAD_TERMS, defaults) at the top.
- venue_adapters.py: the directory adapter plus the three KC venue adapters.
- touring_adapters.py: the Seated registry and fetcher.
- find_seated_id.py: Playwright dev helper. Never imported by the runtime.
- index.html: the single-file dashboard.
- .github/workflows/update.yml: scheduled build and Pages deploy.
- README.md: setup, subscribe URL, region and cadence changes, adding bands.

## Region model

Full states, every show kept: MO, KS, IA, NE, IL, IN, OH, MI, WI, MN, ND, SD,
OK, AR. Anchored states, metro shows only: CO within 80 miles of Denver
(39.7392, -104.9903); NV within 80 miles of Las Vegas (36.1699, -115.1398).

assign_region(show) is the single choke point every adapter's rows pass
through. It returns the region label ("Midwest", "Denver", "Vegas") and sets
distance_mi for anchored metros, or None for out-of-region rows, which the
orchestrator drops. City coordinates come from an embedded gazetteer of
plausible Front Range and Vegas Valley cities keyed on (city lower, state).
The optional --geocode flag adds a Nominatim fallback for anchored-state
cities missing from the gazetteer: 1 request per second, results cached in a
local JSON file, off by default so the scheduled run never depends on it. An
anchored-state city with no coordinates and no geocoding is dropped and
counted to stderr rather than guessed.

## Data sources

Each source is an independent adapter function returning list[Show]. The
orchestrator calls each inside try/except: on failure it logs the error and
the source name to stderr and continues.

### 1. gratefuldeadtributebands.com (primary directory)

- GET http://gratefuldeadtributebands.com/showBandData.php?state=XX per
  configured state. Response encoding forced to cp1252 to avoid mojibake.
- Parse the schedule table (the table whose header row contains "Date" and
  "Venue"): columns are band, date/time, venue, city. Parse the band roster
  table (rows with a "Home City" column) for canonical band names; match the
  longest known band name as a prefix to split jammed band+venue text in
  schedule cells.
- Dates like "Thu Sep 2 2027 / 6:00PM" or "Fri Sep 4 / 8:30" go through the
  shared lenient parser. Typo-year rule: a parsed year later than next year is
  discarded and the year re-inferred.
- Empty states are expected near KC (missing submissions, not absence of
  shows) and are not errors.

### 2. Knuckleheads (KC) via the Etix list widget

- GET https://tickets.knuckleheadskc.com/include/widgets/events/performancelist.asp?action=perf&page=N
  with headers X-Requested-With: XMLHttpRequest and
  Referer: https://tickets.knuckleheadskc.com/.
- JSON keys: performance (list), perfCount (total). 15 per page; paginate
  until perfCount reached. Fields per record: Event, PerformanceDateTime,
  EventID. Ticket URL:
  https://tickets.knuckleheadskc.com/eventperformances.asp?evt={EventID}.
- Never scrape knuckleheadskc.com directly; it returns 503 to bots.

### 3. recordBar (KC) via the Webflow shows page

- GET https://www.therecordbar.com/shows (the /calendar and /events paths 404).
- Events are div.uui-layout88_item (also w-dyn-item). Text form:
  "Aug 27 7:00 pm | Title | Buy Tickets". Parse month, day, time, title; take
  the item's anchor href as the ticket link. No year shown; shared inference.

### 4. Mike Kelly's Westsider (KC)

- Primary: GET http://www.mikekellyswestsider.com/entertainment.html over
  plain HTTP (the HTTPS host 503s to scrapers). Format: "<Month> <Year>"
  header lines followed by "DOW M/D - Act" rows. Rows billing two acts split
  on " // " become separate shows. Trailing time tokens ("8pm", "3-5pm")
  stripped. Short lookahead (about two months) is expected.
- Never Dead-filtered; the whole room is Dead-friendly.
- Fallback when the venue page is unreachable: GET https://kclive411.com/,
  select div.frm12 rows containing "Mike Kelly", parse
  "M/D/YY time Act @ Mike Kelly's Westsider".

### 5. Touring bands via Seated

- GET https://cdn.seated.com/api/tour/{tour_id}?include=tour-events with
  Accept: application/vnd.api+json and the band's site as Referer (otherwise
  the body is not JSON).
- included[] entries with type "tour-events" hold shows. Date from
  starts-at-date-local (fallback starts-at[:10]), venue from venue-name, city
  and two-letter state parsed from formatted-address ("City, ST") for
  geofiltering.
- Registry: SEATED_BANDS = {name: (tour_id, referer)}, seeded with Dark Star
  Orchestra ("40d4e76c-1a86-463b-8501-580ba33a230d",
  "https://www.darkstarorchestra.net/").
- find_seated_id.py takes a band tour URL, renders it with Playwright, watches
  network requests for cdn.seated.com/api/tour/<id>, prints the id and a
  paste-ready registry line. Playwright is a dev dependency for this helper
  only.

### Excluded sources (documented in code comments)

- Bandsintown and Songkick: artist-scoped APIs whose terms forbid aggregating
  other artists' events; endpoints 403 scrapers.
- Facebook events: no open API. This is the stated reason KC coverage lags;
  the dashboard footer says so.
- GoDaddy/Wix/Squarespace in-page tour builders (e.g. Terrapin Flyer): no
  clean public API; no brittle per-site headless scrapers.

## Dead-relevance filter

DEAD_TERMS keyword list: grateful, dead, jerry, garcia, terrapin, jgb,
shakedown, dark star, china cat, uncle john, wharf rat, playin, cornbread,
scarlet, fire on the mountain, plus local band names: KC Bones, Play Dead,
The Schwag, Jake's Leg, Better Off Dead, Dupree's Diamonds, Shakedown
Strings. Applied case-insensitively to Knuckleheads and recordBar only.
--venue-all includes every show at those rooms. Mike Kelly's is never
filtered. The directory and Seated sources are Dead-relevant by construction.

## Data model and pipeline

Show dataclass: band, date (date or None), raw_date, venue, city, state,
region, event_url, distance_mi, source (the adapter name, used for the
per-source counts and carried into the JSON).

Pipeline order: adapters emit rows, assign_region drops out-of-region rows,
the Dead filter runs where applicable, dedupe on (band lower, date, city
lower), then the look-ahead window (--weeks, default 26; the deploy uses 60).
Undated rows go to a held_for_review list carried in the JSON rather than
dropped. Per-source counts print to stderr.

Shared date parser: handles month-name and M/D forms, optional day-of-week,
optional trailing times. Year inference when absent or typo: assume the
current year, roll to next year when the date is more than 30 days past.

## Outputs

- gd_shows.json: generated_at UTC timestamp, per-show source field, count,
  shows array, held_for_review array.
- gd_shows.csv: same columns as the dataclass.
- gd_shows.ics: all-day VEVENTs, SUMMARY "Band @ Venue", LOCATION "City, ST",
  URL when present, stable UIDs derived from the dedupe key.

CLI flags: --states, --weeks, --geocode, --venue-all, --csv, --ics, --json.

## Dashboard

Single index.html, vanilla HTML/CSS/JS, no build step, no localStorage. On
load, fetch ./gd_shows.json with cache no-store; an embedded SEED constant
renders when the fetch fails or before first deploy, and the fetch overrides
it on success.

Content: shows grouped by month, sorted by date. Each row: date, band (linked
to event_url when present), venue, city/state, region tag, distance for
anchored metros. Filters: region chips (All, Midwest, Denver, Vegas, KC
venues) with aria-pressed on the active chip, text search over
band/venue/city, and a past-shows toggle defaulting to hidden. A
last-refreshed line from generated_at and a Subscribe button linking to
./gd_shows.ics.

Design commitments (anti-slop):

- Palette: night-sky navy #0f1424 ground, bone #efe9dd text, bolt red #e0392f
  and electric blue #2f6fe0 accents. Traced to the lightning-bolt mark; not
  framework indigo and not the cream-and-terracotta default the brief bans.
- Type: Barlow Semi Condensed for headings, Barlow for body, from Google
  Fonts with a system sans fallback; tabular figures in the date column.
  Chosen to echo gig-poster woodtype without pastiche.
- Layout: a dense date-sheet (tour itinerary rows under month rules), not a
  grid of identical cards. One dominant element per view.
- A small original lightning-bolt SVG in the header. No Steal Your Face skull
  or other trademarked art.
- Sentence-case headings, prefers-reduced-motion respected, responsive to
  about 380px.
- Footer states honestly that KC coverage is thin because local bands post to
  Facebook, which the feed cannot reach, and that dates and times should be
  confirmed with the venue.

## Automation

.github/workflows/update.yml: daily cron plus workflow_dispatch. Permissions
contents: read, pages: write, id-token: write. Concurrency group "pages".
Steps: checkout, setup-python 3.12, pip install requests beautifulsoup4 lxml,
run the scraper with --weeks 60 writing gd_shows.{csv,ics,json} into ./site,
copy index.html into ./site, then configure-pages, upload-pages-artifact
(path ./site), deploy-pages. Playwright is not installed in the Action.

## Error handling

- Every network call: browser-like User-Agent and an explicit timeout.
- Every adapter wrapped so a single failure logs and continues.
- Unparseable dates keep raw_date and land in held_for_review.
- Anchored-state cities with unknown coordinates are dropped and counted.
- The dashboard falls back to SEED when the JSON fetch fails.

## Testing and verification

- Unit checks on the shared date parser: typo years, missing years, rollover
  past 30 days, time stripping, " // " act splitting.
- Unit checks on assign_region: full-state pass-through, in-radius and
  out-of-radius anchored cities, unknown anchored city dropped.
- Unit checks on the Dead filter and dedupe key.
- Live verification before completion: nonzero counts from the directory and
  the three KC venues, DSO dates from Seated before region filtering, and a
  per-source count summary.

## Risks

- Venue scrapers depend on page structure that can change silently. The
  stderr per-source counts are the detection mechanism; the README notes that
  a source whose count drops to zero across runs likely broke.
- Seated tour ids rotate when a band rebuilds its site; find_seated_id.py is
  the recovery path.
- Nominatim is rate-limited and optional; the gazetteer covers the common
  cases without it.

## Out of scope

Bandsintown, Songkick, Facebook, and per-site headless scrapers for
GoDaddy/Wix/Squarespace tour builders, per the exclusions above. No database,
no server, no build tooling.

## Style constraint

No em dashes anywhere in code comments or docs.
