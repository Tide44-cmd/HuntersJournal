"""Optional offline browser check. Install Playwright and run after preview.py."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=sys.argv[1] if len(sys.argv)>1 else None)
    for width in (1280, 390):
        p = browser.new_page(viewport={"width":width,"height":980})
        errors = []
        p.on("pageerror",lambda exc: errors.append(str(exc)))
        p.goto((root / "preview/index.html").as_uri())
        p.set_default_timeout(4000)
        assert p.locator("#name").inner_text()=="Rowan", errors
        assert p.locator("#year").input_value()=="2027"
        assert p.locator("#hunts article").count()==10
        assert p.locator("#panels button").count()==12
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert p.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
        p.evaluate("document.fonts.ready")
        assert p.evaluate("document.fonts.check('600 20px Cinzel') && document.fonts.check('600 20px \"EB Garamond\"')")
        assert p.locator("#award span").count()==10
        assert "Gold" in p.locator("#award").inner_text()
        assert p.locator("#panels small.gold").count()==2
        p.screenshot(path=root/f"preview/site-{width}.png")
        p.locator("#chapter").screenshot(path=root/f"preview/chapter-{width}.png")
        p.locator("#panels button").nth(11).click()
        assert "Come back" in p.locator("#hunts").inner_text()
        p.locator("#months button").nth(1).click()
        assert p.locator(".unearned").count()==3
        assert p.locator("#award").text_content().count("◆")==7
        assert p.locator("article:not(.unearned) img[src$='-silver.png']").count()==7
        p.fill("#query","Fin")
        p.locator("#results button").last.click()
        assert p.locator("#name").inner_text()=="Finch"
        assert "hunter=finch" in p.url
        p.reload()
        assert p.locator("#name").inner_text()=="Finch"
        assert not errors,errors
        print(width,"passed")
    draft = browser.new_page(viewport={"width":1280,"height":980})
    draft.goto((root / "preview/chapters.html").as_uri())
    draft.set_default_timeout(5000)
    assert not draft.locator("#overview").is_visible()
    assert draft.locator("#hunts h3").all_text_contents()[1]=="Bullseye"
    assert draft.locator("#hunts h3").all_text_contents()[-2:]==["Crowning Glory","Fresh Tracks"]
    for m in range(12):
        draft.locator("#months button").nth(m).click()
        draft.evaluate("Promise.all(Array.from(document.querySelectorAll('#hunts img'),img=>img.decode()))")
        assert draft.locator("#hunts article p").count()==10
        assert draft.locator("#hunts img[src$='-gold.png']").count()==10
    print("All twelve staff chapters passed")
    gallery = browser.new_page(viewport={"width":1120,"height":760})
    gallery.goto((root / "preview/badges.html").as_uri())
    assert gallery.locator("main img").count()==30
    gallery.screenshot(path=root/"preview/tiers.png")
    gallery.select_option("#month","December")
    gallery.select_option("#tier","Silver")
    assert gallery.locator("main img").count()==10
    assert gallery.locator("main img").last.get_attribute("src").endswith("120-silver.png")
    gallery.evaluate("""() => {
      const main = document.querySelector("main");
      document.body.style = "margin:0;padding:0;width:1080px;max-width:none";
      document.body.replaceChildren(main);
      main.style = "display:grid;grid-template-columns:repeat(10,108px);gap:0";
      main.replaceChildren(...Array.from({length:120},(_,i)=>{
        const img = new Image();
        img.style.width="108px";
        img.src="../web/badges/"+String(i+1).padStart(3,"0")+"-"+["bronze","silver","gold"][Math.floor(i/10)%3]+".png";
        return img;
      }));
    }""")
    gallery.evaluate("Promise.all(Array.from(document.images,img=>img.decode()))")
    gallery.locator("main").screenshot(path=root/"preview/all-designs.png")
    browser.close()


