"""Render the bilingual figures for the essay on Fu Jian and Murong Chong.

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
DESTINATION = SITE / "public/images/personal/fu-jian-murong-chong"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, CARD, SAND = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0", "#efe6d2"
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


def timeline(fonts, zh):
    rows = [
        ("370年", "前燕亡，十二岁的慕容冲与姐姐清河公主入宫", "慕容暐与燕国王公百官、鲜卑四万余户迁往长安", RED),
        ("375年前", "王猛切谏，苻坚让慕容冲出宫", "具体年份史书未载", BLUE),
        ("375年", "王猛临终：鲜卑、西羌终为人患", "苻坚没有采纳", BLUE),
        ("380年", "氐人十五万户分散到各地方镇", "赵整歌：远徙种人留鲜卑", BLUE),
        ("383年", "淝水之战，前秦大败", "慕容垂交还兵权，随后东去重建燕国", BLUE),
        ("384年", "慕容冲以平阳太守起兵，后为皇太弟，据阿房", "苻坚遣使送锦袍，慕容冲回书拒绝", RED),
        ("385年正月", "慕容冲在阿房称帝，史称西燕", "长安城中饥荒，人相食", RED),
        ("385年夏", "苻坚出奔五将山，慕容冲入据长安大掠", "苻坚在五将山被姚苌部将吴忠俘获", RED),
        ("385年八月", "苻坚被姚苌缢死于新平佛寺", "《晋书》记其时年四十八", BLUE),
        ("386年春", "慕容冲不肯东归，被部将韩延所杀", "鲜卑部众随后离开长安东去", RED),
    ] if zh else [
        ("370", "Former Yan falls. Murong Chong, twelve, and his sister enter the palace", "Murong Wei, the Yan court, and 40,000 Xianbei households move to Chang'an", RED),
        ("Before 375", "Wang Meng protests and Murong Chong leaves the palace", "The histories give no exact year", BLUE),
        ("375", "The dying Wang Meng warns about the Xianbei and Western Qiang", "Fu Jian does not act on it", BLUE),
        ("380", "150,000 Di households are dispersed to provincial garrisons", "Zhao Zheng sings: you send your kin away and keep the Xianbei", BLUE),
        ("383", "Former Qin is routed at the Fei River", "Murong Chui returns his troops, then leaves to rebuild Yan", BLUE),
        ("384", "Chong rises at Pingyang, becomes Imperial Younger Brother, takes Epang", "Fu Jian sends a brocade robe. Chong refuses in writing", RED),
        ("385, month 1", "Chong declares himself emperor at Epang. Western Yan begins", "Famine inside Chang'an, people eat one another", RED),
        ("385, summer", "Fu Jian flees to Mount Wujiang. Chong takes and plunders Chang'an", "Yao Chang's general Wu Zhong captures Fu Jian", RED),
        ("385, month 8", "Yao Chang has Fu Jian strangled in a temple at Xinping", "The Book of Jin gives his age as forty eight", BLUE),
        ("386, spring", "Chong, unwilling to go east, is killed by his general Han Yan", "The Xianbei then leave Chang'an for the east", RED),
    ]
    probe = Canvas(fonts, 0, "", "", zh)
    x_card, w_card = 196, 488
    heights = []
    for _, head, note, _ in rows:
        h = probe.lines_height(head, 17, 700, w_card - 32, 1.3) + probe.lines_height(note, 15, 500, w_card - 32, 1.35) + 26
        heights.append(round(h))
    gap = 10
    top = 172
    height = round(top + sum(heights) + gap * (len(rows) - 1) + 34)
    c = Canvas(fonts, height, "苻坚与慕容冲：370年至386年" if zh else "Fu Jian and Murong Chong, 370 to 386",
               "从慕容冲入宫到两人先后身死的关键节点。" if zh else "Key events from Murong Chong's entry into the palace to the deaths of both men.", zh)
    c.frame("十六年：从后宫到阿房城下" if zh else "Sixteen years, from the palace to Epang",
            "据《晋书》载记与《资治通鉴》晋纪整理" if zh else "Compiled from the Book of Jin and the Comprehensive Mirror", )
    legend(c, 150, [(BLUE, "苻坚与前秦" if zh else "Fu Jian and Former Qin"), (RED, "慕容冲与鲜卑部众" if zh else "Murong Chong and the Xianbei")])
    y = top
    spine_x = 172
    c.add(f'<path d="M{spine_x} {top + 10}V{height - 44}" fill="none" stroke="{FRAME}" stroke-width="3" stroke-linecap="round"/>')
    for (era, head, note, color), h in zip(rows, heights):
        bg = BLUE_BG if color == BLUE else RED_BG
        c.paragraph(156, y + 26, era, 120, size=16 if zh else 15, weight=700, fill=color, anchor="end", leading=1.2)
        c.add(f'<circle cx="{spine_x}" cy="{y + 21}" r="7" fill="{color}" stroke="{PAPER}" stroke-width="2"/>')
        c.box(x_card, y, w_card, h, fill=bg, stroke=color)
        n = c.paragraph(x_card + 16, y + 26, head, w_card - 32, size=17, weight=700, leading=1.3)
        c.paragraph(x_card + 16, y + 26 + n * 17 * 1.3 + 2, note, w_card - 32, size=15, fill=MUTED, leading=1.35)
        y += h + gap
    c.save("timeline")
    return height


def settlement(fonts, zh):
    outer_note = "氐人十五万户由苻氏宗室分领，散居方镇，如古诸侯" if zh else \
        "150,000 Di households, led by princes of the Fu clan, were spread among the garrisons like fiefs of old"
    lines = ["关东豪杰及杂夷十万户迁入，《通鉴》作十五万户", "乌丸安置在冯翊、北地", "羌人姚苌长期为将，384年关中归附他的羌胡十余万"] if zh else [
        "100,000 households of eastern notables and mixed peoples moved in. The Comprehensive Mirror says 150,000",
        "Wuhuan settled at Pingyi and Beidi",
        "The Qiang leader Yao Chang served as a general. In 384 over 100,000 Qiang and others joined him"]
    quote = "赵整，380年：“远徙种人留鲜卑，一旦缓急语阿谁！”苻坚笑而不纳。" if zh else \
        "Zhao Zheng, 380: \u201cYou send your own kin far away and keep the Xianbei. When trouble comes, to whom will you turn?\u201d"
    probe = Canvas(fonts, 0, "", "", zh)
    mid_top = round(240 + probe.lines_height(outer_note, 15, 500, 600, 1.35))
    y = mid_top + 60
    line_ys = []
    for line in lines:
        line_ys.append(y)
        y += probe.lines_height(line, 15, 500, 528, 1.35) + 6
    in_top = round(y + 8)
    in_h = 112
    mid_bottom = in_top + in_h + 24
    outer_bottom = mid_bottom + 24
    quote_h = round(probe.lines_height(quote, 16, 500, 608, 1.4) + 30)
    height = outer_bottom + 16 + quote_h + 32
    c = Canvas(fonts, height, "前秦的人口安置格局" if zh else "How Former Qin settled its peoples",
               "降众集中在长安和关中，氐人分散到外围方镇。" if zh else "Conquered peoples were concentrated around Chang'an while Di households went to outer garrisons.", zh)
    c.frame("核心与外围：前秦怎样安置各族" if zh else "Center and edge: where Former Qin put its peoples",
            "示意图，不按地理比例。据《晋书》载记与《资治通鉴》" if zh else "Schematic, not to scale. After the Book of Jin and the Comprehensive Mirror")
    # outer ring: the garrisons that received Di households in 380
    c.box(36, 138, 648, outer_bottom - 138, fill=SAND, stroke=BLUE, rx=18, width=1.5)
    c.text(56, 170, "外围方镇　380年" if zh else "Outer garrisons, 380", 18, 700, BLUE)
    chips = ["邺", "洛阳", "蒲阪", "晋阳", "河州"] if zh else ["Ye", "Luoyang", "Puban", "Jinyang", "Hezhou"]
    x = 56
    for chip in chips:
        w = c.fonts.width(chip, 16, 700) + 28
        c.box(x, 184, w, 32, fill=BLUE_BG, stroke=BLUE, rx=16)
        c.text(x + w / 2, 206, chip, 16, 700, BLUE, "middle")
        x += w + 10
    c.paragraph(56, 240, outer_note, 600, size=15, leading=1.35)
    # middle ring: Guanzhong
    c.box(76, mid_top, 568, mid_bottom - mid_top, fill=CARD, stroke=FRAME, rx=16, width=1.5)
    c.text(96, mid_top + 32, "关中" if zh else "Guanzhong", 18, 700, INK)
    for line, ly in zip(lines, line_ys):
        c.paragraph(96, ly, line, 528, size=15, leading=1.35)
    # center: Chang'an
    c.box(206, in_top, 308, in_h, fill=RED_BG, stroke=RED, rx=14, width=2)
    c.text(360, in_top + 36, "长安" if zh else "Chang'an", 20, 700, RED, "middle")
    inner = ["慕容暐与燕国王公百官", "鲜卑四万余户，370年"] if zh else ["Murong Wei and the Yan court", "40,000 Xianbei households, 370"]
    for i, line in enumerate(inner):
        c.text(360, in_top + 68 + i * 24, line, 15, 500, INK, "middle")
    ay = in_top + in_h / 2 + 10
    c.arrow(90, ay, 198, ay, RED)
    c.text(144, ay - 12, "鲜卑内迁" if zh else "Xianbei in", 14, 700, RED, "middle")
    c.arrow(522, ay, 672, ay, BLUE)
    c.text(597, ay - 12, "氐户外迁" if zh else "Di out", 14, 700, BLUE, "middle")
    qy = outer_bottom + 16
    c.box(36, qy, 648, quote_h, fill=CARD, stroke=FRAME)
    c.paragraph(56, qy + 30, quote, 608, size=16, leading=1.4)
    c.save("settlement")
    return height


def layers(fonts, zh):
    bands = [
        ("正史记载" if zh else "Standard histories", INK, CARD, False,
         ["370年入宫，姊弟专宠", "长安童谣：一雌复一雄", "王猛切谏，慕容冲出宫", "384年以平阳太守起兵", "锦袍与皇太弟回书", "苻坚缢死新平，慕容冲被部将所杀"] if zh else
         ["Palace entry in 370, sister and brother favored", "Chang'an song of the hen and cock", "Wang Meng protests, Chong leaves", "Rises in 384 as Grand Administrator of Pingyang", "The robe and the reply", "Fu Jian strangled, Chong killed by his general"]),
        ("史家解释" if zh else "Historians' readings", BLUE, BLUE_BG, False,
         ["权力悬殊的宫廷宠幸", "降众集中京畿，战败后反噬", "《晋书》以谶语解释兴亡", "也有学者更重淝水的战略失误"] if zh else
         ["Palace favor under unequal power", "Conquered peoples near the capital turn after the Fei River", "The Book of Jin explains the fall through prophecy and favorites", "Some scholars stress strategic errors at the Fei River"]),
        ("后世演绎" if zh else "Later fiction", RED, RED_BG, True,
         ["两人两情相悦", "锦袍是旧情信物", "复仇出于情伤"] if zh else
         ["The two were in love", "The robe was a love token", "Revenge came from heartbreak"]),
    ]
    note = "正史没有记录慕容冲谈论宫中岁月的任何言语，两人的内心是空白。" if zh else \
        "The histories record no word from Murong Chong about the palace years. Their inner lives are blank."
    probe = Canvas(fonts, 0, "", "", zh)
    col_x, col_w, gap = 214, 224, 10
    size = 15
    plans = []
    for label, color, bg, dash, items in bands:
        rows = [items[i:i + 2] for i in range(0, len(items), 2)]
        row_h = [round(max(probe.lines_height(t, size, 500, col_w - 24, 1.35) for t in r) + 20) for r in rows]
        plans.append((label, color, bg, dash, rows, row_h, sum(row_h) + gap * (len(rows) - 1) + 40))
    top = 140
    note_h = round(probe.lines_height(note, 16, 700, 608, 1.35) + 28)
    height = round(top + sum(p[6] for p in plans) + 18 * len(plans) + 4 + note_h + 32)
    c = Canvas(fonts, height, "史料、解释与演绎" if zh else "Sources, readings, and fiction",
               "苻坚与慕容冲故事的三层叙述。" if zh else "Three layers in the story of Fu Jian and Murong Chong.", zh)
    c.frame("三层叙述：史料、解释与演绎" if zh else "Three layers: record, reading, retelling",
            "越往下离原始史料越远" if zh else "Each layer down stands further from the sources")
    y = top
    for label, color, bg, dash, rows, row_h, band_h in plans:
        c.box(36, y, 648, band_h, fill=bg, stroke=color, rx=14, dash=dash, width=1.5)
        c.paragraph(56, y + 34, label, 124, size=18 if zh else 17, weight=700, fill=color, leading=1.25)
        ry = y + 20
        for r, h in zip(rows, row_h):
            for j, item in enumerate(r):
                x = col_x + j * (col_w + gap)
                c.box(x, ry, col_w, h, fill=CARD, stroke=color if not dash else RED, rx=10, dash=dash)
                c.paragraph(x + 12, ry + 24, item, col_w - 24, size=size, leading=1.35)
            ry += h + gap
        y += band_h + 18
    c.arrow(196, top + 20, 196, y - 34, MUTED, width=2)
    note_y = y + 4
    c.box(36, note_y, 648, note_h, fill=SAND, stroke=FRAME)
    c.paragraph(56, note_y + 34, note, 608, size=16, weight=700, leading=1.35)
    c.save("layers")
    return height


def main():
    fonts = Fonts(sys.argv[1] if len(sys.argv) > 1 else "/tmp/qin-fonts")
    for zh in (True, False):
        print("timeline", zh, timeline(fonts, zh))
        print("settlement", zh, settlement(fonts, zh))
        print("layers", zh, layers(fonts, zh))


if __name__ == "__main__":
    main()
