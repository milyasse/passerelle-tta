"""Simulateur national, étape B : temps de trajet (OSRM, voiture) entre lieux et points de demande,
puis placement des centres par région (couverture maximale, règles simples, p-médiane).
Sorties : build/sim/<région>/{simulator,reach,pmedian}.json, demand.geojson, sites.geojson"""
import json, os, random, time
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

rng = random.Random(7)
for reg, dr in dem.groupby("region"):
    t0 = time.time()
    sr = sites[sites.region == reg].reset_index(drop=True); dr = dr.reset_index(drop=True)
    D = table(list(zip(sr.lon, sr.lat)), list(zip(dr.lon, dr.lat)))
    pop = dr["pop"].values.astype(float); vul = dr["ivnc_class"].values >= 4
    W = {"population": pop, "ivnc": pop * dr["ivnc"].values / 100}
    # règles simples : grandes villes, chefs-lieux (province puis communes), hasard
    seat = {r.iso: k for k, r in sr.iterrows() if r["class"] == "Siège de commune"}
    cpop = sc.loc[sc.region == reg, ["pop", "province"]].sort_values("pop", ascending=False)
    largest = [seat[i] for i in cpop.index if i in seat]
    capitals_prov = [seat[i] for i in cpop.groupby("province").head(1).index if i in seat]
    capitals = capitals_prov + [k for k in largest[::-1] if k not in capitals_prov]   # puis les sièges des petites communes
    scen = {}
    for T in T_VALUES:
        cov = D <= T; scen[str(T)] = {}
        for wn, wv in W.items():
            seq = greedy(cov, wv, NMAX); m = metrics(seq, cov, pop, wv, vul)
            m["site_ids"] = [[sr.site_id[k] for k in ch] for ch in seq]
            res = {"mclp": m,
                   "largest_towns": metrics([largest[:n] for n in range(1, NMAX + 1)], cov, pop, wv, vul),
                   "capitals": metrics([capitals[:n] for n in range(1, NMAX + 1)], cov, pop, wv, vul)}
            rnd = [metrics([rng.sample(range(len(sr)), min(n, len(sr))) for n in range(1, NMAX + 1)], cov, pop, wv, vul) for _ in range(20)]
            res["random"] = {k: [round(float(np.mean([r[k][i] for r in rnd])), 1) if "pct" in k else int(np.mean([r[k][i] for r in rnd])) for i in range(NMAX)] for k in rnd[0]}
            scen[str(T)][wn] = res
    # p-médiane pour 10 et 20 centres, comparée à la couverture à 15 min
    prow = []
    for wn, wv in W.items():
        for N in (10, 20):
            pm = pmedian(D, wv, N); mc = [list(sr.site_id).index(x) for x in scen["15"][wn]["mclp"]["site_ids"][N - 1]]
            tp = np.min(np.minimum(D[pm], CAP), axis=0); tm = np.min(np.minimum(D[mc], CAP), axis=0)
            both = (tp <= 60) & (tm <= 60)
            prow.append({"weighting": wn, "N": N, "mean_min": round(float(np.average(tp, weights=wv)), 1),
                         "coverage15_pop_pct": round(float(pop[tp <= 15].sum() / pop.sum() * 100), 1),
                         "mclp_mean_min": round(float(np.average(tm, weights=wv)), 1),
                         "mclp_coverage15_pop_pct": round(float(pop[tm <= 15].sum() / pop.sum() * 100), 1),
                         "common_pop_pct": round(float(pop[both].sum() / pop.sum() * 100), 1),
                         "mean_min_common": round(float(np.average(tp[both], weights=wv[both])), 1) if both.any() else None,
                         "mclp_mean_min_common": round(float(np.average(tm[both], weights=wv[both])), 1) if both.any() else None,
                         "shared_with_mclp": len(set(pm) & set(mc)), "site_ids": [sr.site_id[k] for k in pm]})
    # fichiers
    out = f"build/sim/{reg}"; os.makedirs(out, exist_ok=True)
    reach = {}
    for k in range(len(sr)):
        idx = np.nonzero(D[k] <= 60)[0]
        if len(idx): reach[sr.site_id[k]] = {"d": idx.tolist(), "t": [int(np.searchsorted(T_VALUES, D[k, j])) for j in idx]}
    json.dump({"T_values": T_VALUES, "sites": reach}, open(f"{out}/reach.json", "w"), separators=(",", ":"))
    json.dump({"n_max": NMAX, "T_values": T_VALUES, "default": {"T": 15, "weighting": "ivnc", "N": 10}, "scenarios": {"restricted": scen},
               "n_sites": len(sr), "n_demand": len(dr), "population": int(pop.sum())}, open(f"{out}/simulator.json", "w"), separators=(",", ":"))
    json.dump({"rows": prow}, open(f"{out}/pmedian.json", "w"), separators=(",", ":"))
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(r.lon, 4), round(r.lat, 4)]},
               "properties": {"i": k, "pop": int(r["pop"]), "code_commune": r.iso}} for k, r in dr.iterrows()]}, open(f"{out}/demand.geojson", "w"), separators=(",", ":"))
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
               "properties": {"site_id": r.site_id, "class": r["class"], "name": r["name"], "code_commune": r.iso, "commune": r.commune}} for _, r in sr.iterrows()]}, open(f"{out}/sites.geojson", "w"), separators=(",", ":"))
    unreach = float(pop[~np.isfinite(D).any(axis=0)].sum() / pop.sum() * 100)
    print(reg, "lieux", len(sr), "points", len(dr), f"{time.time()-t0:.0f}s", "couverture 10 centres 15 min", scen["15"]["ivnc"]["mclp"]["coverage_pct_pop"][9], "% hors réseau", round(unreach, 2))
