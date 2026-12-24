"""Render the bilingual figures for the Compare Two JSON Objects coding guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/compare-two-json-objects/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/compare-two-json-objects"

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
    "tree-walk": 790,
    "diff-branches": 850,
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
def tree_walk(fonts, zh):
    t = pick(zh)
    heading = t("Walk both trees in step", "两棵树同步往下走")
    c = Canvas(fonts, "tree-walk", heading,
               t("The expected and actual objects are aligned key by key. id changed, last_name and account.bank_name "
                 "are missing, account.balance was added, and first_name and account.account_number match. "
                 "Paths join the parent path, the delimiter, and the key. Five diff rows result.",
                 "expected 和 actual 按键对齐。id 的值变了，last_name 和 account.bank_name 缺失，"
                 "account.balance 是新增的，first_name 和 account.account_number 相同。"
                 "路径由父路径、分隔符和键拼成。最终得到五行差异。"))
    c.frame(heading, t("Align the keys at each level and extend the path on the way down",
                       "每一层按键对齐，往下走时把键接到路径后面"), zh)
    lx, rx, w, h = 32, 350, 258, 36
    mid = (lx + w + rx) / 2
    c.text(lx + w / 2, 134, "expected", 18, 700, INK, "middle", max_width=w)
    c.text(rx + w / 2, 134, "actual", 18, 700, INK, "middle", max_width=w)
    none = t("no such key", "没有这个键")
    rows = [
        (0, "id: 9876", "id: 20", "- +", AMBER, AMBER_BG),
        (0, "first_name: 'Tony'", "first_name: 'Tony'", "=", GREY, WHITE),
        (0, "last_name: 'Soprano'", None, "-", RED, RED_BG),
        (0, "account: { ... }", "account: { ... }", t("recurse", "递归"), BLUE, BLUE_BG),
        (1, "bank_name: 'Bank Of America'", None, "-", RED, RED_BG),
        (1, "account_number: 12345", "account_number: 12345", "=", GREY, WHITE),
        (1, None, "balance: 500", "+", GREEN, GREEN_BG),
    ]
    for r, (depth, left, right, mark, color, fill) in enumerate(rows):
        y = 150 + r * 45
        indent = depth * 24
        for x, value in ((lx, left), (rx, right)):
            if value is None:
                c.box(x + indent, y, w - indent, h, fill=PAPER, stroke=GREY, dash=True, width=1.4)
                c.text(x + indent + 10, y + 24, none, 15, 500, MUTED, max_width=w - indent - 16)
            else:
                c.box(x + indent, y, w - indent, h, fill=fill, stroke=color, width=1.6)
                c.text(x + indent + 10, y + 24, value, 14.5, 500, INK, max_width=w - indent - 16)
        c.text(mid, y + 24, mark, 13 if mark in ("recurse", "递归") else 20, 700,
               MUTED if color == GREY else color, "middle", max_width=rx - lx - w - 6)
    # Elbow connectors tie the nested keys to account.
    top, bottom = 150 + 3 * 45 + h, 150 + 6 * 45 + h / 2
    for x in (lx, rx):
        c.line(x + 11, top, x + 11, bottom, BLUE, 1.8)
        for r in (4, 5, 6):
            c.line(x + 11, 150 + r * 45 + h / 2, x + 23, 150 + r * 45 + h / 2, BLUE, 1.8)
    c.section(500, t("Path = parent path + delimiter + key", "路径 = 父路径 + 分隔符 + 键"))
    x = 32
    for label, cw, color, fill in (("account", 96, BLUE, BLUE_BG), ("+", 26, None, None), (".", 34, GREY, GREY_BG),
                                   ("+", 26, None, None), ("bank_name", 122, RED, RED_BG), ("=", 30, None, None),
                                   ("account.bank_name", 242, INK, WHITE)):
        if color is None:
            c.text(x + cw / 2, 549, label, 18, 700, MUTED, "middle", max_width=cw)
        else:
            c.box(x, 524, cw, 38, fill=fill, stroke=color, rx=8, width=1.6)
            c.text(x + cw / 2, 549, label, 17, 700, INK, "middle", max_width=cw - 8)
        x += cw
    c.section(600, t("Result: five rows, in expected order first", "结果：五行差异，先按 expected 的顺序"))
    c.box(32, 622, WIDTH - 64, 144, fill=CODE_BG, stroke=CODE_BG, rx=10)
    for r, row in enumerate(("['-', 'id', 9876]", "['+', 'id', 20]", "['-', 'last_name', 'Soprano']",
                             "['-', 'account.bank_name', 'Bank Of America']", "['+', 'account.balance', 500]")):
        c.text(50, 648 + r * 25, row, 16, 500, "#ffaea5" if "'-'" in row else "#93e6ad", max_width=540)
    return c


# ---------------------------------------------------------------- Figure 2
def diff_branches(fonts, zh):
    t = pick(zh)
    heading = t("Four branches for every key", "每个键只有四种分支")
    c = Canvas(fonts, "diff-branches", heading,
               t("For each key, branch 1 handles keys only in expected, branch 2 keys only in actual, branch 3 recurses "
                 "when both values are maps, and branch 4 compares everything else. emitSubtree expands a non-empty "
                 "map into leaf rows and emits one row for a leaf or an empty map.",
                 "对每个键：分支 1 处理只在 expected 中的键，分支 2 处理只在 actual 中的键，"
                 "分支 3 在两边都是 Map 时递归，分支 4 比较其余情况。emitSubtree 把非空 Map 展开成叶子行，"
                 "叶子或空 Map 输出一行。"))
    c.frame(heading, t("Presence first, then type, then value", "先看键在不在，再看类型，最后看值"), zh)
    c.box(200, 116, 240, 46, fill=GREY_BG, stroke=MUTED)
    c.text(320, 145, t("Which side has the key?", "哪一边有这个键？"), 18, 700, INK, "middle", max_width=226)
    cw, y2 = 180, 212
    for x in (122, 320, 518):
        c.arrow(320 + (x - 320) * 0.45, 162, x, y2 - 4, MUTED)
    c.card(32, y2, cw, 100, t("1  Only expected", "1  只在 expected"), t("Emit the whole subtree with -", "整棵子树按 - 输出"),
           zh, color=RED, fill=RED_BG, title_size=18, body_size=16, max_lines=2)
    c.card(230, y2, cw, 100, t("Both sides", "两边都有"), t("Are both values maps?", "两个值都是 Map 吗？"),
           zh, color=INK, fill=WHITE, title_size=18, body_size=16, max_lines=2)
    c.card(428, y2, cw, 100, t("2  Only actual", "2  只在 actual"), t("Emit the whole subtree with +", "整棵子树按 + 输出"),
           zh, color=GREEN, fill=GREEN_BG, title_size=18, body_size=16, max_lines=2)
    y3, hw = 372, 280
    c.arrow(290, y2 + 100, 172, y3 - 4, BLUE)
    c.arrow(350, y2 + 100, 468, y3 - 4, AMBER)
    c.text(204, 340, t("yes", "是"), 17, 700, BLUE, "end", max_width=60)
    c.text(436, 340, t("no", "否"), 17, 700, AMBER, max_width=60)
    c.card(32, y3, hw, 116, t("3  Two maps", "3  两个 Map"),
           t("Recurse one level down and append the key to the path", "往下递归一层，并把键接到路径后面"),
           zh, color=BLUE, fill=BLUE_BG, title_size=18, body_size=16, max_lines=2)
    c.card(328, y3, hw, 116, t("4  Everything else", "4  其余情况"),
           t("Same type and value: no row. Otherwise emit -, then +", "类型和值都相同：不输出。\n否则先输出 -，再输出 +"),
           zh, color=AMBER, fill=AMBER_BG, title_size=18, body_size=16, max_lines=2)
    c.section(530, t("emitSubtree: one value in, one row per leaf out", "emitSubtree：输入一个值，每个叶子输出一行"))
    examples = [
        (72, t("Non-empty map", "非空 Map"), ["{ bank_name,", "   account_number }"],
         ["- account.bank_name", "- account.account_number"], BLUE),
        (56, t("Empty map", "空 Map"), ["{}"], ["- account  {}"], RED),
        (56, t("Leaf value", "叶子值"), ["'closed'"], ["+ account  'closed'"], GREEN),
    ]
    y = 556
    for h, label, source, output, color in examples:
        c.text(32, y + h / 2 + 6, label, 15, 700, color, max_width=126)
        c.box(164, y, 150, h, fill=WHITE, stroke=color, rx=8, width=1.6)
        c.box(340, y, 268, h, fill=CODE_BG, stroke=CODE_BG, rx=8)
        c.arrow(317, y + h / 2, 336, y + h / 2, MUTED)
        for lines, x, size, fill, limit in ((source, 174, 14, INK, 134), (output, 354, 16, CODE_INK, 244)):
            for i, line in enumerate(lines):
                c.text(x, y + h / 2 + 5 + (i - (len(lines) - 1) / 2) * 24, line, size, 500, fill, max_width=limit)
        y += h + 12
    c.paragraph(32, 798, t("An empty map has no children to visit. Treat it as a leaf, or its row silently disappears.",
                           "空 Map 没有子节点可访问，要把它当作叶子处理，否则这行差异会悄悄丢失。"),
                WIDTH - 64, zh, size=16, fill=INK, max_lines=2, leading=1.45)
    return c


FIGURES = [tree_walk, diff_branches]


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
