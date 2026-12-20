"""Sonde 2 : tables communales de la plateforme RGPH 2024 + adresse des tuiles de contours."""
import json, os, re, requests
OUT = "probe2"; os.makedirs(OUT, exist_ok=True)
BASE = "https://resultats2024.rgphapps.ma"
log = open(f"{OUT}/log.txt", "w")
def L(*a):
    s = " ".join(str(x) for x in a); print(s); log.write(s + "\n"); log.flush()
s = requests.Session(); s.headers.update({"User-Agent": "Mozilla/5.0 passerelle-tta", "Referer": BASE + "/"})
s.get(BASE + "/superset/dashboard/15/?standalone=true", timeout=60)
s.headers["X-CSRFToken"] = s.get(BASE + "/api/v1/security/csrf_token/", timeout=60).json()["result"]

def q(ds, columns, metrics, limit=50000, where=""):
    body = {"datasource": {"id": ds, "type": "table"}, "force": False,
            "queries": [{"columns": columns, "metrics": metrics, "row_limit": limit, "orderby": [], "filters": [],
                         "extras": {"where": where, "having": ""}}],
            "form_data": {"datasource": f"{ds}__table", "viz_type": "table"}, "result_format": "json", "result_type": "full"}
    r = s.post(BASE + "/api/v1/chart/data", json=body, timeout=300)
    if not r.ok: return {"error": r.status_code, "text": r.text[:500]}
    res = r.json()["result"][0]
    return {"rowcount": res.get("rowcount"), "data": res.get("data"), "query": res.get("query")}

CNT = [{"expressionType": "SQL", "sqlExpression": "COUNT(*)", "label": "n"}]
summary = {}
for ds in [107, 110, 111, 112, 81, 109, 84, 85, 86, 87, 88]:
    try:
        meta = s.get(f"{BASE}/api/v1/dataset/{ds}", timeout=60).json()["result"]
        cols = [c["column_name"] for c in meta["columns"]]
        L("DS", ds, meta["table_name"], cols)
        info = {"table": meta["table_name"], "cols": cols}
        if "type" in cols: info["by_type"] = q(ds, ["type"], CNT)
        keycol = next((c for c in cols if c.startswith("Key")), None) or next((c for c in cols if "Titre" in c), None) or next((c for c in cols if c in ("secteurs",)), None)
        if keycol:
            g = [keycol] + (["Thème"] if "Thème" in cols else [])
            info["keys"] = q(ds, g, CNT)
        if "code_commune" in cols:
            info["n_communes"] = q(ds, [], [{"expressionType": "SQL", "sqlExpression": "COUNT(DISTINCT code_commune)", "label": "n"}])
            info["sample"] = q(ds, cols, [], limit=40, where="code_commune IS NOT NULL")
        elif "code" in cols:
            info["n_codes"] = q(ds, [], [{"expressionType": "SQL", "sqlExpression": "COUNT(DISTINCT code)", "label": "n"}])
            info["sample"] = q(ds, cols, [], limit=40)
        else:
            info["sample"] = q(ds, cols, [], limit=40)
        info["total"] = q(ds, [], CNT)
        summary[ds] = info
        L("  total", info["total"].get("data"), "communes", info.get("n_communes", info.get("n_codes", {})).get("data"))
    except Exception as e:
        L("ERR", ds, e)
json.dump(summary, open(f"{OUT}/datasets.json", "w"), ensure_ascii=False, indent=1)

# JS : trouver comment le plugin carte construit l'adresse des tuiles
try:
    man = s.get(BASE + "/static/assets/manifest.json", timeout=60).json()
    files = set()
    def walk(x):
        if isinstance(x, str) and x.endswith(".js"): files.add(x)
        elif isinstance(x, dict): [walk(v) for v in x.values()]
        elif isinstance(x, list): [walk(v) for v in x]
    walk(man); L("js files", len(files))
    hits = []
    for f in sorted(files):
        u = f if f.startswith("http") else BASE + (f if f.startswith("/") else "/static/assets/" + f)
        try:
            t = s.get(u, timeout=60).text
        except Exception: continue
        for k in ["map_url", "tilesbis", ".pbf", "all_admin_org", "vectorTile", "VectorTile", "MVT"]:
            for m in re.finditer(re.escape(k), t):
                hits.append((f, k, t[max(0, m.start()-400): m.end()+400]))
    json.dump(hits[:200], open(f"{OUT}/js_hits.json", "w"), ensure_ascii=False, indent=1)
    L("js hits", len(hits), sorted(set((h[0], h[1]) for h in hits))[:40])
except Exception as e:
    L("JS err", e)
L("done")
