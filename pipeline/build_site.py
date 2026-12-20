"""Fichiers du site à partir de build/ : site/data/{communes,levels,kpis,types,validation}.json,
site/data/details/<région>.json, site/data/geo/*.geojson"""
import json, os, shutil, datetime
import numpy as np, pandas as pd
from scipy.stats import spearmanr
OUT = "site/data"; os.makedirs(f"{OUT}/details", exist_ok=True); os.makedirs(f"{OUT}/geo", exist_ok=True)
NOW = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
H = json.load(open("raw/rgph/hierarchy.json")); nodes = {n["iso"]: n for n in H["nodes"]}
df = pd.read_csv("build/scores.csv", index_col=0)
IND = json.load(open("build/indicators.json")); S = IND["scores"]; IL = IND["indicators"]
match = pd.read_csv("build/ref_match.csv").set_index("iso")["match"]
tic = pd.read_csv("raw/rgph/tic_niveaux.csv").set_index("code")
AX = ["A", "B", "C", "D"]; AXL = {"A": "Réseau", "B": "Compétences", "C": "Conditions de vie", "D": "Isolement"}
PAL = ["#FDF1DE", "#F6C89A", "#E8935C", "#C25A2C", "#7E2A10"]
TYPES = {int(k): v for k, v in IND["types"].items()}
r1 = lambda x, n=1: None if pd.isna(x) else round(float(x), n)

# rangs par indicateur
ranks = {}
for i in IL:
    k = i["key"]; sc = pd.Series({c: S[c][k] for c in df.index})
    ranks[k] = sc.rank(ascending=False, method="min").astype(int)
axrank = {a: df[f"axis_{a}"].rank(ascending=False, method="min").astype(int) for a in AX}

# Tizi (TTA) : historique 2014 → 2024 quand il existe
hist = {}
if os.path.exists("raw/tizi_tta.json"):
    for c in json.load(open("raw/tizi_tta.json"))["communes"]:
        k = str(c["code"]); hist[f"MA-0{k[0]}-{k[1:4]}-{k[4:]}"] = c.get("history")

light, details = [], {}
for iso, r in df.iterrows():
    prov, reg = r["province"], r["region"]
    c = {"code": iso, "name": nodes[iso]["name"], "province": prov, "region": reg, "pop": int(r["pop"]),
         "is_rural": bool(r["is_rural"]), "ivnc": r1(r["ivnc"]), "ivnc_class": int(r["ivnc_class"]), "rank": int(r["rank"]),
         "axes": {a: r1(r[f"axis_{a}"], 3) for a in AX}, "weakest_axis": r["weakest_axis"], "type": int(r["type"]),
         "zone": r["zone"], "transitional": bool(r["transitional"]), "partial": bool(r["partial"]),
         "approx": match.get(iso) == "voronoi"}
    light.append(c)
    d = {"rank_p05": int(r["rank_p05"]), "rank_p95": int(r["rank_p95"]), "top20_probability": float(r["top20_probability"]),
         "axis_rank": {a: int(axrank[a][iso]) for a in AX},
         "breakdown": {a: [{"key": i["key"], "label_fr": i["label_fr"], "unit": i["unit"], "value": r1(r.get(i["key"]), 1),
                            "score": round(S[iso][i["key"]]), "rank": int(ranks[i["key"]][iso])} for i in IL if i["axis"] == a] for a in AX},
         "figures": [
            {"label_fr": "Habitants de la province qui utilisent Internet", "value": r1(tic.loc[prov, "Int_T"]) if prov in tic.index else None, "unit": "%", "status": "province"},
            {"label_fr": "Personnes de 10 ans et plus qui ne savent pas lire", "value": r1(r["illiteracy_pct"]), "unit": "%", "status": "mesuré"},
            {"label_fr": "Chômage", "value": r1(r["unemployment_pct"]), "unit": "%", "status": "mesuré"},
            {"label_fr": "Ménages sans électricité", "value": r1(r["no_electricity_pct"]), "unit": "%", "status": "mesuré"},
            {"label_fr": "Ménages sans eau courante", "value": r1(r["no_water_pct"]), "unit": "%", "status": "mesuré"},
            {"label_fr": "Distance moyenne à la route goudronnée", "value": r1(r["dist_paved_road_km"]), "unit": "km", "status": "mesuré"},
            {"label_fr": "Vitesse habituelle de l'Internet mobile", "value": r1(r.get("mobile_dl_mbps")), "unit": "Mbit/s",
             "status": "peu de mesures" if (r.get("mobile_tests") or 0) < 30 else "mesuré"},
            {"label_fr": "Services publics pour 10 000 habitants", "value": r1(r["public_services_per_10k"]), "unit": "", "status": "mesuré"}],
         "history": hist.get(iso)}
    details.setdefault(prov, {})[iso] = d
json.dump({"communes": light, "generated_at": NOW}, open(f"{OUT}/communes.json", "w"), ensure_ascii=False, separators=(",", ":"))
for prov_code, d in details.items():
    json.dump(d, open(f"{OUT}/details/{prov_code}.json", "w"), ensure_ascii=False, separators=(",", ":"))

# niveaux : régions et provinces (moyennes pondérées par la population)
def agg(g):
    w = g["pop"]; out = {"pop": int(w.sum()), "n": int(len(g)), "ivnc": r1(np.average(g["ivnc"], weights=w)),
                         "axes": {a: r1(np.average(g[f"axis_{a}"], weights=w), 3) for a in AX},
                         "n_high": int((g["ivnc_class"] == 5).sum()), "pop_high": int(g.loc[g["ivnc_class"] == 5, "pop"].sum())}
    return out
levels = {"regions": [], "provinces": []}
for lvl, col in (("regions", "region"), ("provinces", "province")):
    for code, g in df.groupby(col):
        e = {"code": code, "name": nodes[code]["name"], **agg(g)}
        if lvl == "provinces": e["region"] = nodes[code]["parent"]
        if code in tic.index:
            t = tic.loc[code]; e["internet"] = {"T": r1(t["Int_T"]), "U": r1(t["Int_U"]), "R": r1(t["Int_R"]), "M": r1(t["Int_M"]), "F": r1(t["Int_F"])}
            e["phone"] = r1(t["phone_T"]); e["pc"] = r1(t["PC_T"])
        levels[lvl].append(e)
    s = pd.Series({e["code"]: e["ivnc"] for e in levels[lvl]}).rank(ascending=False, method="min")
    for e in levels[lvl]: e["rank"] = int(s[e["code"]])
json.dump(levels, open(f"{OUT}/levels.json", "w"), ensure_ascii=False, separators=(",", ":"))

# KPI national
regs = sorted(levels["regions"], key=lambda e: e["ivnc"])
bounds = [{"class": k, "min": r1(df.loc[df.ivnc_class == k, "ivnc"].min()), "max": r1(df.loc[df.ivnc_class == k, "ivnc"].max()),
           "n": int((df.ivnc_class == k).sum()), "color": PAL[k - 1]} for k in range(1, 6)]
t = tic.loc["MA"]
kpis = {"n_communes": int(len(df)), "population": int(df["pop"].sum()), "n_provinces": len(levels["provinces"]), "n_regions": len(levels["regions"]),
        "high_vuln_communes": int((df.ivnc_class == 5).sum()), "high_vuln_population": int(df.loc[df.ivnc_class == 5, "pop"].sum()),
        "region_most": {"name": regs[-1]["name"], "ivnc": regs[-1]["ivnc"]}, "region_least": {"name": regs[0]["name"], "ivnc": regs[0]["ivnc"]},
        "region_gap": r1(regs[-1]["ivnc"] - regs[0]["ivnc"]),
        "internet": {"T": r1(t["Int_T"]), "U": r1(t["Int_U"]), "R": r1(t["Int_R"]), "M": r1(t["Int_M"]), "F": r1(t["Int_F"])},
        "gender_gap_pts": r1(t["Int_M"] - t["Int_F"]), "urban_rural_gap_pts": r1(t["Int_U"] - t["Int_R"]),
        "ivnc_classes": bounds, "palette": PAL, "axis_labels": AXL,
        "bbox": [r1(df["lon"].min() - .3, 2), r1(df["lat"].min() - .3, 2), r1(df["lon"].max() + .3, 2), r1(df["lat"].max() + .3, 2)],
        "n_partial": int(df["partial"].sum()), "n_approx": int((match == "voronoi").sum()), "generated_at": NOW,
        "indicators": IL}
json.dump(kpis, open(f"{OUT}/kpis.json", "w"), ensure_ascii=False, separators=(",", ":"))

# types
types = []
for k in range(1, 5):
    g = df[df.type == k]
    regc = g.groupby("region").size().sort_values(ascending=False)
    types.append({"type": k, "label": TYPES[k]["label"], "policy": TYPES[k]["policy"], "n_communes": int(len(g)), "population": int(g["pop"].sum()),
                  "mean_ivnc": r1(g["ivnc"].mean()), "axes": {a: r1(g[f"axis_{a}"].mean(), 3) for a in AX},
                  "regions": ", ".join(f"{nodes[c]['name']} ({n})" for c, n in regc.items())})
json.dump({"types": types, "generated_at": NOW}, open(f"{OUT}/types.json", "w"), ensure_ascii=False, separators=(",", ":"))

# validation : score des provinces vs usage d'Internet mesuré (indépendant du score)
pts = [{"code": e["code"], "name": e["name"], "ivnc": e["ivnc"], "internet": e["internet"]["T"], "pop": e["pop"]} for e in levels["provinces"] if "internet" in e]
rho = spearmanr([p["ivnc"] for p in pts], [p["internet"] for p in pts])[0]
vr = {"provinces": pts, "spearman_internet_province": r1(rho, 2), "n": len(pts), "spearman_tizi_tta": 0.86, "generated_at": NOW}
json.dump(vr, open(f"{OUT}/validation.json", "w"), ensure_ascii=False, separators=(",", ":"))

for f in ["communes", "provinces", "regions", "province_lines", "region_lines"]:
    shutil.copy(f"build/geo/{f}.geojson", f"{OUT}/geo/{f}.geojson")
print("ok", len(light), "ρ internet province", round(rho, 2))
for f in sorted(os.listdir(OUT)): print(f, os.path.getsize(f"{OUT}/{f}") if os.path.isfile(f"{OUT}/{f}") else "")
