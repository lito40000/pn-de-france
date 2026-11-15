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
    pg.evaluate("map.setView([43.4843451, -0.7701373], 15, {animate:false})")
    pg.wait_for_timeout(4000)
    pg.screenshot(path="shots/2-zoom.png")
    pt = pg.evaluate("(() => { const q = map.latLngToContainerPoint([43.484345, -0.770137]); return [q.x, q.y]; })()")
    pg.mouse.click(pt[0], pt[1])
    gl_ok = pg.evaluate("!!(window.maplibregl)")
    print("maplibre loaded:", gl_ok)
    pg.wait_for_timeout(1200)
    opened = pg.evaluate("document.getElementById('sheet').classList.contains('open')")
    title = pg.evaluate("document.getElementById('t').textContent")
    pg.screenshot(path="shots/3-tap.png")
    print("650000 count:", pg.evaluate("PN.filter(p => p.ligne === '650000').length"), "| sncf added:", pg.evaluate("PN.filter(p => p.sncf).length"))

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
    pg.evaluate("vmap.setZoom(vmap.getMaxZoom() - 1.5)")
    pg.wait_for_timeout(2500)
    pg.screenshot(path="shots/12-viewer-zoom.png")
    pg.evaluate("closeSheetIfOpen(); closeSheetIfOpen()")

    # Town names readability
    pg.evaluate("map.setView([43.50, -0.85], 11, {animate:false})")
    pg.wait_for_timeout(6000)
    pg.screenshot(path="shots/5-towns.png")
    pg.evaluate("map.setView([43.4843, -0.7701], 16, {animate:false})")
    pg.wait_for_timeout(6000)
    pg.screenshot(path="shots/6-streets.png")
    pg.evaluate("map.setView([43.6785, -1.0126], 15, {animate:false})")
    pg.wait_for_timeout(5000)
    pg.screenshot(path="shots/6b-labels.png")
    pg.evaluate("map.setView([43.53, -0.95], 12, {animate:false})")
    pg.wait_for_timeout(6000)
    pg.screenshot(path="shots/7-rails.png")
    pg.evaluate("setBase(1)")
    pg.wait_for_timeout(7000)
    pg.screenshot(path="shots/8-satellite.png")
    pg.evaluate("setBase(0)")
    n = pg.evaluate("PN.length")
    b.close()

print("points:", n, "| sheet open after tap:", opened, "| title:", title)
print("page errors:", errors)
if not opened or errors:
    sys.exit(1)
