"""Render the bilingual figures for the Hospital Appointment Booking API coding guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/hospital-appointment-booking-api/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/hospital-appointment-booking-api"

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
    "slot-map": 700,
    "request-flow": 690,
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
def slot_map(fonts, zh):
    t = pick(zh)
    work_start, slot_minutes, total_slots, columns, cursor = 9 * 60, 15, 32, 4, 3
    clock = lambda minutes: f"{minutes // 60:02d}:{minutes % 60:02d}"
    heading = t("One doctor, one day: 32 slots", "一位医生的一天：32 个 slot")
    c = Canvas(fonts, "slot-map", heading,
               t("A grid of 32 slots from 09:00 to 17:00, four per hour. Slots 0, 1, and 2 are taken, "
                 "nextSlot is 3, and slots 4 to 31 are free. The start time is workStart plus slotIndex times slotMinutes.",
                 "从 09:00 到 17:00 共 32 个 slot，每小时四个。slot 0、1、2 已被预约，nextSlot 为 3，"
                 "slot 4 到 31 空闲。开始时间等于 workStart 加上 slotIndex 乘以 slotMinutes。"))
    c.frame(heading, t("Each cell shows the slot index and its start time",
                       "每格写有 slot 下标和开始时间"), zh)
    x = 32
    for label, stroke, fill in ((t("Taken", "已预约"), GREY, "#dde4ec"),
                                (t("nextSlot: booked next", "nextSlot：下一个预约"), AMBER, AMBER_BG),
                                (t("Free", "空闲"), FRAME, WHITE)):
        c.box(x, 111, 22, 18, fill=fill, stroke=stroke, rx=4)
        x += 30 + c.text(x + 30, 126, label, 16, 500, INK) + 28
    left, top, gap, w, h = 100, 146, 8, 121, 44
    for i in range(total_slots):
        row, col = divmod(i, columns)
        cx, cy = left + col * (w + gap), top + row * (h + 6)
        if col == 0:
            c.text(86, cy + 28, f"{9 + row}:00", 16, 700, MUTED, "end")
        stroke, fill, ink = ((GREY, "#dde4ec", MUTED) if i < cursor else
                             (AMBER, AMBER_BG, AMBER) if i == cursor else (FRAME, WHITE, INK))
        c.box(cx, cy, w, h, fill=fill, stroke=stroke, rx=8, width=2.6 if i == cursor else 1.6)
        c.text(cx + 14, cy + 29, str(i), 20, 700, ink)
        c.text(cx + w - 12, cy + 28, clock(work_start + i * slot_minutes), 16, 500, ink, "end", max_width=70)
    c.box(32, 562, WIDTH - 64, 104, fill=CODE_BG, stroke=CODE_BG)
    c.text(WIDTH / 2, 602, "startTime = workStart + slotIndex * slotMinutes", 18, 500, CODE_INK, "middle",
           max_width=WIDTH - 90, mono=True)
    c.text(WIDTH / 2, 640, f"09:00 + {cursor} * {slot_minutes} min = {clock(work_start + cursor * slot_minutes)}",
           18, 500, CODE_KEY, "middle", max_width=WIDTH - 90, mono=True)
    return c


# ---------------------------------------------------------------- Figure 2
def request_flow(fonts, zh):
    t = pick(zh)
    heading = t("One lock per doctor and date", "每个医生和日期一把锁")
    c = Canvas(fonts, "request-flow", heading,
               t("Requests A and B for doctor D0001 share one DaySchedule and its lock, so nextSlot goes from 0 to 1 to 2. "
                 "Request C for doctor D0002 uses another DaySchedule and lock. The responses are slot 0, slot 1, and slot 0.",
                 "请求 A 和 B 都预约医生 D0001，共用一个 DaySchedule 和它的锁，nextSlot 从 0 变成 1 再变成 2。"
                 "请求 C 预约医生 D0002，使用另一个 DaySchedule 和另一把锁。响应依次是 slot 0、slot 1 和 slot 0。"))
    c.frame(heading, t("Three POST requests arrive at the same time", "三个 POST 请求同时到达"), zh)
    w, gap = 184, 12
    xs = [32 + k * (w + gap) for k in range(3)]
    mid = [x + w / 2 for x in xs]
    colors = [(TEAL, TEAL_BG), (BLUE, BLUE_BG), (AMBER, AMBER_BG)]
    doctors = ["D0001", "D0001", "D0002"]
    for k in range(3):
        c.card(xs[k], 114, w, 78, t(f"Request {'ABC'[k]}", f"请求 {'ABC'[k]}"), f"{doctors[k]}, 2026-03-02", zh,
               color=colors[k][0], fill=colors[k][1], body_size=16, max_lines=1)
    # The map holds one schedule for the shared key and one for the other doctor.
    c.box(20, 230, WIDTH - 40, 262, fill=GREY_BG, stroke=GREY, rx=12, dash=True)
    c.text(WIDTH / 2, 474, t("Concurrent map: (doctorId, date) to DaySchedule",
                             "并发 map：从 (doctorId, date) 到 DaySchedule"), 17, 700, MUTED, "middle", max_width=WIDTH - 80)
    entries = [(xs[0], 2 * w + gap, "D0001, 2026-03-02", [("0", None), ("1", TEAL), ("2", BLUE)], "AB"),
               (xs[2], w, "D0002, 2026-03-02", [("0", None), ("1", AMBER)], "C")]
    for x, width, key, steps, names in entries:
        c.box(x, 252, width, 192, fill=WHITE, stroke=INK)
        center = x + width / 2
        c.text(center, 282, key, 18, 700, INK, "middle", max_width=width - 16)
        lock = t("Own lock: one request at a time", "自己的锁：一次只进一个请求") if len(names) == 2 else t("Own lock", "自己的锁")
        c.box(center - (300 if len(names) == 2 else 120) / 2, 296, 300 if len(names) == 2 else 120, 32,
              fill=RED_BG, stroke=RED, rx=16)
        c.text(center, 318, lock, 16, 700, RED, "middle", max_width=(284 if len(names) == 2 else 108))
        c.text(center, 356, "nextSlot", 16, 500, MUTED, "middle", max_width=width - 16)
        pitch, size = 104, 44
        first = center - (len(steps) - 1) * pitch / 2
        for i, (value, color) in enumerate(steps):
            sx = first + i * pitch
            c.box(sx - size / 2, 382, size, size, fill=WHITE, stroke=color or GREY, rx=8, width=2.4)
            c.text(sx, 412, value, 21, 700, color or INK, "middle")
            if i:
                c.arrow(sx - pitch + size / 2 + 6, 404, sx - size / 2 - 6, 404, color)
                c.text(sx - pitch / 2, 392, names[i - 1], 16, 700, color, "middle")
    slots = [("slot 0", "09:00-09:15"), ("slot 1", "09:15-09:30"), ("slot 0", "09:00-09:15")]
    for k, (slot, period) in enumerate(slots):
        c.arrow(mid[k], 196, mid[k], 248, colors[k][0])
        c.arrow(mid[k], 496, mid[k], 540, colors[k][0])
        c.card(xs[k], 546, w, 78, t(f"{'ABC'[k]} gets {slot}", f"{'ABC'[k]} 得到 {slot}"), period, zh,
               color=colors[k][0], fill=colors[k][1], body_size=17, max_lines=1)
    c.paragraph(32, 658, t("A and B share a key and take turns. C does not wait for them.",
                           "A 和 B 的键相同，需要排队。C 的键不同，不用等它们。"),
                WIDTH - 64, zh, size=16, fill=INK, max_lines=1)
    return c


FIGURES = [slot_map, request_flow]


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
