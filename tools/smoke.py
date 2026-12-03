"""Headless check of the map page: loads it, taps a point, saves screenshots to shots/."""
import os
import sys
from playwright.sync_api import sync_playwright

page_url = "file://" + os.path.abspath("app/src/main/assets/www/index.html")
os.makedirs("shots", exist_ok=True)
errors = []

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = b.new_context(viewport={"width": 412, "height": 860}, device_scale_factor=2, has_touch=True,
                        geolocation={"latitude": 43.49, "longitude": -0.90}, permissions=["geolocation"])
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(page_url)
    pg.wait_for_selector("#intro.play", timeout=15000)
    for ms, name in ((450, "0a-intro"), (1300, "0b-intro"), (1000, "0c-intro"), (1200, "0d-intro")):
        pg.wait_for_timeout(ms)
        pg.screenshot(path=f"shots/{name}.png")
    pg.wait_for_timeout(1500)
    pg.wait_for_function("document.getElementById('overlay').classList.contains('hide')", timeout=30000)
    pg.wait_for_timeout(4000)
    pg.screenshot(path="shots/1-start.png")

    # Zoom on Orthez and tap the PN 283 point on screen
    pg.evaluate("map.setView([43.4843451, -0.7701373], 15, {animate:false}); 0")
    pg.wait_for_timeout(4000)
    pg.screenshot(path="shots/2-zoom.png")
    pt = pg.evaluate("(() => { const q = map.latLngToContainerPoint([43.484345, -0.770137]); return [q.x, q.y]; })()")
    pg.mouse.click(pt[0], pt[1])
    gl_ok = pg.evaluate("!!(window.maplibregl)")
    print("maplibre loaded:", gl_ok)
    pg.wait_for_timeout(1200)
    opened = pg.evaluate("document.getElementById('sheet').classList.contains('open')")
    title = pg.evaluate("document.getElementById('t').textContent")
    # tap a second and a third PN while the sheet is open (regression: only the first tap worked)
    seq = []
    for lat, lon in ((43.486567, -0.776934), (43.488704, -0.797957)):
        # put the PN in the upper part of the screen, above the open sheet
        pg.evaluate(f"map.setView([{lat}, {lon}], 15, {{animate:false}}); map.panBy([0, 200], {{animate:false}}); 0")
        pg.wait_for_timeout(1500)
        q = pg.evaluate(f"(() => {{ const p = map.latLngToContainerPoint([{lat}, {lon}]); return [p.x, p.y]; }})()")
        pg.mouse.click(q[0], q[1])
        pg.wait_for_timeout(900)
        seq.append(pg.evaluate("document.getElementById('sheet').classList.contains('open') ? document.getElementById('t').textContent : 'fermée'"))
    print("taps suivants:", seq)
    if seq != ["PN 285", "PN 286"]:
        errors.append("second tap failed: " + str(seq))
    pg.screenshot(path="shots/3-tap.png")
    print("650000 count:", pg.evaluate("PN.filter(p => p.ligne === '650000').length"), "| sncf added:", pg.evaluate("PN.filter(p => p.sncf).length"))

    # Favourite + note on PN 286 (sheet currently open from the previous taps)
    pg.click("#favBtn"); pg.wait_for_timeout(200)
    pg.click("#moreBtn"); pg.wait_for_timeout(200)
    pg.fill("#myNote", "portail code 1234"); pg.wait_for_timeout(700)
    print("favori:", pg.evaluate("[document.getElementById('favBtn').textContent, localStorage.getItem('fav')]"))
    pg.evaluate("closeSheet()")
    pg.fill("#q", "portail"); pg.wait_for_timeout(700)
    print("recherche dans les notes:", pg.evaluate("[...document.querySelectorAll('#results button b')].map(b => b.textContent)"))
    pg.fill("#q", ""); pg.evaluate("document.getElementById('results').style.display='none'")
    pg.click("#openMenu"); pg.wait_for_timeout(300); pg.click("#mFav"); pg.wait_for_timeout(400)
    pg.screenshot(path="shots/14-favoris.png")
    pg.evaluate("closeSheetIfOpen()")
    # Nearest PN (test position near Puyoo)
    pg.click("#nearBtn"); pg.wait_for_timeout(4000)
    print("PN proches:", pg.evaluate("[...document.querySelectorAll('#nearList button')].slice(0,3).map(b => b.innerText.replace(/\\n/g,' '))"))
    pg.screenshot(path="shots/15-proches.png")
    pg.evaluate("closeSheetIfOpen()")
    # Offline panel
    pg.click("#openMenu"); pg.wait_for_timeout(300); pg.click("#mOff"); pg.wait_for_timeout(500)
    print("hors connexion:", pg.evaluate("document.getElementById('offSectorEst').textContent"))
    pg.screenshot(path="shots/16-horsligne.png")
    pg.evaluate("closeSheetIfOpen()")

    # Search by line number + PN
    pg.evaluate("closeSheet()")
    pg.fill("#q", "650000 PN 283")
    pg.wait_for_timeout(800)
    pg.screenshot(path="shots/4-search.png")
    found = pg.evaluate("document.querySelectorAll('#results button').length")
    print("results for '650000 PN 283':", found)
    for q in ["pn 226 65000", "PN 221 650000", "PN 23 656000", "656000 292+537", "orthez 650000"]:
        pg.fill("#q", q)
        pg.wait_for_timeout(600)
        print("results for %r:" % q, pg.evaluate("[...document.querySelectorAll('#results button')].map(b => b.innerText.replace(/\\n/g, ' ')).slice(0,3)"))
    pg.fill("#q", "PN 23 656000")
    pg.wait_for_timeout(600)
    pg.screenshot(path="shots/4b-search.png")
    pg.fill("#q", "")
    pg.evaluate("document.getElementById('results').style.display='none'")

    # Line selector, then search inside that line
    pg.evaluate("document.getElementById('results').style.display='none'")
    pg.click("#lineBtn")
    pg.wait_for_timeout(600)
    pg.screenshot(path="shots/9a-lines.png")
    pg.click("#lineList button[data-l='650000']")
    pg.wait_for_timeout(2000)
    pg.fill("#q", "PN 22")
    pg.wait_for_timeout(800)
    print("ligne 650000 + 'PN 22':", pg.evaluate("[...document.querySelectorAll('#results button')].map(b => b.innerText.split('\\n')[0] + ' / ' + b.innerText.split('\\n')[1])"))
    pg.fill("#q", "283")
    pg.wait_for_timeout(800)
    print("ligne 650000 + '283':", pg.evaluate("[...document.querySelectorAll('#results button')].map(b => b.innerText.split('\\n')[1]).slice(0,5)"))
    pg.screenshot(path="shots/9b-line-search.png")
    pg.fill("#q", "")
    pg.evaluate("applyLine('')")
    pg.wait_for_timeout(1200)
    # S11 schemas
    pg.click("#openMenu")
    pg.wait_for_timeout(500)
    pg.screenshot(path="shots/10a-menu.png")
    pg.click("#mS11")
    pg.wait_for_timeout(500)
    pg.screenshot(path="shots/10-docs.png")
    pg.click("#docList button")
    pg.wait_for_timeout(3000)
    pg.screenshot(path="shots/11-viewer.png")
    pg.evaluate("vmap.setZoom(vmap.getMaxZoom() - 1.5); 0")
    pg.wait_for_timeout(2500)
    pg.screenshot(path="shots/12-viewer-zoom.png")
    pg.evaluate("closeSheetIfOpen(); closeSheetIfOpen()")

    # Town names readability
    pg.evaluate("map.setView([43.50, -0.85], 11, {animate:false}); 0")
    pg.wait_for_timeout(6000)
    pg.screenshot(path="shots/5-towns.png")
    pg.evaluate("map.setView([43.4843, -0.7701], 16, {animate:false}); 0")
    pg.wait_for_timeout(6000)
    pg.screenshot(path="shots/6-streets.png")
    pg.evaluate("map.setView([43.6785, -1.0126], 15, {animate:false}); 0")
    pg.wait_for_timeout(5000)
    pg.screenshot(path="shots/6b-labels.png")
    pg.evaluate("map.setView([43.60, -0.95], 12, {animate:false}); 0")
    pg.wait_for_timeout(4000)
    pg.screenshot(path="shots/6c-labels-z11.png")
    print("labels z12:", pg.evaluate("labelLayer ? labelLayer.getLayers().length : 0"))
    pg.click("#lblBtn"); pg.wait_for_timeout(400)
    print("after 1st tap:", pg.evaluate("labelLayer ? labelLayer.getLayers().length : 0"))
    pg.screenshot(path="shots/6d-labels-off.png")
    pg.click("#lblBtn"); pg.wait_for_timeout(400)
    print("after 2nd tap:", pg.evaluate("labelLayer ? labelLayer.getLayers().length : 0"))
    pg.evaluate("map.setView([43.53, -0.95], 12, {animate:false}); 0")
    pg.wait_for_timeout(6000)
    pg.screenshot(path="shots/7-rails.png")
    pg.evaluate("setBase(1); 0")
    pg.wait_for_timeout(7000)
    pg.screenshot(path="shots/8-satellite.png")
    pg.evaluate("setBase(0); 0")
    n = pg.evaluate("PN.length")

    # Small phone: sheet of PN 229 / PN 230 (line 650000), navigation links present?
    ctx2 = b.new_context(viewport={"width": 360, "height": 640}, device_scale_factor=2, has_touch=True)
    p2 = ctx2.new_page()
    p2.on("pageerror", lambda e: errors.append("small: " + str(e)))
    p2.goto(page_url + "?nointro")
    p2.wait_for_function("document.getElementById('overlay').classList.contains('hide')", timeout=30000)
    p2.wait_for_timeout(1500)
    for num in ("229", "230"):
        r = p2.evaluate("""(num) => {
          const i = PN.findIndex(p => p.ligne === '650000' && /^PN /.test(p.title) && p.title.split(' ')[1] === num);
          if(i < 0) return 'introuvable';
          goTo(i);
          return i;
        }""", num)
        p2.wait_for_timeout(2500)
        info = p2.evaluate("""() => { const s = document.getElementById('sheet'); const g = document.getElementById('nG'); const w = document.getElementById('nW');
          const rg = g.getBoundingClientRect(), rw = w.getBoundingClientRect();
          return {open: s.classList.contains('open'), title: document.getElementById('t').textContent, g: g.getAttribute('href'), w: w.getAttribute('href'),
                  gVisible: rg.top >= 0 && rg.bottom <= innerHeight, wVisible: rw.top >= 0 && rw.bottom <= innerHeight, sheetTop: s.firstElementChild.getBoundingClientRect().top}; }""")
        print("PN", num, "650000:", r, info)
        p2.screenshot(path=f"shots/13-small-pn{num}.png")
        p2.evaluate("closeSheet()")
    # Annuaire: contacts kept from the old on-call page are migrated
    ctx3 = b.new_context(viewport={"width": 412, "height": 860}, device_scale_factor=2)
    ctx3.add_init_script("""if(!localStorage.getItem('annuaire')) localStorage.setItem('ast2.contacts', JSON.stringify({'FAURE': {tel: '0612345678', mail: 'n.faure@example.fr'}, 'MAYE': {tel: '0698765432'}}));""")
    p3 = ctx3.new_page()
    p3.on("pageerror", lambda e: errors.append("annuaire: " + str(e)))
    p3.goto("file://" + os.path.abspath("app/src/main/assets/www/annuaire.html"))
    p3.wait_for_timeout(800)
    print("annuaire:", p3.evaluate("[document.querySelectorAll('.c').length, document.querySelector('a.call[href=\\'tel:0612345678\\']') ? 'tel FAURE ok' : 'tel FAURE absent']"))
    p3.screenshot(path="shots/17-annuaire.png")
    p3.click("#add"); p3.fill("#fN", "REGULATEUR PAU"); p3.fill("#fR", "Régulation"); p3.fill("#fT", "0559000000"); p3.click("#fSave")
    p3.wait_for_timeout(300)
    p3.fill("#q", "regul"); p3.wait_for_timeout(300)
    print("annuaire recherche:", p3.evaluate("[...document.querySelectorAll('.who b')].map(b => b.textContent)"))
    b.close()

print("points:", n, "| sheet open after tap:", opened, "| title:", title)
print("page errors:", errors)
if not opened or errors:
    sys.exit(1)
