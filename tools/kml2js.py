"""Build app/src/main/assets/www/pn.js from the map exports.

Usage: kml2js.py <france.kml> <zone.tsv> <out.js>

- france.kml : Google My Maps export "TOUS LES PN DE FRANCE" (national list)
- zone.tsv   : more precise points for one area (name|description|lat|lon),
               from the "PN" My Maps. Each PN in it replaces the national
               point with the same PN number within 5 km.
"""
import json
import math
import re
import sys
import xml.etree.ElementTree as ET

src, zone_path, dst = sys.argv[1], sys.argv[2], sys.argv[3]
K = "{http://www.opengis.net/kml/2.2}"

orig = []
for pm in ET.parse(src).getroot().iter(K + "Placemark"):
    c = pm.find(f".//{K}Point/{K}coordinates")
    if c is None or not c.text:
        continue
    parts = c.text.strip().replace("\n", ",").split(",")
    try:
        lon, lat = float(parts[0]), float(parts[1])
    except ValueError:
        continue
    n = pm.find(K + "name")
    orig.append({"n": (n.text or "PN").strip() if n is not None else "PN", "lat": lat, "lon": lon})

zone = []
with open(zone_path, encoding="utf-8") as f:
    for line in f:
        line = line.rstrip("\n")
        if not line:
            continue
        name, desc, lat, lon = line.split("|")
        name = " ".join(name.split())  # also turns non-breaking spaces into spaces
        desc = re.sub(r"\s*<br\s*/?>\s*", "\n", desc).strip()
        zone.append({"n": name, "d": desc, "lat": float(lat), "lon": float(lon)})

if len(orig) < 100:
    sys.exit(f"Trop peu de points trouvés ({len(orig)}) dans {src}")


def km(a, b):
    dx = (a["lon"] - b["lon"]) * math.cos(math.radians(a["lat"])) * 111.32
    dy = (a["lat"] - b["lat"]) * 110.57
    return math.hypot(dx, dy)


def pn_num(name):
    m = re.search(r"\bPN\s+(\d+)", name, re.I)
    if m:
        return m.group(1)
    return name if name.isdigit() else None


removed = set()
for z in zone:
    k = pn_num(z["n"])
    if not k:
        continue
    best, bd = None, 1e9
    for i, o in enumerate(orig):
        if pn_num(o["n"]) != k:
            continue
        d = km(z, o)
        if d < bd:
            best, bd = i, d
    if best is not None and bd < 5:
        removed.add(best)

kept = [o for i, o in enumerate(orig) if i not in removed]
data = {
    "v": 2,
    "pn": {
        "n": [o["n"] for o in kept],
        "la": [round(o["lat"] * 1e5) for o in kept],
        "lo": [round(o["lon"] * 1e5) for o in kept],
    },
    "z": [[z["n"], z["d"], round(z["lat"] * 1e5), round(z["lon"] * 1e5)] for z in zone],
}
with open(dst, "w", encoding="utf-8") as f:
    f.write("window.PN_DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";")
print(f"{len(orig)} points nationaux, {len(removed)} remplacés par la zone précise, "
      f"{len(zone)} points de zone -> {len(kept) + len(zone)} points dans {dst}")
