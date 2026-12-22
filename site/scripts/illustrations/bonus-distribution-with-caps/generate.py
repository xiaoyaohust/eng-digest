"""Render the bilingual figures for the Bonus Distribution with Caps coding guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/bonus-distribution-with-caps/generate.py /path/to/fonts

The font directory must hold the Fontsource Noto Sans SC 5.3.1 files
noto-sans-sc-chinese-simplified-500-normal.woff2 and
noto-sans-sc-chinese-simplified-700-normal.woff2 (see README.md).
Requires fonttools and brotli. The script stops if any label would overflow
its box or leave the frame, or if a glyph is missing from the font.
"""
from pathlib import Path
import math
import re
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/coding/bonus-distribution-with-caps"

PAPER, FRAME, INK, MUTED, WHITE = "#f8fafc", "#cfd8e3", "#142033", "#55637a", "#ffffff"
TEAL, TEAL_BG = "#0b7f8c", "#e5f4f5"
AMBER, AMBER_BG = "#a8620a", "#fdf3e1"
RED, RED_BG = "#b8382b", "#fdecea"
BLUE, BLUE_BG = "#3b5b88", "#e9eff8"
GREEN, GREEN_BG = "#2f8a4c", "#e7f5ec"
GREY, GREY_BG = "#8a96a8", "#eef2f6"
CODE_BG = "#0f1b2d"
CODE_INK, CODE_KEY, CODE_DIM = "#e8eef6", "#7fdccf", "#8fa3ba"
WIDTH = 640

# Fixed heights keep both language versions the same size in the article markup.
HEIGHTS = {
    "water-level": 660,
    "sweep-steps": 860,
}


class Fonts:
    def __init__(self, folder):
        self.faces = {}
        for weight in (500, 700):
            font = TTFont(Path(folder) / f"noto-sans-sc-chinese-simplified-{weight}-normal.woff2")
            self.faces[weight] = (font.getGlyphSet(), font.getBestCmap(), font["hmtx"])

    def glyph(self, weight, char):
        glyphs, cmap, hmtx = self.faces[weight]
        if ord(char) not in cmap:
            raise SystemExit(f"Missing glyph {char!r} (U+{ord(char):04X}) at weight {weight}")
        name = cmap[ord(char)]
        return name, glyphs, hmtx[name][0]

    def width(self, text, size, weight, mono=False):
        if mono:
            return len(text) * size * 0.6
        return sum(self.glyph(weight, c)[2] for c in text) * size / 1000


class Canvas:
    def __init__(self, fonts, name, title, desc):
        self.fonts, self.name, self.title, self.desc = fonts, name, title, desc
        self.height = HEIGHTS[name]
        self.defs, self.body = {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size=18, weight=500, fill=INK, anchor="start", max_width=None, mono=False):
        width = self.fonts.width(text, size, weight, mono)
        if max_width is not None and width > max_width + 0.5:
            raise SystemExit(f"{self.name}: text too wide ({width:.0f} > {max_width:.0f}): {text}")
        if anchor != "start":
            x -= width / 2 if anchor == "middle" else width
        if x < 16 or x + width > WIDTH - 16 or y > self.height - 16:
            raise SystemExit(f"{self.name}: text leaves the frame: {text}")
        uses, advance = [], 0.0
        cell = 600  # monospace advance in font units
        for char in text:
            name, glyphs, adv = self.fonts.glyph(weight, char)
            key = f"g{weight}_{ord(char):x}"
            if char != " ":
                if key not in self.defs:
                    pen = SVGPathPen(glyphs)
                    glyphs[name].draw(pen)
                    self.defs[key] = pen.getCommands()
                if self.defs[key]:
                    offset = advance + (cell - adv) / 2 if mono else advance
                    uses.append(f'<use href="#{key}" x="{offset:.1f}"/>')
            advance += cell if mono else adv
        scale = size / 1000
        self.add(f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({scale:.4f} {-scale:.4f})">{"".join(uses)}</g>')
        return width

    def wrap(self, text, size, weight, width, zh):
        lines = []
        for part in text.split("\n"):
            line = ""
            # Chinese wraps between characters but keeps Latin words and numbers whole.
            tokens = re.findall(r"[A-Za-z0-9_.,:/'\"=+-]+| |.", part) if zh else part.split(" ")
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

    def paragraph(self, x, y, text, width, zh, size=17, weight=500, fill=INK, leading=1.4, max_lines=None, anchor="start"):
        lines = self.wrap(text, size, weight, width, zh)
        if max_lines is not None and len(lines) > max_lines:
            raise SystemExit(f"{self.name}: {len(lines)} lines > {max_lines}: {text}")
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, weight, fill, anchor, max_width=width + 2)
        return len(lines)

    def centered(self, x, y, w, h, text, zh, size=18, weight=500, fill=INK, max_lines=3, leading=1.3):
        lines = self.wrap(text, size, weight, w - 20, zh)
        if len(lines) > max_lines:
            raise SystemExit(f"{self.name}: too many lines in box: {text}")
        step = size * leading
        if len(lines) * step > h - 6:
            raise SystemExit(f"{self.name}: box too short for: {text}")
        first = y + h / 2 - (len(lines) - 1) * step / 2 + size * 0.36
        for i, line in enumerate(lines):
            self.text(x + w / 2, first + i * step, line, size, weight, fill, "middle", max_width=w - 10)

    def card(self, x, y, w, h, title, body, zh, color=BLUE, fill=WHITE, title_size=19, body_size=16,
             max_lines=3, dash=False):
        """A box with a bold title line and up to max_lines of body text under it."""
        self.box(x, y, w, h, fill=fill, stroke=color, dash=dash)
        lines = self.wrap(body, body_size, 500, w - 24, zh) if body else []
        if len(lines) > max_lines:
            raise SystemExit(f"{self.name}: too many lines in card: {body}")
        block = title_size * 1.25 + len(lines) * body_size * 1.38
        if block > h - 12:
            raise SystemExit(f"{self.name}: card too short for: {title}")
        top = y + (h - block) / 2 + title_size * 0.95
        self.text(x + w / 2, top, title, title_size, 700, color if color != GREY else INK, "middle", max_width=w - 14)
        for i, line in enumerate(lines):
            self.text(x + w / 2, top + title_size * 0.4 + (i + 1) * body_size * 1.38 - 2, line, body_size, 500, INK,
                      "middle", max_width=w - 14)

    def frame(self, heading, subtitle, zh):
        self.add(f'<rect x="0" y="0" width="{WIDTH}" height="{self.height}" rx="16" fill="{PAPER}"/>')
        self.add(f'<rect x="10" y="10" width="{WIDTH - 20}" height="{self.height - 20}" rx="10" fill="none" stroke="{FRAME}" stroke-width="1.5"/>')
        self.text(32, 58, heading, 26 if zh else 25, 700, max_width=WIDTH - 64)
        self.paragraph(32, 90, subtitle, WIDTH - 64, zh, size=17, fill=MUTED, max_lines=1)

    def section(self, y, label, color=MUTED):
        self.text(32, y, label, 17, 700, color, max_width=WIDTH - 64)
        self.add(f'<path d="M32 {y + 10:.1f}H{WIDTH - 32}" stroke="{FRAME}" stroke-width="1.5"/>')

    def box(self, x, y, w, h, fill=WHITE, stroke=FRAME, rx=10, dash=False, width=1.8):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{extra}/>')

    def line(self, x1, y1, x2, y2, color=MUTED, width=2, dash=False):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round"{extra}/>')

    def arrow(self, x1, y1, x2, y2, color=INK, width=2.4, dash=False, head=10):
        angle = math.atan2(y2 - y1, x2 - x1)
        bx, by = x2 - head * 0.8 * math.cos(angle), y2 - head * 0.8 * math.sin(angle)
        self.line(x1, y1, bx, by, color, width, dash)
        left = (x2 - head * math.cos(angle - 0.45), y2 - head * math.sin(angle - 0.45))
        right = (x2 - head * math.cos(angle + 0.45), y2 - head * math.sin(angle + 0.45))
        self.add(f'<path d="M{x2:.1f} {y2:.1f}L{left[0]:.1f} {left[1]:.1f}L{right[0]:.1f} {right[1]:.1f}Z" fill="{color}"/>')

    def dot(self, x, y, r, fill, stroke=None):
        extra = f' stroke="{stroke}" stroke-width="2"' if stroke else ""
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}"{extra}/>')

    def save(self, lang):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img" lang="{"zh-CN" if lang == "zh" else "en"}">'
            f"<title>{self.title}</title><desc>{self.desc}</desc>\n"
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{self.name}-{lang}.svg").write_text(svg)


def pick(zh):
    return lambda en, cn: cn if zh else en



# ---------------------------------------------------------------- Figure 1
def water_level(fonts, zh):
    t = pick(zh)
    heading = t("One water level for every employee", "所有员工共用一条水位线")
    c = Canvas(fonts, "water-level", heading,
               t("Five buckets with caps 100, 150, 200, 500, and 600 share 1001. A, B, and C fill to their caps. "
                 "D and E fill to the level 275, and the one leftover unit goes to D because D sorts before E.",
                 "五个上限分别为 100、150、200、500、600 的桶分 1001。A、B、C 灌满到各自上限，"
                 "D 和 E 灌到水位 275，剩下的 1 按名字顺序给排在 E 前面的 D。"))
    c.frame(heading, t("totalBonus = 1001: each employee gets min(cap, x), with x = 275",
                       "totalBonus = 1001：每人先拿 min(cap, x)，其中 x = 275"), zh)
    base_y, scale, level = 470, 0.5, 275
    caps = [("A", 100), ("B", 150), ("C", 200), ("D", 500), ("E", 600)]
    level_y = base_y - level * scale
    c.line(40, base_y, WIDTH - 40, base_y, MUTED, 2)
    for k, (name, cap) in enumerate(caps):
        x, w = 70 + k * 100, 70
        top = base_y - cap * scale
        capped = cap <= level
        paid = min(cap, level)
        water_top = base_y - paid * scale
        c.add(f'<path d="M{x} {top:.1f}V{base_y}H{x + w}V{top:.1f}" fill="none" stroke="{GREY}" stroke-width="2"/>')
        c.box(x + 3, water_top, w - 6, base_y - water_top - 1.5, fill=AMBER_BG if capped else TEAL_BG,
              stroke=AMBER if capped else TEAL, rx=4, width=1.6)
        c.text(x + w / 2, (water_top + base_y) / 2 + 6, str(paid), 17, 700, AMBER if capped else TEAL, "middle",
               max_width=w - 8)
        c.text(x + w / 2, base_y + 26, name, 19, 700, INK, "middle", max_width=w + 20)
        c.text(x + w / 2, base_y + 48, t(f"cap {cap}", f"上限 {cap}"), 15, 500, MUTED, "middle", max_width=w + 26)
    c.line(52, level_y, 552, level_y, BLUE, 2, dash=True)
    c.text(560, level_y + 6, "x = 275", 16, 700, BLUE, max_width=64)
    # The extra unit is drawn larger than scale so it stays visible.
    c.box(373, level_y - 10, 64, 10, fill=RED_BG, stroke=RED, rx=3, width=1.6)
    c.text(405, level_y - 18, "+1 = 276", 16, 700, RED, "middle", max_width=96)
    c.box(40, 548, 18, 18, fill=AMBER_BG, stroke=AMBER, rx=4, width=1.6)
    c.text(68, 563, t("Capped: cap <= level, gets its full cap", "已封顶：cap <= 水位，拿满自己的上限"), 16, 500,
           INK, max_width=WIDTH - 108)
    c.box(40, 578, 18, 18, fill=TEAL_BG, stroke=TEAL, rx=4, width=1.6)
    c.text(68, 593, t("Active: gets the level, remainder +1 by name", "未封顶：拿到水位值，余数按名字顺序 +1"), 16, 500,
           INK, max_width=WIDTH - 108)
    c.paragraph(40, 630, t("Level 275 pays out 1000 and leaves 1 unit for D. The +1 block is enlarged.",
                           "水位 275 共发出 1000，剩下的 1 给 D。+1 小块经过放大。"),
                WIDTH - 80, zh, size=15, fill=MUTED, max_lines=2, leading=1.4)
    return c


# ---------------------------------------------------------------- Figure 2
def sweep_steps(fonts, zh):
    t = pick(zh)
    heading = t("Sort by cap, then sweep once", "按 cap 升序排序，再扫一遍")
    c = Canvas(fonts, "sweep-steps", heading,
               t("The sweep for totalBonus 1001 caps A, B, and C, stops at D, and splits 551 between D and E. "
                 "A second panel shows why the cap test must be cap at most base: with 551 and caps 275 and 600, "
                 "a strict test would pay D 276, above its cap.",
                 "总奖金 1001 时，扫描依次让 A、B、C 封顶，在 D 处停下，再由 D 和 E 平分 551。"
                 "下方面板说明封顶判断为什么必须是 cap 小于等于 base：总额 551、上限 275 和 600 时，"
                 "严格小于的判断会让 D 拿到 276，超过上限。"))
    c.frame(heading, t("R = money left, k = people left, base = R / k (integer division)",
                       "R = 剩余奖金，k = 剩余人数，base = R / k（整数除法）"), zh)
    columns = [(32, 64, t("Step", "步骤")), (96, 76, "R"), (172, 48, "k"), (220, 76, "base"),
               (296, 104, t("Next cap", "下一个 cap")), (400, 208, t("Decision", "判断"))]
    c.box(32, 124, WIDTH - 64, 38, fill=GREY_BG, stroke=FRAME, rx=8)
    for x, w, label in columns:
        c.text(x + w / 2, 149, label, 16, 700, INK, "middle", max_width=w - 4)
    rows = [
        ("1", "1001", "5", "200", "A 100", t("100 <= 200: cap A", "100 <= 200：A 封顶"), True),
        ("2", "901", "4", "225", "B 150", t("150 <= 225: cap B", "150 <= 225：B 封顶"), True),
        ("3", "751", "3", "250", "C 200", t("200 <= 250: cap C", "200 <= 250：C 封顶"), True),
        ("4", "551", "2", "275", "D 500", t("500 > 275: stop", "500 > 275：停止"), False),
    ]
    for r, (step, rem, k, base, cap, decision, capped) in enumerate(rows):
        y = 172 + r * 48
        c.box(32, y, WIDTH - 64, 40, fill=AMBER_BG if capped else TEAL_BG, stroke=AMBER if capped else TEAL, rx=8)
        for (x, w, _), value in zip(columns, [step, rem, k, base, cap, decision]):
            weight = 700 if value is decision else 500
            color = (AMBER if capped else TEAL) if value is decision else INK
            c.text(x + w / 2, y + 26, value, 16, weight, color, "middle", max_width=w - 4)
    c.card(32, 376, WIDTH - 64, 92, t("Final split for D and E", "D 和 E 的最终分配"),
           t("551 / 2 = 275 remainder 1. In name order D comes first: D = 276, E = 275.",
             "551 / 2 = 275 余 1。按名字顺序 D 在前：D = 276，E = 275。"),
           zh, color=TEAL, fill=WHITE, title_size=18, body_size=16, max_lines=2)
    c.section(512, t("The cap == base trap: totalBonus = 551, D cap 275, E cap 600",
                     "cap == base 陷阱：totalBonus = 551，D 上限 275，E 上限 600"))
    bw = (WIDTH - 64 - 16) / 2
    c.card(32, 540, bw, 170, t("Test cap <= base", "判断 cap <= base"),
           t("base = 551 / 2 = 275 and 275 <= 275, so D caps at 275. E alone gets 276.",
             "base = 551 / 2 = 275，275 <= 275，D 封顶拿 275。E 独自拿 276。"),
           zh, color=TEAL, fill=TEAL_BG, title_size=18, body_size=16, max_lines=4)
    c.card(32 + bw + 16, 540, bw, 170, t("Test cap < base", "判断 cap < base"),
           t("D stays active. Remainder 1 goes to D first, so D gets 276, one above its cap.",
             "D 仍算未封顶。余数 1 先给 D，D 拿到 276，比上限多 1。"),
           zh, color=RED, fill=RED_BG, title_size=18, body_size=16, max_lines=4)
    c.text(32 + bw / 2, 740, t("Correct", "正确"), 17, 700, TEAL, "middle", max_width=bw)
    c.text(32 + bw + 16 + bw / 2, 740, t("Exceeds the cap", "超过上限"), 17, 700, RED, "middle", max_width=bw)
    c.paragraph(32, 784, t("With cap <= base, everyone left after the sweep has cap >= base + 1. "
                           "The remainder is smaller than k, so each +1 fits under its cap.",
                           "使用 cap <= base 时，扫描结束后留下的每个人都满足 cap >= base + 1。"
                           "余数小于 k，所以每个 +1 都不会超过上限。"),
                WIDTH - 64, zh, size=16, fill=INK, max_lines=3, leading=1.45)
    return c


FIGURES = [water_level, sweep_steps]


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fonts = Fonts(sys.argv[1])
    for figure in FIGURES:
        for lang in ("en", "zh"):
            figure(fonts, lang == "zh").save(lang)
            print(f"wrote {figure.__name__} ({lang})")


if __name__ == "__main__":
    main()
