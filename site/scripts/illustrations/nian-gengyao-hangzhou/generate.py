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
OUTPUT = SITE / "public/images/personal/nian-gengyao-hangzhou"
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


def ranks(zh):
    if zh:
        title = "雍正朝四种地方军政官职"
        description = "官品、军令与地方政务各有归属"
        columns = ("官职", "官品与兼衔", "奏报与职掌")
        rows = [
            ("杭州将军", ("正一品", "雍正三年驻防将军之制"), ("直奏朝廷", "杭州驻防八旗及旗务")),
            ("总督", ("正二品", "后例兼兵部尚书衔为从一品"), ("奏报朝廷", "督理一省或数省军政与粮饷", "统辖辖区绿营军务")),
            ("提督", ("从一品", "《清史稿》所列常制"), ("军务听总督节制", "统率本辖区绿营", "不管理一省民政与钱粮")),
            ("巡抚", ("从二品", "后例兼兵部侍郎衔为正二品"), ("奏报朝廷，与总督会商", "一省民政、钱粮、刑名", "管本标及部分绿营事务")),
        ]
        notes = ("督抚本阶据雍正八年（1730年）谕旨。", "乾隆朝兼衔成例用于比较，适用于其所处时代。")
    else:
        title = "Four Qing provincial offices"
        description = "Grades, lines of command, and jurisdiction under Yongzheng"
        columns = ("Office", "Grade and titles", "Reports and duties")
        rows = [
            ("Hangzhou general", ("Primary rank one", "Rule in Yongzheng year three"), ("Reports to the court", "Hangzhou Banner troops", "and garrison affairs")),
            ("Governor general", ("Primary rank two", "Later, secondary rank one", "with the war minister title"), ("Reports to the court", "Regional military and civil affairs", "Green Standard and military funds")),
            ("Provincial commander", ("Secondary rank one", "Regular Qing grade"), ("Under the governor general", "Green Standard in the command", "No general civil or fiscal duties")),
            ("Provincial governor", ("Secondary rank two", "Later, primary rank two", "with the vice minister title"), ("Reports to the court", "Provincial revenue, justice, own", "troops and some Green Standard")),
        ]
        notes = ("Civil base grades follow the 1730 edict in Yongzheng year eight.", "Concurrent titles are shown as they later appear in the Qianlong regulations.")
    diagram = Canvas(760, 710, "zh-CN" if zh else "en", title, description)
    diagram.header(title, description)
    diagram.rect(38, 116, 684, 42, BLUE, 7)
    for x, label in zip((53, 237, 466), columns):
        diagram.text(x, 144, label, 17, WHITE)
    for index, (office, grade, duties) in enumerate(rows):
        y = 166 + index * 114
        diagram.rect(38, y, 684, 103, BLUE_WASH if index == 0 else WHITE, 7, LINE)
        diagram.path(f"M224 {y+12}v79 M452 {y+12}v79", LINE)
        diagram.text(53, y + 35, office, 15, BLUE, 164)
        diagram.lines(237, y + 35, grade, 15, 23, INK, 204)
        diagram.lines(466, y + 35, duties, 15, 23, INK, 241)
    diagram.lines(51, 647, notes, 15, 22, MUTED, 658)
    return diagram


def authority(zh):
    if zh:
        title = "一道调令，两套职权"
        description = "年羹尧的三重权力，与驻防将军的两种典型"
        headings = ("年羹尧前后", "驻防将军的两类职掌")
        before = [
            ("川陕总督", ("地方军政、筹饷和举劾",)),
            ("抚远大将军", ("跨省调兵，节制出征各路",)),
            ("年选", ("奉旨举荐文武员缺",)),
        ]
        after = ("杭州将军", ("统杭州驻防八旗，管旗务", "乍浦满洲水师始于1729年"))
        interior = ("内地驻防", ("杭州、江宁、荆州", "驻防八旗自成体系", "当地仍有督抚与绿营"))
        frontier = ("边疆军政", ("盛京、宁古塔、黑龙江", "兼有范围较广的区域军政", "伊犁将军始设于1762年"))
    else:
        title = "One transfer, two kinds of authority"
        description = "Nian's commands and the different roles of garrison generals"
        headings = ("Nian before and after", "Garrison commands")
        before = [
            ("Governor general", ("Regional government, pay, reviews",)),
            ("General in Chief", ("Field command across provinces",)),
            ("Nian selections", ("Imperial leave to nominate officers",)),
        ]
        after = ("Hangzhou general", ("Local Banner troops and affairs", "Zhapu Manchu naval troops from 1729"))
        interior = ("Interior garrisons", ("Hangzhou, Jiangning, Jingzhou", "A separate Banner command", "alongside civil governors and", "the Green Standard"))
        frontier = ("Frontier commands", ("Shengjing, Ningguta, Heilongjiang", "Wider regional military and civil duties", "The Ili general was created in 1762"))
    diagram = Canvas(760, 646, "zh-CN" if zh else "en", title, description)
    diagram.header(title, description)
    for x, heading in zip((38, 390), headings):
        diagram.rect(x, 118, 332, 45, BLUE, 8)
        diagram.text(x + 16, 147, heading, 19, WHITE, 299)
    for index, (office, details) in enumerate(before):
        y = 174 + index * 99
        diagram.rect(38, y, 332, 86, WHITE, 8, LINE)
        diagram.text(55, y + 32, office, 20, BLUE, 297)
        diagram.lines(55, y + 59, details, 16, 22, INK, 297)
    diagram.path("M204 459v31 m-7 -8 7 8 7 -8", RED, 2)
    diagram.rect(38, 502, 332, 107, RED_WASH, 8)
    diagram.text(55, 538, after[0], 20, RED, 297)
    diagram.lines(55, 567, after[1], 16, 22, INK, 297)
    for y, panel, wash, color in [(174, interior, BLUE_WASH, BLUE), (398, frontier, SAND, BLUE)]:
        diagram.rect(390, y, 332, 211, wash, 8)
        diagram.text(409, y + 42, panel[0], 22, color, 294)
        diagram.path(f"M409 {y+62}H703", LINE)
        diagram.lines(409, y + 91, panel[1], 16, 26, INK, 296)
    return diagram


def timeline(zh):
    if zh:
        title = "年羹尧如何逐步失去职权"
        description = "雍正三年农历日期与公历对照"
        entries = [
            (("四月十二", "1725年5月23日"), "西北两印分流", "岳钟琪署总督印务，大将军印送京，年调杭州。"),
            (("五月中旬",), "西安交接", "岳钟琪接替。年羹尧一度留在仪征候旨。"),
            (("六月二十八", "1725年8月6日"), "削太保衔", "先去荣衔，随后另案议降公爵。"),
            (("七月二十、二十五", "1725年8月27日、9月1日"), "两降公爵", "一等公先降二等公，再降三等公。"),
            (("七月二十七、八月", "革将军为1725年9月3日"), "撤杭州将军，再降爵", "改闲散章京，鄂弥达署印，八月世职三降。"),
            (("九月二十二、二十六", "1725年10月27日、31日"), "尽革职衔，押京议审", "奉旨尽革职衔，随后议定拿问。"),
            (("十二月十一", "1726年1月13日"), "议罪与赐自裁", "廷臣列九十二款，雍正下令自裁。"),
        ]
    else:
        title = "The stages of Nian's fall"
        description = "Yongzheng year three in the Qing and Gregorian calendars"
        entries = [
            (("Month 4, day 12", "May 23, 1725"), "The two seals part ways", "Yue takes the governor general's seal. War seal to Beijing."),
            (("Middle of month 5",), "Handover in Xi'an", "Yue takes over. Nian later waits for orders in Yizheng."),
            (("Month 6, day 28", "August 6, 1725"), "Grand Guardian title removed", "The court takes the honor before reducing the dukedom."),
            (("Month 7, days 20 and 25", "August 27 and September 1"), "The dukedom falls twice", "From first class to second class, then to third class."),
            (("Month 7, day 27, then month 8", "Removal on September 3"), "Garrison command lost, title reduced", "Emida takes charge. Nian's hereditary rank falls three times."),
            (("Month 9, days 22 and 26", "October 27 and 31"), "Titles struck away and trial ordered", "All titles are removed. The court orders him to Beijing."),
            (("Month 12, day 11", "January 13, 1726"), "Charges and an order to die", "Ninety two charges. Nian is ordered to take his own life."),
        ]
    diagram = Canvas(760, 770, "zh-CN" if zh else "en", title, description)
    diagram.header(title, description)
    diagram.path("M267 151V708", LINE, 2)
    for index, (date, heading, detail) in enumerate(entries):
        y = 120 + index * 89
        final = index == len(entries) - 1
        color = RED if final else BLUE
        diagram.rect(286, y, 435, 77, RED_WASH if final else WHITE, 8, LINE)
        diagram.dot(267, y + 33, 6, color)
        diagram.lines(39, y + 29, date, 15, 22, MUTED, 220)
        diagram.text(303, y + 30, heading, 19, color, 401)
        diagram.text(303, y + 56, detail, 14, INK, 402)
    return diagram


def social(zh):
    title = "年羹尧调任杭州将军" if zh else "Nian Gengyao in Hangzhou"
    subtitle = "正一品与西北兵权" if zh else "The highest rank and a lost command"
    category = "历史漫谈" if zh else "HISTORY TALKS"
    diagram = Canvas(1200, 630, "zh-CN" if zh else "en", title, subtitle, BLUE)
    diagram.rect(29, 29, 1142, 572, PAPER, 15)
    diagram.rect(49, 49, 1102, 532, PAPER, 9, LINE)
    diagram.rect(89, 91, 150 if zh else 184, 47, BLUE, 4)
    diagram.text(106, 122, category, 22, WHITE)
    diagram.path("M90 177H690 M90 471H690", LINE, 2)
    diagram.lines(89, 274, ("年羹尧调任", "杭州将军") if zh else ("Nian Gengyao", "in Hangzhou"), 78, 97, BLUE, 600)
    diagram.text(91, 531, subtitle, 28 if zh else 27, RED, 607)

    # Three schematic seal faces, linked by the routes of the appointments.
    diagram.path("M944 211v45 M944 256H817V333 M944 256h124V333", LINE, 3)
    seals = [
        (880, 90, RED, ("年羹尧", "调任") if zh else ("Nian", "moves")),
        (752, 332, BLUE, ("大将军", "印归京") if zh else ("War seal", "to Beijing")),
        (1004, 332, BLUE, ("杭州", "旗营") if zh else ("Hangzhou", "Banners")),
    ]
    for x, y, color, words in seals:
        diagram.rect(x, y, 128, 128, color, 9)
        diagram.rect(x + 9, y + 9, 110, 110, color, 4, WHITE)
        diagram.lines(x + 16, y + 58, words, 23 if zh else 18, 29, WHITE, 100)
    diagram.text(787, 529, "雍正三年  1725年" if zh else "YONGZHENG YEAR THREE   1725", 19, MUTED, 340)
    return diagram


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for language in ("en", "zh"):
        zh = language == "zh"
        for name, draw in [("ranks", ranks), ("authority", authority), ("timeline", timeline)]:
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
