"""Render the bilingual figures for the essay on plant resources and grain
processing (Volume I, Chapter 4, Section 3 of the China history column).

    python generate.py /path/to/fonts

The drawing helpers (outlined text, wrapping, overflow checks) come from the
generator for the previous section in ../early-pottery; see README.md for the
font files and for the sources of each figure.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("pottery_figures", HERE.parent / "early-pottery/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/personal/plant-processing"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"evidence": 780, "sites": 900, "processing": 820, "pathways": 800, "feedback": 860}

from_base = ("PAPER FRAME INK MUTED BLUE BLUE_BG RED RED_BG GREEN GREEN_BG OCHRE OCHRE_BG CARD SEA LAND").split()
PAPER, FRAME, INK, MUTED, BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG, OCHRE, OCHRE_BG, CARD, SEA, LAND = (getattr(base, n) for n in from_base)
STONE, STONE_DARK = "#cdbfa6", "#8a7c66"


class Fonts(base.Fonts):
    """Fall back to two small Fontsource subsets for 辿 and 栝, which the main one lacks."""

    def __init__(self, folder):
        super().__init__(folder)
        self.extra = {500: [], 700: []}
        for weight, faces in self.extra.items():
            for subset in (33, 64):
                font = base.TTFont(Path(folder) / f"noto-sans-sc-{subset}-{weight}-normal.woff2")
                faces.append((font.getGlyphSet(), font.getBestCmap(), font["hmtx"]))

    def glyph(self, weight, char):
        if ord(char) not in self.faces[weight][2]:
            for glyphs, cmap, hmtx in self.extra[weight]:
                if ord(char) in cmap:
                    name = cmap[ord(char)]
                    return name, glyphs, hmtx[name][0]
        return super().glyph(weight, char)


# ---------------------------------------------------------------- Figure 1
def evidence(fonts, zh):
    c = base.Canvas(fonts, "evidence", "石头缝里的食谱" if zh else "A menu in the pores of a stone",
                    "石磨盘上的淀粉粒、植硅体、擦痕，以及浮选得到的炭化种子。" if zh else "Starch grains, phytoliths, and scratches on a grinding slab, and charred seeds from flotation.")
    c.frame("石头缝里的食谱" if zh else "A menu in the pores of a stone",
            "四类证据各有长处，也各有盲区" if zh else "Four kinds of evidence, each with its own blind spot", zh)
    # Slab, handstone, and the food between them.
    c.add(f'<path d="M44 300Q52 270 90 268Q190 292 300 268Q336 270 344 300Q340 336 300 340H88Q48 336 44 300Z" fill="{STONE}" stroke="{STONE_DARK}" stroke-width="2.4"/>')
    c.add(f'<path d="M90 268Q190 292 300 268" fill="none" stroke="{STONE_DARK}" stroke-width="2.4"/>')
    c.add(f'<rect x="120" y="222" width="150" height="50" rx="25" fill="#b9a98d" stroke="{STONE_DARK}" stroke-width="2.4"/>')
    for x, y in [(96, 262), (104, 266), (112, 264), (282, 264), (290, 262), (276, 268), (118, 270), (300, 262)]:
        c.add(f'<ellipse cx="{x}" cy="{y}" rx="4" ry="2.8" fill="{OCHRE}"/>')
    c.arrow(150, 204, 104, 204, STONE_DARK)
    c.arrow(240, 204, 286, 204, STONE_DARK)
    c.text(195, 180, "来回推磨" if zh else "Back and forth", 16, 700, INK, "middle")
    c.text(195, 366, "磨盘与磨棒（示意）" if zh else "Slab and roller (schematic)", 15, 500, MUTED, "middle")
    # Magnified surface.
    cx, cy, r = 500, 246, 104
    c.add(f'<circle cx="240" cy="282" r="12" fill="none" stroke="{RED}" stroke-width="2.4"/>')
    c.add(f'<path d="M250 275L402 210M250 289L420 312" stroke="{RED}" stroke-width="1.4" stroke-dasharray="5 4"/>')
    c.add(f'<clipPath id="lens"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath><g clip-path="url(#lens)"><circle cx="{cx}" cy="{cy}" r="{r}" fill="#e2d6be"/>')
    for x, y, a, b in [(440, 214, 34, 20), (520, 190, 28, 16), (548, 262, 36, 24), (462, 290, 38, 22)]:
        c.add(f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="#a99675"/>')
    for i in range(6):
        c.add(f'<path d="M{404 + i * 8} {236 + i * 7}l{190} {-14}" stroke="{BLUE}" stroke-width="1.5" opacity=".6"/>')
    for x, y, q in [(430, 212, 8), (450, 218, 10), (514, 188, 8), (532, 193, 6), (540, 258, 10), (560, 268, 8), (454, 288, 9), (474, 294, 8)]:
        c.add(f'<circle cx="{x}" cy="{y}" r="{q}" fill="#fffdf6" stroke="{RED}" stroke-width="1.8"/><path d="M{x - q * .6:.1f} {y}h{q * 1.2:.1f}M{x} {y - q * .6:.1f}v{q * 1.2:.1f}" stroke="{RED}" stroke-width="1.2"/>')
    for x, y in [(496, 170), (570, 226), (500, 318), (428, 256)]:
        c.add(f'<path d="M{x} {y}q4 -9 8 0q4 -9 8 0q4 -9 8 0v9h-24Z" fill="{GREEN_BG}" stroke="{GREEN}" stroke-width="1.8"/>')
    c.add("</g>")
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{RED}" stroke-width="3"/>')
    c.text(cx, 370, "石面放大（示意）" if zh else "Surface magnified (schematic)", 15, 500, MUTED, "middle")
    for i, (color, text) in enumerate([(RED, "淀粉" if zh else "Starch"), (GREEN, "植硅体" if zh else "Phytolith"), (BLUE, "擦痕" if zh else "Scratch")]):
        c.add(f'<circle cx="622" cy="{208 + i * 32}" r="6" fill="{color}"/>')
        c.text(633, 213 + i * 32, text, 14 if zh else 11, 700, INK, max_width=70)
    panels = ([
        (RED, "淀粉粒", "辨认磨过或煮过的植物，块根也能留下", "形状会重叠，现代淀粉会混入"),
        (GREEN, "植硅体", "辨认叶和外壳，追踪稻的脱壳与收割", "块根块茎留下得很少"),
        (BLUE, "微痕", "看出石面做过哪类活，如磨籽、割草", "难以确定具体植物"),
        (OCHRE, "炭化种子", "可直接测年，可量大小、看是否驯化", "只有碰巧烧焦的才留下"),
    ] if zh else [
        (RED, "Starch grains", "Show plants ground or cooked, including roots", "Shapes overlap; modern starch gets in"),
        (GREEN, "Phytoliths", "Show leaves and husks; track rice harvest", "Roots and tubers leave very few"),
        (BLUE, "Use wear", "Shows the kind of work, such as grinding", "Rarely names the plant"),
        (OCHRE, "Charred seeds", "Can be dated and measured for domestication", "Only seeds burnt by chance survive"),
    ])
    for i, (color, head, can, limit) in enumerate(panels):
        x, y = 36 + (i % 2) * 330, 388 + (i // 2) * 184
        c.box(x, y, 318, 172, fill=CARD, stroke=color)
        c.add(f'<rect x="{x}" y="{y}" width="8" height="172" rx="4" fill="{color}"/>')
        c.text(x + 24, y + 32, head, 19, 700, color, max_width=280)
        size = 16 if zh else 15
        c.paragraph(x + 24, y + 62, can, 280, zh, size=size, max_lines=2, leading=1.35)
        c.add(f'<path d="M{x + 24} {y + 100}H{x + 300}" stroke="{FRAME}" stroke-width="1.4"/>')
        c.text(x + 24, y + 124, "局限" if zh else "Limit", 14, 700, MUTED)
        c.paragraph(x + (66 if zh else 24), y + (124 if zh else 146), limit, 238 if zh else 282, zh, size=size, fill=MUTED, max_lines=2 if zh else 1, leading=1.35)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 2
# Plate carree for 100 to 126 degrees east and 22 to 41.6 degrees north, with
# the vertical scale stretched for latitude about 32 degrees.
LON0, LON1, LAT0, LAT1 = 100.0, 126.0, 22.0, 41.6
MAP_X, MAP_Y, MAP_W = 30, 122, 660
XS = MAP_W / (LON1 - LON0)
YS = XS * 1.18
MAP_H = (LAT1 - LAT0) * YS


def project(lon, lat):
    return MAP_X + (lon - LON0) * XS, MAP_Y + (LAT1 - lat) * YS


def line(points, close=False):
    return "M" + "L".join("{:.1f} {:.1f}".format(*project(lon, lat)) for lon, lat in points) + ("Z" if close else "")


# Longitude, latitude, badge offset in pixels, group, name, age. Coordinates
# are rounded to a tenth of a degree.
SITES = [
    (110.6, 36.1, (28, -10), "north", ("柿子滩", "约2.8万至1.16万年"), ("Shizitan", "28,000 to 11,600")),
    (110.3, 36.0, (-28, 6), "north", ("龙王辿", "约2.9万至2.1万年"), ("Longwangchan", "29,000 to 21,000")),
    (113.3, 34.5, (24, -14), "north", ("李家沟", "更新世末至约1万年"), ("Lijiagou", "to about 10,000")),
    (114.5, 40.1, (-26, -8), "north", ("于家沟", "陶片或早于1.5万年"), ("Yujiagou", "sherds, maybe over 15,000")),
    (115.6, 39.1, (4, 27), "north", ("南庄头", "约1.15万至1.1万年"), ("Nanzhuangtou", "11,500 to 11,000")),
    (115.7, 40.0, (-10, -26), "north", ("东胡林", "约1.1万至0.9万年"), ("Donghulin", "11,000 to 9,000")),
    (116.6, 40.4, (27, 4), "north", ("转年", "约1.13万至1.03万年"), ("Zhuannian", "11,300 to 10,300")),
    (117.2, 28.7, (-24, -16), "south", ("仙人洞、吊桶环", "约2万年起"), ("Xianrendong", "from about 20,000")),
    (111.5, 25.5, (24, -16), "south", ("玉蟾岩", "约1.83万至1.54万年"), ("Yuchanyan", "18,300 to 15,400")),
    (113.4, 24.3, (26, 10), "south", ("牛栏洞", "约1.2万年"), ("Niulandong", "about 12,000")),
    (110.3, 25.2, (-26, -10), "south", ("甑皮岩", "约1.25万至0.76万年"), ("Zengpiyan", "12,500 to 7,600")),
    (108.3, 22.9, (-26, -12), "south", ("灰窑田、鲤鱼坡", "约9000至6700年"), ("Huiyaotian, Liyupo", "9,000 to 6,700")),
    (119.9, 29.5, (26, -14), "yangtze", ("上山", "约1.1万至0.86万年"), ("Shangshan", "11,000 to 8,600")),
]
GROUPS = {"north": GREEN, "south": RED, "yangtze": OCHRE}


def sites(fonts, zh):
    c = base.Canvas(fonts, "sites", "中国早期植物利用与加工遗址" if zh else "Early plant use and processing sites in China",
                    "标号圆点为遗址，颜色区分北方、南方洞穴与长江下游。" if zh else "Numbered dots mark sites; colours separate the north, the southern caves, and the lower Yangtze.")
    c.frame("早期植物利用与加工的主要遗址" if zh else "Where early plant processing has been found",
            "年代为距今年数，取整；位置为示意" if zh else "Ages in years ago, rounded. Positions are schematic.", zh)
    data = json.loads(base.GEOGRAPHY.read_text())
    c.add(f'<clipPath id="map"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8"/></clipPath><g clip-path="url(#map)">')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" fill="{SEA}"/>')
    for ring in data["land"]:
        c.add(f'<path d="{line(ring, True)}" fill="{LAND}" stroke="{INK}" stroke-width="1.2" stroke-linejoin="round"/>')
    for river in data["rivers"]:
        for part in river["lines"]:
            c.add(f'<path d="{line(part)}" fill="none" stroke="#4f86a0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    divide = [(104.2, 34.0), (107.5, 33.9), (111.0, 33.6), (114.5, 32.6), (117.5, 33.0), (120.2, 33.9)]
    c.add(f'<path d="{line(divide)}" fill="none" stroke="{MUTED}" stroke-width="2.4" stroke-dasharray="9 7" stroke-linecap="round"/></g>')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8" fill="none" stroke="{FRAME}"/>')

    def label(lon, lat, text, size=15, weight=500, fill=MUTED, anchor="middle"):
        c.text(*project(lon, lat), text, size, weight, fill, anchor)

    label(104.6, 32.9, "秦岭淮河一线" if zh else "Qinling and Huai line", 14, 700, MUTED, "start")
    label(108.7, 38.6, "黄河" if zh else "Yellow River", 14, 500, BLUE)
    label(112.6, 31.2, "长江" if zh else "Yangtze", 14, 500, BLUE)
    label(122.9, 35.2, "黄海" if zh else "Yellow Sea")
    label(124.2, 30.3, "东海" if zh else "E. China Sea", 15 if zh else 13)
    bands = ([(101.0, 36.9, GREEN, "北方", "草籽、橡子、块根"), (101.0, 28.6, RED, "南方", "块茎、苏铁、淡水资源")] if zh else
             [(100.7, 36.9, GREEN, "North", "seeds, acorns, roots"), (100.7, 28.6, RED, "South", "tubers, cycads, shellfish")])
    for lon, lat, color, head, text in bands:
        x, y = project(lon, lat)
        c.box(x - 6, y - 24, 178, 54, fill=PAPER, stroke=color, rx=7)
        c.text(x + 5, y - 4, head, 16, 700, color)
        c.text(x + 5, y + 19, text, 15 if zh else 13, 500, INK, max_width=164)
    x, y = project(119.0, 27.3)
    c.box(x + 28, y - 24, 146, 54, fill=PAPER, stroke=OCHRE, rx=7)
    c.text(x + 38, y - 4, "长江下游" if zh else "Lower Yangtze", 16 if zh else 15, 700, OCHRE)
    c.text(x + 38, y + 19, "橡子、稗、稻" if zh else "acorns, grasses, rice", 15 if zh else 13, 500, INK, max_width=134)

    for number, (lon, lat, (dx, dy), group, _, _) in enumerate(SITES, 1):
        x, y = project(lon, lat)
        color = GROUPS[group]
        c.add(f'<path d="M{x:.1f} {y:.1f}L{x + dx:.1f} {y + dy:.1f}" stroke="{color}" stroke-width="1.6"/>')
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="{PAPER}" stroke-width="1.2"/>')
        c.add(f'<circle cx="{x + dx:.1f}" cy="{y + dy:.1f}" r="11.5" fill="{color}" stroke="{PAPER}" stroke-width="1.5"/>')
        c.text(x + dx, y + dy + 5.5, str(number), 15, 700, PAPER, "middle")

    top = MAP_Y + MAP_H + 13
    for i, site in enumerate(SITES):
        col, row = divmod(i, 7)
        x, y = 36 + col * 330, top + row * 22
        name, age = site[4 if zh else 5]
        c.add(f'<circle cx="{x + 9}" cy="{y + 9:.1f}" r="9" fill="{GROUPS[site[3]]}"/>')
        c.text(x + 9, y + 13.5, str(i + 1), 12, 700, PAPER, "middle")
        w = c.text(x + 24, y + 14.5, name, 14, 700, INK, max_width=170)
        c.text(x + 32 + w, y + 14.5, age, 14, 500, MUTED, max_width=290 - w)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 3
def acorn(c, x, y):
    c.add(f'<path d="M{x - 13} {y}Q{x - 13} {y + 24} {x} {y + 31}Q{x + 13} {y + 24} {x + 13} {y}Z" fill="#b9803f" stroke="#6b4a2f" stroke-width="2"/>')
    c.add(f'<path d="M{x - 17} {y + 1}Q{x} {y - 21} {x + 17} {y + 1}Z" fill="#7a5a38" stroke="#6b4a2f" stroke-width="2"/><path d="M{x} {y - 11}v-9" stroke="#6b4a2f" stroke-width="3"/>')


def panicle(c, x, y):
    c.add(f'<path d="M{x} {y + 34}Q{x - 2} {y + 4} {x + 14} {y - 18}" fill="none" stroke="{GREEN}" stroke-width="2.6"/>')
    for i in range(6):
        px, py = x + 1 + i * 2.6, y + 10 - i * 5.4
        c.add(f'<ellipse cx="{px - 6:.1f}" cy="{py:.1f}" rx="5" ry="3" fill="{OCHRE}"/><ellipse cx="{px + 7:.1f}" cy="{py + 2:.1f}" rx="5" ry="3" fill="{OCHRE}"/>')


def tuber(c, x, y):
    c.add(f'<path d="M{x - 9} {y - 14}Q{x - 18} {y + 12} {x - 4} {y + 31}Q{x + 10} {y + 34} {x + 12} {y + 6}Q{x + 12} {y - 14} {x} {y - 16}Z" fill="#c8a27a" stroke="#6b4a2f" stroke-width="2"/>')
    c.add(f'<path d="M{x} {y - 16}q-4 -9 -12 -8M{x} {y - 16}q5 -8 12 -6" fill="none" stroke="{GREEN}" stroke-width="2.6"/>')


def processing(fonts, zh):
    c = base.Canvas(fonts, "processing", "三类野生植物怎样变成食物" if zh else "How three wild plants became food",
                    "橡子、禾草籽、块根块茎的加工步骤，最费工的一步用红色标出。" if zh else "Processing steps for acorns, grass seeds, and roots, with the most laborious step in red.")
    c.frame("难吃的植物怎样变成食物" if zh else "Turning difficult plants into food",
            "红色为最费工的一步，工序未必每处俱全" if zh else "Red marks the hardest step. Not every site used every step.", zh)
    columns = ([
        (acorn, "橡子", ["秋天捡拾", "晒干剥壳", "捣碎研磨", "反复换水浸滤\n去掉单宁", "煮成糊或凝冻"], 3, "难在苦涩伤胃", "淀粉多，落地集中\n可以久存"),
        (panicle, "野生禾草籽", ["将熟时收割或敲打", "晒干搓打", "舂搓脱壳，力道要恰好", "簸去碎壳", "整粒熬粥，或磨粉"], 2, "难在粒小壳紧", "年年同地成熟\n晒干耐存"),
        (tuber, "块根块茎", ["挖掘", "去皮切片", "浸泡数日，每天换水", "捣磨滤粉", "蒸煮或烘烤"], 2, "难在毒素和刺激物", "南方几乎全年可挖"),
    ] if zh else [
        (acorn, "Acorns", ["Gather in autumn", "Dry and shell", "Crush and grind", "Leach out tannins in fresh water", "Boil to a paste or jelly"], 3, "Bitter tannins", "Starchy, plentiful in autumn, keeps well"),
        (panicle, "Wild seeds", ["Cut or beat when nearly ripe", "Dry and rub", "Pound to husk, with careful force", "Winnow", "Simmer whole, or grind"], 2, "Tiny, tight husks", "Same place each year; keep when dry"),
        (tuber, "Roots, tubers", ["Dig", "Peel and slice", "Soak for days in fresh water", "Pound and sieve", "Boil or bake"], 2, "Toxins, irritants", "In the south, dug nearly all year"),
    ])
    w, gap = 204, 18
    for i, (draw, head, steps, hard, problem, gain) in enumerate(columns):
        x = 36 + i * (w + gap)
        c.box(x, 130, w, 124, fill=OCHRE_BG, stroke=OCHRE)
        draw(c, x + 34, 172)
        c.text(x + 62, 184, head, 20 if zh else 19, 700, INK, max_width=136)
        c.centered(x, 208, w, 44, problem, zh, size=15 if zh else 14, fill=RED, weight=700, max_lines=2)
        y = 270
        for j, step in enumerate(steps):
            red = j == hard
            c.box(x, y, w, 66, fill=RED_BG if red else CARD, stroke=RED if red else FRAME)
            c.centered(x, y, w, 66, step, zh, size=17 if zh else 15, weight=700 if red else 500, fill=RED if red else INK, max_lines=3)
            if j < len(steps) - 1:
                c.arrow(x + w / 2, y + 68, x + w / 2, y + 82, MUTED, 2)
            y += 84
        c.box(x, y + 4, w, 92, fill=GREEN_BG, stroke=GREEN)
        c.text(x + w / 2, y + 28, "回报" if zh else "Return", 15, 700, GREEN, "middle")
        c.centered(x, y + 32, w, 62, gain, zh, size=16 if zh else 14, max_lines=3)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 4
def pathways(fonts, zh):
    c = base.Canvas(fonts, "pathways", "三条植物加工路径" if zh else "Three paths of plant processing",
                    "中国北方、中国南方与西亚黎凡特的对照。" if zh else "North China, south China, and the Levant compared.")
    c.frame("同样的难题，三种解法" if zh else "One problem, three solutions",
            "只列研究中最常讨论的内容，实际食谱更混杂" if zh else "Only the most discussed features; diets were more mixed", zh)
    heads = [(GREEN, "中国北方" if zh else "North China"), (RED, "中国南方" if zh else "South China"), (BLUE, "西亚黎凡特" if zh else "The Levant")]
    rows = ([
        ("植物", ["禾草籽、橡子、山药、栝楼根", "块茎、苏铁、橡子、稗、野生稻", "野生大麦、小麦\n坚果"]),
        ("工具", ["石磨盘、磨棒", "石片、蚌器\n上山多磨盘", "石磨板、基岩石臼、带光泽石刃"]),
        ("炊具", ["平底陶罐", "圜底陶釜、陶盆", "火塘、热石\n没有陶器"]),
        ("熟食", ["整粒煮食，稠粥", "煮块茎、橡子糊\n整粒煮食", "烤饼，也煮粥"]),
        ("停留", ["东胡林有墓葬和灰坑", "上山有房址和储藏坑", "石砌房屋\n后有专门谷仓"]),
        ("后来", ["粟、黍", "稻\n岭南长期依靠块茎", "大麦、小麦"]),
    ] if zh else [
        ("Plants", ["Seeds, acorns, yams, snakegourd", "Tubers, cycads, acorns, grasses, wild rice", "Wild barley, wild wheat, nuts"]),
        ("Tools", ["Grinding slabs and rollers", "Flakes, shell tools; many slabs at Shangshan", "Slabs, bedrock mortars, glossed blades"]),
        ("Cooking", ["Flat based jars", "Round based pots, wide basins", "Hearths and hot stones, no pottery"]),
        ("Dishes", ["Whole grains, thick porridge", "Boiled tubers, acorn paste, whole grains", "Flatbread, also porridge"]),
        ("Staying", ["Graves and pits at Donghulin", "Houses and storage pits at Shangshan", "Stone houses, later granaries"]),
        ("Later", ["Foxtail and broomcorn millet", "Rice\nLingnan: tubers for longer", "Barley and wheat"]),
    ])
    left, w, gap = 104, 186, 11
    for i, (color, head) in enumerate(heads):
        x = left + i * (w + gap)
        c.box(x, 130, w, 46, fill=color, stroke=color, rx=8)
        c.centered(x, 130, w, 46, head, zh, size=19 if zh else 18, weight=700, fill=PAPER, max_lines=1)
    y = 186
    for j, (label, cells) in enumerate(rows):
        c.text(34, y + 52, label, 17 if zh else 14, 700, MUTED, max_width=66)
        for i, text in enumerate(cells):
            color, bg = [(GREEN, GREEN_BG), (RED, RED_BG), (BLUE, BLUE_BG)][i]
            x = left + i * (w + gap)
            c.box(x, y, w, 90, fill=bg if j == len(rows) - 1 else CARD, stroke=color)
            c.centered(x, y, w, 90, text, zh, size=17 if zh else 15, weight=700 if j == len(rows) - 1 else 500, max_lines=3)
        y += 98
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 5
def feedback(fonts, zh):
    c = base.Canvas(fonts, "feedback", "从费工的植物到搬不动的家当" if zh else "From laborious plants to belongings too heavy to move",
                    "植物加工、储藏、反复回返与植物变化之间的循环。" if zh else "A loop linking processing, storage, return, and changing plants.")
    c.frame("费工的植物怎样拴住人" if zh else "How laborious plants tied people down",
            "实线有考古证据支持，虚线尚待检验" if zh else "Solid: supported by finds. Dashed: still to be tested.", zh)
    size = 18 if zh else 16

    def node(x, y, w, h, text, color, bg, dash=False, weight=500):
        c.box(x, y, w, h, fill=bg, stroke=color, dash=dash)
        c.centered(x, y, w, h, text, zh, size=size, weight=weight, max_lines=4)

    node(150, 134, 420, 76, "大型猎物减少，季节性植物进入食谱" if zh else "Large game declines;\nseasonal plants enter the diet", BLUE, BLUE_BG, weight=700)
    node(394, 262, 290, 92, "研磨、去苦、脱壳、水煮\n技术逐步成套" if zh else "Grinding, leaching, husking, and boiling form a set of skills", RED, RED_BG)
    node(394, 412, 290, 92, "秋天几周内集中收获\n晒干并储藏" if zh else "Harvests of a few autumn weeks are dried and stored", RED, RED_BG)
    node(394, 562, 290, 92, "沉重磨盘、易碎陶器和存粮\n让搬迁更费力" if zh else "Heavy slabs, fragile pots, and stores make moving costly", OCHRE, OCHRE_BG)
    node(36, 562, 290, 92, "人群反复回到同一处\n河谷和湖沼边缘" if zh else "Groups return to the same valleys and lake margins", OCHRE, OCHRE_BG)
    node(36, 412, 290, 92, "部分种子重新播下\n籽粒变大，落粒减少" if zh else "Some seed is sown again; grains grow larger, shed less", GREEN, GREEN_BG)
    node(36, 262, 290, 92, "可以指望的植物食物越来越多" if zh else "More plant food that people can count on", GREEN, GREEN_BG)
    c.arrow(539, 214, 539, 256)
    c.arrow(539, 358, 539, 406)
    c.arrow(539, 508, 539, 556)
    c.arrow(388, 608, 332, 608)
    c.arrow(181, 558, 181, 510)
    c.arrow(181, 408, 181, 360)
    c.arrow(181, 258, 181, 216)
    # Outcomes. The population link is a common inference the finds cannot yet test.
    node(36, 706, 206, 116, "第五章\n粟黍与稻作的起源" if zh else "Chapter 5\nOrigins of millet and rice farming", BLUE, CARD)
    node(257, 706, 206, 116, "第四节\n聚落与人群流动" if zh else "Section 4\nSettlements and mobility", BLUE, CARD)
    node(478, 706, 206, 116, "人口增长？\n缺少墓葬材料检验" if zh else "Population growth?\nToo few burials to test", MUTED, PAPER, dash=True)
    c.arrow(290, 660, 335, 700, MUTED, 2)
    c.add(f'<path d="M36 458H25V686H139" fill="none" stroke="{GREEN}" stroke-width="2.2" stroke-linejoin="round"/>')
    c.arrow(139, 686, 139, 702, GREEN, 2.2)
    c.add(f'<path d="M684 308H695V686H581V702" fill="none" stroke="{MUTED}" stroke-width="2.2" stroke-dasharray="7 6" stroke-linejoin="round"/>')
    c.save("zh" if zh else "en")


def main():
    fonts = Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (evidence, sites, processing, pathways, feedback):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
