"""Optional offline layout build. The Pi archive already includes the results."""
from base64 import b64decode
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "layers"
out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=sys.argv[1] if len(sys.argv)>1 else None)
    page = browser.new_page()
    def asset(route):
        path = (ROOT / route.request.url.split("/",3)[3]).resolve()
        if path.is_relative_to(ROOT) and path.suffix in {".html",".png"} and path.exists():
            route.fulfill(path=path)
        else:
            route.abort()

    page.route("**/*", asset)
    page.goto("https://journal.invalid/art/prepare.html")
    for month in range(13):
        tiles, background = page.evaluate("layers", month)
        (out/f"{month}.jpg").write_bytes(b64decode(tiles))
        if month == 0:
            (out/"annual.jpg").write_bytes(b64decode(background))
        elif month == 1:
            (ROOT/"web/parchment.jpg").write_bytes(b64decode(background))
    browser.close()
