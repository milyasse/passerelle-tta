"""Sonde 3 : trouver le format des tuiles vectorielles de contours (tilesbis.rgphapps.ma)."""
import math, os, requests
OUT = "probe3"; os.makedirs(OUT, exist_ok=True)
log = open(f"{OUT}/log.txt", "w")
def L(*a):
    s = " ".join(str(x) for x in a); print(s); log.write(s + "\n"); log.flush()
s = requests.Session(); s.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://resultats2024.rgphapps.ma/", "Origin": "https://resultats2024.rgphapps.ma"})
def tile(lon, lat, z):
    n = 2 ** z; x = int((lon + 180) / 360 * n); y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n); return x, y
T = "https://tilesbis.rgphapps.ma"
prefixes = ["/data/n2024", "/n2024", "/data/n2024/tiles", "/tiles/n2024", "/data/n2024.pbf", "/maps/n2024", "/data/N2024", "/n2024/tiles"]
found = []
for z in [4, 5, 6, 7, 8, 9, 10]:
    x, y = tile(-7.6, 33.5, z)
    for p in prefixes:
        for ext in [".pbf", "", ".mvt", ".vector.pbf", ".png"]:
            u = f"{T}{p}/{z}/{x}/{y}{ext}"
            try:
                r = s.get(u, timeout=30)
                tag = f"{r.status_code} {r.headers.get('content-type')} {len(r.content)}"
                if r.status_code not in (404,): L("HIT?", u, tag)
                if r.ok and len(r.content) > 50:
                    found.append(u); open(f"{OUT}/t_{z}_{x}_{y}{ext or '.bin'}", "wb").write(r.content)
            except Exception as e:
                L("err", u, e)
for u in [T + "/data/n2024.json?", T + "/data/", T + "/data.json", T + "/data/n2024/", T + "/catalog", T + "/health", T + "/index.json", T + "/styles/"]:
    try:
        r = s.get(u, timeout=30); L("GET", u, r.status_code, r.headers.get("content-type"), r.text[:300].replace("\n", " "))
    except Exception as e: L("err", u, e)
L("found", found[:20]); L("done")
