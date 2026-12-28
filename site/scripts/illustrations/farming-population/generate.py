"""Render the five plates for the essay on farming, population, and settlement."""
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
plates.DESTINATION = SITE / "public/images/personal/farming-population"
plates.HEIGHTS = {"ledger": 780, "evidence": 815, "settlements": 900, "map": 830, "chain": 900}

from_base = ("INK", "PAPER", "MUTED", "RULE", "RUST", "MOSS", "WATER", "PLUM", "COLORS", "TINTS", "path", "dot", "plate", "icon")
globals().update({name: getattr(base, name) for name in from_base})


def ledger(fonts, zh):
    c = plate(fonts, "ledger", zh, ("人口账的两面", "Two sides of the ledger"),
              ("生育先升，死亡随后跟上", "Births rise first, and deaths follow"))
    # Schematic curves: the shaded gap is population growth.
    births = "M70 338C190 338 215 178 330 170C450 164 520 172 650 176"
    deaths = "M70 350C250 350 300 330 400 262C480 210 550 192 650 188"
    c.box(34, 138, 652, 262, "#fbf7ec", RULE, 9)
    path(c, births + "L650 188C550 192 480 210 400 262C300 330 250 350 70 350Z", "none", TINTS[1], 0)
    path(c, births, MOSS, width=5)
    path(c, deaths, RUST, width=5)
    path(c, "M60 364H664", MUTED, width=2)
    c.text(188, 190, "生育" if zh else "Births", 25, 700, MOSS, "middle")
    c.text(505, 282, "死亡" if zh else "Deaths", 25, 700, RUST, "middle")
    c.text(330, 246, "人口增长" if zh else "Growth", 24, 700, INK, "middle")
    for x, label in ((62, "采集狩猎" if zh else "Foraging"), (300, "种地与定居" if zh else "Farming"),
                     (548, "逐渐住满" if zh else "Filling up")):
        c.text(x, 389, label, 20, 500, MUTED)
    columns = [
        ("生育为什么增加", ["走动减少，体力省下来", "谷物热量较稳", "两次生育间隔可能缩短", "断奶是否提早仍有争议"],
         "Why births rose", ["Less walking, less energy", "Steadier calories", "Perhaps shorter intervals", "Weaning age is debated"]),
        ("死亡为什么增加", ["人住得密，感染易传开", "粪便、垃圾靠近饮水", "食物变单一，龋齿增多", "歉收时附近少有替代"],
         "Why deaths rose", ["Infections spread easily", "Waste close to water", "Narrow diet, more decay", "Few options in bad years"]),
    ]
    for i, (cn, cn_rows, en, en_rows) in enumerate(columns):
        x, color = 34 + i * 332, (MOSS, RUST)[i]
        c.box(x, 416, 320, 262, TINTS[1 - i], TINTS[1 - i], 9)
        c.text(x + 20, 459, cn if zh else en, 30, 700, color, max_width=285)
        for j, row in enumerate(cn_rows if zh else en_rows):
            dot(c, x + 26, 499 + j * 46, 5, color)
            c.text(x + 42, 508 + j * 46, row, 24 if zh else 22, 500, INK, max_width=272)
    c.text(360, 726, "生育多于死亡，村庄才会变大" if zh else "A village grows only when births exceed deaths",
           27 if zh else 26, 700, INK, "middle", max_width=640)
    c.save("zh" if zh else "en")


def evidence(fonts, zh):
    c = plate(fonts, "evidence", zh, ("怎样估计史前人口", "Estimating past population"),
              ("四种痕迹，各有偏差", "Four kinds of traces, each with its bias"))
    rows = [
        ("curve", "碳十四年代总和", "叠加许多测年，看增减方向", "发掘偏好和侵蚀会造出假峰谷",
         "Summed radiocarbon dates", "Many dates stacked show rise and fall", "Digging choices and erosion distort it"),
        ("plan", "聚落数量与面积", "数遗址，量范围，再估人数", "反复迁回的小村看上去像大村",
         "Settlement number and area", "Count sites and measure their extent", "Repeated small camps can look large"),
        ("grave", "墓地年龄结构", "五至十九岁份额升高，生育多", "幼儿骨骼易朽，又常常另葬",
         "Ages in cemeteries", "More dead aged 5 to 19, more births", "Infant bones decay or lie elsewhere"),
        ("helix", "古 DNA 与谱系", "看谱系分支，辨认迁徙", "样本少，南方保存差",
         "Ancient DNA and lineages", "Branching lines and signs of migration", "Few samples, poor survival in the south"),
    ]
    drawings = {
        "curve": "M8 78H94M10 70C24 68 26 30 38 32C48 34 48 58 58 54C70 48 70 12 80 14C88 16 88 46 94 50",
        "plan": "M50 8C84 8 96 30 92 52C88 74 66 84 44 80C18 76 6 58 10 38C14 18 30 8 50 8ZM32 26h12v12h-12ZM60 28h12v12h-12ZM28 52h12v12h-12ZM60 54h12v12h-12Z",
        "grave": "M50 10C70 10 80 24 78 42C77 52 70 56 68 60V72H32V60C30 56 23 52 22 42C20 24 30 10 50 10ZM34 42a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M54 42a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M44 62V72M56 62V72",
        "helix": "M28 6C28 30 74 34 74 46C74 60 28 62 28 86M74 6C74 30 28 34 28 46C28 60 74 62 74 86M34 16H68M42 27H60M42 64H60M34 75H68",
    }
    for i, (kind, cn, cn_use, cn_bias, en, en_use, en_bias) in enumerate(rows):
        y = 140 + i * 164
        c.box(34, y, 652, 152, TINTS[i], TINTS[i], 9)
        dot(c, 99, y + 76, 50, PAPER)
        c.add(f'<g transform="translate({99 - 36:.0f} {y + 76 - 33:.0f}) scale(.72)">')
        path(c, drawings[kind], COLORS[i], width=4.5)
        c.add("</g>")
        c.text(168, y + 45, cn if zh else en, 31, 700, COLORS[i], max_width=505)
        for j, (label, line) in enumerate((("看", cn_use) if zh else ("Use", en_use), ("偏", cn_bias) if zh else ("Bias", en_bias))):
            yy = y + 86 + j * 40
            c.text(168, yy, label, 24, 700, COLORS[i])
            c.text(204 if zh else 226, yy, line, 25 if zh else 23, 500, INK, max_width=455)
    c.save("zh" if zh else "en")


def house(c, x, y, angle, color, size=15):
    """A small plan view of a house whose doorway points along the angle."""
    c.add(f'<g transform="translate({x:.1f} {y:.1f}) rotate({angle:.0f})">'
          f'<rect x="{-size / 2}" y="{-size / 2}" width="{size}" height="{size}" rx="3" fill="{color}"/>'
          f'<path d="M{size / 2} 0h{size * .45:.1f}" stroke="{color}" stroke-width="{size * .33:.1f}"/></g>')


def settlements(fonts, zh):
    c = plate(fonts, "settlements", zh, ("三种住法", "Three ways to stay"),
              ("平面示意，三幅比例不同", "Schematic plans at different scales"))
    heads = [
        ("季节性营地", "资源过季就走", "Seasonal camp", "Leave when food runs out", RUST, TINTS[0]),
        ("早期小型村落", "房屋旁有窖穴", "Small early village", "Storage beside houses", PLUM, TINTS[3]),
    ]
    for i, (cn, cn_line, en, en_line, color, tint) in enumerate(heads):
        x = 34 + i * 332
        c.box(x, 138, 320, 290, tint, tint, 9)
        c.text(x + 18, 384, cn if zh else en, 29, 700, color, max_width=290)
        c.text(x + 18, 414, cn_line if zh else en_line, 23, 500, INK, max_width=290)
    # Camp: stream, hearth, shelters, scattered pits.
    path(c, "M40 330C110 300 160 350 230 322S320 300 348 312", "#7fa9ad", width=13)
    for x, y in ((112, 218), (232, 200), (268, 274)):
        path(c, f"M{x - 28} {y + 20}Q{x} {y - 42} {x + 28} {y + 20}", RUST, PAPER, 4)
        path(c, f"M{x - 7} {y + 20}L{x} {y - 2}L{x + 7} {y + 20}", RUST, width=3)
    dot(c, 180, 262, 11, RUST)
    path(c, "M168 280L192 270M168 270L192 280", INK, width=3)
    dot(c, 82, 284, 6, MUTED)
    dot(c, 140, 166, 6, MUTED)
    # Small village: rows of houses with pits, partly ditched.
    path(c, "M398 330C376 250 394 178 460 164C540 148 640 154 656 220C666 270 652 314 630 334", "#a58c64", width=8)
    for row in range(3):
        for column in range(4):
            x, y = 438 + column * 54 + row * 5, 202 + row * 48
            house(c, x, y, 90, PLUM, 22)
            if (row + column) % 2:
                dot(c, x + 22, y + 6, 5, INK)
    # Large ditched village after the layout of Jiangzhai phase I.
    c.box(34, 440, 652, 420, TINTS[1], TINTS[1], 9)
    cx, cy, rx, ry = 236, 652, 160, 134
    points = [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a))) for a in range(-172, 83, 6)]
    path(c, "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points), "#a58c64", width=13)
    path(c, "M44 646C70 700 96 754 150 790S236 836 262 852", "#7fa9ad", width=19)
    dot(c, cx, cy, 47, "#fbf7ec", RULE)
    for group in range(5):
        middle = -90 + group * 72
        for ring, offsets in ((1.0, (-23, -8, 8, 23)), (.76, (-17, 0, 17))):
            for offset in offsets:
                a = math.radians(middle + offset)
                x, y = cx + 122 * ring * math.cos(a), cy + 99 * ring * math.sin(a)
                facing = math.degrees(math.atan2(cy - y, cx - x))
                house(c, x, y, facing, MOSS, 21 if ring < 1 and offset == 0 else 14)
    for x, y in ((398, 500), (418, 516), (398, 532), (418, 548), (418, 700), (402, 716), (422, 732)):
        c.box(x - 4, y - 7, 9, 15, MUTED, INK, 4)
    c.text(454, 490, "仰韶大村落" if zh else "Large village", 30, 700, MOSS, max_width=218)
    c.text(454, 520, "参照姜寨一期" if zh else "after Jiangzhai I", 23, 500, INK, max_width=218)
    legend = [("ditch", "壕沟", "Ditch"), ("river", "河流", "River"), ("house", "房屋，门朝中央", "Houses face in"),
              ("plaza", "中央空地", "Open ground"), ("grave", "沟外墓地", "Graves outside")]
    for j, (kind, cn, en) in enumerate(legend):
        y = 572 + j * 50
        if kind == "ditch":
            path(c, f"M458 {y}H486", "#a58c64", width=11)
        elif kind == "river":
            path(c, f"M458 {y}H486", "#7fa9ad", width=15)
        elif kind == "house":
            house(c, 469, y, 0, MOSS, 19)
        elif kind == "plaza":
            dot(c, 472, y, 13, "#fbf7ec", RULE)
        else:
            c.box(466, y - 10, 12, 20, MUTED, INK, 5)
        c.text(500, y + 8, cn if zh else en, 23, 500, INK, max_width=178)
    c.save("zh" if zh else "en")


def spread(fonts, zh):
    c = plate(fonts, "map", zh, ("粟黍与稻走向哪里", "Where millet and rice went"),
              ("箭头为大致方向，年代为 cal BP 约数", "General directions, approximate dates in cal BP"))
    c.box(34, 136, 652, 502, "#d9e9e9", RULE, 10)
    c.add('<clipPath id="map-window"><rect x="35" y="137" width="650" height="500" rx="9"/></clipPath><g clip-path="url(#map-window)">')

    def project(lon, lat):
        return 34 + (lon - 93.5) * 17.4, 136 + (43.8 - lat) * 20.7

    def line(coords, closed=False):
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in (project(*pair) for pair in coords)) + ("Z" if closed else "")

    data = json.loads(plates.GEOGRAPHY.read_text())
    for land in data["land"]:
        path(c, line(land, True), "#9a8d73", "#ece4d0", 1.5)
    for (lon, lat), rx, ry, color in (((110.6, 34.9), 66, 34, "#e4b79f"), ((116.0, 30.2), 92, 30, "#a9c6a0")):
        x, y = project(lon, lat)
        c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx}" ry="{ry}" fill="{color}" opacity=".85"/>')
    x, y = project(114.6, 32.6)
    c.add(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="62" ry="17" fill="#cdb6cb" stroke="{PLUM}" stroke-width="2" stroke-dasharray="5 4"/>')
    for river in data["rivers"]:
        if river["name"] in ("Yellow", "Yangtze"):
            for segment in river["lines"]:
                path(c, line(segment), "#679ca6", width=2.5)
    routes = [
        (RUST, (107.4, 35.4), (105, 37.0), (102.6, 36.3), (103.7, 37.7)),
        (RUST, (102.0, 37.0), (100.6, 38.8), (98.2, 39.6), (99.7, 40.8)),
        (RUST, (106.6, 34.2), (103.6, 34.4), (102.6, 32.0), (102.0, 33.6)),
        (RUST, (112.8, 36.8), (114.4, 40.0), (118.6, 41.6), (114.5, 40.6)),
        (PLUM, (111.2, 31.0), (107.8, 32.4), (104.8, 30.8), (107.6, 30.4)),
        (MOSS, (114.4, 28.6), (112.8, 26.6), (113.6, 24.4), (112.2, 26.3)),
        (MOSS, (118.4, 28.6), (119.6, 27.0), (121.0, 24.6), (121.6, 26.9)),
    ]
    for number, (color, start, bend, end, badge) in enumerate(routes, 1):
        (x1, y1), (xb, yb), (x2, y2) = project(*start), project(*bend), project(*end)
        path(c, f"M{x1:.1f} {y1:.1f}Q{xb:.1f} {yb:.1f} {x2:.1f} {y2:.1f}", color, width=5)
        angle = math.atan2(y2 - yb, x2 - xb)
        wings = [(x2 - 15 * math.cos(angle + t), y2 - 15 * math.sin(angle + t)) for t in (.5, -.5)]
        path(c, f"M{wings[0][0]:.1f} {wings[0][1]:.1f}L{x2:.1f} {y2:.1f}L{wings[1][0]:.1f} {wings[1][1]:.1f}", color, width=5)
        bx, by = project(*badge)
        dot(c, bx, by, 15, color, PAPER)
        c.text(bx, by + 8, str(number), 22, 700, "white", "middle")
    for lon, lat, cn, en, tint, color in ((109.2, 35.4, "粟黍", "Millet", "#e4b79f", RUST), (117.4, 30.0, "稻", "Rice", "#b2cba9", MOSS),
                                        (114.6, 32.3, "稻粟混作", "Mixed", "#cdb6cb", PLUM)):
        x, y = project(lon, lat)
        width = fonts.width(cn if zh else en, 22, 700) + 10
        c.box(x - width / 2, y - 16, width, 26, tint, tint, 6)
        c.text(x, y + 4, cn if zh else en, 22, 700, color, "middle")
    c.text(640, 170, "北" if zh else "N", 22, 700, INK, "middle")
    c.arrow(640, 206, 640, 179, INK)
    c.add("</g>")
    legend = [
        (RUST, "甘青河谷，约 5200", "Gansu, Qinghai, 5200"), (PLUM, "成都平原，约 4650", "Chengdu Plain, 4650"),
        (RUST, "河西走廊，约 4800", "Hexi Corridor, 4800"), (MOSS, "越过南岭与武夷，约 5000", "Past Nanling, Wuyi, 5000"),
        (RUST, "四川西部，约 5400", "W Sichuan, 5400"), (MOSS, "台湾，约 4800 至 4600", "Taiwan, 4800 to 4600"),
        (RUST, "西辽河，两地农人相遇", "West Liao, two peoples"), (None, "稻粟混作，约 6000 起", "Mixed belt, from 6000"),
    ]
    for i, (color, cn, en) in enumerate(legend):
        x, y = 54 + (i % 2) * 324, 668 + (i // 2) * 38
        if color:
            dot(c, x, y, 14, color)
            c.text(x, y + 8, str((1, 5, 2, 6, 3, 7, 4)[i]), 21, 700, "white", "middle")
        else:
            c.add(f'<ellipse cx="{x}" cy="{y}" rx="16" ry="10" fill="#cdb6cb" stroke="{PLUM}" stroke-width="2" stroke-dasharray="4 3"/>')
        c.text(x + 25, y + 8, cn if zh else en, 23, 500, INK, max_width=282)
    c.save("zh" if zh else "en")


def chain(fonts, zh):
    c = plate(fonts, "chain", zh, ("从主粮到住满的河谷", "From staple to full valleys"),
              ("箭头为常见方向，每一步都可能倒退", "Usual directions. Any step can reverse."))

    def step(x, y, w, h, cn, en, color, tint, size=26, dark=False):
        c.box(x, y, w, h, color if dark else tint, color if dark else tint, 9)
        c.centered(x, y, w, h, cn if zh else en, zh, size=size if zh else size - 2, weight=700, fill=PAPER if dark else color)

    step(120, 138, 480, 62, "谷物成为主粮", "Grain becomes the staple", RUST, TINTS[0], 29)
    c.arrow(240, 207, 198, 233, MUTED)
    c.arrow(480, 207, 522, 233, MUTED)
    step(34, 242, 320, 84, "生育增多", "More births", MOSS, TINTS[1])
    step(366, 242, 320, 84, "感染、早逝也增多", "More infection\nand early death", RUST, TINTS[0])
    c.arrow(198, 333, 280, 361, MUTED)
    c.arrow(522, 333, 440, 361, MUTED)
    step(120, 370, 480, 62, "多数时候，人口增长", "Population usually grows", INK, "#e6e2d0", 28)
    c.arrow(360, 439, 360, 465, MUTED)
    step(34, 474, 652, 88, "田地、房屋、窖穴、壕沟累积劳力\n土地锁定，离开的代价升高",
         "Labor builds up in fields, houses, and ditches.\nLand lock in makes leaving costly.", PLUM, TINTS[3])
    path(c, "M686 518H700V401H612", PLUM, width=3)
    path(c, "M622 393L611 401L622 409", PLUM, width=3)
    c.arrow(198, 569, 198, 595, MUTED)
    c.arrow(522, 569, 522, 595, MUTED)
    step(34, 604, 320, 84, "留下：扩田、修沟", "Stay: extend fields,\nmaintain ditches", MOSS, TINTS[1])
    step(366, 604, 320, 84, "离开：分村，北粟南稻外扩", "Leave: split, and carry\nmillet and rice outward", WATER, TINTS[2], 24)
    c.arrow(198, 695, 280, 721, MUTED)
    c.arrow(522, 695, 440, 721, MUTED)
    step(120, 730, 480, 58, "河谷逐渐住满，邻居变多", "Valleys fill with neighbors", INK, INK, 27, True)
    c.text(360, 823, "第六章：区域文化怎样形成" if zh else "Chapter 6: how regional cultures formed", 24, 500, INK, "middle", max_width=640)
    c.text(360, 858, "第七章：村内怎样分配与决定" if zh else "Chapter 7: how villages shared and decided", 24, 500, INK, "middle", max_width=640)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    fonts = base.Fonts()
    for figure in (ledger, evidence, settlements, spread, chain):
        for chinese in (True, False):
            figure(fonts, chinese)
