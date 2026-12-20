"""Simulateur national, étape B : temps de trajet (OSRM, voiture) entre lieux et points de demande,
par région. Le placement des centres est calculé dans le navigateur.
Sorties : build/sim/<région>/{reach,meta}.json, demand.geojson, sites.geojson"""
import json, math, os, random, time
import numpy as np, pandas as pd, requests
OSRM = os.environ.get("OSRM", "http://localhost:5000")
T_VALUES = [15, 30, 45, 60]; NMAX = 30; CAP = 90
dem = pd.read_parquet("work/demand.parquet"); sites = pd.read_parquet("work/sites.parquet")
sc = pd.read_csv("build/scores.csv", index_col=0)
H = {n["iso"]: n for n in json.load(open("raw/rgph/hierarchy.json"))["nodes"]}
s = requests.Session()

def table(src, dst):
    """durées en minutes, sources × destinations, par paquets"""
    out = np.full((len(src), len(dst)), np.inf, dtype=np.float32)
    SB, DB = 80, 1500
    for i in range(0, len(src), SB):
        for j in range(0, len(dst), DB):
            a, b = src[i:i + SB], dst[j:j + DB]
            coords = ";".join(f"{x:.5f},{y:.5f}" for x, y in list(a) + list(b))
            url = f"{OSRM}/table/v1/driving/{coords}?sources={';'.join(map(str, range(len(a))))}&destinations={';'.join(map(str, range(len(a), len(a) + len(b))))}&annotations=duration"
            for k in range(5):
                try:
                    r = s.get(url, timeout=600); r.raise_for_status(); dur = r.json()["durations"]; break
                except Exception as e:
                    print("osrm retry", e); time.sleep(3)
            m = np.array([[np.inf if v is None else v / 60 for v in row] for row in dur], dtype=np.float32)
            out[i:i + len(a), j:j + len(b)] = m
    return out

def greedy(cov, w, n):
    """couverture maximale gloutonne : cov booléen sites × demande"""
    chosen, covered = [], np.zeros(cov.shape[1], bool); seq = []
    for _ in range(n):
        gain = (cov[:, ~covered] * w[~covered]).sum(axis=1) if (~covered).any() else np.zeros(cov.shape[0])
        if chosen: gain[chosen] = -1
        k = int(np.argmax(gain)); chosen.append(k); covered |= cov[k]; seq.append(list(chosen))
    return seq

def metrics(seq, cov, pop, wv, vul):
    out = {"covered_pop": [], "covered_vulnerable_pop": [], "coverage_pct": [], "coverage_pct_pop": []}
    for ch in seq:
        c = cov[ch].any(axis=0) if len(ch) else np.zeros(cov.shape[1], bool)
        out["covered_pop"].append(int(round(pop[c].sum()))); out["covered_vulnerable_pop"].append(int(round(pop[c & vul].sum())))
        out["coverage_pct"].append(round(float(wv[c].sum() / wv.sum() * 100), 1)); out["coverage_pct_pop"].append(round(float(pop[c].sum() / pop.sum() * 100), 1))
    return out

def pmedian(D, w, n):
    """p-médiane gloutonne : minimise le temps moyen pondéré (non atteint = 90 min)"""
    Dc = np.minimum(D, CAP); best = np.full(D.shape[1], CAP, np.float32); chosen = []
    for _ in range(n):
        tot = (np.minimum(Dc, best[None, :]) * w[None, :]).sum(axis=1)
        if chosen: tot[chosen] = np.inf
        k = int(np.argmin(tot)); chosen.append(k); best = np.minimum(best, Dc[k])
    # échanges simples pour améliorer
    for _ in range(2):
        improved = False
        for pos in range(len(chosen)):
            others = chosen[:pos] + chosen[pos + 1:]
            base = np.min(Dc[others], axis=0) if others else np.full(D.shape[1], CAP)
            tot = (np.minimum(Dc, base[None, :]) * w[None, :]).sum(axis=1); tot[others] = np.inf
            k = int(np.argmin(tot))
            cur = (np.minimum(Dc[chosen[pos]], base) * w).sum()
            if tot[k] < cur - 1e-6: chosen[pos] = k; improved = True
        if not improved: break
    return chosen

for reg, dr in dem.groupby("region"):
    t0 = time.time()
    sr = sites[sites.region == reg].reset_index(drop=True); dr = dr.reset_index(drop=True)
    D = table(list(zip(sr.lon, sr.lat)), list(zip(dr.lon, dr.lat)))
    pop = dr["pop"].values.astype(float)
    out = f"build/sim/{reg}"; os.makedirs(out, exist_ok=True)
    reach = {}
    for k in range(len(sr)):
        idx = np.nonzero(D[k] <= 60)[0]
        if len(idx): reach[sr.site_id[k]] = {"d": idx.tolist(), "t": [int(math.ceil(D[k, j])) for j in idx]}
    json.dump({"max_minutes": 60, "sites": reach}, open(f"{out}/reach.json", "w"), separators=(",", ":"))
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(r.lon, 4), round(r.lat, 4)]},
               "properties": {"i": k, "pop": int(r["pop"]), "code_commune": r.iso}} for k, r in dr.iterrows()]}, open(f"{out}/demand.geojson", "w"), separators=(",", ":"))
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
               "properties": {"site_id": r.site_id, "class": r["class"], "name": r["name"], "code_commune": r.iso, "commune": r.commune}} for _, r in sr.iterrows()]}, open(f"{out}/sites.geojson", "w"), separators=(",", ":"))
    unreach = float(pop[~(D <= 60).any(axis=0)].sum() / pop.sum() * 100)
    json.dump({"region": reg, "n_sites": len(sr), "n_demand": len(dr), "population": int(pop.sum()), "pct_beyond_60min_of_any_site": round(unreach, 2)},
              open(f"{out}/meta.json", "w"), separators=(",", ":"))
    print(reg, "lieux", len(sr), "points", len(dr), f"{time.time()-t0:.0f}s", "% à plus de 60 min de tout lieu", round(unreach, 2))
