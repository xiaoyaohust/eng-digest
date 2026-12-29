"""Draw section 2.1 figures and temporary social card SVGs with outlined type.

    python generate.py /path/to/fonts /path/to/temp-card-directory

The drawing helpers, including the phonetic symbols, come from
../spanish-regions/generate.py; see README.md for the fonts.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("region_figures", HERE.parent / "spanish-regions/generate.py")
regions = module_from_spec(spec)
spec.loader.exec_module(regions)
base = regions.base

base.DESTINATION = HERE.parents[2] / "public/images/personal/spanish-alphabet"
base.HEIGHTS = {"alphabet": 960, "names": 980, "spelling": 980, "social": 630}

PAPER, FRAME, INK, MUTED, CARD = base.PAPER, base.FRAME, base.INK, base.MUTED, base.CARD
BLUE, BLUE_BG, RED, RED_BG = base.BLUE, base.BLUE_BG, base.RED, base.RED_BG
GREEN, GREEN_BG, OCHRE, OCHRE_BG = base.GREEN, base.GREEN_BG, base.OCHRE, base.OCHRE_BG

# Every letter appears once; the four groups follow the pattern of the names.
VOWELS = [(v, v) for v in "aeiou"]
E_AFTER = [("b", "be"), ("c", "ce"), ("d", "de"), ("g", "ge"), ("p", "pe"), ("t", "te"), ("y", "ye")]
E_AROUND = [("f", "efe"), ("l", "ele"), ("m", "eme"), ("n", "ene"), ("ñ", "eñe"), ("r", "erre"), ("s", "ese")]
OWN = [("h", "hache"), ("j", "jota"), ("k", "ka"), ("q", "cu"), ("v", "uve"), ("w", "uve doble"), ("x", "equis"), ("z", "zeta")]


def alphabet(fonts, zh):
    heading, subtitle = (
        ("27 个字母，四组名称", "大字是字母，小字是名称，红色标出 ñ") if zh else
        ("27 letters, four groups of names", "Large: the letter. Small: its name. The ñ is in red.")
    )
    c = regions.Canvas(fonts, "alphabet", heading, subtitle)
    c.frame(heading, subtitle, zh)

    def group(y, label, letters, color, tint, columns, height=96):
        c.text(36, y, label, 24, 700, color, max_width=648)
        gap = 8
        w = (648 - gap * (columns - 1)) / columns
        for i, (letter, name) in enumerate(letters):
            x, top = 36 + (i % columns) * (w + gap), y + 14 + (i // columns) * (height + gap)
            special = letter == "ñ"
            c.box(x, top, w, height, fill=RED if special else tint, stroke=RED if special else color)
            pair = f"{letter.upper()} {letter}"
            c.text(x + w / 2, top + height / 2 - 2, pair, 35 if height > 90 else 32, 700, PAPER if special else INK, "middle", max_width=w - 8)
            c.text(x + w / 2, top + height - 14, name, 25, 700, PAPER if special else color, "middle", max_width=w - 8)

    group(152, "元音，名称就是它的音：5 个" if zh else "Vowels, named by their sound: 5", VOWELS, BLUE, BLUE_BG, 5)
    group(302, "后面加 e：7 个" if zh else "An e after the consonant: 7", E_AFTER, GREEN, GREEN_BG, 7)
    group(452, "前后都有 e：7 个" if zh else "An e on both sides: 7", E_AROUND, GREEN, GREEN_BG, 7)
    group(602, "单独记：8 个" if zh else "Learn one by one: 8", OWN, OCHRE, OCHRE_BG, 4, 80)
    c.box(36, 806, 648, 122, fill=PAPER, stroke=MUTED, dash=True)
    c.text(60, 846, "二合字母" if zh else "Digraphs", 25, 700, MUTED)
    c.text(60, 880, "两个字母合写" if zh else "Two letters, one", 22, 500, MUTED)
    c.text(60, 908, "不计入 27 个" if zh else "sound. Not in the 27.", 22, 500, MUTED)
    for i, (pair, word) in enumerate((("ch", "noche"), ("ll", "calle"), ("rr", "perro"))):
        x = 312 + i * 120
        c.box(x, 820, 110, 94, fill=CARD, stroke=MUTED)
        c.text(x + 55, 862, pair, 34, 700, INK, "middle")
        c.text(x + 55, 898, word, 24, 500, MUTED, "middle")
    c.save("zh" if zh else "en")


def names(fonts, zh):
    heading, subtitle = (
        ("报字母用名称，读单词用读音", "读音示范美洲常见的 seseo") if zh else
        ("Names for spelling, sounds for reading", "Sounds follow the seseo common in the Americas")
    )
    c = regions.Canvas(fonts, "names", heading, subtitle)
    c.frame(heading, subtitle, zh)
    columns = [(110, 172, GREEN), (290, 178, OCHRE), (476, 208, BLUE)]
    labels = ("推荐名称", "其他叫法", "词中读音") if zh else ("Name", "Also called", "In a word")
    for (x, w, color), label in zip(columns, labels):
        c.box(x, 130, w, 48, fill=color, stroke=color)
        c.text(x + w / 2, 163, label, 25, 700, PAPER, "middle", max_width=w - 10)
    none = "无" if zh else "None"
    rows = [
        ("h", "hache", "/ˈatʃe/", [none], "hotel /oˈtel/", "h 不发音" if zh else "h is silent"),
        ("b", "be", "/be/", ["be larga", "be grande"], "banco /ˈbanko/", "银行" if zh else "bank"),
        ("v", "uve", "/ˈube/", ["ve corta", "ve chica"], "vino /ˈbino/", "音同 b" if zh else "same sound as b"),
        ("w", "uve doble", "/ˈube ˈdoble/", ["doble ve", "doble u"], "web [ɡweb]", "多见于外来词" if zh else "mostly loanwords"),
        ("y", "ye", "/ʝe/", ["i griega"], "yo /ʝo/", "我" if zh else "I"),
        ("z", "zeta", "/ˈseta/", [none], "zapato /saˈpato/", "西班牙部分地区 /θ/" if zh else "/θ/ in parts of Spain"),
        ("j", "jota", "/ˈxota/", [none], "jamón /xaˈmon/", "火腿" if zh else "ham"),
    ]
    for i, (letter, name, ipa, others, word, note) in enumerate(rows):
        y, h = 188 + i * 102, 94
        c.box(36, y, 66, h, fill=INK, stroke=INK)
        c.text(69, y + 62, letter, 44, 700, PAPER, "middle")
        for (x, w, _), tint in zip(columns, (GREEN_BG, OCHRE_BG, BLUE_BG)):
            c.box(x, y, w, h, fill=tint, stroke=tint)
        x, w, color = columns[0]
        c.text(x + w / 2, y + 41, name, 28, 700, color, "middle", max_width=w - 10)
        c.text(x + w / 2, y + 75, ipa, 23, 500, INK, "middle", max_width=w - 10)
        x, w, _ = columns[1]
        for k, other in enumerate(others):
            c.text(x + w / 2, y + (56 if len(others) == 1 else 40 + k * 34), other, 25, 700,
                   MUTED if other == none else "#7a5114", "middle", max_width=w - 10)
        x, w, color = columns[2]
        c.text(x + w / 2, y + 41, word, 24, 700, color, "middle", max_width=w - 8)
        c.text(x + w / 2, y + 75, note, 20, 500, INK, "middle", max_width=w - 8)
    c.text(360, 934, "中间一栏的叫法都在使用，听懂即可" if zh else "All the names in the middle are in use. Learn to recognize them.",
           21, 500, MUTED, "middle", max_width=650)
    c.save("zh" if zh else "en")


def spelling(fonts, zh):
    heading, subtitle = (
        ("前台拼写三步", "原创示例，人物和邮箱均为虚构") if zh else
        ("Spelling at the front desk in three steps", "Original example with a fictional person and email")
    )
    c = regions.Canvas(fonts, "spelling", heading, subtitle)
    c.frame(heading, subtitle, zh)

    def step(y, h, number, title, color, tint):
        c.box(36, y, 648, h, fill=tint, stroke=color)
        c.add(f'<circle cx="68" cy="{y + 34}" r="18" fill="{color}"/>')
        c.text(68, y + 42, str(number), 24, 700, PAPER, "middle")
        c.text(98, y + 43, title, 27, 700, color, max_width=570)

    step(130, 158, 1, "听出对方要你拼写" if zh else "Notice the request to spell", RED, RED_BG)
    c.box(60, 188, 600, 80, fill=CARD, stroke=RED)
    c.text(360, 224, "¿Cómo se escribe?", 30, 700, INK, "middle")
    c.text(360, 254, "怎么写？" if zh else "How do you write it?", 22, 500, MUTED, "middle")
    c.arrow(360, 292, 360, 310, MUTED, 3)

    step(316, 392, 2, "逐个报出字母名称" if zh else "Say the letter names one by one", GREEN, GREEN_BG)

    def tiles(y, label, items, w, gap=6):
        c.text(60, y + 46, label, 23, 700, GREEN, max_width=120)
        for i, (letter, name) in enumerate(items):
            x = 190 + i * (w + gap)
            c.box(x, y, w, 76, fill=CARD, stroke=GREEN)
            c.text(x + w / 2, y + 36, letter, 30, 700, INK, "middle")
            c.text(x + w / 2, y + 65, name, 22, 700, GREEN, "middle", max_width=w - 6)

    tiles(374, "姓" if zh else "Surname", [("C", "ce"), ("H", "hache"), ("E", "e"), ("N", "ene")], 112)
    tiles(458, "名" if zh else "Name", [("L", "ele"), ("I", "i"), ("N", "ene")], 112)
    c.box(60, 544, 600, 146, fill=CARD, stroke=GREEN)
    c.text(360, 580, "lin_chen@example.com", 28, 700, INK, "middle")
    for i, (mark, name) in enumerate((("_", "guion bajo"), ("@", "arroba"), (".", "punto"))):
        x = 72 + i * 196
        c.box(x, 596, 184, 80, fill=GREEN_BG, stroke=GREEN)
        c.text(x + 92, 628, mark, 29, 700, INK, "middle")
        c.text(x + 92, 663, name, 25, 700, GREEN, "middle", max_width=172)
    c.arrow(360, 712, 360, 730, MUTED, 3)

    step(736, 206, 3, "听复述，再确认" if zh else "Listen to it repeated, then confirm", BLUE, BLUE_BG)
    for x, label, line, meaning, color in (
        (60, "对了" if zh else "Right", "Sí, correcto.", "对，正确。" if zh else "Yes, that's right.", GREEN),
        (366, "错了" if zh else "Wrong", "No, con e.", "不对，是 e。" if zh else "No, with an e.", RED),
    ):
        c.box(x, 796, 294, 126, fill=CARD, stroke=color)
        c.text(x + 147, 828, label, 23, 700, color, "middle")
        c.text(x + 147, 868, line, 30, 700, INK, "middle")
        c.text(x + 147, 903, meaning, 22, 500, MUTED, "middle")
    c.save("zh" if zh else "en")


def social(fonts, zh):
    title = "字母表与字母名称" if zh else "The Alphabet and Letter Names"
    c = regions.Canvas(fonts, "social", title, "Spanish from Zero to Advanced, 2.1")
    c.add(f'<rect width="1200" height="630" fill="{PAPER}"/>')
    c.box(25, 25, 1150, 580, fill=PAPER, stroke=FRAME, rx=16)
    c.text(63, 123, "西班牙语从零基础到高阶  2.1" if zh else "Spanish from Zero to Advanced  /  2.1", 26, 700, RED, max_width=520)
    for i, line in enumerate(["字母表", "与字母名称"] if zh else ["The Alphabet", "and Letter", "Names"]):
        c.text(63, (258 if zh else 235) + i * (106 if zh else 82), line, 80 if zh else 66, 700, max_width=500)
    c.text(63, 546, "systemcraftlab.com", 24, fill=MUTED)
    letters = "abcdefghijklmnñopqrstuvwxyz"
    for i, letter in enumerate(letters):
        x, y = 610 + (i % 6) * 88, 64 + (i // 6) * 102
        special = letter == "ñ"
        c.box(x, y, 80, 92, fill=RED if special else CARD, stroke=RED if special else FRAME)
        c.text(x + 40, y + 62, letter, 48, 700, PAPER if special else BLUE if letter in "aeiou" else INK, "middle")
    c.box(874, 472, 256, 92, fill=RED_BG, stroke=RED)
    c.text(1002, 529, "ñ se llama eñe", 30, 700, RED, "middle", max_width=240)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    drawn = VOWELS + E_AFTER + E_AROUND + OWN
    assert sorted(letter for letter, _ in drawn) == sorted("abcdefghijklmnñopqrstuvwxyz")
    fonts = regions.Fonts(sys.argv[1])
    for figure in (alphabet, names, spelling):
        for chinese in (False, True):
            figure(fonts, chinese)
    base.WIDTH = 1200
    base.DESTINATION = Path(sys.argv[2])
    for chinese in (False, True):
        social(fonts, chinese)
