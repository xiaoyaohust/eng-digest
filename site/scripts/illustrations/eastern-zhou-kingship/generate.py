"""Render the bilingual figures for the essay on the Zhou kings and the royal title.

Text is outlined into SVG paths so the figures look the same without any
installed CJK font. Usage:

    python generate.py /path/to/fonts

The font directory must hold the 500 and 700 weights of two Fontsource Noto
Sans SC 5.3.1 subsets, chinese-simplified and 45 (see README.md).
Requires fonttools and brotli.
"""
from pathlib import Path
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/eastern-zhou-kingship"

PAPER, FRAME, INK, MUTED = "#fcf7eb", "#d8c9ae", "#26343b", "#5b6a70"
BLUE, BLUE_BG, RED, RED_BG, CARD, SAND = "#28546a", "#e3ecee", "#a34132", "#f3e1d6", "#fffaf0", "#efe6d2"
WIDTH = 720


class Fonts:
    def __init__(self, folder):
        self.faces = {}
        for weight in (500, 700):
            # Subset 45 supplies \u7e7b (Xuge), which the simplified Chinese subset lacks.
            self.faces[weight] = []
            for subset in ("chinese-simplified", "45"):
                font = TTFont(Path(folder) / f"noto-sans-sc-{subset}-{weight}-normal.woff2")
                self.faces[weight].append((font.getGlyphSet(), font.getBestCmap(), font["hmtx"]))

    def glyph(self, weight, char):
        for glyphs, cmap, hmtx in self.faces[weight]:
            if ord(char) in cmap:
                name = cmap[ord(char)]
                return name, glyphs, hmtx[name][0]
        raise SystemExit(f"Missing glyph {char!r} (U+{ord(char):04X}) at weight {weight}")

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
        if self.fonts.width(heading, 28 if self.zh else 26, 700) > 640:
            raise SystemExit(f"Heading too wide: {heading}")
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


GREEN, GREEN_BG, AMBER, AMBER_BG = "#3f6b3a", "#e2ebdc", "#8a6420", "#f4e8cb"


def timeline(fonts, zh):
    stages = [
        (BLUE, BLUE_BG, "尚能号召诸侯出兵" if zh else "Can still call out an army", 2),
        (GREEN, GREEN_BG, "霸主的合法性来源" if zh else "Source of legitimacy for hegemons", 1),
        (AMBER, AMBER_BG, "事后追认者" if zh else "Confirms what is already done", 1),
        (RED, RED_BG, "失权小邦" if zh else "A small state without power", 3),
    ]
    nodes = [
        ("前770年", "平王东迁", "王室离开关中，迁到洛邑，直属的土地和军队大为缩水。") if zh else
        ("770 BCE", "King Ping moves east", "The court leaves the Wei valley for Luoyi, with far less land and fewer troops of its own."),
        ("前707年", "繻葛之战", "桓王率陈、蔡、卫伐郑，战败中箭。郑庄公不许追击，当夜派人慰问。") if zh else
        ("707 BCE", "Battle of Xuge", "King Huan leads Chen, Cai, and Wey against Zheng, loses, and is shot. The duke forbids pursuit and sends to ask after him."),
        ("前632年", "践土与河阳", "五月襄王策命晋文公为侯伯，冬天又被文公召去，史书写作出巡狩猎。") if zh else
        ("632 BCE", "Jiantu and Heyang", "In the fifth month the king appoints Duke Wen of Jin leader of the lords. That winter the duke summons him, and the Annals call it a hunt."),
        ("前403年、前386年", "追认三晋与田齐", "三家早已瓜分晋国，田氏早已掌控齐国，天子册命，补上名分。") if zh else
        ("403 and 386 BCE", "Three Jin and Tian Qi confirmed", "The families already hold Jin and Qi. The king's investiture supplies the name."),
        ("前344年至前323年", "称王浪潮", "魏、齐、秦、韩、燕、中山先后称王，靠列国互认，不经过天子。") if zh else
        ("344 to 323 BCE", "A wave of kings", "Wei, Qi, Qin, Han, Yan, and Zhongshan take the title. Recognition no longer passes through the Zhou king."),
        ("前288年", "东西二帝", "秦称西帝，齐称东帝，想要高出诸王一级，约两个月后取消。") if zh else
        ("288 BCE", "Two emperors", "Qin in the west and Qi in the east claim a rank above kings and drop it after about two months."),
        ("前256年、前249年", "周室覆亡", "西周君献地于秦，赧王去世。七年后东周国也被秦所灭。") if zh else
        ("256 and 249 BCE", "The end of Zhou", "West Zhou surrenders its land to Qin and King Nan dies. Seven years later Qin destroys East Zhou."),
    ]
    probe = Canvas(fonts, 0, "", "", zh)
    card_x, card_w, size, lead = 204, 480, 15.5, 1.45
    heights = [round(64 + probe.lines_height(text, size, 500, card_w - 36, lead)) for _, _, text in nodes]
    gap, top = 12, 140
    height = round(top + sum(heights) + gap * (len(nodes) - 1) + 40)
    c = Canvas(fonts, height, "东周天子权威演变时间轴" if zh else "Timeline of royal authority under the Eastern Zhou",
               "从前770年平王东迁到前249年东周国亡的七个节点和四个阶段。" if zh else "Seven points and four stages from the move east in 770 BCE to the fall of East Zhou in 249 BCE.", zh)
    c.frame("五百年退场：周天子还剩下什么" if zh else "Five centuries of retreat: what the king kept",
            "据《左传》《史记》整理，阶段划分为作者归纳" if zh else "After the Zuozhuan and the Shiji. The stages are the author's own")
    y, i = top, 0
    for color, bg, label, count in stages:
        span = sum(heights[i:i + count]) + gap * (count - 1)
        c.box(36, y, 122, span, fill=bg, stroke=color, width=1.5)
        lines = c.wrap(label, 16, 700, 102)
        ty = y + span / 2 - (len(lines) - 1) * 11 + 6
        for n, line in enumerate(lines):
            c.text(97, ty + n * 22, line, 16, 700, color, "middle")
        c.add(f'<path d="M181 {y}V{y + span + (gap if i + count < len(nodes) else 0)}" stroke="{color}" stroke-width="4"/>')
        for (date, title, text), h in zip(nodes[i:i + count], heights[i:i + count]):
            c.box(card_x, y, card_w, h, fill=CARD, stroke=FRAME)
            c.add(f'<circle cx="181" cy="{y + 27}" r="8" fill="{color}" stroke="{PAPER}" stroke-width="3"/>')
            c.text(card_x + 18, y + 32, title, 18, 700, color)
            if fonts.width(title, 18, 700) + fonts.width(date, 15, 700) > card_w - 56:
                raise SystemExit(f"Title row too wide: {title}")
            c.text(card_x + card_w - 18, y + 32, date, 15, 700, MUTED, "end")
            c.paragraph(card_x + 18, y + 59, text, card_w - 36, size=size, leading=lead)
            y += h + gap
        i += count
    c.save("timeline")
    return height


def node(c, x, y, label, note, color, bg, dash=False, w=70):
    c.box(x - w / 2, y - 24, w, 48, fill=bg, stroke=color, rx=10, dash=dash, width=1.8)
    c.text(x, y - 2, label, 17, 700, color, "middle")
    c.text(x, y + 16, note, 12.5, 500, color, "middle")


def line(c, a, b, color, width=2.5, dash=None):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    c.add(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" fill="none" stroke="{color}" stroke-width="{width}"{extra}/>')


def order(fonts, zh):
    pairs = [
        (("前704年", "楚", "熊通求加尊号被拒，自立为武王。"),
         ("704 BCE", "Chu", "Denied a higher title, Xiong Tong becomes King Wu.")),
        (("前344年", "魏", "逢泽之会，《战国策》说魏惠王“称夏王”，是否正式称王有争议。"),
         ("344 BCE", "Wei", "At Fengze, says the Zhanguo ce, King Hui \"called himself King of Xia.\" Whether this was a formal claim is disputed.")),
        (("前334年", "魏、齐", "徐州相王。楚威王不满，次年在徐州击败齐军。"),
         ("334 BCE", "Wei, Qi", "They make each other kings at Xuzhou. Chu objects and defeats Qi there the next year.")),
        (("前325年", "秦", "秦惠文君称王，次年改元。"),
         ("325 BCE", "Qin", "Lord Huiwen takes the title and restarts his count of years in 324.")),
        (("前323年", "五国", "魏、韩、赵、燕、中山相王。齐国拒认中山，赵武灵王只让国人称他为君。"),
         ("323 BCE", "Five states", "Wei, Han, Zhao, Yan, and Zhongshan. Qi rejects Zhongshan, and King Wuling of Zhao has his people call him lord.")),
    ]
    rows = [pair[0 if zh else 1] for pair in pairs]
    # Both languages share row heights, so one share card crop fits either file.
    size, lead, text_w = 15, 1.4, 408
    probes = [Canvas(fonts, 0, "", "", lang) for lang in (True, False)]
    row_h = [round(max(p.lines_height(row[2], size, 500, text_w, lead) for p, row in zip(probes, pair)) + 22) for pair in pairs]
    p_top, p_h = 140, 470
    list_top = p_top + p_h + 58
    height = round(list_top + sum(row_h) + 8 * (len(rows) - 1) + 38)
    c = Canvas(fonts, height, "从垂直分封到横向相王" if zh else "From enfeoffment to mutual recognition",
               "左为西周分封的理想模型，右为战国中后期天子虚置、列国互相称王的关系。" if zh else "Left, an ideal model of Western Zhou enfeoffment. Right, the Warring States with a nominal Son of Heaven and rulers recognizing one another as kings.", zh)
    c.frame("名号从哪里来：两种政治秩序" if zh else "Where titles came from: two orders",
            "示意图，方位不按比例。左图为理想模型，右图据《史记》《战国策》" if zh else "Schematic, not to scale. Left: ideal model. Right: after the Shiji and Zhanguo ce")
    # Left panel
    c.box(36, p_top, 300, p_h, fill="#f8f1e0", stroke=FRAME)
    c.text(186, p_top + 32, "西周：自上而下分封" if zh else "Western Zhou: from above", 17, 700, BLUE, "middle")
    c.box(106, p_top + 62, 160, 62, fill=BLUE, stroke=BLUE)
    c.text(186, p_top + 89, "周天子" if zh else "Son of Heaven", 18, 700, CARD, "middle")
    c.text(186, p_top + 111, "唯一的王" if zh else "the only king", 14, 500, CARD, "middle")
    lords = [(86, "齐侯" if zh else "Qi"), (186, "晋侯" if zh else "Jin"), (286, "鲁侯" if zh else "Lu")]
    for x, label in lords:
        c.arrow(186 + (x - 186) * 0.45, p_top + 128, x, p_top + 214, BLUE, 2.5)
        c.box(x - 42, p_top + 220, 84, 46, fill=BLUE_BG, stroke=BLUE, width=1.5)
        c.text(x, p_top + 249, label, 17, 700, BLUE, "middle")
        c.arrow(x, p_top + 270, x, p_top + 336, MUTED, 2)
        c.box(x - 42, p_top + 342, 84, 42, fill=SAND, stroke=FRAME)
        c.text(x, p_top + 368, "卿大夫" if zh else "ministers", 15, 500, INK, "middle")
    label = "册命诸侯" if zh else "invests lords"
    w = fonts.width(label, 14, 700) + 14
    c.box(186 - w / 2, p_top + 158, w, 24, fill=PAPER, stroke=FRAME, rx=6)
    c.text(186, p_top + 175, label, 14, 700, BLUE, "middle")
    label = "分赐土地" if zh else "grant land"
    w = fonts.width(label, 14, 700) + 14
    c.box(186 - w / 2, p_top + 290, w, 24, fill=PAPER, stroke=FRAME, rx=6)
    c.text(186, p_top + 307, label, 14, 700, MUTED, "middle")
    c.paragraph(186, p_top + 418, "诸侯以朝见、贡赋和出兵回报天子" if zh else "Lords answer with court visits, tribute, and troops", 264, size=14.5, fill=MUTED, anchor="middle")
    # Right panel
    c.box(348, p_top, 336, p_h, fill="#f8f1e0", stroke=FRAME)
    c.text(516, p_top + 32, "战国：同级之间互认" if zh else "Warring States: among equals", 17, 700, RED, "middle")
    c.box(426, p_top + 50, 180, 50, fill=PAPER, stroke=MUTED, dash=True, width=1.8)
    c.text(516, p_top + 71, "周天子" if zh else "Son of Heaven", 16, 700, MUTED, "middle")
    c.text(516, p_top + 90, "名义共主，不参与授号" if zh else "in name, grants nothing", 13, 500, MUTED, "middle")
    P = {k: (x, p_top + y) for k, (x, y) in {
        "zhao": (402, 162), "yan": (510, 162), "zs": (624, 162), "qin": (402, 268), "wei": (510, 268), "qi": (632, 268),
        "han": (424, 372), "chu": (580, 372)}.items()}
    line(c, P["wei"], P["qi"], GREEN, 5)
    for k in ("yan", "zs", "han"):
        line(c, P["wei"], P[k], GREEN)
    line(c, P["wei"], P["zhao"], MUTED, 2.2, "6 5")
    line(c, P["qi"], P["zs"], RED, 2.8, "3 5")
    (x1, y1), (x2, y2) = P["chu"], P["qi"]
    c.arrow(x1 + 14, y1 - 26, x2 - 12, y2 + 32, RED, 2.8)
    W = 80
    node(c, *P["zhao"], "赵" if zh else "Zhao", "暂只称君" if zh else "only lord", MUTED, PAPER, True, W)
    node(c, *P["yan"], "燕王" if zh else "Yan", "前323年" if zh else "323 BCE", GREEN, GREEN_BG, w=W)
    node(c, *P["zs"], "中山王" if zh else "Zhongshan", "前323年" if zh else "323 BCE", GREEN, GREEN_BG, w=104)
    node(c, *P["qin"], "秦王" if zh else "Qin", "前325年" if zh else "325 BCE", AMBER, AMBER_BG, w=W)
    node(c, *P["wei"], "魏王" if zh else "Wei", "前334年" if zh else "334 BCE", GREEN, GREEN_BG, w=W)
    node(c, *P["qi"], "齐王" if zh else "Qi", "前334年" if zh else "334 BCE", GREEN, GREEN_BG, w=76)
    node(c, *P["han"], "韩王" if zh else "Han", "前325年起" if zh else "from 325", GREEN, GREEN_BG, w=W)
    node(c, *P["chu"], "楚王" if zh else "Chu", "前704年" if zh else "704 BCE", AMBER, AMBER_BG, w=W)
    ly = p_top + 424
    for n, (color, dash, width, text) in enumerate([
            (GREEN, None, 4, "互相承认" if zh else "mutual"),
            (RED, None, 3, "拒认或攻伐" if zh else "rejected or attacked")]):
        x = 366 + n * 122
        line(c, (x, ly - 5), (x + 24, ly - 5), color, width, dash)
        c.text(x + 31, ly, text, 13.5, 500, MUTED)
    c.box(366, ly + 13, 22, 16, fill=AMBER_BG, stroke=AMBER, rx=4, width=1.5)
    c.text(397, ly + 26, "自行称王" if zh else "self made", 13.5, 500, MUTED)
    line(c, (488, ly + 21), (512, ly + 21), MUTED, 2.2, "6 5")
    c.text(519, ly + 26, "参与而不用王号" if zh else "joined, title unused", 13.5, 500, MUTED)
    # Sequence
    c.text(36, list_top - 20, "王号垄断被打破的顺序" if zh else "How the monopoly was broken", 17, 700)
    y = list_top
    for (date, who, text), h in zip(rows, row_h):
        c.box(36, y, 648, h, fill=CARD, stroke=FRAME)
        c.text(54, y + 25.5, date, 15, 700, RED)
        c.text(142, y + 25.5, who, 15, 700, INK)
        c.paragraph(246, y + 25.5, text, text_w, size=size, leading=lead)
        y += h + 8
    c.save("order")
    return height


def titles(fonts, zh):
    can, one, tried = (GREEN, GREEN_BG), (RED, RED_BG), (AMBER, AMBER_BG)
    rows = [
        (BLUE, "诸侯" if zh else "Lord", "公侯伯子男" if zh else "duke, marquis, and so on",
         "一国" if zh else "One state", can, "可以并存" if zh else "Many at once",
         "天子册命，宗法血缘" if zh else "Investiture by the king, kinship", "前632年，晋文公受命为侯伯" if zh else "Duke Wen of Jin, appointed in 632 BCE"),
        (GREEN, "王" if zh else "King", "战国用法" if zh else "Warring States use",
         "一国，不臣于他王" if zh else "One state, subject to no other king", can, "战国时可以并存" if zh else "Many at once in this period",
         "实力，加上彼此承认" if zh else "Power and recognition by peers", "前334年，徐州相王" if zh else "Wei and Qi at Xuzhou, 334 BCE"),
        (AMBER, "帝" if zh else "Di", "东西二帝" if zh else "east and west emperors",
         "高出诸王一级" if zh else "One rank above kings", tried, "试图两帝并立" if zh else "Two tried to share it",
         "两个大国的约定" if zh else "A deal between two powers", "前288年，约两个月即取消" if zh else "Qin and Qi, 288 BCE, about two months"),
        (RED, "天子" if zh else "Son of Heaven", "天下共主" if zh else "common lord",
         "名义上的整个天下" if zh else "In name, the whole world", one, "只能有一个" if zh else "Only one",
         "天命与宗法传承" if zh else "Mandate of Heaven and descent", "周王，至前256年" if zh else "The Zhou kings, until 256 BCE"),
        (INK, "皇帝" if zh else "August Emperor", "秦制" if zh else "Qin creation",
         "以郡县直接统治天下" if zh else "The whole world, ruled through commanderies", one, "只能有一个" if zh else "Only one",
         "武力统一，自定名号" if zh else "Conquest, title chosen by himself", "前221年，秦始皇" if zh else "The First Emperor, 221 BCE"),
    ]
    note = "称王要求别国平等相待，称天子要求别国全部称臣，后一步会把所有对手推到一起。" if zh else \
        "A king asked other states to treat him as an equal. A Son of Heaven asked them all to submit. The first claim could win partners, and the second could unite everyone against him."
    probe = Canvas(fonts, 0, "", "", zh)
    xs, ws, gap = [36, 172, 300, 424, 556], [128, 120, 116, 124, 128], 8
    size, lead = 15 if zh else 14.5, 1.38
    hs = []
    for _, name, sub, reach, _, share, source, case in rows:
        left = probe.lines_height(name, 19, 700, ws[0] - 20, 1.2) + probe.lines_height(sub, 13.5, 500, ws[0] - 20, 1.3)
        hs.append(round(max([left] + [probe.lines_height(t, size, 500, w - 20, lead) for t, w in zip((reach, share, source, case), ws[1:])]) + 32))
    head_top, head_h = 140, 40
    top = head_top + head_h + gap
    note_h = round(probe.lines_height(note, 15.5, 700, 608, 1.45) + 28)
    bottom = top + sum(hs) + gap * (len(rows) - 1)
    height = round(bottom + 16 + note_h + 34)
    c = Canvas(fonts, height, "先秦政治名号与权界对照" if zh else "Early Chinese titles compared",
               "诸侯、王、帝、天子与皇帝在统辖范围、能否并存、合法性来源和案例上的差别。" if zh else "Lord, king, di, Son of Heaven, and August Emperor compared by reach, coexistence, legitimacy, and example.", zh)
    c.frame("为什么敢称王，不敢称天子" if zh else "Why king, and never Son of Heaven",
            "作者据《左传》《史记》归纳，五等爵的整齐次序有后人整理的成分" if zh else "Summary by the author. The neat five ranks of lords owe something to later ordering")
    heads = ("名号", "统辖范围", "能否并存", "合法性来源", "历史案例") if zh else ("Title", "Reach", "How many", "Legitimacy", "Example")
    for x, w, t in zip(xs, ws, heads):
        c.box(x, head_top, w, head_h, fill=SAND, stroke=FRAME, rx=8)
        c.text(x + w / 2, head_top + 26, t, 15.5, 700, INK, "middle")
    y = top
    for (color, name, sub, reach, (sc, sb), share, source, case), h in zip(rows, hs):
        c.box(xs[0], y, ws[0], h, fill=color, stroke=color)
        n = c.paragraph(xs[0] + 12, y + 32, name, ws[0] - 20, size=19, weight=700, fill=CARD, leading=1.2)
        c.paragraph(xs[0] + 12, y + 32 + (n - 1) * 22.8 + 22, sub, ws[0] - 20, size=13.5, fill=CARD, leading=1.3)
        for x, w, t, ink, bg, stroke, weight in (
                (xs[1], ws[1], reach, INK, CARD, FRAME, 500), (xs[2], ws[2], share, sc, sb, sc, 700),
                (xs[3], ws[3], source, INK, CARD, FRAME, 500), (xs[4], ws[4], case, INK, CARD, FRAME, 500)):
            c.box(x, y, w, h, fill=bg, stroke=stroke)
            c.paragraph(x + 11, y + 29, t, w - 20, size=size, weight=weight, fill=ink, leading=lead)
        y += h + gap
    c.box(36, bottom + 16, 648, note_h, fill=BLUE_BG, stroke=BLUE, width=1.5)
    c.paragraph(56, bottom + 16 + 30, note, 608, size=15.5, weight=700, leading=1.45)
    c.save("titles")
    return height


def main():
    fonts = Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (timeline, order, titles):
            print(figure.__name__, "zh" if zh else "en", figure(fonts, zh))


if __name__ == "__main__":
    main()
