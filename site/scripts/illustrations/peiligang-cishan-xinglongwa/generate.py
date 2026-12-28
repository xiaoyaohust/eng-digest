"""Render the five plates for the essay on Peiligang, Cishan, and Xinglongwa."""
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = spec_from_file_location("base", HERE.parent / "mixed-subsistence/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
plates = base.plates
plates.DESTINATION = SITE / "public/images/personal/peiligang-cishan-xinglongwa"
plates.HEIGHTS = {"map": 860, "science": 850, "settlement": 900, "kits": 860, "lineage": 800}

from_base = ("INK", "PAPER", "MUTED", "RULE", "RUST", "MOSS", "WATER", "PLUM", "TINTS", "path", "dot", "plate")
globals().update({name: getattr(base, name) for name in from_base})
CREAM, EARTH, STREAM = "#fbf7ec", "#a58c64", "#7fa9ad"
# One color per culture throughout: Peiligang, Cishan, Xinglongwa.
CULTURES = ((MOSS, TINTS[1]), (RUST, TINTS[0]), (WATER, TINTS[2]))


def dashed(c, d, color, width=3.5):
    c.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="9 8" '
          'stroke-linecap="round" stroke-linejoin="round"/>')


def region_map(fonts, zh):
    c = plate(fonts, "map", zh, ("三支文化与山前通道", "Three cultures, two corridors"),
              ("现代河流与海岸线作方位参照", "Modern rivers and coastlines for orientation"))
    c.box(34, 136, 652, 556, "#d9e9e9", RULE, 10)
    c.add('<clipPath id="map-window"><rect x="35" y="137" width="650" height="554" rx="9"/></clipPath><g clip-path="url(#map-window)">')

    def project(lon, lat):
        return 34 + (lon - 106.5) * 36.2, 136 + (44.6 - lat) * 45.5

    def line(coords, closed=False):
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in (project(*pair) for pair in coords)) + ("Z" if closed else "")

    data = json.loads(plates.GEOGRAPHY.read_text())
    for land in data["land"]:
        path(c, line(land, True), "#9a8d73", "#ece4d0", 1.5)
    areas = (((113.8, 34.3), 74, 50, "#bdd0ab"), ((114.5, 36.6), 36, 44, "#e4b79f"), ((120.0, 42.4), 112, 54, "#a9cbd0"))
    for (lon, lat), rx, ry, color in areas:
        x, y = project(lon, lat)
        c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx}" ry="{ry}" fill="{color}" opacity=".85"/>')
    for river in data["rivers"]:
        if river["name"] == "Yellow":
            for segment in river["lines"]:
                path(c, line(segment), "#679ca6", width=3)
    ridges = ([(112.75, 35.6), (113.05, 36.2), (113.15, 36.8), (113.3, 37.4), (113.55, 38.0), (113.85, 38.6), (114.35, 39.2), (114.9, 39.8)],
              [(116.0, 40.6), (116.8, 40.75), (117.6, 40.65), (118.4, 40.6), (119.2, 40.5)], [(112.75, 34.45)])
    for ridge in ridges:
        for lon, lat in ridge:
            x, y = project(lon, lat)
            path(c, f"M{x - 13:.1f} {y + 9:.1f}L{x:.1f} {y - 11:.1f}L{x + 13:.1f} {y + 9:.1f}", "#7a6748", "#cdbd97", 2.5)
    route = [(114.05, 34.95), (114.55, 35.8), (114.75, 36.9), (114.95, 38.0), (115.55, 39.0), (116.3, 39.9),
             (117.6, 40.2), (118.15, 41.1), (119.0, 41.8), (120.3, 42.15)]
    dashed(c, line(route), PLUM, 5)

    def label(lon, lat, cn, en, color, dx=0, dy=0, size=26, anchor="start", tint=PAPER):
        x, y = project(lon, lat)
        text = cn if zh else en
        width = fonts.width(text, size, 700)
        left = x + dx - (0 if anchor == "start" else width if anchor == "end" else width / 2)
        if tint:
            c.box(left - 6, y + dy - size + 2, width + 12, size + 8, tint, tint, 6)
        c.text(left, y + dy, text, size, 700, color)

    label(114.0, 39.6, "太行山", "Taihang", "#5f4f34", 0, -4, 23, "end", None)
    label(116.3, 41.2, "燕山", "Yan Mts", "#5f4f34", 0, 0, 23, "middle", None)
    label(113.25, 34.5, "嵩山", "Mt Song", "#5f4f34", 0, 38, 23, "end", None)
    sites = [((113.7, 34.5), "裴李岗", "Peiligang", MOSS, 18, 18), ((114.1, 36.6), "磁山", "Cishan", RUST, 46, 10),
             ((120.9, 42.3), "兴隆洼", "Xinglongwa", WATER, -20, -24)]
    for (lon, lat), cn, en, color, dx, dy in sites:
        x, y = project(lon, lat)
        dot(c, x, y, 10, color, PAPER)
        label(lon, lat, cn, en, color, dx, dy, 28, "start" if dx > 0 else "middle")
    minor = [((115.4, 39.3), "北福地", "Beifudi", 32, 24), ((113.6, 33.6), "贾湖", "Jiahu", 16, 14),
             ((109.7, 34.5), "老官台", "Laoguantai", -100, 38), ((118.3, 36.8), "后李", "Houli", 14, 8)]
    for (lon, lat), cn, en, dx, dy in minor:
        x, y = project(lon, lat)
        dot(c, x, y, 7, MUTED, PAPER)
        label(lon, lat, cn, en, MUTED, dx, dy, 23, "start", PAPER if en == "Beifudi" else None)
    label(110.3, 39.0, "黄河", "Yellow R", "#47808b", -14, 0, 21, "end", None)
    c.text(652, 172, "北" if zh else "N", 22, 700, INK, "middle")
    c.arrow(652, 208, 652, 181, INK)
    c.add("</g>")
    x, y = 54, 726
    path(c, f"M{x - 10} {y + 9}L{x + 3} {y - 11}L{x + 16} {y + 9}", "#7a6748", "#cdbd97", 2.5)
    c.text(x + 30, y + 8, "主要山地" if zh else "Main ranges", 23, 500, INK)
    dashed(c, f"M{x + 296} {y}h42", PLUM, 5)
    c.text(x + 352, y + 8, "可能的来往方向" if zh else "Possible contact", 23, 500, INK, max_width=275)
    rows = (("直线距离", "裴李岗至磁山约 240 千米"), ("", "磁山至兴隆洼约 850 千米")) if zh else (
        ("Direct distance", "Peiligang to Cishan, 240 km"), ("", "Cishan to Xinglongwa, 850 km"))
    for i, (head, value) in enumerate(rows):
        c.text(44, y + 52 + i * 38, head, 23, 700, MUTED)
        c.text(240, y + 52 + i * 38, value, 23, 500, INK, max_width=440)
    c.save("zh" if zh else "en")


def pit(c, x, y, w, h, color, fill, grain):
    """A pit in section, with grain filling the given share of its depth."""
    c.box(x, y, w, h, fill, color, 2)
    if grain:
        c.box(x + 2, y + h * (1 - grain), w - 4, h * grain - 2, "#d6a24c", "#d6a24c", 1)


def science(fonts, zh):
    c = plate(fonts, "science", zh, ("检测改了哪些说法", "What testing changed"),
              ("石磨盘与粮坑", "Grinding slabs and grain pits"))
    c.box(34, 136, 652, 336, TINTS[1], TINTS[1], 9)
    c.text(54, 177, "裴李岗的磨盘碰过什么" if zh else "What Peiligang slabs touched", 28, 700, MOSS, max_width=610)
    c.text(54, 210, "八块磨盘，一千多颗淀粉粒" if zh else "Eight slabs, over 1,000 starch grains", 23, 500, INK, max_width=610)
    bars = [("橡子", "Acorns", 46.3), ("小麦族野草", "Wheat tribe", 24.3), ("粟黍、薏苡类", "Millets, Job's tears", 12.1), ("块根块茎", "Roots, tubers", .4)]
    for i, (cn, en, value) in enumerate(bars):
        y = 232 + i * 47
        c.text(54, y + 25, cn if zh else en, 23, 500, INK, max_width=205)
        width = value * 6.6
        c.box(270, y, width, 34, MOSS if i == 0 else "#87a27c", "none", 3)
        c.text(270 + width + 10, y + 26, f"{value}%", 24, 700, INK)
    c.text(54, 452, "颗粒数的比例，不是饭量的比例" if zh else "Shares of the grain count, not of meals", 23, 700, MOSS, max_width=610)

    c.text(36, 516, "磁山的 88 座粮坑" if zh else "The 88 grain pits at Cishan", 28, 700, RUST, max_width=640)
    for i in range(2):
        c.box(34 + i * 332, 534, 320, 292, TINTS[0], TINTS[0], 9)
    c.text(52, 572, "旧算法：一次加总" if zh else "Older: add them all", 25, 700, RUST, max_width=285)
    for row in range(2):
        for column in range(8):
            pit(c, 54 + column * 35.5, 592 + row * 74, 27, 62, "#7f5a3c", CREAM, .68)
    c.text(52, 772, "合计约 50 吨" if zh else "About 50 tonnes", 25, 700, INK, max_width=285)
    c.text(52, 806, "像是同时装满" if zh else "as if all full at once", 23, 500, INK, max_width=285)
    c.text(384, 572, "新读法：逐代累积" if zh else "Newer: over generations", 25, 700, RUST, max_width=285)
    # Each row is a later moment: a few pits in use, the older ones abandoned.
    for row in range(4):
        y = 590 + row * 38
        for column in range(8):
            if column // 2 > row:
                continue
            active = column // 2 == row
            pit(c, 386 + column * 35.5, y, 27, 31, "#7f5a3c" if active else "#c2ab93", CREAM if active else "#dccab8", .6 if active else 0)
    c.text(384, 772, "前后五六百年" if zh else "Five or six centuries", 25, 700, INK, max_width=285)
    c.text(384, 806, "每座约用两三年" if zh else "two or three years each", 23, 500, INK, max_width=285)
    c.save("zh" if zh else "en")


def hut(c, x, y, size, color, round_plan=False, hearth=True):
    if round_plan:
        dot(c, x, y, size / 2, CREAM, color)
    else:
        c.box(x - size / 2, y - size / 2, size, size, CREAM, color, 3)
    if hearth:
        dot(c, x, y, max(2.5, size * .12), RUST)


def burial(c, x, y, color=INK, w=8, h=17):
    c.box(x - w / 2, y - h / 2, w, h, PLUM, color, 3)


def settlement(fonts, zh):
    c = plate(fonts, "settlement", zh, ("房屋、粮食、死者在哪里", "Houses, grain, and the dead"),
              ("平面示意，三幅比例不同", "Schematic plans at different scales"))
    texts = [
        ("裴李岗", ["住处与墓地分开", "墓成片，头多朝南", "目前未见壕沟"], "Peiligang", ["Graves kept apart", "Heads mostly south", "No ditch found yet"]),
        ("磁山", ["深窖布满台地", "房址发现很少", "墓葬资料很少"], "Cishan", ["Pits fill the terrace", "Few houses found", "Few burials known"]),
        ("兴隆洼", ["壕沟内房屋成排", "中部两座大屋", "少数人葬在屋内"], "Xinglongwa", ["Rows inside a ditch", "Two large houses", "A few indoor graves"]),
    ]
    for i, (cn, cn_rows, en, en_rows) in enumerate(texts):
        y, (color, tint) = 136 + i * 236, CULTURES[i]
        c.box(34, y, 652, 226, tint, tint, 9)
        c.text(446, y + 56, cn if zh else en, 31, 700, color, max_width=225)
        for j, row in enumerate(cn_rows if zh else en_rows):
            c.text(446, y + 102 + j * 40, row, 24 if zh else 22, 500, INK, max_width=228)
    # Peiligang: river bend, living area with pits, separate cemetery.
    y = 136
    path(c, f"M46 {y + 40}C70 {y + 110} 58 {y + 178} 130 {y + 204}S330 {y + 200} 424 {y + 212}", STREAM, width=13)
    for x, dy in ((262, 48), (312, 40), (364, 56), (286, 92), (340, 102), (390, 98), (264, 138), (318, 150)):
        hut(c, x, y + dy, 25, MOSS, True)
    for x, dy in ((288, 62), (338, 70), (312, 118), (370, 132), (292, 160), (356, 158), (402, 134)):
        dot(c, x, y + dy, 5, EARTH, INK)
    for row in range(4):
        for column in range(6):
            burial(c, 104 + column * 19 + (row % 2) * 5, y + 52 + row * 32)
    # Cishan: terrace edge above the river, dense square pits, two houses.
    y = 372
    path(c, f"M46 {y + 206}C130 {y + 188} 250 {y + 214} 424 {y + 196}", STREAM, width=13)
    path(c, f"M46 {y + 180}C130 {y + 164} 250 {y + 188} 424 {y + 172}", EARTH, width=4)
    houses = ((118, 66), (330, 118))
    for row in range(6):
        for column in range(16):
            x, dy = 62 + column * 23 + (row % 2) * 8, 26 + row * 25
            if any(abs(x - hx) < 27 and abs(dy - hy) < 27 for hx, hy in houses):
                continue
            c.box(x - 4, y + dy - 7, 8, 14, "#d6a24c" if (row * 5 + column * 3) % 4 == 0 else "#8a6a4a", "#5f4630", 1)
    for hx, hy in houses:
        hut(c, hx, y + hy, 30, RUST, True)
    # Xinglongwa: oval ditch, eight rows running northwest to southeast, entrance at the northwest.
    y = 608
    cx, cy, rx, ry = 234, y + 113, 184, 100
    points = [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a))) for a in range(-138, 211, 6)]
    path(c, "M" + "L".join(f"{px:.1f} {py:.1f}" for px, py in points), EARTH, width=9)
    slope = math.radians(28)
    along, across = (math.cos(slope), math.sin(slope)), (math.sin(slope), -math.cos(slope))
    large = {(3, 0), (4, 0)}
    for row in range(8):
        for step in range(-8, 9):
            u, v = step * 25, (row - 3.5) * 25
            px, py = cx + along[0] * u + across[0] * v, cy + along[1] * u + across[1] * v
            if ((px - cx) / (rx - 22)) ** 2 + ((py - cy) / (ry - 20)) ** 2 > 1:
                continue
            if row in (3, 4) and step in (-1, 1):
                continue
            size = 23 if (row, step) in large else 14
            c.add(f'<g transform="rotate(28 {px:.1f} {py:.1f})">')
            grave = (row, step) in ((2, -2), (5, 2), (4, 4))
            hut(c, px, py, size + 3 if grave else size, WATER, hearth=not grave)
            if grave:
                burial(c, px, py, PLUM, 6, 11)
            c.add("</g>")
    legend = [("grave", "墓葬", "Grave"), ("pit", "窖穴", "Pit"), ("hut", "房屋", "House"), ("ditch", "壕沟", "Ditch"), ("river", "河流", "River")]
    for j, (kind, cn, en) in enumerate(legend):
        x, yy = 58 + j * 130, 866
        if kind == "grave":
            burial(c, x, yy)
        elif kind == "pit":
            c.box(x - 5, yy - 8, 10, 16, "#8a6a4a", "#5f4630", 1)
        elif kind == "hut":
            hut(c, x, yy, 19, INK)
        else:
            path(c, f"M{x - 10} {yy}h22", EARTH if kind == "ditch" else STREAM, width=9 if kind == "ditch" else 12)
        c.text(x + (20 if kind in ("grave", "pit", "hut") else 28), yy + 8, cn if zh else en, 22, 500, INK)
    c.save("zh" if zh else "en")


def zigzag(x, y, width, rows, step=8):
    """Bands of zigzag impressions across a jar wall."""
    return "".join(f"M{x} {y + r * 13}" + "".join(f"l{step / 2} {-7 if k % 2 else 7}" for k in range(int(width / step * 2))) for r in range(rows))


OBJECTS = {
    # Each drawing fits a box 120 wide and 104 tall.
    "slab": ("M8 50Q10 38 24 38H98Q112 38 112 50Q112 60 98 60H24Q8 60 8 50ZM24 60L28 80H38L40 60M80 60L82 80H92L96 60",
             "M26 22Q26 14 34 14H88Q96 14 96 22T88 30H34Q26 30 26 22Z"),
    "sickle": ("M10 66Q34 24 84 18Q104 16 112 24Q104 40 78 48Q42 58 24 82Q10 82 10 66Z",
               "M30 76l7-1 1-7 7-1 2-7 8 0 3-6 8 0 4-5 8 0 4-5 8-1 4-6 8-2"),
    "jar": ("M44 8H76L72 28Q100 40 98 68Q94 98 60 98Q26 98 22 68Q20 40 48 28Z", "M34 36Q18 34 22 50M86 36Q102 34 98 50M48 28H72"),
    "bowl": ("M14 26H106Q102 66 60 70Q18 66 14 26ZM32 62L26 96H36L46 68M88 62L94 96H84L74 68M56 70L57 92H64L65 70", "M18 36H102"),
    "yu": ("M28 6H92L88 58H32Z", "M30 20H90M20 98L24 66Q26 56 42 60L38 70Q32 72 32 98ZM100 98L96 66Q94 56 78 60L82 70Q88 72 88 98ZM54 98L56 68Q60 60 66 68L68 98Z"),
    "plain": ("M8 56Q10 42 26 42H96Q112 42 112 56Q112 72 96 72H26Q8 72 8 56Z", "M26 24Q26 16 34 16H88Q96 16 96 24T88 32H34Q26 32 26 24Z"),
    "deep": ("M26 8H94L88 30Q92 62 78 96H42Q28 62 32 30Z", "M30 20H90M38 40l8 10m4-12 8 12m4-12 8 12m2-12 8 12M40 62l8 10m4-12 8 12m4-12 8 12"),
    "spade": ("M42 6Q60 0 78 6L84 66Q82 98 60 100Q38 98 36 66Z", "M44 78Q60 88 76 78"),
    "cylinder": ("M26 6H94L84 98H36Z", "M28 16H92M29 24H91" + zigzag(34, 40, 52, 4)),
    "ring": ("M60 10A42 42 0 1 1 52 11L56 37A16 16 0 1 0 60 36Z", ""),
    "pendant": ("M46 14Q60 4 74 14L78 66Q78 98 60 100Q42 98 42 66Z", "M57 20a3 3 0 1 0 6 0a3 3 0 1 0 -6 0M50 44Q60 40 70 44V80Q60 90 50 80Z"),
    "knife": ("M8 74Q40 40 108 22L112 34Q60 52 18 86Q8 86 8 74Z", "M30 78L38 86 48 70M48 70L56 78 66 61M66 61L74 69 84 53M84 53L92 61 102 46"),
}


def kits(fonts, zh):
    c = plate(fonts, "kits", zh, ("三套家当", "Three household kits"),
              ("代表器物示意，大小不成比例", "Representative objects, not to scale"))
    rows = [
        ("裴李岗", "Peiligang", "嵩山东麓", "East of Mount Song", "#d8c39b",
         [("slab", "四足磨盘", "Footed slab"), ("sickle", "锯齿石镰", "Toothed sickle"), ("jar", "双耳壶", "Lugged jar"), ("bowl", "三足钵", "Tripod bowl")]),
        ("磁山", "Cishan", "太行山东麓", "Eastern Taihang", "#cf9f7c",
         [("yu", "陶盂与支脚", "Yu on supports"), ("plain", "磨盘磨棒", "Slab, roller"), ("deep", "深腹罐", "Deep jar"), ("spade", "石铲", "Stone spade")]),
        ("兴隆洼", "Xinglongwa", "燕山以北", "North of the Yan Mts", "#b9a68a",
         [("cylinder", "筒形罐", "Cylinder jar"), ("ring", "玉玦", "Jade slit ring"), ("pendant", "玉匕形器", "Jade pendant"), ("knife", "细石器刀", "Bladelet knife")]),
    ]
    for i, (cn, en, cn_place, en_place, clay, items) in enumerate(rows):
        y, (color, tint) = 136 + i * 238, CULTURES[i]
        c.box(34, y, 652, 228, tint, tint, 9)
        name = cn if zh else en
        c.text(54, y + 43, name, 31, 700, color)
        c.text(54 + fonts.width(name, 31, 700) + 18, y + 42, cn_place if zh else en_place, 23, 500, INK)
        for j, (kind, cn_label, en_label) in enumerate(items):
            x = 40 + j * 161
            fill = {"slab": "#c9b79a", "plain": "#c9b79a", "sickle": "#b8b3a2", "spade": "#b8b3a2", "ring": "#b9cfae",
                    "pendant": "#b9cfae", "knife": "#e2d5b5"}.get(kind, clay)
            body, detail = OBJECTS[kind]
            c.add(f'<g transform="translate({x + 20} {y + 64})">')
            path(c, body, INK, fill, 3)
            if detail:
                solid = kind in ("slab", "plain", "yu", "knife")
                path(c, detail, INK, {"yu": "#b98058", "knife": "#8f8a78"}.get(kind, fill) if solid else "none", 2.5)
            c.add("</g>")
            c.text(x + 80, y + 206, cn_label if zh else en_label, 23 if zh else 21, 700, INK, "middle", max_width=157)
    c.save("zh" if zh else "en")


def lineage(fonts, zh):
    c = plate(fonts, "lineage", zh, ("早期区域文化的去向", "Where the early cultures led"),
              ("自上而下由早到晚，年代为 cal BP", "Earlier at the top, dates in cal BP"))

    def node(x, y, w, h, cn, en, color, tint, size=26, dark=False, dash=False):
        if dash:
            c.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{PAPER}" stroke="{color}" stroke-width="2.5" stroke-dasharray="7 6"/>')
        else:
            c.box(x, y, w, h, color if dark else tint, color if dark else tint, 9)
        c.centered(x, y, w, h, cn if zh else en, zh, size=size, weight=700, fill=PAPER if dark else color)

    node(192, 142, 164, 54, "贾湖，见下节", "Jiahu, next", MUTED, PAPER, 22, dash=True)
    node(444, 142, 160, 54, "北福地", "Beifudi", PLUM, TINTS[3], 24)
    dashed(c, "M276 204V246", MUTED)
    dashed(c, "M476 204L450 246", PLUM)
    dashed(c, "M574 204L600 246", PLUM)
    top = [("老官台\n渭河流域", "Laoguantai\nWei valley", INK, "#e6e2d0"), ("裴李岗\n嵩山东麓", "Peiligang\nMount Song", *CULTURES[0]),
           ("磁山\n太行山东麓", "Cishan\nTaihang", *CULTURES[1]), ("兴隆洼\n燕山以北", "Xinglongwa\nYan Mts", *CULTURES[2])]
    for i, (cn, en, color, tint) in enumerate(top):
        node(34 + i * 167, 254, 151, 92, cn, en, color, tint, 25 if zh else 22)
    for x1, x2 in ((109, 170), (276, 276), (443, 382)):
        c.arrow(x1, 354, x2, 428, MUTED)
    c.arrow(610, 354, 610, 408, MUTED)
    node(34, 438, 484, 92, "仰韶文化\n约 7000 起，黄河中游", "Yangshao culture\nfrom about 7000, middle Yellow River", RUST, RUST, 27 if zh else 24, True)
    node(535, 418, 151, 92, "赵宝沟", "Zhaobaogou", WATER, TINTS[2], 25 if zh else 20)
    c.arrow(610, 518, 610, 582, MUTED)
    node(362, 592, 324, 92, "红山文化\n约 6500 起，西辽河", "Hongshan culture\nfrom about 6500, West Liao", WATER, WATER, 27 if zh else 23, True)
    dashed(c, "M276 538V638H342", RUST, 4)
    path(c, "M332 628L345 638L332 648", RUST, width=4)
    c.text(258, 594, "南来因素" if zh else "Southern input", 23, 700, RUST, "end", max_width=220)
    c.text(258, 626, "石刀、部分人群" if zh else "knives, some people", 22, 500, INK, "end", max_width=222)
    path(c, "M48 738H98", MUTED, width=4)
    path(c, "M89 730L99 738L89 746", MUTED, width=4)
    c.text(114, 746, "较多认可的承接" if zh else "Widely accepted", 23, 500, INK, max_width=220)
    dashed(c, "M366 738H416", MUTED, 4)
    c.text(432, 746, "影响或待定的联系" if zh else "Influence or debated", 23, 500, INK, max_width=250)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    fonts = base.Fonts()
    for figure in (region_map, science, settlement, kits, lineage):
        for chinese in (True, False):
            figure(fonts, chinese)
