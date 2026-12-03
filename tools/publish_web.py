"""Prépare la mise à jour à distance des pages de l'appli (dépôt public pn-de-france-web).

Usage : python3 tools/publish_web.py ../pn-de-france-web [--min-apk N] [fichier ...]

Copie les fichiers de app/src/main/assets/www vers <dépôt>/www et écrit www/manifest.json
(empreinte SHA-256 de chaque fichier). L'appli (WebUpdater.java) télécharge les fichiers
dont l'empreinte a changé. Il suffit ensuite de pousser le dépôt public.
Par défaut, publie les pages écrites à la main : index.html et annuaire.html.
--remove FICHIER retire un fichier du manifeste (et du dépôt public).
"""
import hashlib
import json
import os
import shutil
import sys
import time

SRC = "app/src/main/assets/www"
DEFAULT = ["index.html", "annuaire.html"]


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    dest = os.path.join(args.pop(0), "www")
    min_apk = 0
    if args[:1] == ["--min-apk"]:
        min_apk = int(args[1])
        args = args[2:]
    removed = []
    while "--remove" in args:
        i = args.index("--remove")
        removed.append(args[i + 1])
        del args[i:i + 2]
    files = args or DEFAULT
    os.makedirs(dest, exist_ok=True)
    man_path = os.path.join(dest, "manifest.json")
    man = json.load(open(man_path)) if os.path.exists(man_path) else {"files": {}}
    for f in files:
        src = os.path.join(SRC, f)
        out = os.path.join(dest, f)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copyfile(src, out)
        man["files"][f] = hashlib.sha256(open(out, "rb").read()).hexdigest()
        print("publié :", f, man["files"][f][:12])
    for f in removed:
        man["files"].pop(f, None)
        if os.path.exists(os.path.join(dest, f)):
            os.remove(os.path.join(dest, f))
        print("retiré :", f)
    if min_apk:
        man["minApk"] = min_apk
    man["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    json.dump(man, open(man_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
