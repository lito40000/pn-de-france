"""Réseau ferré EN SERVICE (voies SNCF exploitées) pour le dessin des voies sur la carte.

Remplace le tracé des voies d'OpenStreetMap, qui montre encore des lignes fermées par la SNCF.
reseau.js : window.RESEAU = {"z": [[ligne, [lat0, lon0, dlat1, dlon1, ...]], ...]} (1e-5 degré, écarts successifs),
une seule voie par ligne (voie de référence), simplifiée à TOL mètres : vue d'ensemble légère.
En zoom fort, l'appli dessine les voies précises (V1, V2...) à partir des carreaux de PK.
"""
import json
import math
import re

REF = re.compile(r"v?1|unique|u|vu", re.I)


def _simplify(pts, tol):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        a, b = pts[i], pts[j]
        kx = 1.1132 * math.cos(math.radians(a[0] / 1e5))   # coordonnées en 1e-5 degré
        bx, by = (b[1] - a[1]) * kx, (b[0] - a[0]) * 1.1054
        L2 = bx * bx + by * by
        best, bi = 0.0, -1
        for k in range(i + 1, j):
            p = pts[k]
            px, py = (p[1] - a[1]) * kx, (p[0] - a[0]) * 1.1054
            t = max(0.0, min(1.0, (px * bx + py * by) / L2)) if L2 else 0.0
            d = math.hypot(px - t * bx, py - t * by)
            if d > best:
                best, bi = d, k
        if best > tol and bi > 0:
            keep[bi] = True
            stack += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]


def write_reseau(out, path, tol=25.0):
    lines = []
    npts = 0
    for line, segs in out.items():
        refs = [sg for sg in segs if REF.fullmatch(sg["v"])] or segs
        for sg in refs:
            a = sg["p"]
            pts = [(a[i], a[i + 1]) for i in range(0, len(a), 3)]
            s = _simplify(pts, tol * 1.0)
            flat, la, lo = [], 0, 0
            for k, (y, x) in enumerate(s):
                flat += [y - la, x - lo] if k else [y, x]
                la, lo = y, x
            lines.append([line, flat])
            npts += len(s)
    with open(path, "w", encoding="utf-8") as f:
        f.write("// Voies SNCF en service (SNCF Réseau) : lignes fermées exclues.\nwindow.RESEAU=")
        f.write(json.dumps({"z": lines}, separators=(",", ":")))
        f.write(";")
    print(f"PK : réseau en service -> {path} : {len(lines)} tronçons, {npts} points")


def load_tiles(d):
    """Relit les carreaux de PK (pk/*.js) en un seul jeu {ligne: [tronçons]}."""
    import os
    out, seen = {}, set()
    for f in sorted(os.listdir(d)):
        if not f.endswith(".js") or f == "index.js":
            continue
        t = open(os.path.join(d, f), encoding="utf-8").read()
        j = json.loads(t[t.index(",") + 1:t.rindex(")")])
        for line, segs in j.items():
            for sg in segs:
                if sg.get("i") in seen:
                    continue
                seen.add(sg.get("i"))
                out.setdefault(line, []).append(sg)
    return out


if __name__ == "__main__":
    import os
    import sys
    src = sys.argv[1]
    data = load_tiles(src) if os.path.isdir(src) else json.load(open(src))
    write_reseau(data, sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 15.0)
