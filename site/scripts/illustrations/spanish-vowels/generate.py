"""Draw the bilingual vowel figures and outlined artwork for the social cards."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("spanish_regions", HERE.parent / "spanish-regions/generate.py")
regions = module_from_spec(spec)
spec.loader.exec_module(regions)
base = regions.base
base.DESTINATION = HERE.parents[2] / "public/images/personal/spanish-vowels"
base.HEIGHTS = {"triangle": 592, "contrast": 820, "switch": 710, "social": 630}

PAPER, FRAME, INK, MUTED, CARD = base.PAPER, base.FRAME, base.INK, base.MUTED, base.CARD
BLUE, BLUE_BG = base.BLUE, base.BLUE_BG
RED, RED_BG = base.RED, base.RED_BG
GREEN, GREEN_BG = base.GREEN, base.GREEN_BG


def circle(canvas, x, y, radius, fill, stroke, width=2):
    canvas.add(
        f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{width}"/>'
    )


def vowel_triangle(canvas, x, y, width, height, radius, size):
    center = x + width / 2
    right = x + width
    bottom = y + height
    middle = y + height / 2
    inset = width / 4
    canvas.add(
        f'<path d="M{x} {y}H{right}L{center} {bottom}Z" fill="{BLUE_BG}" '
        f'stroke="{BLUE}" stroke-width="2" stroke-linejoin="round"/>'
    )
    canvas.add(
        f'<path d="M{x + inset} {middle}H{right - inset}M{center} {y}V{bottom}" '
        f'fill="none" stroke="{BLUE}" stroke-opacity=".55" stroke-dasharray="4 7"/>'
    )
    nodes = [
        ("i", x, y, False),
        ("u", right, y, True),
        ("e", x + inset, middle, False),
        ("o", right - inset, middle, True),
        ("a", center, bottom, False),
    ]
    for vowel, node_x, node_y, rounded in nodes:
        circle(canvas, node_x, node_y, radius, RED if rounded else CARD, RED if rounded else BLUE, 3)
        canvas.text(
            node_x, node_y + size * .35, f"/{vowel}/", size, 700,
            PAPER if rounded else BLUE, "middle", max_width=radius * 2 - 7,
        )


def triangle(fonts, zh):
    title, description = (
        ("西语五元音的位置", "横向看舌位，纵向看开口。")
        if zh else ("The five Spanish vowels", "Tongue position across, mouth opening down.")
    )
    c = regions.Canvas(fonts, "triangle", title, description)
    c.frame(title, description, zh)
    for x, label in zip((222, 423, 624), ("前", "央", "后") if zh else ("Front", "Central", "Back")):
        c.text(x, 174, label, 27, 700, BLUE, "middle", max_width=160)
    for y, label in zip((246, 364, 482), ("高 · 闭", "中", "低 · 开") if zh else ("High / close", "Mid", "Low / open")):
        c.text(40, y + 8, label, 24, 700, INK, max_width=145)

    vowel_triangle(c, 222, 246, 402, 236, 32, 35)
    for x, filled, label in (
        (53, False, "不圆唇" if zh else "Unrounded lips"),
        (399, True, "圆唇" if zh else "Rounded lips"),
    ):
        circle(c, x, 541, 11, RED if filled else CARD, RED if filled else BLUE)
        c.text(x + 23, 550, label, 26, 700, RED if filled else BLUE, max_width=236)
    return c


def draw_track(c, x, y, movement, color):
    if movement == "start":
        start, end = y - 9, y + 9
        line = f"M{x} {start}c17 0 15 18 34 18h30"
    elif movement == "end":
        start, end = y + 9, y - 9
        line = f"M{x} {start}h26c19 0 22 -18 38 -18"
    else:
        start = end = y
        line = f"M{x} {y}h64"
    c.add(f'<path d="{line}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round"/>')
    circle(c, x, start, 4.5, CARD, color)
    circle(c, x + 64, end, 4.5, color, color)


def contrast(fonts, zh):
    title, description = (
        ("稳住音色，听出偏移", "把西语练习目标与熟悉的发音习惯对照。")
        if zh else ("Keep each vowel steady", "Compare Spanish targets with familiar speech habits.")
    )
    c = regions.Canvas(fonts, "contrast", title, description)
    c.frame(title, description, zh)
    rows = [
        ("普通话 e", "[ɤ]  舌位靠后", "/e/  舌位靠前", "steady") if zh
        else ("Mandarin e", "[ɤ]  Tongue farther back", "/e/  Tongue forward", "steady"),
        ("普通话 o", "[uo]  开头有滑动", "/o/  直接到位", "start") if zh
        else ("Mandarin o", "[uo]  Glide at the start", "/o/  Start in position", "start"),
        ("英语 say 和 go", "/eɪ/、/oʊ/  尾部滑动", "/e/、/o/  保持音色", "end") if zh
        else ("English say and go", "/eɪ/, /oʊ/  Glide at the end", "/e/, /o/  Hold steady", "end"),
        ("英语 about", "/ə/  轻读时央化", "轻读也保留音色", "steady") if zh
        else ("English about", "/ə/  Unstressed, central", "Keep unstressed vowels clear", "steady"),
    ]
    for i, (label, offset, target, movement) in enumerate(rows):
        y = 134 + i * 130
        c.box(36, y, 648, 118, fill=CARD, stroke=FRAME, rx=12)
        c.text(55, y + 34, label, 27, 700, INK, max_width=600)
        c.text(55, y + 68, offset, 24, 700, RED, max_width=480)
        c.text(55, y + 100, target, 24, 700, BLUE, max_width=480)
        draw_track(c, 591, y + 59, movement, RED)
        draw_track(c, 591, y + 91, "steady", BLUE)

    c.box(36, 664, 648, 114, fill=BLUE_BG, stroke=BLUE, rx=12)
    c.text(57, 707, "tomate", 38, 700, BLUE, max_width=192)
    c.text(57, 745, "元音依次读清" if zh else "All three stay clear", 23, 700, BLUE, max_width=240)
    parts = (("o", "轻读"), ("a", "重读"), ("e", "轻读")) if zh else (
        ("o", "Unstressed"), ("a", "Stressed"), ("e", "Unstressed"),
    )
    for i, (vowel, label) in enumerate(parts):
        x = 348 + i * 123
        c.text(x, 713, f"/{vowel}/", 38, 700, RED if vowel == "a" else BLUE, "middle")
        c.text(x, 748, label, 21, 700, INK, "middle", max_width=118)
    return c


def switching(fonts, zh):
    title, description = (
        ("只换一个元音", "共同的 /p/ 和 /so/ 保持原样。")
        if zh else ("Change just one vowel", "Keep the /p/ and /so/ the same.")
    )
    c = regions.Canvas(fonts, "switch", title, description)
    c.frame(title, description, zh)
    meanings = ("一步", "重量", "楼层", "沉渣", "放了") if zh else (
        "Step", "Weight", "Floor", "Sediment", "Put (past)",
    )
    for i, (vowel, meaning) in enumerate(zip("aeiou", meanings)):
        x = 36 + i * 131
        c.box(x, 134, 124, 151, fill=CARD, stroke=FRAME)
        c.text(x + 62, 176, f"/{vowel}/", 27, 700, RED, "middle")
        word_x = x + (124 - fonts.width(f"p{vowel}so", 34, 700)) / 2
        for span, color in (("p", INK), (vowel, RED), ("so", INK)):
            word_x += c.text(word_x, 222, span, 34, 700, color)
        c.text(x + 62, 262, meaning, 21, 700, MUTED, "middle", max_width=116)

    steps = (
        ("看口形", "看嘴唇是否收圆，开口是否到位。"),
        ("慢读单音", "保持同一个音色，随后把音放回词里。"),
        ("回放核对", "听变化处，找准一处再重录。"),
    ) if zh else (
        ("Look at your mouth", "Check your lip shape and mouth opening."),
        ("Say the vowel slowly", "Hold it steady, then put it back in the word."),
        ("Listen to the recording", "Find one change to make, then record again."),
    )
    for i, (heading, note) in enumerate(steps):
        y = 316 + i * 123
        c.box(36, y, 648, 101, fill=GREEN_BG, stroke=GREEN, rx=12)
        circle(c, 71, y + 34, 18, GREEN, GREEN)
        c.text(71, y + 43, str(i + 1), 25, 700, PAPER, "middle")
        c.text(106, y + 42, heading, 30, 700, GREEN, max_width=545)
        c.text(106, y + 78, note, 24, 500, INK, max_width=545)
        if i < len(steps) - 1:
            c.arrow(71, y + 105, 71, y + 121, GREEN, 2.5)
    return c


def social(fonts, zh):
    heading = ("五个元音与", "清晰发音") if zh else ("The Five Vowels", "and Clear", "Pronunciation")
    series = "《西班牙语从零基础到高阶》" if zh else "SPANISH FROM ZERO TO ADVANCED"
    c = regions.Canvas(fonts, "social", " ".join(heading), series)
    c.box(0, 0, 1200, 630, fill=PAPER, stroke="none", rx=0)
    c.box(27, 27, 1146, 576, fill="none", stroke=FRAME, rx=12)
    c.box(712, 69, 418, 492, fill=GREEN_BG, stroke=GREEN, rx=14)
    c.text(71, 119, series, 27, 700, GREEN, max_width=597)
    c.text(71, 204, "第 2.2 节" if zh else "LESSON 2.2", 29, 700, RED, max_width=597)
    for y, line in zip((304, 391, 478), heading):
        c.text(69, y, line, 78 if zh else 66, 700, INK, max_width=599)
    c.add(f'<path d="M73 535H654" fill="none" stroke="{FRAME}" stroke-width="2"/>')
    c.text(921, 139, "舌位三角" if zh else "VOWEL TRIANGLE", 26, 700, GREEN, "middle", max_width=360)
    vowel_triangle(c, 787, 232, 268, 230, 32, 35)
    return c


def main():
    fonts = regions.Fonts(Path(sys.argv[1]))
    temporary = Path(sys.argv[2])
    temporary.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "zh"):
        for draw in (triangle, contrast, switching):
            draw(fonts, lang == "zh").save(lang)
    base.WIDTH = 1200
    base.DESTINATION = temporary
    for lang in ("en", "zh"):
        social(fonts, lang == "zh").save(lang)


if __name__ == "__main__":
    main()
