"""Render the bilingual figures for section 1.3 of Spanish from Zero to Advanced
(training listening, speaking, reading, and writing together).

    python generate.py /path/to/fonts

The drawing helpers come from ../spanish-regions/generate.py; see README.md for
the fonts.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("region_figures", HERE.parent / "spanish-regions/generate.py")
regions = module_from_spec(spec)
spec.loader.exec_module(regions)
base = regions.base

base.DESTINATION = HERE.parents[2] / "public/images/personal/spanish-four-skills"
# Fixed heights keep both language versions the same size in the article markup.
base.HEIGHTS = {"gaps": 960, "loop": 1000, "session": 960}

PAPER, INK, MUTED, CARD = base.PAPER, base.INK, base.MUTED, base.CARD
BLUE, BLUE_BG, RED, RED_BG = base.BLUE, base.BLUE_BG, base.RED, base.RED_BG
GREEN, GREEN_BG, OCHRE, OCHRE_BG = base.GREEN, base.GREEN_BG, "#8a5a14", base.OCHRE_BG
PURPLE, PURPLE_BG = "#6b4f86", "#ece4f1"


def badge(c, x, y, number, color):
    c.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="17" fill="{color}"/>')
    c.text(x, y + 7.8, str(number), 22, 700, PAPER, "middle")


def link(c, x1, x2, y, color=RED):
    """The curved line used in the lesson for words that run together."""
    c.add(f'<path d="M{x1:.1f} {y:.1f}Q{(x1 + x2) / 2:.1f} {y + 13:.1f} {x2:.1f} {y:.1f}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round"/>')


# ---------------------------------------------------------------- Figure 1
def gaps(fonts, zh):
    c = regions.Canvas(fonts, "gaps", "三种常见的偏科与补救动作" if zh else "Three common gaps and how to repair them",
                       "三种练法各断在哪里，以及用同一句话可以补做的动作。" if zh else "Where each habit breaks, and an action with the same sentence that repairs it.")
    c.frame("练习断在哪里，怎样接上" if zh else "Where practice breaks, and the repair",
            "三张卡都用同一句话" if zh else "All three cards use the same sentence", zh)
    c.box(36, 130, 648, 64, fill=CARD, stroke=INK)
    c.text(360, 172, "Un café con leche, por favor.", 28, 700, INK, "middle")
    cards = ([
        (RED, RED_BG, "只看不说", "看得懂，也能默念\n开口时一个词\n一个词地找", "出声读三遍\n盖住文字说一遍\n用手机录下来"),
        (BLUE, BLUE_BG, "只背词不听", "认识 café 和 leche\n连成一句就\n听不出来", "先听整句三遍\n再从声音里\n找出背过的词"),
        (GREEN, GREEN_BG, "只听不写", "听得懂，也跟得上\n写成 cafe\n漏了重音符号", "听完写下这一句\n逐个字母对照\n改好再读出声"),
    ] if zh else [
        (RED, RED_BG, "Reading without speaking", "You follow the text,\nbut you search for\nevery word aloud", "Read it aloud 3 times\nSay it from memory\nRecord it once"),
        (BLUE, BLUE_BG, "Word lists without listening", "You know café, leche,\nbut miss them in\na whole sentence", "Hear the sentence\n3 times, then find\nthe words you know"),
        (GREEN, GREEN_BG, "Listening without writing", "You can repeat it,\nbut you write cafe\nwithout its mark", "Write what you hear\nCheck every letter\nRead it aloud again"),
    ])
    for i, (color, tint, head, broken, repair) in enumerate(cards):
        y, h = 210 + i * 238, 226
        c.box(36, y, 648, h, fill=tint, stroke=color)
        badge(c, 68, y + 32, i + 1, color)
        c.text(96, y + 41, head, 26, 700, color, max_width=570)
        for k, (label, lines) in enumerate(((("断在这里" if zh else "The break"), broken), (("这样接上" if zh else "The repair"), repair))):
            left = 52 + k * 326
            c.box(left, y + 60, 290, 152, fill=PAPER if k == 0 else CARD, stroke=MUTED if k == 0 else color, rx=8, dash=k == 0)
            c.text(left + 18, y + 90, label, 20, 700, MUTED if k == 0 else color)
            for n, line in enumerate(lines.split("\n")):
                c.text(left + 18, y + 124 + n * 33, line, 23, 500, INK, max_width=262)
        c.arrow(347, y + 136, 371, y + 136, color, 3.5)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 2
def loop(fonts, zh):
    c = regions.Canvas(fonts, "loop", "同一份材料走四步" if zh else "One text, four steps",
                       "四句咖啡店对话依次经过听辨、跟读、标注、改写。" if zh else "A four line cafe dialogue passes through listening, repeating, marking, and rewriting.")
    c.frame("同一份材料，走完四步" if zh else "One text, four steps",
            "材料不换，每一步换一种用法" if zh else "The text stays the same; its use changes at each step", zh)
    c.box(36, 130, 648, 172, fill=CARD, stroke=INK)
    lines = [("Elena", "Hola, buenos días. ¿Qué va a tomar?"), ("沈乔" if zh else "Shen", "Un café con leche, por favor."),
             ("Elena", "¿Para tomar aquí o para llevar?"), ("沈乔" if zh else "Shen", "Para tomar aquí. Gracias.")]
    for k, (who, line) in enumerate(lines):
        c.text(58, 166 + k * 38, who, 20, 700, BLUE if k % 2 == 0 else GREEN)
        c.text(136, 166 + k * 38, line, 24, 500, INK, max_width=530)
    c.arrow(350, 306, 350, 326, MUTED, 3)
    check = "检查点" if zh else "Check"
    steps = ([
        (BLUE, BLUE_BG, "听辨", "盖住文字，听三遍", "说得出句数，抓到两个词"),
        (RED, RED_BG, "跟读开口", "听一句说一句，再录整段", "每句一口气说完"),
        (OCHRE, OCHRE_BG, "认读标注", None, "指得出每个词的开头"),
        (GREEN, GREEN_BG, "替换改写", "Un café → Un té", "符号没漏，读得出声"),
    ] if zh else [
        (BLUE, BLUE_BG, "Listen", "Cover the text, listen 3 times", "sentences counted, 2 words caught"),
        (RED, RED_BG, "Repeat aloud", "Say each line, then record it all", "every line in one breath"),
        (OCHRE, OCHRE_BG, "Read and mark", None, "you see where each word begins"),
        (GREEN, GREEN_BG, "Rewrite", "Un café → Un té", "no mark missing, read aloud"),
    ])
    for i, (color, tint, head, action, point) in enumerate(steps):
        y, h = 332 + i * 148, 126
        c.box(36, y, 588, h, fill=tint, stroke=color)
        badge(c, 66, y + 33, i + 1, color)
        c.text(94, y + 42, head, 25, 700, color, max_width=500)
        if action and "→" in action:
            before, after = action.split(" → ")
            w = c.text(56, y + 78, before, 24, 700, INK)
            c.arrow(56 + w + 14, y + 70, 56 + w + 46, y + 70, color, 3)
            c.text(56 + w + 60, y + 78, after, 24, 700, INK)
        elif action:
            c.text(56, y + 78, action, 23, 500, INK, max_width=550)
        else:
            x = 56
            spots = {}
            for key, part, fill in (("", "¿", INK), ("", "QUÉ", color), ("va", " va", INK), ("a", " a", INK), ("", " to", INK), ("", "MAR", color), ("", "?", INK)):
                w = c.text(x, y + 76, part, 24, 700, fill)
                spots[key] = (x, w)
                x += w
            link(c, spots["va"][0] + spots["va"][1] - 8, spots["a"][0] + spots["a"][1] - 5, y + 81)
        c.text(56, y + 111, check, 20, 700, color)
        c.text(56 + fonts.width(check, 20, 700) + 14, y + 111, point, 21, 500, INK, max_width=480)
        if i < 3:
            c.arrow(330, y + h + 3, 330, y + h + 19, MUTED, 3)
    # What was written goes back to sound: from step 4 up to step 2.
    top, bottom = 332 + 148 + 63, 332 + 3 * 148 + 63
    c.add(f'<path d="M628 {bottom}H648Q660 {bottom} 660 {bottom - 12}V{top + 12}Q660 {top} 648 {top}H640" fill="none" stroke="{RED}" stroke-width="3" stroke-linecap="round" stroke-dasharray="8 6"/>')
    c.arrow(644, top, 628, top, RED, 3)
    c.text(360, 944, "虚线：自己写的句子，回到第二步读出声" if zh else "Dashed line: read your own sentences aloud, as in step 2", 21, 500, RED, "middle", max_width=640)
    c.text(360, 972, "大写表示重读，弧线表示连读" if zh else "Capitals: stressed syllable. Curved line: linking.", 19, 500, MUTED, "middle", max_width=640)
    c.save("zh" if zh else "en")


# ---------------------------------------------------------------- Figure 3
def session(fonts, zh):
    c = regions.Canvas(fonts, "session", "20 分钟微训练的时间分配" if zh else "How to divide a 20 minute session",
                       "五段时间，各有动作和产出。" if zh else "Five parts, each with an action and a product.")
    c.frame("20 分钟，这样分" if zh else "Dividing 20 minutes",
            "时间条按比例绘制，一格是一分钟" if zh else "The bar is drawn to scale, one cell per minute", zh)
    parts = ([
        (BLUE, BLUE_BG, 5, "听辨", "看中文大意，盖住文字听三遍", "句数，两个熟词"),
        (RED, RED_BG, 6, "跟读开口", "每句三遍，整段复述一遍", "一段录音"),
        (OCHRE, OCHRE_BG, 4, "认读标注", "标重读音节、连读和符号", "一份标注"),
        (GREEN, GREEN_BG, 4, "替换改写", "抄两句，换一处，写两句自己的话", "几行手写句子"),
        (PURPLE, PURPLE_BG, 1, "回听", "听自己的录音，只挑一处", "明天要改的一件事"),
    ] if zh else [
        (BLUE, BLUE_BG, 5, "Listen", "Know the meaning, then listen 3 times", "sentence count, two words"),
        (RED, RED_BG, 6, "Repeat aloud", "Each line 3 times, then all of it", "one recording"),
        (OCHRE, OCHRE_BG, 4, "Read and mark", "Mark stress, links, and written marks", "one marked text"),
        (GREEN, GREEN_BG, 4, "Rewrite", "Copy 2 lines, change 1, write 2", "a few handwritten lines"),
        (PURPLE, PURPLE_BG, 1, "Listen back", "Play your recording, pick one spot", "one thing to change"),
    ])
    unit, x = 648 / 20, 36.0
    for i, (color, _, minutes, *_rest) in enumerate(parts):
        w = unit * minutes
        c.add(f'<rect x="{x:.1f}" y="134" width="{w:.1f}" height="58" fill="{color}" stroke="{PAPER}" stroke-width="2"/>')
        for k in range(1, minutes):
            c.add(f'<path d="M{x + k * unit:.1f} 182V192" stroke="{PAPER}" stroke-width="1.5" opacity=".8"/>')
        c.text(x + w / 2, 172, str(minutes), 26, 700, PAPER, "middle")
        x += w
    c.text(36, 218, "0", 19, 500, MUTED)
    c.text(684, 218, "20 分钟" if zh else "20 min", 19, 500, MUTED, "end")
    keep = "留下" if zh else "Keep"
    for i, (color, tint, minutes, head, action, product) in enumerate(parts):
        y, h = 234 + i * 134, 122
        c.box(36, y, 648, h, fill=tint, stroke=color)
        c.add(f'<rect x="36" y="{y}" width="104" height="{h}" rx="10" fill="{color}"/>')
        c.text(88, y + 62, str(minutes), 42, 700, PAPER, "middle")
        c.text(88, y + 94, "分钟" if zh else "min", 20, 500, PAPER, "middle")
        c.text(160, y + 38, head, 25, 700, color, max_width=500)
        c.text(160, y + 72, action, 23, 500, INK, max_width=508)
        w = c.text(160, y + 104, keep, 20, 700, color)
        c.text(160 + w + 14, y + 104, product, 22, 500, INK, max_width=430)
    c.text(360, 928, "做不完就减句子，四步都保留" if zh else "Short of time? Cut sentences and keep all four steps.", 21, 500, MUTED, "middle", max_width=640)
    c.save("zh" if zh else "en")


def main():
    fonts = regions.Fonts(sys.argv[1])
    for zh in (True, False):
        for figure in (gaps, loop, session):
            figure(fonts, zh)


if __name__ == "__main__":
    main()
