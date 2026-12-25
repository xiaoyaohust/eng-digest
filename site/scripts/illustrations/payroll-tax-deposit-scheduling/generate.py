"""Render the bilingual figures for the Payroll Tax Deposit Scheduling coding guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/payroll-tax-deposit-scheduling/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/payroll-tax-deposit-scheduling"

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
    "semiweekly-timeline": 670,
    "monthly-rule": 560,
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
def monthly_rule(fonts, zh):
    t = pick(zh)
    heading = t("Monthly: due on the 15th of the next month", "Monthly：下个月 15 日存入")
    c = Canvas(fonts, "monthly-rule", heading,
               t("Payrolls of 100 on February 3 and 300 on February 20 become one deposit of 400 due March 15, 2026. "
                 "A payroll of 50 on March 5 is due April 15, 2026. December 2026 payrolls are due January 15, 2027.",
                 "2 月 3 日的 100 和 2 月 20 日的 300 合并为 2026 年 3 月 15 日到期的一笔 400。"
                 "3 月 5 日的 50 在 2026 年 4 月 15 日到期。2026 年 12 月的 payroll 在 2027 年 1 月 15 日到期。"))
    c.frame(heading, t("Every payroll in one calendar month shares one due date",
                       "同一个自然月里的所有 payroll 共用一个 due date"), zh)
    left, right, w, h = 32, 368, 240, 104
    c.text(left + w / 2, 134, t("Pay month", "发薪月份"), 17, 700, MUTED, "middle", max_width=w)
    c.text(right + w / 2, 134, t("Deposit", "存款"), 17, 700, MUTED, "middle", max_width=w)
    rows = [
        (t("February 2026", "2026 年 2 月"), t("Feb 3: 100\nFeb 20: 300", "2 月 3 日：100\n2 月 20 日：300"),
         "2026-03-15", t("100 + 300 = 400", "100 + 300 = 400"), TEAL, TEAL_BG),
        (t("March 2026", "2026 年 3 月"), t("Mar 5: 50", "3 月 5 日：50"), "2026-04-15", "50", BLUE, BLUE_BG),
        (t("December 2026", "2026 年 12 月"), t("Any December payday", "12 月的任意发薪日"),
         "2027-01-15", t("The year rolls over", "自动跨到下一年"), AMBER, AMBER_BG),
    ]
    for r, (month, paydays, due, amount, color, fill) in enumerate(rows):
        y = 152 + r * 120
        c.card(left, y, w, h, month, paydays, zh, color=color, body_size=17)
        c.arrow(left + w + 10, y + h / 2, right - 10, y + h / 2, color)
        c.card(right, y, w, h, due, amount, zh, color=color, fill=fill, title_size=21, body_size=17)
    c.paragraph(32, 528, t("The day of the month never matters, only the month and year.",
                           "发薪日是几号并不影响结果，只看年份和月份。"),
                WIDTH - 64, zh, size=16, fill=MUTED, max_lines=1)
    return c


# ---------------------------------------------------------------- Figure 2
def semiweekly_timeline(fonts, zh):
    t = pick(zh)
    heading = t("Semiweekly: two weekday groups", "Semiweekly：按星期几分成两组")
    c = Canvas(fonts, "semiweekly-timeline", heading,
               t("Four January 2026 payrolls map to three deposits. Tuesday January 6 is due Friday January 9. "
                 "Wednesday January 7 and Friday January 9 are both due Wednesday January 14 and add up to 500. "
                 "Monday January 12 is due Friday January 16.",
                 "2026 年 1 月的四笔 payroll 对应三笔存款。1 月 6 日周二的 due date 是 1 月 9 日周五。"
                 "1 月 7 日周三和 1 月 9 日周五的 due date 都是 1 月 14 日周三，合计 500。"
                 "1 月 12 日周一的 due date 是 1 月 16 日周五。"))
    c.frame(heading, t("January 2026: four payrolls become three deposits",
                       "2026 年 1 月：四笔 payroll 变成三笔存款"), zh)
    names = t(["Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"],
              ["周二", "周三", "周四", "周五", "周六", "周日", "周一", "周二", "周三", "周四", "周五"])
    to_wednesday = {1, 2, 3, 8, 9, 10}
    paid = {0: "100", 1: "200", 3: "300", 6: "150"}
    due = {3: ("100", AMBER, AMBER_BG), 8: ("500", TEAL, TEAL_BG), 10: ("150", AMBER, AMBER_BG)}
    step, w = 52.4, 48
    center = lambda k: 32 + k * step + w / 2
    c.text(WIDTH / 2, 138, t("Payday and tax", "发薪日与税额"), 17, 700, MUTED, "middle", max_width=WIDTH - 64)
    c.text(WIDTH / 2, 446, t("Due date and deposit", "Due date 与存款金额"), 17, 700, MUTED, "middle", max_width=WIDTH - 64)
    for k, label in enumerate(names):
        x = center(k) - w / 2
        group, group_bg = (TEAL, TEAL_BG) if k in to_wednesday else (AMBER, AMBER_BG)
        active = k in paid
        c.box(x, 154, w, 78, fill=group_bg if active else WHITE, stroke=group if active else FRAME, rx=8)
        c.text(center(k), 174, label, 15, 500, group if active else MUTED, "middle", max_width=w - 4)
        c.text(center(k), 195, str(6 + k), 17, 700, INK if active else MUTED, "middle", max_width=w - 4)
        if active:
            c.text(center(k), 221, paid[k], 17, 700, group, "middle", max_width=w - 4)
        amount, color, fill = due.get(k, (None, FRAME, WHITE))
        c.box(x, 340, w, 78, fill=fill, stroke=color, rx=8)
        c.text(center(k), 360, label, 15, 500, color if amount else MUTED, "middle", max_width=w - 4)
        c.text(center(k), 381, str(6 + k), 17, 700, INK if amount else MUTED, "middle", max_width=w - 4)
        if amount:
            c.text(center(k), 407, amount, 17, 700, color, "middle", max_width=w - 4)
    # Arrows run from each payday to its due date, with the two that share January 14 side by side.
    for start, end in ((0, 3), (1, 8), (3, 8), (6, 10)):
        color = TEAL if start in to_wednesday else AMBER
        shift = {1: -7, 3: 7}.get(start, 0)
        c.arrow(center(start), 238, center(end) + shift, 335, color)
    bw = (WIDTH - 64 - 16) / 2
    c.card(32, 474, bw, 108, t("Wed, Thu, Fri", "周三、周四、周五"),
           t("Due the following Wednesday,\n5 to 7 days later", "下一个周三存入，\n相隔 5 到 7 天"),
           zh, color=TEAL, fill=TEAL_BG, body_size=17, max_lines=2)
    c.card(48 + bw, 474, bw, 108, t("Sat, Sun, Mon, Tue", "周六、周日、周一、周二"),
           t("Due the following Friday,\n3 to 6 days later", "下一个周五存入，\n相隔 3 到 6 天"),
           zh, color=AMBER, fill=AMBER_BG, body_size=17, max_lines=2)
    c.paragraph(32, 616, t("Following is strict: a Wednesday payday is due seven days later, never the same day.",
                           "周三发薪时，“下一个周三”是七天后的周三，不是当天。"),
                WIDTH - 64, zh, size=16, fill=INK, max_lines=2)
    return c


FIGURES = [monthly_rule, semiweekly_timeline]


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
