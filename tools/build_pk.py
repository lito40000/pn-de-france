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
BORNES = None
if "--bornes" in args:
    i = args.index("--bornes"); BORNES = args[i + 1]; del args[i:i + 2]
STATUT = None
if "--statut" in args:
    i = args.index("--statut"); STATUT = args[i + 1]; del args[i:i + 2]
    import os as _os
    if not _os.path.exists(STATUT) or _os.path.getsize(STATUT) < 100:
        STATUT = None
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
    # SNCF : « 000-047 » = 47 m AVANT le point zéro de la ligne (sinon toute la ligne était perdue, ex. 830000)
    m = re.fullmatch(r"(-?)(\d+)([+-])(\d{1,3})", s)
    if m:
        hm = int(m.group(4).ljust(3, "0")[:3])
        val = int(m.group(2)) * 1000 + (hm if m.group(3) == "+" else -hm)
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

# Portions de ligne en service (SNCF Réseau « lignes par statut ») : on ne garde que les portions exploitées.
in_service = None
listed = set()
if STATUT:
    try:
        import csv
        csv.field_size_limit(1 << 30)
        in_service = {}
        with open(STATUT, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f, delimiter=";"))
        if rows:
            print("PK : statuts, champs =", list(rows[0].keys())[:12])
        kl = next((k for k in rows[0] if re.fullmatch(r"code_?ligne", k, re.I)), None) if rows else None
        ks = next((k for k in rows[0] if re.search(r"statut", k, re.I)), None) if rows else None
        kd = next((k for k in rows[0] if re.fullmatch(r"pkd|pk_?d(e|é)but.*", k, re.I)), None) if rows else None
        kf = next((k for k in rows[0] if re.fullmatch(r"pkf|pk_?fin.*", k, re.I)), None) if rows else None
        vals = {}
        for r in rows:
            st = (r.get(ks) or "").strip()
            vals[st] = vals.get(st, 0) + 1
            listed.add((r.get(kl) or "").strip().zfill(6))
            if not re.search(r"exploit", st, re.I) or re.search(r"non ?exploit|plus exploit", st, re.I):
                continue
            d, e = pk_m(r.get(kd)), pk_m(r.get(kf))
            line = (r.get(kl) or "").strip().zfill(6)
            if d is None or e is None:          # PK illisible (ex. « D+841 ») : on garde toute la ligne
                d, e = -10 ** 9, 10 ** 9
            if True:
                in_service.setdefault(line, []).append((min(d, e) - 300, max(d, e) + 300))
        print("PK : statuts trouvés =", vals)
        print("PK : colonnes statut =", kl, ks, kd, kf)
        print(f"PK : {len(in_service)} lignes en service")
        if not listed or not kd or not kf:
            in_service = None
    except Exception as e:
        print("PK : statuts illisibles :", e)
        in_service = None


def service_runs(line, pts_pk):
    """Découpe un tronçon en morceaux en service (indices consécutifs)."""
    if in_service is None:
        return [(0, len(pts_pk))]
    if line not in listed:          # ligne absente du fichier des statuts : on la garde
        return [(0, len(pts_pk))]
    rng = in_service.get(line)
    if not rng:
        return []
    runs, start = [], None
    for i, pk in enumerate(pts_pk):
        ok = any(a <= pk <= b for a, b in rng)
        if ok and start is None:
            start = i
        if not ok and start is not None:
            runs.append((start, i)); start = None
    if start is not None:
        runs.append((start, len(pts_pk)))
    return [r for r in runs if r[1] - r[0] >= 2]


out = {}
n_pts = 0
n_cut = 0


def add_seg(out, line, voie, withpk, q=0.0):
    global n_pts
    sm = simplify(withpk)
    flat = []
    for lon, lat, pk in sm:
        flat += [round(lat * 1e5), round(lon * 1e5), round(pk)]
    out.setdefault(line, []).append({"v": voie, "p": flat, "q": q})
    n_pts += len(sm)
for line, voie, d, e, pts in segs:
    if line not in lines_in:
        continue
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + dist(a, b))
    L = cum[-1] or 1.0
    # Le tracé peut être dans le sens des PK croissants ou décroissants : on suit l'ordre donné (d -> e).
    withpk = [[p[0], p[1], d + (e - d) * c / L] for p, c in zip(pts, cum)]
    runs = service_runs(line, [w[2] for w in withpk])
    if len(runs) != 1 or runs[0] != (0, len(withpk)):
        n_cut += 1
    for r0, r1 in runs:
        # q : PK annoncés par la SNCF incohérents avec la longueur réelle du tronçon (ex. 200 km de PK pour 20 km de voie)
        q = abs(math.log(max(abs(e - d), 1.0) / L)) if L > 1000 else 0.0
        add_seg(out, line, voie, withpk[r0:r1], q)
print(f"PK : {n_cut} tronçons coupés ou retirés car hors service")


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


def seg_bbox(sg):
    a = sg["p"]
    las, los = a[0::3], a[1::3]
    return (min(las) / 1e5, min(los) / 1e5, max(las) / 1e5, max(los) / 1e5)


def project(sg, lat, lon, maxd):
    """PK calculé du point le plus proche sur CE tronçon (et sa distance), ou None au-delà de maxd m."""
    kx, ky = 111320 * math.cos(math.radians(lat)), 110540
    a, best = sg["p"], None
    for i in range(0, len(a) - 5, 3):
        ax, ay = (a[i + 1] / 1e5 - lon) * kx, (a[i] / 1e5 - lat) * ky
        bx, by = (a[i + 4] / 1e5 - lon) * kx, (a[i + 3] / 1e5 - lat) * ky
        if (min(abs(ax), abs(bx)) > maxd and ax * bx > 0) or (min(abs(ay), abs(by)) > maxd and ay * by > 0):
            continue
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / L2)) if L2 else 0.0
        dd = math.hypot(ax + t * dx, ay + t * dy)
        if dd <= maxd and (best is None or dd < best[0]):
            best = (dd, a[i + 2] + t * (a[i + 5] - a[i + 2]))
    return best


def consistency(out, label):
    """Contrôle : sur une même ligne, les voies 1 et 2 (côte à côte) doivent donner le même PK."""
    n = bad = 0
    worst = {}
    for line, segs in out.items():
        main = [sg for sg in segs if re.fullmatch(r"(v?1|v?2|unique|u|vu)", sg["v"], re.I)]
        for sg in main:
            others = [o for o in main if o is not sg and o["v"] != sg["v"]]
            if not others:
                continue
            a = sg["p"]
            for i in range(0, len(a), 15):
                lat, lon = a[i] / 1e5, a[i + 1] / 1e5
                best = None
                for o in others:
                    r = project(o, lat, lon, 12)
                    if r and (best is None or r[0] < best[0]):
                        best = r
                if best:
                    n += 1
                    d = abs(best[1] - a[i + 2])
                    if d > 50:
                        bad += 1
                        worst[line] = max(worst.get(line, 0), d)
    top = sorted(worst.items(), key=lambda x: -x[1])[:8]
    print(f"PK : contrôle {label} : {bad} écarts > 50 m entre voies 1 et 2 sur {n} points comparés ; pires lignes : " + ", ".join(f"{l} ({d:.0f} m)" for l, d in top))


def calibrate(out, anchors_path, csv_path=None):
    """
    Recalage sur les PN, TRONÇON PAR TRONÇON : chaque voie (V1, V2, voie unique…) est corrigée avec les PN
    qui la touchent, pour que les PK des deux voies d'une même ligne restent d'accord entre eux.
    (Un tronçon SNCF peut faire 200 km : le PK interpolé à la longueur y dérive de plusieurs centaines de mètres.)
    """
    per = load_anchors(out, anchors_path, csv_path)
    tot = 0
    for line, pns in per.items():
        for sg in out[line]:
            bb = seg_bbox(sg)
            pairs = []
            for lat, lon, true in pns:
                if lat < bb[0] - .001 or lat > bb[2] + .001 or lon < bb[1] - .0015 or lon > bb[3] + .0015:
                    continue
                r = project(sg, lat, lon, 60)
                if r:
                    pairs.append((r[1], true - r[1]))
            if not pairs:
                continue
            pairs.sort()
            # écarts aberrants (PN mal placé, autre voie) : on écarte ceux trop loin de la médiane de leurs voisins
            good = []
            for i, (c, df) in enumerate(pairs):
                nb = sorted(x[1] for x in pairs[max(0, i - 3):i + 4])
                if len(pairs) < 3 or abs(df - nb[len(nb) // 2]) <= 80:
                    good.append((c, df))
            if not good:
                continue
            cs = [g[0] for g in good]
            def corr(c, good=good, cs=cs):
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
            a = sg["p"]
            for i in range(2, len(a), 3):
                a[i] = round(a[i] + corr(a[i]))
            tot += len(good)
            if line in ("650000", "656000", "655000") and re.fullmatch(r"v?1|unique", sg["v"], re.I):
                print(f"PK : {line} voie {sg['v']} recalée sur {len(good)} PN (écart avant : médiane {sorted(abs(g[1]) for g in good)[len(good)//2]:.0f} m)")
    print(f"PK : recalage sur {tot} PN×voies au total")


consistency(out, "avant recalage")
import copy
RAW = copy.deepcopy(out) if BORNES else None
if ANCH or ANCH_CSV:
    try:
        calibrate(out, ANCH, ANCH_CSV)
    except Exception as e:
        import traceback; traceback.print_exc()
        print("PK : recalage impossible :", e)
consistency(out, "après recalage")


REF = re.compile(r"v?1|unique|u|vu", re.I)
MAIN = re.compile(r"v?1|v?2|unique|u|vu", re.I)


def harmonize(out):
    """
    Les voies d'une même ligne, côte à côte, doivent porter le même PK.
    1) un tronçon de la voie de référence (V1 / voie unique) dont les PK SNCF sont incohérents avec sa longueur
       reprend les PK de la voie voisine saine (V2) ;
    2) toutes les autres voies (V2…) reprennent ensuite les PK de la voie de référence là où elles la longent.
    """
    fixed = {}
    for line, segs in out.items():
        for sg in segs:
            sg["bb"] = seg_bbox(sg)
        main = [sg for sg in segs if MAIN.fullmatch(sg["v"])]
        if len(main) < 2:
            continue
        refs = [sg for sg in main if REF.fullmatch(sg["v"])]
        others = [sg for sg in main if not REF.fullmatch(sg["v"])]

        def copy_from(dst, srcs, maxd=15):
            if not srcs:
                return 0
            a, n, got = dst["p"], 0, {}
            for i in range(0, len(a), 3):
                lat, lon = a[i] / 1e5, a[i + 1] / 1e5
                best = None
                for o in srcs:
                    bb = o["bb"]
                    if lat < bb[0] - .0003 or lat > bb[2] + .0003 or lon < bb[1] - .0004 or lon > bb[3] + .0004:
                        continue
                    r = project(o, lat, lon, maxd)
                    if r and (best is None or r[0] < best[0]):
                        best = r
                if best:
                    got[i // 3] = best[1]
            if not got:
                return 0
            m = len(a) // 3
            idx = sorted(got)
            # pente réelle (PK par mètre) d'après les points repris, sinon le sens d'origine
            if len(idx) >= 2 and idx[-1] != idx[0]:
                sgn = 1 if got[idx[-1]] >= got[idx[0]] else -1
            else:
                sgn = 1 if a[-1] >= a[2] else -1
            along = [0.0]
            for j in range(1, m):
                along.append(along[-1] + dist((a[3 * j - 2] / 1e5, a[3 * j - 3] / 1e5), (a[3 * j + 1] / 1e5, a[3 * j] / 1e5)))
            new = [a[3 * j + 2] for j in range(m)]
            import bisect
            for j in range(m):
                if j in got:
                    new[j] = got[j]
                    continue
                k = bisect.bisect_left(idx, j)
                near = min((x for x in (idx[k - 1] if k else None, idx[k] if k < len(idx) else None) if x is not None), key=lambda x: abs(x - j))
                if dst["q"] >= 0.15:
                    new[j] = got[near] + sgn * (along[j] - along[near])      # PK SNCF faux : on suit la vraie longueur
                else:
                    new[j] = a[3 * j + 2] + (got[near] - a[3 * near + 2])    # simple décalage
            for j in range(m):
                if abs(new[j] - a[3 * j + 2]) > 5:
                    a[3 * j + 2] = round(new[j]); n += 1
            return n

        healthy = [o for o in others if o["q"] < 0.15]
        for sg in refs:
            if sg["q"] >= 0.15:
                k = copy_from(sg, healthy)
                if k:
                    fixed[line] = fixed.get(line, 0) + k
        for sg in others:
            k = copy_from(sg, refs)
            if k:
                fixed[line] = fixed.get(line, 0) + k
    top = sorted(fixed.items(), key=lambda x: -x[1])[:10]
    print(f"PK : voies harmonisées sur {len(fixed)} lignes ; plus de points repris : " + ", ".join(f"{l} ({n})" for l, n in top))
    bad = sorted({l for l, segs in out.items() for sg in segs if sg["q"] >= 0.15})
    print(f"PK : {len(bad)} lignes ont au moins un tronçon SNCF aux PK incohérents avec sa longueur : " + ", ".join(bad[:30]))


try:
    harmonize(out)
except Exception as e:
    import traceback; traceback.print_exc()
    print("PK : harmonisation impossible :", e)
for segs in out.values():
    for sg in segs:
        sg.pop("q", None); sg.pop("bb", None)
consistency(out, "après harmonisation des voies")


def verify(out, path, label="final"):
    """
    Contrôle indépendant : bornes kilométriques réelles relevées dans OpenStreetMap (railway=milestone, railway:position).
    Pour chaque borne près d'une voie, écart entre le PK de la borne et notre PK calculé au même endroit.
    """
    try:
        pts = []
        for ln in open(path, encoding="utf-8"):
            c = ln.rstrip("\n").split("\t")
            if len(c) < 3:
                continue
            pos = (c[3] if len(c) > 3 and c[3].strip() else c[2]).strip().replace(",", ".")
            m = re.fullmatch(r"(\d+(?:\.\d+)?)", pos)
            if not m:
                continue
            try:
                pts.append((float(c[0]), float(c[1]), float(m.group(1)) * 1000, "." in pos and len(pos.split(".")[1]) >= 3))
            except ValueError:
                pass
    except Exception as e:
        print("PK : bornes OSM illisibles :", e)
        return
    if not pts:
        print("PK : pas de bornes OSM pour le contrôle")
        return
        return
    idx = {}
    for line, segs in out.items():
        for sg in segs:
            bb = seg_bbox(sg)
            for gy in range(math.floor(bb[0] * 20), math.floor(bb[2] * 20) + 1):
                for gx in range(math.floor(bb[1] * 20), math.floor(bb[3] * 20) + 1):
                    idx.setdefault((gy, gx), []).append((line, sg))
    per, allv = {}, []
    for lat, lon, true, exact in pts:
        cands = {}
        gy, gx = math.floor(lat * 20), math.floor(lon * 20)
        near = {id(t[1]): t for dy in (-1, 0, 1) for dx in (-1, 0, 1) for t in idx.get((gy + dy, gx + dx), [])}
        for line, sg in near.values():
            r = project(sg, lat, lon, 25)
            if r and (line not in cands or r[0] < cands[line][0]):
                cands[line] = r
        if not cands:
            continue
        # plusieurs lignes au même endroit : la borne appartient à celle dont le PK est le plus proche
        line, r = min(cands.items(), key=lambda kv: abs(kv[1][1] - true))
        d = r[1] - true
        if abs(d) > 5000:
            continue          # borne d'une autre ligne ou mal renseignée
        per.setdefault(line, []).append(d)
        allv.append(abs(d))
    if not allv:
        print("PK : aucune borne OSM sur les voies")
        return

    def stats(v):
        a = sorted(abs(x) for x in v)
        return f"{len(a)} bornes, écart médian {a[len(a)//2]:.0f} m, {100*sum(x<=50 for x in a)/len(a):.0f} % à moins de 50 m, {100*sum(x<=100 for x in a)/len(a):.0f} % à moins de 100 m, pire {a[-1]:.0f} m"
    print(f"PK : CONTRÔLE [{label}] BORNES OSM France : {stats(allv)}")
    for l in ("650000", "656000", "655000", "652000", "006000", "284000", "990316", "722000", "570000", "590000", "830000"):
        if per.get(l):
            v = per[l]
            print(f"PK : CONTRÔLE [{label}] ligne {l} : {stats(v)} ; décalage moyen {sum(v)/len(v):+.0f} m")
    worst = sorted(((sorted(abs(x) for x in v)[len(v)//2], l, len(v)) for l, v in per.items() if len(v) >= 5), reverse=True)[:12]
    print(f"PK : CONTRÔLE [{label}] lignes les moins bonnes (médiane) : " + ", ".join(f"{l} {m:.0f} m/{n}" for m, l, n in worst))


if BORNES:
    try:
        verify(RAW, BORNES, "données SNCF brutes")
        verify(out, BORNES, "après recalage + harmonisation")
    except Exception as e:
        import traceback; traceback.print_exc()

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
    try:
        import os as _o, sys as _s
        _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
        from reseau import write_reseau
        write_reseau(out, _o.path.join(_o.path.dirname(TILES.rstrip("/")), "reseau.js"), 15.0)
    except Exception as e:
        import traceback; traceback.print_exc()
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
