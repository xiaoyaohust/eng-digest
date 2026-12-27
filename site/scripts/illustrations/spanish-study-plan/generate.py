"""Draw section 1.4 figures and temporary social card SVGs with outlined type."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("lesson_figures", HERE.parent / "early-pottery/generate.py")
draw = module_from_spec(spec)
spec.loader.exec_module(draw)

ASSETS = HERE.parents[2] / "public/images/personal/spanish-study-plan"
draw.DESTINATION = ASSETS
draw.HEIGHTS = {"week": 762, "portfolio": 868, "restart": 838, "social": 630}

BLUE, BLUE_BG = draw.BLUE, draw.BLUE_BG
GREEN, GREEN_BG = draw.GREEN, draw.GREEN_BG
RED, RED_BG = draw.RED, draw.RED_BG
PAPER, INK, MUTED, FRAME, CARD = draw.PAPER, draw.INK, draw.MUTED, draw.FRAME, draw.CARD


def week(fonts, zh):
    heading, subtitle = (
        ("一周两档练习", "教学样例，按作息调整。每次选一档。") if zh else
        ("A week at two paces", "Example only. Adjust the times and choose one routine per session.")
    )
    c = draw.Canvas(fonts, "week", heading, subtitle)
    c.frame(heading, subtitle, zh)
    for x, label, color in (
        (220, "最低保底档" if zh else "Minimum", GREEN),
        (456, "标准推进档" if zh else "Standard", BLUE),
    ):
        c.box(x, 133, 224, 55, fill=color, stroke=color)
        c.text(x + 112, 170, label, 27, 700, PAPER, "middle")
    days = (
        [("周一", "晚饭后"), ("周二", "午休"), ("周三", "午休"), ("周四", "下班后"),
         ("周五", "晚饭后"), ("周六", "上午"), ("周日", "睡前")] if zh else
        [("Mon", "After dinner"), ("Tue", "Lunch"), ("Wed", "Lunch"), ("Thu", "After work"),
         ("Fri", "After dinner"), ("Sat", "Morning"), ("Sun", "Before bed")]
    )
    for i, ((day, slot), minutes) in enumerate(zip(days, ((15, 35), (), (18, 35), (), (15, 30), (20, 40), (10,)))):
        y = 200 + i * 75
        c.box(38, y, 170, 65, fill=CARD)
        c.text(51, y + 27, day, 25, 700)
        c.text(51, y + 52, slot, 22, fill=MUTED)
        if len(minutes) == 2:
            for x, n, color, tint in zip((220, 456), minutes, (GREEN, BLUE), (GREEN_BG, BLUE_BG)):
                c.box(x, y, 224, 65, fill=tint, stroke=color)
                c.box(x + 13, y + 48, n * 4.9, 7, fill=color, stroke=color, rx=3)
                c.text(x + 13, y + 37, f"{n} 分钟" if zh else f"{n} min", 27, 700, color)
        else:
            review = bool(minutes)
            c.box(220, y, 460, 65, fill=RED_BG if review else PAPER,
                  stroke=RED if review else FRAME, dash=not review)
            label = ("复盘 10 分钟" if zh else "10 min weekly review") if review else ("留白" if zh else "Keep free")
            c.text(450, y + 42, label, 26, 700, RED if review else MUTED, "middle")
    c.save("zh" if zh else "en")


def portfolio(fonts, zh):
    heading, subtitle = (
        ("个人学习档案四栏", "同一个日期和节次，可以在四栏之间找到线索。") if zh else
        ("Four parts of a learning portfolio", "Use the date and lesson to find related entries.")
    )
    c = draw.Canvas(fonts, "portfolio", heading, subtitle)
    c.frame(heading, subtitle, zh)
    rows = ([
        ("学习日志", "每次练完", "日期、节次、用时、动作和卡点"),
        ("错题与卡点本", "重复时记，到期复查", "原样、核对来源、修正动作和复查日"),
        ("录音与写作样本库", "例如每两周", "保留同题录音和短文，记下提示条件"),
        ("阶段自查记录", "每章结束", "按目标试做，记表现、证据和下一步"),
    ] if zh else [
        ("Study log", "After each session", "Date, lesson, time, action, and difficulty"),
        ("Error and difficulty log", "When a problem recurs", "Attempt, reference, repair, and next check"),
        ("Audio and writing samples", "For example, every two weeks", "Save comparable work and note any cues"),
        ("Progress check", "At the end of a chapter", "Try the goal. Note evidence and next action"),
    ])
    colors = ((BLUE, BLUE_BG), (RED, RED_BG), (GREEN, GREEN_BG), (BLUE, BLUE_BG))
    for i, ((title, when, what), (color, tint)) in enumerate(zip(rows, colors)):
        y = 132 + i * 157
        c.box(40, y, 640, 132, fill=tint, stroke=color)
        c.text(64, y + 37, title, 30, 700, color, max_width=590)
        c.text(64, y + 74, when, 24, 700, color, max_width=590)
        c.text(64, y + 108, what, 25, max_width=590)
        if i < 3:
            c.arrow(360, y + 135, 360, y + 153, color, 3)
    c.box(40, 766, 640, 65, fill=CARD, stroke=FRAME)
    c.text(360, 808, "周复盘：用一条证据改下周一项安排" if zh else
           "Weekly review: use one result to adjust the plan", 25, 700, INK, "middle", max_width=610)
    c.save("zh" if zh else "en")


def restart(fonts, zh):
    heading, subtitle = (
        ("中断后怎样接回一周", "样例提示：中断三天以上，下一处空档先降档。") if zh else
        ("Resuming after a break", "Example cue: after three days away, begin with the minimum.")
    )
    c = draw.Canvas(fonts, "restart", heading, subtitle)
    c.frame(heading, subtitle, zh)
    steps = ([
        ("翻出最后一条日志", "划去过期时段，跳过积下的课时"),
        ("做一次最低保底档", "在下一处空档练旧句，核对并存档"),
        ("接回当前这一周", "空档够就恢复标准档，忙就留在保底档"),
    ] if zh else [
        ("Open the last log entry", "Cross out old slots and skip missed sessions"),
        ("Do one minimum routine", "Try, check, and save a line in the next slot"),
        ("Rejoin the current week", "Use the standard routine when time allows"),
    ])
    for i, (title, action) in enumerate(steps, 1):
        y = 129 + (i - 1) * 129
        c.box(38, y, 595, 105, fill=GREEN_BG, stroke=GREEN)
        c.add(f'<circle cx="70" cy="{y + 35}" r="18" fill="{GREEN}"/>')
        c.text(70, y + 43, str(i), 24, 700, PAPER, "middle")
        c.text(100, y + 46, title, 29, 700, GREEN, max_width=504)
        c.text(61, y + 84, action, 25, max_width=545)
        c.arrow(336, y + 109, 336, y + 126, MUTED, 3)
    c.box(38, 516, 595, 183, fill=RED_BG, stroke=RED)
    c.text(61, 555, "周末复盘 10 分钟" if zh else "10 min weekend review", 29, 700, RED)
    lines = (["能做出什么？", "卡在哪一步？", "下周改什么，何时核对？"] if zh else
             ["What can I produce?", "Where did I get stuck?", "What will I change and check next week?"])
    for i, line in enumerate(lines):
        c.text(61, 596 + i * 36, line, 25, max_width=545)
    c.arrow(336, 703, 336, 721, MUTED, 3)
    c.box(38, 726, 595, 70, fill=BLUE_BG, stroke=BLUE)
    c.text(336, 771, "把一项改动写回日历" if zh else "Put one change on the calendar",
           27, 700, BLUE, "middle")
    # The new calendar feeds the next ordinary week, bypassing the restart steps.
    c.add(f'<path d="M638 762H659Q672 762 672 749V444Q672 431 659 431H642" fill="none" stroke="{BLUE}" stroke-width="3"/>')
    c.arrow(649, 431, 635, 431, BLUE, 3)
    c.save("zh" if zh else "en")


def social(fonts, zh):
    title = "建立学习计划与个人学习档案" if zh else "Building a Study Plan and a Personal Learning Portfolio"
    c = draw.Canvas(fonts, "social", title, "Spanish from Zero to Advanced, 1.4")
    c.add(f'<rect width="1200" height="630" fill="{PAPER}"/>')
    c.box(25, 25, 1150, 580, fill=PAPER, stroke=FRAME, rx=16)
    c.box(650, 60, 487, 510, fill=CARD, stroke=FRAME, rx=14)
    c.text(63, 123, "西班牙语从零基础到高阶  1.4" if zh else "Spanish from Zero to Advanced  /  1.4",
           26, 700, RED, max_width=560)
    lines = (["建立学习计划", "与个人学习档案"] if zh else
             ["Building a Study Plan", "and a Personal", "Learning Portfolio"])
    for i, line in enumerate(lines):
        c.text(63, (258 if zh else 225) + i * (98 if zh else 68), line, 68 if zh else 47, 700, max_width=560)
    c.text(63, 546, "systemcraftlab.com", 24, fill=MUTED)

    c.text(687, 127, "一周两档" if zh else "A week at two paces", 36, 700)
    for y, label, color, tint, slots in (
        (157, "最低保底档" if zh else "Minimum", GREEN, GREEN_BG, (15, 18, 15, 20)),
        (294, "标准推进档" if zh else "Standard", BLUE, BLUE_BG, (35, 35, 30, 40)),
    ):
        c.box(685, y, 416, 118, fill=tint, stroke=color)
        c.text(708, y + 42, label, 30, 700, color)
        for i, value in enumerate(slots):
            x = 708 + 101 * i
            c.text(x, y + 80, str(value), 27, 700, color)
            c.box(x, y + 91, value * 1.55, 6, fill=color, stroke=color, rx=3)
    c.box(685, 432, 416, 102, fill=RED_BG, stroke=RED)
    review = "周日复盘 10 分钟" if zh else "Sunday: 10 min review"
    c.text(893, 496, review, 31, 700, RED, "middle", max_width=390)
    c.save("zh" if zh else "en")


if __name__ == "__main__":
    fonts = draw.Fonts(sys.argv[1])
    for figure in (week, portfolio, restart):
        for chinese in (False, True):
            figure(fonts, chinese)
    draw.WIDTH = 1200
    draw.DESTINATION = Path(sys.argv[2])
    for chinese in (False, True):
        social(fonts, chinese)
