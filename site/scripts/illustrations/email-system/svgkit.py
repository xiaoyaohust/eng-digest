"""Small SVG toolkit for the email system design diagrams.

Text stays live (selectable, using the reader's system fonts, as the site's
Mermaid diagrams do). Every label is measured with a conservative metric so
the generator fails instead of emitting text that overflows its box.
"""
from html import escape
from pathlib import Path

from PIL import ImageFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]

SANS = ("-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, "
        "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'Noto Sans CJK SC', "
        "'Noto Sans SC', sans-serif")
MONO = ("ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', "
        "'PingFang SC', 'Microsoft YaHei', monospace")

# Palette, tuned to read on both the light and dark site themes because the
# figure carries its own light panel.
BG = "#f8fafc"
FRAME = "#cfd8e3"
INK = "#142033"
MUTED = "#55637a"
WHITE = "#ffffff"
STYLE = {
    "sync": {"stroke": "#0b7f8c", "fill": "#e5f4f5", "text": "#075e68"},
    "async": {"stroke": "#b86e0b", "fill": "#fdf3e1", "text": "#8a5208"},
    "store": {"stroke": "#3b5b88", "fill": "#e9eff8", "text": "#28466f"},
    "durable": {"stroke": "#c0392b", "fill": "#fdecea", "text": "#9b2c21"},
    "ok": {"stroke": "#2f8a4c", "fill": "#e7f5ec", "text": "#1f6b37"},
    "neutral": {"stroke": "#7a8799", "fill": WHITE, "text": INK},
    "muted": {"stroke": "#9aa7b8", "fill": "#f1f4f8", "text": MUTED},
    "violet": {"stroke": "#6b4fb3", "fill": "#f0ecfa", "text": "#4e3690"},
}

import os
FONT_SCALE = float(os.environ.get("FONT_SCALE", "1"))
_FONT_CACHE = {}
_LATIN = {400: "/System/Library/Fonts/Supplemental/Arial.ttf",
          700: "/System/Library/Fonts/Supplemental/Arial Bold.ttf"}
_CJK = str(SITE / "scripts/fonts/NotoSansSC-Regular.ttf")
_MONO = "/System/Library/Fonts/Menlo.ttc"


def _font(path, size):
    key = (path, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size=size)
    return _FONT_CACHE[key]


def is_cjk(ch):
    o = ord(ch)
    return 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF or 0x3000 <= o <= 0x303F


def text_width(s, size, weight=400, mono=False):
    """Conservative rendered width in px (system UI fonts run ~8% wider than Arial)."""
    scale = 10  # measure at 10x for sub-pixel accuracy
    total = 0.0
    for ch in s:
        if is_cjk(ch):
            total += _font(_CJK, size * scale).getlength(ch) / scale * 1.02
        elif mono:
            total += _font(_MONO, size * scale).getlength(ch) / scale * 1.04
        else:
            w = 700 if weight >= 600 else 400
            total += _font(_LATIN[w], size * scale).getlength(ch) / scale * 1.08
    return total


class Overflow(Exception):
    pass


class Canvas:
    def __init__(self, width, height, title, desc, lang):
        self.w, self.h, self.title, self.desc, self.lang = width, height, title, desc, lang
        self.body = []
        self.markers = set()
        self.problems = []

    # ---------------------------------------------------------------- text
    def text(self, x, y, s, size=14, weight=400, fill=INK, anchor="start", mono=False,
             maxw=None, italic=False):
        size = round(size * FONT_SCALE, 2)
        width = text_width(s, size, weight, mono)
        if maxw is not None and width > maxw + 0.5:
            self.problems.append(f"[{self.lang}] '{s}' is {width:.0f}px, limit {maxw:.0f}px")
        if anchor == "start":
            left = x
        elif anchor == "middle":
            left = x - width / 2
        else:
            left = x - width
        if left < 6 or left + width > self.w - 6:
            self.problems.append(f"[{self.lang}] '{s}' leaves the canvas ({left:.0f}..{left + width:.0f})")
        fam = MONO if mono else SANS
        style = f' font-style="italic"' if italic else ""
        self.body.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{escape(fam)}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{style}>{escape(s)}</text>')
        return width

    def label(self, x, y, s, size=12.5, fill=MUTED, anchor="middle", weight=400, mono=False, pad=4, bg=BG):
        """Text with a halo rectangle so it stays legible on top of lines."""
        width = text_width(s, size * FONT_SCALE, weight, mono)
        left = x - width / 2 if anchor == "middle" else (x if anchor == "start" else x - width)
        hs = size * FONT_SCALE
        self.body.append(
            f'<rect x="{left - pad:.1f}" y="{y - hs * 0.95:.1f}" width="{width + 2 * pad:.1f}" '
            f'height="{hs * 1.35:.1f}" rx="3" fill="{bg}" opacity="0.94"/>')
        self.text(x, y, s, size=size, weight=weight, fill=fill, anchor=anchor, mono=mono)

    # --------------------------------------------------------------- shapes
    def rect(self, x, y, w, h, kind="neutral", rx=10, dash=None, sw=1.6, fill=None):
        st = STYLE[kind]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.body.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill or st["fill"]}" '
            f'stroke="{st["stroke"]}" stroke-width="{sw}"{d}/>')

    def zone(self, x, y, w, h, title, kind="muted", size=13.5, dash="6 5"):
        st = STYLE[kind]
        self.body.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{st["fill"]}" '
            f'fill-opacity="0.55" stroke="{st["stroke"]}" stroke-width="1.3" stroke-dasharray="{dash}"/>')
        if title:
            self.text(x + 16, y + 22, title, size=size, weight=700, fill=st["text"], maxw=w - 32)

    def box(self, x, y, w, h, title, lines=(), kind="neutral", tsize=15.5, lsize=12.8,
            mono_title=False, mono_lines=False, align="middle", dash=None, rx=10, title_fill=None,
            line_fill=None):
        self.rect(x, y, w, h, kind, rx=rx, dash=dash)
        st = STYLE[kind]
        pad = 10
        th = tsize * 1.3 if title else 0
        lh = lsize * 1.42
        block = th + lh * len(lines)
        top = y + (h - block) / 2
        cx = x + w / 2 if align == "middle" else x + pad
        maxw = w - 2 * pad
        if top < y + 3:
            self.problems.append(f"[{self.lang}] box '{title}' is too short for its text")
        if title:
            self.text(cx, top + tsize * 0.98, title, size=tsize, weight=700,
                      fill=title_fill or st["text"], anchor=align if align == "middle" else "start",
                      mono=mono_title, maxw=maxw)
        for i, line in enumerate(lines):
            ly = top + th + lh * i + lsize * 1.05
            self.text(cx, ly, line, size=lsize, fill=line_fill or (INK if kind != "muted" else MUTED),
                      anchor=align if align == "middle" else "start", mono=mono_lines, maxw=maxw)

    def badge(self, cx, cy, s, kind="durable", r=11):
        st = STYLE[kind]
        self.body.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{st["stroke"]}"/>')
        self.text(cx, cy + 4.6, s, size=12.5, weight=700, fill=WHITE, anchor="middle")

    # --------------------------------------------------------------- arrows
    def _marker(self, kind):
        self.markers.add(kind)
        return f"url(#arrow-{kind})"

    def arrow(self, points, kind="sync", dashed=None, head=True, sw=2.0, both=False):
        st = STYLE[kind]
        if dashed is None:
            dashed = kind == "async"
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in points)
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        end = f' marker-end="{self._marker(kind)}"' if head else ""
        start = f' marker-start="{self._marker(kind)}"' if both else ""
        self.body.append(
            f'<path d="{d}" fill="none" stroke="{st["stroke"]}" stroke-width="{sw}"{dash}'
            f' stroke-linejoin="round"{end}{start}/>')

    def line(self, x1, y1, x2, y2, color=FRAME, sw=1.2, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.body.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{d}/>')

    # --------------------------------------------------------------- header
    def header(self, title, subtitle):
        self.text(32, 42, title, size=22, weight=700, fill=INK, maxw=self.w - 64)
        if subtitle:
            self.text(32, 66, subtitle, size=13.5, fill=MUTED, maxw=self.w - 64)

    def legend(self, items, x, y, gap=22):
        """items: list of (kind, dashed, label). Drawn right-aligned column at x..."""
        for i, (kind, dashed, s) in enumerate(items):
            yy = y + i * gap
            self.arrow([(x, yy), (x + 36, yy)], kind=kind, dashed=dashed, sw=2)
            self.text(x + 46, yy + 4.5, s, size=12.5, fill=MUTED)

    # --------------------------------------------------------------- output
    def svg(self):
        defs = []
        for kind in sorted(self.markers):
            c = STYLE[kind]["stroke"]
            defs.append(
                f'<marker id="arrow-{kind}" viewBox="0 0 10 10" refX="8.6" refY="5" markerWidth="7.5" '
                f'markerHeight="7.5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="{c}"/></marker>')
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-labelledby="title desc" '
            f'lang="{"zh-CN" if self.lang == "zh" else "en"}">\n'
            f'  <title id="title">{escape(self.title)}</title>\n'
            f'  <desc id="desc">{escape(self.desc)}</desc>\n'
            f'  <defs>{"".join(defs)}</defs>\n'
            f'  <rect x="0.75" y="0.75" width="{self.w - 1.5}" height="{self.h - 1.5}" rx="16" '
            f'fill="{BG}" stroke="{FRAME}" stroke-width="1.5"/>\n')
        return head + "\n".join("  " + b for b in self.body) + "\n</svg>\n"
