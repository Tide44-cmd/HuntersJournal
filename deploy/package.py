"""Create separate Pi and static-site archives from allowlists."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
badges = [f"badges/{i:03}-{tier}.png" for i in range(1,121) for tier in ("bronze","silver","gold")]
site = ["index.html","journal.js","journal.css","avatar.png","overview.png","parchment.jpg",
        "first-hunter.png","prologue.png",
        "fonts/Cinzel.ttf","fonts/EBGaramond.ttf","fonts/Cinzel-OFL.txt","fonts/EBGaramond-OFL.txt",
        "LUCIDE-LICENSE.txt",*badges]
private = [
    "prologue.py","preview/prologue.html","preview/legacy.jpg","tests/test_prologue.py",
    "bot.py","practice.py","database.py","cards.py","publish.py","manage.py","schema.sql","requirements.txt",
    ".gitignore",".env.example","README.md","PI-SETUP.md","PROFILE.md","challenges-2027.csv",
    "deploy/discordhuntersjournal.service","deploy/install-service.sh",".gitattributes",
    "deploy/hunters-journal.service","tests/test_journal.py","preview.py","preview/badges.html",
    "preview/annual.jpg","preview/january.jpg","preview/august.jpg","art/README.md",
    "preview/index.html","preview/chapters.html",
    "benchmark.py","layers/annual.jpg",*[f"layers/{m}.jpg" for m in range(13)],
]


def build():
    with ZipFile(ROOT/"HuntersJournal-Pi.zip","w",ZIP_DEFLATED,compresslevel=1) as pi:
        for name in private:
            pi.write(ROOT / name,name)
        for name in site:
            pi.write(WEB / name,"web/"+name)
    with ZipFile(ROOT/"HuntersJournal-Pages.zip","w",ZIP_DEFLATED,compresslevel=1) as pages:
        for name in site:
            pages.write(WEB / name,name)
        pages.writestr(".nojekyll","")
        pages.writestr("data.json",'{"years":{},"hunters":[]}')
    for variant in ("Pi","Pages"):
        with ZipFile(ROOT/f"HuntersJournal-{variant}.zip") as archive:
            assert archive.testzip() is None
            assert not any(Path(n).name == ".env" or ".db" in n for n in archive.namelist())
            assert sum("badges/" in n for n in archive.namelist())==360
            if variant == "Pages":
                assert not any(n.startswith("preview/") or n.endswith(".csv") for n in archive.namelist())
            print(variant, len(archive.namelist()),"files checked")


if __name__=="__main__":
    build()
