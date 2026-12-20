"""Simulateur national, étape A : points de demande (WorldPop, recalés sur le RGPH 2024)
et lieux candidats (OpenStreetMap + siège de chaque commune).
Sorties : work/demand.parquet, work/sites.parquet"""
import json, math, os, subprocess
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from shapely.geometry import Point
os.makedirs("work", exist_ok=True)
com = gpd.read_file("build/ref_communes.geojson")[["iso", "name", "province", "region", "geometry"]].set_crs(4326, allow_override=True)
sc = pd.read_csv("build/scores.csv", index_col=0)
com = com[com.iso.isin(sc.index)].copy()
H = {n["iso"]: n for n in json.load(open("raw/rgph/hierarchy.json"))["nodes"]}

# 1. WorldPop 1 km (Maroc + Sahara), points des cellules peuplées
pts = []
for f in ["work/mar.tif", "work/esh.tif"]:
    if not os.path.exists(f): continue
    with rasterio.open(f) as r:
        a = r.read(1); a[a < 0] = 0
        rows, cols = np.nonzero(a > 0)
        xs, ys = rasterio.transform.xy(r.transform, rows, cols)
        pts.append(pd.DataFrame({"x": xs, "y": ys, "p": a[rows, cols]}))
cells = pd.concat(pts); print("cellules WorldPop", len(cells), "pop", round(cells.p.sum()))
g = gpd.GeoDataFrame(cells, geometry=gpd.points_from_xy(cells.x, cells.y), crs=4326)
g = gpd.sjoin(g, com[["iso", "geometry"]], predicate="within", how="inner").drop(columns="index_right")
# regroupement en carrés de ~2 km par commune
g["gx"] = np.floor(g.x / 0.02).astype(int); g["gy"] = np.floor(g.y / 0.02).astype(int)
g["px"] = g.x * g.p; g["py"] = g.y * g.p
d = g.groupby(["iso", "gx", "gy"]).agg(p=("p", "sum"), px=("px", "sum"), py=("py", "sum")).reset_index()
d["lon"] = d.px / d.p; d["lat"] = d.py / d.p
d = d[d.p >= 5]
# recalage sur la population 2024 de chaque commune ; commune sans cellule = un point au centre officiel
pop = sc["pop"]
d["pop"] = d.p / d.groupby("iso").p.transform("sum") * pop.reindex(d.iso).values
miss = [i for i in com.iso if i not in set(d.iso)]
for i in miss:
    c = H[i]["centroid_3857"]; lon = c[0] / 6378137 * 180 / math.pi; lat = math.degrees(2 * math.atan(math.exp(c[1] / 6378137)) - math.pi / 2)
    d = pd.concat([d, pd.DataFrame([{"iso": i, "lon": lon, "lat": lat, "pop": pop[i]}])])
d = d.merge(sc[["region", "ivnc", "ivnc_class"]], left_on="iso", right_index=True)
d = d[["iso", "region", "lon", "lat", "pop", "ivnc", "ivnc_class"]].reset_index(drop=True)
d["pop"] = d["pop"].round().astype(int); d = d[d["pop"] > 0]
d.to_parquet("work/demand.parquet"); print("points de demande", len(d), "communes sans cellule", len(miss), d.groupby("region").size().to_dict())

# 2. Lieux candidats OSM
subprocess.run("osmium tags-filter work/morocco.osm.pbf nwr/amenity=post_office,townhall,library,community_centre,school,courthouse nwr/office=government nwr/leisure=youth_centre nwr/amenity=youth_centre -o work/poi.osm.pbf --overwrite", shell=True, check=True)
subprocess.run("osmium export work/poi.osm.pbf -f geojsonseq -o work/poi.geojsonseq --overwrite", shell=True, check=True)
rows = []
for line in open("work/poi.geojsonseq"):
    line = line.strip().lstrip("\x1e")
    if not line: continue
    f = json.loads(line); p = f["properties"]
    try: geom = gpd.GeoSeries.from_xy([0], [0]) if False else None
    except Exception: pass
    from shapely.geometry import shape
    s = shape(f["geometry"]); c = s if s.geom_type == "Point" else s.representative_point()
    am, off, lei = p.get("amenity"), p.get("office"), p.get("leisure")
    cls = {"post_office": "Poste", "townhall": "Administration", "library": "Bibliothèque", "community_centre": "Maison des jeunes",
           "youth_centre": "Maison des jeunes", "school": "École", "courthouse": "Administration"}.get(am) or ("Administration" if off == "government" else "Maison des jeunes" if lei == "youth_centre" else None)
    if not cls: continue
    rows.append({"name": p.get("name:fr") or p.get("name") or cls, "class": cls, "lon": c.x, "lat": c.y})
poi = gpd.GeoDataFrame(rows, geometry=gpd.points_from_xy([r["lon"] for r in rows], [r["lat"] for r in rows]), crs=4326)
poi = gpd.sjoin(poi, com[["iso", "geometry"]], predicate="within", how="inner").drop(columns="index_right")
hosts = poi[poi["class"] != "École"].copy()
# une école par commune : la plus proche du centre officiel
cent = {i: (H[i]["centroid_3857"][0] / 6378137 * 180 / math.pi, math.degrees(2 * math.atan(math.exp(H[i]["centroid_3857"][1] / 6378137)) - math.pi / 2)) for i in com.iso}
sch = poi[poi["class"] == "École"].copy()
sch["dc"] = [(r.lon - cent[r.iso][0]) ** 2 + (r.lat - cent[r.iso][1]) ** 2 for r in sch.itertuples()]
sch = sch.sort_values("dc").groupby("iso").head(1).drop(columns="dc")
sites = pd.concat([hosts, sch])
# siège de chaque commune (centre officiel) : garantit au moins un lieu par commune
seats = pd.DataFrame([{"name": "Siège de la commune de " + H[i]["name"], "class": "Siège de commune", "lon": cent[i][0], "lat": cent[i][1], "iso": i} for i in com.iso])
sites = pd.concat([pd.DataFrame(sites.drop(columns="geometry")), seats], ignore_index=True)
sites = sites.drop_duplicates(subset=["iso", "class", "lon", "lat"])
sites["region"] = [H[H[i]["parent"]]["parent"] for i in sites.iso]
sites["commune"] = [H[i]["name"] for i in sites.iso]
sites = sites.reset_index(drop=True); sites["site_id"] = [f"S{k:05d}" for k in range(len(sites))]
sites[["site_id", "name", "class", "lon", "lat", "iso", "commune", "region"]].to_parquet("work/sites.parquet")
print("lieux candidats", len(sites), sites["class"].value_counts().to_dict(), sites.groupby("region").size().to_dict())
