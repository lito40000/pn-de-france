"""lignes.js : portions EXPLOITÉES de chaque ligne listée par SNCF Réseau (« lignes par statut »).
L'appli cache les PN d'une ligne listée dont le PK n'est dans aucune portion exploitée (ligne fermée,
neutralisée, déclassée...). Petit fichier : il arrive vite sur tous les téléphones par la mise à jour à distance.
Usage : python3 tools/lignes_statut.py statut.csv app/src/main/assets/www/lignes.js
"""
import csv
import json
import re
import sys


def pkm(v):
    """« 123+456 » -> 123456 ; « 000-047 » -> -47 (47 m avant le zéro de la ligne)."""
    m = re.match(r"\s*(\d+)([+-])(\d+)", v or "")
    return int(m.group(1)) * 1000 + (int(m.group(3)) if m.group(2) == "+" else -int(m.group(3))) if m else None


def main(src, dst):
    csv.field_size_limit(1 << 30)
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig"), delimiter=";"))
    if len(rows) < 500 or not {"code_ligne", "statut", "pkd", "pkf"} <= set(rows[0]):
        sys.exit("statuts inutilisables : lignes.js non écrit")
    out = {}
    for r in rows:
        line = (r["code_ligne"] or "").strip().zfill(6)
        rng = out.setdefault(line, [])
        st = (r["statut"] or "").strip()
        if re.search(r"exploit", st, re.I) and not re.search(r"non ?exploit", st, re.I):
            d, e = pkm(r["pkd"]), pkm(r["pkf"])
            if d is None or e is None:          # PK illisible (ex. « D+841 ») : on garde toute la ligne
                d, e = -10 ** 9, 10 ** 9
            if True:
                rng.append([min(d, e), max(d, e)])
    with open(dst, "w", encoding="utf-8") as f:
        f.write("// Portions exploitées des lignes (SNCF Réseau, lignes par statut), PK en mètres.\nwindow.LIGNES_OK=")
        f.write(json.dumps(out, separators=(",", ":"), sort_keys=True))
        f.write(";")
    print(f"lignes.js : {len(out)} lignes, {sum(1 for v in out.values() if not v)} sans aucune portion exploitée")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
