"""Reduce Natural Earth 1:110m countries (public domain) to the land shown on the
Spanish map. Usage: python geography.py ne_110m_admin_0_countries.geojson
Writes geography.json with rounded rings keyed by ISO code; every country that
the map does not color is stored under "other"."""
from pathlib import Path
import json
import sys

REGIONS = {
    "spain": ["ESP"],
    "mexico": ["MEX", "GTM", "HND", "SLV", "NIC", "CRI", "PAN"],
    "caribbean": ["CUB", "DOM", "PRI", "VEN"],
    "andes": ["COL", "ECU", "PER", "BOL"],
    "plata": ["ARG", "URY", "PRY"],
    "chile": ["CHL"],
    "guinea": ["GNQ"],
    "usa": ["USA"],
}
OWNER = {code: name for name, codes in REGIONS.items() for code in codes}
BOUNDS = (-122, 17, -57, 51)

result = {name: [] for name in [*REGIONS, "other"]}
for feature in json.loads(Path(sys.argv[1]).read_text())["features"]:
    code = feature["properties"]["ADM0_A3"]
    geometry = feature["geometry"]
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    for polygon in polygons:
        ring = [[round(x, 1), round(y, 1)] for x, y in polygon[0]]
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        if max(xs) < BOUNDS[0] or min(xs) > BOUNDS[1] or max(ys) < BOUNDS[2] or min(ys) > BOUNDS[3]:
            continue
        result[OWNER.get(code, "other")].append(ring)
missing = [name for name, rings in result.items() if not rings]
if missing:
    raise SystemExit(f"No outlines for {missing}")
(Path(__file__).resolve().parent / "geography.json").write_text(json.dumps(result, separators=(",", ":")) + "\n")
