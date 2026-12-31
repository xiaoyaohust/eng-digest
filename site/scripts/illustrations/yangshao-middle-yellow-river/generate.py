"""Render both languages of the Yangshao plates and social cards."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = spec_from_file_location("base", HERE.parent / "mixed-subsistence/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
plates = base.plates
plates.DESTINATION = SITE / "public/images/personal/yangshao-middle-yellow-river"
plates.HEIGHTS = {"map": 810, "village": 810, "pottery": 840, "edges": 810, "succession": 830, "social": 630}

INK, PAPER, RULE = "#2f3027", "#f7f1e3", "#bbab91"
RUST, CLAY, SAND = "#8a3e2b", "#ce8a5e", "#ead4ae"
WATER, BLUE = "#265b64", "#c9e0df"
MOSS, GREEN = "#4b6036", "#e4e8cf"
PLUM, LILAC = "#664454", "#eee1e5"
path, dot = base.path, base.dot


def words(pair, zh):
    return pair[0] if zh else pair[1]


def label(c, zh, x, y, pair, *, size=27, color=INK, align="start", width=640):
    c.text(x, y, words(pair, zh), size, 700, color, align, max_width=width)


def ellipse(c, x, y, rx, ry, fill, stroke="none", width=2):
    c.add(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" '
          f'stroke="{stroke}" stroke-width="{width}"/>')


def badge(c, x, y, number, color):
    dot(c, x, y, 16, color, PAPER)
    c.text(x, y + 8, str(number), 22, 700, PAPER, "middle")


def map_plate(fonts, zh):
    c = base.plate(fonts, "map", zh, ("黄河转弯处的村落", "Villages around the Yellow River bend"),
                   ("现代河道与示意点位", "Modern waterways and approximate sites"))
    c.box(34, 141, 652, 477, "#eee3c9", RULE, 8)
    c.add('<clipPath id="map-frame"><rect x="35" y="142" width="650" height="475" rx="8"/></clipPath><g clip-path="url(#map-frame)">')

    def project(lon, lat):
        return 34 + (lon - 102.3) * 37.3, 141 + (38.4 - lat) * 51

    def river(coords, color, width):
        d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in (project(*point) for point in coords))
        path(c, d, color, width=width)

    for x, y, rx, ry in [(267, 359, 80, 38), (348, 270, 63, 51), (401, 350, 57, 34)]:
        ellipse(c, x, y, rx, ry, "#dfc38f")
    modern = json.loads(plates.GEOGRAPHY.read_text())
    for waterway in modern["rivers"]:
        if waterway["name"] in ("Yellow", "Yangtze"):
            for segment in waterway["lines"]:
                river(segment, WATER, 4.5)
    river([(104.45, 35.1), (105.7, 34.58), (107.2, 34.33), (108.5, 34.32),
           (109.3, 34.49), (109.75, 34.55), (110.31, 34.60)], WATER, 3.5)
    river([(111.80, 37.8), (112.43, 37.48), (112.00, 36.65), (111.51, 36.10),
           (111.48, 35.69), (110.77, 35.59), (110.36, 35.6)], WATER, 3.3)
    river([(106.8, 33.15), (108.0, 33.08), (109.05, 32.70), (110.3, 32.75),
           (111.2, 32.6), (112.14, 32.04), (112.28, 31.07), (114.3, 30.58)], WATER, 3.3)
    for x, y in [(152, 269), (174, 256), (193, 278), (216, 257), (184, 432), (221, 445),
                 (247, 423), (278, 452), (311, 436)]:
        path(c, f"M{x} {y}l12 -16l13 16m-7 1l10 -11l8 11", "#af9170", width=2)
    c.add('</g>')
    label(c, zh, 165, 323, ("关中", "Guanzhong"), color=RUST, size=28)
    label(c, zh, 136, 231, ("晋南", "Southern Shanxi"), color=RUST, size=24)
    label(c, zh, 420, 379, ("豫西", "Western Henan"), color=RUST, size=27)
    label(c, zh, 175, 397, ("渭河", "Wei R."), color=WATER, size=24)
    label(c, zh, 417, 271, ("汾河", "Fen R."), color=WATER, size=24)
    label(c, zh, 518, 312, ("黄河", "Yellow River"), color=WATER, size=25)
    label(c, zh, 431, 480, ("汉水", "Han R."), color=WATER, size=24)
    label(c, zh, 463, 526, ("长江", "Yangtze"), color=WATER, size=24)
    label(c, zh, 650, 555, ("北", "N"), size=24, align="middle")
    c.arrow(650, 593, 650, 563, INK, 3)

    sites = [
        (109.00, 34.28, 109.0, 33.69, ("半坡", "Banpo")),
        (109.21, 34.38, 109.86, 34.13, ("姜寨", "Jiangzhai")),
        (111.17, 34.75, 111.62, 34.53, ("庙底沟", "Miaodigou")),
        (111.77, 34.80, 112.50, 35.11, ("仰韶村", "Yangshao Village")),
        (111.2, 35.15, 110.68, 35.5, ("西阴", "Xiyin")),
    ]
    for number, (lon, lat, pin_lon, pin_lat, name) in enumerate(sites, 1):
        x, y = project(lon, lat)
        pin_x, pin_y = project(pin_lon, pin_lat)
        path(c, f"M{x:.1f} {y:.1f}L{pin_x:.1f} {pin_y:.1f}", RUST, width=2.5)
        dot(c, x, y, 5, RUST, PAPER)
        badge(c, pin_x, pin_y, number, RUST)
        col, row = divmod(number - 1, 3)
        lx, ly = 57 + col * 324, 651 + row * 49
        badge(c, lx + 10, ly, number, RUST)
        label(c, zh, lx + 38, ly + 9, name, width=247)
    for lon, lat, label_x, label_y, name in [
        (109.6, 31.02, 282, 499, ("巫山大溪", "Daxi, Wushan")),
        (117.4, 36.7, 636, 169, ("山东龙山（后续）", "Shandong Longshan")),
    ]:
        x, y = project(lon, lat)
        dot(c, x, y, 6, PLUM, PAPER)
        label(c, zh, label_x, label_y, name, size=22, align="end", color=PLUM)
    return c


def room(c, x, y, radius, form, turn):
    c.add(f'<g transform="translate({x} {y}) rotate({turn})">')
    if form == "round":
        dot(c, 0, 0, radius, CLAY, RUST)
    else:
        c.box(-radius, -radius, radius * 2, radius * 2, CLAY, RUST, 3)
    path(c, f"M{radius-3} -4h8v8h-8Z", RUST, PAPER, 2)
    c.add('</g>')


def kiln(c, x, y):
    path(c, f"M{x-12} {y+7}v-5q12 -19 24 0v5Z", RUST, SAND, 3)
    path(c, f"M{x-4} {y+7}v-7h8v7", RUST, width=2)


def village_plate(fonts, zh):
    c = base.plate(fonts, "village", zh, ("姜寨一期的房门", "The doors of Jiangzhai Phase I"),
                   ("据发掘平面绘制，点位与数量简化", "Schematic layout from the excavation plan"))
    c.box(34, 141, 652, 488, "#ecdfbf", RULE, 8)
    path(c, "M36 249Q82 297 88 372T125 486Q153 540 213 628H36Z", WATER, BLUE, 3)
    path(c, "M58 312q33 43 31 85m4 31q4 36 26 63m14 25q8 22 26 39", WATER, width=2)
    path(c, "M135 491Q110 426 123 345Q137 252 220 225Q313 197 410 218Q492 233 529 302"
         "M542 331Q550 357 548 391M543 423Q524 506 462 540Q385 583 272 566Q229 559 196 540", MOSS, width=7)
    ellipse(c, 335, 387, 95, 64, "#f9efd4", "#d4bb88", 2)
    label(c, zh, 334, 397, ("中央空地", "Plaza"), align="middle", size=30)
    for focal, turn, small in [
        ((218, 313), 30, [(187, 274), (223, 274), (253, 290), (177, 310)]),
        ((349, 269), 90, [(288, 253), (316, 232), (377, 238), (405, 256)]),
        ((459, 377), 180, [(466, 330), (503, 346), (507, 382), (497, 417)]),
        ((377, 507), 260, [(316, 498), (322, 533), (395, 536), (434, 511)]),
        ((181, 414), 0, [(167, 367), (148, 397), (150, 447), (193, 452)]),
    ]:
        room(c, *focal, 20, "square", turn)
        for index, (x, y) in enumerate(small):
            room(c, x, y, 9, "round" if index % 2 == 0 else "square", turn)
    for x, y in [(208, 287), (267, 277), (307, 273), (414, 292), (440, 323), (521, 357),
                 (482, 440), (421, 483), (355, 539), (283, 522), (229, 463), (161, 350)]:
        dot(c, x, y, 4, INK)
    for cx, cy in [(601, 388), (535, 527), (559, 261)]:
        for x, y in [(cx, cy), (cx+21, cy+5), (cx+42, cy+10), (cx+1, cy+26), (cx+22, cy+31)]:
            c.box(x - 4, y - 8, 8, 16, PLUM, PLUM, 2)
    for x, y in [(174, 509), (190, 540), (611, 329)]:
        kiln(c, x, y)
    label(c, zh, 460, 413, ("F1", "F1"), align="middle", color=RUST, size=24)
    label(c, zh, 79, 578, ("临河", "Lin R."), align="middle", color=WATER, size=24)
    label(c, zh, 650, 200, ("北", "N"), align="middle", size=24)
    c.arrow(650, 234, 650, 206, INK, 3)
    for x, y, name, key in [
        (58, 672, ("村外墓地", "Cemeteries"), "grave"), (374, 672, ("围沟", "Ditch"), "ditch"),
        (58, 725, ("房址及门道", "House floor and door"), "room"), (374, 725, ("陶窑", "Kilns"), "kiln"),
        (58, 776, ("灰坑与窖穴", "Refuse and storage pits"), "pit"),
    ]:
        if key == "grave":
            c.box(x + 7, y - 15, 8, 19, PLUM, PLUM, 2)
        elif key == "ditch":
            path(c, f"M{x} {y-6}h27", MOSS, width=6)
        elif key == "room":
            room(c, x + 11, y - 7, 10, "square", 0)
        elif key == "kiln":
            kiln(c, x + 12, y - 4)
        else:
            dot(c, x + 12, y - 7, 5, INK)
        label(c, zh, x + 43, y + 2, name, size=25, width=280)
    return c


def fish(c, x, y, scale=1):
    c.add(f'<g transform="translate({x} {y}) scale({scale})">')
    path(c, "M0 0Q29-28 63 0Q37 28 0 0ZM63 0l22-14v28Z", INK, INK, 2)
    dot(c, 16, 0, 3.5, SAND)
    path(c, "M27-11q10 11 0 22", SAND, width=2)
    c.add('</g>')


def band(c, x, y, step, count):
    for index in range(count):
        offset = x + index * step
        path(c, f"M{offset} {y}q{step*.32:.1f} 8 {step*.55:.1f} 40"
             f"q{step*.27:.1f}-32 {step*.45:.1f}-40Z", INK, INK, 1.5)
        dot(c, offset + 0.5 * step, y + 44, 4, INK)


def basin(c, x, y, scale=1):
    c.add(f'<g transform="translate({x} {y}) scale({scale})">')
    path(c, "M0 28Q20 134 128 173H202Q308 141 330 28Z", RUST, CLAY, 4)
    ellipse(c, 165, 31, 165, 29, SAND, RUST, 4)
    ellipse(c, 165, 31, 142, 19, "#bc754d", RUST, 2)
    path(c, "M7 62Q164 119 323 62M17 83Q164 146 310 83", RUST, width=3)
    for i, offset in enumerate((31, 85, 139, 193, 247)):
        depth = (0, 12, 16, 12, 0)[i]
        band(c, offset, 71 + depth, 51, 1)
    c.add('</g>')


def pottery_plate(fonts, zh):
    c = base.plate(fonts, "pottery", zh, ("两只盆，两种画法", "Two basins, two ways to paint"),
                   ("比较图案与施彩部位，比例为示意", "Design and placement, shown schematically"))
    for top, title, fill in [(145, ("半坡：盆内的人面与鱼", "Banpo: faces and fish inside"), SAND),
                             (484, ("庙底沟：盆外的花瓣纹", "Miaodigou: petals outside"), GREEN)]:
        c.box(34, top, 652, 320, fill, RULE, 9)
        label(c, zh, 57, top + 44, title, size=29, width=604)
    ellipse(c, 240, 323, 170, 103, CLAY, RUST, 5)
    ellipse(c, 240, 323, 151, 88, SAND, RUST, 3)
    ellipse(c, 240, 324, 114, 66, "#eac598", RUST, 2)
    for y, turn in [(282, 0), (366, 180)]:
        c.add(f'<g transform="translate(240 {y}) rotate({turn})">')
        path(c, "M-24 7Q-14 27 0 24Q14 27 24 7Q28-12 12-18L0-31L-12-18Q-28-12-24 7Z", INK, SAND, 3)
        path(c, "M-17-2h10m14 0h10M0 1l-4 7h8m-12 5h16", INK, width=2.5)
        fish(c, -46, 5, .27)
        fish(c, 26, 5, .27)
        c.add('</g>')
    fish(c, 134, 322, .66)
    fish(c, 286, 322, .66)
    path(c, "M384 319h33l22 -30", RUST, width=2.5)
    label(c, zh, 448, 294, ("盆内壁", "Inner wall"), color=RUST, width=195)
    label(c, zh, 435, 399, ("分组绘制", "Grouped motifs"), size=25, width=218)
    basin(c, 65, 563, 1.05)
    path(c, "M390 673h25l22-36", RUST, width=2.5)
    label(c, zh, 441, 639, ("外壁上半部", "Upper outer wall"), color=RUST, size=25, width=223)
    label(c, zh, 420, 711, ("连缀的纹带", "Repeating band"), size=25, width=249)
    band(c, 439, 727, 53, 3)
    return c


def edges_plate(fonts, zh):
    c = base.plate(fonts, "edges", zh, ("到了边缘，比较什么", "What to compare at the margins"),
                   ("三处材料，各有出土背景", "Three comparisons with different kinds of evidence"))
    entries = [
        (RUST, SAND, ("西边：甘肃与青海", "West: Gansu and Qinghai"),
         ("大地湾、马家窑、瓦罐嘴", "Dadiwan, Majiayao, Waguanzui"),
         ("比胎土和手艺", "Compare clay and techniques"), "west"),
        (WATER, BLUE, ("南边：丹江与长江中游", "South: Dan and middle Yangtze"),
         ("下王岗二期、城头山早期大溪", "Xiawanggang II and early Daxi"),
         ("比陶器组合与地层", "Compare pottery groups and strata"), "south"),
        (PLUM, LILAC, ("东边：苏北的大汶口墓地", "East: Dawenkou graves in Jiangsu"),
         ("邳县大墩子与刘林", "Dadunzi and Liulin, Pizhou"),
         ("比墓中陶器怎样搭配", "Compare vessels placed together"), "east"),
    ]
    for index, (color, fill, head, sites, evidence, icon) in enumerate(entries):
        top = 145 + 211 * index
        c.box(34, top, 652, 190, fill, RULE, 8)
        c.box(56, top + 23, 128, 144, PAPER, color, 5)
        label(c, zh, 205, top + 51, head, size=29, color=color, width=461)
        label(c, zh, 205, top + 104, sites, size=25, width=461)
        label(c, zh, 205, top + 146, evidence, size=24, color=color, width=461)
        if icon == "west":
            path(c, f"M79 {top+64}q34 27 81 6l-11 63q-37-8-53-28Z", color, CLAY, 3)
            for x, y in [(103, 91), (125, 97), (139, 112), (113, 110), (107, 123), (134, 126)]:
                dot(c, x, top + y, 3, color)
        elif icon == "south":
            for y, shift in [(65, 0), (96, 6), (125, 11)]:
                path(c, f"M75 {top+y}q16-12 36-1t44 1m-57 {shift}l9 12", color, width=3)
        else:
            c.box(77, top + 54, 85, 79, "none", color, 3)
            for x, y, rx, ry in [(105, 84, 15, 11), (133, 107, 17, 12), (104, 111, 9, 8)]:
                ellipse(c, x, top + y, rx, ry, LILAC, color, 3)
    return c


def succession_plate(fonts, zh):
    c = base.plate(fonts, "succession", zh, ("旧办法延续，各地再分岔", "Village traditions take different paths"),
                   ("由早到晚示意，各地分界时间不同", "Earlier to later, with different local boundaries"))
    for y, color, fill, title, line in [
        (146, MOSS, GREEN, ("较早旱作村落", "Earlier dryland villages"),
         ("白家、大地湾早期", "Baijia and early Dadiwan")),
        (283, RUST, SAND, ("仰韶早期", "Early Yangshao"), ("半坡、姜寨一期", "Banpo and Jiangzhai Phase I")),
        (420, RUST, SAND, ("仰韶中期", "Middle Yangshao"), ("庙底沟一类纹样传开", "Miaodigou designs spread")),
    ]:
        c.box(114, y, 492, 100, fill, color, 7)
        label(c, zh, 360, y + 39, title, size=30, color=color, align="middle", width=470)
        label(c, zh, 360, y + 76, line, size=25, align="middle", width=470)
    for y in (247, 384):
        c.arrow(360, y + 6, 360, y + 31, RUST, 3)
    c.arrow(359, 525, 206, 575, WATER, 3)
    c.arrow(361, 525, 514, 575, MOSS, 3)
    for x, color, fill, items in [
        (35, WATER, BLUE, [("豫西、晋南", "W. Henan, S. Shanxi"),
                          ("西王村等晚期遗存", "Late Xiwangcun finds"),
                          ("中原龙山（后续）", "Central Plains Longshan")]),
        (371, MOSS, GREEN, [("甘肃、青海", "Gansu and Qinghai"),
                           ("马家窑传统", "Majiayao tradition"), ("西部的地方序列", "Western sequence")]),
    ]:
        c.box(x, 580, 314, 198, fill, color, 8)
        label(c, zh, x + 157, 625, items[0], size=25, color=color, align="middle", width=290)
        label(c, zh, x + 157, 685, items[1], size=24, align="middle", width=290)
        label(c, zh, x + 157, 746, items[2], size=24, color=color, align="middle", width=290)
    return c


def social_card(fonts, zh):
    plates.WIDTH = 1200
    c = plates.Canvas(fonts, "social", "", "")
    c.box(0, 0, 1200, 630, "#f5ecda", "#f5ecda", 0)
    c.box(28, 28, 565, 574, "#e7d8b3", RULE, 7)
    dot(c, 133, 150, 53, "#dbaf65")
    path(c, "M29 306Q136 241 236 257Q326 195 443 228Q520 204 592 232V571H29Z", "#b69062", "#cdaa78", 2)
    path(c, "M29 346Q122 294 219 311Q296 272 425 284Q533 257 592 285V571H29Z", "#967c4e", "#ad9c6f", 2)
    path(c, "M29 395Q122 363 215 384Q325 325 445 346Q529 328 592 354V600H29Z", "#aa7d48", "#d3a670", 2)
    path(c, "M29 433Q105 391 221 415Q350 437 445 378Q515 350 592 373V407"
         "Q513 399 461 426Q370 494 212 464Q115 438 29 478Z", WATER, BLUE, 3)
    path(c, "M30 542q107-43 178-17m-179 53q117-28 219-11m197-48q68-29 142-15m-190 66q101-39 190-25",
         "#a77846", width=4)
    for x, y in [(84, 341), (122, 332), (161, 343)]:
        path(c, f"M{x} {y}v-11h20v11ZM{x-4} {y-10}l14-13 14 13Z", "#684c35", "#eee0b5", 2.4)
    ellipse(c, 324, 536, 194, 24, "#a77a52")
    basin(c, 107, 302, 1.31)

    label(c, zh, 632, 94, ("中国通史", "A General History of China"), size=30, color=RUST, width=523)
    label(c, zh, 632, 140, ("第一卷 · 第六章 · 第五节", "Volume I · Chapter 6 · Section 5"), size=23, width=523)
    lines = [(294, "花瓣纹"), (406, "越过河谷")] if zh else [(279, "Petals Across"), (369, "the Valleys")]
    for y, line in lines:
        c.text(629, y, line, 99 if zh else 70, 700, INK, max_width=530)
    label(c, zh, 632, 501, ("仰韶文化与黄河中游", "Yangshao and the Middle Yellow River"),
          size=26, color=MOSS, width=523)
    path(c, "M632 542h523", RULE, width=2)
    c.text(632, 580, "systemcraftlab.com", 23, 700, INK)
    defs = "".join(f'<path id="{key}" d="{shape}"/>' for key, shape in c.defs.items())
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630"><defs>{defs}</defs>{"".join(c.body)}</svg>'
    filename = plates.DESTINATION / f"social-{'zh' if zh else 'en'}.png"
    render = (
        "import sharp from 'sharp'; const chunks = [];"
        "for await (const chunk of process.stdin) chunks.push(chunk);"
        "await sharp(Buffer.concat(chunks)).png().toFile(process.argv[1]);"
    )
    subprocess.run(["node", "--input-type=module", "-e", render, str(filename)],
                   input=svg.encode(), cwd=SITE, check=True)


if __name__ == "__main__":
    fonts = base.Fonts()
    for draw in (map_plate, village_plate, pottery_plate, edges_plate, succession_plate):
        for zh in (False, True):
            draw(fonts, zh).save("zh" if zh else "en")
    for zh in (False, True):
        social_card(fonts, zh)
