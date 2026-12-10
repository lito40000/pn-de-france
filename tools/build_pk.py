"""Build app/src/main/assets/www/pk.js : tracé des voies avec leur PK (points kilométriques), pour :
- afficher le PK du point touché sur la voie,
- dessiner les bornes kilométriques,
- chercher un endroit par « ligne + PK ».

Usage : build_pk.py <voies.geojson> <out.js> [--anchors pn.js] [lat_min lon_min lat_max lon_max]

--anchors pn.js : recale les PK sur ceux des passages à niveau (PK connus au mètre) : l'écart entre le PK
calculé et le vrai PK des PN est corrigé le long de chaque ligne (interpolé entre PN).

voies.geojson : export SNCF Réseau « fichier-de-formes-des-voies-du-reseau-ferre-national ».
Chaque tronçon de voie a un PK de début et de fin : le PK de chaque point est interpolé
le long du tracé (précision : quelques dizaines de mètres).
Seules les lignes qui passent dans le cadre (par défaut : Sud-Ouest) sont gardées, en entier.
"""
import json
import math
import re
import sys

args = sys.argv[1:]
ANCH = None
ANCH_CSV = None
if "--anchors" in args:
    i = args.index("--anchors"); ANCH = args[i + 1]; del args[i:i + 2]
if "--anchors-csv" in args:
    i = args.index("--anchors-csv"); ANCH_CSV = args[i + 1]; del args[i:i + 2]
OSM = None
TILES = None
if "--tiles" in args:
    i = args.index("--tiles"); TILES = args[i + 1]; del args[i:i + 2]
if "--osm" in args:
    i = args.index("--osm"); OSM = args[i + 1]; del args[i:i + 2]
src, dst = args[0], args[1]
BOX = [float(x) for x in args[2:6]] if len(args) >= 6 else [42.3, -2.2, 45.3, 2.2]
SW_BOX = list(BOX)
if TILES:
    BOX = [-90, -180, 90, 180]   # France entière, découpée en carreaux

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


def load_anchors(out, anchors_path, csv_path):
    """PN dont on connaît le PK exact : ta carte (pn.js) + la liste SNCF Réseau des PN (CSV)."""
    per = {}
    if anchors_path:
        txt = open(anchors_path, encoding="utf-8").read()
        d = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])["pn"]
        for name, la, lo in zip(d["n"], d["la"], d["lo"]):
            m = re.match(r"^(\d+)(?:-\w+)?\s+(\d+)\+(\d+)\s+PN", name)
            if not m:
                continue
            line = m.group(1).zfill(6)
            if line in out:
                per.setdefault(line, []).append((la / 1e5, lo / 1e5, int(m.group(2)) * 1000 + int(m.group(3))))
    # Les coordonnées de la liste SNCF sont calculées depuis le PK (même décalage que le tracé) :
    # elles ne servent de repère qu'une fois recalées sur le vrai croisement route/voie d'OpenStreetMap.
    osm = {}
    if OSM:
        try:
            for ln in open(OSM, encoding="utf-8"):
                pr = ln.strip().split("\t")
                try:
                    la, lo = float(pr[0]), float(pr[1])
                except (ValueError, IndexError):
                    continue
                osm.setdefault((round(la, 2), round(lo, 2)), []).append((la, lo))
        except Exception as e:
            print("PK : croisements OSM illisibles :", e)
    def snap(lat, lon):
        c = []
        for dy in (-0.01, 0, 0.01):
            for dx in (-0.01, 0, 0.01):
                for q in osm.get((round(lat + dy, 2), round(lon + dx, 2)), []):
                    c.append((dist((lon, lat), (q[1], q[0])), q))
        c.sort(key=lambda x: x[0])
        if not c or c[0][0] > 300:
            return None
        first = c[0][1]
        # sur une double voie, OSM a un point par voie au même passage : on les regroupe (< 30 m)
        others = [x for x in c[1:] if dist((x[1][1], x[1][0]), (first[1], first[0])) > 30]
        if others and others[0][0] < max(2 * c[0][0], 120):
            return None          # deux passages possibles : on ne devine pas
        return first
    n_csv = 0
    if csv_path and osm:
        import csv
        try:
            with open(csv_path, encoding="utf-8-sig") as f:
                for r in csv.DictReader(f, delimiter=";"):
                    line = (r.get("code_ligne") or "").strip().zfill(6)
                    if line not in out:
                        continue
                    pk = pk_m(r.get("pk"))
                    try:
                        lat, lon = float(r.get("y_wgs84") or ""), float(r.get("x_wgs84") or "")
                    except ValueError:
                        continue
                    q = snap(lat, lon) if pk is not None else None
                    if q:
                        per.setdefault(line, []).append((q[0], q[1], pk)); n_csv += 1
        except Exception as e:
            print("PK : liste SNCF des PN illisible :", e)
    print(f"PK : {n_csv} PN de la liste SNCF recalés sur OpenStreetMap et utilisés comme repères")
    return per


def calibrate(out, anchors_path, csv_path=None):
    """Recalage sur les PN : correction (vrai PK - PK calculé) interpolée le long de chaque ligne."""
    per = load_anchors(out, anchors_path, csv_path)
    tot = 0
    for line, pns in per.items():
        segs = out[line]
        pairs = []
        for lat, lon, true in pns:
            kx, ky = 111320 * math.cos(math.radians(lat)), 110540
            best = None
            for sg in segs:
                a = sg["p"]
                for i in range(0, len(a) - 5, 3):
                    ax, ay = (a[i + 1] / 1e5 - lon) * kx, (a[i] / 1e5 - lat) * ky
                    bx, by = (a[i + 4] / 1e5 - lon) * kx, (a[i + 3] / 1e5 - lat) * ky
                    if min(abs(ax), abs(bx)) > 2000 and ax * bx > 0:
                        continue
                    dx, dy = bx - ax, by - ay
                    L2 = dx * dx + dy * dy
                    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / L2)) if L2 else 0.0
                    dd = math.hypot(ax + t * dx, ay + t * dy)
                    if dd <= 60 and (best is None or dd < best[0]):
                        best = (dd, a[i + 2] + t * (a[i + 5] - a[i + 2]))
            if best:
                pairs.append((best[1], true - best[1]))
        if len(pairs) < 2:
            continue
        pairs.sort()
        # écarts aberrants (PN mal placé, autre voie) : on écarte ceux trop loin de la médiane de leurs voisins
        good = []
        for i, (c, df) in enumerate(pairs):
            nb = sorted(x[1] for x in pairs[max(0, i - 3):i + 4])
            if abs(df - nb[len(nb) // 2]) <= 80:
                good.append((c, df))
        if len(good) < 2:
            continue
        cs = [g[0] for g in good]
        def corr(c):
            if c <= cs[0]:
                return good[0][1]
            if c >= cs[-1]:
                return good[-1][1]
            lo_, hi = 0, len(cs) - 1
            while hi - lo_ > 1:
                mid = (lo_ + hi) // 2
                if cs[mid] <= c: lo_ = mid
                else: hi = mid
            t = (c - cs[lo_]) / ((cs[hi] - cs[lo_]) or 1)
            return good[lo_][1] + t * (good[hi][1] - good[lo_][1])
        for sg in segs:
            a = sg["p"]
            for i in range(2, len(a), 3):
                a[i] = round(a[i] + corr(a[i]))
        tot += len(good)
        if line in ("650000", "656000"):
            print(f"PK : {line} recalée sur {len(good)} PN (écart avant : médiane {sorted(abs(g[1]) for g in good)[len(good)//2]:.0f} m)")
    print(f"PK : recalage sur {tot} PN au total")


if ANCH or ANCH_CSV:
    try:
        calibrate(out, ANCH, ANCH_CSV)
    except Exception as e:
        print("PK : recalage impossible :", e)

# pk.js : le Sud-Ouest d'un bloc (anciennes versions de l'appli)
def in_sw(sg):
    a = sg["p"]
    return any(SW_BOX[0] <= a[i] / 1e5 <= SW_BOX[2] and SW_BOX[1] <= a[i + 1] / 1e5 <= SW_BOX[3] for i in range(0, len(a), 3))
sw_lines = {l for l, sgs in out.items() if any(in_sw(sg) for sg in sgs)} if TILES else set(out)
with open(dst, "w", encoding="utf-8") as f:
    f.write("// Tracé des voies avec PK (SNCF Réseau, fichier de formes des voies) : lat*1e5, lon*1e5, PK en m.\n")
    f.write("window.PK = " + json.dumps({l: out[l] for l in sw_lines}, separators=(",", ":")) + ";\n")

# Carreaux de 0,5° pour toute la France : l'appli ne charge que ceux de la zone affichée.
if TILES:
    import os
    os.makedirs(TILES, exist_ok=True)
    cells, index = {}, {}
    sid = 0
    for line, sgs in out.items():
        for sg in sgs:
            sid += 1
            a = sg["p"]
            keys = sorted({f"{math.floor(a[i] / 1e5 * 2)}_{math.floor(a[i + 1] / 1e5 * 2)}" for i in range(0, len(a), 3)})
            pks = a[2::3]
            for k in keys:
                cells.setdefault(k, {}).setdefault(line, []).append({"v": sg["v"], "p": a, "i": sid})
                ix = index.setdefault(line, {})
                lo_, hi_ = ix.get(k, (10 ** 9, -10 ** 9))
                ix[k] = (min(lo_, min(pks)), max(hi_, max(pks)))
    for k, data in cells.items():
        with open(os.path.join(TILES, k + ".js"), "w", encoding="utf-8") as f:
            f.write("window.PKT&&PKT(" + json.dumps(k) + "," + json.dumps(data, separators=(",", ":")) + ");\n")
    with open(os.path.join(TILES, "index.js"), "w", encoding="utf-8") as f:
        f.write("window.PK_INDEX=" + json.dumps({"cell": 0.5, "lines": {l: [[k, v[0], v[1]] for k, v in ix.items()] for l, ix in index.items()}}, separators=(",", ":")) + ";\n")
    tot = sum(os.path.getsize(os.path.join(TILES, f)) for f in os.listdir(TILES))
    print(f"PK : France entière : {len(out)} lignes, {len(cells)} carreaux, {tot / 1e6:.1f} Mo -> {TILES}")
print(f"PK : {len(out)} lignes, {sum(len(v) for v in out.values())} tronçons, {n_pts} points -> {dst}")
if "650000" in out:
    pks = [x for s in out["650000"] for x in s["p"][2::3]]
    print(f"PK : ligne 650000 de {min(pks)/1000:.3f} à {max(pks)/1000:.3f} km")
