"""Build the S11 schema tiles into app/src/main/assets/www/s11/ and write s11/index.js."""
import json
import os
import subprocess
import sys

OUT = "app/src/main/assets/www/s11"
SCHEMAS = [
    {"id": "puyoo-mousserolles", "pdf": "data/s11/S11_PUYOO_-_MOUSSEROLLES.pdf", "dpi": 200, "mode": "gray",
     "title": "Puyoo – Mousserolles", "sub": "Consigne S11 · copie non tenue à jour"},
    {"id": "nay-lacq", "pdf": "data/s11/S11_NAY_LACQ.pdf", "dpi": 200, "mode": "gray",
     "title": "Nay – Lacq", "sub": "Consigne S11 · copie non tenue à jour"},
    {"id": "ligne-650000", "pdf": "data/s11/Ligne_650_000_Toulouse_Bayonne.pdf", "dpi": 200, "mode": "color",
     "title": "Ligne 650 000 Toulouse – Bayonne", "sub": "Schéma de ligne · non mis à jour"},
]
index = []
for s in SCHEMAS:
    d = os.path.join(OUT, s["id"])
    subprocess.run([sys.executable, "tools/pdf2tiles.py", s["pdf"], d, str(s["dpi"]), s["mode"]], check=True)
    info = json.load(open(os.path.join(d, "info.json")))
    index.append({"id": s["id"], "title": s["title"], "sub": s["sub"], "w": info["width"], "h": info["height"], "maxZoom": info["maxZoom"]})
with open(os.path.join(OUT, "index.js"), "w", encoding="utf-8") as f:
    f.write("window.S11=" + json.dumps(index, ensure_ascii=False) + ";")
print("index:", index)
