"""Render the bilingual figures for section 1.2 of Spanish from Zero to Advanced
(the main difficulties Chinese speakers meet in Spanish).

    python generate.py /path/to/fonts

The drawing helpers, including the phonetic symbols and the Chinese wrapping
that keeps Spanish words whole, come from ../spanish-regions/generate.py; see
README.md for the fonts and sources.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("region_figures", HERE.parent / "spanish-regions/generate.py")
regions = module_from_spec(spec)
spec.loader.exec_module(regions)
base = regions.base

base.DESTINATION = HERE.parents[2] / "public/images/personal/spanish-difficulties"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"marks": 900, "sounds": 960, "week": 900}

PAPER, FRAME, INK, MUTED, CARD = base.PAPER, base.FRAME, base.INK, base.MUTED, base.CARD
BLUE, BLUE_BG, RED, RED_BG = base.BLUE, base.BLUE_BG, base.RED, base.RED_BG
GREEN, GREEN_BG, OCHRE, OCHRE_BG = base.GREEN, base.GREEN_BG, base.OCHRE, base.OCHRE_BG


def badge(c, x, y, number, color):
    c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="16" fill="{color}"/>')
    c.text(x, y + 7.5, str(number), 21, 700, PAPER, "middle")


# ---------------------------------------------------------------- Figure 1
def marks(fonts, zh):
    c = regions.Canvas(fonts, "marks", "中文可以不标、西语要标出的信息" if zh else "What Chinese can leave unmarked and Spanish marks",
                       "一句西语里的重音、性数和人称标记。" if zh else "Stress, gender and number, and person in one Spanish sentence.")
    c.frame("同一个意思，西语多标了什么" if zh else "Same idea, extra marks in Spanish",
            "一句话同时带着三种标记" if zh else "One sentence carries three kinds of marks", zh)
    c.box(36, 130, 648, 92, fill=CARD, stroke=MUTED)
    c.text(60, 188, "朋友在家。", 34, 700, INK)
    c.text(660, 170, "没有说几个人" if zh else "How many friends? Open.", 21, 500, MUTED, "end")
    c.text(660, 202, "也没有说男女" if zh else "Men or women? Open.", 21, 500, MUTED, "end")
    c.arrow(360, 228, 360, 248, MUTED)
    # The Spanish sentence, with a numbered mark above each word concerned.
    c.box(36, 254, 648, 118, fill=PAPER, stroke=INK)
    words = [("Mis ", INK), ("amigas", GREEN), (" ", INK), ("están", RED), (" en casa.", INK)]
    size = 40
    x = 360 - sum(fonts.width(word, size, 700) for word, _ in words) / 2
    for word, color in words:
        w = c.text(x, 350, word, size, 700, color)
        if color == GREEN:
            badge(c, x + w / 2, 288, 2, GREEN)
        if color == RED:
            badge(c, x + w / 2 - 21, 288, 1, RED)
            badge(c, x + w / 2 + 21, 288, 3, BLUE)
        x += w
    rows = ([
        (RED, RED_BG, "重音", "读得最突出的\n音节", [("esta", "/ˈesta/", "这个"), ("está", "/esˈta/", "在")]),
        (GREEN, GREEN_BG, "名词的性和数", "词尾 as：\n女性，不止一位", [("amigo", "一位，男性", ""), ("amigas", "几位，女性", "")]),
        (BLUE, BLUE_BG, "动词的人称", "词尾 n：\n不止一个人", [("está", "一个人在", ""), ("están", "几个人在", "")]),
    ] if zh else [
        (RED, RED_BG, "Stress", "The syllable that\nstands out", [("esta", "/ˈesta/", "this"), ("está", "/esˈta/", "is at")]),
        (GREEN, GREEN_BG, "Gender, number", "Ending as: women,\nmore than one", [("amigo", "one, male", ""), ("amigas", "several, female", "")]),
        (BLUE, BLUE_BG, "Person", "Ending n: more\nthan one person", [("está", "one person is", ""), ("están", "several are", "")]),
    ])
    for i, (color, tint, head, note, cells) in enumerate(rows):
        y, h = 388 + i * 146, 134
        c.box(36, y, 648, h, fill=tint, stroke=color)
        badge(c, 66, y + 34, i + 1, color)
        c.text(92, y + 42, head, 24 if zh else 21, 700, color, max_width=176)
        for k, part in enumerate(note.split("\n")):
            c.text(54, y + 82 + k * 30, part, 21, 500, INK, max_width=216)
        for k, (word, line, meaning) in enumerate(cells):
            left = 280 + k * 200
            c.box(left, y + 14, 188, h - 28, fill=CARD, stroke=color, rx=8)
            c.text(left + 94, y + 52, word, 29, 700, INK, "middle")
            if meaning:
                c.text(left + 94, y + 80, line, 22, 500, color, "middle")
                c.text(left + 94, y + 107, meaning, 20, 500, INK, "middle")
            else:
                c.text(left + 94, y + 92, line, 21, 500, INK, "middle", max_width=176)
    c.text(360, 860, "中文需要时也能补上：两位女性朋友在家。" if zh else "Chinese can add this when needed: 两位女性朋友在家。", 21, 500, MUTED, "middle", max_width=640)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 2
def sounds(fonts, zh):
    c = regions.Canvas(fonts, "sounds", "五个元音与 r、rr 的辨认卡" if zh else "Recognition card for five vowels and r, rr",
                       "每个元音一个常见词，r 与 rr 各一个词。" if zh else "One common word per vowel and one each for r and rr.")
    c.frame("先认出这七个音" if zh else "Seven sounds to recognize first",
            "示范美洲常见的 seseo 读音" if zh else "Model: the seseo pronunciation common in the Americas", zh)
    c.text(36, 156, "五个元音，各配一个词" if zh else "Five vowels, one word each", 23, 700, BLUE)
    vowels = [("a", "casa", "/ˈkasa/", "房子", "house"), ("e", "mesa", "/ˈmesa/", "桌子", "table"), ("i", "piso", "/ˈpiso/", "地面", "floor"),
              ("o", "foto", "/ˈfoto/", "照片", "photo"), ("u", "luna", "/ˈluna/", "月亮", "moon")]
    for i, (letter, word, ipa, chinese, english) in enumerate(vowels):
        x, w = 36 + i * 131, 124
        c.box(x, 174, w, 238, fill=BLUE_BG, stroke=BLUE)
        c.text(x + w / 2, 230, letter, 50, 700, BLUE, "middle")
        c.text(x + w / 2, 266, f"/{letter}/", 24, 500, MUTED, "middle")
        c.add(f'<path d="M{x + 18} 284H{x + w - 18}" stroke="{BLUE}" stroke-width="1.4" opacity=".5"/>')
        c.text(x + w / 2, 322, word, 29, 700, INK, "middle")
        c.text(x + w / 2, 356, ipa, 24, 500, RED, "middle")
        c.text(x + w / 2, 392, chinese if zh else english, 21, 500, INK, "middle")
    c.text(360, 444, "音质始终清楚，中途不滑向别的音" if zh else "Each keeps one clear quality from start to end", 21, 500, MUTED, "middle", max_width=640)

    c.text(36, 494, "r 与 rr，位于两个元音之间" if zh else "r and rr between two vowels", 23, 700, OCHRE)
    taps = ([("pero", "/ˈpeɾo/", "但是", "舌尖轻碰一次", GREEN, GREEN_BG, 1), ("perro", "/ˈpero/", "狗", "舌尖颤动几次", RED, RED_BG, 4)] if zh else
            [("pero", "/ˈpeɾo/", "but", "one light touch", GREEN, GREEN_BG, 1), ("perro", "/ˈpero/", "dog", "several vibrations", RED, RED_BG, 4)])
    for i, (word, ipa, meaning, action, color, tint, count) in enumerate(taps):
        x, w = 36 + i * 330, 318
        c.box(x, 512, w, 262, fill=tint, stroke=color)
        c.text(x + w / 2, 562, word, 38, 700, INK, "middle")
        c.text(x + w / 2, 600, ipa, 28, 500, color, "middle")
        c.text(x + w / 2, 632, meaning, 21, 500, INK, "middle")
        # The ridge is the straight line; every peak that meets it is a contact.
        c.add(f'<path d="M{x + 34} 658H{x + w - 34}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>')
        step = 46
        start = x + w / 2 - count * step / 2
        path = f"M{x + 40} 712H{start:.1f}"
        for k in range(count):
            left = start + k * step
            path += f"C{left + step * .3:.1f} 712 {left + step * .3:.1f} 663 {left + step / 2:.1f} 663C{left + step * .7:.1f} 663 {left + step * .7:.1f} 712 {left + step:.1f} 712"
        c.add(f'<path d="{path}H{x + w - 40}" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>')
        c.text(x + w / 2, 754, action, 23, 700, color, "middle", max_width=w - 20)
    c.text(360, 804, "横线表示上齿龈，曲线表示舌尖" if zh else "Straight line: ridge behind the teeth. Curve: tongue tip.", 19, 500, MUTED, "middle", max_width=650)
    c.box(36, 822, 648, 56, fill=OCHRE_BG, stroke=OCHRE)
    c.text(360, 858, "词首的 r 也颤动几次：rosa /ˈrosa/ 玫瑰" if zh else "r at the start of a word vibrates too: rosa /ˈrosa/ rose", 22, 700, INK, "middle", max_width=630)
    c.text(360, 916, "这张卡用来辨认，练习时要配真人录音" if zh else "Use the card to recognize sounds, with real recordings", 21, 500, MUTED, "middle", max_width=640)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 3
def week(fonts, zh):
    c = regions.Canvas(fonts, "week", "第一周练习卡" if zh else "First week practice card",
                       "三个难点各写明听什么、说什么、先不展开什么。" if zh else "What to listen for, what to say, and what to leave for later.")
    c.frame("第一周练习卡" if zh else "First week practice card",
            "三个难点，每天各做一点" if zh else "Three difficulties, a little of each every day", zh)
    labels = ["听什么", "说什么", "先不展开"] if zh else ["Listen", "Say", "Later"]
    cards = ([
        (RED, RED_BG, "五个元音", ["真人录音里的 paso, peso, piso", "casa, mesa, piso, foto, luna", "口形和舌位，留到第 2 章"]),
        (GREEN, GREEN_BG, "名词的性和数", ["名词前面是 un 还是 una", "Tengo una mochila nueva.", "例外和冠词规则，留到第 5 章"]),
        (BLUE, BLUE_BG, "动词的人称", ["动词是 hablo 还是 habla", "Hablo chino. Mi amiga habla chino.", "整张变位表，留到第 8 章"]),
    ] if zh else [
        (RED, RED_BG, "Five vowels", ["paso, peso, piso in real recordings", "casa, mesa, piso, foto, luna", "Mouth and tongue position: Chapter 2"]),
        (GREEN, GREEN_BG, "Gender and number of nouns", ["Is it un or una before the noun?", "Tengo una mochila nueva.", "Exceptions, article rules: Chapter 5"]),
        (BLUE, BLUE_BG, "Person of verbs", ["Is the verb hablo or habla?", "Hablo chino. Mi amiga habla chino.", "Full conjugation tables: Chapter 8"]),
    ])
    for i, (color, tint, head, lines) in enumerate(cards):
        y, h = 132 + i * 248, 234
        c.box(36, y, 648, h, fill=tint, stroke=color)
        badge(c, 68, y + 33, i + 1, color)
        c.text(96, y + 42, head, 26, 700, color, max_width=570)
        for k, (label, line) in enumerate(zip(labels, lines)):
            top = y + 62 + k * 55
            later = k == 2
            c.box(52, top, 616, 48, fill=PAPER if later else CARD, stroke=MUTED if later else color, rx=8, dash=later)
            c.text(70, top + 32, label, 22, 700, MUTED if later else color, max_width=100)
            c.text(180, top + 32, line, 23, 700 if k == 1 else 500, MUTED if later else INK, max_width=480)
    c.save("zh" if zh else "en")


def main():
    fonts = regions.Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (marks, sounds, week):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
