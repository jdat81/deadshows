"""Dev helper: discover a band's Seated tour id.

Usage: python find_seated_id.py <band tour page URL>

Renders the page with Playwright and watches network requests for
cdn.seated.com/api/tour/<id>. Playwright is a dev dependency for this
helper only; the scheduled run never imports this module.

Setup: pip install playwright && playwright install chromium
"""

from __future__ import annotations

import re
import sys
from urllib.parse import urlsplit

TOUR_RE = re.compile(r"cdn\.seated\.com/api/tour/([0-9a-f-]{36})")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    url = sys.argv[1]
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed. Run: pip install playwright "
              "&& playwright install chromium", file=sys.stderr)
        return 1

    found: list[str] = []

    def on_request(req):
        m = TOUR_RE.search(req.url)
        if m and m.group(1) not in found:
            found.append(m.group(1))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("request", on_request)
        page.goto(url, wait_until="networkidle", timeout=60000)
        browser.close()

    if not found:
        print("No Seated tour id seen. The band may not use Seated.",
              file=sys.stderr)
        return 1
    parts = urlsplit(url)
    referer = f"{parts.scheme}://{parts.netloc}/"
    for tid in found:
        print(f"tour id: {tid}")
        print(f'    "BAND NAME": ("{tid}", "{referer}"),')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
