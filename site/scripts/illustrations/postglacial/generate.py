"""Render the bilingual figures for the essay on environmental change after the
Last Glacial Maximum (Volume I, Chapter 4, Section 1 of the China history column).

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the Fontsource Noto Sans SC 5.3.1 files
noto-sans-sc-chinese-simplified-500-normal.woff2 and
noto-sans-sc-chinese-simplified-700-normal.woff2 (see README.md).
Requires fonttools and brotli.
"""
from pathlib import Path
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/postglacial-environment"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#4f6b3a", "#e6ecd9"
CARD, SAND, SEA, LAND = "#fffaf0", "#ecd9a8", "#d6e6e8", "#e9e0cb"
WIDTH = 720

# Fixed heights keep both language versions the same size in the article markup.
HEIGHTS = {"coastlines": 800, "climate-swings": 640, "north-south": 740, "comparisons": 700, "causal-chain": 840}


class Fonts:
    def __init__(self, folder):
        self.faces = {}
        for weight in (500, 700):
            font = TTFont(Path(folder) / f"noto-sans-sc-chinese-simplified-{weight}-normal.woff2")
            self.faces[weight] = (font, font.getGlyphSet(), font.getBestCmap(), font["hmtx"])

    def glyph(self, weight, char):
        font, glyphs, cmap, hmtx = self.faces[weight]
        if ord(char) not in cmap:
            raise SystemExit(f"Missing glyph {char!r} (U+{ord(char):04X}) at weight {weight}")
        name = cmap[ord(char)]
        return name, glyphs, hmtx[name][0]

    def width(self, text, size, weight):
        return sum(self.glyph(weight, c)[2] for c in text) * size / 1000


class Canvas:
    def __init__(self, fonts, name, title, desc):
        self.fonts, self.name, self.title, self.desc = fonts, name, title, desc
        self.height = HEIGHTS[name]
        self.defs, self.body = {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size=19, weight=500, fill=INK, anchor="start", max_width=None):
        width = self.fonts.width(text, size, weight)
        if max_width is not None and width > max_width + 0.5:
            raise SystemExit(f"{self.name}: text too wide ({width:.0f} > {max_width:.0f}): {text}")
        if anchor != "start":
            x -= width / 2 if anchor == "middle" else width
        if x < 16 or x + width > WIDTH - 16:
            raise SystemExit(f"{self.name}: text leaves the frame: {text}")
        uses, advance = [], 0
        for char in text:
            name, glyphs, adv = self.fonts.glyph(weight, char)
            key = f"g{weight}_{ord(char):x}"
            if char != " ":
                if key not in self.defs:
                    pen = SVGPathPen(glyphs)
                    glyphs[name].draw(pen)
                    self.defs[key] = pen.getCommands()
                if self.defs[key]:
                    uses.append(f'<use href="#{key}" x="{advance:.1f}"/>')
            advance += adv
        scale = size / 1000
        self.add(f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({scale:.4f} {-scale:.4f})">{"".join(uses)}</g>')

    def wrap(self, text, size, weight, width, zh):
        lines = []
        for part in text.split("\n"):
            line = ""
            tokens = list(part) if zh else part.split(" ")
            joiner = "" if zh else " "
            for token in tokens:
                trial = token if not line else line + joiner + token
                if self.fonts.width(trial, size, weight) <= width:
                    line = trial
                elif zh and token in "，。、：；）":
                    line = trial
                else:
                    lines.append(line)
                    line = token
            if line:
                lines.append(line)
        return lines

    def paragraph(self, x, y, text, width, zh, size=18, weight=500, fill=INK, leading=1.4, max_lines=None, anchor="start"):
        lines = self.wrap(text, size, weight, width, zh)
        if max_lines is not None and len(lines) > max_lines:
            raise SystemExit(f"{self.name}: {len(lines)} lines > {max_lines}: {text}")
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, weight, fill, anchor, max_width=width + 12)
        return len(lines)

    def centered(self, x, y, w, h, text, zh, size=18, weight=500, fill=INK, max_lines=3):
        lines = self.wrap(text, size, weight, w - 24, zh)
        if len(lines) > max_lines:
            raise SystemExit(f"{self.name}: too many lines in box: {text}")
        leading = size * 1.3
        if len(lines) * leading > h - 8:
            raise SystemExit(f"{self.name}: box too short for: {text}")
        first = y + h / 2 - (len(lines) - 1) * leading / 2 + size * 0.36
        for i, line in enumerate(lines):
            self.text(x + w / 2, first + i * leading, line, size, weight, fill, "middle", max_width=w - 12)

    def frame(self, heading, subtitle, zh):
        self.add(f'<rect x="0" y="0" width="{WIDTH}" height="{self.height}" rx="16" fill="{PAPER}" stroke="none"/>')
        self.add(f'<rect x="14" y="14" width="{WIDTH - 28}" height="{self.height - 28}" rx="9" fill="none" stroke="{FRAME}"/>')
        self.text(36, 64, heading, 28 if zh else 26, 700, max_width=648)
        self.paragraph(36, 96, subtitle, 648, zh, size=17, fill=MUTED, max_lines=1)
        self.add(f'<path d="M34 114H686" fill="none" stroke="{FRAME}" stroke-width="2" stroke-linecap="round"/>')

    def box(self, x, y, w, h, fill=CARD, stroke=FRAME, rx=10, dash=False):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}"{extra}/>')

    def arrow(self, x1, y1, x2, y2, color=INK, width=2.5):
        self.add(f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>')
        if x1 == x2:
            d = 1 if y2 > y1 else -1
            self.add(f'<path d="M{x2 - 7} {y2 - 9 * d}L{x2} {y2}L{x2 + 7} {y2 - 9 * d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')
        else:
            d = 1 if x2 > x1 else -1
            self.add(f'<path d="M{x2 - 9 * d} {y2 - 7}L{x2} {y2}L{x2 - 9 * d} {y2 + 7}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')

    def save(self, lang):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img"><title>{self.title}</title><desc>{self.desc}</desc>\n'
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{self.name}-{lang}.svg").write_text(svg)


# Map projection for the coastline figure: plate carree with the vertical scale
# stretched for latitude about 31 degrees north. Coordinates are rounded modern
# geography, enough for a schematic; they are not survey data.
LON0, LAT0, XS, YS, MAP_TOP = 112.0, 41.5, 28.0, 32.7, 125


def project(lon, lat):
    return 38 + (lon - LON0) * XS, MAP_TOP + (LAT0 - lat) * YS


def path(points, close=True):
    xy = [project(*p) for p in points]
    d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in xy)
    return d + ("Z" if close else "")


MAINLAND = [
    (111, 42.5), (130.6, 42.5), (129.8, 41.0), (129.4, 40.7), (128.4, 40.0), (127.5, 39.4), (127.4, 39.2),
    (128.4, 38.6), (128.9, 37.8), (129.4, 37.1), (129.5, 36.4), (129.4, 35.6), (129.1, 35.1), (128.7, 35.0),
    (128.0, 34.8), (127.2, 34.6), (126.4, 34.5), (126.3, 35.0), (126.5, 35.8), (126.2, 36.5), (126.6, 37.0),
    (126.6, 37.5), (125.7, 37.95), (125.0, 37.85), (125.3, 38.7), (124.7, 39.6), (124.3, 39.9), (123.2, 39.7),
    (122.3, 39.4), (121.6, 38.9), (121.2, 38.75), (121.5, 39.5), (121.9, 40.3), (122.2, 40.7), (121.5, 40.9),
    (120.7, 40.6), (119.8, 40.0), (119.2, 39.5), (118.4, 39.2), (117.7, 38.9), (117.6, 38.4), (118.1, 38.1),
    (118.9, 37.8), (119.2, 37.2), (119.8, 37.15), (120.3, 37.6), (120.8, 37.8), (121.6, 37.5), (122.5, 37.4),
    (122.6, 37.0), (121.9, 36.9), (121.0, 36.5), (120.4, 36.05), (119.6, 35.5), (119.3, 34.8), (120.0, 34.3),
    (120.6, 33.4), (120.9, 32.6), (121.5, 32.1), (121.9, 31.7), (121.9, 31.0), (121.5, 30.85), (121.0, 30.6),
    (121.5, 30.0), (122.0, 29.8), (121.9, 29.2), (121.6, 28.6), (121.2, 28.1), (120.8, 27.6), (120.3, 27.0),
    (119.7, 26.4), (119.6, 25.7), (119.1, 25.2), (118.6, 24.6), (118.0, 24.4), (117.5, 23.9), (116.9, 23.4),
    (116.5, 23.0), (115.6, 22.8), (114.8, 22.6), (114.2, 22.4), (113.6, 22.2), (113.2, 22.0), (112.5, 21.6),
    (112, 21.0), (111, 21.0),
]
TAIWAN = [(121.5, 25.3), (122.0, 25.0), (121.85, 24.5), (121.6, 23.9), (121.4, 23.2), (120.9, 22.3), (120.75, 21.95),
          (120.6, 22.4), (120.2, 22.8), (120.1, 23.5), (120.3, 24.2), (120.7, 24.7), (121.1, 25.1)]
KYUSHU = [(129.7, 33.4), (130.4, 33.9), (130.9, 33.95), (131.6, 33.6), (131.9, 32.9), (131.4, 31.4), (130.7, 31.0),
          (130.2, 31.4), (130.3, 32.2), (129.8, 32.6), (129.6, 33.1)]
HONSHU = [(130.95, 34.05), (131.5, 34.6), (132.5, 35.3), (133.5, 35.5), (135.2, 35.6), (135.2, 34.6), (134.0, 34.6),
          (133.0, 34.3), (132.2, 34.2), (131.3, 34.0)]
SHIKOKU = [(132.4, 33.9), (133.5, 34.2), (134.6, 34.2), (134.7, 33.8), (134.2, 33.3), (133.0, 32.8), (132.6, 33.0), (132.4, 33.5)]
# Approximate shoreline at a sea level about 120 metres lower, following the
# outer shelf; Taiwan joins the mainland and a narrow channel stays open west of Kyushu.
GLACIAL_COAST = [(118.8, 21.6), (119.6, 21.9), (120.4, 21.7), (121.0, 21.9), (121.5, 22.8), (121.75, 23.6), (122.0, 24.4),
                 (122.3, 25.0), (123.2, 25.6), (124.3, 26.5), (125.3, 27.4), (126.2, 28.4), (127.0, 29.4), (127.8, 30.5),
                 (128.4, 31.4), (128.8, 32.2), (128.9, 33.0), (129.0, 34.2), (129.1, 35.1)]
YELLOW_OLD = [(118.9, 37.8), (120.0, 38.1), (121.0, 38.3), (122.5, 37.0), (123.5, 35.5), (124.5, 34.0), (125.3, 32.5),
              (126.3, 31.0), (127.2, 30.0)]
YANGTZE_OLD = [(121.9, 31.4), (123.0, 30.9), (124.5, 30.3), (125.8, 29.4), (126.4, 28.7)]
YELLOW_NOW = [(112.0, 34.7), (113.6, 34.9), (115.0, 35.4), (116.2, 36.0), (117.2, 36.7), (118.2, 37.4), (118.9, 37.8)]
YANGTZE_NOW = [(112.0, 30.3), (113.2, 29.9), (114.3, 30.6), (115.4, 29.9), (116.4, 29.8), (117.5, 30.7), (118.6, 31.7),
               (119.5, 32.2), (120.4, 31.9), (121.9, 31.4)]


def coastlines(fonts, zh):
    c = Canvas(fonts, "coastlines", "末次冰盛期与今天的东亚海岸" if zh else "East Asian coasts at the glacial maximum and today",
               "浅色陆架在末次冰盛期露出水面，此后被海水淹没。" if zh else "The pale shelf was dry land at the Last Glacial Maximum and later flooded.")
    c.frame("末次冰盛期与今天的东亚海岸" if zh else "East Asian coasts, glacial maximum and today",
            "冰盛期海面比今天低一百二十米以上，岸线与古河道均为示意" if zh else "Sea level was over 120 metres lower. Shorelines and old rivers are schematic.", zh)
    c.add(f'<clipPath id="map"><rect x="30" y="122" width="660" height="656" rx="8"/></clipPath>')
    c.add('<g clip-path="url(#map)">')
    c.add(f'<rect x="30" y="122" width="660" height="656" fill="{SEA}"/>')
    korea_west = [(126.4, 34.5), (126.3, 35.0), (126.5, 35.8), (126.2, 36.5), (126.6, 37.0), (126.6, 37.5), (125.7, 37.95),
                  (125.0, 37.85), (125.3, 38.7), (124.7, 39.6), (124.3, 39.9)]
    exposed = [(112, 21.0)] + GLACIAL_COAST + [(128.7, 35.0), (127.2, 34.6)] + korea_west + [(124.3, 41.5), (112, 41.5)]
    c.add(f'<path d="{path(exposed)}" fill="{SAND}"/>')
    for shape in (MAINLAND, TAIWAN, KYUSHU, HONSHU, SHIKOKU):
        c.add(f'<path d="{path(shape)}" fill="{LAND}" stroke="{INK}" stroke-width="1.6" stroke-linejoin="round"/>')
    for river in (YELLOW_NOW, YANGTZE_NOW):
        c.add(f'<path d="{path(river, False)}" fill="none" stroke="#4f86a0" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    for river in (YELLOW_OLD, YANGTZE_OLD):
        c.add(f'<path d="{path(river, False)}" fill="none" stroke="#4f86a0" stroke-width="2.4" stroke-dasharray="7 6" stroke-linecap="round" stroke-linejoin="round"/>')
    c.add(f'<path d="{path(GLACIAL_COAST, False)}" fill="none" stroke="{RED}" stroke-width="2.6" stroke-dasharray="9 6" stroke-linecap="round"/>')
    c.add("</g>")
    c.add(f'<rect x="30" y="122" width="660" height="656" rx="8" fill="none" stroke="{FRAME}"/>')

    def label(lon, lat, text, size=19, weight=700, fill=INK, anchor="middle"):
        x, y = project(lon, lat)
        c.text(x, y, text, size, weight, fill, anchor)

    if zh:
        label(116.6, 38.4, "华北平原")
        label(118.6, 36.4, "山东")
        label(127.6, 36.6, "朝鲜半岛", 18)
        label(115.2, 30.9, "长江", 18, 500, BLUE)
        label(114.0, 35.9, "黄河", 18, 500, BLUE)
        label(120.4, 39.0, "渤海", 18, 500, MUTED)
        label(121.3, 35.0, "黄海", 18, 500, MUTED)
        label(123.6, 28.0, "东海", 18, 500, MUTED)
        label(124.3, 33.6, "古黄河", 17, 500, BLUE, "end")
        label(124.2, 31.5, "古长江", 17, 500, BLUE)
        label(122.4, 22.6, "台湾", 18, 700, INK, "start")
        label(132.4, 31.6, "九州", 18)
        label(132.2, 39.0, "日本海", 18, 500, MUTED)
        label(129.0, 27.4, "太平洋", 18, 500, MUTED)
        label(117.7, 25.5, "福建", 18)
    else:
        label(116.6, 38.4, "North China Plain", 17)
        label(118.6, 36.4, "Shandong")
        label(127.6, 36.6, "Korea", 18)
        label(115.2, 30.9, "Yangtze", 17, 500, BLUE)
        label(114.0, 35.9, "Yellow River", 17, 500, BLUE)
        label(120.4, 39.0, "Bohai", 17, 500, MUTED)
        label(121.3, 35.0, "Yellow Sea", 17, 500, MUTED)
        label(123.6, 28.0, "East China Sea", 16, 500, MUTED)
        label(124.3, 33.6, "Old Yellow River", 15, 500, BLUE, "end")
        label(124.2, 31.5, "Old Yangtze", 15, 500, BLUE)
        label(122.4, 22.6, "Taiwan", 18, 700, INK, "start")
        label(132.4, 31.6, "Kyushu", 17)
        label(132.2, 39.0, "Sea of Japan", 16, 500, MUTED)
        label(129.0, 27.4, "Pacific Ocean", 17, 500, MUTED)
        label(117.7, 25.5, "Fujian", 17)

    lx, ly, lw, lh = 450, 640, 230, 126
    c.box(lx, ly, lw, lh, fill=CARD, stroke=FRAME, rx=8)
    rows = [
        ("line", "今天的海岸" if zh else "Coast today"),
        ("dash", "冰盛期海岸" if zh else "Glacial coast"),
        ("sand", "露出的陆架" if zh else "Exposed shelf"),
        ("river", "古河道" if zh else "Former rivers"),
    ]
    for i, (kind, text) in enumerate(rows):
        y = ly + 24 + i * 27
        if kind == "line":
            c.add(f'<path d="M{lx + 14} {y}H{lx + 54}" stroke="{INK}" stroke-width="2" fill="none"/>')
        elif kind == "dash":
            c.add(f'<path d="M{lx + 14} {y}H{lx + 54}" stroke="{RED}" stroke-width="2.6" stroke-dasharray="9 6" fill="none"/>')
        elif kind == "sand":
            c.add(f'<rect x="{lx + 14}" y="{y - 8}" width="40" height="16" fill="{SAND}" stroke="{FRAME}"/>')
        else:
            c.add(f'<path d="M{lx + 14} {y}H{lx + 54}" stroke="#4f86a0" stroke-width="2.4" stroke-dasharray="7 6" fill="none"/>')
        c.text(lx + 66, y + 6, text, 17, 500, INK, max_width=lw - 76)
    c.save("zh" if zh else "en")


def climate_swings(fonts, zh):
    c = Canvas(fonts, "climate-swings", "冰消期的季风与海平面示意" if zh else "Monsoon and sea level during deglaciation",
               "季风示意曲线与全球海平面示意线。" if zh else "Schematic monsoon curve and global sea level line.")
    c.frame("冰消期：季风反复跳变，海面持续上升" if zh else "Deglaciation: a jumping monsoon, a rising sea",
            "按葫芦洞等石笋记录与已发表海平面重建绘制的示意图" if zh else "Schematic, after Hulu and other stalagmites and published sea level studies", zh)
    x0, x1, t0, t1 = 96, 668, 21.0, 9.0

    def tx(t):
        return x0 + (t0 - t) * (x1 - x0) / (t0 - t1)

    top, bottom = 132, 560
    bands = [
        (21.0, 19.0, "#e6e3dc", ["末次", "冰盛期"] if zh else ["Glacial", "maximum"]),
        (17.5, 14.7, BLUE_BG, ["海因里希", "冷期一"] if zh else ["Heinrich", "Stadial 1"]),
        (14.7, 12.9, RED_BG, ["博令与", "阿勒罗德"] if zh else ["Bølling", "Allerød"]),
        (12.9, 11.7, BLUE_BG, ["新仙", "女木"] if zh else ["Younger", "Dryas"]),
        (11.7, 9.0, GREEN_BG, ["全新世"] if zh else ["Holocene"]),
    ]
    for a, b, fill, words in bands:
        c.add(f'<rect x="{tx(a):.1f}" y="{top}" width="{tx(b) - tx(a):.1f}" height="{bottom - top}" fill="{fill}"/>')
        w = tx(b) - tx(a) - 6
        for i, word in enumerate(words):
            size = 16
            while fonts.width(word, size, 700) > w and size > 12:
                size -= 1
            c.text((tx(a) + tx(b)) / 2, top + 24 + i * 20, word, size, 700, INK, "middle", max_width=w)
    # Panel A: monsoon strength, 1 = strong.
    a_top, a_bot = 186, 360
    monsoon = [(21, .25), (20, .28), (19, .31), (18.5, .32), (18, .28), (17.5, .2), (16.5, .16), (15.5, .15), (15, .18),
               (14.8, .24), (14.6, .7), (14.3, .74), (14.0, .68), (13.8, .71), (13.4, .66), (13.1, .65), (12.9, .58),
               (12.7, .46), (12.5, .37), (12.2, .33), (11.9, .34), (11.7, .38), (11.6, .72), (11.2, .8), (10.5, .86),
               (10, .89), (9, .92)]
    pts = " ".join(f"{tx(t):.1f},{a_bot - v * (a_bot - a_top):.1f}" for t, v in monsoon)
    c.add(f'<polyline points="{pts}" fill="none" stroke="{GREEN}" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"/>')
    c.add(f'<path d="M{x0} {a_top}V{a_bot}" stroke="{MUTED}" stroke-width="1.5"/>')
    c.text(x0 - 8, a_top + 12, "强" if zh else "Strong", 15, 700, GREEN, "end")
    c.text(x0 - 8, a_bot, "弱" if zh else "Weak", 15, 700, GREEN, "end")
    c.text(tx(16.9), a_top + 4, "夏季风强度" if zh else "Summer monsoon", 16, 700, GREEN, "middle")
    # Panel B: global sea level, metres relative to today (approximate).
    b_top, b_bot = 392, 540

    def sy(m):
        return b_top + (-m - 25) * (b_bot - b_top) / (130 - 25)

    sea = [(21, -128), (19, -122), (17, -115), (16, -110), (15, -104), (14.65, -100), (14.31, -84), (13.5, -76),
           (12.9, -70), (11.7, -60), (10.5, -48), (10, -42), (9, -30)]
    pts = " ".join(f"{tx(t):.1f},{sy(m):.1f}" for t, m in sea)
    c.add(f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"/>')
    c.add(f'<path d="M{x0} {b_top}V{b_bot}" stroke="{MUTED}" stroke-width="1.5"/>')
    for m in (-120, -90, -60, -30):
        y = sy(m)
        c.add(f'<path d="M{x0 - 5} {y:.1f}H{x0}" stroke="{MUTED}" stroke-width="1.5"/>')
        c.text(x0 - 8, y + 5, (f"低{-m}米" if zh else f"{-m} m"), 14, 500, MUTED, "end")
    c.text(tx(12.0), sy(-104), "全球海平面" if zh else "Global sea level", 16, 700, BLUE, "middle")
    mx, my = tx(14.48), sy(-92)
    c.add(f'<path d="M{mx + 4:.1f} {my:.1f}L{mx + 34:.1f} {my + 26:.1f}" stroke="{BLUE}" stroke-width="1.5"/>')
    c.text(mx + 36, my + 42, "融水脉冲 1A" if zh else "Meltwater Pulse 1A", 15, 700, BLUE)
    # Time axis.
    c.add(f'<path d="M{x0} {bottom}H{x1}" stroke="{INK}" stroke-width="1.6"/>')
    for t in (21, 19, 17, 15, 13, 11, 9):
        x = tx(t)
        c.add(f'<path d="M{x:.1f} {bottom}V{bottom + 6}" stroke="{INK}" stroke-width="1.6"/>')
        c.text(x, bottom + 26, (f"{t / 10:g}万" if zh else f"{t},000"), 15, 500, INK, "middle")
    c.text((x0 + x1) / 2, bottom + 56, "距今年数（左早右晚）" if zh else "Years ago (older on the left)", 16, 500, MUTED, "middle")
    c.save("zh" if zh else "en")


def grid(c, zh, columns, rows, top, col_x, col_w, cell_h, strip_h=34, gap=10, size=18):
    for x, w, (label, color, bg) in zip(col_x, col_w, columns):
        c.box(x, top, w, 44, fill=color, stroke=color, rx=8)
        c.centered(x, top, w, 44, label, zh, size=18 if zh else 16, weight=700, fill=PAPER, max_lines=1)
    y = top + 44 + gap
    for stage, cells in rows:
        c.box(36, y, 648, strip_h, fill="#efe6d2", stroke=FRAME, rx=6)
        c.text(50, y + strip_h / 2 + 6, stage, 16, 700, INK, max_width=620)
        y += strip_h + 6
        for x, w, (label, color, bg), text in zip(col_x, col_w, columns, cells):
            c.box(x, y, w, cell_h, fill=bg, stroke=color)
            c.paragraph(x + 12, y + 28, text, w - 24, zh, size=size if zh else size - 2, max_lines=int((cell_h - 12) // ((size) * 1.4)))
        y += cell_h + gap
    if y > c.height - 20:
        raise SystemExit(f"{c.name}: grid overflows ({y} > {c.height - 20})")


def north_south(fonts, zh):
    c = Canvas(fonts, "north-south", "冰消期中国南北的生态与资源" if zh else "North and south China during deglaciation",
               "秦岭淮河以北与以南四个阶段的环境和资源对比。" if zh else "Environments and resources north and south of the Qinling and Huai River in four stages.")
    c.frame("秦岭淮河两侧：南北生态分途" if zh else "Either side of the Qinling and the Huai",
            "各阶段为大范围概括，具体遗址需要逐一考察" if zh else "Broad summaries. Individual sites need their own evidence.", zh)
    columns = [("秦岭淮河以北" if zh else "North", GREEN, GREEN_BG), ("秦岭淮河以南" if zh else "South", BLUE, BLUE_BG)]
    rows = [
        ("末次冰盛期　距今约 2.65 万至 1.9 万年" if zh else "Last Glacial Maximum, about 26,500 to 19,000 years ago",
         ["干冷草原与沙地扩张\n成群的大中型食草动物", "森林退缩、分布破碎\n林地与溪流，资源分散"] if zh else
         ["Cold dry steppe, sand fields grow\nHerds of large grazers", "Forest shrinks into patches\nWoods, streams, scattered food"]),
        ("博令与阿勒罗德暖期　距今约 1.47 万至 1.29 万年" if zh else "Bølling and Allerød, about 14,700 to 12,900 years ago",
         ["雨量增加，林木进入草原\n野生禾草与坚果增多", "阔叶林与湖沼扩张\n野生稻、菱芡、鱼贝丰富"] if zh else
         ["More rain, trees in the steppe\nMore wild grasses and nuts", "Broadleaf forest, wetlands grow\nWild rice, water plants, fish"]),
        ("新仙女木期　距今约 1.29 万至 1.17 万年" if zh else "Younger Dryas, about 12,900 to 11,700 years ago",
         ["冷干回归，转冷三百余年\n大型猎物稀少，采集承压", "信号较弱，各地记录不一\n湿地可能收缩"] if zh else
         ["Cold, dry again over 300 years\nLess game, gathering strained", "Weaker, uneven signal\nWetlands may shrink"]),
        ("全新世早期　距今约 1.17 万年以后" if zh else "Early Holocene, after about 11,700 years ago",
         ["森林与草原交错\n禾草、坚果、小型动物", "常绿阔叶林与河网湿地\n野生稻、橡子、水生动物"] if zh else
         ["Mosaic of forest and grassland\nGrasses, nuts, small animals", "Evergreen forest, wetlands\nWild rice, acorns, water animals"]),
    ]
    grid(c, zh, columns, rows, 130, [36, 364], [320, 320], 82, size=20)
    c.save("zh" if zh else "en")


def comparisons(fonts, zh):
    c = Canvas(fonts, "comparisons", "冰消期三个地区的对照" if zh else "Three regions during deglaciation",
               "中国季风区、黎凡特和日本列岛的环境与人群变化。" if zh else "Monsoon China, the Levant, and the Japanese islands compared.")
    c.frame("同一场冰消期，三种走向" if zh else "One deglaciation, three paths",
            "只列出最常讨论的变化，年代与因果仍有争议" if zh else "Only the most discussed changes. Dates and causes remain debated.", zh)
    columns = [("中国季风区" if zh else "Monsoon China", RED, RED_BG), ("黎凡特" if zh else "Levant", GREEN, GREEN_BG),
               ("日本列岛" if zh else "Japan", BLUE, BLUE_BG)]
    rows = [
        ("博令与阿勒罗德暖期" if zh else "Bølling and Allerød warm interval",
         ["季风增强，林带与湿地北移", "纳图夫早期，石砌房屋，长期居住", "草创期陶器已在使用，多煮水生食物"] if zh else
         ["Monsoon strengthens; forest and wetlands move north", "Early Natufian stone houses and long stays", "Incipient Jomon pottery in use, mostly for aquatic food"]),
        ("新仙女木期" if zh else "Younger Dryas",
         ["北方冷干，南方信号较弱且不一", "部分晚期纳图夫人群流动性增加", "气候转冷，仍以狩猎采集为生"] if zh else
         ["North cold and dry; weaker, uneven signal in the south", "Some late Natufian groups more mobile", "Colder climate; people still hunt and gather"]),
        ("全新世早期" if zh else "Early Holocene",
         ["南北资源分途，停留越来越久", "前陶新石器，麦类逐渐驯化", "海侵扩大内湾，森林扩展，逐渐定居"] if zh else
         ["North and south diverge; people stay longer", "Pre Pottery Neolithic; cereals slowly domesticated", "Seas flood bays, forests spread, settlement grows"]),
    ]
    grid(c, zh, columns, rows, 130, [36, 255, 474], [210, 210, 210], 112, size=19)
    c.save("zh" if zh else "en")


def causal_chain(fonts, zh):
    c = Canvas(fonts, "causal-chain", "从全球气候到东亚生计的因果链" if zh else "From global climate to East Asian livelihoods",
               "冰消期气候与海陆变化怎样传导到人群生计。" if zh else "How climate and coastal change during deglaciation reached the way people lived.")
    c.frame("从冰盖消融到停下脚步" if zh else "From melting ice to staying put",
            "蓝色为外部驱动，绿色为生态变化，红色为人群应对" if zh else "Blue: external drivers. Green: ecological change. Red: human responses.", zh)
    steps = [
        (BLUE, BLUE_BG, "轨道日照回升，北半球冰盖消融" if zh else "Orbital sunlight rises; northern ice sheets melt"),
        (BLUE, BLUE_BG, "北大西洋环流反复减弱与恢复" if zh else "North Atlantic circulation weakens and recovers, repeatedly"),
        (BLUE, BLUE_BG, "东亚季风跳变，海面上涨淹没陆架" if zh else "East Asian monsoon jumps; the rising sea floods the shelf"),
        (GREEN, GREEN_BG, "海岸西退，植被北移，大型猎物减少，湿地与禾草资源增加" if zh else
         "Coast retreats, vegetation moves north, large game declines, wetland and grass foods increase"),
        (RED, RED_BG, "高流动性的专一狩猎承压" if zh else "Highly mobile, specialised hunting comes under strain"),
        (RED, RED_BG, "向河谷、山前和湿地边缘汇集，转向广谱利用" if zh else "People gather at valleys, foothills, and wetland edges and widen their diets"),
    ]
    x, w, h, step = 36, 470, 72, 96
    y = 134
    for i, (color, bg, text) in enumerate(steps):
        c.box(x, y, w, h, fill=bg, stroke=color)
        c.centered(x, y, w, h, text, zh, size=19 if zh else 17, weight=700 if i in (2, 5) else 500, max_lines=2)
        if i < len(steps) - 1:
            c.arrow(x + w / 2, y + h + 3, x + w / 2, y + step - 4, color=MUTED)
        y += step
    # Two outcomes side by side.
    ow = (w - 14) / 2
    for cx in (x + ow / 2, x + ow + 14 + ow / 2):
        c.arrow(cx, y - step + h + 3, cx, y - 4, color=MUTED)
    c.box(x, y, ow, 96, fill=CARD, stroke=RED)
    c.centered(x, y, ow, 96, "陶器、植物加工、半定居聚落（本章第二至四节）" if zh else "Pottery, plant processing, longer stays (this chapter)", zh, size=18 if zh else 16)
    c.box(x + ow + 14, y, ow, 96, fill=CARD, stroke=RED)
    c.centered(x + ow + 14, y, ow, 96, "北方粟黍与南方稻作两条道路（第五章）" if zh else "Millet in the north and rice in the south (Chapter 5)", zh, size=18 if zh else 16)
    # Side note on internal factors, pointing at the human response boxes.
    sx, sw, sy0 = 522, 162, 134 + 4 * step
    sh = 2 * step - (step - h)
    c.box(sx, sy0, sw, sh, fill="#efe6d2", stroke=FRAME, dash=True)
    c.paragraph(sx + 12, sy0 + 30, "内部因素" if zh else "Internal factors", sw - 24, zh, size=17, weight=700, max_lines=1)
    c.paragraph(sx + 12, sy0 + 60, "人口规模、技术积累、社会组织、交流网络" if zh else "Population, technology, social organisation, contacts",
                sw - 24, zh, size=16 if zh else 15, max_lines=4)
    c.arrow(sx, sy0 + sh / 2, x + w + 4, sy0 + sh / 2, color=MUTED)
    c.save("zh" if zh else "en")


def main():
    fonts = Fonts(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pgfonts")
    for zh in (True, False):
        coastlines(fonts, zh)
        climate_swings(fonts, zh)
        north_south(fonts, zh)
        comparisons(fonts, zh)
        causal_chain(fonts, zh)


if __name__ == "__main__":
    main()
