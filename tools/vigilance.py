"""Vigilance météo (Météo-France, via le flux public MeteoAlarm) -> vigilance.json pour l'appli.

Usage : python3 tools/vigilance.py <sortie vigilance.json>
- lit le flux Atom France de MeteoAlarm (alertes de Météo-France par département, sans clé) ;
- garde, par département, les alertes en cours ou à venir (jaune, orange, rouge) ;
- ajoute la position des départements (centre + cadre) pour que l'appli montre ceux de la zone affichée ;
- vigilance orange ou rouge sur le secteur (SECTEUR) : une alerte part sur le canal des incidents
  (notification sur tous les téléphones), une seule fois par alerte.
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEED = "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-france"
GEO = "https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/departements-version-simplifiee.geojson"
SECTEUR = {"31", "40", "64", "65"}          # départements traversés par les lignes 650000 / 656000
RAW_KEY = "c+STyOMhQ7DUUmrg16Nt9CwA+w0NiE8MAIcsnHsYwyw="   # même canal que les incidents (incidents.js)
NS = {"a": "http://www.w3.org/2005/Atom", "cap": "urn:oasis:names:tc:emergency:cap:1.2"}
LEVEL = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
COUL = {1: "verte", 2: "jaune", 3: "orange", 4: "rouge"}
EVENTS = [  # (mots du flux, clé, nom affiché)
    (("wind",), "vent", "Vent violent"),
    (("thunder",), "orages", "Orages"),
    (("rain", "flood"), "pluie", "Pluie-inondation"),
    (("snow", "ice"), "neige", "Neige-verglas"),
    (("avalanch",), "avalanches", "Avalanches"),
    (("high-temp", "high temp", "heat"), "canicule", "Canicule"),
    (("low-temp", "low temp", "cold"), "froid", "Grand froid"),
    (("coastal", "wave", "submersion"), "vagues", "Vagues-submersion"),
    (("fog",), "brouillard", "Brouillard"),
    (("forest", "fire"), "feux", "Feux de forêt"),
]


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "PN-de-France (appli perso ; GitHub Actions)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def norm(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def event_of(txt):
    t = (txt or "").lower()
    for keys, k, name in EVENTS:
        if any(x in t for x in keys):
            return k, name
    return "autre", (txt or "Autre").strip()


def parse_time(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def geo_table():
    gj = json.loads(get(GEO))
    out = {}
    for f in gj["features"]:
        code, nom = f["properties"]["code"], f["properties"]["nom"]
        pts = []
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for ring in poly[:1]:
                pts += ring
        lons, lats = [p[0] for p in pts], [p[1] for p in pts]
        out[code] = {"n": nom, "c": [round(sum(lats) / len(lats), 3), round(sum(lons) / len(lons), 3)],
                     "b": [round(min(lats), 3), round(min(lons), 3), round(max(lats), 3), round(max(lons), 3)]}
    return out


def seal(obj):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    iv = os.urandom(12)
    ct = AESGCM(base64.b64decode(RAW_KEY)).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode(), None)
    return "pnfr1:" + base64.b64encode(iv).decode() + "." + base64.b64encode(ct).decode()


def topic():
    rb = base64.b64decode(RAW_KEY)
    return "pnfr_" + hashlib.sha256(rb + b"/canal").hexdigest()[:32]


def main(out_path):
    old = {}
    if os.path.exists(out_path):
        try:
            old = json.load(open(out_path, encoding="utf-8"))
        except Exception:
            old = {}
    geo = old.get("geo") or {}
    if len(geo) < 90:
        geo = geo_table()
        print("départements :", len(geo))
    byname = {norm(v["n"]): k for k, v in geo.items()}

    root = ET.fromstring(get(FEED))
    now = time.time()
    depts, unknown = {}, set()
    entries = root.findall("a:entry", NS)
    for e in entries:
        area = (e.findtext("cap:areaDesc", "", NS) or "").strip()
        sev = (e.findtext("cap:severity", "", NS) or "").strip().lower()
        lvl = LEVEL.get(sev, 0)
        status = (e.findtext("cap:status", "", NS) or "").lower()
        mtype = (e.findtext("cap:message_type", "", NS) or "").lower()
        if lvl < 2 or (status and status != "actual") or mtype == "cancel":
            continue
        exp = parse_time(e.findtext("cap:expires", "", NS) or "")
        if exp and exp < now:
            continue
        onset = parse_time(e.findtext("cap:onset", "", NS) or "") or parse_time(e.findtext("cap:effective", "", NS) or "")
        code = byname.get(norm(area))
        if not code:
            # « Pyrénées-Atlantiques littoral » etc. : on retire le suffixe littoral
            code = byname.get(norm(re.sub(r"(?i)\s*(littoral|coast).*$", "", area)))
        if not code:
            unknown.add(area)
            continue
        k, name = event_of(e.findtext("cap:event", "", NS) or e.findtext("a:title", "", NS))
        if k == "avalanches":
            continue      # pas utile pour la voie
        d = depts.setdefault(code, {"l": 0, "ev": {}})
        cur = d["ev"].get(k)
        if not cur or lvl > cur["l"]:
            d["ev"][k] = {"l": lvl, "t": name, "from": int(onset or 0), "to": int(exp or 0)}
        d["l"] = max(d["l"], lvl)
    for d in depts.values():
        d["ev"] = sorted(d["ev"].values(), key=lambda x: -x["l"])
    print(f"vigilance : {len(entries)} alertes dans le flux, {len(depts)} départements en vigilance jaune ou plus"
          + (f" ; noms non reconnus : {sorted(unknown)}" if unknown else ""))

    # alertes orange / rouge du secteur -> notification (une fois par département + phénomène + niveau + début)
    sent = set(old.get("sent", []))
    news = []
    for code in sorted(SECTEUR & set(depts)):
        for ev in depts[code]["ev"]:
            if ev["l"] < 3:
                continue
            key = f"{code}-{norm(ev['t'])}-{ev['l']}-{ev['from'] // 3600}"
            if key in sent:
                continue
            news.append((code, ev, key))
    for code, ev, key in news:
        g = geo.get(code, {})
        from zoneinfo import ZoneInfo
        fmt = lambda t: datetime.fromtimestamp(t, ZoneInfo("Europe/Paris")).strftime("%d/%m %Hh")
        msg = {"v": 1, "id": "meteo-" + key, "t": "meteo", "dev": "meteo",
               "title": f"{'🔴' if ev['l'] == 4 else '🟠'} Vigilance {COUL[ev['l']]} {ev['t']} — {g.get('n', code)}",
               "place": f"Vigilance {COUL[ev['l']]} {ev['t']} · {g.get('n', code)}",
               "c": f"Météo-France : vigilance {COUL[ev['l']]} {ev['t'].lower()}" + (f" du {fmt(ev['from'])}" if ev['from'] else "") + (f" au {fmt(ev['to'])}" if ev['to'] else "") + ".",
               "lat": g.get("c", [0, 0])[0], "lon": g.get("c", [0, 0])[1],
               "at": int(now * 1000), "u": int(now * 1000), "st": "open"}
        try:
            req = urllib.request.Request("https://ntfy.sh/" + topic(), data=seal(msg).encode(), method="POST",
                                         headers={"User-Agent": "PN-de-France"})
            urllib.request.urlopen(req, timeout=30).read()
            print("alerte envoyée :", msg["title"])
            sent.add(key)
        except Exception as ex:
            print("alerte non envoyée :", ex)

    same = old.get("depts") == json.loads(json.dumps(depts)) and set(old.get("sent", [])) == sent
    out = {"updated": old.get("updated", int(now)) if same else int(now), "src": "Météo-France (flux MeteoAlarm)", "depts": depts, "geo": geo,
           "sent": sorted(sent)[-200:]}
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1])
