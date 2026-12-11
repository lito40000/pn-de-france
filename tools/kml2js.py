"""Build app/src/main/assets/www/pn.js from the map exports.

Usage: kml2js.py <france.kml> <zone.tsv> <out.js> [corrections.tsv] [sncf.csv]

- sncf.csv   : SNCF Réseau open data "liste-des-passages-a-niveau" (CSV export, ';').
               Adds the PN missing from the map, fixes estimated PKs and brings the
               commune, road and PN class for every PN it matches.

- france.kml : Google My Maps export "TOUS LES PN DE FRANCE" (national list)
- zone.tsv   : more precise points for one area (name|description|lat|lon),
               from the "PN" My Maps. Each PN in it replaces the national
               point with the same PN number within 5 km.
"""
import csv
import json
import math
import re
import sys
import xml.etree.ElementTree as ET

src, zone_path, dst = sys.argv[1], sys.argv[2], sys.argv[3]
corr_path = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] != "-" else None
sncf_path = sys.argv[5] if len(sys.argv) > 5 and sys.argv[5] != "-" else None
osm_path = sys.argv[6] if len(sys.argv) > 6 and sys.argv[6] != "-" else None
statut_path = sys.argv[7] if len(sys.argv) > 7 else None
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

# Corrections from the user's own copy of the national map (moved / added points)
if corr_path:
    with open(corr_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            name, lat, lon = line.split("|")
            hit = [o for o in orig if o["n"] == name]
            if hit:
                hit[0]["lat"], hit[0]["lon"] = float(lat), float(lon)
                hit[0]["fixed"] = True
                print("point déplacé :", name)
            else:
                orig.append({"n": name, "lat": float(lat), "lon": float(lon), "fixed": True})
                print("point ajouté :", name)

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

ORIG_RE = re.compile(r"^(\d+)(?:-(\w+))?\s+(\d+)\+(\d+)\s+PN")
for o in orig:
    m = ORIG_RE.match(o["n"])
    o["line"], o["voie"], o["pk"] = (m.group(1), m.group(2), int(m.group(3)) + int(m.group(4)) / 1000) if m else (None, None, None)


# ---- SNCF Réseau open data ----
sncf = []
if sncf_path:
    with open(sncf_path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if (r.get("mnemo") or "").strip() == "CLASSE 00":   # secondary id of a PN already listed
                continue
            try:
                lat, lon = float(r["y_wgs84"]), float(r["x_wgs84"])
            except (TypeError, ValueError):
                continue
            m = re.match(r"(\d+)\+(\d+)", (r.get("pk") or "").strip())
            if not m:
                continue
            code = r["code_ligne"].strip()
            sncf.append({"line": str(int(code)) if code.isdigit() else code, "lab": " ".join((r.get("libelle") or "").split()),
                         "pk": int(m.group(1)) + int(m.group(2)) / 1000, "pks": f"{int(m.group(1))}+{m.group(2)}",
                         "cls": (r.get("mnemo") or "").replace("CLASSE", "").strip(),
                         "obs": (r.get("obstacle") or "").strip(),
                         "com": re.sub(r"\s*\(\d+\)$", "", (r.get("saco_libelle_commune") or "").strip()),
                         "lat": lat, "lon": lon, "used": False})
    print(len(sncf), "PN dans les données SNCF")
by_line_num = {}
for x in sncf:
    k = pn_num(x["lab"])
    if k:
        by_line_num.setdefault((x["line"], k), []).append(x)


def sncf_match(line, num, pt, max_km=3.0):
    best, bd = None, 1e9
    if line:
        for x in by_line_num.get((line, num), []):
            d = km(pt, x)
            if d < bd:
                best, bd = x, d
        return best if bd < max_km else None
    for (l, k), xs in by_line_num.items():
        if k != num:
            continue
        for x in xs:
            d = km(pt, x)
            if d < bd:
                best, bd = x, d
    return best if bd < max_km else None


# Points added by hand without line/PK: take them from SNCF when the PN is known there
for o in orig:
    if o["line"] or not sncf:
        continue
    k = pn_num(o["n"])
    x = sncf_match(None, k, o, 2.0) if k else None
    if x:
        o["n"] = f"{x['line']} {x['pks']} PN {k}"
        o["line"], o["voie"], o["pk"] = x["line"], "", x["pk"]
        print("ligne/PK officiels :", o["n"])

# National points without line/PK in their name (added by hand): take the line from the
# nearest national points and estimate the PK between the two closest ones on that line.
for o in orig:
    if o["line"]:
        continue
    k = pn_num(o["n"])
    cands = sorted((km(o, x), x) for x in orig if x["line"] and km(o, x) < 6)
    if not cands:
        continue
    line, voie = cands[0][1]["line"], cands[0][1]["voie"]
    same = [(d, x) for d, x in cands if x["line"] == line][:2]
    if len(same) == 2:
        (d1, a), (d2, b) = same
        pk = a["pk"] + (b["pk"] - a["pk"]) * d1 / (d1 + d2) if d1 + d2 > 0 else a["pk"]
    else:
        pk = same[0][1]["pk"]
    km_i, m_i = int(pk), int(round((pk - int(pk)) * 1000))
    new = f"{line}-{voie} {km_i}+{m_i:03d} PN {k or o['n']} (PK estimé)"
    print("ligne/PK déduits :", o["n"], "->", new)
    o["n"], o["line"], o["voie"], o["pk"] = new, line, voie, pk

def zone_pk(z):
    m = re.search(r"PK\s*(\d+)(?:[.,](\d+))?", z["d"] + " " + z["n"], re.I)
    if not m:
        return None
    return int(m.group(1)) + (int(m.group(2).ljust(3, "0")[:3]) / 1000 if m.group(2) else 0)


# Railway line (e.g. 650000) and track for each precise point, taken from the national
# list: the nearby national point whose kilometre post (PK) is closest; without a PK,
# the nearest national point within 1.5 km.
for z in zone:
    pk = zone_pk(z)
    best, score = None, 1e9
    near, nd = None, 1e9
    for o in orig:
        if not o["line"]:
            continue
        d = km(z, o)
        if d < nd:
            near, nd = o, d
        if pk is not None and d < 15 and abs(o["pk"] - pk) < 2.5:
            s = d + 0.5 * abs(o["pk"] - pk)
            if s < score:
                best, score = o, s
    if best is None and nd < 3:
        best = near
    z["line"], z["voie"] = (best["line"], best["voie"]) if best else ("", "")

# Smooth with neighbouring PN numbers on the same stretch (PN numbers follow the line).
fixed = []
for z in zone:
    k = pn_num(z["n"])
    if not k:
        fixed.append(z["line"])
        continue
    votes = {}
    for y in zone:
        ky = pn_num(y["n"])
        if y is z or not ky or not y["line"] or abs(int(ky) - int(k)) > 5 or km(z, y) > 6:
            continue
        votes[y["line"]] = votes.get(y["line"], 0) + 1
    top = max(votes.items(), key=lambda kv: kv[1]) if votes else None
    fixed.append(top[0] if top and top[1] >= 2 and top[1] > votes.get(z["line"], 0) else z["line"])
for z, line in zip(zone, fixed):
    if line != z["line"]:
        print("ligne corrigée :", z["n"], z["line"], "->", line)
        z["line"] = line
        z["voie"] = z["voie"] or "1"

kept = [o for i, o in enumerate(orig) if i not in removed]

# Enrich with SNCF info and add the PN missing from the map
def enrich(pt, line, num):
    x = sncf_match(line, num, pt) if (num and sncf) else None
    if x:
        x["used"] = True
        pt["cls"], pt["obs"], pt["com"] = x["cls"], x["obs"], x["com"]
    return x

for o in kept:
    m = ORIG_RE.match(o["n"])
    enrich(o, o["line"], pn_num(o["n"]))
for z in zone:
    x = enrich(z, z["line"] or None, pn_num(z["n"]))
    if x and not re.search(r"PK\s*\d", z["d"]):   # precise point without PK: take the official one
        z["d"] = ("PK " + x["pks"].replace("+", ".") + (" " + z["d"] if z["d"] else "")).strip()
        print("PK officiel ajouté :", z["n"], z["d"])
# a precise point near an SNCF PN counts as that PN; so does a map point within 50 m
grid = {}
for o in kept:
    grid.setdefault((round(o["lat"], 2), round(o["lon"], 2)), []).append(o)
added = skipped_near = close = 0
for x in sncf:
    if x["used"]:
        continue
    cell = (round(x["lat"], 2), round(x["lon"], 2))
    near = [o for dl in (-0.01, 0, 0.01) for dn in (-0.01, 0, 0.01)
            for o in grid.get((round(cell[0] + dl, 2), round(cell[1] + dn, 2)), [])]
    dmin = min([km(x, o) for o in near] + [km(x, z) for z in zone if abs(z["lat"] - x["lat"]) < 0.02] + [99])
    if dmin < 0.15:
        skipped_near += 1
        continue
    if dmin < 1:
        close += 1
    k = pn_num(x["lab"]) or x["lab"]
    kept.append({"n": f"{x['line']} {x['pks']} PN {k}", "lat": x["lat"], "lon": x["lon"], "line": x["line"],
                 "cls": x["cls"], "obs": x["obs"], "com": x["com"], "src": 1})
    added += 1
from collections import Counter
print("classes des PN ajoutés :", Counter(o["cls"] for o in kept if o.get("src")).most_common())
print("classes des PN de la carte :", Counter(o.get("cls", "?") for o in kept if not o.get("src")).most_common(8))
print(added, "PN ajoutés depuis les données SNCF", f"({close} à moins d'1 km d'un point existant ;",
      skipped_near, "ignorés car déjà présents à moins de 150 m)")
# Snap the PN added from SNCF data onto the real road/rail intersection mapped in
# OpenStreetMap (railway=level_crossing / crossing): SNCF positions can be off by
# a few hundred metres. Only when one OSM crossing is clearly the closest.
if osm_path:
    osm = []
    with open(osm_path, encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 2:
                try:
                    osm.append({"lat": float(parts[0]), "lon": float(parts[1])})
                except ValueError:
                    pass
    # one node per track in OSM: merge nodes closer than 30 m into a single crossing
    merged, mg = [], {}
    for c in osm:
        cell = (round(c["lat"], 3), round(c["lon"], 3))
        near = [m for dl in (-0.001, 0, 0.001) for dn in (-0.001, 0, 0.001)
                for m in mg.get((round(cell[0] + dl, 3), round(cell[1] + dn, 3)), []) if km(c, m) < 0.03]
        if near:
            m = near[0]
            m["n"] += 1
            m["lat"] += (c["lat"] - m["lat"]) / m["n"]
            m["lon"] += (c["lon"] - m["lon"]) / m["n"]
        else:
            m = {"lat": c["lat"], "lon": c["lon"], "n": 1}
            merged.append(m)
            mg.setdefault(cell, []).append(m)
    print(len(osm), "noeuds OpenStreetMap ->", len(merged), "croisements")
    osm = merged
    og = {}
    for c in osm:
        og.setdefault((round(c["lat"], 2), round(c["lon"], 2)), []).append(c)
    taken = set()
    # crossings next to a precise point (2nd map) or a point you placed yourself are reserved
    for o in list(zone) + [k for k in kept if k.get("fixed")]:
        cell = (round(o["lat"], 2), round(o["lon"], 2))
        for dl in (-0.01, 0, 0.01):
            for dn in (-0.01, 0, 0.01):
                for c in og.get((round(cell[0] + dl, 2), round(cell[1] + dn, 2)), []):
                    if km(o, c) < 0.12:
                        taken.add(id(c))
    snapped = far = snapped_map = 0
    plans = []
    for o in kept:
        if o.get("fixed") or not o.get("line"):
            continue
        cell = (round(o["lat"], 2), round(o["lon"], 2))
        cands = sorted((km(o, c), id(c), c) for dl in (-0.01, 0, 0.01) for dn in (-0.01, 0, 0.01)
                       for c in og.get((round(cell[0] + dl, 2), round(cell[1] + dn, 2)), []) if id(c) not in taken)
        if not cands:
            continue
        plans.append((cands[0][0], o, cands))
    # closest pairs first, so a crossing goes to the PN that really sits on it
    for d1, o, cands in sorted(plans, key=lambda t: t[0]):
        free = [(d, c) for d, _, c in cands if id(c) not in taken]
        if not free:
            continue
        d1, c1 = free[0]
        d2 = free[1][0] if len(free) > 1 else 99
        if d1 < 0.02:
            taken.add(id(c1))
            continue
        if d1 < 0.6 and d2 > 1.6 * d1 + 0.05:
            if pn_num(o["n"]) == "230" and o["line"] == "650000":
                print("PN 230 650000 :", round(o["lat"], 5), round(o["lon"], 5), "->", round(c1["lat"], 6), round(c1["lon"], 6), f"({d1 * 1000:.0f} m)")
            o["lat"], o["lon"] = c1["lat"], c1["lon"]
            o["snap"] = 1
            taken.add(id(c1))
            snapped += 1
            if not o.get("src"):
                snapped_map += 1
        elif d1 >= 0.6:
            far += 1
    print(snapped, "PN recalés sur le croisement OSM (dont", snapped_map, "de ta carte) ;", far, "sans croisement OSM à moins de 600 m")

# Lignes qui n'existent plus aujourd'hui (fichier SNCF « lignes par statut ») : on retire leurs PN.
# Seules les portions « Exploitée » sont gardées ; une ligne absente du fichier est gardée par prudence.
def closed_filter(kept, path):
    import csv, os
    if not path or not os.path.exists(path) or os.path.getsize(path) < 100:
        print("Statuts des lignes : indisponibles, aucun PN retiré")
        return kept
    csv.field_size_limit(1 << 30)
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig"), delimiter=";"))
    if not rows or not {"code_ligne", "statut", "pkd", "pkf"} <= set(rows[0]):
        print("Statuts des lignes : colonnes inattendues", list(rows[0])[:8] if rows else [])
        return kept
    def pkm(v):
        m = re.match(r"\s*(\d+)([+-])(\d+)", v or "")   # « 000-047 » = 47 m avant le zéro
        return int(m.group(1)) * 1000 + (int(m.group(3)) if m.group(2) == "+" else -int(m.group(3))) if m else None
    listed, ok = set(), {}
    for r in rows:
        line = (r["code_ligne"] or "").strip().zfill(6)
        listed.add(line)
        st = (r["statut"] or "").strip()
        if re.search(r"exploit", st, re.I) and not re.search(r"non ?exploit", st, re.I):
            d, e = pkm(r["pkd"]), pkm(r["pkf"])
            if d is None or e is None:          # PK illisible (ex. « D+841 ») : on garde toute la ligne
                d, e = -10 ** 9, 10 ** 9
            if True:
                ok.setdefault(line, []).append((min(d, e) - 300, max(d, e) + 300))
    out, gone = [], {}
    for o in kept:
        line = (o.get("line") or "").zfill(6)
        pk = o.get("pk")
        if not o.get("fixed") and o.get("line") and pk is not None and line in listed and not any(a <= pk * 1000 <= b for a, b in ok.get(line, [])):
            gone[line] = gone.get(line, 0) + 1
            continue
        out.append(o)
    print(f"Lignes fermées : {sum(gone.values())} PN retirés sur {len(gone)} lignes ; ex. 652000 :", gone.get("652000", 0))
    return out


kept = closed_filter(kept, statut_path)

communes = sorted({o.get("com", "") for o in kept + zone} - {""})
cidx = {c: i + 1 for i, c in enumerate(communes)}
data = {
    "v": 2,
    "pn": {
        "n": [o["n"] for o in kept],
        "la": [round(o["lat"] * 1e5) for o in kept],
        "lo": [round(o["lon"] * 1e5) for o in kept],
        "k": [o.get("cls", "") for o in kept],
        "o": [o.get("obs", "") for o in kept],
        "c": [cidx.get(o.get("com", ""), 0) for o in kept],
        "s": [(2 if o.get("snap") else 1) if o.get("src") else (3 if o.get("snap") else 0) for o in kept],
    },
    "com": [""] + communes,
    "z": [[z["n"], z["d"], round(z["lat"] * 1e5), round(z["lon"] * 1e5), z["line"], z["voie"],
           z.get("cls", ""), z.get("obs", ""), cidx.get(z.get("com", ""), 0)] for z in zone],
}
with open(dst, "w", encoding="utf-8") as f:
    f.write("window.PN_DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";")
print("lignes trouvées pour la zone :", sum(1 for z in zone if z["line"]), "/", len(zone))
print(f"{len(orig)} points nationaux, {len(removed)} remplacés par la zone précise, "
      f"{len(zone)} points de zone -> {len(kept) + len(zone)} points dans {dst}")
