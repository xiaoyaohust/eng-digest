"""Render the bilingual figures for the essay on the emergence of pottery and its
early uses (Volume I, Chapter 4, Section 2 of the China history column).

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the Fontsource Noto Sans SC 5.3.1 files
noto-sans-sc-chinese-simplified-500-normal.woff2 and
noto-sans-sc-chinese-simplified-700-normal.woff2 (see README.md).
Requires fonttools and brotli. The site map reuses the Natural Earth land
outlines in ../pleistocene/geography.json.
"""
from pathlib import Path
import json
import math
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/early-pottery"
GEOGRAPHY = HERE.parent / "pleistocene/geography.json"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#4f6b3a", "#e6ecd9"
OCHRE, OCHRE_BG, GREY = "#a8701f", "#f4e6c8", "#7d7a72"
CARD, SEA, LAND, CLAY, CLAY_DARK, FIRE = "#fffaf0", "#d6e6e8", "#e9e0cb", "#c9956a", "#8a5a3b", "#d9822b"
WIDTH = 720

# Fixed heights keep both language versions the same size in the article markup.
HEIGHTS = {"sites": 900, "firing": 760, "vessels": 740, "paths": 640, "consequences": 920}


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
        if x < 16 or x + width > WIDTH - 16 or y > self.height - 16:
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
        return width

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
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}"{extra}/>')

    def arrow(self, x1, y1, x2, y2, color=INK, width=2.5):
        self.add(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>')
        angle = math.atan2(y2 - y1, x2 - x1)
        wings = []
        for turn in (2.6, -2.6):
            wings.append((x2 + 10 * math.cos(angle + turn), y2 + 10 * math.sin(angle + turn)))
        (ax, ay), (bx, by) = wings
        self.add(f'<path d="M{ax:.1f} {ay:.1f}L{x2:.1f} {y2:.1f}L{bx:.1f} {by:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')

    def save(self, lang):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img"><title>{self.title}</title><desc>{self.desc}</desc>\n'
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{self.name}-{lang}.svg").write_text(svg)


# ---------------------------------------------------------------- Figure 1
# Plate carree for 104 to 146 degrees east and 20 to 53 degrees north, with the
# vertical scale stretched for latitude about 32 degrees. Site coordinates are
# rounded to a tenth of a degree; positions are schematic.
LON0, LON1, LAT0, LAT1 = 104.0, 146.0, 20.5, 52.5
MAP_X, MAP_Y, MAP_W = 30, 122, 660
XS = MAP_W / (LON1 - LON0)
YS = XS * 1.18
MAP_H = (LAT1 - LAT0) * YS


def project(lon, lat):
    return MAP_X + (lon - LON0) * XS, MAP_Y + (LAT1 - lat) * YS


def line(points, close=False):
    xy = [project(lon, lat) for lon, lat in points]
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in xy) + ("Z" if close else "")


# Number, longitude, latitude, badge offset in pixels, age group.
SITES = [
    (1, 117.1, 28.7, (28, -14), "oldest"),     # Xianrendong and Diaotonghuan
    (2, 111.5, 25.5, (24, -18), "oldest"),     # Yuchanyan
    (3, 110.3, 25.3, (-26, 6), "late"),        # Guilin: Zengpiyan, Miaoyan
    (4, 113.1, 24.2, (14, 22), "unknown"),     # Qingtang
    (5, 118.3, 36.9, (30, -14), "late"),       # Zhaojiaxuyao
    (6, 114.3, 40.1, (-26, -12), "late"),      # Yujiagou
    (7, 115.6, 39.1, (-22, 18), "late"),       # Nanzhuangtou
    (8, 116.6, 40.4, (22, -24), "late"),       # Zhuannian
    (9, 115.7, 40.0, (-6, -30), "late"),       # Donghulin
    (10, 118.2, 36.2, (-28, 18), "late"),       # Bianbiandong
    (11, 136.5, 49.6, (-28, 14), "early"),     # lower Amur, Osipovka culture
    (12, 140.6, 40.9, (28, 8), "early"),       # Odai Yamamoto I
]
GROUP_COLORS = {"oldest": RED, "early": OCHRE, "late": GREEN, "unknown": GREY}
LEGEND = {
    True: [
        ("仙人洞、吊桶环", "约2万至1.9万年，有争议"),
        ("玉蟾岩", "约1.83万至1.54万年"),
        ("桂林甑皮岩、庙岩", "甑皮岩一期约1.2万年"),
        ("英德青塘", "广东最早陶器，年代待刊"),
        ("赵家徐姚", "约1.32万年"),
        ("于家沟", "1.1万年以上"),
        ("南庄头", "约1.15万至1.1万年"),
        ("转年", "约1.13万至1.03万年"),
        ("东胡林", "约1.1万至0.95万年"),
        ("扁扁洞", "约1.1万至0.96万年"),
        ("阿穆尔河下游", "约1.62万年起"),
        ("大平山元 I", "最早约1.65万年"),
    ],
    False: [
        ("Xianrendong", "20,000 to 19,000, disputed"),
        ("Yuchanyan", "18,300 to 15,400"),
        ("Guilin caves", "Zengpiyan I, about 12,000"),
        ("Qingtang", "oldest in Guangdong"),
        ("Zhaojiaxuyao", "about 13,200"),
        ("Yujiagou", "over 11,000"),
        ("Nanzhuangtou", "11,500 to 11,000"),
        ("Zhuannian", "11,300 to 10,300"),
        ("Donghulin", "11,000 to 9,500"),
        ("Bianbiandong", "11,000 to 9,600"),
        ("Lower Amur", "from about 16,200"),
        ("Odai Yamamoto I", "up to about 16,500"),
    ],
}


def sites(fonts, zh):
    c = Canvas(fonts, "sites", "中国及东亚早期陶器遗址分布" if zh else "Early pottery sites in China and East Asia",
               "标号圆点为早期陶器遗址，颜色表示年代早晚。" if zh else "Numbered dots mark early pottery sites; colours show their age.")
    c.frame("中国及东亚早期陶器遗址" if zh else "Early pottery sites in China and East Asia",
            "颜色表示陶器出现的早晚，年代为距今年数，取整" if zh else "Colours show when pottery appears. Ages in years ago, rounded.", zh)
    data = json.loads(GEOGRAPHY.read_text())
    c.add(f'<clipPath id="map"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8"/></clipPath>')
    c.add('<g clip-path="url(#map)">')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" fill="{SEA}"/>')
    for ring in data["land"]:
        c.add(f'<path d="{line(ring, True)}" fill="{LAND}" stroke="{INK}" stroke-width="1.2" stroke-linejoin="round"/>')
    for river in data["rivers"]:
        for part in river["lines"]:
            c.add(f'<path d="{line(part)}" fill="none" stroke="#4f86a0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    # Lower Amur, drawn schematically through Khabarovsk to the Sea of Okhotsk.
    amur = [(127.5, 49.8), (130.5, 47.9), (133.0, 48.1), (135.1, 48.5), (136.5, 49.9), (137.3, 51.0), (139.3, 52.4)]
    c.add(f'<path d="{line(amur)}" fill="none" stroke="#4f86a0" stroke-width="1.8" stroke-dasharray="6 4" stroke-linecap="round"/>')
    c.add("</g>")
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8" fill="none" stroke="{FRAME}"/>')

    def label(lon, lat, text, size=16, weight=500, fill=MUTED, anchor="middle"):
        x, y = project(lon, lat)
        c.text(x, y, text, size, weight, fill, anchor)

    if zh:
        label(113.5, 33.6, "黄河", 15, 500, BLUE)
        label(114.0, 29.1, "长江", 15, 500, BLUE)
        label(132.0, 50.6, "阿穆尔河（黑龙江）", 14, 500, BLUE)
        label(123.0, 35.0, "黄海")
        label(124.5, 28.0, "东海")
        label(134.0, 40.0, "日本海")
        label(108.0, 22.5, "南岭以南", 15, 700, INK, "start")
        label(110.5, 43.5, "华北", 15, 700, INK)
    else:
        label(113.5, 33.6, "Yellow River", 14, 500, BLUE)
        label(114.0, 29.1, "Yangtze", 14, 500, BLUE)
        label(131.0, 50.6, "Amur", 14, 500, BLUE)
        label(124.9, 35.3, "Yellow Sea", 15)
        label(125.6, 28.0, "East China Sea", 15)
        label(134.0, 40.0, "Sea of Japan", 15)
        label(108.0, 22.5, "Lingnan", 15, 700, INK, "start")
        label(110.5, 43.5, "North China", 15, 700, INK)

    for number, lon, lat, (dx, dy), group in SITES:
        x, y = project(lon, lat)
        color = GROUP_COLORS[group]
        bx, by = x + dx, y + dy
        c.add(f'<path d="M{x:.1f} {y:.1f}L{bx:.1f} {by:.1f}" stroke="{color}" stroke-width="1.6"/>')
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="{PAPER}" stroke-width="1.2"/>')
        c.add(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="11.5" fill="{color}" stroke="{PAPER}" stroke-width="1.5"/>')
        c.text(bx, by + 5.5, str(number), 15, 700, PAPER, "middle")

    # Colour key, inside the map over the Pacific.
    kx, ky, kw = 462, MAP_Y + MAP_H - 128, 216
    c.box(kx, ky, kw, 118, fill=CARD, stroke=FRAME, rx=8)
    keys = [("oldest", "距今1.8万年以上" if zh else "Over 18,000 years"),
            ("early", "距今约1.65万至1.5万年" if zh else "16,500 to 15,000"),
            ("late", "距今约1.32万至0.95万年" if zh else "13,200 to 9,500"),
            ("unknown", "年代未发表" if zh else "Age not yet published")]
    for i, (group, text) in enumerate(keys):
        y = ky + 24 + i * 26
        c.add(f'<circle cx="{kx + 20}" cy="{y - 5}" r="7" fill="{GROUP_COLORS[group]}"/>')
        c.text(kx + 36, y, text, 15, 500, INK, max_width=kw - 44)

    # Numbered legend in two columns below the map.
    top = MAP_Y + MAP_H + 16
    col_w = 324
    for i, (name, age) in enumerate(LEGEND[zh]):
        col, row = divmod(i, 6)
        x = 36 + col * (col_w + 6)
        y = top + 4 + row * 22
        group = SITES[i][4]
        c.add(f'<circle cx="{x + 9}" cy="{y + 9}" r="9" fill="{GROUP_COLORS[group]}"/>')
        c.text(x + 9, y + 14, str(i + 1), 12, 700, PAPER, "middle")
        w = c.text(x + 24, y + 15, name, 14, 700, INK, max_width=170)
        c.text(x + 30 + max(w, 0), y + 15, age, 14, 500, MUTED, max_width=col_w - 36 - w)
    if top + 6 * 22 + 8 > c.height - 18:
        raise SystemExit("sites: legend overflows")
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 2
def pot(c, cx, base_y, w, h, fill=CLAY, stroke=CLAY_DARK, shape="round", marks=True):
    """Draw a simple pot outline: round, pointed, flat, or cylinder."""
    half = w / 2
    top = base_y - h
    if shape == "flat":
        d = (f"M{cx - half * .78:.1f} {top:.1f}Q{cx - half * 1.05:.1f} {top + h * .45:.1f} {cx - half * .62:.1f} {base_y:.1f}"
             f"H{cx + half * .62:.1f}Q{cx + half * 1.05:.1f} {top + h * .45:.1f} {cx + half * .78:.1f} {top:.1f}Z")
    elif shape == "cylinder":
        d = f"M{cx - half * .7:.1f} {top:.1f}L{cx - half * .62:.1f} {base_y:.1f}H{cx + half * .62:.1f}L{cx + half * .7:.1f} {top:.1f}Z"
    elif shape == "pointed":
        d = (f"M{cx - half:.1f} {top:.1f}Q{cx - half * .95:.1f} {top + h * .62:.1f} {cx:.1f} {base_y:.1f}"
             f"Q{cx + half * .95:.1f} {top + h * .62:.1f} {cx + half:.1f} {top:.1f}Z")
    else:
        d = (f"M{cx - half * .72:.1f} {top:.1f}C{cx - half * 1.35:.1f} {top + h * .45:.1f} {cx - half * .62:.1f} {base_y + h * .04:.1f} {cx:.1f} {base_y:.1f}"
             f"C{cx + half * .62:.1f} {base_y + h * .04:.1f} {cx + half * 1.35:.1f} {top + h * .45:.1f} {cx + half * .72:.1f} {top:.1f}Z")
    c.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="2.4" stroke-linejoin="round"/>')
    c.add(f'<path d="M{cx - half * (.72 if shape == "round" else .78 if shape == "flat" else .7 if shape == "cylinder" else 1):.1f} {top:.1f}'
          f'H{cx + half * (.72 if shape == "round" else .78 if shape == "flat" else .7 if shape == "cylinder" else 1):.1f}" stroke="{stroke}" stroke-width="3.2" stroke-linecap="round"/>')
    if marks:
        for i in range(1, 5):
            y = top + h * i / 5.6
            c.add(f'<path d="M{cx - half * .55:.1f} {y:.1f}L{cx + half * .55:.1f} {y + 5:.1f}" stroke="{stroke}" stroke-width="1" opacity=".55"/>')


def flames(c, cx, y, width, height=26):
    n = 4
    for i in range(n):
        x = cx - width / 2 + (i + .5) * width / n
        half = min(width / n / 2, max(9, height * .22))
        c.add(f'<path d="M{x - half:.1f} {y:.1f}Q{x - half * .7:.1f} {y - height * .6:.1f} {x:.1f} {y - height:.1f}Q{x + half * .7:.1f} {y - height * .6:.1f} {x + half:.1f} {y:.1f}Z" fill="{FIRE}" opacity=".85"/>')


def firing(fonts, zh):
    c = Canvas(fonts, "firing", "早期陶器怎样制作和烧成" if zh else "How early pottery was made and fired",
               "羼和料、成型、露天堆烧与架火使用四个环节。" if zh else "Temper, shaping, open firing, and use over a fire.")
    c.frame("没有窑和轮子，怎样做出炊器" if zh else "A cooking pot without kiln or wheel",
            "四个环节分别应对干裂、爆裂和冷热冲击" if zh else "Each step answers cracking, bursting, or thermal shock", zh)
    panels = [(36, 130), (366, 130), (36, 430), (366, 430)]
    pw, ph = 318, 288
    heads = (["一、往黏土里掺料", "二、手捏、贴筑、拍打", "三、露天堆烧", "四、架在火上煮"] if zh else
             ["1  Add temper", "2  Pinch, build, paddle", "3  Open firing", "4  Cook over a fire"])
    notes = ([
        "粗石英砂、植物碎屑形成骨架，减少干燥收缩，给水汽留出通道",
        "泥片逐片贴合，木拍拍打压实接缝，留下绳纹或条纹",
        "泥坯与柴草同烧，温度不均，胎色斑驳，常有黑芯",
        "外壁受火几百度，内壁贴着沸水，粗颗粒截住裂纹",
    ] if zh else [
        "Coarse sand and plant bits form a skeleton, cut shrinkage, and let steam out",
        "Slabs are pressed together; a paddle seals the seams and leaves cord marks",
        "Pots fire among fuel; heat is uneven, colours mottled, cores often black",
        "The outer wall meets flame, the inner wall boiling water; grit stops cracks",
    ])
    for (x, y), head, note in zip(panels, heads, notes):
        c.box(x, y, pw, ph, fill=CARD, stroke=FRAME)
        c.text(x + 16, y + 32, head, 19 if zh else 18, 700, RED, max_width=pw - 32)
        c.paragraph(x + 16, y + ph - 72, note, pw - 32, zh, size=16 if zh else 15, fill=INK, max_lines=3, leading=1.35)

    # Panel 1: a block of clay with sand grains and plant fragments.
    x, y = panels[0]
    c.add(f'<rect x="{x + 40}" y="{y + 60}" width="150" height="120" rx="12" fill="{CLAY}" stroke="{CLAY_DARK}" stroke-width="2"/>')
    grains = [(62, 82), (96, 74), (132, 92), (170, 80), (78, 120), (118, 132), (156, 118), (70, 158), (104, 166), (146, 160), (178, 146)]
    for gx, gy in grains:
        c.add(f'<path d="M{x + gx} {y + gy}l6 -4l6 3l-1 7l-7 3l-5 -4Z" fill="#f2efe6" stroke="#8d8577" stroke-width="1"/>')
    for fx, fy in [(88, 100), (140, 140), (60, 136), (166, 104)]:
        c.add(f'<path d="M{x + fx} {y + fy}l18 -5" stroke="#3d3328" stroke-width="2.6" stroke-linecap="round"/>')
    c.text(x + 204, y + 96, "石英砂" if zh else "Quartz", 16, 700, INK, max_width=104)
    c.text(x + 204, y + 120, "长石砂" if zh else "Feldspar", 16, 700, INK, max_width=104)
    c.text(x + 204, y + 150, "植物碎屑" if zh else "Plant bits", 16, 700, "#3d3328", max_width=104)

    # Panel 2: pinched blob, slab wall, paddle.
    x, y = panels[1]
    c.add(f'<path d="M{x + 30} {y + 160}Q{x + 28} {y + 96} {x + 62} {y + 90}Q{x + 96} {y + 96} {x + 92} {y + 160}Z" fill="{CLAY}" stroke="{CLAY_DARK}" stroke-width="2"/>')
    for i in range(4):
        sy = y + 78 + i * 22
        c.add(f'<path d="M{x + 120} {sy}h70v20h-70Z" fill="{CLAY}" stroke="{CLAY_DARK}" stroke-width="2" transform="rotate({-4 + i * 3} {x + 155} {sy + 10})"/>')
    c.add(f'<path d="M{x + 228} {y + 70}l52 56" stroke="#6b4a2f" stroke-width="7" stroke-linecap="round"/>')
    c.add(f'<rect x="{x + 260}" y="{y + 118}" width="34" height="44" rx="6" fill="#8d6b4a" transform="rotate(-42 {x + 277} {y + 140})"/>')
    for i in range(4):
        c.add(f'<path d="M{x + 252 + i * 7} {y + 140 + i * 4}l22 -18" stroke="#efe2c8" stroke-width="1.6" transform="rotate(0)"/>')
    c.text(x + 61, y + 186, "手捏" if zh else "Pinch", 15, 700, INK, "middle")
    c.text(x + 155, y + 186, "泥片贴筑" if zh else "Slabs", 15, 700, INK, "middle")
    c.text(x + 266, y + 186, "绳拍" if zh else "Paddle", 15, 700, INK, "middle")

    # Panel 3: a heap with pots and a temperature scale.
    x, y = panels[2]
    c.add(f'<path d="M{x + 24} {y + 176}Q{x + 104} {y + 96} {x + 184} {y + 176}Z" fill="#5c4632" opacity=".25"/>')
    flames(c, x + 104, y + 176, 150, 92)
    for px in (70, 132):
        pot(c, x + px, y + 168, 50, 54, marks=False)
    for i in range(6):
        c.add(f'<path d="M{x + 34 + i * 25} {y + 178}l20 -34" stroke="#6b4a2f" stroke-width="4" stroke-linecap="round"/>')
    sx, sy0, sh = x + 196, y + 48, 120
    c.add(f'<rect x="{sx}" y="{sy0}" width="14" height="{sh}" rx="7" fill="url(#heat)" stroke="{FRAME}"/>')
    c.add(f'<defs><linearGradient id="heat" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#f1d6a0"/><stop offset="1" stop-color="#c0392b"/></linearGradient></defs>')

    def temp_y(t):
        return sy0 + sh - (t - 200) / (950 - 200) * sh
    marks = [(250, "250°C以下 甑皮岩" if zh else "Below 250°C Zengpiyan"), (500, "450至550°C 东胡林" if zh else "450 to 550°C Donghulin"),
             (900, "550至900°C 南庄头" if zh else "550 to 900°C Nanzhuangtou")]
    for t, text in marks:
        ty = temp_y(t)
        c.add(f'<path d="M{sx + 14} {ty:.1f}h8" stroke="{INK}" stroke-width="1.5"/>')
        c.text(sx + 26, ty + 5, text.rsplit(" ", 1)[0], 13, 700, INK, max_width=96)
        c.text(sx + 26, ty + 22, text.rsplit(" ", 1)[1], 13, 500, MUTED, max_width=96)

    # Panel 4: round based pot on three stones, with heat arrows and a crack inset.
    x, y = panels[3]
    pot(c, x + 92, y + 150, 96, 82)
    c.add(f'<path d="M{x + 58} {y + 92}Q{x + 92} {y + 84} {x + 126} {y + 92}" fill="none" stroke="#4f86a0" stroke-width="3"/>')
    for sx_ in (48, 92, 136):
        c.add(f'<ellipse cx="{x + sx_}" cy="{y + 176}" rx="16" ry="11" fill="#9c9488" stroke="#6f685d"/>')
    flames(c, x + 92, y + 182, 90, 32)
    c.text(x + 92, y + 58, "水不过100°C" if zh else "Water at 100°C", 13, 700, BLUE, "middle")
    # Inset: wall section with grains and an arrested crack.
    ix, iy = x + 186, y + 66
    c.add(f'<rect x="{ix}" y="{iy}" width="112" height="96" rx="6" fill="{CLAY}" stroke="{CLAY_DARK}" stroke-width="1.6"/>')
    for gx, gy in [(20, 22), (58, 30), (90, 18), (34, 62), (76, 70), (98, 56)]:
        c.add(f'<circle cx="{ix + gx}" cy="{iy + gy}" r="7" fill="#f2efe6" stroke="#8d8577"/>')
    c.add(f'<path d="M{ix + 2} {iy + 50}L{ix + 18} {iy + 46}L{ix + 26} {iy + 56}" fill="none" stroke="{RED}" stroke-width="2.4" stroke-linecap="round"/>')
    c.text(ix + 56, iy + 116, "裂纹被砂粒截住" if zh else "Crack stops at grit", 13, 700, RED, "middle", max_width=128)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 3
def vessels(fonts, zh):
    c = Canvas(fonts, "vessels", "华南圜底釜与华北平底罐" if zh else "Round based pots in the south, flat based jars in the north",
               "器形、架火方式与食物组合的对照。" if zh else "Shapes, ways of heating, and foods compared.")
    c.frame("南方圜底，北方平底" if zh else "Round bases in the south, flat in the north",
            "器形为示意，依据已发表的复原器概括" if zh else "Schematic shapes, generalised from published reconstructions", zh)
    cols = [(36, RED, RED_BG, "华南洞穴" if zh else "South China caves"), (366, GREEN, GREEN_BG, "华北平原及周边" if zh else "North China Plain and margins")]
    for x, color, bg, head in cols:
        c.box(x, 130, 318, 44, fill=color, stroke=color, rx=8)
        c.centered(x, 130, 318, 44, head, zh, size=18 if zh else 17, weight=700, fill=PAPER, max_lines=1)
        c.box(x, 182, 318, 230, fill=bg, stroke=color)
    # South: round based and pointed based pots on stones.
    x = 36
    pot(c, x + 92, 306, 92, 96)
    for sx_ in (52, 92, 132):
        c.add(f'<ellipse cx="{x + sx_}" cy="{318}" rx="15" ry="10" fill="#9c9488" stroke="#6f685d"/>')
    flames(c, x + 92, 326, 80, 30)
    pot(c, x + 236, 306, 86, 104, shape="pointed")
    c.add(f'<path d="M{x + 196} {324}Q{x + 236} {312} {x + 276} {324}" fill="none" stroke="#7d6e5d" stroke-width="10" stroke-linecap="round" opacity=".45"/>')
    c.text(x + 92, 360, "圜底釜，石块支垫" if zh else "Round, on stones", 15, 700, INK, "middle", max_width=164)
    c.text(x + 236, 360, "尖圜底，插入炭灰" if zh else "Pointed, in ash", 15, 700, INK, "middle", max_width=164)
    c.text(x + 159, 394, "仙人洞、玉蟾岩" if zh else "Xianrendong, Yuchanyan", 15, 500, MUTED, "middle")
    # North: flat based and cylindrical jars on level ground beside embers.
    x = 366
    c.add(f'<path d="M{x + 16} {306}H{x + 302}" stroke="#8d7f69" stroke-width="2"/>')
    pot(c, x + 92, 306, 96, 98, shape="flat")
    pot(c, x + 232, 306, 78, 112, shape="cylinder")
    for ex in (40, 140, 180):
        c.add(f'<ellipse cx="{x + ex}" cy="{310}" rx="14" ry="5" fill="#c0392b" opacity=".55"/>')
    c.text(x + 92, 360, "平底罐，平地放置" if zh else "Flat based jar", 15, 700, INK, "middle", max_width=164)
    c.text(x + 232, 360, "筒形罐" if zh else "Cylindrical jar", 15, 700, INK, "middle", max_width=164)
    c.text(x + 159, 394, "南庄头、转年、东胡林" if zh else "Nanzhuangtou, Zhuannian, Donghulin", 15, 500, MUTED, "middle")

    rows = [
        ("年代" if zh else "Date",
         ["约2万至1.2万年" if zh else "About 20,000 to 12,000", "约1.32万至0.95万年" if zh else "About 13,200 to 9,500"]),
        ("受火" if zh else "Heating",
         ["火焰包住底部，受热均匀" if zh else "Flames wrap the base evenly", "从底部受火，罐底有烟熏痕" if zh else "Heated from below; sooted bases"]),
        ("地面" if zh else "Ground",
         ["洞穴地面高低不平" if zh else "Uneven cave floors", "平坦的平原与台地" if zh else "Level plains and terraces"]),
        ("食物" if zh else "Foods",
         ["螺蚌、鱼、鹿、骨脂、橡子" if zh else "Snails, fish, deer, bone grease, acorns", "粟黍类籽粒、橡子、鹿" if zh else "Millet type seeds, acorns, deer"]),
    ]
    y = 424
    for label, cells in rows:
        c.box(36, y, 648, 64, fill=CARD, stroke=FRAME, rx=8)
        c.text(48, y + 38, label, 15, 700, MUTED, max_width=66)
        for (x, color, _, _), text in zip(cols, cells):
            width = 318 - (100 if x == 36 else 28)
            size = 16 if zh else 15
            lines = len(c.wrap(text, size, 500, width, zh))
            c.paragraph(x + (86 if x == 36 else 14), y + 38 - (lines - 1) * size * .65, text, width, zh, size=size, max_lines=2, leading=1.3)
        y += 70
    if y > c.height - 20:
        raise SystemExit("vessels: rows overflow")
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 4
def paths(fonts, zh):
    c = Canvas(fonts, "paths", "东亚与西亚的两条道路" if zh else "Two paths: East Asia and Southwest Asia",
               "陶器与农业出现先后的时间对照。" if zh else "When pottery and farming appeared in each region.")
    c.frame("先有陶器，还是先有农业" if zh else "Pottery first, or farming first",
            "年代取整，阶段边界在不同研究中略有出入" if zh else "Rounded dates; stage boundaries vary between studies", zh)
    x0, x1, t0, t1 = 60, 680, 20.0, 8.0

    def tx(t):
        return x0 + (t0 - t) * (x1 - x0) / (t0 - t1)

    def track(top, head, color, bg, bars, events):
        c.box(36, top, 648, 196, fill=bg, stroke=color)
        c.text(50, top + 28, head, 18, 700, color, max_width=600)
        for i, (a, b, text, fill) in enumerate(bars):
            y = top + 46 + i * 34
            c.add(f'<rect x="{tx(a):.1f}" y="{y}" width="{tx(b) - tx(a):.1f}" height="24" rx="5" fill="{fill}"/>')
            if fonts.width(text, 15, 700) <= tx(b) - tx(a) - 16:
                c.text(tx(a) + 8, y + 18, text, 15, 700, PAPER)
            else:
                c.text(tx(a) - 8, y + 18, text, 15, 700, fill, "end")
        for t, text, row in events:
            x = tx(t)
            y = top + 128 + row * 30
            c.add(f'<path d="M{x:.1f} {top + 46}V{y - 14}" stroke="{color}" stroke-width="1.2" stroke-dasharray="3 3"/>')
            c.add(f'<circle cx="{x:.1f}" cy="{y - 14}" r="4" fill="{color}"/>')
            anchor = "end" if x > 560 else "start"
            c.text(x + (-8 if anchor == "end" else 8), y - 8, text, 14, 500, INK, anchor)

    east_bars = [(20.0, 8.0, "陶器" if zh else "Pottery", RED), (10.0, 8.0, "农业" if zh else "Farming", GREEN)]
    east_events = ([(20.0, "华南洞穴陶器", 0), (16.5, "日本、阿穆尔河陶器", 1), (13.2, "华北陶器", 0), (10.0, "栽培作物出现", 1)] if zh else
                   [(20.0, "Pottery in south China", 0), (16.5, "Japan and Amur", 1), (13.2, "North China pottery", 0), (10.0, "First crops", 1)])
    west_bars = [(11.6, 8.0, "农业" if zh else "Farming", GREEN), (9.0, 8.0, "陶器" if zh else "Pottery", RED)]
    west_events = ([(15.0, "纳图夫人定居", 0), (14.4, "烤制面饼", 1), (11.6, "前陶新石器，栽培麦类", 0), (9.0, "陶器出现", 1)] if zh else
                   [(15.0, "Natufian settlement", 0), (14.4, "Baked flatbread", 1), (11.6, "Pre Pottery Neolithic cereals", 0), (9.0, "Pottery appears", 1)])
    track(130, "东亚：先陶器，后农业" if zh else "East Asia: pottery before farming", RED, RED_BG, east_bars, east_events)
    track(340, "西亚：先农业，后陶器" if zh else "Southwest Asia: farming before pottery", GREEN, GREEN_BG, west_bars, west_events)
    axis = 556
    c.add(f'<path d="M{x0} {axis}H{x1}" stroke="{INK}" stroke-width="1.6"/>')
    for t in (20, 18, 16, 14, 12, 10, 8):
        x = tx(t)
        c.add(f'<path d="M{x:.1f} {axis}V{axis + 6}" stroke="{INK}" stroke-width="1.6"/>')
        c.text(x, axis + 26, (f"{t / 10:g}万" if zh else f"{t},000"), 15, 500, INK, "middle")
    c.text((x0 + x1) / 2, axis + 54, "距今年数（左早右晚）" if zh else "Years ago (older on the left)", 16, 500, MUTED, "middle")
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 5
def consequences(fonts, zh):
    c = Canvas(fonts, "consequences", "一口陶锅引出的连锁反应" if zh else "What one cooking pot set in motion",
               "从冰期末的环境压力到定居、农业和高温技术。" if zh else "From ice age pressure to settlement, farming, and high temperature technology.")
    c.frame("一口陶锅引出的连锁反应" if zh else "What one cooking pot set in motion",
            "蓝色为条件，红色为技术，绿色为后果" if zh else "Blue: conditions. Red: technology. Green: consequences.", zh)
    steps = [
        (BLUE, BLUE_BG, "冰期末环境压力：大型猎物减少，水生资源与坚果增多" if zh else "Ice age pressure: fewer large game, more aquatic foods and nuts"),
        (BLUE, BLUE_BG, "烧烤与石煮法难以长时间湿热加工" if zh else "Roasting and stone boiling cannot keep food hot for hours"),
        (RED, RED_BG, "夹砂陶器与露天堆烧：能直接架在明火上的容器" if zh else "Grit tempered pots and open firing: a vessel for the open fire"),
        (RED, RED_BG, "熬骨取脂，煮螺蚌、坚果和草籽" if zh else "Rendering bone grease; boiling shellfish, nuts, and seeds"),
    ]
    x, w, h, step = 36, 648, 64, 88
    y = 134
    for i, (color, bg, text) in enumerate(steps):
        c.box(x, y, w, h, fill=bg, stroke=color)
        c.centered(x, y, w, h, text, zh, size=19 if zh else 17, weight=700 if i == 2 else 500, max_lines=2)
        if i < len(steps) - 1:
            c.arrow(x + w / 2, y + h + 3, x + w / 2, y + step - 4, color=MUTED)
        y += step
    branches = ([("软食改善老幼营养，或利于人口增长", "易碎重器促使人们回到固定地点", "谷物开始进入陶锅"),
                 ("第五章：人口与农业的扩展", "第四节：全新世初期的聚落", "第三节与第五章：谷物加工与蒸煮农业")] if zh else
                [("Soft food for the old and young; perhaps more people", "Fragile, heavy pots draw people back to fixed places", "Grain begins to go into the pot"),
                 ("Chapter 5: more people, spreading farms", "Section 4: early Holocene settlements", "Section 3 and Chapter 5: grain and steaming agriculture")])
    bw, gap = 204, 18
    top = y
    for row, texts in enumerate(branches):
        for i, text in enumerate(texts):
            bx = x + i * (bw + gap)
            by = top + row * 150
            c.box(bx, by, bw, 104, fill=GREEN_BG if row == 0 else CARD, stroke=GREEN)
            c.centered(bx, by, bw, 104, text, zh, size=17 if zh else 15, max_lines=4)
            if row == 0:
                c.arrow(x + w / 2, top - 22, bx + bw / 2, by - 4, color=MUTED, width=2)
                c.arrow(bx + bw / 2, by + 108, bx + bw / 2, by + 146, color=MUTED, width=2)
    # The firing experience itself leads on to kilns and metallurgy.
    fy = top + 150 + 104 + 22
    c.box(x, fy, w, 58, fill=CARD, stroke=RED, dash=True)
    c.centered(x, fy, w, 58, "更远：露天堆烧的经验通向陶窑、陶范与高温冶炼" if zh else "Further on: open firing leads to kilns, clay moulds, and smelting", zh, size=17 if zh else 15, max_lines=1)
    if fy + 58 > c.height - 20:
        raise SystemExit("consequences: overflow")
    c.save("zh" if zh else "en")


def main():
    fonts = Fonts(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pgfonts")
    for zh in (True, False):
        sites(fonts, zh)
        firing(fonts, zh)
        vessels(fonts, zh)
        paths(fonts, zh)
        consequences(fonts, zh)


if __name__ == "__main__":
    main()
