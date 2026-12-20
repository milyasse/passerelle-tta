"""Débits Ookla 2024 (mobile et fixe, 4 trimestres) agrégés par commune.
Entrée : build/ref_communes.geojson   Sortie : raw/ookla/ookla_communes.csv"""
import os, duckdb, geopandas as gpd, pandas as pd
from shapely import wkt
os.makedirs("raw/ookla", exist_ok=True)
com = gpd.read_file("build/ref_communes.geojson")[["iso", "geometry"]].set_crs(4326, allow_override=True)
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
out = []
for kind in ["mobile", "fixed"]:
    frames = []
    for q, m in [(1, "01"), (2, "04"), (3, "07"), (4, "10")]:
        url = f"s3://ookla-open-data/parquet/performance/type={kind}/year=2024/quarter={q}/2024-{m}-01_performance_{kind}_tiles.parquet"
        df = con.execute(f"""SELECT quadkey, tile, avg_d_kbps, avg_u_kbps, avg_lat_ms, tests, devices
                             FROM read_parquet('{url}')
                             WHERE tile_x BETWEEN -17.3 AND -0.9 AND tile_y BETWEEN 20.6 AND 36.0""").df()
        print(kind, q, len(df)); frames.append(df)
    df = pd.concat(frames)
    g = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries.from_wkt(df["tile"]).centroid, crs=4326).drop(columns="tile")
    j = gpd.sjoin(g, com, predicate="within", how="inner")
    def agg(x):
        x = x.sort_values("avg_d_kbps"); w = x["tests"]; c = w.cumsum()
        med = x["avg_d_kbps"].iloc[(c >= w.sum() / 2).values.argmax()] if len(x) else None
        lx = x.sort_values("avg_lat_ms"); lc = lx["tests"].cumsum()
        lat = lx["avg_lat_ms"].iloc[(lc >= w.sum() / 2).values.argmax()] if len(x) else None
        return pd.Series({f"{kind}_dl_mbps": med / 1000, f"{kind}_lat_ms": lat, f"{kind}_tests": w.sum(), f"{kind}_tiles": x["quadkey"].nunique()})
    a = j.groupby("iso").apply(agg).reset_index(); out.append(a); print(kind, "communes couvertes", len(a))
res = out[0].merge(out[1], on="iso", how="outer")
res.to_csv("raw/ookla/ookla_communes.csv", index=False); print(res.describe())
