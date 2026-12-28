"""Optional offline SVG to PNG build. No browser needed by the bot."""
import base64
import csv
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

icons = json.loads(Path("art/symbols.json").read_text())
with Path("art/assignments.csv").open(encoding="utf8", newline="") as f:
    assignments = list(csv.DictReader(f))
for field in ("badge","scene"):
    if sorted(int(r[field]) for r in assignments) != list(range(1,121)):
        raise ValueError(f"Expected each {field} from 1 to 120 exactly once.")
if {r["symbol"] for r in assignments} != set(icons):
    raise ValueError("Each badge needs a unique known symbol.")
by_scene = {int(r["scene"])-1:r for r in assignments}
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel=sys.argv[1] if len(sys.argv)>1 else None)
    page = browser.new_page()
    page.add_script_tag(path="art/badges.js")
    for slot in range(10):
        atlas = Path("art/atlas.png" if not slot else f"art/atlas{slot+1}.png")
        page.evaluate("texture", base64.b64encode(atlas.read_bytes()).decode())
        for i in range(slot,120,10):
            item = by_scene[i]
            number = int(item["badge"])
            for tier in ("bronze", "silver", "gold"):
                encoded = page.evaluate("paint", [i, tier, icons[item["symbol"]]])
                Path(f"web/badges/{number:03}-{tier}.png").write_bytes(base64.b64decode(encoded))
    browser.close()
