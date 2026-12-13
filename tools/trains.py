"""Prochains trains (voyageurs) dans les gares du secteur, via l'API SNCF (horaires + temps réel).

Lancé par GitHub Actions toutes les 10 minutes avec le jeton SNCF_TOKEN (secret GitHub : il ne sort jamais du serveur).
Le résultat (trains.json, horaires publics) est déposé sur un canal ntfy.sh que l'appli lit ; aucun jeton sur les téléphones.

Usage : SNCF_TOKEN=... python3 tools/trains.py data/zone.tsv [sortie.json]
"""
import base64
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API = "https://api.sncf.com/v1/coverage/sncf/"
TOPIC = "pnfr_trains_" + hashlib.sha256(b"pn-de-france/trains/v1").hexdigest()[:24]
PARIS = ZoneInfo("Europe/Paris")
NB = {"n": 0}


def api(path):
    tok = os.environ.get("SNCF_TOKEN", "").strip()
    req = urllib.request.Request(API + path, headers={
        "Authorization": "Basic " + base64.b64encode((tok + ":").encode()).decode(),
        "User-Agent": "PN-de-France (GitHub Actions)"})
    NB["n"] += 1
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def hhmm(s):
    """Navitia : 20261213T143000 (heure locale) -> 14:30 ; et minutes depuis minuit pour les écarts."""
    if not s or len(s) < 13:
        return "", None
    dt = datetime.strptime(s[:15], "%Y%m%dT%H%M%S").replace(tzinfo=PARIS)
    return dt.strftime("%H:%M"), dt.timestamp()


def gares(zone_path):
    out = []
    for ln in open(zone_path, encoding="utf-8"):
        c = ln.rstrip("\n").split("|")
        if len(c) >= 4 and c[0].upper().startswith("GARE"):
            pk = c[1].replace("PK", "").strip()
            out.append({"n": c[0].title().replace("D'", "d'").replace("De ", "de "), "pk": pk, "lat": float(c[2]), "lon": float(c[3])})
    return out


def stop_area(g):
    q = urllib.parse.urlencode({"type[]": "stop_area", "distance": 800, "count": 3})
    r = api(f"coords/{g['lon']};{g['lat']}/places_nearby?{q}")
    for p in r.get("places_nearby", []):
        if p.get("embedded_type") == "stop_area":
            return p["id"], p.get("name", "")
    return None, None


def departures(sa):
    q = urllib.parse.urlencode({"count": 12, "data_freshness": "realtime", "duration": 4 * 3600, "depth": 1})
    r = api(f"stop_areas/{urllib.parse.quote(sa)}/departures?{q}")
    dis = {d.get("id"): d for d in r.get("disruptions", [])}
    out = []
    for d in r.get("departures", []):
        di, sdt = d.get("display_informations", {}), d.get("stop_date_time", {})
        h, t = hhmm(sdt.get("departure_date_time"))
        bh, bt = hhmm(sdt.get("base_departure_date_time") or sdt.get("departure_date_time"))
        delay = round((t - bt) / 60) if t and bt else 0
        x, msg = "", ""
        for ln in di.get("links", []) + d.get("links", []):
            if ln.get("type") != "disruption":
                continue
            ds = dis.get(ln.get("id"))
            if not ds:
                continue
            eff = (ds.get("severity", {}) or {}).get("effect", "")
            if eff == "NO_SERVICE":
                x = "supprimé"
            elif eff and not x:
                x = {"SIGNIFICANT_DELAYS": "retard", "REDUCED_SERVICE": "parcours modifié", "DETOUR": "détourné",
                     "MODIFIED_SERVICE": "modifié", "ADDITIONAL_SERVICE": "ajouté"}.get(eff, "")
            for m in ds.get("messages", []):
                if m.get("text") and not msg:
                    msg = m["text"][:200]
        out.append({"h": h, "b": bh, "d": delay, "t": int(t or 0), "dir": di.get("direction", "").split(" (")[0],
                    "num": di.get("headsign") or di.get("trip_short_name") or "", "mode": di.get("commercial_mode", ""),
                    "x": x, "msg": msg})
    return out


def main(zone_path, out_path=None):
    if not os.environ.get("SNCF_TOKEN"):
        print("SNCF_TOKEN absent : rien à faire")
        return
    res = {"updated": int(time.time()), "gares": []}
    for g in gares(zone_path):
        try:
            sa, name = stop_area(g)
            g["sa"], g["deps"] = sa, (departures(sa) if sa else [])
        except Exception as e:
            g["err"] = str(e)[:120]
            g["deps"] = []
        res["gares"].append(g)
        print(f"{g['n']} : {name if g.get('sa') else '?'} · {len(g['deps'])} départs" + (f" · erreur {g['err']}" if g.get("err") else ""))
    print(f"API SNCF : {NB['n']} requêtes")
    body = json.dumps(res, ensure_ascii=False, separators=(",", ":")).encode()
    if out_path:
        open(out_path, "wb").write(body)
    req = urllib.request.Request("https://ntfy.sh/" + TOPIC + "?filename=trains.json&message=trains", data=body, method="POST",
                                 headers={"User-Agent": "PN-de-France"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=30).read())
        print("publié :", (r.get("attachment") or {}).get("url", "?"))
    except Exception as e:
        print("publication impossible :", e)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
