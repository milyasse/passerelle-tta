#!/usr/bin/env bash
# Limites administratives OpenStreetMap du Maroc (et du Sahara), simplifiées par niveau.
set -euo pipefail
mkdir -p raw/osm work
cd work
for area in morocco; do
  curl -sSL -o $area.osm.pbf https://download.geofabrik.de/africa/$area-latest.osm.pbf
done
ls -la
osmium tags-filter morocco.osm.pbf r/boundary=administrative -o admin.osm.pbf --overwrite
osmium export admin.osm.pbf --geometry-types=polygon -f geojsonseq -o admin.geojsonseq --overwrite \
  -a type,id --attributes=type,id
python3 - <<'PY'
import json, collections
cnt = collections.Counter(); out = collections.defaultdict(list)
for line in open("admin.geojsonseq"):
    line = line.strip().lstrip("\x1e")
    if not line: continue
    f = json.loads(line); p = f["properties"]
    lvl = p.get("admin_level")
    if not lvl: continue
    cnt[lvl] += 1
    keep = {k: p.get(k) for k in ("@id", "@type", "admin_level", "name", "name:fr", "name:ar", "name:en", "ref", "ref:ma", "ref:hcp", "official_name", "type", "is_in", "wikidata")}
    out[lvl].append({"type": "Feature", "properties": keep, "geometry": f["geometry"]})
print("niveaux", sorted(cnt.items(), key=lambda x: int(x[0])))
for lvl, feats in out.items():
    json.dump({"type": "FeatureCollection", "features": feats}, open(f"admin_{lvl}.geojson", "w"))
PY
for f in admin_*.geojson; do
  lvl=${f#admin_}; lvl=${lvl%.geojson}
  npx -y mapshaper@0.6.102 "$f" -simplify 8% keep-shapes -o precision=0.00001 "../raw/osm/admin_$lvl.geojson"
done
ls -la ../raw/osm
