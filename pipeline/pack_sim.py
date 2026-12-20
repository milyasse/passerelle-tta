"""Compacte les fichiers du simulateur pour le site : temps de trajet triés et encodés en écarts.
Entrée : build/sim/<région>/   Sortie : site/data/sim/<région>/"""
import json, os, shutil
import numpy as np
for reg in sorted(os.listdir("build/sim")):
    src = f"build/sim/{reg}"
    if not os.path.isdir(src): continue
    dst = f"site/data/sim/{reg}"; os.makedirs(dst, exist_ok=True)
    r = json.load(open(f"{src}/reach.json"))["sites"]; out = {}
    for k, v in r.items():
        o = np.argsort(v["d"]); d = np.array(v["d"])[o]; t = np.array(v["t"])[o]
        out[k] = [np.diff(np.concatenate([[0], d])).tolist(), t.tolist()]
    json.dump({"enc": "delta", "max_minutes": 60, "sites": out}, open(f"{dst}/reach.json", "w"), separators=(",", ":"))
    for f in ["demand.geojson", "sites.geojson", "meta.json"]: shutil.copy(f"{src}/{f}", f"{dst}/{f}")
    print(reg, round(os.path.getsize(f"{dst}/reach.json") / 1e6, 1), "Mo")
