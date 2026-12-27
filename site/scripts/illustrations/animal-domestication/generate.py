"""Draw the five pairs of outlined figures for Volume I, Chapter 5, Section 3."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("pottery_figures", HERE.parent / "early-pottery/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
base.DESTINATION = HERE.parents[2] / "public/images/personal/animal-domestication"
base.HEIGHTS = {"evidence": 920, "map": 920, "pathway": 960, "timeline": 900, "scope": 840}
BLUE, RED, GREEN, OCHRE = base.BLUE, base.RED, base.GREEN, base.OCHRE
COLORS = [BLUE, RED, GREEN, OCHRE]
BACKS = [base.BLUE_BG, base.RED_BG, base.GREEN_BG, base.OCHRE_BG]
PAPER, INK, MUTED, FRAME = base.PAPER, base.INK, base.MUTED, base.FRAME


def canvas(fonts, name, zh, heading, subtitle):
    title, desc = (heading[0], subtitle[0]) if zh else (heading[1], subtitle[1])
    c = base.Canvas(fonts, name, title, desc)
    c.frame(title, desc, zh)
    return c


def circle(c, x, y, r, fill, stroke="none", width=1):
    c.add(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>')


def stroke(c, d, color, width=2, fill="none", extra=""):
    c.add(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{width}" '
          f'stroke-linecap="round" stroke-linejoin="round" {extra}/>')


def line(c, x1, y1, x2, y2, color=FRAME, width=2, dashed=False):
    extra = 'stroke-dasharray="6 6"' if dashed else ""
    stroke(c, f"M{x1} {y1}L{x2} {y2}", color, width, extra=extra)


def pig(c, x, y, scale, color, wild=False):
    """Original side profile, with a higher shoulder and longer snout for boar."""
    c.add(f'<g transform="translate({x} {y}) scale({scale})">')
    back = ("C32 -30 73 -32 94 -48L101 -57L107 -49L118 -56L123 -46L135 -47L141 -36"
            if wild else "C29 -41 106 -44 143 -20")
    face = ("L155 -38L158 -22L193 -7L197 7L178 16L158 14L146 25"
            if wild else "L143 -36L157 -36L167 -13L181 -10L182 5L166 13L142 14")
    stroke(c, f"M8 -9{back}{face}L134 31L137 54H119L115 31"
              "C97 35 74 35 52 31L45 55H28L32 22C14 19 5 8 8 -9Z", color, 3, color)
    stroke(c, "M10 -9C-12 -25 -15 -10 0 -10", color, 3)
    circle(c, 155 if wild else 158, -11, 2.8, PAPER)
    if wild:
        stroke(c, "M177 13Q183 11 181 4", PAPER, 2.4)
    c.add("</g>")


def dog(c, x, y, scale, color):
    c.add(f'<g transform="translate({x} {y}) scale({scale})">')
    stroke(c, "M23 -15Q10 -34 0 -37Q10 -8 22 0L25 29H42L45 7Q70 15 104 4"
              "L105 29H121L121 3L135 -16L159 -18L164 -27L141 -34L134 -52"
              "L126 -45L122 -56L113 -36L103 -19Q66 -19 36 -22Z", color, 3, color)
    circle(c, 138, -30, 2.5, PAPER)
    c.add("</g>")


def evidence(fonts, zh):
    c = canvas(fonts, "evidence", zh,
               ("分辨野猪与家猪的四把尺子", "Four ways to read a pig bone"),
               ("各组数值来自不同遗址或样本", "Measurements come from different sites or samples"))
    labels = (["形态：下颌第三臼齿", "年龄：死亡时不足两岁", "食性：骨胶原碳同位素", "古 DNA 与埋藏背景"] if zh else
              ["Shape · lower third molar", "Age · death before two", "Diet · carbon in bone collagen", "Ancient DNA and burial context"])
    for i, (label, color, tint) in enumerate(zip(labels, COLORS, BACKS)):
        y = 132 + 193 * i
        c.box(34, y, 652, 176, base.CARD)
        c.box(48, y + 12, 43, 35, tint, tint, 5)
        c.text(70, y + 36, str(i + 1), 21, 700, color, "middle")
        c.text(106, y + 36, label, 24, 700, color, max_width=550)
    rows = [
        (["早期野猪", "磁山", "东龙山"] if zh else ["Early wild boar", "Cishan", "Donglongshan"],
         [45, 41.4, 33], ["约 45 mm", "41.4 mm", "约 33 mm"] if zh else ["~45 mm", "41.4 mm", "~33 mm"], 50),
        (["现代野猪", "贾湖", "西坡"] if zh else ["Modern wild boar", "Jiahu", "Xipo"],
         [52, 84, 94], ["52%", "84%", "94%"], 100),
    ]
    for i, (sites, values, printed, maximum) in enumerate(rows):
        for j, (site, value, label) in enumerate(zip(sites, values, printed)):
            y = 207 + 193 * i + j * 35
            c.text(57, y, site, 20, 500, max_width=205)
            c.box(272, y - 16, 285, 16, BACKS[i], BACKS[i], 4)
            c.box(272, y - 16, 285 * value / maximum, 16, COLORS[i], COLORS[i], 4)
            c.text(664, y, label, 20, 700, COLORS[i], "end", max_width=101)
    c.text(58, 588, "碳值（千分比）" if zh else "Carbon (per mil)", 20, 700)
    line(c, 248, 603, 650, 603, GREEN, 3)
    for tick in range(-22, -5, 4):
        x = 248 + (tick + 22) * 25
        line(c, x, 596, x, 610, GREEN, 2)
        c.text(x, 635, str(tick), 19, 500, MUTED, "middle")
    for value, site in [(-13.2, "瓦窑沟" if zh else "Wayaogou"), (-7.8, "西坡" if zh else "Xipo")]:
        x = 248 + (value + 22) * 25
        circle(c, x, 603, 8, GREEN, PAPER, 2)
        c.text(x, 581, site, 19, 700, GREEN, "middle", max_width=130)
    c.text(58, 663, "碳值向右升高，结合当地野生动物对照推断食性" if zh else
           "Read higher carbon values against local wild animals", 20, 500, max_width=620)
    c.paragraph(58, 794, "母系看延续；核基因组还可看杂交和引种。\n整骨与随葬显示人的处置。野兽也能入墓。" if zh else
                "Mitochondria trace mothers. Nuclear DNA can reveal mixing or imported stock.\nBurials show how people treated the animal after death.",
                599, zh, size=20, leading=1.48, max_lines=3)
    c.save("zh" if zh else "en")


# Modern coastline and river lines are the repo's public-domain Natural Earth
# geometry. Paired sites around Yuyao share a pin at this scale.
SITES = [
    (115.6, 39.1, -26, -16, "dog?", "南庄头", "Nanzhuangtou"),
    (120.2, 42.3, 17, -19, "pig?", "兴隆洼", "Xinglongwa"),
    (114.1, 36.6, 34, 4, "pig?", "磁山", "Cishan"),
    (113.6, 33.6, 26, 24, "both", "贾湖", "Jiahu"),
    (105.9, 35.0, 18, -16, "both", "大地湾", "Dadiwan"),
    (112.0, 35.1, -25, -21, "pig", "关家", "Guanjia"),
    (110.9, 34.6, -25, 25, "pig", "西坡", "Xipo"),
    (120.2, 30.1, -32, -17, "both", "跨湖桥", "Kuahuqiao"),
    (121.4, 30.0, 20, 18, "both", "井头山及田螺山", "Jingtoushan and Tianluoshan"),
]


def site_pin(c, x, y, kind):
    if kind == "both":
        circle(c, x, y, 10, BLUE, PAPER, 2)
        stroke(c, f"M{x} {y-9}A9 9 0 0 1 {x} {y+9}Z", RED, 0, RED)
        return
    color = BLUE if kind.startswith("dog") else RED
    circle(c, x, y, 9, PAPER if kind.endswith("?") else color, color, 2)


def site_map(fonts, zh):
    c = canvas(fonts, "map", zh, ("犬与猪的早期考古遗址", "Early dog and pig sites"),
               ("现代海岸线与河流作方位参照", "Modern coast and rivers for orientation"))
    def project(lon, lat):
        return 34 + (lon - 104) * 27.15, 134 + (44 - lat) * 33

    def geo_path(points, close=False):
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in
                             (project(lon, lat) for lon, lat in points)) + ("Z" if close else "")

    data = json.loads(base.GEOGRAPHY.read_text())
    c.box(34, 134, 652, 551, base.SEA, BLUE, 8)
    c.add('<clipPath id="coast"><rect x="35" y="135" width="650" height="549" rx="7"/></clipPath>')
    c.add('<g clip-path="url(#coast)">')
    for feature in data["land"]:
        stroke(c, geo_path(feature, True), "#a39578", 1.7, base.LAND)
    for river in data["rivers"]:
        if river["name"] in ("Yellow", "Yangtze"):
            for river_line in river["lines"]:
                stroke(c, geo_path(river_line), "#6799a9", 2.5)
    c.text(235, 260, "黄河" if zh else "Yellow River", 20, 700, BLUE)
    c.text(211, 637, "长江" if zh else "Yangtze River", 20, 700, BLUE)
    c.text(598, 203, "北" if zh else "N", 20, 700, INK, "middle")
    c.arrow(598, 252, 598, 212, INK)
    for index, (lon, lat, dx, dy, kind, _, _) in enumerate(SITES, 1):
        x, y = project(lon, lat)
        line(c, x, y, x + dx, y + dy, MUTED, 1.6)
        site_pin(c, x, y, kind)
        circle(c, x + dx, y + dy, 13, PAPER, MUTED, 1.6)
        c.text(x + dx, y + dy + 6, str(index), 17, 700, INK, "middle")
    c.add("</g>")
    legend = [("dog", "犬" if zh else "Dogs"), ("pig", "猪" if zh else "Pigs"),
              ("both", "两者" if zh else "Both"), ("pig?", "家养判定有争议" if zh else "Status disputed")]
    for (kind, label), x in zip(legend, [49, 168, 289, 433]):
        site_pin(c, x, 716, kind)
        c.text(x + 17, 723, label, 20, 700, max_width=218)
    for index, (_, _, _, _, _, cn, en) in enumerate(SITES, 1):
        row, col = divmod(index - 1, 3)
        x, y = 48 + 210 * col, 783 + 38 * row
        c.text(x, y, str(index), 19, 700, RED)
        label = cn if zh else en
        if index == 9 and not zh:
            label = "Jingtoushan and\nTianluoshan"
        c.paragraph(x + 23, y, label, 193, zh, size=20, max_lines=2, leading=1.25)
    c.save("zh" if zh else "en")


def pathway(fonts, zh):
    c = canvas(fonts, "pathway", zh, ("野猪怎样留在村边", "How boar came to stay"),
               ("箭头表示可能顺序", "The arrows show one possible sequence"))
    labels = ([
        ("猎取野猪", "林中拱食的野猪被猎回，成年个体可以占多数。", "参照：井头山的年龄结构"),
        ("在村边捡食", "猪循着气味找到熟食和村庄废物。", "牙垢里见糊化淀粉和虫卵"),
        ("放养，间歇投喂", "留幼猪，缺食时给谷糠，仍可在外觅食。", "关家：体形偏大，部分吃过小米"),
        ("繁育与选择性宰杀", "能留部分猪繁育，另一些早宰。", "西坡：年龄集中，碳值偏高"),
    ] if zh else [
        ("Hunting wild boar", "Boar root in the woods. Hunters may bring home mainly adults.", "Compare the ages from Jingtoushan"),
        ("Scavenging at the edge", "Pigs find cooked foods and settlement waste.", "Cooked starch and eggs in calculus"),
        ("Roaming and feeding", "People keep young pigs and may offer bran when forage is scarce.", "Guanjia: large teeth, some millet"),
        ("Breeding and culling", "Some are kept to breed. Others are killed young.", "Xipo: young pigs, high carbon values"),
    ])
    for i, (label, detail, clue) in enumerate(labels):
        y = 131 + 196 * i
        color = COLORS[i]
        c.box(34, y, 652, 170, base.CARD)
        c.box(48, y + 15, 214, 140, BACKS[i], BACKS[i])
        floor = y + 131
        line(c, 63, floor, 248, floor, color, 2)
        if i == 0:
            for x in (76, 112, 145):
                stroke(c, f"M{x} {floor}v-81m-14 32 14 -28 14 28m-20 19 6 -12m14 0 7 12", color, 2)
        elif i == 1:
            stroke(c, f"M174 {floor}v-64l32 -29 33 29v64m-37 0v-31h14v31", color, 2.6)
            for x, dy in [(156, 8), (179, 4), (218, 9)]:
                circle(c, x, floor - dy, 3.5, OCHRE)
        elif i == 2:
            stroke(c, f"M165 {floor-21}h68l-12 18h-44Z", color, 2.6, PAPER)
            for x in (184, 194, 204, 214):
                circle(c, x, floor - 26, 3, OCHRE)
        else:
            for x in (75, 115, 155, 195, 235):
                line(c, x, floor, x, floor - 78, color, 2.4)
            for dy in (71, 46):
                line(c, 73, floor - dy, 238, floor - dy, color, 2.4)
        pig(c, 75 if i != 2 else 59, floor - 33, .61, color, i < 2)
        if i == 3:
            pig(c, 177, floor - 18, .3, color)
        c.text(281, y + 43, label, 24, 700, color, max_width=377)
        c.paragraph(281, y + 80, detail, 368, zh, size=22, max_lines=2, leading=1.3)
        c.paragraph(281, y + 142, clue, 368, zh, size=19, fill=MUTED, max_lines=1)
        if i < len(labels) - 1:
            c.arrow(151, y + 174, 151, y + 192, color)
    c.save("zh" if zh else "en")


def timeline(fonts, zh):
    c = canvas(fonts, "timeline", zh, ("狗、猪与后来者", "Dogs, pigs and later arrivals"),
               ("年代单位为距今校正年（cal BP）", "Dates in calibrated years before present (cal BP)"))
    primary = ([
        ("10,220 至 9,480", "南庄头：疑似家犬", True),
        ("约 9,000", "贾湖：早期猪管理与家犬", False),
        ("约 8,000", "跨湖桥、井头山：熟食进了猪嘴", False),
        ("约 6,650 至 6,350", "石虎山：羊属骨，家养有争议", True),
        ("约 5,600 至 5,300", "泉护村：共栖的豹猫", False),
    ] if zh else [
        ("10,220 to 9,480", "Nanzhuangtou: possible dog", True),
        ("About 9,000", "Jiahu: dogs and early pig management", False),
        ("About 8,000", "Kuahuqiao and Jingtoushan: pigs ate cooked food", False),
        ("6,650 to 6,350", "Shihushan: sheep genus, status disputed", True),
        ("5,600 to 5,300", "Quanhucun: commensal leopard cats", False),
    ])
    later = ([
        ("4,500 至 4,000", "黄河中下游：黄牛与羊逐步出现"),
        ("约 3,200", "中原晚商：家马与车马坑"),
        ("3,200 至 3,000", "中国中部：可确认的家鸡"),
    ] if zh else [
        ("4,500 to 4,000", "Middle and lower Yellow River: cattle and caprines"),
        ("About 3,200", "Late Shang Central Plains: horse and chariot pits"),
        ("3,200 to 3,000", "Central China: confirmed domestic chickens"),
    ])
    c.box(34, 132, 652, 421, base.CARD)
    line(c, 62, 172, 62, 468, BLUE, 2)
    for i, (age, label, disputed) in enumerate(primary):
        y = 185 + 65 * i
        if disputed:
            c.box(52, y - 17, 20, 20, PAPER, RED, 5, dash=True)
        else:
            circle(c, 62, y - 7, 8, BLUE)
        c.text(91, y, age, 21, 700, BLUE, max_width=198)
        c.paragraph(302, y, label, 363, zh, size=20, max_lines=2, leading=1.2)
    c.text(57, 529, "同一时期仍有野生雉、原牛和圣水牛" if zh else
           "Pheasants, aurochs and native buffalo remained wild.", 20, 500, MUTED, max_width=620)
    c.box(34, 571, 652, 53, base.RED_BG, base.RED_BG, 4)
    c.text(56, 605, "第一卷下限：距今约 5,450 年" if zh else
           "End of Volume I · about 5,450 years ago", 24, 700, RED, max_width=619)
    c.box(34, 643, 652, 214, base.CARD)
    line(c, 62, 672, 62, 812, GREEN, 2)
    for i, (age, label) in enumerate(later):
        y = 685 + 64 * i
        circle(c, 62, y - 7, 8, GREEN)
        c.text(91, y, age, 21, 700, GREEN, max_width=198)
        c.paragraph(302, y, label, 363, zh, size=20, max_lines=2, leading=1.2)
    c.save("zh" if zh else "en")


def scope(fonts, zh):
    c = canvas(fonts, "scope", zh, ("两种早期家畜组合", "Two early sets of domestic animals"),
               ("定居、粮食与不同的饲养条件", "Settlements, food and different ways of keeping animals"))
    c.box(34, 132, 652, 203, base.RED_BG, base.RED_BG)
    c.box(34, 355, 652, 203, base.GREEN_BG, base.GREEN_BG)
    dog(c, 63, 211, .83, RED)
    pig(c, 111, 278, .65, RED)
    c.add('<g transform="translate(119 486)">')
    stroke(c, "M-65 -23Q-55 -57 -2 -50Q27 -46 39 -34L58 -44L72 -38L74 -23"
              "L60 -12L42 -10L39 24H28L24 -7H-35L-41 25H-51L-49 -8Q-68 -8 -65 -23Z",
           GREEN, 2.5, GREEN)
    stroke(c, "M57 -42Q40 -54 49 -66M70 -40Q83 -49 79 -60M-65 -23Q-80 -11 -78 10", GREEN, 3)
    circle(c, 66, -29, 2.8, PAPER)
    c.add("</g>")
    pig(c, 177, 512, .39, GREEN)
    lines = ([
        ("中国早期村庄", "狗与猪", "残羹和谷糠留在村边。猪从中取得食物，狗也能跟随人出猎。"),
        ("西亚早期村庄", "绵羊、山羊、黄牛与猪", "草场能提供反刍动物的口粮。人可赶群放牧，也可利用奶。")
    ] if zh else [
        ("Early villages in China", "Dogs and pigs", "Scraps and bran stay in the village. Pigs feed there. Dogs can also travel and hunt with people."),
        ("Early Southwest Asian villages", "Sheep, goats, cattle and pigs", "Ruminants can graze. People can drive herds to pasture and use their milk.")
    ])
    for i, (heading, animals, detail) in enumerate(lines):
        y, color = 188 + 223 * i, (RED, GREEN)[i]
        c.text(266, y, heading, 26, 700, color, max_width=397)
        c.text(266, y + 42, animals, 22, 700, INK, max_width=397)
        c.paragraph(266, y + 81, detail, 390, zh, size=21, max_lines=3, leading=1.25)
    c.text(41, 608, "后文" if zh else "Later sections", 24, 700)
    terms = (["混合生计", "人口与定居", "区域文化", "墓葬与社会"] if zh else
             ["Mixed subsistence", "Population and settlement", "Regional cultures", "Burials and society"])
    for i, label in enumerate(terms):
        row, col = divmod(i, 2)
        x, y = 34 + 333 * col, 633 + 82 * row
        c.box(x, y, 318, 65, base.CARD, FRAME, dash=True)
        c.centered(x, y, 318, 65, label, zh, size=22, max_lines=2)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    fonts = base.Fonts(sys.argv[1])
    for draw in (evidence, site_map, pathway, timeline, scope):
        for zh in (False, True):
            draw(fonts, zh)
