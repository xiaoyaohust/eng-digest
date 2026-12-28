"""Render the five illustrated plates with outlined text in both languages."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
spec = spec_from_file_location("plates", HERE.parent / "early-pottery/generate.py")
plates = module_from_spec(spec)
spec.loader.exec_module(plates)
plates.DESTINATION = SITE / "public/images/personal/mixed-subsistence"
plates.HEIGHTS = {"map": 815, "evidence": 715, "regions": 815, "seasons": 815, "transition": 740}

INK, PAPER, MUTED, RULE = "#26392e", "#f7f1e3", "#4d6055", "#cebea5"
RUST, MOSS, WATER, PLUM = "#883c2d", "#3d663f", "#215d69", "#694465"
COLORS = (RUST, MOSS, WATER, PLUM)
TINTS = ("#f1dcce", "#e3ead1", "#d9e8e7", "#eee0ea")


class Fonts(plates.Fonts):
    """Use the bundled Noto Sans SC outline for every label."""

    def __init__(self):
        font = TTFont(SITE / "scripts/fonts/NotoSansSC-Regular.ttf")
        self.faces = dict.fromkeys((500, 700), (font, font.getGlyphSet(), font.getBestCmap(), font["hmtx"]))


def path(c, d, stroke=INK, fill="none", width=3):
    c.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" '
          'stroke-linecap="round" stroke-linejoin="round"/>')


def dot(c, x, y, radius, color, stroke="none"):
    c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{color}" stroke="{stroke}" stroke-width="2"/>')


def plate(fonts, name, zh, titles, subtitles):
    title, subtitle = (titles[0], subtitles[0]) if zh else (titles[1], subtitles[1])
    c = plates.Canvas(fonts, name, title, subtitle)
    c.box(0, 0, 720, c.height, PAPER, PAPER, 15)
    c.box(13, 13, 694, c.height - 26, PAPER, RULE, 9)
    c.text(34, 62, title, 37, 700, INK, max_width=652)
    c.text(36, 100, subtitle, 24, 500, MUTED, max_width=650)
    path(c, "M34 120H686", RULE, width=2)
    return c


def icon(c, name, x, y, color, scale=1):
    c.add(f'<g transform="translate({x} {y}) scale({scale})">')
    drawings = {
        "grain": ("M45 82Q60 46 54 10M50 63Q29 62 16 36Q41 38 53 54"
                  "M55 47Q72 47 84 23Q65 26 56 38M53 30Q34 27 28 9Q45 14 54 24"
                  "M55 18Q69 16 75 3Q59 4 55 12"),
        "fish": ("M11 43Q41 3 75 38L96 22V64L75 49Q41 83 11 43Z"
                 "M39 31Q48 43 39 55M24 41h1"),
        "nut": ("M27 36Q22 58 52 78Q84 58 77 36M22 37Q23 17 53 18Q82 19 84 37"
                 "Q52 50 22 37ZM50 18Q52 8 64 4M32 28l8 5m10-9 8 8m10-7 6 5"),
        "deer": ("M21 52Q31 36 65 45L72 25L76 16L84 20L91 20L97 29L85 34L74 54"
                 "L70 75M31 55L28 77M47 58L49 75M66 54L62 76M79 19L74 6M82 20L86 5"
                 "M78 14L67 10M86 12L94 7M23 50L13 43"),
        "sieve": ("M13 21H88L80 58H21ZM24 33H78M26 45H76M37 23L41 57"
                  "M57 23L54 57M74 23L66 57M35 70h1m15 6h1m17-9h1"),
        "bone": ("M24 55Q15 56 13 63Q9 72 18 75Q24 80 31 73"
                 "Q41 84 45 74Q48 68 42 61L64 39Q75 46 80 38"
                 "Q84 30 76 26Q85 17 75 12Q66 8 62 15Q54 11 50 19Q46 26 53 31Z"),
        "isotope": ("M24 16Q38 2 50 16Q62 2 76 16Q84 25 78 44L66 75Q60 82 56 70"
                    "L50 51L44 70Q40 82 34 75L22 44Q16 25 24 16ZM34 34H66M39 45H62"),
        "jar": "M33 11H69M37 12V26Q17 38 24 64Q29 80 51 81Q73 80 78 64Q85 38 65 26V12M27 47Q51 58 75 47",
        "water": "M11 29Q21 18 31 29T51 29T71 29T91 29M11 47Q21 36 31 47T51 47T71 47T91 47M11 65Q21 54 31 65T51 65T71 65T91 65",
    }
    path(c, drawings[name], color, width=4)
    c.add("</g>")


def map_plate(fonts, zh):
    c = plate(fonts, "map", zh, ("四个区域的取食范围", "Four regions, four catchments"),
              ("现代河流与海岸线作方位参照", "Modern rivers and coastlines for orientation"))
    c.box(34, 139, 652, 460, "#d9e9e9", RULE, 10)
    c.add('<clipPath id="map-window"><rect x="35" y="140" width="650" height="458" rx="9"/></clipPath>')
    c.add('<g clip-path="url(#map-window)">')

    def project(lon, lat):
        return 34 + (lon - 103.4) * 25.4, 139 + (44.6 - lat) * 19.7

    def geometry(coords, closed=False):
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in (project(*pair) for pair in coords)) + ("Z" if closed else "")

    data = json.loads(plates.GEOGRAPHY.read_text())
    for land in data["land"]:
        path(c, geometry(land, True), "#9a8d73", "#e8dfc9", 1.5)
    for river in data["rivers"]:
        if river["name"] in ("Yellow", "Yangtze"):
            for segment in river["lines"]:
                path(c, geometry(segment), "#679ca6", width=3)

    # Offsets leave room for numbered markers when sites share a narrow valley.
    markers = [
        (105.9, 35.0, 0, -20, 0), (113.6, 33.6, 0, 28, 0),
        (112.1, 32.7, -17, 18, 1), (121.4, 30.0, 20, 18, 1),
        (120.8, 42.3, 25, 20, 2), (120.7, 42.4, -23, -17, 2),
        (110.4, 25.2, -6, -19, 3), (108.5, 22.7, 14, 14, 3),
    ]
    for index, (lon, lat, dx, dy, group) in enumerate(markers, 1):
        x, y = project(lon, lat)
        color = COLORS[group]
        dot(c, x, y, 4, color)
        path(c, f"M{x:.1f} {y:.1f}l{dx} {dy}", color, width=1.5)
        dot(c, x + dx, y + dy, 15, color, PAPER)
        c.text(x + dx, y + dy + 8, str(index), 23, 700, "white", "middle")
    c.text(631, 169, "北" if zh else "N", 22, 700, INK, "middle")
    c.arrow(631, 205, 631, 177, INK)
    c.add("</g>")
    groups = [
        ("黄河与淮河上游", "大地湾、贾湖", "Yellow and upper Huai", "Dadiwan, Jiahu"),
        ("长江中下游", "八里岗、田螺山", "Middle and lower Yangtze", "Baligang, Tianluoshan"),
        ("辽西和邻近地区", "兴隆洼、兴隆沟", "West Liao region", "Xinglongwa, Xinglonggou"),
        ("岭南河谷", "甑皮岩、顶蛳山", "Lingnan river valleys", "Zengpiyan, Dingsishan"),
    ]
    for i, (cn_head, cn_sites, en_head, en_sites) in enumerate(groups):
        x, y = 37 + (i % 2) * 327, 612 + (i // 2) * 87
        c.box(x, y, 319, 80, TINTS[i], TINTS[i], 7)
        c.text(x + 12, y + 31, cn_head if zh else en_head, 24, 700, COLORS[i], max_width=295)
        c.text(x + 12, y + 62, f"{2*i+1}, {2*i+2}  " + (cn_sites if zh else en_sites),
               20, 500, INK, max_width=295)
    c.save("zh" if zh else "en")


def strip(c, y, height, kind, color, tint, heading, lines, zh):
    c.box(34, y, 652, height, tint, tint, 9)
    dot(c, 99, y + height / 2, 46, PAPER)
    icon(c, kind, 64, y + height / 2 - 29, color, .71)
    c.text(165, y + 46, heading, 32, 700, color, max_width=500)
    c.paragraph(165, y + 83, lines, 506, zh, size=26, leading=1.35, max_lines=3, fill=INK)


def evidence(fonts, zh):
    c = plate(fonts, "evidence", zh, ("三种材料，三种账", "Three records of ancient food"),
              ("把土样、动物标本和人体信号合在一起读", "Read soil, animal remains, and human bone together"))
    rows = [
        ("sieve", "浮选与微体遗存", "查种子、果壳、淀粉粒和植硅体。\n要考虑烧过什么，什么能保存。",
         "Flotation and plant traces", "Seeds, shells, starch, and phytoliths.\nCheck what burned and what survived."),
        ("bone", "动物骨骼计数", "NISP 数可辨标本，MNI 估最少个体。\n一副骨架能碎成多件，细鱼骨容易漏。",
         "Counting animal bones", "NISP counts pieces. MNI counts the\nfewest animals. Mesh size matters."),
        ("isotope", "人体稳定同位素", "碳值帮助追踪粟黍，氮值有食物链信号。\n拿本地鱼和陆生动物作参照。",
         "Isotopes in human bone", "Carbon helps trace millet. Nitrogen can\nreflect food chains. Use local fauna."),
    ]
    for i, (kind, cn, cn_lines, en, en_lines) in enumerate(rows):
        strip(c, 142 + i * 173, 152, kind, COLORS[i], TINTS[i], cn if zh else en, cn_lines if zh else en_lines, zh)
    c.text(36, 685, "合看变化，再估比例。" if zh else "Compare the records before estimating shares.", 25, 500, MUTED, max_width=650)
    c.save("zh" if zh else "en")


def regions(fonts, zh):
    c = plate(fonts, "regions", zh, ("食物组合怎样变化", "How food supplies changed"),
              ("各地例证及后来走向", "Local examples and later developments"))
    rows = [
        ("grain", "黄河与淮河上游", ["粟黍、坚果与猎物，贾湖还种稻捕鱼", "部分仰韶村庄：粟黍为主"],
         "Yellow and upper Huai", ["Millet, nuts, game. Rice and fish at Jiahu.", "Some Yangshao sites: millet as staple."]),
        ("fish", "长江中下游", ["稻、菱、芡实、鱼和鹿", "部分下游聚落：稻作强化"],
         "Middle and lower Yangtze", ["Rice, water caltrops, foxnuts, fish, deer.", "Some lower Yangtze sites: more rice."]),
        ("deer", "辽西和邻近地区", ["粟黍、块根与猎物", "兴隆沟：早期人骨已有谷物信号"],
         "West Liao region", ["Millets, roots, and game.", "Xinglonggou: early millet in human diets."]),
        ("water", "岭南河谷", ["鱼贝、块根和野果", "后来部分聚落加入稻和粟"],
         "Lingnan river valleys", ["Fish, shellfish, tubers, wild fruits.", "Some villages later add rice and millet."]),
    ]
    for i, (kind, cn, cn_lines, en, en_lines) in enumerate(rows):
        strip(c, 142 + i * 164, 151, kind, COLORS[i], TINTS[i], cn if zh else en,
              "\n".join(cn_lines if zh else en_lines), zh)
    c.save("zh" if zh else "en")


def seasons(fonts, zh):
    c = plate(fonts, "seasons", zh, ("一年的取食与储藏", "One year of food and storage"),
              ("以温带村庄为例，水位与成熟期决定时机", "An example from a temperate village"))
    rows = [
        ("grain", "春夏　播种、捞鱼贝", "耗用旧粮，趁水暖取鱼。", "Spring and summer", "Sow grain. Fish and gather shellfish."),
        ("fish", "夏末初秋　收谷、采菱与芡", "谷物晾干，水生果实鲜食或加工。", "Late summer and early autumn", "Reap grain. Gather caltrops and foxnuts."),
        ("nut", "深秋　采坚果，分批存粮", "橡子脱涩，把谷物与坚果留到冬春。", "Late autumn", "Gather nuts. Store nuts and grain."),
        ("deer", "冬季　动用存粮，加上猎获", "田螺山有冬猎梅花鹿的证据。", "Winter", "Use stores. Hunt sika deer at Tianluoshan."),
    ]
    for i, (kind, cn, cn_lines, en, en_lines) in enumerate(rows):
        y = 139 + i * 153
        strip(c, y, 126, kind, COLORS[i], TINTS[i], cn if zh else en, cn_lines if zh else en_lines, zh)
        if i < 3:
            c.arrow(99, y + 130, 99, y + 151, MUTED, 2)
    c.text(36, 772, "留种和旧粮接到下一次播种。" if zh else "Stored grain and seed carry over to sowing.",
           26, 700, INK, max_width=650)
    c.save("zh" if zh else "en")


def transition(fonts, zh):
    c = plate(fonts, "transition", zh, ("更多粮食怎样进入村庄", "How grain became a staple"),
              ("劳力逐渐转向田地所需的条件", "Conditions for putting more labor into fields"))
    columns = [
        ("grain", "田间回报趋稳", "持续整地、收割和管水", "Steadier yields", "Tend fields and water."),
        ("deer", "近处野食变少", "走得远，空手成本更高", "Scarcer wild foods", "Trips take more effort."),
    ]
    for i, (kind, cn, cn_lines, en, en_lines) in enumerate(columns):
        x = 34 + 332*i
        c.box(x, 144, 320, 182, TINTS[i], TINTS[i], 9)
        icon(c, kind, x + 123, 157, COLORS[i], .76)
        c.text(x + 160, 265, cn if zh else en, 28, 700, COLORS[i], "middle", max_width=302)
        c.text(x + 160, 303, cn_lines if zh else en_lines, 25, 500, INK, "middle", max_width=296)
        c.arrow(x + 160, 333, 360, 381, COLORS[i])
    c.box(53, 392, 614, 112, TINTS[2], TINTS[2], 8)
    icon(c, "jar", 69, 411, WATER, .76)
    c.text(166, 441, "多出的粮能存到来春" if zh else "Stores keep extra grain", 33, 700, WATER, max_width=490)
    c.text(166, 477, "吃粮、留种，也可喂养家畜" if zh else "Food, next year's seed, and feed", 27, 500, INK, max_width=490)
    c.arrow(360, 513, 360, 550, MUTED)
    c.box(53, 562, 614, 102, INK, INK, 9)
    c.centered(53, 562, 614, 102, "更多劳力放在田里，谷物成为主食" if zh else
               "More labor goes to the fields,\nand grain becomes a staple.", zh, size=29, weight=700, fill=PAPER)
    c.text(36, 706, "干旱、洪水与储粮损失会改变结果。" if zh else "Drought, flood, and spoilage can alter the outcome.",
           24, 500, MUTED, max_width=650)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    fonts = Fonts()
    for figure in (map_plate, evidence, regions, seasons, transition):
        for chinese in (True, False):
            figure(fonts, chinese)
