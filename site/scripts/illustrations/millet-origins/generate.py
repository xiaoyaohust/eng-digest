"""Render the bilingual figures for the essay on the formation of millet farming
in the Yellow River basin (Volume I, Chapter 5, Section 1 of the China history
column).

    python generate.py /path/to/fonts

The drawing helpers (outlined text, wrapping, overflow checks) come from
../early-pottery and the font fallback from ../plant-processing; see README.md
for the font files and for the sources of each figure.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import math
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("plant_figures", HERE.parent / "plant-processing/generate.py")
plant = module_from_spec(spec)
spec.loader.exec_module(plant)
base = plant.base

base.DESTINATION = HERE.parents[2] / "public/images/personal/millet-origins"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"map": 900, "evidence": 900, "pathway": 880, "two-millets": 860, "scope": 760}

from_base = ("PAPER FRAME INK MUTED BLUE BLUE_BG RED RED_BG GREEN GREEN_BG OCHRE OCHRE_BG CARD SEA LAND").split()
PAPER, FRAME, INK, MUTED, BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG, OCHRE, OCHRE_BG, CARD, SEA, LAND = (getattr(base, n) for n in from_base)
EARTH, EARTH_DARK, STEM = "#dcc7a0", "#8a6f4a", "#7d8a4a"


def finish(c, zh):
    c.save("zh" if zh else "en")


def dashed(c, x1, y1, x2, y2, color=MUTED):
    c.add(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{color}" stroke-width="2.2" stroke-dasharray="6 5" stroke-linecap="round"/>')


# ---------------------------------------------------------------- Figure 1
# Plate carree for 103.5 to 123.5 degrees east and 30.6 to 44.9 degrees north,
# with the vertical scale stretched for latitude about 37 degrees.
LON0, LON1, LAT0, LAT1 = 103.5, 123.5, 30.62, 44.9
MAP_X, MAP_Y, MAP_W = 30, 122, 660
XS = MAP_W / (LON1 - LON0)
YS = XS * 1.26
MAP_H = (LAT1 - LAT0) * YS

# Longitude, latitude (rounded to a tenth of a degree), badge offset, evidence
# group, then name and note in Chinese and English.
SITES = [
    (105.8, 35.0, (-20, -24), "direct", ("大地湾", "黍，约7900至7700年"), ("Dadiwan", "7,900 to 7,700")),
    (113.5, 34.8, (-24, -18), "direct", ("朱寨", "粟、黍，约7900至7600年"), ("Zhuzhai", "7,900 to 7,600")),
    (116.8, 36.5, (-26, 14), "direct", ("月庄", "黍多粟少，约8000至7700年"), ("Yuezhuang", "8,000 to 7,700")),
    (120.4, 42.3, (24, -20), "direct", ("兴隆沟", "黍多粟少，约7650年"), ("Xinglonggou", "about 7,650")),
    (109.5, 34.5, (-2, 28), "context", ("北刘", "以黍为主，约8000至7000年"), ("Beiliu", "8,000 to 7,000")),
    (113.6, 34.3, (22, 20), "context", ("唐户", "黍壳植硅体，约7800年"), ("Tanghu", "about 7,800")),
    (114.1, 36.6, (-26, -14), "disputed", ("磁山", "黍，新测年代有争议"), ("Cishan", "date disputed")),
    (117.2, 36.7, (26, -16), "disputed", ("张马屯", "八粒，未直接测年"), ("Zhangmatun", "not dated")),
    (115.7, 40.0, (-26, -8), "disputed", ("东胡林", "十五粒，栽培与否有争议"), ("Donghulin", "status open")),
]
# The Wei River is not in the shared rivers file, so its course is sketched here.
WEI = [(104.2, 35.0), (104.9, 34.75), (105.7, 34.6), (106.4, 34.5), (107.2, 34.35), (108.1, 34.22), (108.9, 34.4), (109.6, 34.65), (110.25, 34.61)]
GROUPS = {"direct": GREEN, "context": OCHRE, "disputed": RED}


def project(lon, lat):
    return MAP_X + (lon - LON0) * XS, MAP_Y + (LAT1 - lat) * YS


def line(points, close=False):
    return "M" + "L".join("{:.1f} {:.1f}".format(*project(lon, lat)) for lon, lat in points) + ("Z" if close else "")


def site_map(fonts, zh):
    c = base.Canvas(fonts, "map", "中国北方早期粟黍遗址" if zh else "Early millet sites in northern China",
                    "标号圆点为遗址，颜色表示证据的可靠程度。" if zh else "Numbered dots mark sites; colour shows the strength of the evidence.")
    c.frame("早期粟黍遗址与证据的轻重" if zh else "Early millet sites, by strength of evidence",
            "年代为距今年数，取整；位置为示意" if zh else "Ages in years ago, rounded. Positions are schematic.", zh)
    data = json.loads(base.GEOGRAPHY.read_text())
    c.add(f'<clipPath id="map"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8"/></clipPath><g clip-path="url(#map)">')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" fill="{SEA}"/>')
    for ring in data["land"]:
        c.add(f'<path d="{line(ring, True)}" fill="{LAND}" stroke="{INK}" stroke-width="1.2" stroke-linejoin="round"/>')
    for river in data["rivers"]:
        for part in river["lines"]:
            c.add(f'<path d="{line(part)}" fill="none" stroke="#4f86a0" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')
    c.add(f'<path d="{line(WEI)}" fill="none" stroke="#4f86a0" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></g>')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8" fill="none" stroke="{FRAME}"/>')

    def label(lon, lat, text, size=15, weight=500, fill=MUTED, anchor="middle"):
        c.text(*project(lon, lat), text, size, weight, fill, anchor)

    label(107.3, 33.85, "渭河" if zh else "Wei River", 14, 500, BLUE)
    label(108.7, 41.25, "黄河" if zh else "Yellow River", 15, 500, BLUE)
    label(112.3, 31.15, "长江流域" if zh else "Yangtze basin", 15, 500, BLUE)
    label(108.2, 37.3, "黄土高原" if zh else "Loess Plateau", 18, 700, EARTH_DARK)
    label(119.8, 38.7, "渤海" if zh else "Bohai", 15)
    label(122.0, 35.2, "黄海" if zh else "Yellow Sea", 15)
    label(117.9, 35.65, "泰沂山地" if zh else "Taiyi hills", 14, 500, EARTH_DARK)
    label(113.3, 38.2, "太行山" if zh else "Taihang Mts", 14, 500, EARTH_DARK)
    label(120.6, 43.4, "西辽河流域" if zh else "West Liao basin", 14, 500, EARTH_DARK)

    for number, (lon, lat, (dx, dy), group, _, _) in enumerate(SITES, 1):
        x, y = project(lon, lat)
        color = GROUPS[group]
        c.add(f'<path d="M{x:.1f} {y:.1f}L{x + dx:.1f} {y + dy:.1f}" stroke="{color}" stroke-width="1.8"/>')
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}" stroke="{PAPER}" stroke-width="1.2"/>')
        c.add(f'<circle cx="{x + dx:.1f}" cy="{y + dy:.1f}" r="13" fill="{color}" stroke="{PAPER}" stroke-width="1.5"/>')
        c.text(x + dx, y + dy + 6, str(number), 17, 700, PAPER, "middle")

    # Three columns, one for each group.
    heads = {"direct": ("谷粒本身测过年", "Grains dated"), "context": ("依同出材料定年", "Dated by context"), "disputed": ("年代或性质有争议", "Disputed")}
    top = MAP_Y + MAP_H + 24
    numbered = list(enumerate(SITES, 1))
    for (group, words), x in zip(heads.items(), (36, 262, 478)):
        color = GROUPS[group]
        c.text(x, top + 10, words[0 if zh else 1], 17, 700, color)
        for row, (number, site) in enumerate([s for s in numbered if s[1][3] == group]):
            y = top + 32 + row * 27
            name, note = site[4 if zh else 5]
            if zh:
                note = note.split("，")[-1]
            c.add(f'<circle cx="{x + 9}" cy="{y}" r="9.5" fill="{color}"/>')
            c.text(x + 9, y + 4.5, str(number), 12, 700, PAPER, "middle")
            w = c.text(x + 25, y + 5.5, name, 15 if zh else 14, 700, INK)
            c.text(x + 31 + w, y + 5.5, note, 14 if zh else 13, 500, MUTED, max_width={36: 220, 262: 210, 478: 206}[x] - 31 - w)
    finish(c, zh)


# ---------------------------------------------------------------- Plants
def foxtail(c, x, y, s=1.0, wild=False):
    """A dense nodding head; the wild form is thin and sheds seed."""
    c.add(f'<path d="M{x} {y}C{x - 2 * s:.1f} {y - 60 * s:.1f} {x} {y - 92 * s:.1f} {x + 14 * s:.1f} {y - 112 * s:.1f}" fill="none" stroke="{STEM}" stroke-width="{3 * s:.1f}" stroke-linecap="round"/>')
    c.add(f'<path d="M{x} {y - 26 * s:.1f}q{-26 * s:.1f} {-10 * s:.1f} {-34 * s:.1f} {-36 * s:.1f}M{x} {y - 48 * s:.1f}q{24 * s:.1f} {-6 * s:.1f} {34 * s:.1f} {-28 * s:.1f}" fill="none" stroke="{STEM}" stroke-width="{3.4 * s:.1f}" stroke-linecap="round"/>')
    count = 9 if wild else 15
    for i in range(count):
        t = i / (count - 1)
        a = math.radians(-60 + 150 * t)
        px, py = x + (14 + 30 * t + 8 * math.sin(math.pi * t)) * s, y - (112 + 26 * math.sin(math.pi * min(t * 1.15, 1)) - 34 * t * t) * s
        r = (5.2 if wild else 9.5 - 3.2 * abs(t - .45)) * s
        for off in ((0,) if wild else (-.62, .62)):
            c.add(f'<circle cx="{px - math.sin(a) * off * r:.1f}" cy="{py + math.cos(a) * off * r:.1f}" r="{r * (.8 if wild else .72):.1f}" fill="{"#a9b46a" if wild else "#d9a441"}" stroke="{EARTH_DARK}" stroke-width=".9"/>')
        c.add(f'<path d="M{px:.1f} {py:.1f}l{math.cos(a - 1.57) * r * 1.8:.1f} {math.sin(a - 1.57) * r * 1.8:.1f}" stroke="{STEM}" stroke-width="1"/>')
    if wild:
        for dx, dy in ((46, -78), (30, -64), (54, -52), (38, -36)):
            c.add(f'<ellipse cx="{x + dx * s:.1f}" cy="{y + dy * s:.1f}" rx="{2.6 * s:.1f}" ry="{3.8 * s:.1f}" fill="{EARTH_DARK}"/>')


def broomcorn(c, x, y, s=1.0):
    """A loose head with drooping branches."""
    c.add(f'<path d="M{x} {y}V{y - 104 * s:.1f}" stroke="{STEM}" stroke-width="{3 * s:.1f}" stroke-linecap="round"/>')
    c.add(f'<path d="M{x} {y - 12 * s:.1f}q{-24 * s:.1f} {-4 * s:.1f} {-36 * s:.1f} {-24 * s:.1f}M{x} {y - 26 * s:.1f}q{24 * s:.1f} {-2 * s:.1f} {36 * s:.1f} {-20 * s:.1f}" fill="none" stroke="{STEM}" stroke-width="{3.4 * s:.1f}" stroke-linecap="round"/>')
    for side, lift, reach, drop in ((-1, 78, 34, 8), (1, 84, 36, 6), (-1, 92, 30, -4), (1, 98, 30, -8), (-1, 104, 16, -22), (1, 104, 18, -20), (1, 104, 3, -30)):
        x2, y2 = x + side * reach * s, y - (lift - drop) * s
        c.add(f'<path d="M{x} {y - lift * s:.1f}Q{x + side * reach * .6 * s:.1f} {y - (lift + 22) * s:.1f} {x2:.1f} {y2:.1f}" fill="none" stroke="{STEM}" stroke-width="{1.7 * s:.1f}"/>')
        for ox, oy in ((0, 0), (-7 * side, -9), (3 * side, 9)):
            c.add(f'<ellipse cx="{x2 + ox * s:.1f}" cy="{y2 + oy * s:.1f}" rx="{4 * s:.1f}" ry="{5 * s:.1f}" fill="#c9822f" stroke="{EARTH_DARK}" stroke-width=".9"/>')


# ---------------------------------------------------------------- Figure 2
def evidence(fonts, zh):
    c = base.Canvas(fonts, "evidence", "三个词与四种证据" if zh else "Three words and four kinds of evidence",
                    "利用、栽培和驯化的区别，以及四种材料能说明什么。" if zh else "How gathering, cultivation, and domestication differ, and what four kinds of evidence can show.")
    c.frame("三个词，四种证据" if zh else "Three words, four kinds of evidence",
            "上：人做了什么，植物变没变。下：材料能说到哪一步" if zh else "Top: people and plants. Bottom: how far each kind of evidence goes.", zh)
    size = 16 if zh else 15
    people, plants = ("人", "植物") if zh else ("People", "Plant")
    columns = ([(GREEN, GREEN_BG, "利用野生植株", "走到草丛边采收", "没有改变，自己播种"),
                (OCHRE, OCHRE_BG, "栽培", "清地、播种、照看、留种", "起初仍是野生的样子"),
                (RED, RED_BG, "驯化", "年年播种和选留", "落粒少，籽粒大\n离不开人")] if zh else
               [(GREEN, GREEN_BG, "Gathering", "Walk to a stand and pick ripe seed", "Unchanged; sows itself"),
                (OCHRE, OCHRE_BG, "Cultivation", "Clear, sow, tend, and keep seed", "At first still looks wild"),
                (RED, RED_BG, "Domestication", "Sow and select every year", "Sheds less, larger grains, needs people")])
    for i, (color, bg, head, who, what) in enumerate(columns):
        x = 36 + i * 220
        c.box(x, 130, 208, 334, fill=bg, stroke=color)
        c.text(x + 104, 160, head, 20 if zh else 18, 700, color, "middle")
        ground = 294
        if i == 0:
            for dx, s in ((44, .72), (92, .86), (140, .7)):
                foxtail(c, x + dx, ground, s, wild=True)
        elif i == 1:
            for dx in (34, 80, 126):
                foxtail(c, x + dx, ground, .72, wild=True)
        else:
            for dx in (34, 82, 130):
                foxtail(c, x + dx, ground, .84)
        if i == 0:
            c.add(f'<path d="M{x + 14} {ground}h180" stroke="{EARTH_DARK}" stroke-width="2.4" stroke-linecap="round"/>')
        else:
            c.add(f'<path d="M{x + 14} {ground}q15 -9 30 0q15 -9 30 0q15 -9 30 0q15 -9 30 0q15 -9 30 0q15 -9 30 0v10h-180Z" fill="{EARTH}" stroke="{EARTH_DARK}" stroke-width="1.8"/>')
        c.text(x + 14, 336, people, 15, 700, color)
        c.paragraph(x + 14, 358, who, 182, zh, size=size, max_lines=2, leading=1.3)
        c.text(x + 14, 408, plants, 15, 700, color)
        c.paragraph(x + 14, 430, what, 182, zh, size=size, max_lines=2, leading=1.3)
    # Evidence table.
    top = 484
    c.text(222, top + 18, "能说明" if zh else "Can show", 16, 700, GREEN)
    c.text(462, top + 18, "说明不了" if zh else "Cannot show", 16, 700, RED)
    rows = ([("炭化种子", "大小、形状；可以直接测年", "只看一两粒，\n分不清野生与栽培"),
             ("籽壳植硅体", "分辨粟与黍，谷粒成灰也可用", "还不能可靠分出野生与驯化"),
             ("淀粉粒", "有人可能加工过黍族草籽", "具体是哪一种，是否驯化"),
             ("骨骼碳同位素", "C4 食物在饮食中的分量", "是种的还是采的，\n直接还是间接吃到")] if zh else
            [("Charred seeds", "Size and shape; can be dated directly", "Wild or cultivated, from only one or two grains"),
             ("Husk phytoliths", "Foxtail or broomcorn, even from ash", "Wild or domesticated, with any certainty"),
             ("Starch grains", "Someone may have ground seeds of this tribe", "Which species, or whether domesticated"),
             ("Carbon in bone", "How much C4 food was in the diet", "Grown or gathered, eaten directly or through animals")])
    for i, (name, yes, no) in enumerate(rows):
        y = top + 32 + i * 88
        c.box(36, y, 648, 78, fill=CARD)
        # Small emblem for each material.
        ex, ey = 62, y + 39
        if i == 0:
            c.add(f'<ellipse cx="{ex}" cy="{ey}" rx="13" ry="14" fill="#3b3733"/><path d="M{ex - 5} {ey + 12}q5 -16 10 0" fill="#6b635a"/>')
        elif i == 1:
            c.add(f'<path d="M{ex - 15} {ey - 9}q5 6 10 0t10 0t10 0v18q-5 6 -10 0t-10 0t-10 0Z" fill="{BLUE_BG}" stroke="{BLUE}" stroke-width="1.8"/><path d="M{ex - 15} {ey}q5 6 10 0t10 0t10 0" fill="none" stroke="{BLUE}" stroke-width="1.6"/>')
        elif i == 2:
            c.add(f'<path d="M{ex - 12} {ey - 7}L{ex} {ey - 14}L{ex + 12} {ey - 6}L{ex + 11} {ey + 8}L{ex - 2} {ey + 14}L{ex - 13} {ey + 6}Z" fill="#fffdf6" stroke="{OCHRE}" stroke-width="1.8"/><path d="M{ex - 6} {ey}h12M{ex} {ey - 6}v12" stroke="{OCHRE}" stroke-width="1.5"/>')
        else:
            c.add(f'<path d="M{ex - 10} {ey + 7}L{ex + 8} {ey - 9}" stroke="{EARTH_DARK}" stroke-width="9" stroke-linecap="round"/><path d="M{ex - 10} {ey + 7}L{ex + 8} {ey - 9}" stroke="#fffaf0" stroke-width="5" stroke-linecap="round"/><circle cx="{ex + 11}" cy="{ey - 5}" r="4.4" fill="#fffaf0" stroke="{EARTH_DARK}" stroke-width="1.6"/><circle cx="{ex - 13}" cy="{ey + 3}" r="4.4" fill="#fffaf0" stroke="{EARTH_DARK}" stroke-width="1.6"/>')
        c.paragraph(86, y + 45, name, 126, zh, size=17 if zh else 15, weight=700, max_lines=1)
        for tx, text, width in ((222, yes, 222), (462, no, 206)):
            lines = len(c.wrap(text, size, 500, width, zh))
            c.paragraph(tx, y + 45 - (lines - 1) * size * .675, text, width, zh, size=size, max_lines=3, leading=1.35)
    finish(c, zh)


# ---------------------------------------------------------------- Figure 3
def pathway(fonts, zh):
    c = base.Canvas(fonts, "pathway", "从草丛到冬粮" if zh else "From a stand of grass to winter grain",
                    "年复一年的收割与播种怎样改变野草，以及链条可能在哪里中断。" if zh else "How yearly harvesting and sowing changed a wild grass, and where the chain could break.")
    c.frame("从同一片草丛到过冬的粮食" if zh else "From the same stand to grain for winter",
            "次序为推论，没有哪处遗址保存了完整过程" if zh else "The order is an inference; no single site preserves it all.", zh)
    size = 18 if zh else 16
    left, w = 36, 420
    steps = ([(BLUE, BLUE_BG, "在湖边和阶地上住得更久", 58), (OCHRE, OCHRE_BG, "储藏变得值得，草籽可以留到冬天", 58),
              (GREEN, GREEN_BG, "年年回到同一片草丛", 58)] if zh else
             [(BLUE, BLUE_BG, "Longer stays beside lakes and on terraces", 58), (OCHRE, OCHRE_BG, "Storage is worthwhile: seeds keep into winter", 58),
              (GREEN, GREEN_BG, "Return to the same stand every year", 58)])
    y = 130
    for i, (color, bg, text, h) in enumerate(steps):
        c.box(left, y, w, h, fill=bg, stroke=color)
        c.centered(left, y, w, h, text, zh, size=size, weight=700 if i == 2 else 500, max_lines=2)
        c.arrow(left + w / 2, y + h + 4, left + w / 2, y + h + 22)
        y += h + 28
    # The yearly round, drawn as a loop of four steps.
    top = y
    c.box(left, top, w, 336, fill=CARD, stroke=GREEN)
    c.text(left + w / 2, top + 28, "一年一轮，重复许多代" if zh else "Once a year, for many generations", 17 if zh else 16, 700, GREEN, "middle")
    cells = ([("春", "清地、松土、播种"), ("夏", "拔草，赶走鸟兽"), ("秋", "整穗割下或拔起"), ("冬", "大半吃掉，留种子")] if zh else
             [("Spring", "Clear, loosen soil, sow"), ("Summer", "Weed, scare off animals"), ("Autumn", "Cut or pull whole heads"), ("Winter", "Eat most, keep some seed")])
    spots = [(54, top + 46), (264, top + 46), (264, top + 166), (54, top + 166)]
    for (head, text), (x, cy) in zip(cells, spots):
        c.box(x, cy, 174, 84, fill=GREEN_BG, stroke=GREEN)
        c.text(x + 87, cy + 27, head, 18 if zh else 16, 700, GREEN, "middle")
        c.centered(x, cy + 32, 174, 48, text, zh, size=16 if zh else 15, max_lines=2)
    c.arrow(231, top + 88, 259, top + 88, GREEN, 3)
    c.arrow(351, top + 133, 351, top + 161, GREEN, 3)
    c.arrow(261, top + 208, 233, top + 208, GREEN, 3)
    c.arrow(141, top + 163, 141, top + 135, GREEN, 3)
    c.paragraph(left + w / 2, top + 278, "翻过的土里，大种子更容易出苗；\n整穗收割再播种，不易落粒的植株越来越多" if zh else
                "Large seeds come up better in loosened soil; plants that hold their seed are kept and sown again", 372, zh, size=17 if zh else 15, max_lines=2, anchor="middle")
    end = top + 336
    c.arrow(left + w / 2, end + 4, left + w / 2, end + 26)
    c.box(left, end + 32, w, 78, fill=RED_BG, stroke=RED)
    c.centered(left, end + 32, w, 78, "几千年后：落粒少、籽粒大\n一季收成能吃过冬天" if zh else "Thousands of years later: less shedding, larger grains, a harvest that lasts the winter", zh, size=size, weight=700, max_lines=3)
    # Where the chain could break.
    bx, bw = 500, 184
    c.text(bx + bw / 2, 162, "可能中断的地方" if zh else "Where it could break", 17 if zh else 16, 700, MUTED, "middle")
    breaks = ([(188, 82, "河水改道，草丛没了", 244 + 29), (316, 82, "鹿、鱼、坚果够吃\n不必回来", 331), (444, 82, "人群搬走\n草丛重新变野", 470), (572, 82, "冬天太难熬\n种子被吃掉", 620)] if zh else
              [(188, 82, "The river shifts and the stand is gone", 273), (316, 82, "Deer, fish, and nuts suffice; no need to return", 331), (444, 82, "The group leaves and the grass goes wild", 470), (572, 82, "A hard winter: the seed is eaten", 620)])
    for y0, h, text, _ in breaks:
        c.box(bx, y0, bw, h, fill=PAPER, stroke=MUTED, dash=True)
        c.centered(bx, y0, bw, h, text, zh, size=17 if zh else 15, max_lines=3)
        dashed(c, left + w + 6, y0 + h / 2, bx - 6, y0 + h / 2)
    c.paragraph(bx + bw / 2, 700, "断了可以重来，\n也可能不再重来" if zh else "A broken chain might\nstart again, or not", bw, zh, size=16 if zh else 15, fill=MUTED, max_lines=3, anchor="middle")
    finish(c, zh)


# ---------------------------------------------------------------- Figure 4
def two_millets(fonts, zh):
    c = base.Canvas(fonts, "two-millets", "黍与粟的对照" if zh else "Broomcorn and foxtail millet compared",
                    "两种小米的穗形、生长期、用水、产量和先后地位。" if zh else "Heads, growing season, water, yield, and changing importance of the two millets.")
    c.frame("黍与粟：两份日程" if zh else "Broomcorn and foxtail: two calendars",
            "气候与产量数字来自现代品种，只作参考" if zh else "Climate and yield figures are from modern varieties, as a guide only.", zh)
    halves = [(36, OCHRE, OCHRE_BG, "黍" if zh else "Broomcorn millet", "Panicum miliaceum", "穗松散，籽粒较大" if zh else "Loose head, larger grains"),
              (366, GREEN, GREEN_BG, "粟" if zh else "Foxtail millet", "Setaria italica", "穗紧密，籽粒细小而多" if zh else "Dense head, many small grains")]
    for x, color, bg, name, latin, note in halves:
        c.box(x, 130, 318, 214, fill=bg, stroke=color)
        c.text(x + 150, 176, name, 26 if zh else 18, 700, color, max_width=160)
        c.text(x + 150, 202, latin, 15, 500, MUTED, max_width=160)
        c.paragraph(x + 150, 238, note, 152, zh, size=17 if zh else 16, max_lines=3)
    broomcorn(c, 108, 330, 1.3)
    foxtail(c, 424, 330, 1.22)

    # Ranges on shared axes.
    ax, aw = 196, 440
    def axis(y, head, ticks, scale, rows, unit):
        c.text(36, y + 4, head, 17 if zh else 16, 700, INK, max_width=150)
        c.text(36, y + 26, unit, 14, 500, MUTED, max_width=150)
        for tick in ticks:
            tx = ax + tick * scale
            c.add(f'<path d="M{tx:.1f} {y - 12}V{y + 52}" stroke="{FRAME}" stroke-width="1.4"/>')
            c.text(tx, y + 70, f"{tick:,}", 13, 500, MUTED, "middle")
        for i, (lo, hi, color, text) in enumerate(rows):
            by = y - 8 + i * 30
            c.add(f'<rect x="{ax + lo * scale:.1f}" y="{by}" width="{(hi - lo) * scale:.1f}" height="24" rx="4" fill="{color}"/>')
            c.add(f'<rect x="{ax + hi * scale + 3:.1f}" y="{by}" width="{c.fonts.width(text, 14, 700) + 10:.1f}" height="24" fill="{PAPER}"/>')
            c.text(ax + hi * scale + 8, by + 17, text, 14, 700, color)
    b, f = ("黍", "粟") if zh else ("Broomcorn", "Foxtail")
    axis(384, "生长期" if zh else "Growing season", (0, 30, 60, 90, 120), aw / 150, [(45, 100, OCHRE, f"{b} 45{'至' if zh else ' to '}100"), (60, 120, GREEN, f"{f} 60{'至' if zh else ' to '}120")], "天" if zh else "days")
    axis(492, "适宜年降水" if zh else "Suitable rainfall", (0, 200, 400, 600), aw / 900, [(300, 500, OCHRE, f"{b} 300{'至' if zh else ' to '}500"), (400, 700, GREEN, f"{f} 400{'至' if zh else ' to '}700")], "毫米" if zh else "mm a year")
    axis(600, "每公顷产量" if zh else "Yield per hectare", (0, 400, 800, 1200), aw / 1600, [(0, 750, OCHRE, f"{b} 750"), (0, 1170, GREEN, f"{f} 1,170")], "公斤，现代统计" if zh else "kg, modern")

    # Schematic change of the leading grain in the middle Yellow River.
    c.text(36, 710, "黄河中游谁占多数（示意）" if zh else "Main grain of the middle Yellow River (schematic)", 17 if zh else 16, 700, INK)
    x0, x1, y0, y1 = 60, 660, 726, 800
    def tx(age):
        return x0 + (8500 - age) / 3500 * (x1 - x0)
    c.add(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="{OCHRE}"/>')
    # A smooth crossover at about 6,000 years ago; only the direction is evidence.
    edge = [(a, .1 + .78 / (1 + math.exp((a - 6000) / 260))) for a in range(8500, 4999, -100)]
    d = f"M{x0} {y1}" + "".join(f"L{tx(a):.1f} {y1 - share * (y1 - y0):.1f}" for a, share in edge)
    c.add(f'<path d="{d}L{x1} {y1}Z" fill="{GREEN}" stroke="{PAPER}" stroke-width="2"/>')
    c.text(x0 + 110, y0 + 38, "黍为主" if zh else "Mostly broomcorn", 17 if zh else 16, 700, PAPER, "middle")
    c.text(x1 - 70, y1 - 20, "粟为主" if zh else "Mostly foxtail", 17 if zh else 16, 700, PAPER, "middle")
    for age in (8000, 7000, 6000, 5000):
        c.add(f'<path d="M{tx(age):.1f} {y1}v7" stroke="{MUTED}" stroke-width="1.6"/>')
        c.text(tx(age), y1 + 24, f"距今{age}年" if zh else (f"{age:,} years ago" if age != 5000 else "5,000"), 14, 500, MUTED, "middle" if age != 5000 else "end")
    finish(c, zh)


# ---------------------------------------------------------------- Figure 5
def scope(fonts, zh):
    c = base.Canvas(fonts, "scope", "本节范围与后文" if zh else "The scope of this section and what follows",
                    "实线框为本节过程，虚线框指向后文。" if zh else "The solid frame is this section; dashed frames point to later parts.")
    c.frame("讲到粟黍为止" if zh else "This section stops at millet",
            "实线：本节的过程。虚线：同时发生、留给后文" if zh else "Solid: this section. Dashed: left for later sections.", zh)
    size = 18 if zh else 16
    cx, cw = 206, 308
    c.box(cx, 134, cw, 446, fill=OCHRE_BG, stroke=OCHRE)
    c.text(360, 166, "第五章第一节" if zh else "Chapter 5, Section 1", 19 if zh else 18, 700, OCHRE, "middle")
    nodes = ["野生的粟和黍", "栽培：清地、播种、留种", "两种作物分道", "驯化性状出现"] if zh else ["Wild millets", "Cultivation: clear, sow, keep seed", "Two crops take separate paths", "Domestication traits appear"]
    for i, text in enumerate(nodes):
        y = 184 + i * 98
        c.box(cx + 20, y, cw - 40, 68, fill=CARD, stroke=OCHRE)
        c.centered(cx + 20, y, cw - 40, 68, text, zh, size=size, weight=700, max_lines=2)
        if i < 3:
            c.arrow(360, y + 72, 360, y + 92, OCHRE)
    sides = ([(36, 184, "第二节", "长江流域的稻"), (36, 412, "第三节", "猪、狗\n与其他动物"), (536, 184, "第四节", "种植、渔猎\n与采集并行"), (536, 412, "第五节", "人口与定居方式")] if zh else
             [(36, 184, "Section 2", "Rice in the Yangtze basin"), (36, 412, "Section 3", "Pigs, dogs, and other animals"), (536, 184, "Section 4", "Farming, hunting, fishing, and gathering together"), (536, 412, "Section 5", "Population and ways of settling")])
    for x, y, head, text in sides:
        c.box(x, y, 148, 138, fill=PAPER, stroke=MUTED, dash=True)
        c.text(x + 74, y + 34, head, 18 if zh else 16, 700, BLUE, "middle")
        c.centered(x, y + 42, 148, 90, text, zh, size=17 if zh else 15, max_lines=4)
        dashed(c, *((x + 152, y + 69, cx - 4, y + 69) if x < 300 else (cx + cw + 4, y + 69, x - 4, y + 69)))
    c.box(120, 634, 480, 76, fill=PAPER, stroke=MUTED, dash=True)
    c.text(360, 664, "第六章" if zh else "Chapter 6", 18 if zh else 16, 700, BLUE, "middle")
    c.text(360, 692, "成形的村子与各地的文化传统" if zh else "Established villages and regional cultural traditions", 17 if zh else 15, 500, INK, "middle", max_width=456)
    dashed(c, 360, 586, 360, 628)
    finish(c, zh)


def main():
    fonts = plant.Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (site_map, evidence, pathway, two_millets, scope):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
