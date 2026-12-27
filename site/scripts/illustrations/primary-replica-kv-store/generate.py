"""Render the bilingual figures for the Primary-Replica KV Store coding guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/primary-replica-kv-store/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/primary-replica-kv-store"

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
    "replication-flow": 850,
    "version-check": 830,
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
def replication_flow(fonts, zh):
    t = pick(zh)
    heading = t("One write, three replicas", "一次写入，三个 replica")
    c = Canvas(fonts, "replication-flow", heading,
               t("The primary checks the version, logs version 7, stores it, and sends it to three replicas. Two "
                 "acknowledge it. The third is offline and catches up later. requiredAcks decides when the client gets a reply.",
                 "Primary 检查版本号，把版本 7 写入日志并存入 map，再发给三个 replica。其中两个确认，第三个离线，"
                 "稍后追平。requiredAcks 决定客户端什么时候得到响应。"))
    c.frame(heading, t("Version 7 is written while replica 3 is offline", "写入版本 7 时，replica 3 处于离线状态"), zh)

    # Write path: client, primary with its three local steps, then the fan-out.
    c.box(220, 112, 200, 42, fill=GREY_BG, stroke=INK)
    c.text(320, 139, t("Client: put, delete", "客户端：put、delete"), 17, 700, INK, "middle", max_width=184)
    c.arrow(320, 156, 320, 180, INK)
    c.box(32, 184, WIDTH - 64, 140, fill=TEAL_BG, stroke=TEAL)
    c.text(320, 212, "PRIMARY", 19, 700, TEAL, "middle")
    steps = [t("1. Check expectedVersion", "1. 检查 expectedVersion"), t("2. Append v7 to the log", "2. 把 v7 追加到日志"),
             t("3. Store v7 in the map", "3. 把 v7 存入 map")]
    w, gap = 168, 20
    for k, step in enumerate(steps):
        x = 48 + k * (w + gap)
        c.box(x, 226, w, 58, fill=WHITE, stroke=TEAL)
        c.centered(x, 226, w, 58, step, zh, size=16, max_lines=2)
        if k:
            c.arrow(x - gap + 2, 255, x - 2, 255, TEAL, head=8)
    c.text(320, 309, t("All three steps run while this key is locked", "三个步骤都在锁住这个 key 时完成"), 16, 500, MUTED,
           "middle", max_width=WIDTH - 100)
    w, gap = 184, 12
    for k in range(3):
        x, online = 32 + k * (w + gap), k < 2
        mid, color, fill = x + w / 2, GREEN if online else RED, GREEN_BG if online else RED_BG
        c.arrow(mid - 22, 328, mid - 22, 386, color, dash=not online)
        c.text(mid - 32, 364, "v7", 17, 700, color, "end")
        if online:
            c.arrow(mid + 22, 386, mid + 22, 328, color)
            c.text(mid + 32, 364, "ack", 17, 700, color)
        else:
            c.text(mid - 8, 364, t("not received", "未收到"), 16, 700, color, max_width=100)
        c.card(x, 390, w, 98, f"Replica {k + 1}",
               "lastVersion = 7" if online else t("lastVersion = 5\nLater gets v6, v7", "lastVersion = 5\n稍后补上 v6、v7"),
               zh, color=color, fill=fill, body_size=16, max_lines=2, dash=not online)

    # When the client gets its reply, for three values of requiredAcks.
    c.section(526, t("When does the client get its reply?", "客户端什么时候得到响应？"), INK)
    rows = [("requiredAcks = 0", t("After the local write", "本地写完后"), "OK", GREEN, GREEN_BG),
            ("requiredAcks = 2", t("After 2 acks", "收到 2 个 ack 后"), "OK", GREEN, GREEN_BG),
            ("requiredAcks = 3", t("After replica 3 fails", "replica 3 失败后"), "UNDER_REPLICATED", AMBER, AMBER_BG)]
    for i, (setting, moment, status, color, fill) in enumerate(rows):
        y = 548 + i * 46
        c.box(32, y, WIDTH - 64, 40, fill=WHITE, stroke=FRAME, rx=8)
        c.text(46, y + 26, setting, 17, 700, INK, max_width=160)
        c.text(214, y + 26, moment, 16, 500, INK, max_width=184)
        c.box(408, y + 5, 192, 30, fill=fill, stroke=color, rx=15)
        c.text(504, y + 26, status, 16, 700, color, "middle", max_width=180)

    # Read paths.
    c.section(720, t("Where do reads go?", "读请求走哪里？"), INK)
    c.card(32, 742, 282, 84, t("Needs the newest value", "必须读到最新值"), t("Read from the primary", "从 primary 读"), zh,
           color=TEAL, fill=TEAL_BG, title_size=18, max_lines=1)
    c.card(326, 742, 282, 84, t("Hot key, old value is fine", "热点 key，可接受旧值"),
           t("Spread over the replicas", "分散到各个 replica"), zh, color=BLUE, fill=BLUE_BG, title_size=18, max_lines=1)
    return c


# ---------------------------------------------------------------- Figure 2
def version_check(fonts, zh):
    t = pick(zh)
    heading = t("One version number, two jobs", "一个版本号，两种用途")
    c = Canvas(fonts, "version-check", heading,
               t("A replica receives v2, v1, v4, and v3 and keeps only newer changes, so the deleted key stays deleted. "
                 "Two clients write with expectedVersion v5: the first succeeds, the second gets a conflict and retries.",
                 "Replica 依次收到 v2、v1、v4、v3，只保留更新的修改，所以已删除的 key 不会恢复。"
                 "两个客户端都以 v5 作为 expectedVersion 写入：第一个成功，第二个得到冲突后重试。"))
    c.frame(heading, t("Late messages on a replica, and two writers on the primary",
                       "Replica 上迟到的消息，以及 primary 上的两个写入者"), zh)

    # Panel 1: out-of-order delivery. The rows are computed with the same rules as the article's code.
    c.section(130, t("1. A replica receives entries out of order", "1. Replica 乱序收到条目"), TEAL)
    columns = [(32, 176), (214, 128), (348, 134), (488, 120)]
    for (x, w), label in zip(columns, (t("Arrives", "到达"), t("Newer?", "版本更大？"), t("Key k", "key k"), "lastVersion")):
        c.text(x + w / 2, 166, label, 16, 700, MUTED, "middle", max_width=w)
    values = {1: "old", 2: "new", 3: "late", 4: None}
    stored, seen, last = 0, set(), 0
    for i, version in enumerate((2, 1, 4, 3)):
        newer, before = version > stored, stored
        stored = max(stored, version)
        seen.add(version)
        while last + 1 in seen:
            last += 1
        y = 178 + i * 56
        value = values[version]
        cells = [f"v{version}: put {value}" if value else f"v{version}: delete",
                 (f"{version} > {before}" if newer else f"{version} < {before}"),
                 f"{values[stored]}@v{stored}" if values[stored] else t(f"deleted@v{stored}", f"已删除@v{stored}"), str(last)]
        styles = [(GREY, WHITE, INK), (GREEN, GREEN_BG, GREEN) if newer else (AMBER, AMBER_BG, AMBER),
                  (RED, RED_BG, RED) if not values[stored] else (TEAL, TEAL_BG, TEAL), (GREY, WHITE, INK)]
        for (x, w), cell, (stroke, fill, ink) in zip(columns, cells, styles):
            c.box(x, y, w, 46, fill=fill, stroke=stroke, rx=8)
            c.text(x + w / 2, y + 30, cell, 18, 700, ink, "middle", max_width=w - 12)
    c.paragraph(32, 426, t("The tombstone at v4 stops the late v3 from bringing the key back.",
                           "v4 的 tombstone 挡住了迟到的 v3，key 不会重新出现。"), WIDTH - 64, zh, size=16, max_lines=1)

    # Panel 2: compare-and-set between two clients.
    c.section(474, t("2. Two clients update the same key with CAS", "2. 两个客户端用 CAS 更新同一个 key"), BLUE)
    lanes = [(32, 200), (244, 152), (408, 200)]
    for (x, w), label, color in zip(lanes, (t("Client A", "客户端 A"), "stock", t("Client B", "客户端 B")), (TEAL, INK, BLUE)):
        c.text(x + w / 2, 510, label, 18, 700, color, "middle", max_width=w)
    rows = [(t("reads 10@v5", "读到 10@v5"), "10@v5", t("reads 10@v5", "读到 10@v5"), None),
            (t("put 9, expect v5", "put 9，期望 v5"), "9@v6", None, "A"),
            (None, "9@v6", t("put 9, expect v5", "put 9，期望 v5"), "X"),
            (None, "9@v6", t("reads 9@v6", "读到 9@v6"), None),
            (None, "8@v7", t("put 8, expect v6", "put 8，期望 v6"), "B")]
    for i, (left, state, right, outcome) in enumerate(rows):
        # The rejected write gets a taller box, which also holds its result.
        y, h = 524 + i * 54 + (20 if i > 2 else 0), 64 if outcome == "X" else 44
        changed = outcome in ("A", "B")
        c.box(lanes[1][0], y, lanes[1][1], h, fill=GREEN_BG if changed else WHITE, stroke=GREEN if changed else GREY, rx=8)
        c.text(320, y + h / 2 + 7, state, 19, 700, GREEN if changed else INK, "middle", max_width=140)
        for (x, w), text, color, fill in ((lanes[0], left, TEAL, TEAL_BG), (lanes[2], right, BLUE, BLUE_BG)):
            if text:
                failed = outcome == "X"
                c.box(x, y, w, h, fill=RED_BG if failed else fill, stroke=RED if failed else color, rx=8)
                c.text(x + w / 2, y + 29, text, 17, 700, RED if failed else color, "middle", max_width=w - 12)
        if outcome == "X":
            c.text(508, y + 52, "VERSION_CONFLICT", 16, 700, RED, "middle", max_width=188)
    return c


FIGURES = [replication_flow, version_check]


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
