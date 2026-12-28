"""Render both editions of the figures and share cards.

From site/, run this script with Python and fonttools installed after npm ci.
The vendored Noto Sans SC font is outlined before PNG or SVG export.
"""

from functools import lru_cache
from html import escape
from pathlib import Path
from subprocess import run

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

SITE = Path(__file__).resolve().parents[3]
OUTPUT = SITE / "public/images/personal/dou-jiande-li-shimin"
FONT = TTFont(SITE / "scripts/fonts/NotoSansSC-Regular.ttf")
GLYPHS = FONT.getGlyphSet()
CMAP = FONT.getBestCmap()
UNITS = FONT["head"].unitsPerEm

PAPER = "#f9f4e8"
WHITE = "#fffaf1"
SAND = "#eee5d3"
LINE = "#d6c9b0"
INK = "#23343e"
MUTED = "#4c626c"
BLUE = "#244c63"
BLUE_WASH = "#e2ebea"
RED = "#9c3e2f"
RED_WASH = "#f1e1d7"


@lru_cache
def glyph(char):
    name = CMAP[ord(char)]
    pen = SVGPathPen(GLYPHS)
    GLYPHS[name].draw(pen)
    return pen.getCommands(), FONT["hmtx"][name][0]


class Canvas:
    def __init__(self, width, height, lang, title, description, background=PAPER):
        self.width = width
        self.height = height
        self.lang = lang
        self.title = title
        self.description = description
        self.definitions = {}
        self.parts = []
        self.rect(0, 0, width, height, background)

    def rect(self, x, y, width, height, color, radius=0, stroke="none"):
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
            f'rx="{radius}" fill="{color}" stroke="{stroke}"/>'
        )

    def path(self, commands, color, width=1, fill="none"):
        self.parts.append(
            f'<path d="{commands}" stroke="{color}" stroke-width="{width}" fill="{fill}"/>'
        )

    def dot(self, x, y, radius, color):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>')

    def text(self, x, y, label, size, color=INK, limit=None):
        scale = size / UNITS
        advance = 0
        symbols = []
        for char in label:
            outline, step = glyph(char)
            if outline:
                key = f"g{ord(char):x}"
                self.definitions[key] = outline
                symbols.append(f'<use href="#{key}" x="{advance}"/>')
            advance += step
        available = self.width - x if limit is None else limit
        if advance * scale > available:
            raise ValueError(f"{label!r} needs {advance * scale:.0f}px, has {available}px")
        self.parts.append(
            f'<g aria-label="{escape(label, quote=True)}" fill="{color}" transform="translate({x} {y}) scale({scale:.5f} {-scale:.5f})">'
            f'{"".join(symbols)}</g>'
        )

    def lines(self, x, y, lines, size, leading, color=INK, limit=None):
        for index, label in enumerate(lines):
            self.text(x, y + index * leading, label, size, color, limit)

    def header(self, title, description):
        self.rect(20, 20, self.width - 40, self.height - 40, PAPER, 13, LINE)
        self.rect(38, 39, 6, 53, RED, 3)
        self.text(58, 63, title, 31, BLUE, 661)
        self.text(59, 93, description, 17, MUTED, 660)

    def xml(self):
        definitions = "".join(f'<path id="{key}" d="{shape}"/>' for key, shape in self.definitions.items())
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" role="img" xml:lang="{self.lang}" '
            f'aria-labelledby="title description">\n'
            f'<title id="title">{escape(self.title)}</title>\n'
            f'<desc id="description">{escape(self.description)}</desc>\n'
            f'<defs>\n{definitions}\n</defs>\n'
            + "\n".join(self.parts)
            + "\n</svg>\n"
        )


def families(zh):
    if zh:
        title = "两个窦家，两条来路"
        description = "李世民之母窦氏与夏王窦建德，史书中没有近亲记载"
        heads = ("太穆皇后窦氏", "夏王窦建德")
        rows = [
            ("籍贯", ("扶风平陵窦氏", "长安以西"), ("贝州漳南", "今河北故城一带")),
            ("家世", ("北魏至隋的关陇军事贵族", "先祖曾为北方部落首领"), ("“世为农”", "本人当过里长")),
            ("父母", ("父窦毅，北周神武郡公", "母为宇文泰之女襄阳公主"), ("父名不详", "送葬乡人有千余")),
            ("早年", ("养在舅父周武帝宫中", "经射屏择婿嫁给李渊"), ("耕田，以信义闻名乡里", "611年被选为二百人长")),
            ("转折", ("李渊建唐，追谥皇后", "窦氏族人位居高官"), ("家人遇害后投奔起义军", "618年定国号为夏")),
        ]
        ancestor = "两边都追认汉代安成侯为祖先"
        note = "这位祖先早于两人约八百年，不能由此推出兄妹关系。"
    else:
        title = "Two Dou families, two paths"
        description = "The mother of Li Shimin and the King of Xia, with no close tie on record"
        heads = ("Empress Dou", "Dou Jiande, King of Xia")
        rows = [
            ("Home", ("The Dou of Pingling in Fufeng", "West of Chang'an"), ("Zhangnan in Beizhou", "Near today's Gucheng, Hebei")),
            ("Family", ("Guanlong military nobility", "Ancestors led a northern tribe"), ("Farmers for generations", "Himself a village head")),
            ("Parents", ("Dou Yi, Duke of Shenwu, and", "a daughter of Yuwen Tai"), ("Father's name not recorded", "Over 1,000 at his funeral")),
            ("Youth", ("Raised in her uncle's palace", "Married to Li Yuan"), ("Worked the fields", "Led 200 men in 611")),
            ("Turn", ("Honored by the new Tang court", "Kinsmen in high office"), ("Rebelled after family was killed", "Named his state Xia in 618")),
        ]
        ancestor = "Both claimed the Han Marquis of Ancheng"
        note = "He lived about 800 years earlier. The claim does not make them siblings."
    diagram = Canvas(760, 744, "zh-CN" if zh else "en", title, description)
    diagram.header(title, description)
    columns = [(116, BLUE, BLUE_WASH), (426, RED, RED_WASH)]
    for (x, color, _), heading in zip(columns, heads):
        diagram.rect(x, 116, 296, 46, color, 8)
        diagram.text(x + 18, 146, heading, 20, WHITE, 270)
        diagram.path(f"M{x+16} 162V622", color, 3)
    for index, (label, *cells) in enumerate(rows):
        y = 176 + index * 89
        diagram.text(42, y + 45, label, 17, MUTED, 70)
        for (x, color, wash), lines in zip(columns, cells):
            diagram.rect(x + 34, y, 262, 77, wash, 8)
            diagram.dot(x + 16, y + 38, 7, color)
            diagram.text(x + 48, y + 33, lines[0], 17 if zh else 15, color, 240)
            diagram.text(x + 48, y + 58, lines[1], 15 if zh else 14, INK, 240)
    diagram.rect(38, 634, 684, 74, WHITE, 8, LINE)
    diagram.text(58, 665, ancestor, 18, BLUE, 640)
    diagram.text(58, 692, note, 15, INK, 640)
    return diagram


def motives(zh):
    if zh:
        title = "同是救援洛阳，两套出兵理由"
        description = "小说从一次下跪说起，史书从三方形势说起"
        heads = ("《说唐》中的家族恩怨", "史书中的战略选择")
        chains = [
            [
                ("紫金山献降表", "李元霸逼嫡亲母舅下跪"),
                ("王世充来信求救", "窦建德重提受跪之辱"),
                ("领兵五万到洛阳", "秦王惊问母舅为何来战"),
                ("兵败被擒", "驿馆起火，五王同死"),
            ],
            [
                ("620年，唐军进攻洛阳", "王世充向夏国求救"),
                ("刘彬论三方形势", "郑国一亡，夏国难以独存"),
                ("十余万夏军西进", "受阻虎牢约两个月"),
                ("621年五月，决战被俘", "此前未用凌敬北进之策"),
            ],
        ]
        ends = [
            ("评书《兴唐传》另添一段", "外甥坐帐打舅舅，换得玉玺"),
            ("七月，窦建德在长安被斩", "八天后，旧部在漳南起兵"),
        ]
    else:
        title = "One rescue, two reasons for war"
        description = "The novel starts with a kneeling, the histories with three rival states"
        heads = ("Family grievance in fiction", "Strategy in the histories")
        chains = [
            [
                ("Surrender at Zijin Mountain", "Li Yuanba makes his uncle kneel"),
                ("Wang Shichong asks for help", "Dou recalls the insult"),
                ("50,000 men go to Luoyang", "The prince asks why his uncle fights"),
                ("Defeat and capture", "Five kings die in a fire"),
            ],
            [
                ("620: Tang attacks Luoyang", "Wang Shichong appeals to Xia"),
                ("Liu Bin weighs three states", "If Zheng falls, Xia is next"),
                ("Over 100,000 march west", "Held at Hulao for two months"),
                ("May 621: battle and capture", "Ling Jing's northern plan refused"),
            ],
        ]
        ends = [
            ("Added by oral storytellers", "Nephew beats uncle, gains the seal"),
            ("August 621: Dou is executed", "Liu Heita rises eight days later"),
        ]
    diagram = Canvas(760, 730, "zh-CN" if zh else "en", title, description)
    diagram.header(title, description)
    for x, color, wash, heading, chain, end in zip(
        (38, 390), (RED, BLUE), (RED_WASH, BLUE_WASH), heads, chains, ends
    ):
        diagram.rect(x, 116, 332, 46, color, 8)
        diagram.text(x + 18, 146, heading, 19, WHITE, 300)
        for index, (step, detail) in enumerate(chain):
            y = 176 + index * 104
            diagram.rect(x, y, 332, 80, WHITE, 8, LINE)
            diagram.rect(x, y, 6, 80, color, 3)
            diagram.text(x + 22, y + 34, step, 19 if zh else 18, color, 300)
            diagram.text(x + 22, y + 61, detail, 16 if zh else 15, INK, 300)
            # The last box on the left comes from another work, so no arrow leads there.
            if index < 3 or color == BLUE:
                diagram.path(f"M{x+166} {y+83}v17 m-6 -7 6 7 6 -7", color, 2)
        diagram.rect(x, 592, 332, 96, wash, 8)
        diagram.text(x + 22, 632, end[0], 18 if zh else 17, color, 300)
        diagram.text(x + 22, 662, end[1], 16 if zh else 15, INK, 300)
    return diagram


def lineage(zh):
    if zh:
        title = "舅舅是怎样进入故事的"
        description = "从没有亲属记载，到评书回目里的打舅舅"
        entries = [
            ("945至1084年成书", "两《唐书》与《资治通鉴》", "记两人交战，不记舅甥关系", "无记载"),
            ("明代", "《唐书志传》等三种旧小说", "检索全文，未见舅甥之说", "未见"),
            ("清康熙年间", "《隋唐演义》第五十九回", "窦皇后因同姓，认窦线娘为侄女", "认亲"),
            ("约清雍正年间", "《说唐》旧本第四十二回", "窦建德自称“嫡亲母舅”", "嫡亲"),
            ("1984年出版", "《兴唐传》第一百零八回", "回目写明“李世民坐帐打舅舅”", "入回目"),
        ]
        note = "次序按成书或出版年代排列，不表示后一种必定抄自前一种。"
    else:
        title = "How the uncle entered the story"
        description = "From no recorded tie to a beating in a chapter title"
        entries = [
            ("Written 945 to 1084", "Tang histories, Zizhi Tongjian", "War between them, no family tie", "No record"),
            ("Ming dynasty", "Three earlier works of fiction", "Full text search finds no uncle", "Not found"),
            ("Kangxi reign", "Sui Tang Yanyi, chapter 59", "Empress Dou declares a niece", "Adopted"),
            ("About Yongzheng", "Shuo Tang, chapter 42", "Dou says he is an uncle by birth", "By birth"),
            ("Published 1984", "Xing Tang Zhuan, chapter 108", "The beating enters the title", "In the title"),
        ]
        note = "Listed by date. The order alone does not prove that one text copied another."
    diagram = Canvas(760, 690, "zh-CN" if zh else "en", title, description)
    diagram.header(title, description)
    diagram.path("M214 161V565", LINE, 3)
    for index, (date, work, detail, tie) in enumerate(entries):
        y = 118 + index * 101
        color = (MUTED, MUTED, BLUE, RED, RED)[index]
        diagram.text(42, y + 48, date, 16 if zh else 15, MUTED, 160)
        diagram.dot(214, y + 43, 8, color)
        diagram.rect(238, y, 356, 86, WHITE, 8, LINE)
        diagram.text(256, y + 36, work, 18 if zh else 17, color, 330)
        diagram.text(256, y + 65, detail, 16 if zh else 15, INK, 330)
        diagram.rect(606, y, 116, 86, (SAND, SAND, BLUE_WASH, RED_WASH, RED)[index], 8)
        diagram.text(622, y + 50, tie, 18 if zh else 16, WHITE if index == 4 else color, 96)
    diagram.text(42, 646, note, 15, MUTED, 676)
    return diagram


def social(zh):
    title = "窦建德是李世民的舅舅吗" if zh else "Was Dou Jiande Li Shimin's Uncle?"
    subtitle = "小说里的嫡亲母舅，正史里的两个窦家" if zh else "One uncle in fiction, two families in history"
    category = "历史漫谈" if zh else "HISTORY TALKS"
    diagram = Canvas(1200, 630, "zh-CN" if zh else "en", title, subtitle, BLUE)
    diagram.rect(29, 29, 1142, 572, PAPER, 15)
    diagram.rect(49, 49, 1102, 532, PAPER, 9, LINE)
    diagram.rect(89, 91, 150 if zh else 184, 47, BLUE, 4)
    diagram.text(106, 122, category, 22, WHITE)
    diagram.path("M90 177H720 M90 471H720", LINE, 2)
    if zh:
        diagram.lines(89, 288, ("窦建德是", "李世民的舅舅吗"), 80, 112, BLUE, 640)
    else:
        diagram.lines(89, 258, ("Was Dou Jiande", "Li Shimin's", "Uncle?"), 70, 86, BLUE, 640)
    diagram.text(91, 531, subtitle, 28 if zh else 26, RED, 640)

    # The same surname on two seals, with a gap where a family line would run.
    for x, color, place in ((790, BLUE, "关陇" if zh else "GUANLONG"), (980, RED, "河北" if zh else "HEBEI")):
        diagram.rect(x, 178, 138, 138, color, 9)
        diagram.rect(x + 9, 187, 120, 120, color, 4, WHITE)
        diagram.text(x + 24, 279, "窦", 90, WHITE)
        diagram.path(f"M{x+69} 316V424", color, 4)
        diagram.dot(x + 69, 432, 9, color)
        diagram.text(x + (45 if zh else 15 if x < 900 else 34), 476, place, 24 if zh else 19, color, 170)
    return diagram


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for language in ("en", "zh"):
        zh = language == "zh"
        for name, draw in [("families", families), ("motives", motives), ("lineage", lineage)]:
            (OUTPUT / f"{name}-{language}.svg").write_text(draw(zh).xml(), encoding="utf-8")
        run(
            [
                "node", "--input-type=module", "-e",
                "import sharp from 'sharp';"
                "const chunks = []; for await (const chunk of process.stdin) chunks.push(chunk);"
                "await sharp(Buffer.concat(chunks)).png().toFile(process.argv[1]);",
                str(OUTPUT / f"social-{language}.png"),
            ],
            input=social(zh).xml().encode(),
            cwd=SITE,
            check=True,
        )


if __name__ == "__main__":
    main()
