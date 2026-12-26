"""Render the bilingual figures for the essay on drifting away in space.

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the Fontsource Noto Sans SC 5.3.1 files
noto-sans-sc-chinese-simplified-500-normal.woff2 and
noto-sans-sc-chinese-simplified-700-normal.woff2 (see README.md).
Requires fonttools and brotli.
"""
from pathlib import Path
import json
import math
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/adrift-in-space"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
GOLD, GOLD_BG = "#8a6420", "#f4e8cb"
BLUE, BLUE_BG, RED, RED_BG, CARD, SAND = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0", "#efe6d2"
GREEN, GREEN_BG = "#3f6b3a", "#e2ebdc"
NIGHT, SUIT = "#1d3444", "#f7f4ec"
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


def suited(c, x, y, s=1.0, pack=None, bare=False):
    """A small floating figure, about 46 by 62 units at scale 1, centered on x, y."""
    body, line = (SUIT, INK) if not bare else ("#e6c7ab", INK)
    parts = []
    if pack:
        parts.append(f'<rect x="-17" y="-16" width="34" height="32" rx="5" fill="{pack}" stroke="{line}" stroke-width="1.6"/>')
    limb = f'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    limbs = "M-9 -8L-21 -1L-23 9M9 -8L21 -3L25 -13M-5 14L-9 26L-6 36M5 14L10 25L8 35"
    width = 9 if not bare else 6.5
    parts.append(f'<path d="{limbs}" {limb} stroke="{line}" stroke-width="{width + 3}"/><path d="{limbs}" {limb} stroke="{body}" stroke-width="{width}"/>')
    parts.append(f'<rect x="-11" y="-14" width="22" height="31" rx="8" fill="{body}" stroke="{line}" stroke-width="1.6"/>')
    if bare:
        parts.append(f'<circle cx="0" cy="-23" r="9" fill="{body}" stroke="{line}" stroke-width="1.6"/>')
    else:
        parts.append(f'<circle cx="0" cy="-23" r="12" fill="{body}" stroke="{line}" stroke-width="1.6"/><rect x="-8" y="-29" width="16" height="11" rx="5.5" fill="{GOLD}"/>')
    c.add(f'<g transform="translate({x} {y}) rotate(12) scale({s})">{"".join(parts)}</g>')


def icon(c, kind, x, y):
    """Scene icons on a round night sky, 84 units across."""
    c.add(f'<circle cx="{x}" cy="{y}" r="42" fill="{NIGHT}"/>')
    for dx, dy in ((-24, -22), (18, -30), (30, 6), (-32, 8), (6, 33), (-12, 30)):
        c.add(f'<circle cx="{x + dx}" cy="{y + dy}" r="1.3" fill="{SUIT}" opacity="0.8"/>')
    if kind == "capsule":
        c.add(f'<path d="M{x - 17} {y + 14}Q{x - 15} {y - 16} {x} {y - 20}Q{x + 15} {y - 16} {x + 17} {y + 14}Q{x} {y + 23} {x - 17} {y + 14}Z" fill="{SUIT}" stroke="{INK}" stroke-width="1.6"/>')
        c.add(f'<circle cx="{x - 3}" cy="{y - 2}" r="5" fill="{BLUE}"/>')
        c.add(f'<path d="M{x + 14} {y - 8}l12 -8M{x + 16} {y - 2}l15 -3M{x + 17} {y + 4}l13 3" fill="none" stroke="#e9a28f" stroke-width="2.4" stroke-linecap="round"/>')
    elif kind == "umbilical":
        c.add(f'<rect x="{x - 40}" y="{y - 13}" width="22" height="26" rx="3" fill="{MUTED}" stroke="{SUIT}" stroke-width="1.4"/>')
        c.add(f'<path d="M{x - 18} {y + 4}q8 16 24 2" fill="none" stroke="#e0b65c" stroke-width="2.6"/>')
        suited(c, x + 11, y, 0.72)
    elif kind == "mmu":
        suited(c, x, y + 1, 0.9, pack="#d9d5c9")
    elif kind == "safer":
        suited(c, x + 4, y + 1, 0.8, pack="#c9d6dc")
        c.add(f'<path d="M{x - 13} {y - 10}l-12 -6M{x - 14} {y - 4}l-14 -1M{x - 13} {y + 3}l-12 4" fill="none" stroke="#bcd7e2" stroke-width="2.4" stroke-linecap="round"/>')
    elif kind == "station":
        c.add(f'<path d="M{x - 34} {y - 21}H{x + 34}" stroke="{SUIT}" stroke-width="4" stroke-linecap="round"/><path d="M{x - 22} {y - 21}v-9M{x + 22} {y - 21}v-9" stroke="#e0b65c" stroke-width="6"/>')
        c.add(f'<path d="M{x - 28} {y - 19}Q{x - 34} {y + 18} {x - 5} {y + 10}M{x + 12} {y - 19}Q{x + 18} {y - 4} {x + 6} {y + 7}" fill="none" stroke="#e0b65c" stroke-width="2.2"/>')
        suited(c, x + 1, y + 9, 0.66, pack="#c9d6dc")


def boundary(fonts, zh):
    rows = [
        ("1971年", "capsule", "联盟11号在返航途中失压", "高度129至168公里，各家记载不同，都在卡门线以上。三人遇难", "返回舱自动落地，遗体回到地面", RED),
        ("1977年", "umbilical", "罗曼年科探身舱外，安全绳没有扣好", "两位当事人后来都说并无危险", "供电和通信缆线仍连着空间站", GOLD),
        ("1984年", "mmu", "麦坎德利斯完成首次无绳太空行走", "最远离开挑战者号约98米", "载人机动装置，加上能开过来接人的航天飞机", BLUE),
        ("1994年", "safer", "SAFER应急推进背包首次试飞", "空间站不能掉头追人，要靠自己飞回来", "氮气推进，能自动止住翻滚", BLUE),
        ("空间站时代", "station", "出舱的人同时有三层保护", "SAFER除了测试，截至2017年从未派上用场", "长绳、短绳、SAFER", GREEN),
    ] if zh else [
        ("1971", "capsule", "Soyuz 11 loses pressure on the way home", "At 129 to 168 km by different accounts, all in space. Three die", "the capsule, which landed by itself with the bodies", RED),
        ("1977", "umbilical", "Romanenko leans out, tether unfastened", "Both men later said there had been no danger", "an umbilical still joined to the station", GOLD),
        ("1984", "mmu", "McCandless makes the first spacewalk with no tether", "About 98 m from Challenger at the farthest", "his maneuvering unit, with the shuttle in reserve", BLUE),
        ("1994", "safer", "First test flight of the SAFER rescue pack", "A station cannot turn back, so a person must fly home alone", "nitrogen thrusters that also stop a tumble", BLUE),
        ("Station era", "station", "Three layers on every spacewalker", "As of 2017 SAFER had never been used outside of tests", "long tether, short tether, SAFER", GREEN),
    ]
    tag = "靠什么回来：" if zh else "Brought back by: "
    probe = Canvas(fonts, 0, "", "", zh)
    x_card, w_card = 146, 538
    inner = w_card - 32
    sizes = []
    for _, _, head, note, back, _ in rows:
        h = probe.lines_height(head, 18, 700, inner, 1.3) + probe.lines_height(note, 15, 500, inner, 1.4) + probe.lines_height(tag + back, 15, 700, inner, 1.4)
        sizes.append(max(round(h + 40), 112))
    top, gap = 138, 16
    band = 84
    height = round(top + sum(sizes) + gap * len(rows) + band + 34)
    c = Canvas(fonts, height, "载人航天史上最接近太空边界的时刻" if zh else "Moments when spaceflight came closest to the boundary",
               "从1971年到空间站时代，每一次都有东西把人带回来。" if zh else "From 1971 to the station era, something each time brought people back.", zh)
    c.frame("为什么没有人漂失" if zh else "Why no one has drifted away",
            "五个节点，以及每一次把人带回来的东西" if zh else "Five moments, and what brought people back each time")
    y = top
    for i, ((era, kind, head, note, back, color), h) in enumerate(zip(rows, sizes)):
        cy = y + h / 2
        if i < len(rows) - 1:
            c.add(f'<path d="M88 {cy + 58:.1f}V{y + h + gap + sizes[i + 1] / 2 - 46:.1f}" fill="none" stroke="{FRAME}" stroke-width="3"/>')
        icon(c, kind, 88, round(cy - 8))
        c.text(88, cy + 51, era, 16 if zh else 15, 700, color, "middle")
        c.box(x_card, y, w_card, h, fill={RED: RED_BG, GOLD: GOLD_BG, BLUE: BLUE_BG, GREEN: GREEN_BG}[color], stroke=color)
        block = probe.lines_height(head, 18, 700, inner, 1.3) + probe.lines_height(note, 15, 500, inner, 1.4) + probe.lines_height(tag + back, 15, 700, inner, 1.4) + 6
        ty = y + (h - block) / 2 + 17
        ty += c.paragraph(x_card + 16, ty, head, inner, 18, 700, INK, 1.3) * 18 * 1.3
        ty += c.paragraph(x_card + 16, ty, note, inner, 15, 500, MUTED, 1.4) * 21 + 4
        c.paragraph(x_card + 16, ty, tag + back, inner, 15, 700, color, 1.4)
        y += h + gap
    c.box(36, y, 648, band, fill=NIGHT, stroke=NIGHT)
    c.text(80, y + 60, "0", 54, 700, "#f0cf86", "middle")
    c.text(124, y + 37, "漂走以后没有回来的人数" if zh else "People who drifted off and never returned", 19, 700, SUIT)
    c.text(124, y + 63, "1965年至2025年9月，两百七十多人做过太空行走" if zh else "Over 270 spacewalkers, 1965 to September 2025", 15, 500, "#c5d3da")
    c.save("boundary")
    return height


def two_paths(fonts, zh):
    """Solid boxes have observations or tests behind them. Dashed ones are inferred."""
    if zh:
        heads = [("留在密封的宇航服里", "先腐败"), ("直接暴露在真空中", "先风干")]
        left = [("细胞自溶", "死后几小时内开始", 1), ("厌氧细菌产气", "甲烷、二氧化碳、硫化氢", 1), ("肿胀，内压上升", "热和潮湿加快，寒冷减慢", 1), ("泄压阀排气", "开启压力比平时高一成左右", 0), ("密封老化，慢慢漏光", "阀门若堵住，某处接缝先失守", 0)]
        right = [("体表水分汽化，组织肿胀", "皮肤和血管兜得住，不会炸开", 1), ("缓慢降温", "只能靠蒸发和热辐射，不会瞬间结冰", 1), ("持续失水", "没有水，细菌无法繁殖", 1), ("腐败停下来", "没有蝇蛆，细菌多半只是停工", 0), ("类似冻干的木乃伊", "收缩、变硬，不会烂成白骨", 0)]
        leg = ["有观测、实验或手册依据", "推断，没有人见过"]
        foot = "两条路上都没有电影里的爆炸"
        title, sub = "同一具身体，两条路", "差别只在有没有一层密封的宇航服"
    else:
        heads = [("Inside a sealed suit", "Decay comes first"), ("In open vacuum", "Drying comes first")]
        left = [("Cells break down", "Begins within hours of death", 1), ("Gut bacteria make gas", "Methane, CO2, hydrogen sulfide", 1), ("Swelling, rising pressure", "Heat speeds it up, cold slows it", 1), ("Relief valve vents", "Opens at about a tenth above normal", 0), ("Seals age, gas leaks out", "If the valve blocks, a seam gives way", 0)]
        right = [("Water boils off, tissue swells", "Skin and vessels hold, no explosion", 1), ("Slow cooling", "No air to carry the heat away", 1), ("Steady loss of water", "Without it bacteria cannot multiply", 1), ("Decay stops", "No maggots, and most bacteria go idle", 0), ("A freeze dried mummy", "Shrunken and hard, not a skeleton", 0)]
        leg = ["Observed, tested, or in manuals", "Inferred, never seen"]
        foot = "Neither path has the explosion seen in films"
        title, sub = "One body, two paths", "The only difference is one sealed layer"
    top, w, gap = 318, 306, 26
    probe = Canvas(fonts, 0, "", "", zh)
    step = max(round(probe.lines_height(h, 17, 700, w - 28, 1.3) + probe.lines_height(n, 15, 500, w - 28, 1.4) + 28) for h, n, _ in left + right)
    height = top + step * 5 + gap * 4 + 24 + 56 + 32
    c = Canvas(fonts, height, "遗体在太空中的两条演变路径" if zh else "Two paths for a body in space",
               "宇航服内先腐败，真空中先风干。" if zh else "Decay comes first in the suit, drying in the vacuum.", zh)
    c.frame(title, sub)
    x = 36
    for solid, label in zip((True, False), leg):
        c.box(x, 137, 26, 16, fill=CARD, stroke=INK, rx=4, dash=not solid, width=1.6)
        c.text(x + 34, 150, label, 15, 500, MUTED)
        x += 34 + fonts.width(label, 15, 500) + 30
    for col, (x, (h1, h2), chain, color, bg) in enumerate(((36, heads[0], left, RED, RED_BG), (378, heads[1], right, BLUE, BLUE_BG))):
        c.box(x, 168, w, 132, fill=NIGHT, stroke=NIGHT)
        for dx, dy in ((18, 20), (60, 98), (110, 30), (282, 22), (262, 104), (196, 14), (30, 62)):
            c.add(f'<circle cx="{x + dx}" cy="{168 + dy}" r="1.4" fill="{SUIT}" opacity="0.8"/>')
        suited(c, x + 58, 234, 1.25, bare=bool(col))
        n = c.paragraph(x + 110, 226 if zh else 220, h1, w - 122, 18, 700, SUIT, 1.3)
        c.text(x + 110, (226 if zh else 220) + n * 18 * 1.3 + 4, h2, 16, 700, "#f0b9a8" if col == 0 else "#a9d3e4")
        y = top
        for i, (h, note, solid) in enumerate(chain):
            c.box(x, y, w, step, fill=bg, stroke=color, dash=not solid, width=1.6)
            block = c.lines_height(h, 17, 700, w - 28, 1.3) + c.lines_height(note, 15, 500, w - 28, 1.4)
            ty = y + (step - block) / 2 + 16
            ty += c.paragraph(x + w / 2, ty, h, w - 28, 17, 700, color, 1.3, "middle") * 17 * 1.3
            c.paragraph(x + w / 2, ty, note, w - 28, 15, 500, INK, 1.4, "middle")
            y += step
            if i < len(chain) - 1:
                c.arrow(x + w / 2, y + 4, x + w / 2, y + gap - 4, color, 2.4)
                y += gap
    y += 24
    c.box(36, y, 648, 56, fill=SAND, stroke=FRAME)
    c.text(360, y + 35, foot, 18, 700, INK, "middle")
    c.save("two-paths")
    return height


def spectrum(fonts, zh):
    """Bands run from near to far. The bar shows time on a logarithmic scale."""
    if zh:
        bands = [
            ("低地球轨道", "约400公里，空间站的高度", "稀薄大气拖低轨道，坠入大气层烧毁", "几个月到几年", (0.2, 5)),
            ("高轨道", "800公里以上", "阻力极弱，遗体干燥，慢慢变脆", "几百年，1000公里以上可超过一千年", (100, 3000)),
            ("长期朝阳的位置", "没有大气，也少有阴影", "先被晒干，表层再被紫外线破坏", "没有可靠数字", None),
            ("深空与星际空间", "载人飞船最远只到月球附近", "长期冷冻，被宇宙射线和微流星体慢慢磨损", "没有实测，几百万年只是设想", None),
        ]
        title, sub = "停在哪里，决定能留多久", "由近到远排列，时间条按对数刻度，每格相差十倍"
        divide = ("以上：轨道寿命有实物先例或成熟物理支持", "以下：主要是理论推演，没有遗体的实例")
        ticks = [(1, "1年"), (100, "100年"), (10000, "1万年"), (1000000, "100万年")]
    else:
        bands = [
            ("Low Earth orbit", "About 400 km, where the station flies", "Thin air drags it down until it burns up", "Months to years", (0.2, 5)),
            ("High orbit", "Above 800 km", "Very weak drag. The body dries and turns brittle", "Centuries, over 1,000 years above 1,000 km", (100, 3000)),
            ("Long exposure to the Sun", "No air and little shade", "Dried by heat, then broken down by ultraviolet light", "No reliable figure", None),
            ("Deep and interstellar space", "Crewed ships have reached only the Moon", "Long frozen, worn by cosmic rays and micrometeoroids", "Never measured, millions of years is a conjecture", None),
        ]
        title, sub = "Where it stops decides how long it lasts", "From near to far. Time bars are logarithmic, ten times per division"
        divide = ("Above: real objects or established physics for the orbit", "Below: mainly theory, with no actual case of a body")
        ticks = [(1, "1 yr"), (100, "100 yrs"), (10000, "10,000 yrs"), (1000000, "1 million yrs")]
    shades = ["#3f7288", "#2b566c", "#1f3f52", "#132734"]
    lo, hi, bx, bw = -1, 7, 60, 600
    pos = lambda years: bx + (math.log10(years) - lo) / (hi - lo) * bw
    top, bh, split = 190, 142, 82
    height = top + bh * 4 + split + 62 + 14
    c = Canvas(fonts, height, "遗体在不同太空位置的长期命运" if zh else "The long term fate of a body by position in space",
               "离地球越远留得越久，依据也越少。" if zh else "Farther from Earth it lasts longer, with less evidence.", zh)
    c.frame(title, sub)
    # The limb of the Earth, seen from above the first band.
    c.add(f'<clipPath id="limb"><rect x="36" y="130" width="648" height="60"/></clipPath><g clip-path="url(#limb)"><rect x="36" y="130" width="648" height="60" fill="#a9cbd6"/><ellipse cx="360" cy="40" rx="560" ry="132" fill="#5f8f6a"/><ellipse cx="360" cy="40" rx="560" ry="132" fill="none" stroke="#dcecf0" stroke-width="7"/></g>')
    c.text(360, 158, "地球" if zh else "Earth", 16, 700, SUIT, "middle")
    y = top
    for i, (name, where, fate, time, span) in enumerate(bands):
        c.add(f'<rect x="36" y="{y}" width="648" height="{bh}" fill="{shades[i]}"/>')
        for k in range(3 + i * 5):
            sx, sy = 478 + (k * 41 + i * 31) % 196, y + 100 + (k * 23 + i * 7) % 34
            c.add(f'<circle cx="{sx}" cy="{sy}" r="{0.9 + (k % 3) * 0.3:.1f}" fill="{SUIT}" opacity="0.6"/>')
        c.text(60, y + 32, name, 20, 700, SUIT)
        c.text(660, y + 32, where, 15, 500, "#d3e0e5", "end")
        c.text(60, y + 60, fate, 16, 500, SUIT)
        for d in range(lo, hi + 1):
            tx = bx + (d - lo) / (hi - lo) * bw
            c.add(f'<path d="M{tx:.1f} {y + 76}v14" stroke="{SUIT}" stroke-width="1" opacity="0.35"/>')
        if span:
            a, b = pos(span[0]), pos(span[1])
            c.add(f'<rect x="{a:.1f}" y="{y + 77}" width="{b - a:.1f}" height="12" rx="6" fill="#f0cf86"/>')
        else:
            c.add(f'<rect x="{bx}" y="{y + 77}" width="{bw}" height="12" rx="6" fill="none" stroke="#f0cf86" stroke-width="1.6" stroke-dasharray="5 5"/>')
        c.text(60, y + 118, time, 16, 700, "#f0cf86")
        y += bh
        if i == 1:
            c.box(36, y, 648, split, fill=PAPER, stroke=PAPER, rx=0)
            c.text(360, y + 28, divide[0], 16, 700, BLUE, "middle")
            c.add(f'<path d="M36 {y + split / 2}H684" stroke="{RED}" stroke-width="2.4" stroke-dasharray="9 7"/>')
            c.text(360, y + split / 2 + 27, divide[1], 16, 700, RED, "middle")
            y += split
    for years, label in ticks:
        c.add(f'<path d="M{pos(years):.1f} {y + 6}v8" stroke="{MUTED}" stroke-width="1.6"/>')
        c.text(pos(years), y + 32, label, 15, 500, MUTED, "middle")
    c.save("spectrum")
    return height


def main():
    fonts = Fonts(sys.argv[1])
    heights = {}
    for zh in (True, False):
        for draw in (boundary, two_paths, spectrum):
            heights[f"{draw.__name__}-{'zh' if zh else 'en'}"] = draw(fonts, zh)
    print(json.dumps(heights))


if __name__ == "__main__":
    main()
