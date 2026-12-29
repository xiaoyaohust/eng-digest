"""Render the five plates for the essay on Jiahu."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = spec_from_file_location("base", HERE.parent / "mixed-subsistence/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
plates = base.plates
plates.DESTINATION = SITE / "public/images/personal/jiahu"
plates.HEIGHTS = {"map": 860, "village": 900, "food": 880, "finds": 1000, "course": 900}

from_base = ("INK", "PAPER", "MUTED", "RULE", "RUST", "MOSS", "WATER", "PLUM", "TINTS", "path", "dot", "plate", "icon")
globals().update({name: getattr(base, name) for name in from_base})
CREAM, EARTH, STREAM, BONE = "#fbf7ec", "#a58c64", "#7fa9ad", "#f3e6c4"
# One color per phase throughout.
PHASES = ((MOSS, TINTS[1]), (RUST, TINTS[0]), (WATER, TINTS[2]))


def dashed(c, d, color, width=3.5):
    c.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="9 8" '
          'stroke-linecap="round" stroke-linejoin="round"/>')


def reeds(c, x, y, count=3, height=26):
    for i in range(count):
        path(c, f"M{x + i * 8} {y}q{2 - i * 2} {-height * .6:.0f} {5 - i * 4} {-height}", MOSS, width=2.5)


def rice(c, x, y):
    path(c, f"M{x} {y}q1 -14 5 -22q5 -3 8 3M{x} {y}q-1 -12 -6 -19M{x} {y}v-20", "#6f8f3f", width=2.5)


def tree(c, x, y, size=1.0):
    path(c, f"M{x} {y}v{-20 * size}", "#6b5337", width=4)
    dot(c, x, y - 34 * size, 19 * size, "#8aa57a", MOSS)


def house(c, x, y, size=26, color=INK):
    """A low hut with a conical roof."""
    half = size / 2
    path(c, f"M{x - half * .8:.1f} {y}V{y - half * .5:.1f}H{x + half * .8:.1f}V{y}Z", color, CREAM, 2)
    path(c, f"M{x - half * 1.15:.1f} {y - half * .45:.1f}L{x} {y - half * 1.5:.1f}L{x + half * 1.15:.1f} {y - half * .45:.1f}Z", color, "#c9a66b", 2)


def grave(c, x, y, w=8, h=17):
    c.box(x - w / 2, y - h / 2, w, h, PLUM, INK, 3)


def kiln(c, x, y):
    path(c, f"M{x - 12} {y + 8}V{y - 2}Q{x} {y - 18} {x + 12} {y - 2}V{y + 8}Z", "#6e3a26", "#d07a4c", 2.5)
    path(c, f"M{x - 4} {y + 8}V{y + 1}H{x + 4}V{y + 8}", "#6e3a26", "#4a2a1e", 2)


def site_map(fonts, zh):
    c = plate(fonts, "map", zh, ("贾湖：水边的土岗", "Jiahu: a rise beside the water"),
              ("位置与村边地形", "Location and local terrain"))
    c.box(34, 136, 652, 412, "#d9e9e9", RULE, 10)
    c.add('<clipPath id="map-window"><rect x="35" y="137" width="650" height="410" rx="9"/></clipPath><g clip-path="url(#map-window)">')

    def project(lon, lat):
        return 34 + (lon - 109) * 45.6, 136 + (36.75 - lat) * 54.4

    def line(coords, closed=False):
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in (project(*pair) for pair in coords)) + ("Z" if closed else "")

    data = json.loads(plates.GEOGRAPHY.read_text())
    for land in data["land"]:
        path(c, line(land, True), "#9a8d73", "#ece4d0", 1.5)
    band = [(108.8, 34.1), (112, 34.3), (115, 34.5), (118, 34.9), (119.3, 34.9), (120.3, 34.1), (120.9, 32.9),
            (118, 32.7), (115, 32.2), (112, 32.2), (108.8, 32.3)]
    c.add(f'<path d="{line(band, True)}" fill="#b9cf94" opacity=".6"/>')
    for river in data["rivers"]:
        for segment in river["lines"]:
            path(c, line(segment), "#679ca6", width=3.5)
    huai = [(113.4, 32.4), (114.1, 32.25), (115.0, 32.4), (115.9, 32.5), (116.5, 32.62), (117.3, 32.95), (118.0, 33.1), (118.6, 33.2)]
    ying = [(112.5, 33.78), (113.2, 33.75), (113.9, 33.68), (114.6, 33.6), (115.2, 33.3), (115.8, 32.9), (116.45, 32.6)]
    path(c, line(huai), "#679ca6", width=3.5)
    path(c, line(ying), "#679ca6", width=2.8)
    for lon, lat in ((112.0, 33.75), (112.45, 33.45), (112.75, 34.5)):
        x, y = project(lon, lat)
        path(c, f"M{x - 13:.1f} {y + 9:.1f}L{x:.1f} {y - 11:.1f}L{x + 13:.1f} {y + 9:.1f}", "#7a6748", "#cdbd97", 2.5)

    def label(lon, lat, cn, en, color, dx=0, dy=0, size=24, anchor="start"):
        x, y = project(lon, lat)
        c.text(x + dx, y + dy, cn if zh else en, size, 700, color, anchor)

    label(111.75, 33.6, "伏牛山", "Funiu Mts", "#5f4f34", -10, 4, 22, "end")
    label(109.2, 32.42, "南北过渡带", "Transition zone", "#5d7436", 0, 0, 22)
    label(110.9, 35.75, "黄河", "Yellow R", "#3f7682", 0, 0, 22)
    label(117.45, 32.62, "淮河", "Huai R", "#3f7682", 0, 12, 22)
    label(114.75, 33.75, "沙颍河", "Sha and Ying R", "#3f7682", 0, -2, 22)
    label(112.9, 30.95, "长江", "Yangtze R", "#3f7682", 0, 0, 22)
    for (lon, lat), cn, en, color, dx, dy, anchor in (
            ((113.67, 34.45), "裴李岗", "Peiligang", MUTED, 15, -2, "start"),
            ((117.1, 36.0), "大汶口", "Dawenkou", MUTED, 15, 8, "start"),
            ((119.97, 29.45), "上山", "Shangshan", MUTED, -15, 8, "end")):
        x, y = project(lon, lat)
        dot(c, x, y, 7, color, PAPER)
        label(lon, lat, cn, en, color, dx, dy, 23, anchor)
    x, y = project(113.67, 33.62)
    dot(c, x, y, 11, RUST, PAPER)
    label(113.67, 33.62, "贾湖", "Jiahu", RUST, -4, 44, 31, "middle")
    c.text(652, 172, "北" if zh else "N", 22, 700, INK, "middle")
    c.arrow(652, 208, 652, 181, INK)
    c.add("</g>")

    c.text(36, 592, "由西向东走一趟" if zh else "A walk from west to east", 28, 700, INK, max_width=640)
    c.box(34, 608, 652, 220, "#eef1e2", RULE, 9)
    c.add('<clipPath id="walk"><rect x="35" y="609" width="650" height="218" rx="8"/></clipPath><g clip-path="url(#walk)">')
    c.add(f'<path d="M430 752H690V830H430Z" fill="#bcd7da"/>')
    path(c, "M34 716Q80 690 120 712Q170 738 210 728Q238 700 268 696H366Q396 700 414 732Q450 752 486 762Q530 774 560 768Q600 796 690 800V840H34Z", "#8a7450", "#d8c49a", 3)
    for tx, ty, ts in ((58, 706, 1), (96, 704, 1.15), (136, 719, .95), (178, 732, .85)):
        tree(c, tx, ty, ts)
    for hx in (284, 316, 348):
        house(c, hx, 696, 30)
    for rx in range(408, 474, 13):
        rice(c, rx, 733 + (rx - 408) * .38)
    for rx in (498, 530, 562):
        reeds(c, rx, 768, 3, 34)
    path(c, "M610 776q8 -8 20 -1l8 -5v12l-8 -5q-12 8 -20 -1ZM646 789q7 -7 17 -1l7 -4v10l-7 -4q-10 7 -17 -1Z", WATER, "#e9f3f2", 2)
    c.add("</g>")
    zones = (("林地丘陵", "Woods, hills", 118), ("土岗村庄", "Village", 316), ("稻田", "Rice", 440), ("沼泽", "Marsh", 536), ("水面", "Water", 634))
    for cn, en, zx in zones:
        c.text(zx, 638, cn if zh else en, 22, 700, INK, "middle")
    c.save("zh" if zh else "en")


def village(fonts, zh):
    c = plate(fonts, "village", zh, ("一座村庄，三个时期", "One village, three phases"),
              ("平面示意，年代为 cal BP", "Schematic plans, dates in cal BP"))
    rows = [
        ("第一期", "Phase I", "9000 至 8500", "9000 to 8500", ["房屋散成五簇", "死者葬在屋旁", "几乎没有外来者"], ["Five house clusters", "Graves by houses", "Hardly any outsiders"]),
        ("第二期", "Phase II", "8500 至 8000", "8500 to 8000", ["墓地集中成片", "各对一群房屋", "外来者增多"], ["Separate cemeteries", "each facing houses", "More outsiders"]),
        ("第三期", "Phase III", "8000 至 7500", "8000 to 7500", ["分区延续", "墓葬仍多", "末期村庄废弃"], ["Zones continue", "Still many graves", "Abandoned at the end"]),
    ]
    clusters = [
        [((84, 60), (112, 50), (100, 86)), ((190, 48), (218, 62), (196, 84)), ((306, 60), (334, 50), (322, 86)), ((128, 146), (156, 160), (128, 178)), ((258, 142), (286, 154), (262, 176))],
        [((84, 58), (112, 48), (106, 84), (78, 92)), ((196, 46), (224, 58), (202, 80), (232, 88)), ((312, 58), (340, 48), (336, 84), (308, 92))],
        [((92, 58), (120, 50), (110, 86)), ((206, 48), (234, 60), (212, 84), (240, 90)), ((316, 58), (342, 72))],
    ]
    for i, (cn, en, cn_date, en_date, cn_rows, en_rows) in enumerate(rows):
        y, (color, tint) = 136 + i * 236, PHASES[i]
        c.box(34, y, 652, 226, tint, tint, 9)
        c.text(446, y + 48, cn if zh else en, 31, 700, color, max_width=225)
        c.text(446, y + 80, cn_date if zh else en_date, 23, 700, INK, max_width=225)
        for j, row in enumerate(cn_rows if zh else en_rows):
            c.text(446, y + 122 + j * 36, row, 24 if zh else 22, 500, INK, max_width=230)
        # Low ground and open water lie on the east side of every plan.
        c.add(f'<path d="M412 {y + 8}Q384 {y + 70} 404 {y + 120}T392 {y + 218}H430V{y + 8}Z" fill="#a9cbd0"/>')
        for ry in (62, 124, 186):
            reeds(c, 392, y + ry, 2, 20)
        if i:
            dashed(c, f"M56 {y + 26}Q44 {y + 120} 58 {y + 206}Q200 {y + 220} 372 {y + 208}", EARTH, 6)
        for cluster in clusters[i]:
            for hx, hy in cluster:
                house(c, hx, y + hy, 25, color)
        if i == 0:
            for gx, gy in ((62, 74), (128, 84), (132, 66), (72, 100), (170, 64), (240, 80), (222, 92), (174, 92), (288, 80), (352, 74), (346, 92), (108, 154), (150, 184), (176, 152), (240, 160), (306, 148), (286, 180)):
                grave(c, gx, y + gy)
            kiln(c, 212, y + 128)
            kiln(c, 346, y + 142)
        else:
            columns = (6, 6, 5) if i == 1 else (5, 5, 4)
            for k, left in enumerate((76, 192, 306)):
                for row in range(3):
                    for column in range(columns[k]):
                        grave(c, left + column * 14 + (row % 2) * 4, y + 134 + row * 24)
            kiln(c, 158, y + 74)
            kiln(c, 274, y + 74)
    legend = (("house", "房屋", "House"), ("grave", "墓葬", "Grave"), ("kiln", "陶窑", "Kiln"), ("ditch", "壕沟", "Ditch"), ("water", "水面", "Water"))
    for j, (kind, cn, en) in enumerate(legend):
        x, y = 58 + j * 130, 864
        if kind == "house":
            house(c, x, y + 8, 24)
        elif kind == "grave":
            grave(c, x, y)
        elif kind == "kiln":
            kiln(c, x, y + 1)
        elif kind == "ditch":
            dashed(c, f"M{x - 14} {y}h32", EARTH, 6)
        else:
            c.box(x - 12, y - 9, 28, 18, "#a9cbd0", "none", 3)
        c.text(x + 25, y + 8, cn if zh else en, 22, 500, INK)
    c.save("zh" if zh else "en")


def food(fonts, zh):
    c = plate(fonts, "food", zh, ("稻子只占一份", "Rice was only one share"),
              ("贾湖的植物遗存与一年活计", "Plant remains and the working year"))
    c.box(34, 136, 652, 388, TINTS[1], TINTS[1], 9)
    c.text(54, 178, "125 份土样里，见到它的比例" if zh else "Share of 125 soil samples with each plant", 27, 700, MOSS, max_width=612)
    bars = (("菱角", "Water chestnut", 27), ("橡子", "Acorn", 23), ("野大豆", "Wild soybean", 20), ("葡萄属", "Grape genus", 19), ("稻", "Rice", 15), ("莲", "Lotus", 6))
    for i, (cn, en, value) in enumerate(bars):
        y = 200 + i * 45
        rice_bar = en == "Rice"
        c.text(54, y + 25, cn if zh else en, 24, 700 if rice_bar else 500, RUST if rice_bar else INK, max_width=190)
        width = value * 13
        c.box(254, y, width, 33, RUST if rice_bar else "#87a27c", "none", 3)
        c.text(254 + width + 10, y + 26, f"{value}%", 24, 700, RUST if rice_bar else INK)
    c.text(54, 503, "出现的比例，不是饭量的比例" if zh else "How often found, not how much was eaten", 23, 700, MOSS, max_width=612)

    c.text(36, 570, "食物错开季节" if zh else "Foods in different seasons", 28, 700, INK, max_width=640)
    cards = (("春", "Spring", "fish", "捕鱼", "拾贝", "Fishing,", "shellfish", WATER, TINTS[2]),
             ("夏", "Summer", "grain", "照看水稻", "继续捕鱼", "Tend rice,", "keep fishing", MOSS, TINTS[1]),
             ("秋", "Autumn", "nut", "收稻、菱", "拾橡子", "Rice, acorns,", "chestnuts", RUST, TINTS[0]),
             ("冬", "Winter", "deer", "打猎", "修屋制器", "Hunting,", "repairs", PLUM, TINTS[3]))
    for i, (cn, en, kind, cn1, cn2, en1, en2, color, tint) in enumerate(cards):
        x = 34 + i * 166
        c.box(x, 588, 154, 214, tint, tint, 9)
        c.text(x + 77, 624, cn if zh else en, 27, 700, color, "middle")
        icon(c, kind, x + 29, 634, color, .96)
        c.text(x + 77, 752, cn1 if zh else en1, 23 if zh else 21, 500, INK, "middle", max_width=148)
        c.text(x + 77, 783, cn2 if zh else en2, 23 if zh else 21, 500, INK, "middle", max_width=148)
    c.text(36, 843, "家猪和狗全年都有，肉食主要不靠它们" if zh else "Pigs and dogs were kept all year, a small part of the meat", 23, 500, INK, max_width=648)
    c.save("zh" if zh else "en")


def flute(c, x, y, length, holes, extra=False):
    path(c, f"M{x} {y - 9}Q{x + 12} {y - 12} {x + 30} {y - 9}H{x + length - 26}Q{x + length - 10} {y - 13} {x + length} {y - 11}V{y + 11}Q{x + length - 10} {y + 13} {x + length - 26} {y + 9}H{x + 30}Q{x + 12} {y + 12} {x} {y + 9}Z", "#7a6235", BONE, 2.5)
    start, end = x + length * .36, x + length * .9
    for i in range(holes):
        dot(c, start + (end - start) * i / (holes - 1), y, 4.6, INK)
    if extra:
        dot(c, end - 10, y - 5, 1.8, INK)


def tortoise(c, x, y):
    path(c, f"M{x} {y - 58}Q{x + 48} {y - 52} {x + 50} {y}Q{x + 48} {y + 54} {x} {y + 60}Q{x - 48} {y + 54} {x - 50} {y}Q{x - 48} {y - 52} {x} {y - 58}Z", "#5b4a2c", "#c9ae74", 3)
    path(c, f"M{x - 16} {y - 36}H{x + 16}L{x + 24} {y - 12}L{x + 16} {y + 12}H{x - 16}L{x - 24} {y - 12}ZM{x - 16} {y + 12}L{x - 22} {y + 32}L{x} {y + 46}L{x + 22} {y + 32}L{x + 16} {y + 12}"
         f"M{x - 24} {y - 12}L{x - 49} {y - 10}M{x + 24} {y - 12}L{x + 49} {y - 10}M{x - 22} {y + 32}L{x - 40} {y + 38}M{x + 22} {y + 32}L{x + 40} {y + 38}M{x - 16} {y - 36}L{x - 30} {y - 48}M{x + 16} {y - 36}L{x + 30} {y - 48}", "#7b6538", width=2.5)
    dot(c, x, y - 48, 3.4, INK)


def finds(fonts, zh):
    c = plate(fonts, "finds", zh, ("四类发现，几分把握", "Four finds, how firm?"),
              ("实证与争议分开看", "What is established, what is disputed"))
    c.box(34, 136, 652, 290, TINTS[0], TINTS[0], 9)
    c.text(54, 176, "骨笛" if zh else "Bone flutes", 29, 700, RUST)
    c.text(666, 176, "由早到晚" if zh else "early to late", 23, 500, MUTED, "end")
    flutes = ((5, "五孔，四个音", "5 holes, 4 notes", "一期", "I"), (6, "六孔，五个音", "6 holes, 5 notes", "一期", "I"),
              (7, "七孔，六个音", "7 holes, 6 notes", "二期", "II"), (8, "八孔，七个音", "8 holes, 7 notes", "三期", "III"))
    for i, (holes, cn, en, cn_phase, en_phase) in enumerate(flutes):
        y = 204 + i * 39
        c.text(54, y + 8, cn_phase if zh else en_phase, 23, 700, PHASES[(0, 0, 1, 2)[i]][0])
        flute(c, 112, y, 330, holes, holes == 7)
        c.text(462, y + 8, cn if zh else en, 23, 500, INK, max_width=206)
    c.text(54, 374, "把握较大：开孔前先做标记，再调音" if zh else "Firm: holes were marked, then tuned", 23, 700, INK, max_width=612)
    c.text(54, 407, "有争议：怎样吹，七孔笛有没有第七个音" if zh else "Disputed: how to blow, a 7th note on 7 holes", 23, 500, INK, max_width=612)

    rows = (
        ("shell", "龟甲与石子", "Tortoise shells, pebbles", ("把握较大：", "成组随葬，内装石子"), ("有争议：", "摇响、占卜，还是盛物"),
         ("Firm:", "sets in graves, stones inside"), ("Disputed:", "rattle, oracle, or box"), MOSS, TINTS[1]),
        ("signs", "刻划符号", "Carved signs", ("把握较大：", "有人刻意刻下，约 17 例"), ("有争议：", "能不能算文字"),
         ("Firm:", "carved on purpose, about 17"), ("Disputed:", "whether they are writing"), PLUM, TINTS[3]),
        ("drink", "陶罐残留", "Residue in jars", ("把握较大：", "稻米、蜂蜜和果实"), ("有争议：", "是否发酵，是否最早"),
         ("Firm:", "rice, honey, and fruit"), ("Disputed:", "fermented? the earliest?"), WATER, TINTS[2]),
    )
    for i, (kind, cn, en, cn_firm, cn_open, en_firm, en_open, color, tint) in enumerate(rows):
        y = 438 + i * 180
        c.box(34, y, 652, 168, tint, tint, 9)
        if kind == "shell":
            tortoise(c, 108, y + 84)
            for px, py, pr in ((182, 124, 9), (204, 136, 7), (184, 146, 6), (206, 116, 6), (220, 126, 5)):
                dot(c, px, y + py, pr, "#e7e0cf", "#6d6656")
        elif kind == "signs":
            c.box(56, y + 22, 160, 124, "#e5d2a6", "#7b6538", 12)
            path(c, f"M72 {y + 60}Q96 {y + 40} 122 {y + 60}Q96 {y + 80} 72 {y + 60}ZM91 {y + 51}V{y + 69}M103 {y + 51}V{y + 69}", INK, width=4)
            path(c, f"M170 {y + 42}V{y + 78}M152 {y + 58}H188", INK, width=4)
            path(c, f"M88 {y + 94}Q86 {y + 114} 74 {y + 126}M100 {y + 94}Q102 {y + 114} 114 {y + 126}", INK, width=4)
            path(c, f"M134 {y + 96}H156Q134 {y + 114} 138 {y + 124}Q148 {y + 130} 158 {y + 120}", INK, width=4)
            path(c, f"M178 {y + 94}H200V{y + 128}H178ZM178 {y + 111}H200", INK, width=4)
        else:
            path(c, f"M94 {y + 62}Q66 {y + 62} 70 {y + 82}Q74 {y + 98} 90 {y + 94}M176 {y + 62}Q204 {y + 62} 200 {y + 82}Q196 {y + 98} 180 {y + 94}", "#6e3a26", width=6)
            path(c, f"M112 {y + 20}H158L154 {y + 48}Q192 {y + 66} 186 {y + 108}Q178 {y + 146} 135 {y + 148}Q92 {y + 146} 84 {y + 108}Q78 {y + 66} 116 {y + 48}Z", "#6e3a26", "#c98458", 3)
            path(c, f"M94 {y + 92}Q135 {y + 104} 176 {y + 92}Q180 {y + 134} 135 {y + 138}Q90 {y + 134} 94 {y + 92}Z", "none", "#ead7a2", 0)
            for bx, by, br in ((116, 114, 4), (138, 122, 5), (156, 110, 3.5), (128, 104, 3)):
                dot(c, bx, y + by, br, CREAM, "#b99a56")
        c.text(246, y + 40, cn if zh else en, 28, 700, color, max_width=424)
        for j, (head, value) in enumerate((cn_firm, cn_open) if zh else (en_firm, en_open)):
            ty = y + 84 + j * 44
            c.text(246, ty, head, 23, 700, INK)
            c.text(246 + fonts.width(head, 23, 700) + (2 if zh else 9), ty, value, 23, 500, INK, max_width=428 - fonts.width(head, 23, 700) - 10)
    c.save("zh" if zh else "en")


def course(fonts, zh):
    c = plate(fonts, "course", zh, ("村庄怎样兴起，怎样结束", "How the village rose and ended"),
              ("自上而下，年代为 cal BP", "Read downward, dates in cal BP"))

    def node(x, y, w, h, cn, en, color, tint, size=25, dash=False):
        c.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{PAPER if dash else tint}" stroke="{color}" '
              f'stroke-width="2.5"{" stroke-dasharray=" + chr(34) + "7 6" + chr(34) if dash else ""}/>')
        c.centered(x, y, w, h, cn if zh else en, zh, size=size, weight=700, fill=color)

    def guess(x1, y1, x2, y2):
        dashed(c, f"M{x1} {y1}L{x2} {y2 - 4}", MUTED, 4)
        path(c, f"M{x2 - 9} {y2 - 12}L{x2} {y2 - 1}L{x2 + 9} {y2 - 12}", MUTED, width=4)

    node(34, 140, 484, 74, "气候暖湿，湖沼成片\n南北动植物在此交会", "Warm and wet, wide marshes\nnorthern and southern species meet", MOSS, TINTS[1], 24 if zh else 23)
    c.arrow(276, 218, 276, 250, MUTED)
    node(34, 254, 484, 74, "稻、鱼、菱角、橡子、鹿\n错开季节，互相补足", "Rice, fish, chestnuts, acorns, deer\nspread across the seasons", MOSS, TINTS[1], 24 if zh else 23)
    c.arrow(276, 332, 276, 364, MUTED)
    node(34, 368, 484, 60, "长期定居，一代接一代", "Settled for generation after generation", RUST, TINTS[0], 26 if zh else 23)
    guess(154, 434, 154, 478)
    guess(398, 434, 398, 478)
    node(34, 482, 234, 84, "有余下的工夫\n手艺传得下去", "Time to spare,\ncrafts passed on", RUST, TINTS[0], 24 if zh else 22)
    node(284, 482, 234, 84, "人多，来路杂\n需要共同仪式", "Many, mixed people\nneed shared rites", RUST, TINTS[0], 24 if zh else 22)
    guess(154, 572, 220, 614)
    guess(398, 572, 332, 614)
    node(34, 618, 484, 60, "骨笛、龟甲、刻符、酒", "Flutes, shells, signs, drink", PLUM, TINTS[3], 27 if zh else 25)
    guess(276, 684, 276, 718)
    node(34, 722, 484, 60, "水患，可能还有邻近人群南下", "Floods, perhaps neighbors moving in", WATER, TINTS[2], 25 if zh else 23)
    guess(154, 786, 154, 812)
    guess(398, 786, 398, 812)
    node(34, 814, 234, 54, "村庄废弃", "Abandoned", INK, "#e6e2d0", 25)
    node(284, 814, 234, 54, "部分人东迁？", "Some moved east?", MUTED, PAPER, 25 if zh else 23, dash=True)

    for i, (cn, en, dates) in enumerate((("第一期", "Phase I", ("9000", "8500")), ("第二期", "Phase II", ("8500", "8000")), ("第三期", "Phase III", ("8000", "7500")))):
        y, (color, tint) = 254 + i * 176, PHASES[i]
        c.box(548, y, 138, 172, tint, tint, 7)
        c.box(548, y, 9, 172, color, color, 3)
        c.text(622, y + 38, dates[0], 23, 700, INK, "middle")
        c.text(622, y + 96, cn if zh else en, 25, 700, color, "middle", max_width=124)
    c.text(622, 254 + 3 * 176 + 26, "7500", 23, 700, INK, "middle")
    for i, (cn, en) in enumerate((("证据较多", "Firmer"), ("推测", "Inferred"))):
        y = 158 + i * 40
        (path if not i else dashed)(c, f"M548 {y}H584", MUTED, width=4)
        c.text(593, y + 8, cn if zh else en, 22, 500, INK, max_width=92)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    fonts = base.Fonts()
    for figure in (site_map, village, food, finds, course):
        for chinese in (True, False):
            figure(fonts, chinese)
