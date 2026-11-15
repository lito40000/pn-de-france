"""Turn a one-page schema PDF into a zoomable tile pyramid (WebP) for Leaflet CRS.Simple.

Usage: pdf2tiles.py <in.pdf> <out_dir> [dpi] [gray|color]
Writes out_dir/{z}/{x}/{y}.webp and out_dir/info.json ({width, height, maxZoom, tile}).
"""
import json
import math
import os
import subprocess
import sys
import tempfile

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
src, out = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 200
color = len(sys.argv) > 4 and sys.argv[4] == "color"
MODE, WHITE = ("RGB", (255, 255, 255)) if color else ("L", 255)
TILE = 256

with tempfile.TemporaryDirectory() as tmp:
    base = os.path.join(tmp, "page")
    subprocess.run(["pdftoppm", "-r", str(dpi), "-png", "-singlefile"] + ([] if color else ["-gray"]) + [src, base], check=True)
    full = Image.open(base + ".png").convert(MODE)

W, H = full.size
max_z = math.ceil(math.log2(max(W, H) / TILE))
os.makedirs(out, exist_ok=True)
count = size = 0
for z in range(max_z, -1, -1):
    scale = 2 ** (max_z - z)
    img = full if scale == 1 else full.resize((math.ceil(W / scale), math.ceil(H / scale)), Image.LANCZOS)
    w, h = img.size
    for x in range(math.ceil(w / TILE)):
        for y in range(math.ceil(h / TILE)):
            tile = img.crop((x * TILE, y * TILE, min((x + 1) * TILE, w), min((y + 1) * TILE, h)))
            if tile.size != (TILE, TILE):
                pad = Image.new(MODE, (TILE, TILE), WHITE)
                pad.paste(tile, (0, 0))
                tile = pad
            ex = tile.getextrema()
            if (ex == (255, 255)) if not color else all(e == (255, 255) for e in ex):  # blank tile: skipped, the viewer shows white
                continue
            d = os.path.join(out, str(z), str(x))
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, f"{y}.webp")
            tile.save(p, "WEBP", quality=72, method=6)
            count += 1
            size += os.path.getsize(p)
with open(os.path.join(out, "info.json"), "w") as f:
    json.dump({"width": W, "height": H, "maxZoom": max_z, "tile": TILE}, f)
print(f"{src}: {W}x{H}px, zoom 0-{max_z}, {count} tuiles, {size / 1e6:.1f} Mo")
