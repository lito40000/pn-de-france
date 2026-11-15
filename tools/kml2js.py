"""Convert the Google My Maps KML export into app/src/main/assets/www/pn.js."""
import json
import sys
import xml.etree.ElementTree as ET

src, dst = sys.argv[1], sys.argv[2]
ns = {"k": "http://www.opengis.net/kml/2.2"}
root = ET.parse(src).getroot()
names, lats, lons = [], [], []
for pm in root.iter("{http://www.opengis.net/kml/2.2}Placemark"):
    c = pm.find(".//k:Point/k:coordinates", ns)
    if c is None or not c.text:
        continue
    parts = c.text.strip().replace("\n", ",").split(",")
    try:
        lon, lat = float(parts[0]), float(parts[1])
    except ValueError:
        continue
    n = pm.find("k:name", ns)
    names.append((n.text or "PN").strip() if n is not None else "PN")
    lats.append(round(lat * 1e5))
    lons.append(round(lon * 1e5))

if len(names) < 100:
    sys.exit(f"Trop peu de points trouvés ({len(names)}) : la carte est-elle toujours partagée ?")

data = {"v": 1, "pn": {"n": names, "la": lats, "lo": lons}}
with open(dst, "w", encoding="utf-8") as f:
    f.write("window.PN_DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";")
print(f"{len(names)} passages à niveau écrits dans {dst}")
