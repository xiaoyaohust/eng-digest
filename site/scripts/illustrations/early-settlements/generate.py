"""Render the bilingual figures for the essay on settlements and mobility in the
early Holocene (Volume I, Chapter 4, Section 4 of the China history column).

    python generate.py /path/to/fonts

The drawing helpers (outlined text, wrapping, overflow checks) come from
../early-pottery and the font fallback from ../plant-processing; see README.md
for the font files and for the sources of each figure.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("plant_figures", HERE.parent / "plant-processing/generate.py")
plant = module_from_spec(spec)
spec.loader.exec_module(plant)
base = plant.base

base.DESTINATION = HERE.parents[2] / "public/images/personal/early-settlements"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"map": 900, "mobility": 760, "traces": 820, "paths": 860, "chain": 880}

from_base = ("PAPER FRAME INK MUTED BLUE BLUE_BG RED RED_BG GREEN GREEN_BG OCHRE OCHRE_BG CARD SEA LAND").split()
PAPER, FRAME, INK, MUTED, BLUE, BLUE_BG, RED, RED_BG, GREEN, GREEN_BG, OCHRE, OCHRE_BG, CARD, SEA, LAND = (getattr(base, n) for n in from_base)
SHELF, EARTH, EARTH_DARK, STONE, STONE_DARK, FIRE = "#ecd9a8", "#dcc7a0", "#8a6f4a", "#cdbfa6", "#8a7c66", "#d9822b"


# ---------------------------------------------------------------- Figure 1
# Plate carree for 106 to 131 degrees east and 23.3 to 42.4 degrees north, with
# the vertical scale stretched for latitude about 32 degrees.
LON0, LON1, LAT0, LAT1 = 106.0, 131.0, 23.3, 42.4
MAP_X, MAP_Y, MAP_W = 30, 122, 660
XS = MAP_W / (LON1 - LON0)
YS = XS * 1.18
MAP_H = (LAT1 - LAT0) * YS

# Approximate shoreline at the glacial maximum, as in ../postglacial/generate.py.
GLACIAL_COAST = [(118.8, 21.6), (119.6, 21.9), (120.4, 21.7), (121.0, 21.9), (121.5, 22.8), (121.75, 23.6), (122.0, 24.4),
                 (122.3, 25.0), (123.2, 25.6), (124.3, 26.5), (125.3, 27.4), (126.2, 28.4), (127.0, 29.4), (127.8, 30.5),
                 (128.4, 31.4), (128.8, 32.2), (128.9, 33.0), (129.0, 34.2), (129.1, 35.1)]
KOREA_WEST = [(128.7, 35.2), (127.2, 34.9), (126.7, 34.9), (126.7, 36.5), (127.0, 37.5), (126.0, 38.2), (125.6, 39.0), (124.8, 40.2)]

# Longitude, latitude, badge offset in pixels, group, name, age. Coordinates
# are rounded to a tenth of a degree.
SITES = [
    (114.2, 41.3, (-26, 6), "north", ("四台", "约1.04万年起"), ("Sitai", "from about 10,400")),
    (116.6, 40.4, (26, -10), "north", ("转年", "约1.13万至1.03万年"), ("Zhuannian", "11,300 to 10,300")),
    (115.7, 40.0, (-26, 2), "north", ("东胡林", "约1.1万至0.9万年"), ("Donghulin", "11,000 to 9,000")),
    (115.6, 39.1, (-14, 24), "north", ("南庄头", "约1.15万至1.1万年"), ("Nanzhuangtou", "11,500 to 11,000")),
    (113.5, 34.6, (-4, 27), "north", ("李家沟", "约1.05万至1万年"), ("Lijiagou", "10,500 to 10,000")),
    (119.9, 29.5, (-28, -8), "yangtze", ("上山", "约1万至0.9万年"), ("Shangshan", "10,000 to 9,000")),
    (120.7, 29.6, (-4, -28), "yangtze", ("小黄山", "约9000年"), ("Xiaohuangshan", "about 9,000")),
    (120.0, 29.3, (-18, 22), "yangtze", ("桥头", "约9000至8700年"), ("Qiaotou", "9,000 to 8,700")),
    (121.4, 30.0, (30, -6), "yangtze", ("井头山", "约8300至7800年"), ("Jingtoushan", "8,300 to 7,800")),
    (117.5, 25.5, (-27, 2), "south", ("奇和洞", "约1.7万至0.7万年"), ("Qihe Cave", "17,000 to 7,000")),
    (120.2, 26.4, (29, 4), "south", ("亮岛", "约8300与7600年"), ("Liangdao", "8,300 and 7,600")),
    (110.3, 25.2, (-27, 2), "south", ("甑皮岩", "约1.2万至0.7万年"), ("Zengpiyan", "12,000 to 7,000")),
]
GROUPS = {"north": GREEN, "south": RED, "yangtze": OCHRE}


def project(lon, lat):
    return MAP_X + (lon - LON0) * XS, MAP_Y + (LAT1 - lat) * YS


def line(points, close=False):
    return "M" + "L".join("{:.1f} {:.1f}".format(*project(lon, lat)) for lon, lat in points) + ("Z" if close else "")


def site_map(fonts, zh):
    c = base.Canvas(fonts, "map", "全新世初期遗址与被淹没的陆架" if zh else "Early Holocene sites and the drowned shelf",
                    "浅黄色为末次冰盛期露出的陆架，标号圆点为遗址。" if zh else "Pale yellow marks the shelf exposed at the glacial maximum; numbered dots mark sites.")
    c.frame("海水收走的低地与留下来的遗址" if zh else "Drowned lowlands and surviving sites",
            "年代为距今年数，取整；岸线与位置为示意" if zh else "Ages in years ago, rounded. Shoreline and positions are schematic.", zh)
    data = json.loads(base.GEOGRAPHY.read_text())
    c.add(f'<clipPath id="map"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8"/></clipPath><g clip-path="url(#map)">')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" fill="{SEA}"/>')
    c.add(f'<path d="{line([(112, 21.0)] + GLACIAL_COAST + KOREA_WEST + [(124.3, 41.5), (112, 41.5)], True)}" fill="{SHELF}"/>')
    for ring in data["land"]:
        c.add(f'<path d="{line(ring, True)}" fill="{LAND}" stroke="{INK}" stroke-width="1.2" stroke-linejoin="round"/>')
    for river in data["rivers"]:
        for part in river["lines"]:
            c.add(f'<path d="{line(part)}" fill="none" stroke="#4f86a0" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    c.add(f'<path d="{line(GLACIAL_COAST)}" fill="none" stroke="{RED}" stroke-width="2.2" stroke-dasharray="8 6" stroke-linecap="round"/></g>')
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8" fill="none" stroke="{FRAME}"/>')

    def label(lon, lat, text, size=15, weight=500, fill=MUTED, anchor="middle"):
        c.text(*project(lon, lat), text, size, weight, fill, anchor)

    label(108.4 if zh else 109.2, 38.9, "黄河" if zh else "Yellow River", 14, 500, BLUE)
    label(112.7, 31.0, "长江" if zh else "Yangtze", 14, 500, BLUE)
    label(119.6, 38.5, "渤海" if zh else "Bohai", 14)
    label(123.4, 35.4, "黄海" if zh else "Yellow Sea")
    label(125.0 if zh else 124.3, 28.8, "东海" if zh else "East China Sea", 15 if zh else 14)
    label(128.0, 36.7, "朝鲜半岛" if zh else "Korea", 14)
    label(121.0 if zh else 119.2, 23.9, "台湾" if zh else "Taiwan", 13)
    heads = [(107.1, 36.4, GREEN, "北方", "窝棚、湖滨、草原房屋", "North", "huts, houses, graves"),
             (112.2, 28.6, OCHRE, "长江下游", "台地、柱洞、壕沟", "Lower Yangtze", "terraces, ditches"),
             (106.5, 27.6, RED, "华南", "洞穴与新海岸", "South China", "caves, new coast")]
    for lon, lat, color, *words in heads:
        x, y = project(lon, lat)
        head, text = words[:2] if zh else words[2:]
        w = max(c.fonts.width(head, 16, 700), c.fonts.width(text, 14, 500)) + 24
        c.box(x, y - 24, w, 52, fill=PAPER, stroke=color, rx=7)
        c.text(x + 12, y - 3, head, 16, 700, color)
        c.text(x + 12, y + 18, text, 14, 500, INK)
    # Key for the shelf, set in the open sea at the lower right.
    kx, ky = MAP_X + MAP_W - 216, MAP_Y + MAP_H - 78
    c.box(kx, ky, 204, 66, fill=PAPER, stroke=FRAME, rx=7)
    c.add(f'<rect x="{kx + 12}" y="{ky + 12:.1f}" width="30" height="15" fill="{SHELF}" stroke="{EARTH_DARK}"/>')
    c.text(kx + 52, ky + 25, "冰盛期露出的陆架" if zh else "Exposed ice age shelf", 14 if zh else 13, 500, INK, max_width=146)
    c.add(f'<path d="M{kx + 12} {ky + 47:.1f}h30" stroke="{RED}" stroke-width="2.2" stroke-dasharray="8 6" stroke-linecap="round"/>')
    c.text(kx + 52, ky + 52, "当时的岸线（示意）" if zh else "Shore then (schematic)", 14 if zh else 13, 500, INK, max_width=150)

    for number, (lon, lat, (dx, dy), group, _, _) in enumerate(SITES, 1):
        x, y = project(lon, lat)
        color = GROUPS[group]
        c.add(f'<path d="M{x:.1f} {y:.1f}L{x + dx:.1f} {y + dy:.1f}" stroke="{color}" stroke-width="1.6"/>')
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="{PAPER}" stroke-width="1.2"/>')
        c.add(f'<circle cx="{x + dx:.1f}" cy="{y + dy:.1f}" r="11.5" fill="{color}" stroke="{PAPER}" stroke-width="1.5"/>')
        c.text(x + dx, y + dy + 5.5, str(number), 15, 700, PAPER, "middle")

    top = MAP_Y + MAP_H + 16
    for i, site in enumerate(SITES):
        col, row = divmod(i, 6)
        x, y = 40 + col * 330, top + row * 24
        name, age = site[4 if zh else 5]
        c.add(f'<circle cx="{x + 9}" cy="{y + 9:.1f}" r="9.5" fill="{GROUPS[site[3]]}"/>')
        c.text(x + 9, y + 13.5, str(i + 1), 12, 700, PAPER, "middle")
        w = c.text(x + 25, y + 14.5, name, 15, 700, INK, max_width=170)
        c.text(x + 34 + w, y + 14.5, age, 15, 500, MUTED, max_width=290 - w)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 2
def tent(c, x, y, color, s=1.0):
    c.add(f'<path d="M{x - 24 * s:.1f} {y}L{x} {y - 34 * s:.1f}L{x + 24 * s:.1f} {y}Z" fill="{PAPER}" stroke="{color}" stroke-width="2.4" stroke-linejoin="round"/>'
          f'<path d="M{x - 7 * s:.1f} {y}L{x} {y - 18 * s:.1f}L{x + 7 * s:.1f} {y}M{x - 5 * s:.1f} {y - 41 * s:.1f}L{x} {y - 34 * s:.1f}L{x + 5 * s:.1f} {y - 41 * s:.1f}" fill="none" stroke="{color}" stroke-width="2"/>')


def people(c, x, y, count, color):
    for i in range(count):
        px = x + (i - (count - 1) / 2) * 13
        c.add(f'<circle cx="{px:.1f}" cy="{y - 15}" r="4" fill="{color}"/><path d="M{px - 5:.1f} {y}q0 -10 5 -10q5 0 5 10Z" fill="{color}"/>')


def mobility(fonts, zh):
    c = base.Canvas(fonts, "mobility", "两种流动方式" if zh else "Two ways of moving",
                    "整营搬迁与留守外出的对照。" if zh else "Moving the whole camp compared with a base and small parties.")
    c.frame("搬走，还是派人出去" if zh else "Move the camp, or send people out",
            "依宾福德的分类绘制；同一群人可以两种都用" if zh else "After Binford's two types. One group could use both.", zh)
    size = 16 if zh else 15
    panels = [
        (128, GREEN, GREEN_BG, "整营搬走" if zh else "The whole camp moves",
         ("留下的痕迹", "薄薄的活动面，零散火塘和石片", "适合", "食物分散，兽群迁移，家当轻便") if zh else
         ("Traces", "Thin floors, scattered hearths and flakes", "Suits", "Scattered food, migrating herds, light belongings")),
        (434, OCHRE, OCHRE_BG, "留守与外出" if zh else "A base and small parties",
         ("留下的痕迹", "厚垃圾、储藏坑、房屋、重磨盘", "适合", "附近食物种类多，可以储藏，家当沉重") if zh else
         ("Traces", "Thick rubbish, storage pits, houses, heavy slabs", "Suits", "Varied food nearby, storable harvests, heavy belongings")),
    ]
    for top, color, bg, head, notes in panels:
        c.box(36, top, 648, 294, fill=CARD, stroke=color)
        c.box(466, top + 14, 204, 266, fill=bg, stroke="none")
        c.text(54, top + 34, head, 20 if zh else 19, 700, color)
        c.text(482, top + 44, notes[0], 16, 700, color)
        c.paragraph(482, top + 70, notes[1], 174, zh, size=size, max_lines=3, leading=1.35)
        c.text(482, top + 164, notes[2], 16, 700, color)
        c.paragraph(482, top + 190, notes[3], 174, zh, size=size, max_lines=4, leading=1.35)
    # Four seasonal camps in a circuit.
    camps = [(130, 238, "春" if zh else "Spring"), (366, 238, "夏" if zh else "Summer"), (366, 372, "秋" if zh else "Autumn"), (130, 372, "冬" if zh else "Winter")]
    for x, y, name in camps:
        tent(c, x, y, GREEN)
        c.text(x, y + 22, name, 16, 700, INK, "middle")
    for x1, y1, x2, y2 in [(172, 222, 324, 222), (392, 266, 392, 326), (324, 356, 172, 356), (104, 326, 104, 266)]:
        c.arrow(x1, y1, x2, y2, GREEN, 4)
    people(c, 248, 212, 6, GREEN)
    people(c, 248, 346, 6, GREEN)
    c.text(248, 288, "全体一起移动" if zh else "Everyone travels", 15, 500, MUTED, "middle")
    # One base with parties going out and back.
    bx, by = 248, 608
    c.add(f'<ellipse cx="{bx}" cy="{by}" rx="66" ry="50" fill="{OCHRE_BG}" stroke="{OCHRE}" stroke-width="2.4"/>')
    c.add(f'<path d="M{bx - 34} {by - 6}L{bx} {by - 34}L{bx + 34} {by - 6}M{bx - 26} {by - 10}V{by + 8}H{bx + 26}V{by - 10}" fill="{PAPER}" stroke="{OCHRE}" stroke-width="2.4" stroke-linejoin="round"/>')
    people(c, bx, by + 8, 3, OCHRE)
    c.text(bx, by + 30, "基地" if zh else "Base", 16, 700, INK, "middle")
    spots = [(112, 512, "猎场" if zh else "Hunting ground"), (384, 512, "石料地" if zh else "Stone source"), (112, 706, "坚果林" if zh else "Nut grove"), (384, 706, "河湖湿地" if zh else "Wetland")]
    for x, y, name in spots:
        c.text(x, y, name, 16 if zh else 15, 700, INK, "middle")
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        x1, y1, x2, y2 = bx + sx * 60, by + sy * 38, bx + sx * 118, by + sy * 76
        c.arrow(x1, y1, x2, y2, OCHRE, 2.6)
        c.add(f'<path d="M{x2 + sx * 8:.0f} {y2 - sy * 14:.0f}L{x1 + sx * 14:.0f} {y1 - sy * 10:.0f}" fill="none" stroke="{MUTED}" stroke-width="2" stroke-dasharray="5 5" stroke-linecap="round"/>')
    c.text(66, 596, "实线：去" if zh else "Solid: out", 14, 500, MUTED)
    c.text(66, 620, "虚线：回" if zh else "Dashed: back", 14, 500, MUTED)
    c.text(436, 608, "小队" if zh else "Small", 14, 500, MUTED, "end")
    c.text(436, 628, "往返" if zh else "parties", 14, 500, MUTED, "end")
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 3
def traces(fonts, zh):
    c = base.Canvas(fonts, "traces", "判断停留长短的六类遗迹" if zh else "Six kinds of trace used to judge a stay",
                    "剖面示意图与六栏说明。" if zh else "A schematic section with six explanatory panels.")
    c.frame("地面怎样说出住了多久" if zh else "How the ground records a stay",
            "剖面为示意，几类遗迹互相印证才可靠" if zh else "Schematic section. The clues carry weight when several agree.", zh)
    c.add('<clipPath id="section"><rect x="36" y="128" width="648" height="262" rx="10"/></clipPath><g clip-path="url(#section)">')
    c.add(f'<rect x="36" y="128" width="648" height="262" fill="#eef1ea"/>')
    c.add(f'<path d="M36 252H684V390H36Z" fill="{EARTH}"/><path d="M36 330Q200 318 360 332T684 326V390H36Z" fill="#cbb084"/>')
    # Ghosted house above its postholes.
    c.add(f'<path d="M62 252V204L166 156L270 204V252" fill="none" stroke="{STONE_DARK}" stroke-width="2.4" stroke-dasharray="7 6" stroke-linejoin="round"/>')
    c.add(f'<path d="M36 252H684" stroke="{EARTH_DARK}" stroke-width="2"/><path d="M76 252H258" stroke="#5d4a31" stroke-width="7"/>')
    for x in (62, 166, 270):
        c.add(f'<path d="M{x - 9} 252V304Q{x} 312 {x + 9} 304V252Z" fill="#6d5637"/>')
    c.add(f'<path d="M314 252Q318 316 352 318Q386 316 390 252Z" fill="#a98b5c" stroke="{EARTH_DARK}" stroke-width="2"/>')
    for x, y in [(338, 306), (350, 309), (362, 306), (344, 298), (356, 298)]:
        c.add(f'<circle cx="{x}" cy="{y}" r="6" fill="#b9803f" stroke="#6b4a2f" stroke-width="1.4"/>')
    c.add(f'<path d="M412 252Q444 208 484 214Q516 220 526 252Z" fill="#8f8674" stroke="{EARTH_DARK}" stroke-width="2"/>')
    for d in ("M432 240l12 -6", "M458 226l10 6", "M480 238l12 -4", "M448 246l9 -4", "M498 246l10 -5"):
        c.add(f'<path d="{d}" stroke="{PAPER}" stroke-width="4" stroke-linecap="round"/>')
    for x, y in [(470, 246), (489, 226), (444, 226)]:
        c.add(f'<path d="M{x} {y}l9 -4l3 7l-9 3Z" fill="{RED}"/>')
    for y, w in ((302, 30), (278, 26), (252, 28)):
        c.add(f'<path d="M{564 - w} {y}Q{564} {y + 24} {564 + w} {y}Z" fill="#3f3a34"/><path d="M{564 - w} {y}Q{564} {y + 9} {564 + w} {y}" fill="{FIRE}" stroke="{RED}" stroke-width="1.6"/>')
    c.add(f'<path d="M604 252L610 320H672L676 252Z" fill="#b59a6c" stroke="{EARTH_DARK}" stroke-width="2"/>')
    c.add(f'<path d="M632 296Q646 290 658 298L644 311H662" fill="none" stroke="{PAPER}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M640 296L634 309" stroke="{PAPER}" stroke-width="3" stroke-linecap="round"/><circle cx="623" cy="300" r="7" fill="{PAPER}"/>')
    c.add("</g>")
    c.add(f'<rect x="36" y="128" width="648" height="262" rx="10" fill="none" stroke="{FRAME}"/>')
    items = ([
        ("活动面", "踩实、垫平，说明常有人走动", "短暂踩踏也会留下痕迹", (116, 232)),
        ("柱洞", "成排等距，说明立过房屋", "单独几个可能只是晾架", (166, 336)),
        ("储藏坑", "有人打算过些日子再来取", "坑也可能用于仪式或倒垃圾", (352, 344)),
        ("垃圾堆", "越厚越集中，停留越久", "多次短住也会累加", (470, 190)),
        ("重建", "新火塘压着旧火塘，认定此地", "两次之间可能隔了很久", (564, 344)),
        ("墓葬", "生者与此地有长久牵连", "也可能只为下葬而来", (641, 344)),
    ] if zh else [
        ("Living floor", "Trodden or levelled by frequent use", "A brief stay also leaves marks", (116, 232)),
        ("Postholes", "Regular rows show that a house stood here", "One or two may be a drying rack", (166, 336)),
        ("Storage pit", "Someone meant to come back for it", "Pits also held rubbish or offerings", (352, 344)),
        ("Rubbish", "Thicker, denser heaps: longer stays", "Many short visits also add up", (470, 190)),
        ("Rebuilding", "New hearth over old: a chosen spot", "Long gaps may lie between", (564, 344)),
        ("Graves", "A lasting tie between people and place", "People may come only to bury", (641, 344)),
    ])
    colors = (GREEN, OCHRE, BLUE, RED, OCHRE, BLUE)
    size = 15 if zh else 13.5
    for i, (head, shows, limit, (bx, by)) in enumerate(items):
        color = colors[i]
        c.add(f'<circle cx="{bx}" cy="{by}" r="13" fill="{color}" stroke="{PAPER}" stroke-width="2"/>')
        c.text(bx, by + 6, str(i + 1), 17, 700, PAPER, "middle")
        x, y = 36 + (i % 2) * 330, 402 + (i // 2) * 132
        c.box(x, y, 318, 122, fill=CARD, stroke=color)
        c.add(f'<circle cx="{x + 24}" cy="{y + 25}" r="13" fill="{color}"/>')
        c.text(x + 24, y + 31, str(i + 1), 17, 700, PAPER, "middle")
        c.text(x + 46, y + 32, head, 19, 700, color)
        c.paragraph(x + 14, y + 62, shows, 292, zh, size=size, max_lines=1)
        c.add(f'<path d="M{x + 14} {y + 74}H{x + 304}" stroke="{FRAME}" stroke-width="1.4"/>')
        w = c.text(x + 14, y + 100, "局限" if zh else "Limit", 14, 700, MUTED)
        c.paragraph(x + 24 + w, y + 100, limit, 270 - w, zh, size=size, fill=MUTED, max_lines=1)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 4
def paths(fonts, zh):
    c = base.Canvas(fonts, "paths", "三个地区的停留方式" if zh else "Ways of staying in three regions",
                    "北方、长江下游与华南的对照。" if zh else "The north, the lower Yangtze, and south China compared.")
    c.frame("三个地区，三种住法" if zh else "Three regions, three ways of staying",
            "距今约11,500至7,600年，只列已发表的遗迹" if zh else "About 11,500 to 7,600 years ago. Published features only.", zh)
    heads = [(GREEN, "北方" if zh else "The north"), (OCHRE, "长江下游" if zh else "Lower Yangtze"), (RED, "华南" if zh else "South China")]
    rows = ([
        ("地形", ["湖滨、河流阶地\n草原边缘", "盆地里的高台\n旁有支流和湿地", "石灰岩洞穴\n新海岸和岛屿"]),
        ("遗址", ["南庄头、东胡林\n李家沟、四台", "上山、小黄山\n桥头、井头山", "甑皮岩、奇和洞\n亮岛"]),
        ("住处", ["石块围成的窝棚\n半地穴房屋", "成排柱洞\n后有多间房屋", "天然洞穴\n奇和洞内盖房"]),
        ("遗存", ["石磨盘、陶器\n转年有石容器", "储藏坑、大口陶盆\n石磨盘", "陶器\n厚厚的螺壳层"]),
        ("墓葬", ["东胡林至少三座", "小黄山、桥头\n均有墓葬", "甑皮岩二十多座\n多为屈肢"]),
        ("停留", ["有的可能按季节来\n四台房屋成组", "聚落变大\n较晚挖出壕沟", "洞穴轮转使用\n走开后再回来"]),
        ("仍不清楚", ["四台几座房屋\n同时有人住", "是否全年居住\n桥头的用途", "奇和洞房屋的\n准确年代"]),
    ] if zh else [
        ("Terrain", ["Lakeshores, river terraces, steppe edge", "High basin terraces near wetland", "Limestone caves, new coast, islands"]),
        ("Sites", ["Nanzhuangtou, Donghulin, Lijiagou, Sitai", "Shangshan, Qiaotou, Xiaohuangshan, Jingtoushan", "Zengpiyan, Qihe Cave, Liangdao"]),
        ("Shelter", ["Hut ringed with stones; sunken floored houses", "Rows of postholes; later, joined rooms", "Natural caves; a house inside Qihe Cave"]),
        ("Remains", ["Grinding slabs, pots; stone vessels at Zhuannian", "Storage pits, wide basins, grinding slabs", "Pots and thick layers of shell"]),
        ("Graves", ["At least three at Donghulin", "At Xiaohuangshan and Qiaotou", "Over twenty at Zengpiyan, mostly flexed"]),
        ("Staying", ["Some perhaps seasonal; grouped houses at Sitai", "Settlements grow; ditches dug later", "Caves used in turn; people leave and return"]),
        ("Unclear", ["How many Sitai houses were in use at once", "Life there all year? Purpose of Qiaotou", "Exact date of the Qihe Cave house"]),
    ])
    left, w, gap = 104, 186, 11
    for i, (color, head) in enumerate(heads):
        x = left + i * (w + gap)
        c.box(x, 128, w, 44, fill=color, stroke=color, rx=8)
        c.centered(x, 128, w, 44, head, zh, size=19 if zh else 18, weight=700, fill=PAPER, max_lines=1)
    y = 181
    for j, (label, cells) in enumerate(rows):
        last = j == len(rows) - 1
        c.text(34, y + 49, label, (17 if len(label) == 2 else 15) if zh else 14, 700, MUTED, max_width=66)
        for i, text in enumerate(cells):
            color, bg = [(GREEN, GREEN_BG), (OCHRE, OCHRE_BG), (RED, RED_BG)][i]
            x = left + i * (w + gap)
            c.box(x, y, w, 85, fill=PAPER if last else CARD, stroke=MUTED if last else color, dash=last)
            c.centered(x, y, w, 85, text, zh, size=17 if zh else 15, fill=MUTED if last else INK, max_lines=3)
        y += 93
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 5
def chain(fonts, zh):
    c = base.Canvas(fonts, "chain", "从低地被淹到更久的停留" if zh else "From drowned lowlands to longer stays",
                    "全新世初期停留延长的因果关系，虚线为本期尚未发生的后续。" if zh else "How stays grew longer in the early Holocene; dashed lines mark what had not yet come about.")
    c.frame("怎样一步步住得更久" if zh else "How stays grew longer",
            "实线为本节讨论的过程，虚线为以后才出现的结果" if zh else "Solid: the process in this section. Dashed: what came later.", zh)
    size = 18 if zh else 16

    def node(x, y, w, h, text, color, bg, dash=False, weight=500, s=None):
        c.box(x, y, w, h, fill=bg, stroke=color, dash=dash)
        c.centered(x, y, w, h, text, zh, size=s or size, weight=weight, max_lines=4)

    def dashed(x1, y1, x2, y2):
        c.add(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{MUTED}" stroke-width="2.2" stroke-dasharray="6 5" stroke-linecap="round"/>')
        c.add(f'<path d="M{x2 - 6} {y2 - 8}L{x2} {y2}L{x2 + 6} {y2 - 8}" fill="none" stroke="{MUTED}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')

    node(130, 130, 460, 62, "海面上升，陆架被淹，河流与湖泊改道" if zh else "The sea rises, the shelf floods, rivers and lakes shift", BLUE, BLUE_BG, weight=700)
    node(36, 224, 316, 86, "河谷、湖滨和高台有水有食物\n值得再来" if zh else "Valleys, lakeshores, and terraces with water and food are worth returning to", GREEN, GREEN_BG)
    node(368, 224, 316, 86, "磨盘沉重，陶器易碎，坚果要储藏\n带不走" if zh else "Heavy slabs, fragile pots, and stored nuts are hard to carry away", OCHRE, OCHRE_BG)
    c.arrow(240, 196, 200, 218)
    node(130, 344, 460, 62, "整营搬走的代价升高" if zh else "Moving the whole camp costs more", RED, RED_BG, weight=700)
    c.arrow(200, 314, 260, 338)
    c.arrow(520, 314, 460, 338)
    node(130, 438, 460, 62, "多数人留守基地，小队外出增多" if zh else "Most stay at a base; more small parties go out", RED, RED_BG)
    c.arrow(360, 410, 360, 432)
    node(76, 532, 568, 66, "同一地点反复使用，堆起活动面、灰坑和墓葬\n有的地方盖房、挖壕沟" if zh else "The same spots, used again and again, gather floors, pits, and graves;\nsome gain houses and ditches", OCHRE, OCHRE_BG, s=None if zh else 15)
    c.arrow(360, 504, 360, 526)
    columns = ([(GREEN, GREEN_BG, "北方", "窝棚、墓地\n草原边的房屋"), (OCHRE, OCHRE_BG, "长江下游", "从小聚落\n到带壕沟的聚落"), (RED, RED_BG, "华南", "洞穴轮转\n新海岸")] if zh else
               [(GREEN, GREEN_BG, "The north", "Huts, graves, houses at the steppe edge"), (OCHRE, OCHRE_BG, "Lower Yangtze", "From small settlements to ones with ditches"), (RED, RED_BG, "South China", "Caves in rotation, a new coast")])
    for i, (color, bg, head, text) in enumerate(columns):
        x = 36 + i * 220
        c.box(x, 632, 208, 106, fill=bg, stroke=color)
        c.text(x + 104, 660, head, 18 if zh else 17, 700, color, "middle")
        c.centered(x, 668, 208, 66, text, zh, size=17 if zh else 15, max_lines=2)
        c.arrow(360 + (i - 1) * 180, 602, x + 104, 626)
    node(36, 776, 316, 68, "第五章：粟黍与稻的栽培" if zh else "Chapter 5:\ncultivation of millet and rice", MUTED, PAPER, dash=True)
    node(368, 776, 316, 68, "第六章：成熟的农业村落" if zh else "Chapter 6:\nmature farming villages", MUTED, PAPER, dash=True)
    dashed(194, 744, 194, 769)
    dashed(526, 744, 526, 769)
    c.save("zh" if zh else "en")


def main():
    fonts = plant.Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (site_map, mobility, traces, paths, chain):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
