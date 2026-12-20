"""Render the bilingual figures for the essay on Qin and Han surnames.

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the Fontsource Noto Sans SC 5.3.1 files
noto-sans-sc-chinese-simplified-500-normal.woff2 and
noto-sans-sc-chinese-simplified-700-normal.woff2 (see README.md).
Requires fonttools and brotli.
"""
from pathlib import Path
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/qin-surnames"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, CARD = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0"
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
    def __init__(self, fonts, height, title, desc):
        self.fonts, self.height, self.title, self.desc = fonts, height, title, desc
        self.defs, self.body = {}, []

    def add(self, markup):
        self.body.append(markup)

    def text(self, x, y, text, size=19, weight=500, fill=INK, anchor="start"):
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

    def wrap(self, text, size, weight, width, zh):
        lines, line = [], ""
        tokens = list(text) if zh else text.split(" ")
        joiner = "" if zh else " "
        for token in tokens:
            trial = token if not line else line + joiner + token
            if self.fonts.width(trial, size, weight) <= width:
                line = trial
            elif zh and token in "，。、：”）》":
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

    def paragraph(self, x, y, text, width, zh, size=18, weight=500, fill=INK, leading=1.45, anchor="start"):
        lines = self.wrap(text, size, weight, width, zh)
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, weight, fill, anchor)
        return len(lines)

    def frame(self, heading, subtitle, zh):
        self.add(f'<rect x="0" y="0" width="{WIDTH}" height="{self.height}" rx="16" fill="{PAPER}" stroke="none"/>')
        self.add(f'<rect x="14" y="14" width="{WIDTH - 28}" height="{self.height - 28}" rx="9" fill="none" stroke="{FRAME}"/>')
        self.text(36, 66, heading, 29 if zh else 27, 700)
        if self.paragraph(36, 98, subtitle, 648, zh, size=16, fill=MUTED) > 1:
            raise SystemExit(f"Subtitle wraps: {subtitle}")
        self.add(f'<path d="M34 118H686" fill="none" stroke="{FRAME}" stroke-width="2" stroke-linecap="round"/>')

    def box(self, x, y, w, h, fill=CARD, stroke=FRAME, rx=12, dash=False):
        extra = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}"{extra}/>')

    def centered(self, x, y, w, h, text, zh, size=18, weight=500, fill=INK):
        lines = self.wrap(text, size, weight, w - 24, zh)
        leading = size * 1.3
        first = y + h / 2 - (len(lines) - 1) * leading / 2 + size * 0.36
        for i, line in enumerate(lines):
            self.text(x + w / 2, first + i * leading, line, size, weight, fill, "middle")

    def save(self, name, lang):
        DESTINATION.mkdir(parents=True, exist_ok=True)
        defs = "\n".join(f'<path id="{k}" d="{d}"/>' for k, d in self.defs.items())
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
            f'viewBox="0 0 {WIDTH} {self.height}" role="img"><title>{self.title}</title><desc>{self.desc}</desc>\n'
            f"<defs>\n{defs}\n</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )
        (DESTINATION / f"{name}-{lang}.svg").write_text(svg)


def lineage(fonts, zh):
    rows_qin = ["恶来", "女防至大骆，四代", "非子：受封于秦，号秦嬴", "历代秦君", "秦王政，即秦始皇"] if zh else [
        "Elai", "Nüfang to Daluo, four generations", "Feizi: granted Qin, called Qin Ying", "Later rulers of Qin", "King Zheng, the First Emperor"]
    rows_zhao = ["季胜", "孟增、衡父", "造父：受封赵城，始为赵氏", "赵衰", "赵国王室"] if zh else [
        "Jisheng", "Mengzeng, Hengfu", "Zaofu: granted Zhaocheng, origin of the Zhao name", "Zhao Cui", "Royal house of Zhao"]
    c = Canvas(fonts, 728 if zh else 756, "秦与赵的嬴姓世系" if zh else "The Ying lineages of Qin and Zhao",
               "秦、赵王族同出蜚廉，同为嬴姓赵氏。" if zh else "The royal houses of Qin and Zhao both descend from Feilian and share the Ying surname and Zhao lineage name.")
    c.frame("秦与赵：同出蜚廉的两支嬴姓" if zh else "Qin and Zhao: two Ying branches from Feilian",
            "据《史记·秦本纪》，部分世代从略" if zh else "After the Annals of Qin in the Shiji. Some generations omitted.", zh)
    c.box(250, 140, 220, 58, fill="#efe6d2")
    c.text(360, 177, "嬴姓 · 蜚廉" if zh else "Feilian, of the Ying surname", 21, 700, anchor="middle")
    cols = [(40, 300, BLUE, BLUE_BG, rows_qin, "秦君一支" if zh else "Qin line"), (380, 300, RED, RED_BG, rows_zhao, "赵氏一支" if zh else "Zhao line")]
    c.add(f'<path d="M360 198V222M190 222H530M190 222V244M530 222V244" fill="none" stroke="{INK}" stroke-width="2" stroke-linecap="round"/>')
    top, step, h = 268, 78, 62
    for x, w, color, bg, rows, label in cols:
        c.text(x + w / 2, 260 - 2, label, 16, 700, color, "middle")
        for i, row in enumerate(rows):
            y = top + i * step
            highlight = i == 2 or i == 4
            c.box(x, y, w, h, fill=bg if highlight else CARD, stroke=color if highlight else FRAME)
            c.centered(x, y, w, h, row, zh, size=18 if zh else 17, weight=700 if highlight else 500)
            if i < len(rows) - 1:
                c.add(f'<path d="M{x + w / 2} {y + h + 2}V{y + step - 2}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>')
    y = top + 2 * step + h / 2
    c.add(f'<path d="M378 {y}H346" fill="none" stroke="{RED}" stroke-width="2.5" stroke-dasharray="5 4"/>')
    c.add(f'<path d="M352 {y - 6}L342 {y}L352 {y + 6}" fill="none" stroke="{RED}" stroke-width="2.5" stroke-linejoin="round"/>')
    c.box(40, 650, 640, 50 if zh else 78, fill="#efe6d2")
    note = "“以造父之宠，皆蒙赵城，姓赵氏。”秦君一支因旁支造父受封而同称赵氏。" if zh else \
        "\"Through Zaofu's favor, all of them took Zhaocheng as their name.\" The Qin line shared the Zhao name its cousin had earned."
    c.paragraph(58, 680, note, 604, zh, size=17)
    c.save("lineage", "zh" if zh else "en")


def documents(fonts, zh):
    rows = [
        ("春秋", "男子称氏，女子称姓", "顾炎武《原姓》对贵族称谓的归纳", None),
        ("战国", "同名族者", "《战国策》甘茂语，说族不说姓", None),
        ("秦始皇时期", "族王氏", "里耶秦简，上造爵的县吏援", RED),
        ("前197年", "族田氏", "张家山汉简，高祖十年案卷中的女子南", RED),
        ("汉武帝时期", "姓赵氏　姓刘氏", "司马迁《史记》追述秦始皇与刘邦", BLUE),
        ("前52年", "姓乐氏", "肩水金关汉简，宣帝时的边塞士吏弘", BLUE),
    ] if zh else [
        ("Spring and Autumn", "Men use the shi, women the xing", "Gu Yanwu on aristocratic usage", None),
        ("Warring States", "\"same name and zu\"", "Zhanguo ce, a speech by Gan Mao", None),
        ("First Emperor", "zu Wang shi", "Liye record of a county clerk named Yuan", RED),
        ("197 BCE", "zu Tian shi", "Zhangjiashan case file on a woman named Nan", RED),
        ("Emperor Wu", "xing Zhao shi, xing Liu shi", "Sima Qian on the First Emperor and Liu Bang", BLUE),
        ("52 BCE", "xing Le shi", "Jianshui Jinguan record of an officer named Hong", BLUE),
    ]
    c = Canvas(fonts, 668, "从族某氏到姓某氏" if zh else "From zu to xing",
               "秦与汉初文书以族某氏记人，西汉中期以后改写姓某氏。" if zh else "Qin and early Han documents record a person's zu. From the middle Western Han they record a xing.")
    c.frame("文书怎样记一个人的家族" if zh else "How documents named a person's family",
            "红色为族某氏，蓝色为姓某氏" if zh else "Red rows use zu, the lineage. Blue rows use xing, the word later read as surname.", zh)
    top, step = 146, 84
    c.add(f'<path d="M178 {top + 20}V{top + 5 * step + 34}" fill="none" stroke="{FRAME}" stroke-width="3" stroke-linecap="round"/>')
    for i, (era, quote, note, color) in enumerate(rows):
        y = top + i * step
        tone = color or MUTED
        bg = RED_BG if color == RED else BLUE_BG if color == BLUE else CARD
        c.paragraph(160, y + 30, era, 130, zh, size=17 if zh else 15, weight=700, fill=tone, anchor="end", leading=1.2)
        c.add(f'<circle cx="178" cy="{y + 25}" r="7" fill="{tone}" stroke="{PAPER}" stroke-width="2"/>')
        c.box(200, y, 486, 68, fill=bg, stroke=color or FRAME)
        c.text(218, y + 29, quote, 20, 700, color or INK)
        c.text(218, y + 55, note, 16, 500, MUTED)
    c.save("documents", "zh" if zh else "en")


def contemporaries(fonts, zh):
    people = ["秦始皇", "项羽", "刘邦"] if zh else ["First Emperor", "Xiang Yu", "Liu Bang"]
    labels = ["生年", "出身", "《史记》写法", "可查的古姓"] if zh else ["Born", "Background", "In the Shiji", "Ancient xing"]
    cells = [
        ["前259年", "约前232年", "前256年或前247年"],
        ["秦国王室", "楚国世代将门", "沛县丰邑平民"],
        ["名为政，姓赵氏", "封于项，故姓项氏", "姓刘氏，字季"],
        ["嬴，见《秦本纪》", "《史记》未载", "《史记》未载，《汉书》赞追溯至刘累"],
    ] if zh else [
        ["259 BCE", "about 232 BCE", "256 or 247 BCE"],
        ["Qin royal house", "Chu family of generals", "Commoner from Feng in Pei"],
        ["\"named Zheng, xing Zhao shi\"", "\"enfeoffed at Xiang, hence xing Xiang shi\"", "\"xing Liu shi, styled Ji\""],
        ["Ying, with a full lineage in the Annals of Qin", "Not recorded", "Not in the Shiji. Ban Gu later traced it to Liu Lei"],
    ]
    x0, colw, gap = 150, 172, 7
    size = 17 if zh else 15
    probe = Canvas(fonts, 0, "", "")
    heights = [max(len(probe.wrap(t, size, 500, colw - 24, zh)) for t in row) * size * 1.4 + 26 for row in cells]
    c = Canvas(fonts, round(196 + sum(heights) + 8 * len(heights) + 22), "秦始皇、项羽与刘邦的称谓" if zh else "Names of the First Emperor, Xiang Yu, and Liu Bang",
               "三位同代人的出身、史记写法与可查古姓。" if zh else "Background, wording in the Shiji, and recorded ancient surname for three contemporaries.")
    c.frame("同一代人，三种家谱" if zh else "Three contemporaries, three genealogies",
            "生年据《史记》本纪与三家注推算，刘邦生年有两说" if zh else "Birth years follow the Shiji and its commentaries. Liu Bang's is disputed.", zh)
    colors = [BLUE, RED, INK]
    for j, person in enumerate(people):
        x = x0 + j * (colw + gap)
        c.box(x, 138, colw, 46, fill=colors[j], stroke=colors[j])
        c.text(x + colw / 2, 168, person, 20, 700, PAPER, "middle")
    y = 196
    for i, label in enumerate(labels):
        h = heights[i]
        c.paragraph(36, y + 30, label, 104, zh, size=17, weight=700, fill=MUTED, leading=1.25)
        for j in range(3):
            x = x0 + j * (colw + gap)
            c.box(x, y, colw, h, fill=CARD if i < 3 else (BLUE_BG if j == 0 else RED_BG))
            c.paragraph(x + 12, y + 28, cells[i][j], colw - 24, zh, size=size, leading=1.4)
        y += h + 8
    c.save("contemporaries", "zh" if zh else "en")


def main():
    fonts = Fonts(sys.argv[1] if len(sys.argv) > 1 else "/tmp/qin-fonts")
    for zh in (True, False):
        lineage(fonts, zh)
        documents(fonts, zh)
        contemporaries(fonts, zh)


if __name__ == "__main__":
    main()
