"""Extrait de la plateforme officielle RGPH 2024 (HCP) :
- la hiérarchie région → province → commune (codes, noms, centres) ;
- les tables communales (Sexe = Ensemble, Milieu = Ensemble et Rural/Urbain pour la distance à la route).
Sortie : raw/rgph/*.csv et raw/rgph/hierarchy.json"""
import csv, json, os, time, requests
OUT = "raw/rgph"; os.makedirs(OUT, exist_ok=True)
BASE = "https://resultats2024.rgphapps.ma"
s = requests.Session(); s.headers.update({"User-Agent": "Mozilla/5.0 passerelle-tta (open data)", "Referer": BASE + "/"})
s.get(BASE + "/superset/dashboard/15/?standalone=true", timeout=60)
s.headers["X-CSRFToken"] = s.get(BASE + "/api/v1/security/csrf_token/", timeout=60).json()["result"]

def query(ds, columns, where, limit=100000):
    body = {"datasource": {"id": ds, "type": "table"}, "force": False,
            "queries": [{"columns": columns, "metrics": [], "row_limit": limit, "orderby": [], "filters": [], "extras": {"where": where, "having": ""}}],
            "form_data": {"datasource": f"{ds}__table", "viz_type": "table"}, "result_format": "json", "result_type": "full"}
    for attempt in range(4):
        r = s.post(BASE + "/api/v1/chart/data", json=body, timeout=600)
        if r.ok: return r.json()["result"][0]["data"]
        print("retry", ds, r.status_code, r.text[:200]); time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"échec {ds}")

# hiérarchie
chart = s.get(BASE + "/api/v1/chart/667", timeout=60).json()["result"]
params = json.loads(chart["params"])
tree = json.loads(params["all_admin_org"])
nodes = []
def walk(ch, parent):
    for c in ch:
        info = json.loads(c["value"]) if c.get("value") else {}
        iso = info.get("iso")
        if iso: nodes.append({"iso": iso, "name": c.get("title"), "name_ar": c.get("title_ar"), "parent": parent, "centroid_3857": info.get("centroid")})
        walk(c.get("children", []), iso or parent)
walk(tree, None)
labels = json.loads(params["all_columns_l"])
json.dump({"nodes": nodes, "variables": labels}, open(f"{OUT}/hierarchy.json", "w"), ensure_ascii=False)
regions = sorted({n["iso"] for n in nodes if n["iso"].count("-") == 1})
print("nœuds", len(nodes), "régions", regions)

TABLES = {107: "demographie", 110: "education", 111: "activite", 112: "habitat", 81: "sante", 109: "langues"}
for ds, name in TABLES.items():
    meta = s.get(f"{BASE}/api/v1/dataset/{ds}", timeout=60).json()["result"]
    cols = [c["column_name"] for c in meta["columns"]]
    keep = [c for c in cols if c in ("code", "type", "code_zone", "code_reg", "code_prov", "libelle_prov", "code_commune", "libelle_commune", "Sexe", "Milieu") or c.startswith(("Key", "Titre", "Value", "Th"))]
    rows = []
    for reg in regions:
        part = query(ds, keep, f"code_reg = '{reg}' AND \"Sexe\" = 'Ensemble'")
        rows += part; print(name, reg, len(part))
    with open(f"{OUT}/{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keep); w.writeheader(); w.writerows(rows)
    print("écrit", name, len(rows))

CEE = {85: ("cee_secteurs", "code_region"), 86: ("cee_ets", "code_region")}
for ds, (name, regcol) in CEE.items():
    meta = s.get(f"{BASE}/api/v1/dataset/{ds}", timeout=60).json()["result"]
    cols = [c["column_name"] for c in meta["columns"]]
    rows = []
    for reg in regions:
        rows += query(ds, cols, f"{regcol} = '{reg}'")
    with open(f"{OUT}/{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    print("écrit", name, len(rows))
