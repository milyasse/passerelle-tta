"""Indicateurs TIC (usage d'Internet, téléphone, ordinateur) par région et province, RGPH 2024."""
import csv, os, requests
BASE = "https://resultats2024.rgphapps.ma"; os.makedirs("raw/rgph", exist_ok=True)
s = requests.Session(); s.headers.update({"User-Agent": "Mozilla/5.0 passerelle-tta", "Referer": BASE + "/"})
s.get(BASE + "/superset/dashboard/15/?standalone=true", timeout=60)
s.headers["X-CSRFToken"] = s.get(BASE + "/api/v1/security/csrf_token/", timeout=60).json()["result"]
cols = ["code", "Pop_T"] + [f"{k}_{m}" for k in ("Int", "phone", "PC", "Anlph", "TC") for m in ("T", "U", "R", "M", "F")]
body = {"datasource": {"id": 114, "type": "table"}, "queries": [{"columns": cols, "metrics": [], "row_limit": 1000}],
        "form_data": {"datasource": "114__table", "viz_type": "table"}, "result_format": "json", "result_type": "full"}
r = s.post(BASE + "/api/v1/chart/data", json=body, timeout=300); r.raise_for_status()
rows = r.json()["result"][0]["data"]
with open("raw/rgph/tic_niveaux.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
print(len(rows))
