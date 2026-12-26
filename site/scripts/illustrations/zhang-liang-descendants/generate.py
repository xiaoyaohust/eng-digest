"""Render the bilingual figures for the essay on the descendants of Zhang Liang.

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the Fontsource Noto Sans SC 5.3.1 files
noto-sans-sc-chinese-simplified-500-normal.woff2 and
noto-sans-sc-chinese-simplified-700-normal.woff2 (see README.md).
Requires fonttools and brotli.
"""
from pathlib import Path
import json
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/zhang-liang-descendants"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
GOLD, GOLD_BG = "#8a6420", "#f4e8cb"
BLUE, BLUE_BG, RED, RED_BG, CARD, SAND = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0", "#efe6d2"
GREEN, GREEN_BG = "#3f6b3a", "#e2ebdc"
DASH = ' stroke-dasharray="5 6"'
WIDTH = 720


class Fonts:
    def __init__(self, folder):
        self.faces = {}
        for weight in (500, 700):
            font = TTFont(Path(folder) / f"noto-sans-sc-chinese-simplified-{weight}-normal.woff2")
            self.faces[weight] = (font, font.getGlyphSet(), font.getBestCmap(), font["hmtx"])

    def glyph(self, weight, char):
        font, glyphs, cmap, hmtx = self.faces[weight]
        if ord(char) not in cmap:
            raise SystemExit(f"Missing glyph {char!r} (U+{ord(char):04X}) at weight {weight}")
        name = cmap[ord(char)]
        return name, glyphs, hmtx[name][0]

    def width(self, text, size, weight):
        return sum(self.glyph(weight, c)[2] for c in text) * size / 1000


class Canvas:
    def __init__(self, fonts, height, title, desc, zh):
        self.fonts, self.height, self.title, self.desc, self.zh = fonts, height, title, desc, zh
        self.defs, self.body = {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size=18, weight=500, fill=INK, anchor="start"):
        if anchor != "start":
            w = self.fonts.width(text, size, weight)
            x -= w / 2 if anchor == "middle" else w
        uses, advance = [], 0
        for char in text:
            name, glyphs, adv = self.fonts.glyph(weight, char)
            key = f"g{weight}_{ord(char):x}"
            if char != " ":
                if key not in self.defs:
                    pen = SVGPathPen(glyphs)
                    glyphs[name].draw(pen)
                    self.defs[key] = pen.getCommands()
                if self.defs[key]:
                    uses.append(f'<use href="#{key}" x="{advance:.1f}"/>')
            advance += adv
        scale = size / 1000
        self.add(f'<g fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({scale:.4f} {-scale:.4f})">{"".join(uses)}</g>')

    def wrap(self, text, size, weight, width):
        zh = self.zh
        lines, line = [], ""
        tokens = list(text) if zh else text.split(" ")
        joiner = "" if zh else " "
        for token in tokens:
            trial = token if not line else line + joiner + token
            if self.fonts.width(trial, size, weight) <= width:
                line = trial
            elif zh and token in "，。、：”）》！":
                line = trial  # keep closing punctuation on the line it closes
            elif zh and line and line[-1] in "《“（":
                lines.append(line[:-1])  # an opening mark moves down with its text
                line = line[-1] + token
            else:
                lines.append(line)
                line = token
        if line:
            lines.append(line)
        return lines

    def paragraph(self, x, y, text, width, size=17, weight=500, fill=INK, leading=1.4, anchor="start"):
        lines = self.wrap(text, size, weight, width)
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, weight, fill, anchor)
        return len(lines)

    def lines_height(self, text, size, weight, width, leading=1.4):
        return len(self.wrap(text, size, weight, width)) * size * leading

    def frame(self, heading, subtitle):
        self.add(f'<rect x="0" y="0" width="{WIDTH}" height="{self.height}" rx="16" fill="{PAPER}" stroke="none"/>')
        self.add(f'<rect x="14" y="14" width="{WIDTH - 28}" height="{self.height - 28}" rx="9" fill="none" stroke="{FRAME}"/>')
        self.text(36, 66, heading, 28 if self.zh else 26, 700)
        if self.paragraph(36, 98, subtitle, 648, size=16, fill=MUTED) > 1:
            raise SystemExit(f"Subtitle wraps: {subtitle}")
        self.add(f'<path d="M34 118H686" fill="none" stroke="{FRAME}" stroke-width="2" stroke-linecap="round"/>')

    def box(self, x, y, w, h, fill=CARD, stroke=FRAME, rx=12, dash=False, width=1):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{extra}/>')

    def arrow(self, x1, y1, x2, y2, color, width=3):
        self.add(f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>')
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        a = (x2 - ux * 12 + px * 7, y2 - uy * 12 + py * 7)
        b = (x2 - ux * 12 - px * 7, y2 - uy * 12 - py * 7)
        self.add(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{x2} {y2}L{b[0]:.1f} {b[1]:.1f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')

    def save(self, name):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img"><title>{self.title}</title><desc>{self.desc}</desc>\n'
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{name}-{'zh' if self.zh else 'en'}.svg").write_text(svg)


def legend(c, y, items):
    x = 36
    for color, label in items:
        c.box(x, y - 13, 16, 16, fill=color, stroke=color, rx=4)
        c.text(x + 24, y, label, 15, 500, MUTED)
        x += 24 + c.fonts.width(label, 15, 500) + 30


def trajectory(fonts, zh):
    rows = [
        ("前189至前186年", "张良去世，张不疑继承留侯", "《汉书》本传推得前189年，两部史书的功臣表都推得前186年", BLUE),
        ("前188年", "张辟强十五岁，任侍中，向丞相献策", "《史记》：“吕氏权由此起。”他此后不见于史书", BLUE),
        ("前180年", "功臣诛灭诸吕，文帝随后即位", "史书没有提到张家有人被杀", BLUE),
        ("前177或前175年", "张不疑获罪，死罪赎为城旦，国除", "《史记》作文帝五年，《汉书》有三年、五年两说", RED),
        ("前62年", "张良玄孙之子张千秋，获诏免除赋役", "他住在阳陵，爵位是公乘，列为第六代", GREEN),
    ] if zh else [
        ("189 to 186 BCE", "Zhang Liang dies and Zhang Buyi inherits the title", "The Book of Han biography points to 189, both tables of ministers to 186", BLUE),
        ("188 BCE", "Zhang Biqiang, fifteen, advises the chancellor", "\u201cThe power of the Lü clan began from this.\u201d He then leaves the record", BLUE),
        ("180 BCE", "The Lü clan is destroyed and Emperor Wen is enthroned", "No source says that any of the Zhang family were killed", BLUE),
        ("177 or 175 BCE", "Zhang Buyi: death redeemed to hard labor, title abolished", "The Records say year 5 of Emperor Wen. The Book of Han says 3 and 5", RED),
        ("62 BCE", "Zhang Qianqiu, sixth generation, is exempted by edict", "He lived at Yangling and held the rank of gongcheng", GREEN),
    ]
    probe = Canvas(fonts, 0, "", "", zh)
    x_card, w_card = 206, 478
    hs = [round(probe.lines_height(h, 18, 700, w_card - 32, 1.3) + probe.lines_height(n, 15, 500, w_card - 32, 1.4) + 30) for _, h, n, _ in rows]
    top, gap, jump = 172, 16, 74
    height = round(top + sum(hs) + gap * 3 + jump + 34)
    c = Canvas(fonts, height, "留侯一家在西汉的轨迹" if zh else "The family of the Marquis of Liu under the Western Han",
               "爵位废除以后，后代仍见于西汉官方记录。" if zh else "Descendants stayed on the Han court's records after the title was abolished.", zh)
    c.frame("爵位断了，人还在" if zh else "The title ended, the family did not",
            "据《史记》《汉书》整理，间距不按年数比例" if zh else "After the Records and the Book of Han. Spacing is not to scale")
    legend(c, 150, [(BLUE, "仍有侯爵"), (RED, "失去侯爵"), (GREEN, "后代获朝廷承认")] if zh else [(BLUE, "Title held"), (RED, "Title lost"), (GREEN, "Descendant recognized")])
    y, sx = top, 182
    for i, ((era, head, note, color), h) in enumerate(zip(rows, hs)):
        if i < 4:
            step = h + (gap if i < 3 else jump)
            c.add(f'<path d="M{sx} {y + 24}V{y + step + 24}" fill="none" stroke="{FRAME if i < 3 else GREEN}" stroke-width="3"{"" if i < 3 else DASH}/>')
        c.paragraph(166, y + 29, era, 126, size=16 if zh else 15, weight=700, fill=color, anchor="end", leading=1.25)
        c.add(f'<circle cx="{sx}" cy="{y + 24}" r="8" fill="{color}" stroke="{PAPER}" stroke-width="2"/>')
        c.box(x_card, y, w_card, h, fill={BLUE: BLUE_BG, RED: RED_BG, GREEN: GREEN_BG}[color], stroke=color)
        n = c.paragraph(x_card + 16, y + 29, head, w_card - 32, size=18, weight=700, leading=1.3)
        c.paragraph(x_card + 16, y + 29 + n * 18 * 1.3 + 2, note, w_card - 32, size=15, fill=MUTED, leading=1.4)
        y += h + gap
        if i == 3:
            c.text(x_card + 16, y - gap + jump / 2 + 6, "从诛灭诸吕算起，已过一百一十八年" if zh else "118 years after the fall of the Lü clan", 16, 700, GREEN)
            y += jump - gap
    c.save("trajectory")
    return height


def lineages(fonts, zh):
    """Two columns with the same ten rungs, colored by the kind of evidence."""
    S, D, L_ = "solid", "doubt", "late"
    if zh:
        left = [("张良", "留侯", S), ("中间各代", "只有《后汉书》一句“六世祖良”", D, 5), ("张皓", "六世，司空，公元50年生", S), ("张纲", "七世，广陵太守", S), ("两代失名", "八世、九世", D, 2), ("张翼", "十世，左车骑将军", S)]
        right = [("张良", "留侯", S), ("八个名字", "元明道书逐代列出，两份名单不同", L_, 5), ("张陵", "即张道陵，道书称八世", S), ("张衡", "九世", S), ("张鲁", "十世，汉中首领", S)]
        heads = ("张翼一支", "犍为武阳", "张鲁一支", "沛国丰县")
        leg = [(BLUE, "正史确认本人"), (GOLD, "有记载，存疑或失名"), (RED, "只见于后世道书")]
    else:
        left = [("Zhang Liang", "Marquis of Liu", S), ("The generations between", "One sentence in the Later Han: ancestor in the sixth generation", D, 5), ("Zhang Hao", "6th, born 50 CE", S), ("Zhang Gang", "7th, Guangling", S), ("Two names lost", "8th and 9th", D, 2), ("Zhang Yi", "10th, general of Shu Han", S)]
        right = [("Zhang Liang", "Marquis of Liu", S), ("Eight names", "Listed in Yuan and Ming Daoist books, and the two lists differ", L_, 5), ("Zhang Ling", "Daoling, 8th in Daoist books", S), ("Zhang Heng", "9th", S), ("Zhang Lu", "10th, ruler of Hanzhong", S)]
        heads = ("Line of Zhang Yi", "Wuyang, Jianwei", "Line of Zhang Lu", "Feng, Pei")
        leg = [(BLUE, "Person in the histories"), (GOLD, "Doubtful or unnamed"), (RED, "Later Daoist books only")]
    style = {S: (BLUE, BLUE_BG, False), D: (GOLD, GOLD_BG, True), L_: (RED, RED_BG, True)}
    top, card, gap, w = 226, 64, 22, 306
    bottom = 0
    tall = 158
    height = top + 4 * card + tall + 84 + 5 * gap + 34
    c = Canvas(fonts, height, "两条十世孙世系的对照" if zh else "Two lines of descent compared",
               "张翼一支中段存疑，张鲁一支张陵以上只见于道书。" if zh else "Zhang Yi's line is doubtful in the middle. Above Zhang Ling, Zhang Lu's line is found only in Daoist books.", zh)
    c.frame("两个十世孙，两种凭据" if zh else "Two tenth generation heirs, two kinds of proof",
            "世数按流传的说法标注，各家算法并不一致" if zh else "Generations follow the popular count. Other counts exist")
    legend(c, 150, leg)
    for x, chain, h1, h2 in ((36, left, heads[0], heads[1]), (378, right, heads[2], heads[3])):
        c.text(x + w / 2, 188, h1, 19, 700, INK, "middle")
        c.text(x + w / 2, 211, h2, 15, 500, MUTED, "middle")
        y = top
        # the shorter right column stretches its Daoist block so both lines end level
        for i, item in enumerate(chain):
            color, bg, dash = style[item[2]]
            h = card
            if len(item) == 4:
                h = tall if item[3] == 5 else 84
                if item[2] == L_:
                    h = tall + 84 + gap
            c.box(x, y, w, h, fill=bg, stroke=color, dash=dash, width=1.6)
            lines = probe_lines(c, item[1], w - 32)
            block = 22 + lines * 21
            ty = y + (h - block) / 2 + 17
            c.text(x + w / 2, ty, item[0], 18, 700, color, "middle")
            c.paragraph(x + w / 2, ty + 23, item[1], w - 32, size=15, leading=1.4, anchor="middle")
            y += h
            if i < len(chain) - 1:
                c.arrow(x + w / 2, y + 2, x + w / 2, y + gap - 2, color if dash else style[chain[i + 1][2]][0], width=2)
                y += gap
        bottom = max(bottom, y)
    assert bottom + 34 == height, (bottom, height)
    c.save("lineages")
    return height


def probe_lines(c, text, width):
    return len(c.wrap(text, 15, 500, width))


def texts(fonts, zh):
    rows = [
        ("三国至南朝", "《三国志》《后汉书》", "没有提到", BLUE),
        ("东晋，今本", "葛洪《神仙传》", "没有提到", BLUE),
        ("南朝刘宋", "《三天内解经》", "玄孙", RED),
        ("唐末五代", "杜光庭《仙传拾遗》", "其孙，或泛指后代", RED),
        ("南宋", "《三洞群仙录》", "六代孙", RED),
        ("元代", "《历世真仙体道通鉴》", "八世孙", RED),
        ("明代", "《汉天师世家》", "九世祖良", RED),
    ] if zh else [
        ("3rd to 5th century", "Three Kingdoms, Later Han", "Not mentioned", BLUE),
        ("Eastern Jin, received text", "Ge Hong, Divine Immortals", "Not mentioned", BLUE),
        ("Liu Song", "Inner Explanations", "Great great grandson", RED),
        ("Late Tang, Five Dynasties", "Du Guangting", "\u201cHis grandson\u201d", RED),
        ("Southern Song", "Assembled Immortals", "6th generation", RED),
        ("Yuan", "Comprehensive Mirror", "8th generation", RED),
        ("Ming", "Hereditary House", "Ancestor, 9th generation", RED),
    ]
    yuan = ["良", "不疑", "高", "通", "无妄", "里仁", "觉", "起", "大顺", "道陵"] if zh else ["Liang", "Buyi", "Gao", "Tong", "Wuwang", "Liren", "Jue", "Qi", "Dashun", "Daoling"]
    ming = yuan[:6] + (["皓", "纲"] if zh else ["Hao", "Gang"]) + yuan[8:]
    note = "史书中的张皓生于公元50年，《汉天师世家》说张道陵生于公元34年。" if zh else "Zhang Hao of the histories was born in 50 CE. The Hereditary House has Zhang Daoling born in 34 CE."
    top, rh = 138, 50
    ly = top + rh * len(rows) + 46
    probe = Canvas(fonts, 0, "", "", zh)
    nh = round(probe.lines_height(note, 16, 700, 608, 1.4) + 28)
    height = ly + 236 + nh + 32
    c = Canvas(fonts, height, "历代文献中的张道陵与张良" if zh else "Zhang Daoling and Zhang Liang in the texts",
               "代数随时代改动，明代名单换入皓、纲二人。" if zh else "The count changes over time, and the Ming list brings in Hao and Gang.", zh)
    c.frame("张道陵是张良的第几代？" if zh else "How far is Zhang Daoling from Zhang Liang?",
            "大致按时代排列，关系照各书的说法" if zh else "Roughly by date, each in the wording of the text")
    for i, (era, book, claim, color) in enumerate(rows):
        y = top + i * rh
        c.box(36, y, 648, rh - 8, fill=BLUE_BG if color == BLUE else RED_BG, stroke=color, rx=9)
        c.text(52, y + 27, era, 15, 500, MUTED)
        c.text(196 if zh else 246, y + 27, book, 16, 700, INK)
        c.text(668, y + 27, claim, 16, 700, color, "end")
    c.text(36, ly, "元明两份名单，第七、第八位换了人" if zh else "Two lists: places seven and eight changed hands", 18, 700, INK)
    cw, cg = 60, 5.3
    for k, (label, names) in enumerate(((("元代《通鉴》" if zh else "Yuan, Comprehensive Mirror"), yuan), (("明代《世家》" if zh else "Ming, Hereditary House"), ming))):
        y = ly + 20 + k * 104
        c.text(36, y + 18, label, 15, 500, MUTED)
        for i, name in enumerate(names):
            x = 36 + i * (cw + cg)
            hot = i in (6, 7)
            c.box(x, y + 28, cw, 50, fill=(RED if k else GOLD_BG) if hot else CARD, stroke=(RED if k else GOLD) if hot else FRAME, rx=8, width=1.6 if hot else 1)
            c.text(x + cw / 2, y + 59, name, 17 if zh else 13.5, 700, (PAPER if k else GOLD) if hot else INK, "middle")
    c.box(36, ly + 228, 648, nh, fill=SAND, stroke=FRAME)
    c.paragraph(56, ly + 228 + 31, note, 608, size=16, weight=700, leading=1.4)
    c.save("texts")
    return height


def main():
    fonts = Fonts(sys.argv[1])
    heights = {}
    for zh in (True, False):
        for draw in (trajectory, lineages, texts):
            heights[f"{draw.__name__}-{'zh' if zh else 'en'}"] = draw(fonts, zh)
    print(json.dumps(heights))


if __name__ == "__main__":
    main()
