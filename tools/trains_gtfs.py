"""Prochains trains voyageurs dans les gares du secteur — données ouvertes SNCF (transport.data.gouv.fr, licence ODbL),
sans jeton : horaires prévus (GTFS) + temps réel (GTFS-RT : retards, suppressions).

Lancé par GitHub Actions toutes les 10 minutes ; le résultat (trains.json) est déposé sur le canal ntfy.sh lu par l'appli.
Usage : python3 tools/trains_gtfs.py data/zone.tsv [sortie.json]
"""
import csv
import hashlib
import io
import json
import math
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

GTFS = "https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip"
RT = ["https://proxy.transport.data.gouv.fr/resource/sncf-gtfs-rt-trip-updates",
      "https://proxy.transport.data.gouv.fr/resource/sncf-all-gtfs-rt-trip-updates"]
TOPIC = "pnfr_trains_" + hashlib.sha256(b"pn-de-france/trains/v1").hexdigest()[:24]
PARIS = ZoneInfo("Europe/Paris")
HORIZON = 4 * 3600
BBOX = (42.85, -1.65, 44.05, 1.55)   # Sud-Ouest : Bayonne – Dax – Pau – Tarbes – Toulouse


def get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "PN-de-France (GitHub Actions)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def dist(a, b, c, d):
    return math.hypot((d - b) * 111320 * math.cos(math.radians(a)), (c - a) * 110540)


def gares(zone_path):
    out = []
    for ln in open(zone_path, encoding="utf-8"):
        c = ln.rstrip("\n").split("|")
        if len(c) >= 4 and c[0].upper().startswith("GARE"):
            n = c[0].title().replace("D'", "d'").replace("De ", "de ")
            out.append({"n": n, "pk": c[1].replace("PK", "").strip(), "lat": float(c[2]), "lon": float(c[3])})
    return out


def rows(z, name):
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def secs(t):
    h, m, s = (int(x) for x in t.split(":"))
    return h * 3600 + m * 60 + s


def main(zone_path, out_path=None):
    now = time.time()
    G = gares(zone_path)
    z = zipfile.ZipFile(io.BytesIO(get(GTFS)))
    names = set(z.namelist())

    stops = {}
    for s in rows(z, "stops.txt"):
        try:
            stops[s["stop_id"]] = (float(s["stop_lat"]), float(s["stop_lon"]), s.get("stop_name", ""), s.get("parent_station", ""), s.get("location_type", ""))
        except (ValueError, KeyError):
            pass

    # toutes les gares desservies par les trains qui passent dans les gares de la carte (lignes 650000 / 656000…)
    seed = {sid for sid, (la, lo, *_r) in stops.items() if any(dist(g["lat"], g["lon"], la, lo) < 400 for g in G)}
    seed_trips = {st["trip_id"] for st in rows(z, "stop_times.txt") if st["stop_id"] in seed}
    served = {st["stop_id"] for st in rows(z, "stop_times.txt") if st["trip_id"] in seed_trips}
    for sid in served:
        la, lo, name, parent, _lt = stops.get(sid, (0, 0, "", "", ""))
        if parent and parent in stops:
            la, lo, name = stops[parent][:3]
        if not (BBOX[0] <= la <= BBOX[2] and BBOX[1] <= lo <= BBOX[3]):
            continue
        if any(dist(g["lat"], g["lon"], la, lo) < 600 for g in G):
            continue
        G.append({"n": "Gare de " + name.replace("Gare de ", ""), "pk": "", "lat": round(la, 6), "lon": round(lo, 6), "add": 1})
    print("gares :", len(G), "dont", sum(1 for g in G if g.get("add")), "ajoutées depuis les horaires")

    # arrêts proches de chaque gare (400 m)
    stop_gare = {}
    for sid, (la, lo, *_r) in stops.items():
        best = None
        for i, g in enumerate(G):
            d = dist(g["lat"], g["lon"], la, lo)
            if d < 400 and (best is None or d < best[0]):
                best = (d, i)
        if best:
            stop_gare[sid] = best[1]
    print("arrêts reconnus :", {G[i]["n"]: sum(1 for v in stop_gare.values() if v == i) for i in range(len(G))})

    # services actifs aujourd'hui et demain (dates locales)
    today = datetime.fromtimestamp(now, PARIS).date()
    days = [today, today + timedelta(days=1)]
    active = {d: set() for d in days}
    if "calendar.txt" in names:
        wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        for c in rows(z, "calendar.txt"):
            s, e = datetime.strptime(c["start_date"], "%Y%m%d").date(), datetime.strptime(c["end_date"], "%Y%m%d").date()
            for d in days:
                if s <= d <= e and c.get(wd[d.weekday()]) == "1":
                    active[d].add(c["service_id"])
    if "calendar_dates.txt" in names:
        for c in rows(z, "calendar_dates.txt"):
            d = datetime.strptime(c["date"], "%Y%m%d").date()
            if d in active:
                (active[d].add if c["exception_type"] == "1" else active[d].discard)(c["service_id"])

    routes = {r["route_id"]: r for r in rows(z, "routes.txt")}
    trips = {t["trip_id"]: t for t in rows(z, "trips.txt")}

    # départs prévus dans les 4 prochaines heures
    deps = []          # (gare, trip_id, stop_id, seq, horaire prévu)
    last_stop = {}     # trip -> (seq, stop_id) pour la destination
    for st in rows(z, "stop_times.txt"):
        tid = st["trip_id"]
        seq = int(st.get("stop_sequence") or 0)
        if tid not in last_stop or seq > last_stop[tid][0]:
            last_stop[tid] = (seq, st["stop_id"])
        g = stop_gare.get(st["stop_id"])
        if g is None or not st.get("departure_time"):
            continue
        t = trips.get(tid)
        if not t:
            continue
        for d in days:
            if t["service_id"] not in active[d]:
                continue
            base = datetime(d.year, d.month, d.day, tzinfo=PARIS).timestamp() + secs(st["departure_time"])
            if now - 600 <= base <= now + HORIZON:
                deps.append([g, tid, st["stop_id"], seq, base])
    stop_names = {sid: v[2] for sid, v in stops.items()}
    print("départs prévus trouvés :", len(deps))

    # temps réel
    rt = {}
    try:
        from google.transit import gtfs_realtime_pb2
        for url in RT:
            try:
                feed = gtfs_realtime_pb2.FeedMessage()
                feed.ParseFromString(get(url, 60))
                n = 0
                for e in feed.entity:
                    if e.HasField("trip_update"):
                        tu = e.trip_update
                        rt.setdefault(tu.trip.trip_id, tu)
                        n += 1
                print(f"temps réel {url.rsplit('/', 1)[-1]} : {n} trains")
                if n:
                    break
            except Exception as ex:
                print("temps réel indisponible :", url, ex)
    except ImportError:
        print("module gtfs-realtime absent : horaires prévus seulement")

    CANCELED = 3   # TripDescriptor.ScheduleRelationship.CANCELED
    SKIPPED = 1    # StopTimeUpdate.ScheduleRelationship.SKIPPED
    for gi in range(len(G)):
        G[gi]["deps"] = []
    matched = 0
    for g, tid, sid, seq, base in deps:
        t, r = trips[tid], routes.get(trips[tid]["route_id"], {})
        delay, x = 0, ""
        tu = rt.get(tid)
        if tu is not None:
            matched += 1
            if tu.trip.schedule_relationship == CANCELED:
                x = "supprimé"
            else:
                for u in tu.stop_time_update:
                    if (u.stop_id and u.stop_id == sid) or (u.stop_sequence and u.stop_sequence == seq):
                        if u.schedule_relationship == SKIPPED:
                            x = "supprimé"
                        elif u.HasField("departure") and (u.departure.delay or u.departure.time):
                            delay = u.departure.delay if u.departure.delay else int(u.departure.time - base)
                        elif u.HasField("arrival") and (u.arrival.delay or u.arrival.time):
                            delay = u.arrival.delay if u.arrival.delay else int(u.arrival.time - base)
                        break
                else:
                    # pas de mise à jour pour cet arrêt : on garde le dernier retard connu avant lui
                    prev = [u for u in tu.stop_time_update if u.stop_sequence and u.stop_sequence < seq and u.HasField("departure")]
                    if prev:
                        delay = prev[-1].departure.delay
        real = base + delay
        dest = t.get("trip_headsign") or stop_names.get(last_stop.get(tid, (0, ""))[1], "")
        if dest and dest == stop_names.get(sid):
            continue          # terminus dans cette gare : pas un départ
        fmt = lambda ts: datetime.fromtimestamp(ts, PARIS).strftime("%H:%M")
        G[g]["deps"].append({"h": fmt(real), "b": fmt(base), "d": round(delay / 60), "t": int(real),
                             "dir": dest.replace("Gare de ", ""), "num": t.get("trip_short_name") or "",
                             "mode": r.get("route_short_name") or r.get("route_long_name", "")[:20], "x": x, "msg": ""})
    for g in G:
        seen = set()
        uniq = []
        for d in sorted(g["deps"], key=lambda d: d["t"]):
            k = (d["b"], d["num"], d["dir"])
            if k not in seen:
                seen.add(k)
                uniq.append(d)
        g["deps"] = uniq[:15]
        print(f"{g['n']} : {len(g['deps'])} départs")
    print(f"temps réel rapproché pour {matched} départs sur {len(deps)}")

    res = {"updated": int(now), "src": "SNCF Voyageurs — données ouvertes (ODbL)", "gares": G}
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
