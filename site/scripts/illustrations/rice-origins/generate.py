"""Render the bilingual figures for the essay on the origins of rice farming in
the Yangtze River basin (Volume I, Chapter 5, Section 2 of the China history
column).

    python generate.py /path/to/fonts

The drawing helpers (outlined text, wrapping, overflow checks) come from
../early-pottery; see README.md for the font files and for the sources of each
figure.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import math
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("pottery_figures", HERE.parent / "early-pottery/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/personal/rice-origins"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"evidence": 900, "map": 900, "curve": 820, "water": 960, "scope": 820}

names = "PAPER FRAME INK MUTED BLUE BLUE_BG RED RED_BG GREEN GREEN_BG OCHRE OCHRE_BG CARD SEA LAND FIRE".split()
PAPER, FRAME, INK, MUTED, BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG, OCHRE, OCHRE_BG, CARD, SEA, LAND, FIRE = (getattr(base, n) for n in names)
EARTH, EARTH_DARK, STEM, HUSK, WATER, RIVER = "#dcc7a0", "#8a6f4a", "#7d8a4a", "#d9b25c", "#a9cbd3", "#4f86a0"


class Fonts(base.Fonts):
    """Fall back to one small Fontsource subset for 垱, which the main one lacks."""

    def __init__(self, folder):
        super().__init__(folder)
        self.extra = {}
        for weight in (500, 700):
            font = base.TTFont(Path(folder) / f"noto-sans-sc-77-{weight}-normal.woff2")
            self.extra[weight] = (font.getGlyphSet(), font.getBestCmap(), font["hmtx"])

    def glyph(self, weight, char):
        glyphs, cmap, hmtx = self.extra[weight]
        if ord(char) not in self.faces[weight][2] and ord(char) in cmap:
            name = cmap[ord(char)]
            return name, glyphs, hmtx[name][0]
        return super().glyph(weight, char)


def finish(c, zh):
    c.save("zh" if zh else "en")


def dashed(c, x1, y1, x2, y2, color=MUTED, width=2):
    c.add(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="6 5" stroke-linecap="round"/>')


def rice(c, x, y, s=1.0, wild=False):
    """A rice plant: upright leaves and one drooping head."""
    c.add(f'<path d="M{x:.1f} {y:.1f}q{-4 * s:.1f} {-30 * s:.1f} {-16 * s:.1f} {-46 * s:.1f}M{x:.1f} {y:.1f}q{3 * s:.1f} {-26 * s:.1f} {15 * s:.1f} {-38 * s:.1f}M{x:.1f} {y:.1f}q{-1 * s:.1f} {-40 * s:.1f} {3 * s:.1f} {-58 * s:.1f}q{5 * s:.1f} {-10 * s:.1f} {17 * s:.1f} {-6 * s:.1f}" fill="none" stroke="{STEM}" stroke-width="{2.2 * s:.1f}" stroke-linecap="round"/>')
    grains = ((8, -65), (15, -64), (20, -58)) if wild else ((5, -61), (9, -66), (14, -66), (19, -63), (21, -57), (16, -59), (22, -51))
    for dx, dy in grains:
        c.add(f'<ellipse cx="{x + dx * s:.1f}" cy="{y + dy * s:.1f}" rx="{2.3 * s:.1f}" ry="{3.6 * s:.1f}" fill="{"#a9a86a" if wild else HUSK}" stroke="{EARTH_DARK}" stroke-width=".7"/>')


def flame(c, x, y, s=1.0):
    c.add(f'<path d="M{x} {y}c{-14 * s:.1f} {-6 * s:.1f} {-10 * s:.1f} {-22 * s:.1f} {-2 * s:.1f} {-32 * s:.1f}c{1 * s:.1f} {8 * s:.1f} {7 * s:.1f} {8 * s:.1f} {7 * s:.1f} {-4 * s:.1f}c{10 * s:.1f} {12 * s:.1f} {10 * s:.1f} {32 * s:.1f} {-5 * s:.1f} {36 * s:.1f}Z" fill="{FIRE}" stroke="{RED}" stroke-width="1.2"/>')


# ---------------------------------------------------------------- Figure 1
def scar(c, cx, cy, kind):
    """The lower end of a rice spikelet with its scar, much enlarged."""
    c.add(f'<path d="M{cx - 58} {cy - 62}C{cx - 62} {cy - 14} {cx - 40} {cy + 18} {cx - 22} {cy + 30}H{cx + 22}C{cx + 40} {cy + 18} {cx + 62} {cy - 14} {cx + 58} {cy - 62}Z" fill="{HUSK}" stroke="{EARTH_DARK}" stroke-width="2"/>')
    c.add(f'<path d="M{cx - 34} {cy - 60}C{cx - 34} {cy - 20} {cx - 22} {cy + 8} {cx - 12} {cy + 26}M{cx + 34} {cy - 60}C{cx + 34} {cy - 20} {cx + 22} {cy + 8} {cx + 12} {cy + 26}M{cx} {cy - 60}V{cy + 22}" fill="none" stroke="{EARTH_DARK}" stroke-width="1.3" opacity=".6"/>')
    if kind == "wild":
        c.add(f'<ellipse cx="{cx}" cy="{cy + 34}" rx="25" ry="12" fill="#f3e3b8" stroke="{EARTH_DARK}" stroke-width="2"/><circle cx="{cx}" cy="{cy + 34}" r="4.6" fill="{INK}"/>')
    elif kind == "domestic":
        c.add(f'<path d="M{cx - 24} {cy + 30}l6 9l7 -5l3 10V{cy + 66}l5 -6l4 8l4 -9l5 5V{cy + 44}l5 -8l6 4l5 -10Z" fill="#c99b4a" stroke="{EARTH_DARK}" stroke-width="2" stroke-linejoin="round"/><ellipse cx="{cx + 1}" cy="{cy + 40}" rx="7" ry="4" fill="{INK}"/>')
    else:
        c.add(f'<path d="M{cx - 23} {cy + 30}l5 8l7 -3l5 8l6 -5l6 6l6 -8l6 3l5 -9Z" fill="#c3bf7c" stroke="{EARTH_DARK}" stroke-width="2" stroke-linejoin="round"/><circle cx="{cx}" cy="{cy + 35}" r="3.2" fill="{INK}"/>')


def fan(c, cx, cy, scales, color, bg):
    """A fan shaped bulliform phytolith seen from the side."""
    r, spread = 62, 68
    a0, a1 = math.radians(-90 - spread), math.radians(-90 + spread)
    x0, y0, x1, y1 = cx + r * math.cos(a0), cy + r * math.sin(a0), cx + r * math.cos(a1), cy + r * math.sin(a1)
    c.add(f'<path d="M{x0:.1f} {y0:.1f}A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}Q{cx + 22} {cy - 6} {cx + 13} {cy + 42}Q{cx} {cy + 50} {cx - 13} {cy + 42}Q{cx - 22} {cy - 6} {x0:.1f} {y0:.1f}Z" fill="{bg}" stroke="{color}" stroke-width="2.2"/>')
    step = (a1 - a0) / scales
    for i in range(scales):
        a = a0 + step * (i + .5)
        w = r * step * .5
        px, py = cx + (r - 1) * math.cos(a), cy + (r - 1) * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a)
        ix, iy = cx + (r - 15) * math.cos(a), cy + (r - 15) * math.sin(a)
        c.add(f'<path d="M{px - tx * w:.1f} {py - ty * w:.1f}Q{ix - tx * w * .9:.1f} {iy - ty * w * .9:.1f} {ix:.1f} {iy:.1f}Q{ix + tx * w * .9:.1f} {iy + ty * w * .9:.1f} {px + tx * w:.1f} {py + ty * w:.1f}" fill="none" stroke="{color}" stroke-width="1.7"/>')


def evidence(fonts, zh):
    c = base.Canvas(fonts, "evidence", "判断早期稻作的几种证据" if zh else "Ways of judging early rice",
                    "三种稻谷断口、两种扇形植硅体和一块稻田的结构。" if zh else "Three rice scars, two fan shaped phytoliths, and the parts of a paddy field.")
    c.frame("断口、扇子和田埂" if zh else "Scars, fans, and field ridges",
            "形状为示意，未按比例" if zh else "Shapes are schematic and not to scale.", zh)
    size = 16 if zh else 15
    columns = ([(GREEN, GREEN_BG, "wild", "野生型", "平整光滑，中央有小圆孔", "熟透后自己掉落"),
                (OCHRE, OCHRE_BG, "immature", "未成熟型", "不整齐，没有长长的残枝", "提早收割，容易误判"),
                (RED, RED_BG, "domestic", "驯化型", "粗糙，连着扯断的小枝", "不落粒，靠人打下来")] if zh else
               [(GREEN, GREEN_BG, "wild", "Wild type", "Smooth, with a small round hole", "Fell by itself when ripe"),
                (OCHRE, OCHRE_BG, "immature", "Immature type", "Uneven, without a long torn stub", "Cut early; easily misjudged"),
                (RED, RED_BG, "domestic", "Domesticated type", "Rough, with a torn stub of stalk", "Holds on; must be threshed")])
    for i, (color, bg, kind, head, look, meaning) in enumerate(columns):
        x = 36 + i * 220
        c.box(x, 130, 208, 316, fill=bg, stroke=color)
        c.text(x + 104, 160, head, 20 if zh else 18, 700, color, "middle")
        scar(c, x + 104, 244, kind)
        c.paragraph(x + 104, 346, look, 186, zh, size=size, max_lines=2, leading=1.3, anchor="middle")
        c.paragraph(x + 104, 402, meaning, 186, zh, size=size, weight=700, fill=color, max_lines=2, leading=1.3, anchor="middle")
    # Fan shaped phytoliths.
    top = 462
    c.box(36, top, 318, 406, fill=BLUE_BG, stroke=BLUE)
    c.text(195, top + 32, "稻叶里的扇形植硅体" if zh else "Fan phytoliths in rice leaves", 18 if zh else 17, 700, BLUE, "middle")
    fan(c, 116, top + 142, 6, GREEN, "#f6f8e8")
    fan(c, 274, top + 142, 11, RED, "#fbf0e8")
    for x, a, b, color in ((116, "鳞纹少于九片" if zh else "Under nine scales", "野生稻较常见" if zh else "Common in wild rice", GREEN),
                           (274, "九片以上" if zh else "Nine or more", "栽培稻较常见" if zh else "Common in crops", RED)):
        c.text(x, top + 222, a, size, 700, color, "middle", max_width=152)
        c.text(x, top + 246, b, size - 1, 500, INK, "middle", max_width=152)
    c.text(54, top + 286, "九片以上所占比例" if zh else "Share with nine or more", size, 700, BLUE)
    for i, (label, value, color) in enumerate((("野生稻土壤" if zh else "Wild soils", 17, GREEN), ("栽培稻田" if zh else "Paddy soils", 64, RED))):
        y = top + 300 + i * 30
        c.text(54, y + 16, label, size - 1, 500, INK, max_width=90)
        c.add(f'<rect x="146" y="{y}" width="{value * 2.3:.1f}" height="21" rx="4" fill="{color}"/>')
        c.text(146 + value * 2.3 + 7, y + 16, f"{value}%", 15, 700, color)
    c.text(54, top + 386, "现代土样平均值；缺水也会影响" if zh else "Modern averages; drought also matters", 14, 500, MUTED, max_width=290)
    # Paddy field in section.
    c.box(366, top, 318, 406, fill=CARD, stroke=OCHRE)
    c.text(525, top + 32, "地里留下的稻田" if zh else "A field left in the ground", 18 if zh else 17, 700, OCHRE, "middle")
    g = top + 156
    c.add(f'<path d="M380 {g + 6}H414V{g + 44}Q428 {g + 54} 442 {g + 44}V{g + 6}L456 {g - 24}Q470 {g - 32} 484 {g - 24}L498 {g + 12}H670V{g + 94}H380Z" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="2" stroke-linejoin="round"/>')
    c.add(f'<path d="M415 {g + 16}H441V{g + 44}Q428 {g + 53} 415 {g + 44}Z" fill="{WATER}"/><rect x="497" y="{g + 1}" width="172" height="11" fill="{WATER}"/>')
    c.add(f'<rect x="499" y="{g + 13}" width="170" height="30" fill="#b99c6b"/>')
    for i in range(14):
        c.add(f'<path d="M{506 + i * 11.6:.1f} {g + 20 + (i % 3) * 6}q4 4 7 0" fill="none" stroke="{EARTH_DARK}" stroke-width="1.6"/>')
    for x in (520, 556, 592, 628):
        rice(c, x, g + 12, .92)
    for x, y, n in ((428, g + 34, 1), (470, g - 6, 2), (650, g + 32, 3)):
        c.add(f'<circle cx="{x}" cy="{y}" r="11" fill="{OCHRE}" stroke="{PAPER}" stroke-width="1.5"/>')
        c.text(x, y + 5, str(n), 14, 700, PAPER, "middle")
    notes = (["水沟：引水或排水", "田埂：围住田里的水", "翻过的泥，每克土里有\n五千粒以上的稻植硅体"] if zh else
             ["Ditch: brings or drains water", "Ridge: holds water in the plot", "Turned mud, with over 5,000 rice phytoliths in each gram"])
    y = top + 280
    for i, note in enumerate(notes):
        c.add(f'<circle cx="392" cy="{y - 5}" r="10" fill="{OCHRE}"/>')
        c.text(392, y, str(i + 1), 13, 700, PAPER, "middle")
        y += c.paragraph(410, y, note, 256, zh, size=size, max_lines=2, leading=1.3) * size * 1.3 + 8
    c.text(384, top + 386, "能证明栽培，不能说明是哪种稻" if zh else "Shows cultivation, not the kind of rice", 14, 500, MUTED, max_width=290)
    finish(c, zh)


# ---------------------------------------------------------------- Figure 2
# Plate carree for 109.5 to 123 degrees east and 24.9 to 34.4 degrees north,
# with the vertical scale stretched for latitude about 30 degrees.
LON0, LON1, LAT0, LAT1 = 109.5, 123.0, 24.95, 34.4
MAP_X, MAP_Y, MAP_W = 30, 122, 660
XS = MAP_W / (LON1 - LON0)
YS = XS * 1.15
MAP_H = (LAT1 - LAT0) * YS

# Longitude, latitude (rounded), badge offset, evidence group, names and notes.
SITES = [
    (113.6, 33.6, (24, -14), "scars", ("贾湖", "约9000至8200年"), ("Jiahu", "9,000 to 8,200")),
    (112.2, 32.7, (-24, -14), "scars", ("八里岗", "约8700至8300年"), ("Baligang", "8,700 to 8,300")),
    (120.0, 28.9, (26, 12), "scars", ("湖西", "约9000至8400年"), ("Huxi", "9,000 to 8,400")),
    (120.2, 30.1, (-27, 5), "scars", ("跨湖桥", "约8000至7000年"), ("Kuahuqiao", "8,000 to 7,000")),
    (121.4, 30.0, (24, 16), "scars", ("田螺山、施岙", "约7000年起"), ("Tianluoshan, Shi'ao", "7,000 on")),
    (120.7, 30.75, (30, -8), "scars", ("马家浜", "约6500至5800年"), ("Majiabang", "6,500 to 5,800")),
    (120.6, 30.5, (52, 12), "scars", ("小兜里", "约5800至5300年"), ("Xiaodouli", "5,800 to 5,300")),
    (111.65, 29.68, (-22, 20), "fields", ("城头山", "约6500至6300年"), ("Chengtoushan", "from 6,500")),
    (120.8, 31.4, (22, -20), "fields", ("草鞋山、绰墩", "约6000年"), ("Caoxieshan,\nChuodun", "about 6,000")),
    (120.2, 30.4, (-28, -14), "fields", ("茅山", "约4500年"), ("Maoshan", "about 4,500")),
    (111.5, 25.5, (24, -10), "disputed", ("玉蟾岩", "几枚稻壳"), ("Yuchanyan", "a few husks")),
    (117.1, 28.7, (-22, 18), "disputed", ("吊桶环", "层位年代有矛盾"), ("Diaotonghuan", "dates conflict")),
    (119.95, 29.45, (-27, 6), "disputed", ("上山", "约1.1万年起"), ("Shangshan", "from 11,000")),
    (111.85, 29.8, (6, -28), "disputed", ("彭头山、八十垱、\n李家岗", "约9000至8000年"), ("Pengtoushan, Bashidang,\nLijiagang", "9,000 to 8,000")),
    (118.2, 33.4, (-24, -12), "disputed", ("韩井", "类似稻田，8000多年"), ("Hanjing", "over 8,000")),
]
# These courses and lakes are not in the shared geography file and are sketched.
STREAMS = [
    [(113.3, 32.4), (114.1, 32.35), (115.4, 32.5), (116.5, 32.6), (117.4, 32.95), (118.3, 33.1)],
    [(110.8, 32.7), (111.6, 32.4), (112.1, 32.05), (112.35, 31.3), (112.6, 30.6), (113.5, 30.5), (114.28, 30.57)],
    [(118.5, 29.55), (119.3, 29.5), (119.7, 29.85), (120.2, 30.2), (120.7, 30.35)],
]
ESTUARY = [(120.07, 31.98), (120.6, 32.0), (121.1, 31.78), (121.85, 31.45)]
LAKES = [(112.75, 29.1, 20, 9), (116.3, 29.15, 9, 17), (120.12, 31.2, 14, 14)]
GROUPS = {"scars": GREEN, "fields": BLUE, "disputed": RED}


def project(lon, lat):
    return MAP_X + (lon - LON0) * XS, MAP_Y + (LAT1 - lat) * YS


def line(points, close=False):
    return "M" + "L".join("{:.1f} {:.1f}".format(*project(lon, lat)) for lon, lat in points) + ("Z" if close else "")


def site_map(fonts, zh):
    c = base.Canvas(fonts, "map", "长江与淮河流域的早期稻作遗址" if zh else "Early rice sites in the Yangtze and Huai basins",
                    "标号圆点为遗址，颜色表示证据的种类。" if zh else "Numbered dots mark sites; colour shows the kind of evidence.")
    c.frame("早期稻作遗址与证据种类" if zh else "Early rice sites, by kind of evidence",
            "年代为距今年数，取整；位置为示意" if zh else "Ages in years ago, rounded. Positions are schematic.", zh)
    data = json.loads(base.GEOGRAPHY.read_text())
    c.add(f'<clipPath id="map"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8"/></clipPath><g clip-path="url(#map)">')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" fill="{SEA}"/>')
    for ring in data["land"]:
        c.add(f'<path d="{line(ring, True)}" fill="{LAND}" stroke="{INK}" stroke-width="1.2" stroke-linejoin="round"/>')
    for river in data["rivers"]:
        for part in river["lines"]:
            c.add(f'<path d="{line(part)}" fill="none" stroke="{RIVER}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    c.add(f'<path d="{line(ESTUARY)}" fill="none" stroke="{RIVER}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    for stream in STREAMS:
        c.add(f'<path d="{line(stream)}" fill="none" stroke="{RIVER}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
    for lon, lat, rx, ry in LAKES:
        x, y = project(lon, lat)
        c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx}" ry="{ry}" fill="{WATER}" stroke="{RIVER}" stroke-width="1.2"/>')
    c.add("</g>")
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8" fill="none" stroke="{FRAME}"/>')

    def label(lon, lat, text, size=15, weight=500, fill=MUTED, anchor="middle"):
        c.text(*project(lon, lat), text, size, weight, fill, anchor)

    label(115.95, 30.8, "长江" if zh else "Yangtze", 16, 700, BLUE)
    label(115.3, 32.75, "淮河" if zh else "Huai River", 14, 500, BLUE)
    label(113.35, 31.35, "汉水" if zh else "Han River", 14, 500, BLUE)
    label(113.0, 28.55, "洞庭湖" if zh else "Dongting Lake", 14, 500, BLUE)
    label(116.3, 28.25 if zh else 28.2, "鄱阳湖" if zh else "Poyang Lake", 14, 500, BLUE, "end")
    label(119.72, 31.3, "太湖" if zh else "Lake Tai", 14, 500, BLUE, "end")
    label(110.95, 28.75, "澧阳平原" if zh else "Liyang Plain", 14, 700, EARTH_DARK)
    label(120.95, 29.33, "宁绍平原" if zh else "Ningshao", 14, 700, EARTH_DARK)
    label(122.05, 33.0, "黄海" if zh else "Yellow Sea", 15 if zh else 14)
    label(121.75, 26.9, "东海" if zh else "East China Sea", 15 if zh else 14)

    for number, (lon, lat, (dx, dy), group, _, _) in enumerate(SITES, 1):
        x, y = project(lon, lat)
        color = GROUPS[group]
        c.add(f'<path d="M{x:.1f} {y:.1f}L{x + dx:.1f} {y + dy:.1f}" stroke="{color}" stroke-width="1.8"/>')
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.4" fill="{color}" stroke="{PAPER}" stroke-width="1.2"/>')
        c.add(f'<circle cx="{x + dx:.1f}" cy="{y + dy:.1f}" r="11.5" fill="{color}" stroke="{PAPER}" stroke-width="1.4"/>')
        c.text(x + dx, y + dy + 5.3, str(number), 15, 700, PAPER, "middle")

    heads = {"scars": ("有断口统计", "Scars counted"), "fields": ("有稻田遗迹", "Fields found"), "disputed": ("年代或性质有争议", "Disputed")}
    top = MAP_Y + MAP_H + 22
    numbered = list(enumerate(SITES, 1))
    for (group, words), x, room in zip(heads.items(), (32, 256, 476), (222, 218, 214)):
        color = GROUPS[group]
        c.text(x, top + 10, words[0 if zh else 1], 17, 700, color)
        y = top + 31
        for number, site in [s for s in numbered if s[1][3] == group]:
            name, note = site[4 if zh else 5]
            c.add(f'<circle cx="{x + 9}" cy="{y}" r="9.5" fill="{color}"/>')
            c.text(x + 9, y + 4.5, str(number), 12, 700, PAPER, "middle")
            parts = name.split("\n")
            for i, part in enumerate(parts):
                w = c.text(x + 25, y + 5.5, part, 15 if zh else 14, 700, INK, max_width=room - 25)
                if i < len(parts) - 1:
                    y += 21
            c.text(x + 31 + w, y + 5.5, note, 14 if zh else 13, 500, MUTED, max_width=room - 31 - w)
            y += 24.5
    finish(c, zh)


# ---------------------------------------------------------------- Figure 3
def curve(fonts, zh):
    c = base.Canvas(fonts, "curve", "不落粒的稻所占比例" if zh else "The share of rice that does not shed",
                    "各遗址驯化型小穗轴断口的百分比随年代变化。" if zh else "Percentage of domesticated type spikelet scars at each site through time.")
    c.frame("驯化型断口用了几千年才占多数" if zh else "Thousands of years to a majority",
            "纵轴：驯化型断口占全部断口的百分比" if zh else "Vertical axis: domesticated type scars as a share of all scars.", zh)
    x0, x1, y0, y1 = 84, 672, 142, 560

    def px(age):
        return x0 + (9200 - age) / 5000 * (x1 - x0)

    def py(value):
        return y1 - value / 100 * (y1 - y0)
    # Background bands for the three stages.
    stages = [(9200, 6500, GREEN_BG, GREEN), (6500, 5600, OCHRE_BG, OCHRE), (5600, 4200, RED_BG, RED)]
    for a, b, bg, _ in stages:
        c.add(f'<rect x="{px(a):.1f}" y="{y0 - 6}" width="{px(b) - px(a):.1f}" height="{y1 - y0 + 6}" fill="{bg}" opacity=".7"/>')
    for value in (0, 25, 50, 75, 100):
        c.add(f'<path d="M{x0} {py(value):.1f}H{x1}" stroke="{FRAME}" stroke-width="{2 if value == 0 else 1.2}"/>')
        c.text(x0 - 9, py(value) + 5, f"{value}%", 14, 500, MUTED, "end")
    for age in (9000, 8000, 7000, 6000, 5000):
        c.add(f'<path d="M{px(age):.1f} {y1}v7" stroke="{MUTED}" stroke-width="1.6"/>')
        c.text(px(age), y1 + 25, f"{age:,}" if not zh else str(age), 14, 500, MUTED, "middle")
    c.text(x1, y1 + 47, "距今年数" if zh else "years ago", 14, 500, MUTED, "end")
    # The Lower Yangtze sequence that leads through Tianluoshan.
    lead = [(8700, 8.73), (7500, 20.85), (6750, 28.43), (6150, 36.23)]
    c.add('<path d="M' + "L".join(f"{px(a):.1f} {py(v):.1f}" for a, v in lead) + f'" fill="none" stroke="{GREEN}" stroke-width="2.4" stroke-dasharray="7 6" stroke-linecap="round"/>')
    points = [  # period start and end, value, names, label offset and anchor
        (9000, 8400, 8.73, "湖西 9", "Huxi 9", (0, -14), "middle"),
        (8000, 7000, 20.85, "跨湖桥 21", "Kuahuqiao 21", (4, -14), "end"),
        (7000, 6500, 28.43, "田螺山早期 28", "Tianluoshan, early 28", (8, 24), "start"),
        (6500, 5800, 36.23, "田螺山晚期 36", "Tianluoshan, late 36", (16, 25), "start"),
        (6500, 5800, 97.06, "马家浜 97", "Majiabang 97", (-14, 21), "end"),
        (5800, 5300, 95.51, "小兜里 96", "Xiaodouli 96", (4, 23), "start"),
        (5300, 4600, 85.53, None, None, (0, 0), "middle"),
        (4900, 4300, 89.46, None, None, (0, 0), "middle"),
        (4900, 4300, 86.32, "茅山、玉架山 86至89", "Maoshan, Yujiashan 86 to 89", (44, 25), "end"),
        (4900, 4300, 75.41, "良渚 75", "Liangzhu 75", (0, 23), "middle"),
    ]
    for a, b, value, name_zh, name_en, (dx, dy), anchor in points:
        x, y = px((a + b) / 2), py(value)
        c.add(f'<path d="M{px(a):.1f} {y:.1f}H{px(b):.1f}" stroke="{GREEN}" stroke-width="2" opacity=".55"/><circle cx="{x:.1f}" cy="{y:.1f}" r="6.5" fill="{GREEN}" stroke="{PAPER}" stroke-width="1.6"/>')
        name = name_zh if zh else name_en
        if name:
            c.text(x + dx, y + dy, name, 15 if zh else 14, 700, INK, anchor)
    for a, b, value, name, (dx, dy), anchor in ((9000, 8700, 68.68, "贾湖 69" if zh else "Jiahu 69", (-4, -14), "middle"), (8700, 8300, 66.40, "八里岗 66" if zh else "Baligang 66", (12, 24), "middle")):
        x, y = px((a + b) / 2), py(value)
        c.add(f'<path d="M{px(a):.1f} {y:.1f}H{px(b):.1f}" stroke="{BLUE}" stroke-width="2" opacity=".55"/><circle cx="{x:.1f}" cy="{y:.1f}" r="6.5" fill="{PAPER}" stroke="{BLUE}" stroke-width="2.6"/>')
        c.text(x + dx, y + dy, name, 15 if zh else 14, 700, BLUE, anchor)
    # Stage notes.
    words = ([("缓慢", "两千年里上升\n不到二十个百分点"), ("加快", "小块水田\n开始流行"), ("稳定", "多数稻子\n不再落粒")] if zh else
             [("Slow", "Under twenty points in two thousand years"), ("Faster", "Small paddies spread"), ("Stable", "Most rice no longer sheds")])
    spans = [(48, 290), (350, 152), (514, 158)]
    for (head, text), (x, w), (_, _, bg, color) in zip(words, spans, stages):
        c.box(x, 624, w, 92, fill=bg, stroke=color)
        c.text(x + w / 2, 648, head, 17 if zh else 16, 700, color, "middle")
        c.paragraph(x + w / 2, 672, text, w - 16, zh, size=16 if zh else 14, max_lines=2, leading=1.35, anchor="middle")
    c.add(f'<circle cx="56" cy="742" r="6.5" fill="{GREEN}"/><circle cx="56" cy="770" r="6.5" fill="{PAPER}" stroke="{BLUE}" stroke-width="2.6"/>')
    c.text(72, 747, "长江下游，同一算法；横线为所属时期的长短" if zh else "Lower Yangtze, one method; the bar shows the length of the period", 15 if zh else 14, 500, INK, max_width=600)
    c.text(72, 775, "淮河上游与汉水流域，分类口径不同，只作对照" if zh else "Upper Huai and Han basins, different counting rules, for comparison only", 15 if zh else 14, 500, INK, max_width=600)
    finish(c, zh)


# ---------------------------------------------------------------- Figure 4
def water(fonts, zh):
    c = base.Canvas(fonts, "water", "从沼泽边到沟埂间" if zh else "From the marsh edge to fields between ridges",
                    "四种稻田与控水方式。" if zh else "Four kinds of rice ground and how water was managed in each.")
    c.frame("水怎样一步步受到管理" if zh else "How water came under control",
            "四种做法，各地未必依次走过；未按比例" if zh else "Four ways of growing rice, not a fixed order. Not to scale.", zh)
    rows = ([(GREEN, GREEN_BG, "沼泽边的野生稻", "采集", "水位自己涨落。水退的浅处结籽多，深处结籽少。"),
             (OCHRE, OCHRE_BG, "烧开的芦苇沼泽", "田螺山，约7000至6400年", "放火、翻土、撒种，没有找到引水的沟，海水也会漫进来。"),
             (BLUE, BLUE_BG, "挖出来的小坑田", "草鞋山、绰墩，约6000年", "水口和小沟连着蓄水坑，可以提水，也可以排水。"),
             (RED, RED_BG, "埂与渠围成的大田", "施岙、茅山，约4850至4450年", "田埂兼作道路，水渠和进出水口管住七百到两千平方米的田。")] if zh else
            [(GREEN, GREEN_BG, "Wild rice at the edge", "Gathering", "Water rises and falls by itself. More seed in the shallows, less in deep water."),
             (OCHRE, OCHRE_BG, "Burnt reed marsh", "Tianluoshan, 7,000 to 6,400", "Burn, turn, sow. No supply ditch has been found, and the sea could come in."),
             (BLUE, BLUE_BG, "Small dug basins", "Caoxieshan and Chuodun, 6,000", "Openings and ditches lead to a water pit, to lift water in or drain it out."),
             (RED, RED_BG, "Large ridged fields", "Shi'ao, Maoshan, 4,850 to 4,450", "Ridges double as paths; canals and inlets serve plots of 700 to 2,000 square metres.")])
    h, gap = 196, 9
    for i, (color, bg, head, place, text) in enumerate(rows):
        y = 128 + i * (h + gap)
        c.box(36, y, 648, h, fill=bg, stroke=color)
        c.add(f'<circle cx="60" cy="{y + 24}" r="13" fill="{color}"/>')
        c.text(60, y + 29.5, str(i + 1), 16, 700, PAPER, "middle")
        tx = 440
        c.text(tx, y + 38, head, 19 if zh else 17, 700, color, max_width=236)
        c.text(tx, y + 62, place, 14 if zh else 13, 500, MUTED, max_width=236)
        c.paragraph(tx, y + 92, text, 230, zh, size=16 if zh else 15, max_lines=4, leading=1.4)
        if i == 0:
            c.add(f'<rect x="190" y="{y + 120}" width="230" height="50" fill="{WATER}"/>')
            c.add(f'<path d="M86 {y + 176}V{y + 92}L150 {y + 98}C220 {y + 108} 260 {y + 160} 420 {y + 160}V{y + 176}Z" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.8" stroke-linejoin="round"/>')
            dashed(c, 164, y + 100, 418, y + 100, RIVER)
            dashed(c, 262, y + 142, 418, y + 142, RIVER)
            for x, gy, few in ((196, y + 113, False), (222, y + 124, False), (250, y + 138, False), (284, y + 149, True), (312, y + 154, True)):
                rice(c, x, gy, 1.0 if not few else 1.25, wild=few)
            c.text(414, y + 94, "高水位" if zh else "High water", 13, 500, BLUE, "end")
            c.text(414, y + 137, "低水位" if zh else "Low water", 13, 700, BLUE, "end")
            c.text(100, y + 84, "岸" if zh else "Bank", 14, 500, EARTH_DARK)
        elif i == 1:
            g = y + 142
            c.add(f'<path d="M60 {g}H424V{y + 178}H60Z" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.8"/><rect x="61" y="{g - 7}" width="362" height="8" fill="{WATER}"/>')
            for x in (82, 96, 112, 130):
                c.add(f'<path d="M{x} {g}V{g - 74}M{x} {g - 40}q10 -6 14 -16M{x} {g - 24}q-9 -6 -12 -14" stroke="#9b8a4e" stroke-width="2.4" fill="none" stroke-linecap="round"/><path d="M{x} {g - 72}q1 -12 9 -18M{x} {g - 72}q-1 -12 4 -22M{x} {g - 72}q4 -8 12 -10M{x} {g - 70}q6 -4 12 -3" stroke="#a58a5c" stroke-width="2.6" fill="none" stroke-linecap="round"/>')
            for x, s in ((146, .9), (166, 1.15), (186, .8)):
                flame(c, x, g - 2, s)
            for k in range(8):
                c.add(f'<path d="M{216 + k * 26} {g + 12 + (k % 2) * 8}q7 -9 14 0" fill="none" stroke="{EARTH_DARK}" stroke-width="2"/>')
            # A bone spade on a wooden handle.
            c.add(f'<path d="M236 {g - 88}L226 {g - 30}" stroke="{EARTH_DARK}" stroke-width="5" stroke-linecap="round"/><path d="M219 {g - 38}L237 {g - 35}L232 {g + 4}Q222 {g + 9} 214 {g + 1}Z" fill="#fffaf0" stroke="{EARTH_DARK}" stroke-width="1.8"/>')
            for x in (274, 312, 350, 392):
                rice(c, x, g, .95)
            for x in (294, 332, 372):
                c.add(f'<path d="M{x} {g}q-3 -14 -10 -20M{x} {g}q3 -16 9 -22M{x} {g}v-26" stroke="{GREEN}" stroke-width="2" fill="none" stroke-linecap="round"/>')
            for x, word in ((160, "放火" if zh else "Burn"), (236, "翻土" if zh else "Dig"), (340, "稻与杂草" if zh else "Rice and weeds")):
                c.text(x, y + 38 if x != 340 else y + 60, word, 14, 700, OCHRE, "middle")
        elif i == 2:
            c.add(f'<rect x="84" y="{y + 42}" width="338" height="142" rx="12" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.6"/>')
            c.add(f'<path d="M150 {y + 76}H264M264 {y + 76}V{y + 148}M140 {y + 144}H264M220 {y + 110}H360" fill="none" stroke="{RIVER}" stroke-width="7" stroke-linecap="round"/>')
            for bx, by, bw, bh in ((100, 56, 58, 38), (184, 58, 50, 32), (246, 54, 42, 36), (98, 126, 66, 42), (186, 130, 48, 38), (248, 132, 44, 36), (180, 98, 44, 24)):
                c.add(f'<rect x="{bx}" y="{y + by}" width="{bw}" height="{bh}" rx="11" fill="{WATER}" stroke="{EARTH_DARK}" stroke-width="2"/>')
                for k in range(int(bw // 17)):
                    c.add(f'<path d="M{bx + 11 + k * 17} {y + by + bh / 2 + 7}q-2 -8 -5 -12M{bx + 11 + k * 17} {y + by + bh / 2 + 7}q2 -8 5 -12M{bx + 11 + k * 17} {y + by + bh / 2 + 7}v-14" stroke="{GREEN}" stroke-width="1.8" fill="none" stroke-linecap="round"/>')
            c.add(f'<circle cx="368" cy="{y + 110}" r="29" fill="{RIVER}" stroke="{EARTH_DARK}" stroke-width="2.4"/><circle cx="368" cy="{y + 110}" r="17" fill="{BLUE}"/>')
            c.text(368, y + 160, "蓄水坑" if zh else "Water pit", 14, 700, INK, "middle")
            c.arrow(334, y + 94, 302, y + 82, PAPER, 2.6)
        else:
            c.add(f'<rect x="84" y="{y + 42}" width="338" height="142" rx="6" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.6"/>')
            for by in (47, 167):
                c.add(f'<rect x="86" y="{y + by}" width="334" height="12" fill="{RIVER}"/>')
            for bx, bw in ((94, 98), (202, 106), (318, 94)):
                for by in (66, 118):
                    c.add(f'<rect x="{bx}" y="{y + by}" width="{bw}" height="42" fill="{WATER}" stroke="{EARTH_DARK}" stroke-width="1.6"/>')
                    for k in range(int(bw // 15)):
                        for r in (0, 1):
                            c.add(f'<path d="M{bx + 9 + k * 15} {y + by + 19 + r * 18}q-2 -6 -4 -9M{bx + 9 + k * 15} {y + by + 19 + r * 18}q2 -6 4 -9M{bx + 9 + k * 15} {y + by + 19 + r * 18}v-11" stroke="{GREEN}" stroke-width="1.5" fill="none" stroke-linecap="round"/>')
                c.add(f'<rect x="{bx + bw / 2 - 5}" y="{y + 57}" width="10" height="11" fill="{RIVER}"/><rect x="{bx + bw / 2 - 5}" y="{y + 158}" width="10" height="11" fill="{RIVER}"/>')
            c.text(253, y + 32, "上下为水渠，中间为田埂与进出水口" if zh else "Canals above and below, ridges between", 13, 500, MUTED, "middle", max_width=340)
    finish(c, zh)


# ---------------------------------------------------------------- Figure 5
def millet(c, x, y, s=1.0):
    c.add(f'<path d="M{x} {y}V{y - 44 * s:.1f}q1 {-12 * s:.1f} {11 * s:.1f} {-12 * s:.1f}M{x} {y - 12 * s:.1f}q{-12 * s:.1f} {-4 * s:.1f} {-15 * s:.1f} {-16 * s:.1f}M{x} {y - 22 * s:.1f}q{11 * s:.1f} {-3 * s:.1f} {14 * s:.1f} {-13 * s:.1f}" fill="none" stroke="{STEM}" stroke-width="{2.3 * s:.1f}" stroke-linecap="round"/>')
    c.add(f'<path d="M{x + 5 * s:.1f} {y - 57 * s:.1f}q{14 * s:.1f} {-3 * s:.1f} {15 * s:.1f} {15 * s:.1f}" fill="none" stroke="#c9822f" stroke-width="{7 * s:.1f}" stroke-linecap="round"/>')


def scope(fonts, zh):
    c = base.Canvas(fonts, "scope", "北方旱作与南方水田" if zh else "Dry farming in the north, wet fields in the south",
                    "上方对照两条农业路径，下方为留给后文的内容。" if zh else "Two farming paths compared, with subjects left for later sections below.")
    c.frame("两条路，讲到水田为止" if zh else "Two paths; this section stops at the paddy",
            "实线：已讲的内容。虚线：留给后文" if zh else "Solid frames: covered so far. Dashed frames: left for later.", zh)
    size = 17 if zh else 15
    cols = ([(36, OCHRE, OCHRE_BG, "第一节：黄河流域", [("地方", "黄土坡脚和阶地"), ("水", "夏雨渗进土里"), ("作物", "粟和黍"), ("起步", "年年回到同一片草丛")]),
             (366, BLUE, BLUE_BG, "第二节：长江流域", [("地方", "湖沼和河湾的水边"), ("水", "水位涨落，要沟和埂"), ("作物", "粳稻"), ("起步", "找水会退去的浅滩")])] if zh else
            [(36, OCHRE, OCHRE_BG, "Section 1: Yellow River", [("Place", "Loess foothills and terraces"), ("Water", "Summer rain soaks in"), ("Crops", "Foxtail and broomcorn"), ("Start", "Return to the same stand")]),
             (366, BLUE, BLUE_BG, "Section 2: Yangtze", [("Place", "Lake shores and river bends"), ("Water", "Rises and falls; needs ditches"), ("Crops", "Japonica rice"), ("Start", "Shallows where water falls")])])
    for x, color, bg, head, rows in cols:
        c.box(x, 130, 318, 396, fill=bg, stroke=color)
        c.text(x + 159, 162, head, 20 if zh else 18, 700, color, "middle")
        if color == OCHRE:
            c.add(f'<path d="M{x + 20} 254C{x + 90} 256 {x + 150} 286 {x + 298} 290V312H{x + 20}Z" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.8" stroke-linejoin="round"/>')
            for dx, gy in ((60, 256), (108, 264), (156, 276), (204, 284), (252, 288)):
                millet(c, x + dx, gy, .95)
            for dx in (40, 90, 140, 190, 240, 284):
                c.add(f'<path d="M{x + dx} 184l-5 13" stroke="{RIVER}" stroke-width="2.4" stroke-linecap="round"/>')
        else:
            c.add(f'<path d="M{x + 20} 262H{x + 58}L{x + 66} 250Q{x + 76} 246 {x + 86} 250L{x + 94} 284H{x + 224}L{x + 232} 250Q{x + 242} 246 {x + 252} 250L{x + 260} 262H{x + 298}V312H{x + 20}Z" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.8" stroke-linejoin="round"/>')
            c.add(f'<path d="M{x + 90} 268H{x + 228}L{x + 224} 284H{x + 94}Z" fill="{WATER}"/>')
            for dx in (114, 144, 174, 204):
                rice(c, x + dx, 284, 1.15)
        for i, (key, value) in enumerate(rows):
            y = 326 + i * 48
            c.box(x + 16, y, 286, 40, fill=CARD, stroke=color, rx=8)
            c.text(x + 30, y + 26, key, 15, 700, color, max_width=52)
            c.text(x + 80, y + 26, value, size, 500, INK, max_width=218)
    dashed(c, 525, 532, 525, 552)
    dashed(c, 134, 552, 586, 552)
    boxes = ([("第三节", "猪、狗\n与其他动物"), ("第四节", "稻、坚果、鱼和\n猎物怎样搭配"), ("第五节", "人口与定居方式")] if zh else
             [("Section 3", "Pigs, dogs, and other animals"), ("Section 4", "How rice, nuts, fish, and game were combined"), ("Section 5", "Population and ways of settling")])
    for i, (head, text) in enumerate(boxes):
        x = 36 + i * 226
        dashed(c, x + 98, 552, x + 98, 570)
        c.box(x, 572, 196, 114, fill=PAPER, stroke=MUTED, dash=True)
        c.text(x + 98, 602, head, 18 if zh else 16, 700, BLUE, "middle")
        c.centered(x, 608, 196, 74, text, zh, size=17 if zh else 15, max_lines=3)
    c.box(120, 712, 480, 72, fill=PAPER, stroke=MUTED, dash=True)
    c.text(360, 740, "第六章" if zh else "Chapter 6", 18 if zh else 16, 700, BLUE, "middle")
    c.text(360, 767, "成形的村子与各地的文化传统" if zh else "Established villages and regional cultural traditions", 17 if zh else 15, 500, INK, "middle", max_width=456)
    dashed(c, 360, 690, 360, 708)
    finish(c, zh)


def main():
    fonts = Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (evidence, site_map, curve, water, scope):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
