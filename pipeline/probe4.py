"""Sonde 4 : retrouver dans le JavaScript de la plateforme comment la carte construit l'adresse des tuiles."""
import json, os, re, requests
OUT = "probe4"; os.makedirs(OUT, exist_ok=True)
BASE = "https://resultats2024.rgphapps.ma"
log = open(f"{OUT}/log.txt", "w")
def L(*a):
    s = " ".join(str(x) for x in a); print(s); log.write(s + "\n"); log.flush()
s = requests.Session(); s.headers.update({"User-Agent": "Mozilla/5.0", "Referer": BASE + "/"})
html = s.get(BASE + "/superset/dashboard/15/?standalone=true", timeout=60).text
entries = set(re.findall(r'/static/assets/[\w.\-]+\.js', html))
seen, queue, texts = set(), list(entries), {}
while queue and len(seen) < 900:
    u = queue.pop()
    if u in seen: continue
    seen.add(u)
    try: t = s.get(BASE + u, timeout=60).text
    except Exception: continue
    texts[u] = t
    # webpack chunk map: {123:"abcdef0123456789abcd", ...}[e]+".chunk.js" or ".entry.js"
    for m in re.finditer(r'\{(\d+:"[0-9a-f]{20}"(?:,\d+:"[0-9a-f]{20}")+)\}\[\w\]\+"(\.[\w.]+\.js)"', t):
        for cid, h in re.findall(r'(\d+):"([0-9a-f]{20})"', m.group(1)):
            queue.append(f"/static/assets/{cid}.{h}{m.group(2)}")
    for m in re.finditer(r'/static/assets/[\w.\-]+\.js', t): queue.append(m.group(0))
L("js downloaded", len(texts))
keys = ["tilesbis", "map_url", ".pbf", "VectorTile", "MVT", "n2024", "/data/", "all_admin_org", "iso"]
hits = []
for u, t in texts.items():
    for k in ["tilesbis", "map_url", ".pbf", "VectorTile", "n2024", "all_admin_org"]:
        for m in re.finditer(re.escape(k), t):
            hits.append({"file": u, "key": k, "ctx": t[max(0, m.start()-600): m.end()+600]})
L("hits", len(hits), sorted(set((h["file"], h["key"]) for h in hits)))
json.dump(hits[:120], open(f"{OUT}/hits.json", "w"), ensure_ascii=False, indent=1)
L("done")
