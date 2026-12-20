"""Sonde la plateforme officielle RGPH 2024 (Superset) et son serveur de tuiles.
Écrit tout ce qu'il trouve dans probe/ pour inspection."""
import json, os, re, sys, time, urllib.parse
import requests

OUT = "probe"; os.makedirs(OUT, exist_ok=True)
BASE = "https://resultats2024.rgphapps.ma"
TILES = "https://tilesbis.rgphapps.ma"
log = open(f"{OUT}/log.txt", "w")
def L(*a):
    s = " ".join(str(x) for x in a); print(s); log.write(s + "\n"); log.flush()

s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 passerelle-tta data pipeline", "Referer": BASE + "/"})

# 1. session + CSRF
try:
    r = s.get(BASE + "/superset/dashboard/15/?standalone=true", timeout=60); L("dashboard", r.status_code, len(r.text))
    r = s.get(BASE + "/api/v1/security/csrf_token/", timeout=60); L("csrf", r.status_code, r.text[:200])
    tok = r.json().get("result") if r.ok else None
    if tok: s.headers["X-CSRFToken"] = tok
except Exception as e:
    L("csrf error", e)

# 2. chart data POST with chart 667 query context, raw columns
chart = s.get(BASE + "/api/v1/chart/667", timeout=60).json()["result"]
params = json.loads(chart["params"])
json.dump(params, open(f"{OUT}/chart667_params.json", "w"), ensure_ascii=False, indent=1)
cols = ["code", "Pop_T", "Int_T", "Anlph_T", "TC_T", "Elec_T", "DisRG_R"]
bodies = {
  "raw": {"datasource": {"id": 114, "type": "table"}, "force": False,
          "queries": [{"columns": cols, "metrics": [], "row_limit": 50000, "orderby": [], "filters": [], "extras": {"where": "", "having": ""}}],
          "form_data": {"datasource": "114__table", "viz_type": "table", "query_mode": "raw"}, "result_format": "json", "result_type": "full"},
  "raw_mode": {"datasource": {"id": 114, "type": "table"}, "force": False,
          "queries": [{"columns": cols, "row_limit": 50000, "is_timeseries": False, "post_processing": []}],
          "form_data": {"datasource": "114__table", "viz_type": "table", "query_mode": "raw", "all_columns": cols}, "result_format": "json", "result_type": "full"},
  "metric": {"datasource": {"id": 114, "type": "table"}, "force": False,
          "queries": [{"columns": ["code"], "metrics": [{"expressionType": "SQL", "sqlExpression": "MAX(\"Int_T\")", "label": "Int_T"}], "row_limit": 50000}],
          "form_data": {"datasource": "114__table", "viz_type": "country_map", "slice_id": 667}, "result_format": "json", "result_type": "full"},
}
for name, body in bodies.items():
    for url in [BASE + "/api/v1/chart/data", BASE + "/api/v1/chart/data?form_data=%7B%22slice_id%22%3A667%7D"]:
        try:
            r = s.post(url, json=body, timeout=180)
            L("POST", name, url[-30:], r.status_code, r.text[:400].replace("\n", " "))
            if r.ok:
                open(f"{OUT}/chartdata_{name}.json", "w").write(r.text)
                break
        except Exception as e:
            L("POST err", name, e)

# 3. tiles
cands = ["/", "/index.json", "/data.json", "/data/n2024.json", "/data/n2024", "/styles.json", "/data/n2024/0/0/0.pbf",
         "/data/n2024/6/30/25.pbf", "/data/n2024/7/61/51.pbf", "/data/n2024/6/30/25.mvt", "/data/n2024.mbtiles"]
for c in cands:
    try:
        r = s.get(TILES + c, timeout=60)
        L("TILE", c, r.status_code, r.headers.get("content-type"), len(r.content))
        if r.ok and len(r.content) < 3_000_000:
            open(f"{OUT}/tile_{re.sub(r'[^a-z0-9]+','_',c)}", "wb").write(r.content)
    except Exception as e:
        L("TILE err", c, e)

# 4. HCP population légale (Excel)
for u in ["https://www.hcp.ma/Population-legale-du-Royaume-du-Maroc-repartie-par-regions-provinces-et-prefectures-et-communes-selon-les-resultats-du_a3974.html"]:
    try:
        r = s.get(u, timeout=60); L("HCP", r.status_code, len(r.text))
        links = sorted(set(re.findall(r'href="([^"]*(?:file|attachment|\.xlsx?)[^"]*)"', r.text)))
        L("HCP links", links[:40])
        for l in links:
            full = urllib.parse.urljoin(u, l)
            rr = s.get(full, timeout=120)
            ct = rr.headers.get("content-type", "")
            L("  ", full, rr.status_code, ct, len(rr.content))
            if rr.ok and ("sheet" in ct or "excel" in ct or full.endswith(".xlsx")):
                open(f"{OUT}/hcp_poplegale.xlsx", "wb").write(rr.content)
    except Exception as e:
        L("HCP err", e)
L("done")
