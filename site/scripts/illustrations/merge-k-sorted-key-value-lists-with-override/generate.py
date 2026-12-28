"""Render the bilingual figures for the k-way list merge guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/merge-k-sorted-key-value-lists-with-override/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/merge-k-sorted-key-value-lists-with-override"

PAPER, FRAME, INK, MUTED, WHITE = "#f8fafc", "#cfd8e3", "#142033", "#55637a", "#ffffff"
TEAL, TEAL_BG = "#0b7f8c", "#e5f4f5"
AMBER, AMBER_BG = "#a8620a", "#fdf3e1"
RED, RED_BG = "#b8382b", "#fdecea"
BLUE, BLUE_BG = "#3b5b88", "#e9eff8"
GREEN, GREEN_BG = "#2f8a4c", "#e7f5ec"
GREY, GREY_BG = "#8a96a8", "#eef2f6"
WIDTH = 640

# Fixed heights keep both language versions the same size in the article markup.
HEIGHTS = {
    "heap-round": 812,
    "strategies": 830,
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


# Each list has one color in both figures and on the share card.
LISTS = [("l0", BLUE, BLUE_BG), ("l1", AMBER, AMBER_BG), ("l2", TEAL, TEAL_BG)]
PROMPT = [[(1, 70), (3, 20), (5, 30)], [(2, 40), (3, 50)], [(1, 15), (4, 80), (5, 90)]]


def merge_rounds(lists):
    """Replay the article's algorithm so the figures show computed heap states."""
    heap = sorted((nodes[0][0], i, 0) for i, nodes in enumerate(lists) if nodes)
    rounds = []
    while heap:
        before, key = heap, heap[0][0]
        group = [entry for entry in heap if entry[0] == key]
        winner = max(i for _, i, _ in group)
        heap = [entry for entry in heap if entry[0] != key]
        heap += [(lists[i][j + 1][0], i, j + 1) for _, i, j in group if j + 1 < len(lists[i])]
        heap.sort()
        value = next(lists[i][j][1] for _, i, j in group if i == winner)
        rounds.append({"key": key, "group": [i for _, i, _ in group], "winner": winner, "value": value,
                       "before": [(i, lists[i][j]) for _, i, j in before], "after": [(i, lists[i][j]) for _, i, j in heap]})
    return rounds


def pair(node):
    return f"({node[0]},{node[1]})"


def node_box(c, x, y, w, h, node, list_index, faded=False, label=False):
    """A list node or heap entry in the color of its list."""
    name, color, fill = LISTS[list_index]
    c.box(x, y, w, h, fill=GREY_BG if faded else fill, stroke=GREY if faded else color, rx=8, dash=faded)
    if label:
        c.text(x + w / 2, y + 21, name, 16, 700, color, "middle", max_width=w - 8)
        c.text(x + w / 2, y + 43, pair(node), 18, 700, INK, "middle", max_width=w - 8)
    else:
        c.text(x + w / 2, y + h / 2 + 6.5, pair(node), 18, 700, MUTED if faded else INK, "middle", max_width=w - 8)


def heap_tree(c, center, y, entries):
    """Three heap entries: the smallest at the root, the other two as children."""
    w, h = 88, 52
    spots = [(center, y), (center - 66, y + 82), (center + 66, y + 82)]
    for x, top in spots[1:len(entries)]:
        c.line(center, y + h, x, top, GREY)
    for (x, top), (list_index, node) in zip(spots, entries):
        node_box(c, x - w / 2, top, w, h, node, list_index, label=True)


# ---------------------------------------------------------------- Figure 1
def heap_round(fonts, zh):
    t = pick(zh)
    rounds = merge_rounds(PROMPT)
    first = rounds[0]
    heading = t("One key, two lists: the later one wins", "同一个 key，后面的链表胜出")
    c = Canvas(fonts, "heap-round", heading,
               t("Round 1 pops (1,70) from l0 and (1,15) from l2 as one group. List index 2 beats 0, so (1,15) is "
                 "appended, and both lists push their next node.",
                 "第 1 轮把 l0 的 (1,70) 和 l2 的 (1,15) 作为一组弹出。listIndex 2 大于 0，"
                 "因此追加 (1,15)，两个链表都把下一个节点入堆。"))
    c.frame(heading, t("Round 1 of the example, with curKey = 1", "示例的第 1 轮，curKey = 1"), zh)

    # Left column: the three input lists. Right column: the heap built from their heads.
    c.section(130, t("1. The head of each list is in the heap", "1. 每个链表的头节点都在堆里"), INK)
    for i, nodes in enumerate(PROMPT):
        y = 160 + i * 52
        c.text(34, y + 26, LISTS[i][0], 18, 700, LISTS[i][1])
        for j, node in enumerate(nodes):
            x = 62 + j * 102
            node_box(c, x, y, 78, 40, node, i, faded=j > 0)
            if j + 1 < len(nodes):
                c.arrow(x + 80, y + 20, x + 100, y + 20, GREY, width=2, head=8)
    c.arrow(352, 232, 392, 232, INK)
    heap_tree(c, 500, 160, first["before"])

    c.section(342, t("2. Pop the group, then compare listIndex", "2. 弹出整组，再比较 listIndex"), INK)
    loser, winner = (next(e for e in first["before"] if e[0] == i) for i in sorted(first["group"]))
    c.card(32, 368, 176, 72, f"l{loser[0]} {pair(loser[1])}", f"listIndex = {loser[0]}", zh, color=GREY, fill=GREY_BG, max_lines=1, dash=True)
    c.card(248, 368, 176, 72, f"l{winner[0]} {pair(winner[1])}", f"listIndex = {winner[0]}", zh, color=GREEN, fill=GREEN_BG, max_lines=1)
    c.text(228, 411, "<", 24, 700, INK, "middle")
    c.arrow(428, 404, 470, 404, GREEN)
    c.box(474, 368, 134, 72, fill=GREEN, stroke=GREEN)
    c.text(541, 396, t("append", "追加到结果"), 16, 500, WHITE, "middle", max_width=120)
    c.text(541, 424, pair((first["key"], first["value"])), 21, 700, WHITE, "middle", max_width=120)
    c.text(120, 464, t("dropped", "丢弃"), 16, 500, MUTED, "middle", max_width=170)
    c.text(336, 464, t("wins", "胜出"), 16, 700, GREEN, "middle", max_width=170)

    c.section(504, t("3. Advance both lists, even the one that lost", "3. 两个链表都前进，包括没有胜出的"), INK)
    for row, i in enumerate(sorted(first["group"])):
        y = 540 + row * 66
        c.text(34, y + 26, LISTS[i][0], 18, 700, LISTS[i][1])
        node_box(c, 62, y, 78, 40, PROMPT[i][0], i, faded=True)
        c.arrow(144, y + 20, 206, y + 20, LISTS[i][1])
        node_box(c, 210, y, 78, 40, PROMPT[i][1], i)
        c.text(175, y + 10, "next", 16, 500, MUTED, "middle", max_width=60)
    c.arrow(304, 594, 392, 594, INK)
    c.text(348, 582, t("push", "入堆"), 16, 700, INK, "middle", max_width=84)
    heap_tree(c, 500, 526, first["after"])

    c.section(706, t(f"Result after {len(rounds)} rounds", f"{len(rounds)} 轮之后的结果"), GREEN)
    for k, step in enumerate(rounds):
        x = 32 + k * 118
        node_box(c, x, 730, 96, 52, (step["key"], step["value"]), step["winner"], label=True)
        if k + 1 < len(rounds):
            c.arrow(x + 98, 756, x + 116, 756, GREY, width=2, head=8)
    return c


# ---------------------------------------------------------------- Figure 2
def strategies(fonts, zh):
    t = pick(zh)
    heading = t("Which merge, and which heap?", "选哪种合并，选哪种堆？")
    c = Canvas(fonts, "strategies", heading,
               t("Pointers without a heap suit a small fixed k. A min-heap works for any k and can stream. Divide and "
                 "conquer has the same time bound but finishes in the last round. A max-heap needs two reversals.",
                 "不用堆的多指针适合固定的小 k。小根堆适用于任意 k，可以流式输出。分治的时间上界相同，"
                 "但最后一轮才得到结果。大根堆需要两次反转。"))
    c.frame(heading, t("k lists, N nodes in total, U distinct keys", "k 个链表，共 N 个节点，U 个不同的 key"), zh)

    c.section(130, t("Three ways to merge", "三种合并方式"), INK)
    columns = [
        (t("Pointers only", "只用指针"), BLUE, BLUE_BG, "O(k * U)",
         t("Scans k keys for each output pair", "每输出一对\n都要扫描 k 个 key"), t("Best for k = 2 or 3", "适合 k = 2 或 3")),
        (t("Min-heap", "小根堆"), GREEN, GREEN_BG, "O(N log k)",
         t("Smallest key is always on top", "堆顶始终是\n最小的 key"), t("Any k, can stream", "任意 k，可流式输出")),
        (t("Divide & conquer", "分治"), AMBER, AMBER_BG, "O(N log k)",
         t("Merges neighbors, about log k rounds", "相邻链表两两合并\n大约 log k 轮"), t("Output comes last", "最后一轮才输出")),
    ]
    w = 184
    for k, (title, color, fill, cost, note, fit) in enumerate(columns):
        x = 32 + k * 196
        mid = x + w / 2
        c.box(x, 156, w, 304, fill=WHITE, stroke=color)
        c.text(mid, 184, title, 18, 700, color, "middle", max_width=w - 14)
        if k == 0:
            # Three list heads and one scan line across all of them.
            for j in range(3):
                c.box(mid - 66 + j * 48, 222, 36, 32, fill=fill, stroke=color, rx=6)
                c.text(mid - 48 + j * 48, 244, str((1, 2, 1)[j]), 17, 700, INK, "middle")
                c.arrow(mid - 48 + j * 48, 280, mid - 48 + j * 48, 258, color, width=2, head=8)
            c.line(mid - 48, 280, mid + 48, 280, color)
        elif k == 1:
            spots = [(mid, 216), (mid - 40, 268), (mid + 40, 268)]
            for px, py in spots[1:]:
                c.line(mid, 216, px, py, color)
            for (px, py), key in zip(spots, (1, 1, 2)):
                c.dot(px, py, 17, fill, color)
                c.text(px, py + 6, str(key), 17, 700, INK, "middle")
        else:
            for j in range(4):
                c.box(mid - 74 + j * 39, 206, 31, 22, fill=fill, stroke=color, rx=5)
            for j in range(2):
                c.box(mid - 66 + j * 78, 240, 54, 22, fill=fill, stroke=color, rx=5)
                for side in (-1, 1):
                    c.line(mid - 39 + j * 78 + side * 19.5, 229, mid - 39 + j * 78 + side * 8, 239, color, width=1.8)
                c.line(mid - 39 + j * 78, 263, mid - 14 + j * 28, 273, color, width=1.8)
            c.box(mid - 40, 274, 80, 22, fill=color, stroke=color, rx=5)
        c.text(mid, 330, cost, 20, 700, color, "middle", max_width=w - 14)
        c.centered(x + 2, 342, w - 4, 64, note, zh, size=16, max_lines=2)
        c.box(x + 8, 412, w - 16, 38, fill=fill, stroke=fill, rx=8)
        c.text(mid, 437, fit, 16, 700, color, "middle", max_width=w - 20)

    c.section(500, t("Min-heap or max-heap?", "小根堆还是大根堆？"), INK)
    keys = [step["key"] for step in merge_rounds(PROMPT)]

    def row(y, label, values, color, fill):
        c.text(48, y + 25, label, 17, 700, color, max_width=250)
        for j, key in enumerate(values):
            x = 312 + j * 58
            c.box(x, y, 40, 36, fill=fill, stroke=color, rx=7)
            c.text(x + 20, y + 25, str(key), 18, 700, INK, "middle")
            if j + 1 < len(values):
                c.arrow(x + 42, y + 18, x + 56, y + 18, GREY, width=2, head=7)

    c.box(32, 526, WIDTH - 64, 84, fill=WHITE, stroke=GREEN)
    row(540, t("Min-heap pops", "小根堆弹出"), keys, GREEN, GREEN_BG)
    c.text(48, 598, t("Append each pair. The order is already final.", "逐个追加，顺序就是最终顺序。"), 16, 500, INK, max_width=WIDTH - 96)

    c.box(32, 624, WIDTH - 64, 174, fill=WHITE, stroke=RED)
    c.text(48, 652, t("First: reverse every singly linked list", "第一步：反转每个单向链表"), 16, 500, INK, max_width=WIDTH - 96)
    row(664, t("Max-heap pops", "大根堆弹出"), keys[::-1], RED, RED_BG)
    c.text(48, 728, t("Last: reverse the result as well", "最后一步：把结果也反转一次"), 16, 500, INK, max_width=WIDTH - 96)
    row(742, t("Final order", "最终顺序"), keys, MUTED, GREY_BG)
    return c


FIGURES = [heap_round, strategies]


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
