"""Référentiel national : rattache les 1 540 communes officielles (RGPH 2024) aux contours OSM,
puis construit provinces et régions par fusion des communes.
Entrées : raw/rgph/hierarchy.json, raw/osm/admin_{8,9,10}.geojson
Sorties : build/ref_communes.geojson, build/ref_match.csv"""
import csv, json, math, os, re, unicodedata
from collections import defaultdict
from shapely.geometry import shape, Point, mapping, MultiPoint
from shapely.ops import unary_union, voronoi_diagram
from shapely.strtree import STRtree
os.makedirs("build", exist_ok=True)
H = json.load(open("raw/rgph/hierarchy.json"))
nodes = {n["iso"]: n for n in H["nodes"]}
def ll(c):
    x, y = c; return x / 6378137 * 180 / math.pi, math.degrees(2 * math.atan(math.exp(y / 6378137)) - math.pi / 2)
def norm(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(ait|ouled|oulad|beni|bni|sidi|el|al|ad|ed|lal|my|moulay)\b", lambda m: m.group(0)[:2], s)
    return re.sub(r"[^a-z]", "", s)
def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return 0
    if a == b: return 1
    if a in b or b in a: return .9
    import difflib; return difflib.SequenceMatcher(None, a, b).ratio()

com = [n for n in H["nodes"] if n["iso"].count("-") == 3]
pts = {n["iso"]: Point(*ll(n["centroid_3857"])) for n in com}
L = {lvl: json.load(open(f"raw/osm/admin_{lvl}.geojson"))["features"] for lvl in ("8", "9", "10")}
G = {lvl: [shape(f["geometry"]).buffer(0) for f in L[lvl]] for lvl in L}
T = {lvl: STRtree(G[lvl]) for lvl in G}
def contain(lvl, p): return [i for i in T[lvl].query(p) if G[lvl][i].contains(p)]
def oname(f): p = f["properties"]; return p.get("name:fr") or p.get("name") or ""

assign = {}
by_poly = defaultdict(list)
for n in com:
    idx = contain("8", pts[n["iso"]])
    i = idx[0] if idx else min(range(len(G["8"])), key=lambda k: G["8"][k].distance(pts[n["iso"]]))
    by_poly[i].append(n["iso"])

geoms, method = {}, {}
used8 = set()
for i, isos in by_poly.items():
    if len(isos) == 1:
        geoms[isos[0]] = G["8"][i]; method[isos[0]] = "osm8"; used8.add(i); continue
    # 1) niveaux fins (arrondissements)
    fine = {}
    for lvl in ("9", "10"):
        for iso in isos:
            if iso in fine: continue
            c = contain(lvl, pts[iso])
            if c: fine[iso] = (lvl, c[0])
    targets = [fine[i2] for i2 in isos if i2 in fine]
    if len(fine) == len(isos) and len(set(targets)) == len(isos):
        for iso in isos:
            lvl, k = fine[iso]; geoms[iso] = G[lvl][k].intersection(G["8"][i]); method[iso] = "osm" + lvl
        used8.add(i); continue
    # 2) le meilleur nom garde le polygone, les autres cherchent un polygone vide voisin portant leur nom
    best = max(isos, key=lambda iso: sim(nodes[iso]["name"], oname(L["8"][i])))
    geoms[best] = G["8"][i]; method[best] = "osm8"; used8.add(i)
    for iso in isos:
        if iso == best: continue
        geoms[iso] = None; method[iso] = "pending"

empty = [k for k in range(len(G["8"])) if k not in used8]
pending = [iso for iso, m in method.items() if m == "pending"]
for iso in pending:
    p = pts[iso]
    cands = sorted(empty, key=lambda k: G["8"][k].distance(p))[:6]
    scored = [(sim(nodes[iso]["name"], oname(L["8"][k])), -G["8"][k].distance(p), k) for k in cands]
    scored.sort(reverse=True)
    if scored and scored[0][0] >= .75 and -scored[0][1] < .3:
        k = scored[0][2]; geoms[iso] = G["8"][k]; method[iso] = "osm8_nom"; empty.remove(k)

# 3) restants : partage géométrique (Voronoï des centres) du polygone commun
groups = defaultdict(list)
for iso, m in method.items():
    if m == "pending":
        host = next(i for i, isos in by_poly.items() if iso in isos); groups[host].append(iso)
for host, rest in groups.items():
    owner = [iso for iso in by_poly[host] if method.get(iso) == "osm8" and geoms[iso] is G["8"][host]]
    members = rest + owner
    poly = G["8"][host]
    vor = voronoi_diagram(MultiPoint([pts[m] for m in members]), envelope=poly.envelope.buffer(.5))
    for cell in vor.geoms:
        for m in members:
            if cell.contains(pts[m]):
                geoms[m] = cell.intersection(poly); method[m] = "voronoi"

feats, rows = [], []
for n in com:
    iso = n["iso"]; g = geoms[iso]
    prov = n["parent"]; reg = nodes[prov]["parent"]
    feats.append({"type": "Feature", "properties": {"iso": iso, "name": n["name"], "province": prov, "region": reg, "match": method[iso]},
                  "geometry": mapping(g.buffer(0))})
    rows.append({"iso": iso, "name": n["name"], "province": nodes[prov]["name"], "region": nodes[reg]["name"], "match": method[iso]})
json.dump({"type": "FeatureCollection", "features": feats}, open("build/ref_communes.geojson", "w"))
with open("build/ref_match.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
from collections import Counter
print(Counter(method.values())); print("polygones OSM non utilisés", len(empty))
