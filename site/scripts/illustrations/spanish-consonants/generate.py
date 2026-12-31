"""Generate lesson 2.3's SVG figures and PNG cards from outlined text.

Run from site/ after npm ci:
    python scripts/illustrations/spanish-consonants/generate.py /path/to/fonts

Requires fonttools and brotli. Use the same Fontsource files as the Spanish
regions lesson (see ../spanish-regions/README.md). Sharp renders the two cards.
"""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2]
DESTINATION = SITE / "public/images/personal/spanish-consonants"
spec = spec_from_file_location("spanish_regions", HERE.parent / "spanish-regions/generate.py")
regions = module_from_spec(spec)
spec.loader.exec_module(regions)
base = regions.base
base.HEIGHTS = {"conditions": 970, "accents": 570, "reading": 680, "social": 630}

PAPER, FRAME, INK, MUTED, CARD = base.PAPER, base.FRAME, base.INK, base.MUTED, base.CARD
BLUE, BLUE_BG = base.BLUE, base.BLUE_BG
RED, RED_BG = base.RED, base.RED_BG
GREEN, GREEN_BG = base.GREEN, base.GREEN_BG


def figure(fonts, name, title, subtitle):
    c = regions.Canvas(fonts, name, title, subtitle)
    c.box(0, 0, 720, c.height, fill=PAPER, stroke="none", rx=16)
    c.box(14, 14, 692, c.height - 28, fill="none", stroke=FRAME)
    c.text(36, 68, title, 38, 700, max_width=648)
    c.text(36, 110, subtitle, 26, 500, MUTED, max_width=648)
    return c


def conditions(fonts, zh):
    c = figure(
        fonts, "conditions",
        "看什么，读什么" if zh else "From spelling to sound",
        "按紧邻的字母或发音位置选读音" if zh else "Check the next letter or the sound position",
    )
    rows = [
        ("c", ("a, o, u 或辅音前", "e, i 前") if zh else ("Before a, o, u or a consonant", "Before e, i"),
         ("/k/", "/s/ 或 /θ/" if zh else "/s/ or /θ/")),
        ("g", ("a, o, u 前", "紧接 e, i") if zh else ("Before a, o, u", "Directly before e, i"),
         ("/ɡ/", "/x/")),
        ("qu", ("que, qui",), ("/ke/, /ki/", "u 不发音" if zh else "Silent u")),
        ("gu", ("gue, gui",), ("/ɡe/, /ɡi/", "u 不发音" if zh else "Silent u")),
        ("gü", ("güe, güi",), ("/ɡwe/, /ɡwi/", "ü 发 [w]" if zh else "Say ü as [w]")),
        ("j", ("任何元音前",) if zh else ("Before any vowel",), ("/x/",)),
        ("h", ("单写的 h",) if zh else ("Written alone",), ("不发音" if zh else "Silent",)),
        ("b/v", ("停顿或鼻音后", "元音之间") if zh else ("After a pause or nasal", "Between vowels"),
         ("常读 [b]" if zh else "Often [b]", "常读 [β]" if zh else "Often [β]")),
    ]
    for i, (label, inputs, outputs) in enumerate(rows):
        y = 139 + i * 98
        c.box(33, y, 654, 89)
        c.box(43, y + 10, 92, 69, fill=BLUE_BG, stroke="none")
        c.text(89, y + 57, label, 33, 700, BLUE, "middle", max_width=78)
        for k, value in enumerate(inputs):
            baseline = y + 54 if len(inputs) == 1 else y + 34 + 35 * k
            c.text(153, baseline, value, 24 if not zh else 26, 500, INK, max_width=326)
        arrow_positions = (26, 61) if len(inputs) == 2 else (47,)
        for offset in arrow_positions:
            c.arrow(488, y + offset, 508, y + offset, color=FRAME)
        for k, value in enumerate(outputs):
            baseline = y + 54 if len(outputs) == 1 else y + 34 + 35 * k
            c.text(516, baseline, value, 26, 700, BLUE, max_width=163)
    c.text(36, 946, "本课 c 在 e, i 前读 /s/。b/v 对应 /b/。"
           if zh else "Lesson c before e, i is /s/. Both b and v stand for /b/.", 24, 500, MUTED, max_width=648)
    return c


ACCENT_WORDS = [
    ("casa", "/ˈkasa/", "/ˈkasa/", True),
    ("cena", "/ˈsena/", "/ˈθena/", False),
    ("zapato", "/saˈpato/", "/θaˈpato/", False),
]


def accents(fonts, zh):
    c = figure(
        fonts, "accents",
        "seseo 与 distinción" if zh else "Seseo and distinción",
        "练习时按同一栏读完整组词" if zh else "Read down one column at a time",
    )
    columns = [
        (209, BLUE_BG, BLUE, "seseo", "本课示范" if zh else "Lesson model"),
        (454, RED_BG, RED, "distinción", "西班牙大部分地区" if zh else "Most of Spain"),
    ]
    for x, background, color, name, note in columns:
        c.box(x, 141, 228, 100, fill=background, stroke="none")
        c.text(x + 114, 181, name, 34, 700, color, "middle", max_width=206)
        c.text(x + 114, 221, note, 23, 500, color, "middle", max_width=208)
    for i, (word, seseo, distinction, same) in enumerate(ACCENT_WORDS):
        y = 255 + i * 84
        c.box(33, y, 654, 75)
        c.text(49, y + 48, word, 32, 700, max_width=146)
        c.text(323, y + 48, seseo, 34, 700, INK if same else BLUE, "middle", max_width=206)
        c.text(568, y + 48, distinction, 34, 700, INK if same else RED, "middle", max_width=206)
    c.text(
        36, 535, "casa 整词读音相同，另两词的首音不同。"
        if zh else "Same sound for casa. The other two start differently.",
        25, 500, MUTED, max_width=648,
    )
    return c


MENU = ("queso", "huevo", "pollo", "jugo de piña")
MENU_X = (56, 205, 353, 463)


def mark_letters(c, x, word, start, end, baseline, circle):
    size = 30
    left = x + c.fonts.width(word[:start], size, 700)
    right = x + c.fonts.width(word[:end], size, 700)
    if circle:
        c.add(
            f'<ellipse cx="{(left + right) / 2:.1f}" cy="{baseline - 11}" '
            f'rx="{(right - left) / 2 + 5:.1f}" ry="22" fill="none" stroke="{BLUE}" stroke-width="2.8"/>'
        )
    else:
        c.add(
            f'<path d="M{left - 2:.1f} {baseline - 1}L{right + 2:.1f} {baseline - 23}" '
            f'fill="none" stroke="{RED}" stroke-width="3.5" stroke-linecap="round"/>'
        )


def reading(fonts, zh):
    c = figure(
        fonts, "reading",
        "先看，再读菜单" if zh else "Three passes through a menu",
        "虚构价目，按从左到右的顺序读" if zh else "Fictional menu. Read from left to right.",
    )
    prompts = [
        ("圈完整组合", "qu 和 ll 各表示一个辅音。") if zh
        else ("Circle the groups", "qu and ll each stand for one consonant."),
        ("划掉无声字母", "划掉 queso 的 u 和 huevo 的 h。") if zh
        else ("Cross out silent letters", "Cross out u in queso and h in huevo."),
        ("读出每一项", "每项读完停一拍。") if zh
        else ("Say each item", "Pause for a beat after each item."),
    ]
    for i, (label, note) in enumerate(prompts):
        y = 138 + 168 * i
        color, background = ((BLUE, BLUE_BG), (RED, RED_BG), (GREEN, GREEN_BG))[i]
        c.box(33, y, 654, 155, fill=background, stroke="none")
        c.box(47, y + 13, 46, 46, fill=color, stroke="none")
        c.text(70, y + 46, str(i + 1), 28, 700, PAPER, "middle")
        c.text(108, y + 47, label, 31, 700, color, max_width=553)
        c.text(55, y + 124, note, 25, 500, INK, max_width=605)
        baseline = y + 88
        for x, word in zip(MENU_X, MENU):
            c.text(x, baseline, word, 30, 700, INK, max_width=196)
        if i == 0:
            mark_letters(c, MENU_X[0], MENU[0], 0, 2, baseline, circle=True)
            mark_letters(c, MENU_X[2], MENU[2], 2, 4, baseline, circle=True)
        elif i == 1:
            mark_letters(c, MENU_X[0], MENU[0], 1, 2, baseline, circle=False)
            mark_letters(c, MENU_X[1], MENU[1], 0, 1, baseline, circle=False)
    c.text(36, 646, "huevo 的 u 仍然发短滑音 [w]。"
           if zh else "Keep the short [w] glide in huevo.", 25, 500, MUTED, max_width=648)
    return c


def social(fonts, zh):
    heading = ("辅音与拼写", "对应规律") if zh else ("Consonants", "and Spelling", "Correspondences")
    series = "《西班牙语从零基础到高阶》" if zh else "SPANISH FROM ZERO TO ADVANCED"
    c = regions.Canvas(fonts, "social", " ".join(heading), series)
    c.box(0, 0, 1200, 630, fill=PAPER, stroke="none", rx=0)
    c.box(27, 27, 1146, 576, fill="none", stroke=FRAME, rx=12)
    c.box(713, 69, 417, 492, fill=BLUE_BG, stroke=BLUE, rx=14)
    c.text(71, 119, series, 27, 700, GREEN, max_width=616)
    c.text(71, 204, "第 2.3 节" if zh else "LESSON 2.3", 29, 700, RED, max_width=616)
    for y, line in zip((303, 392, 481), heading):
        c.text(69, y, line, 78 if zh else 64, 700, INK, max_width=621)
    c.add(f'<path d="M73 535H655" fill="none" stroke="{FRAME}" stroke-width="2"/>')
    c.text(922, 142, "先看字母组合" if zh else "READ THE SPELLING", 27, 700, BLUE, "middle", max_width=366)
    for i, (word, span, ipa) in enumerate([
        ("queso", (0, 2), "/ke/"),
        ("guiso", (0, 2), "/ɡi/"),
        ("pingüino", (3, 5), "/ɡwi/"),
    ]):
        y = 173 + i * 118
        c.box(741, y, 361, 99, fill=CARD, stroke="none")
        start, end = span
        size = 38
        x = 761
        left = x + c.fonts.width(word[:start], size, 700)
        right = x + c.fonts.width(word[:end], size, 700)
        c.box(left - 4, y + 27, right - left + 8, 45, fill=RED_BG, stroke="none", rx=5)
        c.text(x, y + 63, word, size, 700, INK, max_width=221)
        c.text(1081, y + 63, ipa, 31, 700, BLUE, "end", max_width=102)
    return c


def main():
    fonts = regions.Fonts(Path(sys.argv[1]))
    base.DESTINATION = DESTINATION
    for lang in ("en", "zh"):
        for draw in (conditions, accents, reading):
            draw(fonts, lang == "zh").save(lang)
    base.WIDTH = 1200
    with TemporaryDirectory() as temporary:
        base.DESTINATION = Path(temporary)
        for lang in ("en", "zh"):
            social(fonts, lang == "zh").save(lang)
            subprocess.run(
                ["node", "--input-type=module", "-e",
                 "import sharp from 'sharp'; await sharp(process.argv[1]).png().toFile(process.argv[2]);",
                 str(Path(temporary) / f"social-{lang}.svg"), str(DESTINATION / f"social-{lang}.png")],
                check=True, cwd=SITE,
            )


if __name__ == "__main__":
    main()
