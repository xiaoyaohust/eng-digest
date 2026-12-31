"""Draw the Daxi plates and render both social cards.

Run with Python fonttools and the site's npm dependencies installed.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = spec_from_file_location("base", HERE.parent / "mixed-subsistence/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
plates = base.plates
plates.DESTINATION = SITE / "public/images/personal/daxi-middle-yangtze"
plates.HEIGHTS = dict.fromkeys(("map", "water", "burials", "pottery", "succession"), 760)
plates.HEIGHTS["social"] = 630

INK, PAPER, RULE = "#27372b", "#f7f1e3", "#beab8b"
MOSS, RUST, WATER, EARTH = "#496044", "#8f3f2b", "#2b6469", "#805638"
FIELD, CLAY, SILT, PALE = "#b9bf87", "#cb9765", "#e6cb9f", "#eae8cf"
BLUE, WHITE, BONE, JADE = "#c3dfdc", "#f8eed1", "#f6e3bf", "#92b497"
path, dot = base.path, base.dot


def label(c, zh, x, y, words, *, size=27, color=INK, align="start", width=620):
    c.text(x, y, words[0 if zh else 1], size, 700, color, align, max_width=width)


def map_plate(fonts, zh):
    c = base.plate(fonts, "map", zh, ("三峡出口与两湖平原", "Below the Three Gorges"),
                   ("遗址点位及现代水系示意", "Approximate sites and modern waterways"))
    c.box(36, 142, 648, 390, "#eadfbd", RULE, 8)
    path(c, "M45 243Q145 193 262 228Q321 259 349 310Q246 352 146 337L45 316Z",
         "#cad0a5", "#cad0a5", 2)
    path(c, "M356 237Q445 207 549 224Q611 242 673 267V417Q532 446 460 396Q383 384 359 328Z",
         "#dce0b7", "#dce0b7", 2)
    path(c, "M345 415Q422 389 540 417Q632 443 637 519H322Q316 461 345 415Z",
         "#d9dfb8", "#d9dfb8", 2)
    for x, y in [(62, 272), (92, 248), (145, 241), (183, 250), (226, 276), (262, 291),
                 (67, 335), (139, 339), (194, 362), (245, 353), (102, 428), (118, 450),
                 (178, 409), (239, 438), (256, 459), (285, 480)]:
        path(c, f"M{x} {y}l11 -15 13 14m-4 1 7-10 9 11", "#92855c", width=2.4)
    path(c, "M65 311Q108 301 152 309T230 302Q278 288 320 324T390 377"
         "Q413 389 439 375T481 391Q502 404 533 405T582 371Q610 344 676 347",
         WATER, width=9)
    path(c, "M65 311Q108 301 152 309T230 302Q278 288 320 324T390 377"
         "Q413 389 439 375T481 391Q502 404 533 405T582 371Q610 344 676 347",
         "#86bcb7", width=4)
    path(c, "M344 153Q400 163 432 184T485 217Q551 227 571 263Q581 321 616 351", WATER, width=4.5)
    path(c, "M532 406q-10 12-25 18q-22-6-42 13q-13 16 10 24q-17 16 7 26"
         "q19 3 39-13q26 13 43-9q15-24-17-38Z", WATER, BLUE, 3)
    path(c, "M322 449Q405 429 478 453M325 503Q397 491 483 474", WATER, width=3)
    label(c, zh, 66, 202, ("峡江", "Gorge country"), size=31, color=MOSS)
    label(c, zh, 350, 267, ("江汉平原", "Jianghan Plain"), size=29, color=MOSS)
    label(c, zh, 289, 524, ("洞庭湖平原", "Dongting Plain"), size=28, color=MOSS)
    label(c, zh, 516, 198, ("汉水", "Han River"), color=WATER)
    label(c, zh, 520, 387, ("长江", "Yangtze"), size=24, color=WATER, align="middle")
    if zh:
        c.text(621, 454, "洞庭湖", 24, 700, WATER, "middle")
    else:
        c.text(621, 439, "Lake", 24, 700, WATER, "middle")
        c.text(621, 468, "Dongting", 24, 700, WATER, "middle")
    label(c, zh, 655, 188, ("北", "N"), size=24, align="middle")
    c.arrow(655, 224, 655, 198, INK)
    label(c, zh, 240, 176, ("向北接仰韶分布区", "Toward Yangshao"), size=24, color=RUST, align="middle")
    label(c, zh, 661, 524, ("往杭州湾", "To Hangzhou Bay"), size=21, color=RUST, align="end")

    sites = [
        (116, 311, -3, 28, ("巫山大溪", "Daxi, Wushan")),
        (273, 301, 0, -29, ("宜昌中堡岛", "Zhongbaodao, Yichang")),
        (320, 324, -9, 32, ("宜都红花套", "Honghuatao, Yidu")),
        (372, 362, 23, -21, ("枝江关庙山", "Guanmiaoshan, Zhijiang")),
        (380, 443, -14, -19, ("澧县城头山", "Chengtoushan, Li County")),
        (440, 443, -21, 27, ("安乡汤家岗", "Tangjiagang, Anxiang")),
    ]
    c.box(36, 554, 648, 178, PAPER, RULE, 8)
    for index, (x, y, dx, dy, name) in enumerate(sites, 1):
        path(c, f"M{x} {y}l{dx} {dy}", RUST, width=2.3)
        dot(c, x, y, 4, RUST)
        dot(c, x + dx, y + dy, 14, RUST, PAPER)
        c.text(x + dx, y + dy + 8, str(index), 23, 700, PAPER, "middle")
        col, row = divmod(index - 1, 3)
        lx, ly = 57 + col * 323, 600 + row * 50
        dot(c, lx + 13, ly - 9, 13, RUST)
        c.text(lx + 13, ly - 1, str(index), 21, 700, PAPER, "middle")
        label(c, zh, lx + 34, ly, name, size=23, width=275)
    return c


def rice(c, x, y, size=1):
    c.add(f'<g transform="translate({x} {y}) scale({size})">')
    path(c, "M0 0q-5-15-16-24M0 0V-34M0 0q8-18 16-23M0-34q11-4 16 5m-12-5 3 5m4-3 3 5", MOSS, width=2.9)
    c.add("</g>")


def water_plate(fonts, zh):
    c = base.plate(fonts, "water", zh, ("住在岗上，耕在低处", "Houses above, fields below"),
                   ("上图为示意，下图表示城头山层位", "Village sketch above, Chengtoushan section below"))
    c.box(36, 144, 648, 326, "#e8ecda", RULE, 9)
    path(c, "M48 311Q126 261 224 278Q271 292 309 346T405 395H672V455H48Z",
         EARTH, SILT, 3)
    path(c, "M48 378Q192 331 290 378Q352 421 449 427H672", EARTH, width=2)
    path(c, "M354 389Q423 374 494 395L566 408V435H398Z", WATER, BLUE, 2)
    path(c, "M525 405Q589 365 672 363V447H548Z", WATER, BLUE, 2)
    path(c, "M361 402q35-5 51-2m43 14h45m62-23h41m-16 35h54", WATER, width=2)
    for x, y in [(380, 389), (412, 390), (442, 394), (471, 398), (438, 414), (468, 419), (503, 424)]:
        rice(c, x, y, .7)
    for x, y, s in [(178, 275, .92), (100, 281, .72), (244, 288, .62)]:
        c.add(f'<g transform="translate({x} {y}) scale({s})">')
        path(c, "M-36 0v-44h72v44Z", EARTH, WHITE, 3.2)
        path(c, "M-44-39L0-73l45 34Z", EARTH, CLAY, 3.3)
        path(c, "M-7 0v-22h14V0m-30 0h46", EARTH, "#ae7957", 3)
        c.add("</g>")
    base.icon(c, "fish", 578, 386, WATER, .58)
    label(c, zh, 100, 333, ("岗地居住面", "House floors"), color=EARTH)
    label(c, zh, 353, 317, ("浅洼稻田", "Paddy"), color=MOSS)
    label(c, zh, 564, 326, ("水边渔获", "Fishing"), color=WATER)
    c.arrow(397, 328, 396, 353, MOSS)
    c.arrow(602, 337, 601, 359, WATER)
    c.box(48, 424, 354, 31, "#f3e6ca", "none", 3)
    label(c, zh, 56, 448, ("涨落影响下田和下水的时机", "Water levels shape the work"), size=24, width=336)

    c.box(36, 486, 648, 246, "#f3e6ca", RULE, 9)
    label(c, zh, 54, 525, ("城头山｜东墙下的稻田", "Chengtoushan: beneath the east wall"), size=28)
    path(c, "M54 653h612v62H54Z", EARTH, SILT, 2.4)
    path(c, "M56 659h126q45 1 58-15q13-12 28 1q16 15 52 15h280v18H56Z", MOSS, FIELD, 3.5)
    path(c, "M233 647q52-24 91-72q45-52 105-27q34 13 74 50q41 34 97 55H276Z",
         EARTH, CLAY, 3)
    path(c, "M269 640q50-30 71-56q43-38 81-20q41 13 61 39"
         "m-185 34q63-41 116-33q42 7 72 24m-114-58q29-5 47 3",
         "#ad704b", width=4)
    label(c, zh, 465, 563, ("大溪早期土墙", "Early Daxi wall"), size=24, color=RUST, width=187)
    c.arrow(514, 573, 479, 590, RUST)
    label(c, zh, 75, 700, ("汤家岗时期田埂", "Tangjiagang field bank"), size=25, color=MOSS)
    c.arrow(190, 678, 227, 651, MOSS)
    return c


def skeleton(c, x, y, flexed):
    c.add(f'<g transform="translate({x} {y})">')
    dot(c, 43, 51, 20, BONE, EARTH)
    path(c, "M59 50q10 3 13 1h95m-84-17q-16 16 0 35m10-40q-17 20 0 44"
         "m12-40q-16 19 0 38m12-34q-13 14 0 30m42-33q21 1 17 19q0 18-18 15"
         "M80 39l35-17 32 16M80 62l41 20 29-18", BONE, width=8)
    if flexed:
        path(c, "M171 40l-25-28 66 9m-40 41l-27 30 68-19m-2-54 12 4m-12 50 12-5", BONE, width=8)
    else:
        path(c, "M169 41l66-11 65 4m-131 27 66 13 65-2m-1-38 13-5m-13 44 13 6", BONE, width=8)
    c.add("</g>")


def burials_plate(fonts, zh):
    c = base.plate(fonts, "burials", zh, ("两种入土的姿势", "Two burial postures"),
                   ("骨架与随葬品位置均为示意", "Postures and find positions are schematic"))
    c.box(36, 144, 648, 277, "#ede6d2", RULE, 8)
    label(c, zh, 55, 190, ("巫山大溪｜早期仰身屈肢", "Daxi at Wushan: flexed on the back"), size=29)
    c.box(56, 211, 307, 144, "#856548", "#a08359", 24)
    skeleton(c, 72, 225, True)
    base.icon(c, "fish", 415, 227, WATER, .6)
    base.icon(c, "fish", 520, 227, WATER, .6)
    label(c, zh, 392, 305, ("M153 双臂下各有鱼骨", "M153: fish under each arm"), size=22, width=276)
    label(c, zh, 55, 393, ("葬式为例图，M153 的鱼骨单列", "Posture example, with separate M153 finds"), size=25)
    c.box(36, 445, 648, 287, "#e6ebd8", RULE, 8)
    label(c, zh, 55, 494, ("城头山 M678｜仰身直肢", "Chengtoushan M678: extended"), size=28)
    c.box(56, 526, 390, 146, "#856548", "#a08359", 24)
    skeleton(c, 78, 548, False)
    path(c, "M138 583q11 4 9 16m-2-16q11 4 9 16", JADE, width=4)
    for y in (555, 576):
        path(c, f"M530 {y}q28 36 56 0l-8-4q-21 22-40 0Z", MOSS, JADE, 2.5)
    path(c, "M480 637H142v-27", JADE, width=2.5)
    c.arrow(142, 610, 150, 595, JADE, 2.5)
    label(c, zh, 464, 646, ("颈部两件玉璜", "Two jade pendants"), size=23, color=MOSS, width=206)
    label(c, zh, 55, 708, ("两种姿势都见于大溪文化堆积", "Both postures occur in Daxi contexts"), size=25)
    return c


def pottery_plate(fonts, zh):
    c = base.plate(fonts, "pottery", zh, ("白盘、红釜与黑彩罐", "White dish, red pot, painted jar"),
                   ("不同遗址和单位，器形为示意", "Different contexts, with the forms drawn schematically"))
    c.box(36, 144, 648, 287, "#ece9d8", RULE, 8)
    label(c, zh, 55, 188, ("汤家岗｜戳印圈足白陶盘", "Tangjiagang: stamped white dish"), size=29)
    path(c, "M70 260q141-33 288 0q-32 63-115 67l12 22h-87l11-22q-77-7-109-67Z", EARTH, WHITE, 3.5)
    path(c, "M70 260q150 30 288 0M180 327q32 4 62 0", EARTH, width=2.8)
    for y, first, last in [(280, 95, 340), (291, 113, 322), (302, 139, 295)]:
        for x in range(first, last, 10):
            dot(c, x, y, 1.9, EARTH)
    dot(c, 519, 281, 75, WHITE, EARTH)
    dot(c, 519, 281, 64, "#f0e2ba", EARTH)
    path(c, "M519 230l10 26 26-11-11 26 26 10-26 10 11 26-26-11-10 26"
         "-10-26-26 11 11-26-26-10 26-10-11-26 26 11Z", EARTH, width=3)
    label(c, zh, 209, 397, ("圈足与盘身戳印", "Ring foot and stamps"), size=24, color=EARTH, align="middle")
    label(c, zh, 519, 397, ("外底八角星", "Star on underside"), size=24, color=EARTH, align="middle")

    c.box(36, 451, 648, 281, "#f1e0cb", RULE, 8)
    label(c, zh, 55, 497, ("城头山｜H315 同坑器物", "Chengtoushan: from pit H315"), size=29)
    path(c, "M110 554q110-21 221 0l-4 13-28 5q47 34 1 79q-29 26-78 25q-56 1-87-27"
         "q-42-42 6-76l-28-7Z", RUST, CLAY, 3.5)
    path(c, "M110 554q110 24 221 0", RUST, width=3)
    for x, y in [(143, 606), (153, 634), (166, 599), (175, 647), (194, 620), (208, 652),
                 (224, 601), (244, 630), (263, 605), (283, 644), (293, 616)]:
        dot(c, x, y, 2, "#95623e")
    path(c, "M425 552q86-17 175 0l-6 12-36 3q-10 23 17 49l33 24h-188l33-23"
         "q28-26 16-49l-36-4Z", RUST, "#c98563", 3.5)
    path(c, "M430 561q82 14 166 0m-143 56q59 8 122 0M466 580q9 14 23 8q18-9 21 7"
         "q4 12 23 6q15-5 22 9", "#38312a", width=6)
    label(c, zh, 220, 712, ("粗泥红陶釜", "Coarse red cooking pot"), size=24, color=RUST, align="middle")
    label(c, zh, 518, 712, ("红胎黑彩罐残件", "Red jar with black paint"), size=24, color=RUST, align="middle")
    return c


def succession_plate(fonts, zh):
    c = base.plate(fonts, "succession", zh, ("地方序列怎样接到后来", "How the local sequences join"),
                   ("由早到晚示意，时期边界随地区而异", "Earlier to later, with phases varying by region"))
    for x, head, first, later, end, color, tint in [
        (36, ("澧阳平原及峡江", "Liyang Plain and gorges"), ("汤家岗／柳林溪", "Tangjiagang / Liulinxi"),
         ("大溪", "Daxi"), ("保留旧址与用地经验", "Sites and land use endure"), RUST, "#eed7c1"),
        (374, ("汉水以东", "East of the Han"), ("边畈等遗存", "Bianfan finds"),
         ("油子岭", "Youziling"), ("器物组合向外传播", "Pottery forms spread"), WATER, "#d9e8e3"),
    ]:
        c.box(x, 145, 310, 354, "#f5ecd9", RULE, 8)
        label(c, zh, x + 155, 192, head, size=25, width=282, align="middle")
        for y, name in [(217, first), (336, later)]:
            c.box(x + 17, y, 276, 71, tint, color, 5)
            label(c, zh, x + 155, y + 45, name, size=24, width=254, color=color, align="middle")
        c.arrow(x + 155, 294, x + 155, 326, color, 3)
        label(c, zh, x + 155, 463, end, size=22, width=270, align="middle")
    c.arrow(346, 369, 374, 369, WATER, 2.4)
    c.arrow(374, 385, 346, 385, RUST, 2.4)
    c.arrow(192, 501, 318, 553, RUST, 3)
    c.arrow(529, 501, 403, 553, WATER, 3)
    for y, title, color, fill in [
        (559, ("屈家岭", "Qujialing"), MOSS, "#dfe6c9"),
        (669, ("石家河", "Shijiahe"), INK, "#ebe5ce"),
    ]:
        c.box(174, y, 372, 63, fill, color, 6)
        label(c, zh, 360, y + 40, title, size=30, color=color, align="middle")
    c.arrow(360, 628, 360, 661, MOSS, 3)
    return c


def social_card(fonts, zh):
    # Outline the same bundled glyphs as the plates, then flatten to PNG in sharp.
    plates.WIDTH = 1200
    c = plates.Canvas(fonts, "social", "", "")
    c.box(0, 0, 1200, 630, "#f5ecda", "#f5ecda", 0)
    c.box(28, 28, 565, 574, "#e4e2c7", RULE, 7)
    dot(c, 139, 149, 50, "#d5a56a")
    path(c, "M29 303q70-68 150-56q55-71 142-39q81-55 155-13q63-24 116 13v146H29Z",
         "#babf99", "#babf99", 2)
    path(c, "M29 347q103-53 198-27q95 10 167-46q101-28 198-21v100H29Z", "#9dab86", "#9dab86", 2)
    path(c, "M29 365q111-24 221 14h342v199H29Z", "#99c2bb", BLUE, 2)
    path(c, "M30 443q123-55 233-22h144q101-88 185-65v246H30Z", EARTH, SILT, 2)
    path(c, "M30 482q102-39 205-16l40-1q40-20 57-7q23 19 61 21h199v26H30Z", MOSS, FIELD, 3)
    path(c, "M244 454q74-31 117-116q54-85 110-59q51 17 78 66l43 68v80l-134-7-126-13Z",
         EARTH, CLAY, 4)
    path(c, "M289 446q54-40 84-96q42-62 83-50q41 13 70 55l52 72m-217 16"
         "q53-77 127-57q43 14 83 58m-171-84q27-31 58-21", "#ac6b46", width=5)
    path(c, "M37 545q106-40 227-11q150 28 324-18M35 566q129-29 259-3q157 16 296-16",
         "#9f8055", width=3)
    for x, y, s in [(76, 452, 1.07), (107, 442, 1.12), (139, 438, 1.14), (172, 436, 1.08),
                    (204, 441, .95), (112, 465, 1.02), (180, 459, 1.15), (224, 464, .85)]:
        rice(c, x, y, s)
    path(c, "M61 382h71m39 6h85m-191 13h46m57 2h67", WATER, width=2.6)

    label(c, zh, 639, 92, ("中国通史", "A General History of China"), size=31, color=RUST, width=510)
    label(c, zh, 639, 137, ("第一卷 · 第六章 · 第四节", "Volume I · Chapter 6 · Section 4"), size=24, width=510)
    if zh:
        for y, line in [(298, "田埂埋在"), (407, "城墙下")]:
            c.text(631, y, line, 104, 700, INK, max_width=518)
    else:
        for y, line in [(279, "Beneath"), (365, "the Wall,"), (451, "a Paddy Bank")]:
            c.text(632, y, line, 72, 700, INK, max_width=527)
    label(c, zh, 639, 506, ("大溪文化与长江中游", "Daxi and the Middle Yangtze"), size=31, color=MOSS, width=510)
    path(c, "M639 541h513", RULE, width=2)
    c.text(639, 578, "systemcraftlab.com", 23, 700, INK)
    defs = "".join(f'<path id="{key}" d="{shape}"/>' for key, shape in c.defs.items())
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630"><defs>{defs}</defs>{"".join(c.body)}</svg>'
    output = plates.DESTINATION / f"social-{'zh' if zh else 'en'}.png"
    render = (
        "import sharp from 'sharp'; const chunks = [];"
        "for await (const chunk of process.stdin) chunks.push(chunk);"
        "await sharp(Buffer.concat(chunks)).png().toFile(process.argv[1]);"
    )
    subprocess.run(["node", "--input-type=module", "-e", render, str(output)],
                   input=svg.encode(), cwd=SITE, check=True)


if __name__ == "__main__":
    fonts = base.Fonts()
    for draw in (map_plate, water_plate, burials_plate, pottery_plate, succession_plate):
        for zh in (False, True):
            draw(fonts, zh).save("zh" if zh else "en")
    for zh in (False, True):
        social_card(fonts, zh)
