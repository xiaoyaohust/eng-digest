"""Render the bilingual figures for section 1.1 of Spanish from Zero to Advanced
(where Spanish is spoken and how it varies by region).

    python generate.py /path/to/fonts

The drawing helpers (outlined text, overflow checks) come from
../early-pottery/generate.py; see README.md for the fonts and sources.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import re
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("pottery_figures", HERE.parent / "early-pottery/generate.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)

base.DESTINATION = HERE.parents[2] / "public/images/personal/spanish-regions"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"map": 1270, "compare": 1120, "strategy": 1000}

PAPER, FRAME, INK, MUTED, CARD, SEA = base.PAPER, base.FRAME, base.INK, base.MUTED, base.CARD, base.SEA
BLUE, BLUE_BG, RED, RED_BG = base.BLUE, base.BLUE_BG, base.RED, base.RED_BG
GREEN, GREEN_BG, OCHRE, OCHRE_BG = base.GREEN, base.GREEN_BG, base.OCHRE, base.OCHRE_BG


class Fonts(base.Fonts):
    """Take the phonetic symbols from Noto Sans, since Noto Sans SC lacks them."""

    def __init__(self, folder):
        super().__init__(folder)
        self.extra = {500: [], 700: []}
        for weight, faces in self.extra.items():
            for subset in ("greek", "latin-ext"):
                font = base.TTFont(Path(folder) / f"noto-sans-{subset}-{weight}-normal.woff2")
                faces.append((font.getGlyphSet(), font.getBestCmap(), font["hmtx"]))

    def glyph(self, weight, char):
        if ord(char) not in self.faces[weight][2]:
            for glyphs, cmap, hmtx in self.extra[weight]:
                if ord(char) in cmap:
                    name = cmap[ord(char)]
                    return name, glyphs, hmtx[name][0]
        return super().glyph(weight, char)


class Canvas(base.Canvas):
    def wrap(self, text, size, weight, width, zh):
        """Break Chinese between characters but keep Spanish words and IPA whole."""
        if not zh:
            return super().wrap(text, size, weight, width, zh)
        lines = []
        for part in text.split("\n"):
            line = ""
            for token in re.findall(r"[^\u3000-\u9fff\uff00-\uffef\s]+[，。、：；）]?|\s|.[，。、：；）]?", part):
                if self.fonts.width(line + token, size, weight) <= width:
                    line += token
                else:
                    lines.append(line.rstrip())
                    line = token.lstrip()
            if line:
                lines.append(line)
        return lines


# ---------------------------------------------------------------- Figure 1
# Plate carree with the vertical scale stretched slightly for low latitudes.
LON0, LON1, LAT0, LAT1 = -120.0, 16.0, -56.5, 49.0
MAP_X, MAP_Y, MAP_W = 30, 122, 660
XS = MAP_W / (LON1 - LON0)
YS = XS * 1.04
MAP_H = (LAT1 - LAT0) * YS

PURPLE, TEAL, BROWN, SLATE = "#6b4f86", "#22777a", "#8a4b2a", "#55606a"
# Region key, badge color, map fill, number position, and leader target.
REGIONS = [
    ("spain", RED, "#d98d7c", (-14.0, 42.5), (-4.0, 40.0)),
    ("mexico", GREEN, "#a3b886", (-109.0, 17.5), (-102.0, 23.5)),
    ("caribbean", TEAL, "#7fb9b6", (-59.0, 23.0), (-70.5, 18.9)),
    ("andes", PURPLE, "#b3a0c6", (-88.0, -8.0), (-75.0, -9.5)),
    ("plata", BLUE, "#8fb0c4", (-47.0, -38.5), (-62.0, -36.0)),
    ("chile", BROWN, "#cf9a74", (-83.0, -34.0), (-71.3, -34.5)),
    ("guinea", OCHRE, "#d9a441", (1.0, -5.5), (10.3, 1.6)),
    ("usa", SLATE, None, (-98.0, 38.5), None),
]


def project(lon, lat):
    return MAP_X + (lon - LON0) * XS, MAP_Y + (LAT1 - lat) * YS


def outline(ring):
    return "M" + "L".join("{:.1f} {:.1f}".format(*project(lon, lat)) for lon, lat in ring) + "Z"


def world(fonts, zh):
    c = Canvas(fonts, "map", "西班牙语使用区域与主要方言带" if zh else "Where Spanish is used and its major dialect zones",
               "八个编号地区与各自的辨识线索。" if zh else "Eight numbered regions with a clue for recognizing each.")
    c.frame("西班牙语在哪里使用" if zh else "Where Spanish is used",
            "按国家粗略着色，真实口音会跨越国界" if zh else "Colored by country as a rough guide; accents cross borders", zh)
    data = json.loads((HERE / "geography.json").read_text())
    c.add(f'<clipPath id="map"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8"/></clipPath>')
    c.add(f'<pattern id="hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="9" height="9" fill="#e2dfd6"/><path d="M0 0V9" stroke="{SLATE}" stroke-width="3" opacity=".55"/></pattern>')
    c.add(f'<g clip-path="url(#map)"><rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" fill="{SEA}"/>')
    shapes = [("other", "#ece5d4")] + [(key, fill or "url(#hatch)") for key, _, fill, _, _ in REGIONS]
    for key, fill in shapes:
        for ring in data[key]:
            c.add(f'<path d="{outline(ring)}" fill="{fill}" stroke="{PAPER if key != "other" else FRAME}" stroke-width=".9" stroke-linejoin="round"/>')
    # The Canary Islands are too small for the 1:110m outlines.
    for lon, lat in [(-17.0, 28.4), (-15.6, 28.0), (-14.0, 28.4)]:
        x, y = project(lon, lat)
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="{RED}"/>')
    c.add("</g>")
    c.add(f'<rect x="{MAP_X}" y="{MAP_Y}" width="{MAP_W}" height="{MAP_H:.1f}" rx="8" fill="none" stroke="{FRAME}"/>')
    x, y = project(-36, 12)
    c.text(x, y, "大西洋" if zh else "Atlantic Ocean", 18, 500, BLUE, "middle")
    x, y = project(-98, -20)
    c.text(x, y, "太平洋" if zh else "Pacific Ocean", 18, 500, BLUE, "middle")
    x, y = project(-19.5, 27.0)
    c.text(x, y, "加那利群岛" if zh else "Canary Islands", 16, 500, RED, "end")
    for number, (_, color, _, spot, target) in enumerate(REGIONS, 1):
        x, y = project(*spot)
        if target:
            tx, ty = project(*target)
            c.add(f'<path d="M{x:.1f} {y:.1f}L{tx:.1f} {ty:.1f}" stroke="{color}" stroke-width="2"/><circle cx="{tx:.1f}" cy="{ty:.1f}" r="3.6" fill="{color}"/>')
        c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="16" fill="{color}" stroke="{PAPER}" stroke-width="2"/>')
        c.text(x, y + 7.5, str(number), 21, 700, PAPER, "middle")

    notes = ([
        ("西班牙", "大部分地区区分 /θ/ 与 /s/，对朋友们说 vosotros。加那利群岛多用 /s/ 和 ustedes。"),
        ("墨西哥\n与中美洲", "墨西哥多用 tú，高原口音词尾 s 清楚。危地马拉到哥斯达黎加广泛用 vos。"),
        ("加勒比地区", "音节末尾的 s 常弱化，mesas 听来像 [ˈmesah]。称谓多用 tú 和 ustedes。"),
        ("安第斯地区", "高地口音词尾 s 清楚。部分地方 ll 与 y 读音不同。"),
        ("拉普拉塔河\n地区", "广泛用 vos。布宜诺斯艾利斯和蒙得维的亚把 ll 和 y 读成 [ʃ] 或 [ʒ]。"),
        ("智利", "音节末尾的 s 常弱化。tú 与 vos 的动词形式并存，电脑多叫 computador。"),
        ("赤道几内亚", "非洲的西语国家。西语是官方语言之一，与法语和本地语言并用。"),
        ("美国", "不在 21 个西语国家和地区之列，约 7000 万人能使用西语。"),
    ] if zh else [
        ("Spain", "Most areas separate /θ/ from /s/ and say vosotros to friends. The Canaries: /s/, ustedes."),
        ("Mexico and\nCentral America", "Mexico: mostly tú, clear final s inland. Guatemala to Costa Rica: vos is widespread."),
        ("The Caribbean", "Final s often weakens, so mesas can sound like [ˈmesah]. Mostly tú and ustedes."),
        ("The Andes", "Clear final s in the highlands. Some areas keep ll and y as two different sounds."),
        ("Río de la Plata", "Vos is widespread. Buenos Aires and Montevideo say ll and y as [ʃ] or [ʒ]."),
        ("Chile", "Final s often weakens. Verb forms of tú and vos coexist. Computer: computador."),
        ("Equatorial\nGuinea", "In Africa. Spanish is one official language, beside French and local languages."),
        ("United States", "Outside the 21 countries and territories. About 70 million can use Spanish."),
    ])
    top = MAP_Y + MAP_H + 12
    h = 66
    for i, ((head, text), region) in enumerate(zip(notes, REGIONS)):
        y, color = top + i * (h + 6), region[1]
        c.box(30, y, 660, h, fill=CARD, stroke=color)
        c.add(f'<circle cx="54" cy="{y + h / 2:.1f}" r="15" fill="{color}"/>')
        c.text(54, y + h / 2 + 7, str(i + 1), 20, 700, PAPER, "middle")
        lines = head.split("\n")
        for k, part in enumerate(lines):
            c.text(78, y + h / 2 + 7 + (k - (len(lines) - 1) / 2) * 25, part, 20 if zh else 18.5, 700, color, max_width=150)
        body = c.wrap(text, 20 if zh else 18.5, 500, 446, zh)
        if len(body) > 2:
            raise SystemExit(f"map: note too long: {text}")
        for k, part in enumerate(body):
            c.text(232, y + h / 2 + 7 + (k - (len(body) - 1) / 2) * 27, part, 20 if zh else 18.5, 500, INK, max_width=450)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 2
def compare(fonts, zh):
    c = Canvas(fonts, "compare", "西班牙与美洲两地的常见说法对照" if zh else "Common forms in Spain and two places in the Americas",
               "逐行对照读音、称谓和日常词汇。" if zh else "Sounds, forms of address, and everyday words, row by row.")
    c.frame("同一件事，三地怎么说" if zh else "One meaning, three places",
            "写的是当地主要倾向，其他说法也会听到" if zh else "Main local tendencies; you will hear other forms too", zh)
    left, w, gap = 172, 166, 9
    heads = [(RED, RED_BG, "西班牙\n大部分地区" if zh else "Most of\nSpain"), (GREEN, GREEN_BG, "墨西哥" if zh else "Mexico"), (BLUE, BLUE_BG, "布宜诺斯\n艾利斯" if zh else "Buenos\nAires")]
    for i, (color, _, head) in enumerate(heads):
        x = left + i * (w + gap)
        c.box(x, 130, w, 68, fill=color, stroke=color)
        c.centered(x, 130, w, 68, head, zh, size=21, weight=700, fill=PAPER, max_lines=2)
    groups = ([
        ("读音", [("z，及 e、i\n前的 c", [("gracias", "/ˈɡɾaθjas/"), ("gracias", "/ˈɡɾasjas/"), ("gracias", "/ˈɡɾasjas/")]),
                ("ll 和 y", [("calle", "[ˈkaʝe]"), ("calle", "[ˈkaʝe]"), ("calle", "[ˈkaʃe]")])]),
        ("称谓", [("你\n一位朋友", ["tú", "tú", "vos"]), ("你们\n几位朋友", ["vosotros", "ustedes", "ustedes"])]),
        ("词汇", [("手机", ["móvil", "celular", "celular"]), ("电脑", ["ordenador", "computadora", "computadora"]),
                ("汽车", ["coche", "coche, carro", "auto, coche"]), ("果汁", ["zumo", "jugo", "jugo"])]),
    ] if zh else [
        ("Sounds", [("z, and c\nbefore e, i", [("gracias", "/ˈɡɾaθjas/"), ("gracias", "/ˈɡɾasjas/"), ("gracias", "/ˈɡɾasjas/")]),
                    ("ll and y", [("calle", "[ˈkaʝe]"), ("calle", "[ˈkaʝe]"), ("calle", "[ˈkaʃe]")])]),
        ("Address", [("you, to\none friend", ["tú", "tú", "vos"]), ("you, to\nfriends", ["vosotros", "ustedes", "ustedes"])]),
        ("Words", [("phone", ["móvil", "celular", "celular"]), ("computer", ["ordenador", "computadora", "computadora"]),
                   ("car", ["coche", "coche, carro", "auto, coche"]), ("juice", ["zumo", "jugo", "jugo"])]),
    ])
    y = 210
    for title, rows in groups:
        c.text(36, y + 24, title, 20, 700, OCHRE)
        c.add(f'<path d="M{36 + fonts.width(title, 20, 700) + 12:.1f} {y + 17}H686" stroke="{FRAME}" stroke-width="1.6"/>')
        y += 36
        for label, cells in rows:
            tall = isinstance(cells[0], tuple) or "\n" in label
            h = 82 if tall else 62
            lines = label.split("\n")
            for k, part in enumerate(lines):
                c.text(36, y + h / 2 + 7 + (k - (len(lines) - 1) / 2) * 26, part, 19 if k == 0 or zh else 18, 700 if k == 0 or title in ("读音", "Sounds") else 500, INK if k == 0 or title in ("读音", "Sounds") else MUTED, max_width=132)
            for i, cell in enumerate(cells):
                x = left + i * (w + gap)
                c.box(x, y, w, h, fill=heads[i][1], stroke=heads[i][0])
                if isinstance(cell, tuple):
                    c.text(x + w / 2, y + 34, cell[0], 21, 700, INK, "middle", max_width=w - 10)
                    c.text(x + w / 2, y + 64, cell[1], 22, 500, heads[i][0], "middle", max_width=w - 10)
                else:
                    c.text(x + w / 2, y + h / 2 + 8, cell, 22, 700, INK, "middle", max_width=w - 8)
            y += h + 8
        y += 4
    c.box(30, y + 4, 660, 112, fill=OCHRE_BG, stroke=OCHRE)
    c.text(48, y + 34, "vos 的主要区域" if zh else "Where vos is widespread", 19, 700, OCHRE)
    c.paragraph(48, y + 62, "阿根廷、乌拉圭、巴拉圭，以及危地马拉、萨尔瓦多、洪都拉斯、尼加拉瓜、哥斯达黎加。" if zh else
                "Argentina, Uruguay, Paraguay; Guatemala, El Salvador, Honduras, Nicaragua, and Costa Rica.", 624, zh, size=18.5, max_lines=2, leading=1.45)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 3
def strategy(fonts, zh):
    c = Canvas(fonts, "strategy", "广泛输入，一致输出" if zh else "Broad input, consistent output",
               "输入逐步扩展到多个地区，输出始终固定一套说法。" if zh else "Input widens to several regions while output keeps one set of forms.")
    c.frame("听得广，说得稳" if zh else "Listen widely, speak consistently",
            "输入逐步加宽，输出始终一套" if zh else "Input widens step by step; output keeps one set", zh)
    stages = ([("第一篇", "零基础"), ("第二、三篇", "A1、A2"), ("第四篇", "B1"), ("第五篇起", "B2 起")] if zh else
              [("Part 1", "Beginner"), ("Parts 2, 3", "A1, A2"), ("Part 4", "B1"), ("Part 5 on", "B2 on")])
    left, w = 36, 162
    for i, (part, level) in enumerate(stages):
        x = left + i * w
        c.text(x + w / 2, 150, part, 20, 700, INK, "middle", max_width=w - 8)
        c.text(x + w / 2, 176, level, 18, 500, MUTED, "middle", max_width=w - 8)
        if i:
            c.add(f'<path d="M{x} 134V492" stroke="{FRAME}" stroke-width="1.5" stroke-dasharray="4 6"/>')
    c.text(36, 218, "输入：听和读" if zh else "Input: listening and reading", 22, 700, BLUE)
    layers = (["多个地区混合", "第三个地区", "第二个地区", "主听地区：声音、称谓、常用词"] if zh else
              ["Mixed", "Third region", "Second region", "Main region: sounds, address, words"])
    fills = ["#c4d6de", "#d1dfe4", "#dde8ea", BLUE_BG]
    for i, text in enumerate(layers):
        start = 3 - i
        x, y = left + start * w, 236 + i * 64
        c.box(x, y, 648 - start * w, 56, fill=fills[i], stroke=BLUE)
        c.centered(x, y, 648 - start * w, 56, text, zh, size=20, weight=700 if i == 3 else 500, fill=BLUE, max_lines=1)
    # What to do with each new form.
    c.arrow(360, 498, 360, 526, MUTED)
    c.text(36, 556, "遇到新说法" if zh else "When a new form appears", 22, 700, OCHRE)
    steps = (["记下词语\nzumo", "标明地区\n西班牙", "对上自己的词\njugo"] if zh else
             ["Note the word\nzumo", "Add the region\nSpain", "Match your word\njugo"])
    for i, text in enumerate(steps):
        x = 36 + i * 226
        c.box(x, 574, 196, 82, fill=OCHRE_BG, stroke=OCHRE)
        c.centered(x, 574, 196, 82, text, zh, size=20 if zh else 19, weight=500, max_lines=2)
        if i < 2:
            c.arrow(x + 202, 615, x + 219, 615, OCHRE)
    c.arrow(360, 664, 360, 692, MUTED)
    c.text(36, 722, "输出：说和写" if zh else "Output: speaking and writing", 22, 700, RED)
    c.box(36, 740, 648, 132, fill=RED_BG, stroke=RED)
    c.text(360, 772, "本书默认的一套，从头到尾不变" if zh else "This book's default set, the same throughout", 20, 700, RED, "middle", max_width=620)
    chips = ([("发音", "seseo, /s/"), ("称谓", "tú, ustedes"), ("词汇", "celular, jugo")] if zh else
             [("Sound", "seseo, /s/"), ("Address", "tú, ustedes"), ("Words", "celular, jugo")])
    for i, (head, text) in enumerate(chips):
        x = 50 + i * 210
        c.box(x, 788, 200, 70, fill=CARD, stroke=RED, rx=8)
        c.text(x + 100, 815, head, 18, 700, MUTED, "middle")
        c.text(x + 100, 843, text, 21, 700, INK, "middle", max_width=190)
    c.box(36, 886, 648, 84, fill=PAPER, stroke=MUTED, dash=True)
    c.text(360, 918, "主要和西班牙人交流，可以改选另一套" if zh else "Mostly talking with people in Spain? Choose this set", 19, 700, INK, "middle", max_width=620)
    c.text(360, 949, "distinción, /θ/   vosotros   móvil, zumo", 20, 500, RED, "middle", max_width=620)
    c.save("zh" if zh else "en")


def main():
    fonts = Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (world, compare, strategy):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
