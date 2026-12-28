"""Render the bilingual figures for the thread-safe HashMap path store guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/thread-safe-hashmap-path-store/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/thread-safe-hashmap-path-store"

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
    "striped-locks": 790,
    "scale-costs": 860,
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
def java_hash(text):
    """String.hashCode for ASCII text, so the figure shows the stripes the article's Java code would pick."""
    value = 0
    for char in text:
        value = (31 * value + ord(char)) % 2**32
    return value - 2**32 if value >= 2**31 else value


def striped_locks(fonts, zh):
    t = pick(zh)
    heading = t("Lock the parent, not the whole map", "只锁父路径，不锁整个 map")
    c = Canvas(fonts, "striped-locks", heading,
               t("T3 creates /x/y on stripe 1 while T1 and T2 both create /a/b on stripe 2. T1 returns true, T2 waits "
                 "and returns false, and T4 reads the map without a stripe.",
                 "T3 在 stripe 1 上创建 /x/y，T1 和 T2 都在 stripe 2 上创建 /a/b。T1 返回 true，T2 等待后返回 false，"
                 "T4 不经过 stripe，直接读取 map。"))
    c.frame(heading, t("Four threads, four lock stripes, one shared map", "四个线程，四个 stripe，共用一个 map"), zh)

    # Threads on top. The reader has its own column on the left and never touches a stripe.
    create = t("create", "创建")
    threads = [(32, 132, "T4", "get /a/b", BLUE, BLUE_BG), (184, 132, "T3", f"{create} /x/y", TEAL, TEAL_BG),
               (330, 132, "T1", f"{create} /a/b", GREEN, GREEN_BG), (476, 132, "T2", f"{create} /a/b", AMBER, AMBER_BG)]
    for x, w, name, call, color, fill in threads:
        c.card(x, 112, w, 66, name, call, zh, color=color, fill=fill, max_lines=1)

    stripe_count, w, gap = 4, 98, 32 / 3
    used = {java_hash("/x") % stripe_count: ("/x", TEAL, TEAL_BG), java_hash("/a") % stripe_count: ("/a", GREEN, GREEN_BG)}
    centers = {}
    for k in range(stripe_count):
        x = 184 + k * (w + gap)
        parent, color, fill = used.get(k, (None, GREY, GREY_BG))
        if parent:
            centers[parent] = x + w / 2
        c.card(x, 240, w, 66, f"Stripe {k}", t(f"parent {parent}", f"父路径 {parent}") if parent else t("free", "空闲"), zh,
               color=color, fill=fill, title_size=18, max_lines=1, dash=not parent)
    c.arrow(250, 181, centers["/x"] - 8, 236, TEAL)
    c.arrow(396, 181, centers["/a"] - 14, 236, GREEN)
    c.arrow(542, 181, centers["/a"] + 14, 236, AMBER)

    c.box(32, 372, WIDTH - 64, 104, fill=WHITE, stroke=INK)
    c.text(320, 400, "ConcurrentHashMap", 19, 700, INK, "middle")
    for k, (path, color, fill) in enumerate((("/a", GREY, GREY_BG), ("/a/b", GREEN, GREEN_BG), ("/x", GREY, GREY_BG), ("/x/y", TEAL, TEAL_BG))):
        c.box(48 + k * 138, 416, 130, 42, fill=fill, stroke=color, rx=8)
        c.text(113 + k * 138, 443, path, 18, 700, color if color != GREY else INK, "middle", max_width=110)
    c.arrow(98, 181, 98, 368, BLUE)
    c.text(110, 280, t("no lock", "不加锁"), 16, 700, BLUE, max_width=64)
    c.arrow(centers["/x"], 309, centers["/x"], 368, TEAL)
    c.arrow(centers["/a"], 309, centers["/a"], 368, GREEN)
    c.text(centers["/a"] + 14, 344, "putIfAbsent", 16, 700, INK, max_width=130)

    # Timeline: T1 and T3 overlap, T2 waits for T1, and T4 reads while T2 holds the stripe.
    c.section(516, t("The same four calls over time", "同样四次调用的时间线"), INK)
    left, middle, width = 82, 300, 206
    rows = [("T3", TEAL, TEAL_BG, [(left, t("Stripe 1: insert /x/y", "Stripe 1：插入 /x/y"), False)], "true"),
            ("T1", GREEN, GREEN_BG, [(left, t("Stripe 2: insert /a/b", "Stripe 2：插入 /a/b"), False)], "true"),
            ("T2", AMBER, AMBER_BG, [(left, t("waits for stripe 2", "等待 stripe 2"), True),
                                     (middle, t("Stripe 2: /a/b is taken", "Stripe 2：/a/b 已存在"), False)], "false"),
            ("T4", BLUE, BLUE_BG, [(middle, t("reads /a/b, no waiting", "读取 /a/b，不用等待"), False)], t("value", "值"))]
    for i, (name, color, fill, bars, result) in enumerate(rows):
        y = 542 + i * 48
        c.text(36, y + 26, name, 18, 700, color)
        for x, label, waiting in bars:
            c.box(x, y, width, 38, fill=WHITE if waiting else fill, stroke=GREY if waiting else color, rx=8, dash=waiting)
            c.text(x + width / 2, y + 25, label, 16, 500 if waiting else 700, MUTED if waiting else color, "middle", max_width=width - 10)
        failed = result == "false"
        c.box(524, y + 3, 84, 32, fill=RED_BG if failed else fill, stroke=RED if failed else color, rx=16)
        c.text(566, y + 25, result, 17, 700, RED if failed else color, "middle", max_width=74)
    c.arrow(left, 748, 508, 748, MUTED, width=2)
    c.text(566, 754, t("result", "结果"), 16, 500, MUTED, "middle", max_width=80)
    c.text(36, 754, t("time", "时间"), 16, 500, MUTED, max_width=44)
    return c


# ---------------------------------------------------------------- Figure 2
def scale_costs(fonts, zh):
    t = pick(zh)
    heading = t("Same Big-O, higher cost per step", "Big-O 不变，每一步更贵")
    c = Canvas(fonts, "scale-costs", heading,
               t("A normal bucket is O(1) and an overloaded bucket is O(log k), so the table average stays O(1). Resizing, "
                 "long keys, cache misses, hot directories, and leaving one machine are what cost more at scale.",
                 "正常的桶是 O(1)，过载的桶是 O(log k)，整张表的平均值仍是 O(1)。规模变大后，"
                 "开销来自扩容、长路径 key、缓存未命中、热点目录和超出单机。"))
    c.frame(heading, t("What stays the same and what grows with the number of paths", "路径变多时，什么不变，什么会增长"), zh)

    c.section(130, t("1. Number of steps", "1. 操作步数"), TEAL)
    panels = [(32, t("Normal bucket", "正常的桶"), t("about 1 entry", "大约 1 个条目"), "O(1)", GREEN, GREEN_BG),
              (326, t("Overloaded bucket", "过载的桶"), t("k entries in a tree", "k 个条目组成树"), "O(log k)", AMBER, AMBER_BG)]
    for index, (x, title, note, cost, color, fill) in enumerate(panels):
        c.box(x, 154, 282, 200, fill=WHITE, stroke=color)
        c.text(x + 141, 182, title, 18, 700, color, "middle", max_width=260)
        hit = 2 if index == 0 else 3
        for k in range(7):
            c.box(x + 22 + k * 34.5, 196, 31, 26, fill=fill if k == hit else GREY_BG, stroke=color if k == hit else GREY, rx=4, width=1.6)
        top = x + 22 + hit * 34.5 + 15.5
        if index == 0:
            c.line(top, 222, top, 246, color)
            c.dot(top, 254, 8, color)
        else:
            c.line(top, 222, top, 236, color)
            for level, spread in ((0, 56), (1, 28)):
                for node in range(2 ** level):
                    px = top + (node * 2 - (2 ** level - 1)) * 56
                    for side in (-1, 1):
                        c.line(px, 243 + level * 26, px + side * spread, 243 + (level + 1) * 26, color, width=1.8)
            for level, spread in ((0, 0), (1, 56), (2, 28)):
                for node in range(2 ** level):
                    c.dot(top + (node * 2 - (2 ** level - 1)) * spread, 243 + level * 26, 7, color)
        c.text(x + 20, 338, note, 16, 500, INK, max_width=160)
        c.text(x + 262, 338, cost, 19, 700, color, "end", max_width=90)
    c.box(32, 368, WIDTH - 64, 48, fill=TEAL_BG, stroke=TEAL)
    c.text(320, 398, t("Average over the table: O(1) buckets, O(L) characters", "整张表的平均值：访问 O(1) 个桶，读 O(L) 个字符"),
           17, 700, TEAL, "middle", max_width=WIDTH - 84)

    c.section(454, t("2. Cost of each step", "2. 每一步的开销"), AMBER)
    columns = [(32, 160), (200, 204), (412, 196)]
    for (x, w), label, color in zip(columns, (t("Cause", "原因"), t("What happens", "发生什么"), t("What helps", "怎样应对")), (AMBER, MUTED, GREEN)):
        c.text(x + w / 2, 486, label, 16, 700, color, "middle", max_width=w)
    rows = [(t("Resizing", "扩容"), t("Every entry moves to a larger table", "所有条目搬到更大的表"), t("Set initialCapacity", "设置 initialCapacity")),
            (t("Long path keys", "长路径 key"), t("Prefixes are stored again and again", "相同前缀反复保存"), t("Use a trie to share prefixes", "用 trie 共享前缀")),
            (t("Cache misses and GC", "缓存未命中和 GC"), t("Each lookup reads slower memory", "查找要读更慢的内存"), t("Fewer, smaller objects", "更少、更小的对象")),
            (t("Hot directory", "热点目录"), t("Its creates all wait for one stripe", "创建都等同一个 stripe"), t("Split it, batch writes, cache reads", "拆分、批量写、缓存读")),
            (t("More than one machine", "超出单机"), t("Network and disk take most of the time", "网络和磁盘占大部分时间"), t("Shards and a storage engine", "分片加存储引擎"))]
    for i, cells in enumerate(rows):
        y = 498 + i * 67
        styles = [(AMBER, AMBER_BG, AMBER, 700, 17), (FRAME, WHITE, INK, 500, 16), (GREEN, GREEN_BG, GREEN, 700, 16)]
        for (x, w), cell, (stroke, fill, ink, weight, size) in zip(columns, cells, styles):
            c.box(x, y, w, 58, fill=fill, stroke=stroke, rx=8)
            c.centered(x, y, w, 58, cell, zh, size=size, weight=weight, fill=ink, max_lines=2)
    return c


FIGURES = [striped_locks, scale_costs]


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
