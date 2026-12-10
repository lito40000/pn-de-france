"""Build app/src/main/assets/www/pk.js : tracé des voies avec leur PK (points kilométriques), pour :
- afficher le PK du point touché sur la voie,
- dessiner les bornes kilométriques,
- chercher un endroit par « ligne + PK ».

Usage : build_pk.py <voies.geojson> <out.js> [lat_min lon_min lat_max lon_max]

voies.geojson : export SNCF Réseau « fichier-de-formes-des-voies-du-reseau-ferre-national ».
Chaque tronçon de voie a un PK de début et de fin : le PK de chaque point est interpolé
le long du tracé (précision : quelques dizaines de mètres).
Seules les lignes qui passent dans le cadre (par défaut : Sud-Ouest) sont gardées, en entier.
"""
import json
import math
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
BOX = [float(x) for x in sys.argv[3:7]] if len(sys.argv) >= 7 else [42.3, -2.2, 45.3, 2.2]

with open(src, encoding="utf-8") as f:
    data = json.load(f)
feats = data.get("features", data if isinstance(data, list) else [])
print(f"PK : {len(feats)} tronçons dans l'export")
if feats:
    p0 = feats[0].get("properties", {})
    print("PK : champs =", sorted(p0.keys()))
    print("PK : exemple =", json.dumps({k: p0[k] for k in list(p0)[:14]}, ensure_ascii=False)[:600])


def find_key(props, patterns):
    for pat in patterns:
        for k in props:
            if re.fullmatch(pat, k, re.I):
                return k
    return None


def pk_m(v):
    """'243+338' / '243.338' / 243.338 / '-0+414' -> mètres."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) * 1000 if abs(v) < 5000 else float(v)
    s = str(v).strip().replace(",", ".")
    m = re.fullmatch(r"(-?)(\d+)\+(\d{1,3})", s)
    if m:
        val = int(m.group(2)) * 1000 + int(m.group(3).ljust(3, "0")[:3])
        return -val if m.group(1) else val
    try:
        return float(s) * 1000
    except ValueError:
        return None


def dist(a, b):
    lat = math.radians((a[1] + b[1]) / 2)
    dx = (b[0] - a[0]) * 111320 * math.cos(lat)
    dy = (b[1] - a[1]) * 110540
    return math.hypot(dx, dy)


def simplify(pts, tol=8.0):
    """Douglas-Peucker sur [lon, lat, pk] (tolérance en mètres)."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        a, b = pts[i], pts[j]
        best, bi = 0.0, -1
        for k in range(i + 1, j):
            p = pts[k]
            ab = dist(a, b)
            if ab == 0:
                d = dist(a, p)
            else:
                # distance point-segment approchée en mètres (projection locale)
                lat = math.radians(a[1])
                ax, ay = 0.0, 0.0
                bx, by = (b[0] - a[0]) * 111320 * math.cos(lat), (b[1] - a[1]) * 110540
                px, py = (p[0] - a[0]) * 111320 * math.cos(lat), (p[1] - a[1]) * 110540
                t = max(0, min(1, (px * bx + py * by) / (bx * bx + by * by)))
                d = math.hypot(px - t * bx, py - t * by)
            if d > best:
                best, bi = d, k
        if best > tol and bi > 0:
            keep[bi] = True
            stack += [(i, bi), (bi, j)]
    return [p for p, k in zip(pts, keep) if k]


props0 = feats[0].get("properties", {}) if feats else {}
K_LINE = find_key(props0, [r"code_?ligne", r"ligne", r"code_lig.*", r"lig.*code"])
K_PKD = find_key(props0, [r"pkd", r"pk_?d(e|é)but(_r)?", r"pk_?deb.*", r"pk_?d", r"pk_?origine", r"pk_?start"])
K_PKF = find_key(props0, [r"pkf", r"pk_?fin(_r)?", r"pk_?f", r"pk_?extr.*", r"pk_?end"])
K_VOIE = find_key(props0, [r"nom_?voie", r"lib_?voie", r"voie", r"code_?voie"])
K_TYPE = find_key(props0, [r"type_?voie"])
print(f"PK : ligne={K_LINE} pk début={K_PKD} pk fin={K_PKF} voie={K_VOIE}")
if not (K_LINE and K_PKD and K_PKF):
    sys.exit("PK : champs introuvables, pk.js non créé")

def inbox(lon, lat):
    return BOX[0] <= lat <= BOX[2] and BOX[1] <= lon <= BOX[3]

# Lignes qui passent dans le cadre
segs = []
lines_in = set()
for ft in feats:
    pr = ft.get("properties", {})
    g = ft.get("geometry")
    if not g and isinstance(pr.get("geo_shape"), dict):
        g = pr["geo_shape"].get("geometry", pr["geo_shape"])
    if not g:
        continue
    parts = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"] if g["type"] == "MultiLineString" else []
    # Seulement les voies principales (pas les voies de service / de garage), si le type est donné.
    if K_TYPE and pr.get(K_TYPE) and not str(pr.get(K_TYPE)).upper().startswith("VP"):
        continue
    line = str(pr.get(K_LINE) or "").strip()
    d, e = pk_m(pr.get(K_PKD)), pk_m(pr.get(K_PKF))
    if not line or d is None or e is None:
        continue
    pts = [p for part in parts for p in part]
    if len(pts) < 2:
        continue
    if any(inbox(p[0], p[1]) for p in pts[:: max(1, len(pts) // 20)] + [pts[-1]]):
        lines_in.add(line)
    segs.append((line, str(pr.get(K_VOIE) or ""), d, e, pts))

out = {}
n_pts = 0
for line, voie, d, e, pts in segs:
    if line not in lines_in:
        continue
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + dist(a, b))
    L = cum[-1] or 1.0
    # Le tracé peut être dans le sens des PK croissants ou décroissants : on suit l'ordre donné (d -> e).
    withpk = [[p[0], p[1], d + (e - d) * c / L] for p, c in zip(pts, cum)]
    s = simplify(withpk)
    flat = []
    for lon, lat, pk in s:
        flat += [round(lat * 1e5), round(lon * 1e5), round(pk)]
    out.setdefault(line, []).append({"v": voie, "p": flat})
    n_pts += len(s)

with open(dst, "w", encoding="utf-8") as f:
    f.write("// Tracé des voies avec PK (SNCF Réseau, fichier de formes des voies) : lat*1e5, lon*1e5, PK en m.\n")
    f.write("window.PK = " + json.dumps(out, separators=(",", ":")) + ";\n")
print(f"PK : {len(out)} lignes, {sum(len(v) for v in out.values())} tronçons, {n_pts} points -> {dst}")
if "650000" in out:
    pks = [x for s in out["650000"] for x in s["p"][2::3]]
    print(f"PK : ligne 650000 de {min(pks)/1000:.3f} à {max(pks)/1000:.3f} km")
