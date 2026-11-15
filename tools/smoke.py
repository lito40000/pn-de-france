"""Headless check of the map page: loads it, taps a point, saves screenshots to shots/."""
import os
import sys
from playwright.sync_api import sync_playwright

page_url = "file://" + os.path.abspath("app/src/main/assets/www/index.html")
os.makedirs("shots", exist_ok=True)
errors = []

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    ctx = b.new_context(viewport={"width": 412, "height": 860}, device_scale_factor=2, has_touch=True,
                        geolocation={"latitude": 43.49, "longitude": -0.90}, permissions=["geolocation"])
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(page_url)
    pg.wait_for_function("document.getElementById('overlay').classList.contains('hide')", timeout=30000)
    pg.wait_for_timeout(4000)
    pg.screenshot(path="shots/1-start.png")

    # Zoom on Orthez and tap the PN 283 point on screen
    pg.evaluate("map.setView([43.4843451, -0.7701373], 15, {animate:false})")
    pg.wait_for_timeout(4000)
    pg.screenshot(path="shots/2-zoom.png")
    pt = pg.evaluate("(() => { const q = map.latLngToContainerPoint([43.484345, -0.770137]); return [q.x, q.y]; })()")
    pg.mouse.click(pt[0], pt[1])
    pg.wait_for_timeout(1200)
    opened = pg.evaluate("document.getElementById('sheet').classList.contains('open')")
    title = pg.evaluate("document.getElementById('t').textContent")
    pg.screenshot(path="shots/3-tap.png")

    # Search a national point
    pg.evaluate("closeSheet()")
    pg.fill("#q", "PN 96")
    pg.wait_for_timeout(800)
    pg.screenshot(path="shots/4-search.png")
    n = pg.evaluate("PN.length")
    b.close()

print("points:", n, "| sheet open after tap:", opened, "| title:", title)
print("page errors:", errors)
if not opened or errors:
    sys.exit(1)
