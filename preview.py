"""Build a sample preview with simulated progress, without a bot token."""
from datetime import datetime
from pathlib import Path
import json
import tempfile

from cards import card, draw_page, page_state, prologue_card
from prologue import EXAMPLE, import_records
from database import Journal, ROOT, UTC
from publish import snapshot


def build():
    dest = ROOT / "preview"
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        db = Journal(Path(tmp) / "demo.db", clock=lambda: now)
        now = datetime(2027,1,5,tzinfo=UTC)
        db.init()
        db.sign_off(2027, ROOT / "challenges-2027.csv")
        for uid, (name, counts) in enumerate([("Rowan", [10,7,4,9,10,5,2,7]),
                                              ("Finch", [4,5,1,3,8,6,10,4])],1):
            db.preference(uid, name, share=True)
            for m, count in enumerate(counts,1):
                now = datetime(2027,m,5,tzinfo=UTC)
                for i in range(1,count+1):
                    sid = db.submit(uid,name,(m-1)*10+i,"Example only")
                    db.decide(sid,100,"approved")
        import_records(db, {1:dict(enumerate(EXAMPLE,1))}, apply=True)
        (dest / "legacy.jpg").write_bytes(prologue_card("Rowan",EXAMPLE).getvalue())
        pages = db.page(1,2027)
        for m, file in [(0,"annual"),(1,"january"),(8,"august")]:
            (dest/f"{file}.jpg").write_bytes(card(2027,pages,m).getvalue())
            draw_page(2027,m,page_state(pages,m)).save(dest/f"{file}.png")
        data = snapshot(db)
        for h in data["hunters"]:
            h["key"] = h["name"].lower()
        data["hunters"].sort(key=lambda h:h["name"])
        html = (ROOT / "web/index.html").read_text(encoding="utf8")
        for asset in ("avatar.png","journal.css","journal.js","LUCIDE-LICENSE.txt","first-hunter.png"):
            html = html.replace(asset,"../web/"+asset)
        def write_preview(filename, initial, extra=""):
            payload = json.dumps(data).replace("<",r"\u003c")
            output = html.replace("<head>", '<head>'
                f'<script>window.previewData={payload};'
                f'if(!location.hash) location.hash="{initial}";</script>{extra}')
            (dest / filename).write_text(output,encoding="utf8")

        write_preview("index.html","hunter=rowan&month=1")
        write_preview("prologue.html","hunter=rowan&view=prologue")
        # Simulate the end of December only in this disposable staff preview.
        now = datetime(2027,12,31,tzinfo=UTC)
        data = snapshot(db)
        data["hunters"] = [dict(key="draft",name="Draft",earned=[
            h["id"] for h in data["years"][2027]["hunts"]])]
        write_preview("chapters.html","hunter=draft&month=1", """
            <style>
            body header, #overview, #community, #journal>.row, #totals.stats, #status, .hint {display:none!important}
            #journal {padding-top:0}
            .draft-note {display:flex;justify-content:space-between;gap:1em;flex-wrap:wrap;padding-top:1em}
            .draft-note a {text-decoration:underline}
            @media print {#months, .draft-note, footer {display:none} #chapter {print-color-adjust:exact}}
            </style>""")
        review = dest / "chapters.html"
        review.write_text(review.read_text(encoding="utf8").replace('<main class="wrap">',
            '<main class="wrap"><div class="draft-note"><strong>Draft journal · All hunts shown in gold</strong>'
            '<a href="index.html">Journal preview</a><a href="badges.html">Compare tiers</a></div>'),encoding="utf8")
    print("Open preview/index.html for sample progress or preview/chapters.html for the full draft.")


if __name__ == "__main__":
    build()
