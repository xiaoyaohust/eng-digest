"""Render the bilingual figures for the Server-Sent Events field note.

Text is outlined into SVG paths so each figure looks the same on every device,
with or without an installed CJK font. Usage, from site/:

    python scripts/illustrations/server-sent-events/generate.py /path/to/fonts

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
DESTINATION = SITE / "public/images/field-notes/server-sent-events"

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
    "stream-format": 950,
    "connection-pools": 940,
    "buffering-path": 980,
    "scale-out": 960,
    "modern-shapes": 1000,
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
def stream_format(fonts, zh):
    t = pick(zh)
    c = Canvas(fonts, "stream-format",
               t("Polling, long polling, and one open stream", "轮询、长轮询与一条打开的流"),
               t("Three request patterns over ten seconds, then the bytes inside one SSE response.",
                 "十秒内的三种请求方式，以及一条 SSE 响应里的字节。"))
    c.frame(t("Polling, long polling, and one open stream", "轮询、长轮询与一条打开的流"),
            t("Ten seconds of traffic for one page, then one SSE body",
              "同一个页面十秒内的流量，以及一条 SSE 响应里的字节"), zh)
    c.section(140, t("Requests on the wire", "线路上的请求"))
    x0, x1 = 196, 604
    sx = lambda s: x0 + (x1 - x0) * s / 10
    events = [3.2, 4.0, 6.8, 9.1]
    lanes = [
        (t("Short polling", "短轮询"), t("5 requests, 1 with data", "5 次请求，1 次有数据")),
        (t("Long polling", "长轮询"), t("A new request after each event", "每个事件后重新请求")),
        (t("SSE", "SSE"), t("1 request, events written as they occur", "1 次请求，事件随时写入")),
    ]
    for i, (name, note) in enumerate(lanes):
        y = 196 + i * 92
        c.text(32, y + 6, name, 19, 700, max_width=150)
        c.line(x0, y, x1, y, FRAME, 2)
        if i == 0:
            for k, s in enumerate([0, 2, 4, 6, 8]):
                has = k == 2
                c.box(sx(s) + 2, y - 11, sx(0.9) - x0, 22, fill=TEAL_BG if has else GREY_BG,
                      stroke=TEAL if has else GREY, rx=5, width=1.5)
            c.dot(sx(4.45), y, 5, TEAL)
        elif i == 1:
            spans = [(0, 3.2), (3.35, 4.0), (4.15, 6.8), (6.95, 9.1), (9.25, 10)]
            for a, b in spans:
                c.box(sx(a) + 1, y - 11, sx(b) - sx(a) - 2, 22, fill=AMBER_BG, stroke=AMBER, rx=5, width=1.5)
            for s in events:
                c.dot(sx(s) - 4, y, 5, TEAL)
        else:
            c.box(sx(0) + 1, y - 11, sx(10) - sx(0) - 2, 22, fill=TEAL_BG, stroke=TEAL, rx=5, width=1.5)
            for s in events:
                c.dot(sx(s), y, 5, TEAL)
        c.text(x0, y + 38, note, 15, 500, MUTED, max_width=x1 - x0)
    for s in range(0, 11, 2):
        c.line(sx(s), 455, sx(s), 462, MUTED, 1.5)
        c.text(sx(s), 482, f"{s} s", 14, 500, MUTED, "middle")
    c.dot(x0 + 6, 512, 5, TEAL)
    c.text(x0 + 18, 518, t("event", "事件"), 15, 500, MUTED)
    c.box(x0 + 90, 503, 26, 18, fill=GREY_BG, stroke=GREY, rx=4, width=1.5)
    c.text(x0 + 124, 518, t("empty response", "空响应"), 15, 500, MUTED)
    c.box(x0 + 260, 503, 26, 18, fill=AMBER_BG, stroke=AMBER, rx=4, width=1.5)
    c.text(x0 + 294, 518, t("held request", "挂起的请求"), 15, 500, MUTED)

    c.section(566, t("Inside one text/event-stream body", "一条 text/event-stream 响应体的内部"))
    rows = [
        ("retry: 5000", t("reconnect delay in ms", "重连等待，单位毫秒"), MUTED),
        (": heartbeat", t("comment, the browser drops it", "注释，浏览器直接丢弃"), MUTED),
        ("", t("blank line ends the block", "空行结束这一块"), MUTED),
        ("id: 8812:1042", t("sent back as Last-Event-ID", "保存下来，重连时作为 Last-Event-ID"), MUTED),
        ("event: log", t("listener name", "监听器名称"), MUTED),
        ("data: Compiling storage", t("payload text", "载荷文本"), MUTED),
        ("", t("blank line: dispatch event 1042", "空行：分发事件 1042"), TEAL),
        ("id: 8812:1043", "", MUTED),
        ("event: status", "", MUTED),
        ('data: {"state":"failed",', t("two data lines are joined", "两行 data 会被拼接"), MUTED),
        ('data:  "step":"tests"}', t("with a line feed", "中间用换行符连接"), MUTED),
        ("", t("blank line: dispatch event 1043", "空行：分发事件 1043"), TEAL),
    ]
    top, step = 596, 23
    c.box(32, top, 300, len(rows) * step + 20, fill=CODE_BG, stroke=CODE_BG, rx=10)
    for i, (code, note, color) in enumerate(rows):
        y = top + 26 + i * step
        if code:
            key, _, rest = code.partition(":")
            if code.startswith(":"):
                c.text(46, y, code, 15, 500, CODE_DIM, mono=True, max_width=276)
            else:
                c.text(46, y, key + ":", 15, 700, CODE_KEY, mono=True)
                c.text(46 + (len(key) + 1) * 9, y, rest, 15, 500, CODE_INK, mono=True,
                       max_width=276 - (len(key) + 1) * 9)
        else:
            c.text(46, y, t("(blank line)", "（空行）"), 13, 500, CODE_DIM, max_width=200)
        if note:
            c.line(338, y - 5, 350, y - 5, color if color == TEAL else FRAME, 2)
            c.text(356, y, note, 15, 700 if color == TEAL else 500, color, max_width=WIDTH - 32 - 356)
    c.paragraph(32, top + len(rows) * step + 50,
                t("A stream that ends before a blank line drops the unfinished event.",
                  "流若在空行之前中断，未完成的事件会被丢弃。"), WIDTH - 64, zh, size=15, fill=MUTED, max_lines=1)
    return c


# ---------------------------------------------------------------- Figure 2
def connection_pools(fonts, zh):
    t = pick(zh)
    c = Canvas(fonts, "connection-pools",
               t("How each HTTP version carries SSE streams", "各个 HTTP 版本如何承载 SSE 流"),
               t("HTTP/1.1 uses one of six connections per stream, HTTP/2 multiplexes streams over one TCP connection, and HTTP/3 gives each stream independent loss recovery.",
                 "HTTP/1.1 每条流占用六个连接之一，HTTP/2 在一条 TCP 连接上复用多条流，HTTP/3 让每条流独立恢复丢包。"))
    c.frame(t("How each HTTP version carries SSE", "各个 HTTP 版本如何承载 SSE"),
            t("Six build tabs open on one host, and a seventh tab loads its API data",
              "同一主机上开着六个构建页面，第七个页面要加载 API 数据"), zh)

    # HTTP/1.1 panel
    c.section(140, "HTTP/1.1", RED)
    for i in range(6):
        x = 32 + i * 96
        c.box(x, 162, 88, 58, fill=RED_BG, stroke=RED, rx=8)
        c.text(x + 44, 186, t(f"conn {i + 1}", f"连接 {i + 1}"), 15, 700, RED, "middle", max_width=80)
        c.text(x + 44, 208, t(f"tab {i + 1} SSE", f"页面 {i + 1} SSE"), 14, 500, INK, "middle", max_width=80)
    c.box(32, 236, 280, 46, fill=GREY_BG, stroke=GREY, rx=8, dash=True)
    c.centered(32, 236, 280, 46, t("Tab 7: GET /api/builds waits", "页面 7：GET /api/builds 排队"), zh, 16, 700, INK, 1)
    c.paragraph(328, 250, t("Six per host, shared across tabs. The queue clears only when a stream closes.",
                            "每个主机六个，所有页面共用。只有某条流关闭，排队的请求才能发出。"),
                WIDTH - 360, zh, size=15, fill=MUTED, max_lines=3, leading=1.3)

    # HTTP/2 panel
    c.section(330, "HTTP/2", BLUE)
    c.box(32, 352, WIDTH - 64, 250, fill=BLUE_BG, stroke=BLUE, rx=12)
    c.text(48, 380, t("One TCP connection, one TLS session", "一条 TCP 连接，一个 TLS 会话"), 17, 700, BLUE, max_width=WIDTH - 96)
    for i, label in enumerate(["1", "3", "5", "7", "9", "11", "13"]):
        x = 48 + i * 79
        sse = i < 6
        c.box(x, 396, 70, 54, fill=WHITE, stroke=TEAL if sse else AMBER, rx=8)
        c.text(x + 35, 418, t(f"stream {label}", f"流 {label}"), 13, 700, TEAL if sse else AMBER, "middle", max_width=64)
        c.text(x + 35, 438, "SSE" if sse else "API", 14, 500, INK, "middle", max_width=64)
    rows = [
        (t("Stream limit", "并发流上限"), t("SETTINGS_MAX_CONCURRENT_STREAMS, usually 100", "SETTINGS_MAX_CONCURRENT_STREAMS，通常为 100")),
        (t("Flow control", "流量控制"), t("65,535 byte window per stream and per connection, reopened by WINDOW_UPDATE",
                                       "每条流和整条连接各有 65,535 字节初始窗口，靠 WINDOW_UPDATE 重新打开")),
        (t("Packet loss", "丢包"), t("One lost TCP segment delays every stream behind it",
                                    "一个 TCP 段丢失，后面所有流的数据都要等待")),
    ]
    y = 478
    for name, body in rows:
        c.text(48, y, name, 15, 700, INK, max_width=136)
        n = c.paragraph(196, y, body, WIDTH - 64 - 180, zh, size=15, fill=INK, max_lines=2, leading=1.35)
        y += 20 * n + 14

    # HTTP/3 panel
    c.section(640, "HTTP/3", GREEN)
    c.box(32, 662, WIDTH - 64, 204, fill=GREEN_BG, stroke=GREEN, rx=12)
    c.text(48, 690, t("QUIC over UDP: streams recover loss separately", "基于 UDP 的 QUIC：每条流独立恢复丢包"), 17, 700, GREEN, max_width=WIDTH - 96)
    for i in range(3):
        y = 712 + i * 34
        c.line(140, y + 10, 560, y + 10, GREEN, 3)
        c.text(48, y + 16, t(f"stream {4 * i}", f"流 {4 * i}"), 15, 700, INK, max_width=86)
        for k in range(5):
            x = 170 + k * 80
            lost = i == 1 and k == 2
            if lost:
                c.box(x - 14, y + 1, 28, 18, fill=RED_BG, stroke=RED, rx=4, width=1.5)
                c.line(x - 7, y + 4, x + 7, y + 16, RED, 2)
                c.line(x + 7, y + 4, x - 7, y + 16, RED, 2)
            else:
                c.box(x - 14, y + 1, 28, 18, fill=WHITE, stroke=GREEN, rx=4, width=1.5)
    c.paragraph(48, 830, t("Only stream 4 waits for its lost packet. The client can also move the connection to a new network path.",
                           "只有流 4 等待自己丢失的包。客户端还能把连接迁移到新的网络路径上。"),
                WIDTH - 96, zh, size=15, fill=INK, max_lines=2, leading=1.35)
    c.paragraph(32, 902, t("Each hop negotiates its own version. An edge that speaks HTTP/3 to browsers may still use HTTP/1.1 to the origin.",
                           "每一跳单独协商版本。边缘节点对浏览器用 HTTP/3，到源站仍可能是 HTTP/1.1。"),
                WIDTH - 64, zh, size=15, fill=MUTED, max_lines=2, leading=1.35)
    return c


# ---------------------------------------------------------------- Figure 3
def buffering_path(fonts, zh):
    t = pick(zh)
    c = Canvas(fonts, "buffering-path",
               t("Where an event can wait on its way to the page", "事件在发往页面的路上会在哪里停留"),
               t("Hops from publisher to page code, with the buffering, compression, timer, and backpressure traps at each hop and the policy for a full queue.",
                 "从发布方到页面代码的每一跳，以及各跳上的缓冲、压缩、计时器和背压陷阱，还有队列满时的处理策略。"))
    c.frame(t("Where an event can wait", "事件会在哪里停留"),
            t("Every hop can hold bytes or end the stream",
              "从发布方到页面，每一跳都可能扣住字节，或者断开这条流"), zh)
    hops = [
        (t("Publisher", "发布方"), t("50 events/s × 400 B", "每秒 50 个事件 × 400 B"), BLUE),
        (t("Gateway queue", "网关队列"), t("one bounded queue per stream", "每条流一个有界队列"), TEAL),
        (t("Kernel send buffer", "内核发送缓冲区"), t("16 KB default, autotuned", "默认 16 KB，可自动调整"), TEAL),
        (t("Reverse proxy", "反向代理"), t("buffering and idle timeout", "响应缓冲与空闲超时"), AMBER),
        (t("CDN edge", "CDN 边缘"), t("compression and read timeout", "压缩与读取超时"), AMBER),
        (t("Browser parser", "浏览器解析器"), t("dispatches on each blank line", "遇到空行即分发"), BLUE),
    ]
    traps = [
        "",
        t("Full queue: apply the policy below", "队列满了：按下方策略处理"),
        t("Full buffer: write returns EAGAIN", "缓冲区满：write 返回 EAGAIN"),
        t("Send X-Accel-Buffering: no", "返回 X-Accel-Buffering: no"),
        t("gzip waits for a full block", "gzip 要攒满一块才输出"),
        t("Comments never reach page code", "注释不会交给页面代码"),
    ]
    x, w, h, gap = 32, 300, 64, 26
    y = 136
    for i, ((name, note, color), trap) in enumerate(zip(hops, traps)):
        c.card(x, y, w, h, name, note, zh, color=color, title_size=18, body_size=15, max_lines=1)
        if trap:
            c.line(x + w + 4, y + h / 2, x + w + 22, y + h / 2, RED if i in (1, 2) else AMBER, 2, dash=True)
            c.box(x + w + 24, y + 6, WIDTH - 32 - (x + w + 24), h - 12, fill=RED_BG if i in (1, 2) else AMBER_BG,
                  stroke=RED if i in (1, 2) else AMBER, rx=8, width=1.5)
            c.centered(x + w + 24, y + 6, WIDTH - 32 - (x + w + 24), h - 12, trap, zh, 15, 700,
                       RED if i in (1, 2) else AMBER, 2, 1.2)
        if i < len(hops) - 1:
            c.arrow(x + w / 2, y + h + 2, x + w / 2, y + h + gap - 3, INK)
        y += h + gap
    c.arrow(x + w / 2, y - gap + 2, x + w / 2, y - 4, INK)
    c.text(x + w / 2, y + 16, t("Page code", "页面代码"), 18, 700, INK, "middle")

    top = y + 58
    c.section(top, t("When a stream's queue reaches its limit", "当一条流的队列到达上限"))
    c.paragraph(32, top + 40, t("Slow reader drains 5,000 B/s. The queue grows 15,000 B/s and fills 64 KiB in about 4.4 s.",
                                "慢客户端每秒读走 5,000 B，队列每秒增长 15,000 B，约 4.4 秒填满 64 KiB。"),
                WIDTH - 64, zh, size=16, fill=INK, max_lines=2, leading=1.35)
    bw = (WIDTH - 64 - 16) / 2
    c.card(32, top + 92, bw, 128, t("Replaceable state", "可替换的状态"),
           t("Coalesce: keep only the newest status or progress value", "合并：只保留最新的状态或进度值"),
           zh, color=TEAL, fill=TEAL_BG, title_size=18, body_size=15, max_lines=3)
    c.card(32 + bw + 16, top + 92, bw, 128, t("Ordered history", "有序的历史"),
           t("Close the stream; the client resumes from its last ID or gets a snapshot",
             "关闭这条流；客户端从最后的 ID 续传，或者收到快照"),
           zh, color=RED, fill=RED_BG, title_size=18, body_size=15, max_lines=3)
    return c


# ---------------------------------------------------------------- Figure 4
def scale_out(fonts, zh):
    t = pick(zh)
    c = Canvas(fonts, "scale-out",
               t("SSE gateways in front of a retained log", "以保留日志为后端的 SSE 网关"),
               t("Publishers append to a retained log, gateways subscribe per topic and fan out to local streams, and a reconnecting client resumes on any gateway from Last-Event-ID or receives a snapshot.",
                 "发布方写入保留日志，网关按主题订阅并向本地的流扇出；重连的客户端可以在任意网关凭 Last-Event-ID 续传，或者收到快照。"))
    c.frame(t("Gateways hold streams, the log holds history", "网关持有连接，日志保存历史"),
            t("Event IDs name log positions, so any gateway can resume a client",
              "事件 ID 指向日志中的位置，所以任何网关都能为任何客户端续传"), zh)
    c.card(32, 132, WIDTH - 64, 64, t("Publishers", "发布方"), t("build workers append events", "构建机写入事件"), zh,
           color=BLUE, title_size=18, body_size=15, max_lines=1)
    c.arrow(WIDTH / 2, 198, WIDTH / 2, 226, INK)
    c.box(32, 228, WIDTH - 64, 148, fill=BLUE_BG, stroke=BLUE, rx=12)
    c.text(48, 256, t("Retained log, partitioned by topic", "按主题分区的保留日志"), 17, 700, BLUE, max_width=WIDTH - 96)
    for r, name in enumerate([t("build 8812", "构建 8812"), t("build 9050", "构建 9050")]):
        y = 274 + r * 46
        c.text(48, y + 24, name, 15, 700, INK, max_width=110)
        for k in range(9):
            x = 160 + k * 46
            old = k < 2
            c.box(x, y + 6, 40, 26, fill=GREY_BG if old else WHITE, stroke=GREY if old else BLUE, rx=4, width=1.4,
                  dash=old)
            if r == 0:
                c.text(x + 20, y + 24, str(1036 + k), 12, 500, MUTED if old else INK, "middle")
    c.text(160, 366, t("expired", "已过期"), 13, 700, GREY)
    c.text(WIDTH - 48, 366, t("10 min retention window", "10 分钟保留窗口"), 13, 700, BLUE, "end")

    gws = [t("Gateway A", "网关 A"), t("Gateway B", "网关 B"), t("Gateway C", "网关 C")]
    gw, gy = (WIDTH - 64 - 2 * 14) / 3, 430
    for i, name in enumerate(gws):
        x = 32 + i * (gw + 14)
        c.arrow(x + gw / 2, 378, x + gw / 2, gy - 4, BLUE)
        c.card(x, gy, gw, 96, name, t("one subscription per topic", "每个主题订阅一次"), zh, color=TEAL,
               title_size=17, body_size=14, max_lines=2)
    c.box(32, 556, WIDTH - 64, 44, fill=WHITE, stroke=FRAME, rx=10)
    c.centered(32, 556, WIDTH - 64, 44, t("Load balancer: new streams go to any healthy gateway", "负载均衡：新流可以落到任何健康的网关"),
               zh, 15, 700, INK, 1)
    for i in range(3):
        x = 32 + i * (gw + 14) + gw / 2
        c.line(x, 528, x, 554, MUTED, 2)
    c.arrow(WIDTH / 2, 602, WIDTH / 2, 630, MUTED)
    c.box(32, 632, WIDTH - 64, 44, fill=GREY_BG, stroke=GREY, rx=10)
    c.centered(32, 632, WIDTH - 64, 44, t("Browsers, each with one stream", "浏览器，每个页面一条流"), zh, 15, 700, INK, 1)

    c.section(718, t("A client reconnects with Last-Event-ID: 8812:1039", "客户端带着 Last-Event-ID: 8812:1039 重连"))
    bw = (WIDTH - 64 - 16) / 2
    c.card(32, 744, bw, 112, t("Inside the window", "在窗口之内"),
           t("Replay 1040 onward from the log, then switch to live events", "从日志重放 1040 及之后，再切到实时事件"),
           zh, color=TEAL, fill=TEAL_BG, title_size=17, body_size=15, max_lines=3)
    c.card(32 + bw + 16, 744, bw, 112, t("Older than the window", "早于窗口"),
           t("Send event: snapshot with full state and a fresh ID", "发送 event: snapshot，附完整状态和新的 ID"),
           zh, color=RED, fill=RED_BG, title_size=17, body_size=15, max_lines=3)
    c.paragraph(32, 892, t("Each stream gets its own retry value, for example 3 to 30 s, so 200,000 reconnects average about 6,700/s instead of 66,700/s.",
                           "每条流拿到不同的 retry 值，例如 3 到 30 秒，20 万次重连平均约每秒 6,700 次，而不是每秒 66,700 次。"),
                WIDTH - 64, zh, size=15, fill=MUTED, max_lines=3, leading=1.4)
    return c


# ---------------------------------------------------------------- Figure 5
def modern_shapes(fonts, zh):
    t = pick(zh)
    c = Canvas(fonts, "modern-shapes",
               t("Three shapes of SSE in current use", "当下常见的三种 SSE 用法"),
               t("Browser EventSource, POST with fetch and a ReadableStream, and edge fanout through a hub or proxy, compared by who opens, resumes, and holds the stream.",
                 "浏览器 EventSource、用 fetch 和 ReadableStream 发起的 POST，以及经由中心节点或代理的边缘扇出，按谁打开、谁续传、谁持有连接来比较。"))
    c.frame(t("Three shapes of SSE in current use", "当下常见的三种 SSE 用法"),
            t("Same wire format. Who opens, resumes, and holds the stream differs",
              "线路格式相同，谁来打开、续传和持有这条流各不相同"), zh)
    shapes = [
        (t("Browser EventSource", "浏览器 EventSource"), TEAL, TEAL_BG,
         [t("GET only, cookies via withCredentials", "只能 GET，Cookie 靠 withCredentials"),
          t("Browser reconnects and sends Last-Event-ID", "浏览器自动重连并发送 Last-Event-ID"),
          t("No custom headers, comments invisible", "不能加自定义头，看不到注释")],
         t("dashboards, notifications, build logs", "看板、通知、构建日志")),
        (t("POST with fetch and ReadableStream", "fetch 加 ReadableStream 的 POST"), BLUE, BLUE_BG,
         [t("JSON body and an Authorization header", "带 JSON 请求体和 Authorization 头"),
          t("Client code parses events and decides on retry", "客户端代码解析事件并决定是否重试"),
          t("Errors after 200 arrive as events", "200 之后的错误以事件形式到达")],
         t("LLM token streams, MCP Streamable HTTP", "LLM 逐 token 输出、MCP Streamable HTTP")),
        (t("Edge fanout through a hub or proxy", "经由中心节点或代理的边缘扇出"), AMBER, AMBER_BG,
         [t("Origin publishes each event once", "源站每个事件只发布一次"),
          t("Hub holds many client streams near users", "中心节点在靠近用户处持有大量客户端流"),
          t("Hub keeps history for Last-Event-ID", "中心节点为 Last-Event-ID 保存历史")],
         t("broadcast updates via Pushpin, Fastly Fanout, Mercure", "广播更新：Pushpin、Fastly Fanout、Mercure")),
    ]
    y = 136
    for name, color, bg, bullets, use in shapes:
        h = 262
        c.box(32, y, WIDTH - 64, h - 18, fill=bg, stroke=color, rx=12)
        c.text(52, y + 34, name, 20, 700, color, max_width=WIDTH - 104)
        for k, b in enumerate(bullets):
            by = y + 74 + k * 40
            c.dot(60, by - 6, 4.5, color)
            c.text(76, by, b, 16, 500, INK, max_width=WIDTH - 64 - 60)
        c.line(52, y + 192, WIDTH - 52, y + 192, color, 1.2, dash=True)
        c.text(52, y + 222, t("Used for: ", "适用：") + use, 15, 700, MUTED, max_width=WIDTH - 104)
        y += h
    c.paragraph(32, y + 26, t("In each shape, someone must keep history behind the event IDs and cap memory per client.",
                              "无论哪种用法，都要有人在事件 ID 背后保存历史，并限制每个客户端占用的内存。"),
                WIDTH - 64, zh, size=15, fill=MUTED, max_lines=2, leading=1.4)
    return c


FIGURES = [stream_format, connection_pools, buffering_path, scale_out, modern_shapes]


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
