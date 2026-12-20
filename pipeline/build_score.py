"""Score national de fragilité numérique (IVNC adapté) pour les 1 540 communes du RGPH 2024.
Entrées : raw/rgph/*.csv, raw/rgph/hierarchy.json, build/ref_communes.geojson, raw/ookla/ookla_communes.csv (si présent)
Sorties : build/scores.csv, build/indicators.json"""
import json, math, os
import numpy as np, pandas as pd
from shapely.geometry import shape
from pyproj import Geod
geod = Geod(ellps="WGS84")
H = json.load(open("raw/rgph/hierarchy.json")); nodes = {n["iso"]: n for n in H["nodes"]}
ref = json.load(open("build/ref_communes.geojson"))["features"]

def long_table(name):
    d = pd.read_csv(f"raw/rgph/{name}.csv")
    d = d[d["type"] == "COMMUNE"]
    kc = [c for c in d.columns if c.startswith(("Key", "Titre"))][0]
    vc = [c for c in d.columns if c.startswith("Value")][0]
    return d.rename(columns={kc: "key", vc: "val"})[["code", "Milieu", "key", "val"]]
T = pd.concat([long_table(n) for n in ["demographie", "education", "activite", "habitat", "sante", "langues"]])
def get(key_start, milieu="Ensemble"):
    s = T[(T["Milieu"] == milieu) & (T["key"].str.startswith(key_start))]
    return s.groupby("code")["val"].first()

df = pd.DataFrame(index=[f["properties"]["iso"] for f in ref])
df["pop"] = get("Population municipale")
df["pop_rural"] = get("Population municipale", "Rural")
KEEP = df.index[df["pop"].notna()]; ref = [f for f in ref if f["properties"]["iso"] in set(KEEP)]; df = df.loc[KEEP].copy()  # Sebta et Melilia : aucune donnée
df["illiteracy_pct"] = get("Taux d'analphabétisme")
df["no_schooling_pct"] = get("Part de la population n'ayant aucun niveau")
lit = (100 - df["illiteracy_pct"]) / 100
df["reads_french_pct"] = lit * (get("Part des personnes sachant lire et écrire l'arabe et le français uniquement").fillna(0) + get("Part des personnes sachant lire et écrire l'arabe, le français et l'anglais").fillna(0))
df["pop_60p_pct"] = get("Part de la population de 60 ans et plus")
df["schooling_6_11_pct"] = get("Taux de scolarisation des 6-11")
df["unemployment_pct"] = get("Taux de chômage")
df["activity_pct"] = get("Taux d'activité")
df["no_electricity_pct"] = 100 - get("Part des ménages sédentaires disposant de l'électricité")
df["no_water_pct"] = 100 - get("Part des ménages sédentaires disposant de l'eau courante")
df["no_sewer_pct"] = 100 - get("Part des ménages sédentaires raccordés au réseau public")
df["precarious_housing_pct"] = get("Part des ménages sédentaires vivant dans une maison sommaire")
df["rural_housing_pct"] = get("Part des ménages sédentaires vivant dans un logement rural")
df["households"] = get("Nombre de ménages")
df["disability_pct"] = get("Taux de prévalence du handicap")
dist = get("Distance moyenne des logements à la route goudronnée", "Rural")
df["dist_paved_road_km"] = (dist.reindex(df.index).fillna(0) * (df["pop_rural"].fillna(0) / df["pop"])).round(2)
cee = pd.read_csv("raw/rgph/cee_ets.csv"); cee = cee[cee["type"] == "Commune"]
lucr = cee[cee["types_ebl"].str.contains("lucratif")].groupby("code")["valeurs"].sum()
pub = cee[cee["types_ebl"].str.contains("publiques")].groupby("code")["valeurs"].sum()
df["establishments_per_1000"] = lucr.reindex(df.index) / df["pop"] * 1000
df["public_services_per_10k"] = pub.reindex(df.index) / df["pop"] * 10000

# géographie : surface, densité, distance au chef-lieu de province (commune la plus peuplée)
area, cx, cy = {}, {}, {}
for f in ref:
    g = shape(f["geometry"]); iso = f["properties"]["iso"]
    area[iso] = abs(geod.geometry_area_perimeter(g)[0]) / 1e6
    c = nodes[iso]["centroid_3857"]; cx[iso] = c[0] / 6378137 * 180 / math.pi; cy[iso] = math.degrees(2 * math.atan(math.exp(c[1] / 6378137)) - math.pi / 2)
df["area_km2"] = pd.Series(area); df["lon"] = pd.Series(cx); df["lat"] = pd.Series(cy)
df["density"] = df["pop"] / df["area_km2"]
df["province"] = [nodes[i]["parent"] for i in df.index]; df["region"] = [nodes[p]["parent"] for p in df["province"]]
cap = df.sort_values("pop", ascending=False).groupby("province").head(1).set_index("province")[["lon", "lat"]]
def hav(a, b, c, d):
    a, b, c, d = map(np.radians, (a, b, c, d)); h = np.sin((d - b) / 2) ** 2 + np.cos(b) * np.cos(d) * np.sin((c - a) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))
df["dist_capital_km"] = hav(df["lon"], df["lat"], cap.loc[df["province"], "lon"].values, cap.loc[df["province"], "lat"].values)
df["partial"] = df["illiteracy_pct"].isna()
df["is_rural"] = df["pop_rural"].fillna(0) / df["pop"] > .5

# Ookla
ook = "raw/ookla/ookla_communes.csv"
HAS_OOKLA = os.path.exists(ook)
if HAS_OOKLA:
    o = pd.read_csv(ook).set_index("iso"); df = df.join(o)
    df["mobile_tests_per_1000"] = df["mobile_tests"].fillna(0) / df["pop"] * 1000

IND = [  # clé, axe, sens (+1 = plus fragile quand ça monte), libellé, unité, poids
 ("mobile_dl_mbps", "A", -1, "Débit de l'Internet mobile", "Mbit/s", 1),
 ("mobile_lat_ms", "A", +1, "Temps de réponse du réseau mobile", "ms", 1),
 ("fixed_dl_mbps", "A", -1, "Débit de l'Internet fixe", "Mbit/s", 1),
 ("mobile_tests_per_1000", "A", -1, "Tests de débit mobile pour 1 000 habitants", "", 1),
 ("illiteracy_pct", "B", +1, "Personnes de 10 ans et plus qui ne savent pas lire", "%", 1),
 ("no_schooling_pct", "B", +1, "Habitants sans aucun niveau d'études", "%", 1),
 ("reads_french_pct", "B", -1, "Habitants qui lisent et écrivent le français", "%", 1),
 ("pop_60p_pct", "B", +1, "Habitants de 60 ans et plus", "%", 1),
 ("schooling_6_11_pct", "B", -1, "Enfants de 6 à 11 ans scolarisés", "%", 1),
 ("unemployment_pct", "C", +1, "Chômage", "%", 1),
 ("activity_pct", "C", -1, "Habitants de 15 ans et plus actifs", "%", 1),
 ("no_electricity_pct", "C", +1, "Ménages sans électricité", "%", 1),
 ("no_water_pct", "C", +1, "Ménages sans eau courante", "%", 1),
 ("no_sewer_pct", "C", +1, "Ménages non raccordés à l'assainissement", "%", 1),
 ("precarious_housing_pct", "C", +1, "Ménages en habitat sommaire ou bidonville", "%", 1),
 ("establishments_per_1000", "C", -1, "Commerces et entreprises pour 1 000 habitants", "", 1),
 ("dist_paved_road_km", "D", +1, "Distance moyenne à la route goudronnée", "km", 1),
 ("dist_capital_km", "D", +1, "Distance au chef-lieu de la province", "km", 1),
 ("density", "D", -1, "Densité de population", "hab./km²", 1),
 ("rural_housing_pct", "D", +1, "Ménages en logement rural", "%", 1),
]
if not HAS_OOKLA: IND = [i for i in IND if i[1] != "A"]
AX = sorted({i[1] for i in IND})
S = pd.DataFrame(index=df.index)
for k, ax, sens, *_ in IND:
    v = df[k].astype(float)
    if k in ("mobile_dl_mbps", "fixed_dl_mbps"): v = v.fillna(0)          # pas de mesure = pas de réseau mesuré
    if k == "mobile_lat_ms": v = v.fillna(v.max())
    r = (v * sens).rank(pct=True, method="average")
    S[k] = ((r - r.min()) / (r.max() - r.min()) * 100).fillna(50)
axes = pd.DataFrame({a: S[[i[0] for i in IND if i[1] == a]].mean(axis=1) / 100 for a in AX})
df[[f"axis_{a}" for a in AX]] = axes.values
df["ivnc"] = axes.mean(axis=1) * 100
df["rank"] = df["ivnc"].rank(ascending=False, method="first").astype(int)
df["ivnc_class"] = pd.qcut(df["ivnc"], 5, labels=[1, 2, 3, 4, 5]).astype(int)
df["weakest_axis"] = axes.idxmax(axis=1)

# robustesse : 2 000 tirages de poids (Dirichlet) sur indicateurs et axes
rng = np.random.default_rng(42); N = len(df); NS = 2000; top = int(round(N * .2))
ranks = np.zeros((NS, N), dtype=np.int32)
groups = {a: [S.columns.get_loc(i[0]) for i in IND if i[1] == a] for a in AX}
Sv = S.values
for s in range(NS):
    ax = []
    for a in AX:
        w = rng.dirichlet(np.ones(len(groups[a]))); ax.append(Sv[:, groups[a]] @ w)
    wa = rng.dirichlet(np.ones(len(AX))); score = np.vstack(ax).T @ wa
    ranks[s] = (-score).argsort().argsort() + 1
df["rank_p05"] = np.percentile(ranks, 5, axis=0).astype(int); df["rank_p95"] = np.percentile(ranks, 95, axis=0).astype(int)
df["top20_probability"] = (ranks <= top).mean(axis=0).round(3)

# typologie : Ward k = 4 sur axes standardisés
from sklearn.cluster import AgglomerativeClustering
X = (axes - axes.mean()) / axes.std()
lab = AgglomerativeClustering(n_clusters=4, linkage="ward").fit_predict(X)
df["cl"] = lab
prof = df.groupby("cl")[[f"axis_{a}" for a in AX] + ["ivnc"]].mean()
order = list(prof.sort_values("ivnc").index)
names = {}
names[order[0]] = ("Urbain connecté", "Maintenir l'infrastructure, développer les e-services avancés")
rest = order[1:]
encl = prof.loc[rest, "axis_D"].idxmax() if "axis_D" in prof else rest[-1]
names[encl] = ("Enclavé et sous-équipé", "Unités mobiles et centres de proximité")
rest = [r for r in rest if r != encl]
names[rest[0]] = ("Rural moyennement équipé", "Renforcer la couverture et l'accompagnement de proximité")
names[rest[1]] = ("Rural sous-équipé, compétences fragiles", "Médiation numérique et formation, en plus de la couverture")
LABEL_ORDER = ["Urbain connecté", "Rural moyennement équipé", "Rural sous-équipé, compétences fragiles", "Enclavé et sous-équipé"]
df["type"] = [LABEL_ORDER.index(names[c][0]) + 1 for c in df["cl"]]
cent = np.vstack([X[lab == c].mean().values for c in range(4)])
d = np.linalg.norm(X.values[:, None, :] - cent[None], axis=2); ds = np.sort(d, axis=1)
df["transitional"] = (ds[:, 1] - ds[:, 0]) / ds[:, 1] < .1

# zones : Moran local (contiguïté), 999 permutations, FDR 5 %
from shapely.strtree import STRtree
geoms = [shape(f["geometry"]) for f in ref]; idx = {f["properties"]["iso"]: i for i, f in enumerate(ref)}
tree = STRtree(geoms); nb = [[j for j in tree.query(g) if j != i and g.buffer(1e-4).intersects(geoms[j])] for i, g in enumerate(geoms)]
y = df.loc[[f["properties"]["iso"] for f in ref], "ivnc"].values; z = (y - y.mean()) / y.std()
lag = np.array([z[n].mean() if n else 0 for n in nb]); Ii = z * lag
p = np.ones(N)
for i in range(N):
    k = len(nb[i])
    if not k: continue
    sims = np.array([z[rng.choice(np.delete(np.arange(N), i), k, replace=False)].mean() for _ in range(999)]) * z[i]
    p[i] = (np.sum(np.abs(sims) >= abs(Ii[i])) + 1) / 1000
ps = np.sort(p); thr = max([ps[k] for k in range(N) if ps[k] <= .05 * (k + 1) / N] or [0])
zone = np.where((p <= thr) & (z > 0) & (lag > 0), "vulnerable", np.where((p <= thr) & (z < 0) & (lag < 0), "favorisee", "aucune"))
df.loc[[f["properties"]["iso"] for f in ref], "zone"] = zone
df["n_neighbours"] = pd.Series({f["properties"]["iso"]: len(nb[i]) for i, f in enumerate(ref)})

df.to_csv("build/scores.csv")
json.dump({"indicators": [{"key": k, "axis": a, "direction": s, "label_fr": l, "unit": u, "weight": w} for k, a, s, l, u, w in IND],
           "scores": S.round(1).to_dict(orient="index"), "has_ookla": HAS_OOKLA,
           "types": {LABEL_ORDER.index(v[0]) + 1: {"label": v[0], "policy": v[1]} for v in names.values()}},
          open("build/indicators.json", "w"), ensure_ascii=False)
print("communes", len(df), "ookla", HAS_OOKLA, "zones", pd.Series(zone).value_counts().to_dict())
print(df[["ivnc"] + [f"axis_{a}" for a in AX]].describe().round(2))
print(df.groupby("type")[["ivnc", "pop"]].agg({"ivnc": "mean", "pop": ["count", "sum"]}))
print(df.isna().sum()[df.isna().sum() > 0])
