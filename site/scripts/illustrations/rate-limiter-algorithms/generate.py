"""Render the bilingual figures for the rate limiter guide.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/rate-limiter-algorithms/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/coding/rate-limiter-algorithms"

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
    "four-algorithms": 930,
    "scaling-out": 1000,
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


REQUESTS = [700, 800, 900, 1000, 1100, 1200, 1700]  # Arrival times in ms, the example in the article
LIMIT, WINDOW_MS, RATE_PER_MS = 3, 1000, 3 / 1000


def simulate():
    """Run the example through each algorithm: (time, value checked, accepted) per request."""
    fixed, sliding, token, leaky, releases = [], [], [], [], []
    window, count = None, 0
    accepted = []
    tokens = float(LIMIT)
    water, previous = 0.0, REQUESTS[0]
    for time in REQUESTS:
        if time // WINDOW_MS != window:
            window, count = time // WINDOW_MS, 0
        fixed.append((time, count, count < LIMIT))
        count += count < LIMIT

        accepted = [t for t in accepted if time - t < WINDOW_MS]
        sliding.append((time, len(accepted), len(accepted) < LIMIT))
        if len(accepted) < LIMIT:
            accepted.append(time)

        change = (time - previous) * RATE_PER_MS
        previous = time
        tokens = min(LIMIT, tokens + change)
        token.append((time, tokens, tokens >= 1))
        tokens -= tokens >= 1

        water = max(0.0, water - change)
        fits = water + 1 <= LIMIT
        leaky.append((time, water, fits))
        if fits:
            water += 1
            releases.append(max(time, releases[-1] + 1 / RATE_PER_MS) if releases else time)
    return fixed, sliding, token, leaky, releases


def at(time):
    """Horizontal position of a time in ms. The axis runs from 600 to 2100."""
    return 132 + (time - 600) * 0.312


# ---------------------------------------------------------------- Figure 1
def four_algorithms(fonts, zh):
    t = pick(zh)
    fixed, sliding, token, leaky, releases = simulate()
    heading = t("Same requests, four algorithms", "同样的请求，四种算法")
    c = Canvas(fonts, "four-algorithms", heading,
               t("Fixed window passes six requests around the 1000 ms boundary. The sliding log passes three per second. "
                 "Token bucket passes a request whenever a token is available. Leaky bucket accepts the same requests "
                 "and releases them at an even pace.",
                 "固定窗口在 1000 ms 边界两侧放过六个请求。滑动窗口日志每秒最多放过三个。令牌桶只要有令牌就放行。"
                 "漏桶接受同样的请求，但匀速放出。"))
    c.frame(heading, t("Limit 3 per 1000 ms, or capacity 3 and 3 per second", "每 1000 ms 最多 3 次，或容量 3、每秒 3 个"), zh)

    # Legend
    c.dot(42, 117, 9, GREEN)
    c.text(58, 123, t("pass", "放行"), 16, 500, INK)
    c.dot(132, 117, 9, WHITE, RED)
    c.text(148, 123, t("reject", "拒绝"), 16, 500, INK)
    c.text(608, 123, t("number = value checked", "数字 = 判断时看到的值"), 16, 500, MUTED, "end")

    def panel(y, h, title, note, color, label, results, decimals):
        c.box(24, y, WIDTH - 48, h, fill=WHITE, stroke=color)
        c.text(40, y + 28, title, 19, 700, color)
        c.text(600, y + 28, note, 16, 500, INK, "end", max_width=360)
        c.text(40, y + 60, label, 16, 700, MUTED, max_width=84)
        c.text(40, y + 88, t("request", "请求"), 16, 700, MUTED, max_width=84)
        c.line(at(600), y + 82, at(2100), y + 82, FRAME)
        for time, value, ok in results:
            c.text(at(time), y + 60, f"{value:.{decimals}f}", 16, 500, INK if ok else RED, "middle", max_width=30)
            c.dot(at(time), y + 82, 9, GREEN if ok else WHITE, None if ok else RED)
            if not ok:
                for side in (-1, 1):
                    c.line(at(time) - 4, y + 82 - 4 * side, at(time) + 4, y + 82 + 4 * side, RED)

    def ticks(y, times):
        for time in times:
            c.text(at(time), y, str(round(time)), 16, 500, MUTED, "middle", max_width=44)

    def bracket(y, start, end, label, color):
        c.line(at(start), y, at(end), y, color)
        for time in (start, end):
            c.line(at(time), y - 6, at(time), y + 6, color)
        c.text((at(start) + at(end)) / 2, y + 22, label, 16, 700, color, "middle", max_width=300)

    top = 140
    panel(top, 172, t("Fixed window", "固定窗口"), t("the count resets at 1000", "计数在 1000 处清零"), RED, t("count", "计数"), fixed, 0)
    c.line(at(1000) - 12, top + 42, at(1000) - 12, top + 98, RED, dash=True)  # Just before the request at 1000
    ticks(top + 116, [700, 1000, 1700])
    bracket(top + 134, 700, 1200, t("6 pass in 500 ms", "500 ms 内放过 6 个"), RED)

    top += 184
    panel(top, 172, t("Sliding window log", "滑动窗口日志"), t("never more than 3 in 1000 ms", "任意 1000 ms 内不超过 3"), BLUE, t("count", "计数"), sliding, 0)
    ticks(top + 116, [700, 1000, 1700])
    bracket(top + 134, 700, 1700, t("700 leaves after 1000 ms", "700 在 1000 ms 后移出"), BLUE)

    top += 184
    panel(top, 186, t("Token bucket", "令牌桶"), t("needs at least 1 token", "至少要有 1 个令牌"), TEAL, t("tokens", "令牌"), token, 1)
    # Token level over time: it drops by one at each accepted request and refills in between, up to the capacity.
    base, unit = top + 172, 21
    level = lambda time, value: f"{at(time):.1f} {base - value * unit:.1f}"
    points, previous, value = [level(600, LIMIT)], 600, float(LIMIT)
    for time, available, ok in token:
        points.append(level(time, available))
        value, previous = available - ok, time
        points.append(level(time, value))
    full = previous + (LIMIT - value) / RATE_PER_MS
    points += [level(full, LIMIT), level(2100, LIMIT)] if full < 2100 else [level(2100, value + (2100 - previous) * RATE_PER_MS)]
    c.add(f'<path d="M{at(600):.1f} {base}L{"L".join(points)}L{at(2100):.1f} {base}Z" fill="{TEAL_BG}"/>')
    c.add(f'<path d="M{"L".join(points)}" fill="none" stroke="{TEAL}" stroke-width="2.4" stroke-linejoin="round"/>')
    c.line(at(600), base - unit, at(2100), base - unit, AMBER, 1.6, dash=True)
    c.text(40, base - 2 * unit - 8, t("level", "余量"), 16, 700, MUTED, max_width=84)
    c.text(at(600) - 8, base - unit + 6, "1", 16, 700, AMBER, "end")

    top += 198
    panel(top, 206, t("Leaky bucket", "漏桶"), t("the queue leaves at a steady rate", "排队的请求匀速流出"), AMBER, t("water", "水量"), leaky, 1)
    c.text(40, top + 154, t("output", "输出"), 16, 700, MUTED, max_width=84)
    c.line(at(600), top + 148, at(2100), top + 148, FRAME)
    for (time, _, _), release in zip([r for r in leaky if r[2]], releases):
        c.arrow(at(time), top + 94, at(release), top + 137, AMBER, 1.8, head=8)
        c.dot(at(release), top + 148, 9, AMBER)
    ticks(top + 180, releases)
    return c


# ---------------------------------------------------------------- Figure 2
def scaling_out(fonts, zh):
    t = pick(zh)
    heading = t("One limit across many servers", "多台服务器，同一个限额")
    c = Canvas(fonts, "scaling-out", heading,
               t("Design 1 routes each key to one server with consistent hashing and local buckets. Design 2 keeps all "
                 "buckets in Redis. Design 3 puts a coarse local limit in front of an accurate Redis limit.",
                 "方案 1 用一致性哈希把每个 key 固定路由到一台服务器，桶在本地内存。方案 2 把所有桶放在 Redis。"
                 "方案 3 先做本地粗限流，再用 Redis 精确限流。"))
    c.frame(heading, t("Route the key, share the state, or do both", "固定路由、共享状态，或者两者结合"), zh)

    def label_box(x, y, w, h, title, note, color, fill=WHITE, solid=False):
        c.box(x, y, w, h, fill=color if solid else fill, stroke=color)
        ink = WHITE if solid else color
        if note:
            c.text(x + w / 2, y + h / 2 - 5, title, 17, 700, ink, "middle", max_width=w - 10)
            c.text(x + w / 2, y + h / 2 + 18, note, 16, 500, WHITE if solid else INK, "middle", max_width=w - 10)
        else:
            c.text(x + w / 2, y + h / 2 + 6, title, 17, 700, ink, "middle", max_width=w - 10)

    def chip(x, y, w, text, color, fill):
        c.box(x, y, w, 34, fill=fill, stroke=fill, rx=8)
        c.text(x + w / 2, y + 23, text, 16, 500, color, "middle", max_width=w - 12)

    servers = [("A", BLUE, BLUE_BG), ("B", TEAL, TEAL_BG), ("C", AMBER, AMBER_BG)]

    # Design 1: gateway, ring, and three servers with local buckets
    c.section(130, t("1. Consistent hashing, buckets in local memory", "1. 一致性哈希，桶在本地内存"), INK)
    label_box(32, 208, 138, 66, t("Gateway", "网关"), "hash(userId)", INK)
    cx, cy, r = 288, 241, 66
    c.arrow(172, 241, cx - r - 12, 241, INK)
    angles = (-60, 0, 60)
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GREY}" stroke-width="3"/>')
    c.text(cx, cy + 6, t("hash ring", "哈希环"), 16, 700, MUTED, "middle", max_width=100)
    for i, ((name, color, fill), angle) in enumerate(zip(servers, angles)):
        px, py = cx + r * math.cos(math.radians(angle)), cy + r * math.sin(math.radians(angle))
        y = 154 + i * 62
        c.arrow(px + 14, py, 432, y + 25, color)
        c.dot(px, py, 14, fill, color)
        c.text(px, py + 6, name, 16, 700, color, "middle")
        c.box(436, y, 172, 50, fill=fill, stroke=color)
        c.text(448, y + 31, name, 18, 700, color)
        for j, key in enumerate((("u1", "u4"), ("u2", "u7"), ("u3", "u5"))[i]):
            c.box(476 + j * 64, y + 9, 56, 32, fill=WHITE, stroke=color, rx=7)
            c.text(504 + j * 64, y + 31, key, 16, 500, INK, "middle")
    for i, text in enumerate((
        t("New server: some keys restart full", "扩容：部分 key 重新满桶"),
        t("Crash: local counters are lost", "宕机：本地计数丢失"),
        t("Hot key: one server is overloaded", "热点 key：压垮一台机器"),
        t("Gateway must hash the same key", "网关必须按同一个 key 哈希"),
    )):
        chip(32 + (i % 2) * 292, 354 + (i // 2) * 42, 284, text, RED, RED_BG)

    # Design 2: any server, one shared Redis
    c.section(472, t("2. Central Redis, any server can handle any key", "2. 集中式 Redis，任何服务器都能处理"), INK)
    for i, (name, color, fill) in enumerate(servers):
        y = 500 + i * 48
        label_box(32, y, 150, 38, t(f"Server {name}", f"服务器 {name}"), "", color, fill)
        c.arrow(184, y + 19, 290, 567 + (i - 1) * 24, color)
    label_box(294, 520, 314, 94, t("Redis: one bucket per key", "Redis：每个 key 一个桶"),
              t("Lua script: refill, check, save", "Lua 脚本：补充、判断、保存"), GREEN, GREEN_BG)
    chip(32, 652, 284, t("One count for all servers", "所有服务器共用一份计数"), GREEN, GREEN_BG)
    chip(324, 652, 284, t("Network trip, shards, failover", "网络往返、分片、故障切换"), RED, RED_BG)

    # Design 3: coarse local limit first, accurate limit for key endpoints
    c.section(728, t("3. Two layers", "3. 两层限流"), INK)
    label_box(32, 800, 176, 76, t("Gateway", "网关"), t("coarse local limit", "本地粗限流"), INK)
    label_box(468, 756, 140, 164, t("Service", "业务服务"), "", GREEN, solid=True)
    c.arrow(210, 822, 250, 779, BLUE)
    c.box(254, 760, 172, 38, fill=BLUE_BG, stroke=BLUE_BG, rx=8)
    c.text(340, 785, t("normal endpoints", "普通接口"), 16, 500, INK, "middle", max_width=164)
    c.arrow(428, 779, 464, 779, BLUE)
    c.arrow(210, 854, 250, 883, TEAL)
    label_box(254, 846, 172, 74, t("Redis limit", "Redis 精确限流"), t("login, payment", "登录、支付"), TEAL, TEAL_BG)
    c.arrow(428, 883, 464, 883, TEAL)
    chip(32, 938, 576, t("Floods stop at the gateway. Only key endpoints pay for Redis.", "洪峰在网关就被挡住，只有关键接口才需要访问 Redis。"), INK, GREY_BG)
    return c


FIGURES = [four_algorithms, scaling_out]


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
