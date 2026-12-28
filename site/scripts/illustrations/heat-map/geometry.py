"""Export the real H3 outlines used in the spatial figure to geometry.json.

Run from site/ with the `h3` package installed:
    python scripts/illustrations/heat-map/geometry.py
"""
import json
import math
from pathlib import Path

import h3

Z, X, Y = 12, 656, 1583


def bbox(z, x, y):
    n = 2 ** z
    lat = lambda row: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * row / n))))
    return x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)


def tile_xy(lat, lon):
    """Fractional position inside tile Z/X/Y, with (0, 0) at its top left."""
    n = 2 ** Z
    row = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return (lon + 180) / 360 * n - X, row - Y


def outline(cell, place):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in map(lambda p: place(*tile_xy(*p)), h3.cell_to_boundary(cell))) + "Z"


west, south, east, north = bbox(Z, X, Y)
cells = sorted(h3.polygon_to_cells(h3.LatLngPoly([(south, west), (south, east), (north, east), (north, west)]), 9))
tile = "".join(outline(cell, lambda x, y: (x * 150, y * 150)) for cell in cells)

# One r7 cell with its 49 r9 descendants, scaled to a 120-unit square.
parent = h3.cell_to_parent("8928308280fffff", 7)
points = [tile_xy(*p) for p in h3.cell_to_boundary(parent)]
xs, ys = [p[0] for p in points], [p[1] for p in points]
scale = 106 / max(max(xs) - min(xs), max(ys) - min(ys))
cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
place = lambda x, y: ((x - cx) * scale + 60, (y - cy) * scale + 60)
children = sorted(h3.cell_to_children(parent, 9))
focus = h3.cell_to_center_child(parent, 9)

Path(__file__).with_name("geometry.json").write_text(json.dumps({
    "tile": {"id": f"{Z}/{X}/{Y}", "bbox": [round(v, 3) for v in (west, south, east, north)], "count": len(cells), "path": tile},
    "family": {"parent": outline(parent, place), "children": "".join(outline(c, place) for c in children), "count": len(children),
               "focus": outline(focus, place), "point": [round(v, 1) for v in place(*tile_xy(*h3.cell_to_latlng(focus)))]},
}, indent=1) + "\n")
print(len(cells), "tile cells,", len(children), "children")
