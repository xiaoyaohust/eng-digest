"""Render the bilingual figures for the essay on Cao Cao, Jiangling, and Red Cliffs.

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
DESTINATION = SITE / "public/images/personal/chibi-south-bank"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, CARD, SAND = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0", "#efe6d2"
WIDTH = 720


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
    def __init__(self, fonts, height, title, desc, zh):
        self.fonts, self.height, self.title, self.desc, self.zh = fonts, height, title, desc, zh
        self.defs, self.body = {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size=18, weight=500, fill=INK, anchor="start"):
        if anchor != "start":
            w = self.fonts.width(text, size, weight)
            x -= w / 2 if anchor == "middle" else w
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

    def wrap(self, text, size, weight, width):
        zh = self.zh
        lines, line = [], ""
        tokens = list(text) if zh else text.split(" ")
        joiner = "" if zh else " "
        for token in tokens:
            trial = token if not line else line + joiner + token
            if self.fonts.width(trial, size, weight) <= width:
                line = trial
            elif zh and token in "，。、：”）》！":
                line = trial  # keep closing punctuation on the line it closes
            elif zh and line and line[-1] in "《“（":
                lines.append(line[:-1])  # an opening mark moves down with its text
                line = line[-1] + token
            else:
                lines.append(line)
                line = token
        if line:
            lines.append(line)
        return lines

    def paragraph(self, x, y, text, width, size=17, weight=500, fill=INK, leading=1.4, anchor="start"):
        lines = self.wrap(text, size, weight, width)
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, weight, fill, anchor)
        return len(lines)

    def lines_height(self, text, size, weight, width, leading=1.4):
        return len(self.wrap(text, size, weight, width)) * size * leading

    def frame(self, heading, subtitle):
        self.add(f'<rect x="0" y="0" width="{WIDTH}" height="{self.height}" rx="16" fill="{PAPER}" stroke="none"/>')
        self.add(f'<rect x="14" y="14" width="{WIDTH - 28}" height="{self.height - 28}" rx="9" fill="none" stroke="{FRAME}"/>')
        if self.fonts.width(heading, 28 if self.zh else 26, 700) > 640:
            raise SystemExit(f"Heading too wide: {heading}")
        self.text(36, 66, heading, 28 if self.zh else 26, 700)
        if self.paragraph(36, 98, subtitle, 648, size=16, fill=MUTED) > 1:
            raise SystemExit(f"Subtitle wraps: {subtitle}")
        self.add(f'<path d="M34 118H686" fill="none" stroke="{FRAME}" stroke-width="2" stroke-linecap="round"/>')

    def box(self, x, y, w, h, fill=CARD, stroke=FRAME, rx=12, dash=False, width=1):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{extra}/>')

    def arrow(self, x1, y1, x2, y2, color, width=3):
        self.add(f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>')
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        a = (x2 - ux * 12 + px * 7, y2 - uy * 12 + py * 7)
        b = (x2 - ux * 12 - px * 7, y2 - uy * 12 - py * 7)
        self.add(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{x2} {y2}L{b[0]:.1f} {b[1]:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')

    def save(self, name):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img"><title>{self.title}</title><desc>{self.desc}</desc>\n'
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{name}-{'zh' if self.zh else 'en'}.svg").write_text(svg)


def legend(c, y, items):
    x = 36
    for color, label in items:
        c.box(x, y - 13, 16, 16, fill=color, stroke=color, rx=4)
        c.text(x + 24, y, label, 15, 500, MUTED)
        x += 24 + c.fonts.width(label, 15, 500) + 30


GREEN, GREEN_BG = "#3f6b3a", "#e2ebdc"
NOMINAL, PURPLE, PURPLE_BG = "#7d98a6", "#6a4c7d", "#ebe2ef"
WATER, MARSH, HILL = "#6f9fb8", "#cfe0e3", "#9a7b55"


def legend_rows(c, x0, y, items, width=648):
    """Legend that wraps onto a new row when it runs out of width."""
    x = x0
    for kind, color, label in items:
        w = 24 + c.fonts.width(label, 15, 500) + 26
        if x + w > x0 + width:
            x, y = x0, y + 26
        if kind == "box":
            c.box(x, y - 13, 16, 16, fill=color, stroke=color, rx=4)
        elif kind == "dash":
            c.box(x, y - 13, 16, 16, fill=PAPER, stroke=color, rx=4, dash=True, width=1.5)
        elif kind == "line":
            c.add(f'<path d="M{x} {y - 5}H{x + 16}" stroke="{color}" stroke-width="4" stroke-linecap="round"/>')
        elif kind == "marsh":
            c.box(x, y - 13, 16, 16, fill=MARSH, stroke=WATER, rx=4)
        elif kind == "hill":
            c.add(f'<path d="M{x} {y + 2}L{x + 8} {y - 12}L{x + 16} {y + 2}" fill="none" stroke="{HILL}" stroke-width="2" stroke-linejoin="round"/>')
        c.text(x + 24, y, label, 15, 500, MUTED)
        x += w
    return y


class MapView:
    """Equirectangular projection for a small window of the middle Yangzi."""

    def __init__(self, c, x, y, w, lon0, lon1, lat0, lat1):
        self.c, self.x, self.y, self.w = c, x, y, w
        self.lon0, self.lat0 = lon0, lat0
        self.k = w / (lon1 - lon0)
        self.h = (lat0 - lat1) * self.k / 0.866
        self.clip = f"clip{len(c.body)}{int(w)}"

    def p(self, lat, lon):
        return self.x + (lon - self.lon0) * self.k, self.y + (self.lat0 - lat) * self.k / 0.866

    def path(self, points):
        pts = [self.p(*pt) for pt in points]
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)

    def start(self):
        c = self.c
        c.add(f'<clipPath id="{self.clip}"><rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h:.1f}" rx="10"/></clipPath>')
        c.add(f'<rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h:.1f}" rx="10" fill="#f6efdc" stroke="{FRAME}"/>')
        c.add(f'<g clip-path="url(#{self.clip})">')

    def end(self):
        self.c.add("</g>")

    def river(self, points, width=2.2, color=WATER):
        self.c.add(f'<path d="{self.path(points)}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')

    def marsh(self, lat, lon, rx, ry):
        x, y = self.p(lat, lon)
        self.c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx * self.k:.1f}" ry="{ry * self.k / 0.866:.1f}" fill="{MARSH}" stroke="{WATER}" stroke-width="1" stroke-dasharray="2 3" opacity="0.9"/>')

    def outline(self, points):
        self.c.add(f'<path d="{self.path(points)}Z" fill="none" stroke="{WATER}" stroke-width="1.2" stroke-dasharray="5 4"/>')

    def hills(self, points, step=13):
        pts = [self.p(*pt) for pt in points]
        marks = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            n = max(1, int(length // step))
            for i in range(n):
                t = i / n
                x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                marks.append(f"M{x - 6:.1f} {y + 5:.1f}L{x:.1f} {y - 6:.1f}L{x + 6:.1f} {y + 5:.1f}")
        self.c.add(f'<path d="{"".join(marks)}" fill="none" stroke="{HILL}" stroke-width="1.8" stroke-linejoin="round"/>')

    def route(self, points, color, width=4, dash=None, head=True):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.c.add(f'<path d="{self.path(points)}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"{extra}/>')
        if head:
            (x1, y1), (x2, y2) = self.p(*points[-2]), self.p(*points[-1])
            dx, dy = x2 - x1, y2 - y1
            length = (dx * dx + dy * dy) ** 0.5
            ux, uy = dx / length, dy / length
            px, py = -uy, ux
            a = (x2 - ux * 13 + px * 8, y2 - uy * 13 + py * 8)
            b = (x2 - ux * 13 - px * 8, y2 - uy * 13 - py * 8)
            self.c.add(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{x2:.1f} {y2:.1f}L{b[0]:.1f} {b[1]:.1f}Z" fill="{color}" stroke="{color}" stroke-width="1.5" stroke-linejoin="round"/>')

    def city(self, lat, lon, label, dx=8, dy=5, size=14, weight=700, color=INK, anchor="start", dot=INK, r=4.5):
        x, y = self.p(lat, lon)
        if dot:
            self.c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{dot}" stroke="{PAPER}" stroke-width="1.5"/>')
        self.halo(x + dx, y + dy, label, size, weight, color, anchor)

    def halo(self, x, y, label, size, weight, color, anchor="start"):
        """Text with a paper colored plate behind it so it stays readable over lines."""
        w = self.c.fonts.width(label, size, weight)
        left = x - (w / 2 if anchor == "middle" else w if anchor == "end" else 0)
        self.c.add(f'<rect x="{left - 3:.1f}" y="{y - size * 0.95:.1f}" width="{w + 6:.1f}" height="{size * 1.3:.1f}" rx="3" fill="#f6efdc" opacity="0.85"/>')
        self.c.text(x, y, label, size, weight, color, anchor)

    def chip(self, lat, lon, label, color, bg, dash=False, size=15):
        x, y = self.p(lat, lon)
        w = self.c.fonts.width(label, size, 700) + 20
        self.c.box(x - w / 2, y - size - 3, w, size + 13, fill=bg, stroke=color, rx=8, dash=dash, width=1.5)
        self.c.text(x, y + 2, label, size, 700, color, "middle")


YANGZI = [(30.85, 110.4), (30.75, 111.0), (30.62, 111.35), (30.42, 111.75), (30.33, 112.2), (30.0, 112.35),
          (29.72, 112.45), (29.8, 112.9), (29.45, 113.15), (29.62, 113.4), (29.87, 113.65), (30.0, 113.95),
          (30.25, 114.1), (30.55, 114.3), (30.4, 114.85), (30.2, 115.1), (29.85, 115.55), (29.72, 116.0),
          (29.75, 116.2), (30.1, 116.6), (30.5, 117.05), (30.95, 117.8), (31.35, 118.4)]
HAN = [(32.7, 110.4), (32.55, 111.5), (32.15, 111.95), (32.03, 112.15), (31.7, 112.25), (31.17, 112.58),
       (30.62, 112.9), (30.37, 113.45), (30.62, 113.85), (30.56, 114.28)]
YU = [(33.3, 112.5), (32.5, 112.35), (32.06, 112.17)]
XIANG = [(25.5, 111.0), (26.0, 111.3), (26.42, 111.6), (26.9, 112.6), (27.85, 112.92), (28.2, 112.96),
         (28.68, 112.88), (29.0, 112.95), (29.42, 113.12)]
ZI = [(26.9, 110.4), (27.3, 111.4), (28.1, 112.0), (28.6, 112.4), (28.85, 112.6)]
YUAN = [(27.9, 110.4), (28.45, 111.2), (29.03, 111.7), (28.95, 112.1)]
LI = [(29.55, 110.4), (29.63, 111.2), (29.6, 111.75), (29.45, 112.1), (29.2, 112.4)]
GAN = [(25.3, 114.9), (25.85, 114.93), (26.4, 115.0), (27.1, 114.98), (27.8, 115.4), (28.05, 115.55),
       (28.68, 115.88), (29.0, 116.0), (29.4, 116.05), (29.73, 116.2)]
YUANSHUI = [(27.62, 113.85), (27.8, 114.4), (27.8, 114.93), (28.05, 115.55)]
LUSHUI = [(27.62, 113.85), (27.65, 113.5), (27.85, 113.15)]
DONGTING_TODAY = [(29.45, 112.95), (29.3, 112.75), (29.1, 112.2), (28.95, 112.0), (28.8, 112.3),
                  (28.75, 112.75), (28.95, 113.0), (29.25, 113.1)]
POYANG_TODAY = [(29.72, 116.15), (29.3, 115.95), (28.95, 115.95), (28.75, 116.2), (28.85, 116.6),
                (29.1, 116.75), (29.4, 116.4), (29.6, 116.25)]
HILLS = {
    "mufu": [(29.0, 113.55), (29.2, 114.1), (29.35, 114.6)],
    "jiuling": [(28.6, 114.35), (28.8, 114.85), (28.95, 115.25)],
    "luoxiao": [(26.2, 113.95), (26.8, 114.05), (27.35, 114.1)],
    "wugong": [(27.4, 114.25), (27.5, 114.6)],
}


def base_map(m, zh, hill_labels=True):
    m.start()
    m.outline(DONGTING_TODAY)
    m.outline(POYANG_TODAY)
    m.marsh(29.05, 112.5, 0.55, 0.32)
    m.marsh(30.05, 113.05, 0.55, 0.22)
    m.marsh(29.25, 116.2, 0.32, 0.4)
    for name, pts in HILLS.items():
        m.hills(pts)
    for pts in (HAN, YU, XIANG, ZI, YUAN, LI, GAN, YUANSHUI, LUSHUI):
        m.river(pts, 1.8)
    m.river(YANGZI, 4.2)
    m.end()
    if hill_labels:
        for lat, lon, zh_label, en_label in ((29.0, 114.45, "幕阜山", "Mufu Mts"), (28.48, 114.9, "九岭山", "Jiuling Mts"),
                                              (26.9, 114.25, "罗霄山", "Luoxiao Mts"), (27.62, 114.7, "武功山", "Wugong Mts")):
            if m.lat0 >= lat >= m.lat0 - m.h * 0.866 / m.k:
                x, y = m.p(lat, lon)
                m.halo(x, y, zh_label if zh else en_label, 13, 500, HILL)


def CONTROL_LEGEND(zh):
    return [
        ("box", BLUE, "曹军驻守" if zh else "Held by Cao's troops"),
        ("box", PURPLE, "双方分据" if zh else "Divided"),
        ("dash", NOMINAL, "名义归附" if zh else "Nominal submission"),
        ("box", RED, "孙权" if zh else "Sun Quan"),
        ("line", GREEN, "刘备撤退" if zh else "Liu Bei's retreat"),
        ("marsh", WATER, "汉末湖沼" if zh else "Wetlands around 208"),
        ("dash", WATER, "今日湖面" if zh else "Modern lake outline"),
        ("hill", HILL, "山地" if zh else "Hills"),
    ]


def control(fonts, zh):
    probe = Canvas(fonts, 0, "", "", zh)
    m_probe = MapView(probe, 36, 0, 648, 110.4, 117.0, 32.75, 25.6)
    map_top = 150
    legend_y = map_top + m_probe.h + 34
    height = round(legend_rows(probe, 36, legend_y, CONTROL_LEGEND(zh)) + 34)
    c = Canvas(fonts, height, "建安十三年荆州控制格局" if zh else "Control of Jing Province in 208",
               "208年秋冬荆州各郡的实际控制状态与各方军队动向。" if zh else "Who held each commandery of Jing Province in the autumn and winter of 208, and how the armies moved.", zh)
    c.frame("208年秋冬：降表上的荆州与到手的荆州" if zh else "Jing Province in 208: on paper and on the ground",
            "示意图，水系为今日走向。据《三国志》《资治通鉴》卷六十五整理" if zh else "Schematic, modern river courses. After the Records and the Comprehensive Mirror")
    m = MapView(c, 36, map_top, 648, 110.4, 117.0, 32.75, 25.6)
    base_map(m, zh)
    # commandery status chips
    held, held_bg = BLUE, BLUE_BG
    m.chip(32.55, 113.6, "南阳郡" if zh else "Nanyang", held, held_bg)
    m.chip(31.25, 111.35, "南郡" if zh else "Nan", held, held_bg)
    m.chip(31.5, 114.45, "江夏郡" if zh else "Jiangxia", PURPLE, PURPLE_BG)
    m.chip(28.35, 110.95, "武陵郡" if zh else "Wuling", NOMINAL, PAPER, dash=True)
    m.chip(27.25, 112.75, "长沙郡" if zh else "Changsha", NOMINAL, PAPER, dash=True)
    m.chip(26.85, 111.05, "零陵郡" if zh else "Lingling", NOMINAL, PAPER, dash=True)
    m.chip(26.05, 113.75, "桂阳郡" if zh else "Guiyang", NOMINAL, PAPER, dash=True)
    m.chip(27.45, 115.95, "豫章郡" if zh else "Yuzhang", RED, RED_BG)
    # movements
    m.route([(32.52, 112.36), (32.06, 112.17), (31.4, 112.0), (30.82, 111.79), (30.42, 112.12)], BLUE, width=4)
    m.route([(30.28, 112.3), (29.95, 112.5), (29.62, 112.75), (29.42, 113.05), (29.6, 113.35), (29.8, 113.55)], BLUE, width=3.5, dash="9 6")
    m.route([(30.82, 111.79), (30.85, 112.5), (30.72, 113.2), (30.62, 113.9), (30.56, 114.22)], GREEN, width=3.5, dash="2 7")
    m.route([(30.56, 114.3), (30.42, 114.8)], GREEN, width=3.5, dash="2 7")
    m.route([(29.62, 115.85), (29.9, 115.45), (30.25, 115.05), (30.35, 114.6), (30.15, 114.1), (29.92, 113.75)], RED, width=3.5)
    # cities
    m.city(32.52, 112.36, "新野" if zh else "Xinye")
    m.city(32.03, 112.14, "襄阳" if zh else "Xiangyang", dx=-8, anchor="end")
    m.city(30.82, 111.79, "当阳长坂" if zh else "Changban", dx=-8, anchor="end")
    m.city(30.35, 112.19, "江陵" if zh else "Jiangling", dx=-8, dy=18, anchor="end", size=16)
    m.city(30.56, 114.27, "夏口" if zh else "Xiakou", dx=-6, dy=-10, anchor="end")
    m.city(30.38, 114.85, "樊口" if zh else "Fankou", dx=8, dy=-8)
    m.city(29.65, 115.9, "柴桑" if zh else "Chaisang", dx=8, dy=16)
    m.city(29.37, 113.1, "巴丘" if zh else "Baqiu", dx=-8, dy=14, anchor="end")
    m.city(28.2, 112.97, "临湘" if zh else "Linxiang", dx=8)
    m.city(29.03, 111.69, "临沅" if zh else "Linyuan", dx=-8, dy=-6, anchor="end")
    m.city(26.42, 111.61, "泉陵" if zh else "Quanling", dx=8)
    m.city(25.79, 113.03, "郴" if zh else "Chen", dx=8)
    m.city(28.68, 115.89, "南昌" if zh else "Nanchang", dx=-8, anchor="end")
    x, y = m.p(29.87, 113.63)
    c.add(f'<path d="M{x:.1f} {y - 9:.1f}L{x + 3:.1f} {y - 3:.1f}L{x + 9:.1f} {y - 2:.1f}L{x + 4:.1f} {y + 3:.1f}L{x + 6:.1f} {y + 9:.1f}L{x:.1f} {y + 6:.1f}L{x - 6:.1f} {y + 9:.1f}L{x - 4:.1f} {y + 3:.1f}L{x - 9:.1f} {y - 2:.1f}L{x - 3:.1f} {y - 3:.1f}Z" fill="{RED}" stroke="{PAPER}" stroke-width="1"/>')
    m.halo(x + 12, y + 24, "赤壁" if zh else "Red Cliffs", 15, 700, RED, "start")
    # movement notes
    notes = [
        (32.3, 112.55, ["九月 曹操南下"] if zh else ["Month 9: Cao moves south"], BLUE, "start"),
        (29.75, 111.0, ["冬 水陆俱下"] if zh else ["Winter: east by", "water and land"], BLUE, "start"),
        (31.05, 111.95, ["刘备经汉津至夏口"] if zh else ["Liu Bei via Hanjin"], GREEN, "start"),
        (30.75, 115.15, ["周瑜率三万人西上"] if zh else ["Zhou Yu, 30,000 men"], RED, "start"),
        (27.85, 110.5, ["长江以南四郡名义归附，", "未见曹军进驻"] if zh else ["Four commanderies south", "of the river: nominal only"], NOMINAL, "start"),
        (29.2, 116.0, ["孙权驻柴桑"] if zh else ["Sun Quan at Chaisang"], RED, "middle"),
        (31.22, 114.45, ["文聘与刘琦各称江夏太守"] if zh else ["Wen Pin and Liu Qi both", "claim the governorship"], PURPLE, "middle"),
    ]
    for lat, lon, lines, color, anchor in notes:
        x, y = m.p(lat, lon)
        for i, line in enumerate(lines):
            m.halo(x, y + i * 18, line, 14 if color != PURPLE else 13, 700 if color != PURPLE else 500, color, anchor)
    legend_rows(c, 36, legend_y, CONTROL_LEGEND(zh))
    c.save("control")
    return height


def ROUTES_LEGEND(zh):
    return [
        ("line", BLUE, "顺江" if zh else "River"),
        ("line", "#b5651d", "南岸陆路" if zh else "South bank"),
        ("line", PURPLE, "内陆绕行" if zh else "Inland"),
        ("marsh", WATER, "汉末湖沼" if zh else "Wetlands around 208"),
        ("dash", WATER, "今日湖面" if zh else "Modern lake outline"),
        ("hill", HILL, "山地" if zh else "Hills"),
    ]


def routes(fonts, zh):
    cards = [
        (BLUE, "顺江水陆俱下" if zh else "Down the river, by water and land",
         "船运兵粮，运量最大" if zh else "Boats carry troops and grain",
         "必须在江面上击败吴军" if zh else "Must beat the Wu fleet on the river"),
        ("#b5651d", "沿南岸陆路东进" if zh else "Overland along the south bank",
         "补给仍要靠船" if zh else "Supplies still go by boat",
         "湖沼河口处处可被截断" if zh else "Cut at every lake and river mouth"),
        (PURPLE, "经长沙越山入豫章" if zh else "Inland via Changsha to Yuzhang",
         "分水岭一段只能人背畜驮" if zh else "Porters and pack animals over the watershed",
         "路远，夏口联军留在侧后" if zh else "Long, with the Xiakou allies behind"),
    ]
    probe = Canvas(fonts, 0, "", "", zh)
    m_probe = MapView(probe, 36, 0, 648, 111.5, 117.0, 31.0, 27.35)
    card_w, gap = 209, 10.5
    def card_h(card):
        _, title, a, b = card
        return (probe.lines_height(title, 16, 700, card_w - 24, 1.3) + probe.lines_height(a, 14, 500, card_w - 24, 1.35)
                + probe.lines_height(b, 14, 500, card_w - 24, 1.35) + 34)
    ch = round(max(card_h(card) for card in cards))
    map_top = 140
    legend_y = map_top + m_probe.h + 32
    cards_top = legend_rows(probe, 36, legend_y, ROUTES_LEGEND(zh)) + 30
    height = round(cards_top + ch + 30)
    c = Canvas(fonts, height, "从江陵攻吴的三条路线" if zh else "Three ways east from Jiangling",
               "顺江、沿南岸和经长沙入豫章三条路线的地形、补给与侧翼风险。" if zh else "Terrain, supply, and flank risk on three routes from Jiangling toward Wu.", zh)
    c.frame("三条东进路线，都绕不开长江" if zh else "Three routes east, all tied to the river",
            "示意图，水系为今日走向，虚线湖岸为今日湖面" if zh else "Schematic. Rivers follow modern courses. Dashed shores show modern lakes")
    m = MapView(c, 36, map_top, 648, 111.5, 117.0, 31.0, 27.35)
    base_map(m, zh)
    orange = "#b5651d"
    river_route = [(30.33, 112.2), (30.0, 112.35), (29.72, 112.45), (29.8, 112.9), (29.45, 113.15), (29.62, 113.4),
                   (29.87, 113.65), (30.0, 113.95), (30.25, 114.1), (30.55, 114.3), (30.4, 114.85), (30.2, 115.1),
                   (29.85, 115.55), (29.7, 115.85)]
    m.route(river_route, BLUE, width=6)
    m.route([(30.3, 112.24), (29.95, 112.55), (29.62, 112.72), (29.3, 113.05), (29.45, 113.45), (29.68, 113.75),
             (29.9, 114.1), (30.1, 114.5), (30.18, 114.95), (29.85, 115.35), (29.62, 115.8)], orange, width=3.5, dash="10 6")
    m.route([(30.3, 112.16), (29.85, 112.05), (29.35, 112.2), (28.8, 112.65), (28.25, 112.9), (27.75, 113.2),
             (27.63, 113.55), (27.62, 113.85), (27.8, 114.4), (27.8, 114.93), (28.05, 115.5), (28.6, 115.82)], PURPLE, width=3.5, dash="2 7")
    m.route([(28.75, 115.95), (29.1, 116.15), (29.45, 116.5)], PURPLE, width=2.5, dash="2 6")
    for lat, lon in ((29.45, 113.15), (29.87, 113.65), (30.4, 114.85), (29.85, 115.55)):
        x, y = m.p(lat, lon)
        c.add(f'<path d="M{x - 7:.1f} {y - 7:.1f}L{x + 7:.1f} {y + 7:.1f}M{x + 7:.1f} {y - 7:.1f}L{x - 7:.1f} {y + 7:.1f}" stroke="{RED}" stroke-width="3" stroke-linecap="round"/>')
    m.city(30.35, 112.19, "江陵" if zh else "Jiangling", dx=-8, dy=-6, anchor="end", size=16)
    m.city(30.56, 114.27, "夏口" if zh else "Xiakou", dx=-6, dy=-12, anchor="end")
    m.city(29.65, 115.9, "柴桑" if zh else "Chaisang", dx=8, dy=-8)
    m.city(28.2, 112.97, "长沙" if zh else "Changsha", dx=-8, dy=4, anchor="end")
    m.city(28.68, 115.89, "豫章" if zh else "Yuzhang", dx=-8, dy=-8, anchor="end")
    m.city(29.37, 113.1, "巴丘" if zh else "Baqiu", dx=-8, dy=16, anchor="end", dot=None)
    m.city(27.8, 114.4, "宜春" if zh else "Yichun", dx=0, dy=22, anchor="middle")
    for lat, lon, label, color, size in (
        (29.05, 112.5, "洞庭一带河网湖沼" if zh else "Dongting wetlands", WATER, 13),
        (30.05, 113.05, "江汉湖沼" if zh else "Jianghan marshes", WATER, 13),
        (29.12, 116.62, "今鄱阳湖" if zh else "Modern Poyang", WATER, 13),
        (28.35, 116.4, "汉末多为河网平原" if zh else "River plain in 208", WATER, 13),
        (29.5, 116.45, "回到长江" if zh else "Back to the river", PURPLE, 14),
        (30.75, 115.3, "吴军可从江面截击" if zh else "Wu ships strike from the river", RED, 14),
        (28.0, 113.95, "湘赣分水岭" if zh else "Xiang and Gan watershed", HILL, 14),
    ):
        x, y = m.p(lat, lon)
        m.halo(x, y, label, size, 700, color, "middle")
    legend_rows(c, 36, legend_y, ROUTES_LEGEND(zh))
    x = 36
    for color, title, a, b in cards:
        c.box(x, cards_top, card_w, ch, fill=CARD, stroke=color, width=1.5)
        c.add(f'<rect x="{x:.1f}" y="{cards_top}" width="{card_w}" height="6" rx="3" fill="{color}"/>')
        y = cards_top + 30
        n = c.paragraph(x + 12, y, title, card_w - 24, size=16, weight=700, fill=color, leading=1.3)
        y += n * 16 * 1.3 + 4
        n = c.paragraph(x + 12, y, a, card_w - 24, size=14, leading=1.35)
        y += n * 14 * 1.35
        c.paragraph(x + 12, y, b, card_w - 24, size=14, fill=RED, leading=1.35)
        x += card_w + gap
    c.save("routes")
    return height


def choices(fonts, zh):
    rows = [
        ("荆州消化程度" if zh else "Hold on Jing Province",
         "有时间整编降军，派员接管江南诸郡，积蓄粮草" if zh else "Time to absorb the surrendered army, take over the southern commanderies, and store grain",
         "荆州人心向孙刘，抚安难以奏效，裴松之以曹仁守江陵失败为证" if zh else "Local loyalty leans to Sun and Liu, so calming the province will not work. Pei cites Cao Ren's loss of Jiangling"),
        ("孙刘整合速度" if zh else "Speed of the Sun and Liu alliance",
         "孙刘有时间巩固同盟，刘备可抢先收取江南四郡" if zh else "Sun and Liu gain time to settle the alliance, and Liu Bei may take the four southern commanderies first",
         "趁刘备新败、同盟初成时出击，周瑜只带来三万人" if zh else "Strike while Liu Bei is beaten and the alliance is new. Zhou Yu brings only 30,000 men"),
        ("关中西北隐患" if zh else "Threat in the northwest",
         "主力难以长期驻在南方，马超、韩遂仍在关西" if zh else "The main army cannot stay south for long while Ma Chao and Han Sui hold the northwest",
         "正因关右不稳，曹操不能坐等江东自降，只能速战" if zh else "Because the northwest is unsettled, Cao cannot wait for Wu to yield and must fight soon"),
        ("季节与后勤" if zh else "Season and supply",
         "可以避开隆冬，就地征粮，减少水土不服" if zh else "Avoid midwinter, feed the army locally, and let northern troops adjust",
         "隆冬缺草料，北方士卒不服水土，周瑜战前已料到疾病" if zh else "Midwinter, no fodder, troops unused to the south. Zhou Yu predicted sickness before the battle"),
    ]
    result = "实际结果：曹操选择急攻。冬季在赤壁失利，军中大疫，引军北还。曹仁守江陵一年多后弃城，江南四郡归附刘备。" if zh else \
        "What happened: Cao attacked at once. He lost at Red Cliffs in winter, plague spread through his army, and he went north. Cao Ren left Jiangling after more than a year, and the four southern commanderies went over to Liu Bei."
    probe = Canvas(fonts, 0, "", "", zh)
    label_w, col_w, gap = 140, 244, 10
    xs = (36, 36 + label_w + gap, 36 + label_w + gap + col_w + gap)
    heights = [round(max(probe.lines_height(label, 16, 700, label_w - 24, 1.3),
                         probe.lines_height(a, 15, 500, col_w - 24, 1.4),
                         probe.lines_height(b, 15, 500, col_w - 24, 1.4)) + 28) for label, a, b in rows]
    head_top = 140
    head_h = 64
    top = head_top + head_h + gap
    result_h = round(probe.lines_height(result, 15, 700, 608, 1.4) + 30)
    rows_bottom = top + sum(heights) + gap * (len(rows) - 1)
    height = round(rows_bottom + 18 + result_h + 30)
    c = Canvas(fonts, height, "208年的战略抉择：急攻与缓图" if zh else "The choice of 208: attack now or consolidate",
               "贾诩先安荆州与裴松之乘势取吴两种主张在四个约束上的权衡。" if zh else "How Jia Xu's plan to consolidate and Pei Songzhi's case for attacking compare on four constraints.", zh)
    c.frame("急攻还是缓图：四个约束下的权衡" if zh else "Attack now or wait: four constraints",
            "作者据《三国志》正文与裴注整理，引语见正文" if zh else "Compiled by the author from the Records and Pei Songzhi's notes")
    heads = [("约束" if zh else "Constraint", INK, SAND), ("缓图：贾诩先安荆州" if zh else "Wait: Jia Xu's plan", GREEN, GREEN_BG),
             ("急攻：裴松之的辩护" if zh else "Attack: Pei Songzhi's case", BLUE, BLUE_BG)]
    for (label, color, bg), x, w in zip(heads, xs, (label_w, col_w, col_w)):
        c.box(x, head_top, w, head_h, fill=bg, stroke=color, width=1.5)
        c.paragraph(x + w / 2, head_top + 39, label, w - 20, size=16, weight=700, fill=color, anchor="middle")
    y = top
    for (label, a, b), h in zip(rows, heights):
        c.box(xs[0], y, label_w, h, fill=SAND, stroke=FRAME)
        c.paragraph(xs[0] + 12, y + 28, label, label_w - 24, size=16, weight=700, leading=1.3)
        c.box(xs[1], y, col_w, h, fill=CARD, stroke=GREEN)
        c.paragraph(xs[1] + 12, y + 27, a, col_w - 24, size=15, leading=1.4)
        c.box(xs[2], y, col_w, h, fill=CARD, stroke=BLUE)
        c.paragraph(xs[2] + 12, y + 27, b, col_w - 24, size=15, leading=1.4)
        y += h + gap
    ry = rows_bottom + 18
    c.box(36, ry, 648, result_h, fill=RED_BG, stroke=RED, width=1.5)
    c.paragraph(56, ry + 30, result, 608, size=15, weight=700, leading=1.4)
    c.save("choices")
    return height


def main():
    fonts = Fonts(sys.argv[1] if len(sys.argv) > 1 else "/tmp/qin-fonts")
    for zh in (True, False):
        print("control", zh, control(fonts, zh))
        print("routes", zh, routes(fonts, zh))
        print("choices", zh, choices(fonts, zh))


if __name__ == "__main__":
    main()
