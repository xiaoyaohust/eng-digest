"""Draw the bilingual Hangzhou Bay plates using the series' outlined labels."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("base", HERE.parent / "mixed-subsistence/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
base.plates.DESTINATION = HERE.parents[2] / "public/images/personal/hemudu-majiabang"
base.plates.HEIGHTS = {"map": 810, "houses": 910, "fields": 960, "objects": 965, "lineages": 850}

INK, WATER, MOSS, RUST, PAPER, RULE = (
    "#233f3b", "#2d6570", "#456344", "#914333", "#f7f1e3", "#beab8b"
)
LAND, SEA, WOOD, SAND, BONE, JADE = (
    "#e9debb", "#c7e0dc", "#92623e", "#d0ae77", "#f0e0b7", "#8eb397"
)
path, dot = base.path, base.dot


def label(c, zh, x, y, text, *, size=27, color=INK, align="start", width=None):
    c.text(x, y, text[0 if zh else 1], size, 700, color, align, max_width=width)


def dashed(c, shape, color, width=3):
    c.add(f'<path d="{shape}" fill="none" stroke="{color}" stroke-width="{width}" '
          'stroke-linecap="round" stroke-dasharray="7 7"/>')


def marker(c, x, y, number, color):
    dot(c, x, y, 15, color, PAPER)
    c.text(x, y + 7, str(number), 21, 700, PAPER, "middle")


def reed(c, x, y):
    path(c, f"M{x} {y}q-4-21-15-34m15 34q0-23 3-42m2 42q4-20 16-28", MOSS, width=2.4)


def map_plate(fonts, zh):
    c = base.plate(fonts, "map", zh, ("杭州湾两岸", "The shores of Hangzhou Bay"),
                   ("现代水系作参照，古海侵范围仅示意", "Modern waterways, with ancient flooding sketched"))
    c.box(34, 142, 652, 431, LAND, RULE, 7)
    # Positions are schematic. Numbered dots leave room for the neighboring Yuyao sites.
    path(c, "M540 143Q558 189 543 216T571 271Q609 293 685 283V143Z", WATER, SEA, 2)
    path(c, "M36 178Q119 158 180 164T305 179Q381 197 426 179T554 171",
         WATER, width=12)
    path(c, "M36 178Q119 158 180 164T305 179Q381 197 426 179T554 171",
         SEA, width=8)
    path(c, "M432 349Q504 313 563 311Q634 333 685 312V542Q637 531 605 491"
         "Q566 443 515 434Q458 416 404 409Q352 397 334 389Q370 388 432 349Z",
         WATER, SEA, 2.5)
    path(c, "M37 484Q94 460 148 469T253 445Q294 403 337 389", WATER, width=5)
    path(c, "M286 509Q344 497 382 506T511 499Q547 495 604 511", WATER, width=4)
    path(c, "M201 248Q188 223 219 222Q251 229 273 217Q287 239 271 251"
         "Q307 260 296 280Q269 314 241 292Q208 306 198 284Q178 273 201 248Z",
         WATER, SEA, 2.5)
    dashed(c, "M367 464Q415 448 444 459Q467 470 502 455Q547 454 575 477", RUST, 3)
    for x, y in [(76, 527), (112, 512), (137, 533), (181, 515), (210, 535),
                 (336, 537), (372, 545), (411, 554), (449, 537), (494, 549)]:
        path(c, f"M{x-13} {y}l13 -15 13 15m-8 1 10-10 10 10", "#888064", width=2)

    label(c, zh, 67, 214, ("长江", "Yangtze"), color=WATER)
    label(c, zh, 243, 279, ("太湖", "Lake Tai"), size=22, color=WATER, align="middle")
    label(c, zh, 57, 444, ("钱塘江", "Qiantang River"), color=WATER)
    label(c, zh, 539, 386, ("杭州湾", "Hangzhou Bay"), size=29, color=WATER, align="middle")
    label(c, zh, 311, 484, ("姚江", "Yao River"), size=24, color=WATER)
    label(c, zh, 285, 319, ("杭嘉湖平原", "Hangjiahu Plain"), color=MOSS)
    label(c, zh, 659, 183, ("北", "N"), size=24, align="middle")
    c.arrow(659, 223, 659, 192, INK, width=3)
    for i, (x, y) in enumerate([(322, 358), (246, 343), (207, 202), (311, 232), (348, 254)], 1):
        marker(c, x, y, i, MOSS)
    for i, (x, y) in enumerate([(470, 506), (517, 483), (487, 469), (289, 429)], 6):
        marker(c, x, y, i, RUST)

    groups = [
        (MOSS, ("太湖流域", "Lake Tai basin"),
         [("马家浜", "Majiabang"), ("罗家角", "Luojiajiao"), ("圩墩", "Weidun"),
          ("草鞋山", "Caoxieshan"), ("绰墩", "Chuodun")]),
        (RUST, ("宁绍平原及湾西", "Ningshao and bay head"),
         [("河姆渡", "Hemudu"), ("田螺山", "Tianluoshan"), ("井头山", "Jingtoushan"), ("跨湖桥", "Kuahuqiao")]),
    ]
    number = 1
    for column, (color, name, sites) in enumerate(groups):
        x = 48 + 325 * column
        label(c, zh, x, 609, name, size=25, color=color, width=299)
        for row, (cn, en) in enumerate(sites):
            label(c, zh, x, 644 + 31 * row, (f"{number}  {cn}", f"{number}  {en}"), size=25, width=290)
            number += 1
    dashed(c, "M374 777h23", RUST, 3)
    label(c, zh, 410, 784, ("古潮水进入的低地", "Ancient tidal reach"), size=23, color=RUST, width=248)
    return c


def houses_plate(fonts, zh):
    c = base.plate(fonts, "houses", zh, ("两种抬高住面的做法", "Two ways to raise a floor"),
                   ("剖面为示意，屋顶和墙面属复原", "Schematic sections, with roofs and walls inferred"))
    c.box(34, 139, 652, 315, "#ecede0", RULE, 10)
    label(c, zh, 53, 176, ("姚江谷地｜桩上铺板", "Yao valley | Floor on piles"), size=31, color=RUST)
    path(c, "M48 362Q148 345 231 365T431 372Q552 346 673 358V432H48Z", WATER, SEA, 2)
    path(c, "M48 406Q147 408 220 399T440 402Q543 407 673 394V437H48Z", WOOD, SAND, 2)
    for x in [126, 204, 292, 372]:
        path(c, f"M{x} 312v109l7 9 7-12V312Z", WOOD, "#ac784b", 3)
    path(c, "M112 328h286v14H112Z", WOOD, "#bd8f54", 3)
    path(c, "M131 243H372V328H131Z", WOOD, "#dfc391", 3)
    for x in range(150, 372, 22):
        path(c, f"M{x} 260v62", "#b29263", width=2)
    path(c, "M108 250L247 198l151 52-9 14H115Z", "#6f5337", "#b4844c", 3)
    path(c, "M114 319h281v12H114Z", "#6f5337", "#e8c88a", 3)
    c.arrow(514, 299, 406, 322, RUST, 2.5)
    label(c, zh, 527, 300, ("铺板", "Deck"), color=RUST)
    c.arrow(527, 340, 397, 356, WATER, 2.5)
    label(c, zh, 537, 337, ("水可通过", "Water passes"), size=21, color=WATER, width=132)

    c.box(34, 470, 652, 250, "#e7ebd7", RULE, 10)
    label(c, zh, 53, 508, ("太湖平原｜低土台上建屋", "Lake Tai | House on a low rise"), size=31, color=MOSS)
    path(c, "M48 656Q90 659 120 646Q155 626 196 623H354Q399 628 444 656"
         "Q477 662 498 678Q521 668 530 659Q580 649 674 657V704H48Z",
         WOOD, SAND, 2)
    path(c, "M162 629h231", "#72553b", width=7)
    path(c, "M184 580h191v45H184Z", WOOD, "#dfc391", 3)
    for x in range(198, 375, 20):
        path(c, f"M{x} 585v36", "#a78a5d", width=2)
    path(c, "M161 584L271 531l124 50-8 10H169Z", "#6f5337", "#a8804a", 3)
    path(c, "M483 673q17 13 37 0", WATER, width=4)
    c.arrow(540, 630, 503, 660, WATER, 2.5)
    label(c, zh, 548, 627, ("排水沟", "Drain"), color=WATER)
    label(c, zh, 55, 691, ("整过的地面", "Prepared ground"), size=25, color=INK)

    label(c, zh, 56, 773, ("企口板", "Interlocking planks"), size=27, color=RUST)
    label(c, zh, 373, 773, ("销钉穿过榫头", "Pin through a tenon"), size=27, color=RUST)
    path(c, "M55 794h106v10h39v29h-39v11H55ZM196 789h130v62H196v-10h-21v-8h35v-29"
         "h-35v-8h21Z", WOOD, "#d1a873", 3)
    path(c, "M380 803h112v-20h43v21h83v52h-83v-30h-43v30H380Z", WOOD, "#d1a873", 3)
    dot(c, 513, 803, 8, "#593b2a")
    c.arrow(573, 781, 529, 799, RUST)
    return c


def rice(c, x, y, size=1):
    c.add(f'<g transform="translate({x} {y}) scale({size})">')
    path(c, "M0 0Q-1-18 4-37M0 0q-6-18-17-24M0 0q9-24 19-27"
         "M4-37q14-3 17 4M6-34q7-3 12 4", MOSS, width=2.7)
    c.add("</g>")


def fields_plate(fonts, zh):
    c = base.plate(fonts, "fields", zh, ("田、沟、滩和林", "Fields, ditches, shallows, woods"),
                   ("田形据考古概括，工具用途有别", "Field layouts and tools drawn schematically"))
    c.box(34, 139, 652, 243, "#e0e7d5", RULE, 9)
    label(c, zh, 51, 176, ("田螺山｜整治低湿地", "Tianluoshan | Worked wet ground"), size=29, color=MOSS)
    path(c, "M56 331Q138 280 257 280Q377 277 484 246Q581 230 661 268V349"
         "Q597 367 512 346Q379 323 279 346Q178 369 56 350Z", WATER, SEA, 2.5)
    for x, y in [(114, 327), (158, 315), (209, 324), (260, 314), (307, 319),
                 (363, 305), (431, 298), (485, 317), (554, 289)]:
        rice(c, x, y, .84)
    path(c, "M564 225l61 94", WOOD, width=11)
    path(c, "M614 302Q628 296 638 315l15 29-31 16-13-39Z", WOOD, BONE, 2.5)
    path(c, "M614 308l15-10m-13 17 16-11m-14 16 16-10", "#725038", width=2.4)
    label(c, zh, 481, 219, ("装柄骨器", "Hafted bone tool"), size=23, color=RUST, width=188)

    c.box(34, 396, 652, 282, "#e7e7d1", RULE, 9)
    label(c, zh, 51, 433, ("草鞋山、绰墩｜小块浅田", "Caoxieshan and Chuodun | Small plots"), size=29, color=MOSS)
    path(c, "M77 538Q114 504 185 516T244 556Q220 588 138 587T77 538Z"
         "M277 535Q322 504 383 521L424 552Q398 597 323 588Q283 578 277 535Z"
         "M471 520Q527 485 587 509T638 553Q611 583 549 582Q500 569 471 520Z",
         MOSS, "#c4d5ab", 4)
    path(c, "M71 618Q129 612 205 626T352 619Q434 611 491 604T649 595M171 584l-2 36m186-32 8 29"
         "m179-38 6 22", WATER, width=9)
    for x, y in [(137, 570), (180, 558), (338, 570), (372, 563), (535, 553), (578, 559)]:
        rice(c, x, y, .58)
    c.arrow(100, 618, 149, 618, "#eaf7f4", 2.5)
    c.arrow(439, 611, 483, 606, "#eaf7f4", 2.5)
    label(c, zh, 58, 497, ("小田", "Plot"), size=24, color=MOSS)
    label(c, zh, 410, 655, ("水沟连接相邻低地", "Channels link low plots"), size=24, color=WATER, width=260)

    label(c, zh, 52, 736, ("田外的食物", "Food beyond the fields"), size=32)
    foods = [
        ("nut", ("橡子", "Acorns"), RUST),
        ("plants", ("菱角、芡实", "Aquatic nuts"), MOSS),
        ("fish", ("鱼", "Fish"), WATER),
        ("deer", ("鹿", "Deer"), RUST),
    ]
    for i, (icon, name, color) in enumerate(foods):
        x = 49 + i * 162
        dot(c, x + 71, 813, 45, "#e9dec3")
        if icon == "plants":
            path(c, f"M{x+45} 822q0-27 27-28 25 1 23 26q-19 12-50 2ZM{x+44} 802l-9-15"
                 f"m60 18 14-14M{x+72} 794v-10", MOSS, "#c4d5ab", 3)
        else:
            base.icon(c, icon, x + 32, 778, color, .75)
        label(c, zh, x + 71, 889, name, size=23, color=color, align="middle", width=150)
    label(c, zh, 52, 932, ("稻忙有时，水里和林里另有收获", "Harvests in the fields, water, and woods"), size=24)
    return c


def objects_plate(fonts, zh):
    c = base.plate(fonts, "objects", zh, ("锅、漆碗、牙雕与玉饰", "Pots, lacquer, ivory, and jade"),
                   ("器形为原创示意，大小不成比例", "Original sketches, objects drawn at different scales"))
    c.box(34, 139, 652, 325, "#efe5d2", RULE, 10)
    label(c, zh, 53, 181, ("河姆渡", "Hemudu"), size=33, color=RUST)
    # Plain cooking pot, lacquer bowl, and an abstract sketch of the ivory motif.
    path(c, "M77 233q63-18 125 0l-10 12q-3 18 9 42 18 57-63 63-77-2-60-61"
         "q9-23 9-44Z", "#1f2d2a", "#424b42", 4)
    path(c, "M79 234q62 13 123-1M95 260q44 10 93 0M92 305q49 12 97-1",
         "#8b9180", width=2.6)
    for x, y in [(99, 283), (110, 318), (119, 277), (135, 327), (152, 282), (173, 316), (182, 292)]:
        dot(c, x, y, 2, "#aeb09f")
    path(c, "M269 269Q336 282 411 269q-14 70-70 70-57 0-72-70Z", "#65382c", "#a64735", 4)
    path(c, "M269 269q70-24 142 0-71 23-142 0Z", "#65382c", "#bb6650", 4)
    path(c, "M303 326l-4 14h85l-4-14", "#65382c", "#97422e", 3)
    path(c, "M478 270q21-37 57-27l27 12 27-12q44-7 55 27l-5 58q-39 13-77 1"
         "q-38 12-78-1Z", WOOD, BONE, 3)
    dot(c, 562, 287, 18, "none", WOOD)
    dot(c, 562, 287, 10, "none", WOOD)
    for transform in ["", "translate(1124 0) scale(-1 1)"]:
        c.add(f'<g transform="{transform}">')
        path(c, "M496 315q17-30 34-30l8-12-14 3q-15-4-21-16-1 19 8 26Z",
             WOOD, "#dab880", 2.4)
        c.add("</g>")
    for x, (cn, en) in [(142, ("夹炭黑陶釜", "Blackware fu")),
                        (340, ("朱漆木碗", "Red lacquer bowl")),
                        (562, ("双鸟纹牙雕", "Ivory bird motif"))]:
        label(c, zh, x, 412, (cn, en), size=23, align="middle", width=195)

    c.box(34, 478, 652, 345, "#e9ead6", RULE, 10)
    label(c, zh, 53, 522, ("马家浜与太湖流域", "Majiabang and Lake Tai"), size=33, color=MOSS)
    path(c, "M85 589q57-16 106 0l-11 14q4 14 16 27l9 7-15 8q11 47-51 54"
         "-61-6-55-54l-14-8 11-8q12-16 13-26Z", "#70382a", "#be6248", 4)
    path(c, "M70 637q70 14 135 0M85 589q58 16 106 0", "#793f31", width=3.5)
    c.arrow(221, 600, 202, 630, RUST, 2.5)
    label(c, zh, 236, 598, ("腰沿", "Flange"), size=23, color=RUST)
    path(c, "M379 612a44 44 0 1 0 0 32l-19-8a23 23 0 1 1 0-16Z",
         MOSS, JADE, 3.5)
    path(c, "M471 587q79 58 166 1l11 24q-99 70-190-1Z", MOSS, JADE, 3.5)
    dot(c, 482, 607, 4, PAPER, MOSS)
    dot(c, 623, 608, 4, PAPER, MOSS)
    for x, (cn, en) in [(140, ("腰沿釜", "Flanged fu")),
                        (337, ("玉玦", "Jade jue")),
                        (551, ("玉璜（崧泽）", "Jade huang (Songze)"))]:
        label(c, zh, x, 747, (cn, en), size=24, align="middle", width=247)
    label(c, zh, 52, 790, ("早期有零星玉饰，崧泽墓中类型更多", "Early jade ornaments diversify by Songze"), size=24)
    c.box(34, 838, 652, 92, "#e9e2cf", RULE, 8)
    path(c, "M61 898h262", "#aa9779", width=3)
    path(c, "M81 876q9-12 23-8l11 9 3 13-15 1-7-7-13 2Z"
         "M111 873q32-15 68-4 26 9 53 6l63 5 9 7-16 3-57-2-57-2-46-3Z",
         WOOD, BONE, 3)
    path(c, "M129 874q14 3 18 7l-12 12-23-2", WOOD, width=2)
    label(c, zh, 344, 876, ("草鞋山：俯身直肢葬", "Caoxieshan: face down"), size=24)
    label(c, zh, 344, 907, ("墓葬姿态示意", "Extended limbs"), size=23, color=MOSS)
    return c


def lineages_plate(fonts, zh):
    c = base.plate(fonts, "lineages", zh, ("杭州湾两岸的前后", "Two regional sequences"),
                   ("年代为约数，竖向位置表示时间", "Approximate ages, ordered vertically in cal BP"))
    c.box(138, 150, 250, 662, "#efe3cf", RULE, 9)
    c.box(400, 150, 286, 662, "#e6ead3", RULE, 9)
    label(c, zh, 153, 191, ("宁绍及湾西", "South and bay head"), size=21, color=RUST, width=228)
    label(c, zh, 417, 191, ("环太湖", "Around Lake Tai"), size=25, color=MOSS)
    # Same linear scale on both sides. The precursor boxes are references to two
    # distinct earlier sites, with no line asserting direct descent.
    def y(age):
        return 224 + (8300 - age) * .137

    for age in [8300, 7600, 7000, 5800, 5300, 5000, 4300]:
        v = y(age)
        c.text(116, v + 7, str(age), 23, 700, INK, "end")
        dashed(c, f"M125 {v:.1f}H674", "#b3a991", 1.3)

    c.box(151, y(8300), 220, y(7800) - y(8300), "#f7efd9", RUST, 6)
    label(c, zh, 163, y(8300) + 30, ("井头山", "Jingtoushan"), size=25, color=RUST)
    label(c, zh, 163, y(8300) + 55, ("潮间带贝丘", "Shell midden"), size=22, color=RUST)
    label(c, zh, 163, y(7600) + 18, ("跨湖桥滨海稻作", "Kuahuqiao rice"), size=24, color=RUST)

    south, north = (151, 220, RUST), (415, 256, MOSS)
    bands = [
        (south, 7000, 5000, "#ead0b8", ("河姆渡", "Hemudu"),
         [(42, ("木屋、骨器与稻田", "Timber and fields")), (190, ("晚期聚落重组", "Villages reorganize"))]),
        (north, 7000, 5800, "#d0dcac", ("马家浜", "Majiabang"),
         [(50, ("红陶、浅田和墓地", "Pots, plots, cemeteries"))]),
        (north, 5800, 5300, "#c6d7b9", ("崧泽", "Songze"),
         [(30, ("墓葬差异扩大", "Graves differ more"))]),
        (north, 5300, 4300, "#acc7a6", ("良渚", "Liangzhu"),
         [(48, ("治水和用玉扩大", "Waterworks and jade"))]),
    ]
    for (x, width, color), start, end, fill, name, annotations in bands:
        top = y(start)
        c.box(x, top + 3, width, y(end) - top - 6, fill, color, 6)
        label(c, zh, x + 13, top + 29, name, size=25, color=color)
        for offset, annotation in annotations:
            label(c, zh, x + 13, top + 23 + offset, annotation, size=22, width=width - 23)
    c.arrow(363, 546, 417, 546, WATER, width=3)
    c.arrow(415, 559, 361, 559, WATER, width=3)
    label(c, zh, 164, 722, ("南岸有田延续", "Fields still in use"), size=24, color=RUST)
    label(c, zh, 164, 751, ("跨入良渚时期", "into Liangzhu times"), size=23, color=RUST)
    return c


if __name__ == "__main__":
    fonts = base.Fonts()
    for draw in (map_plate, houses_plate, fields_plate, objects_plate, lineages_plate):
        for zh in (False, True):
            draw(fonts, zh).save("zh" if zh else "en")
